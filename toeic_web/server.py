"""Local HTTP server and REST API for the TOEIC Study Web App.

Pure Python 3.12 standard library implementation using ThreadingHTTPServer.
"""

from __future__ import annotations

import json
import math
import mimetypes
import os
import re
import stat
import sys
import threading
import traceback
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Callable
from urllib.parse import parse_qs, unquote, urlsplit

from . import analytics, audio_bank, backup, cloud_sync, ota_updater, parser, runtime_paths, sr_bridge, translator, vocab

DEFAULT_STATIC_DIR: Path = runtime_paths.get_static_dir()
MAX_JSON_BODY_BYTES: int = 5 * 1024 * 1024  # 5 MiB

_STATIC_CONTENT_TYPES: dict[str, str] = {
    ".html": "text/html; charset=utf-8",
    ".htm": "text/html; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".js": "application/javascript; charset=utf-8",
    ".mjs": "application/javascript; charset=utf-8",
    ".json": "application/json; charset=utf-8",
    ".svg": "image/svg+xml",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".gif": "image/gif",
    ".webp": "image/webp",
    ".ico": "image/x-icon",
    ".woff": "font/woff",
    ".woff2": "font/woff2",
    ".ttf": "font/ttf",
    ".txt": "text/plain; charset=utf-8",
    ".pdf": "application/pdf",
}

_FILE_STREAM_CHUNK_SIZE: int = 65536  # 64 KiB
_FILE_CACHE_CONTROL: str = "private, max-age=0, must-revalidate"
_ETAG_TOKEN_RE = re.compile(r'(?:W/)?"[^"]*"')
_SINGLE_BYTE_RANGE_RE = re.compile(r"^(\d*)-(\d*)$")

_CLIENT_DISCONNECT_ERRORS = (
    BrokenPipeError,
    ConnectionResetError,
    ConnectionAbortedError,
)


class _HTTPError(Exception):
    def __init__(
        self,
        status: int,
        message: str,
        *,
        headers: dict[str, str] | None = None,
    ) -> None:
        super().__init__(message)
        self.status = status
        self.message = message
        self.headers = headers or {}


class _BadRequestError(_HTTPError):
    def __init__(self, message: str) -> None:
        super().__init__(HTTPStatus.BAD_REQUEST, message)


class _NotFoundError(_HTTPError):
    def __init__(self, message: str) -> None:
        super().__init__(HTTPStatus.NOT_FOUND, message)


class _MethodNotAllowedError(_HTTPError):
    def __init__(self, allowed: tuple[str, ...]) -> None:
        super().__init__(
            HTTPStatus.METHOD_NOT_ALLOWED,
            f"Method not allowed. Allowed: {', '.join(allowed)}",
            headers={"Allow": ", ".join(allowed)},
        )


def _check_raw_path_safety(raw_path: str) -> None:
    """Reject blatantly unsafe path sequences before route matching."""
    lowered = raw_path.lower()
    if (
        "\x00" in raw_path
        or "%00" in lowered
        or "\\" in raw_path
        or "%5c" in lowered
    ):
        raise _BadRequestError("Invalid characters in request path")
    decoded = unquote(raw_path)
    if "\x00" in decoded or "\\" in decoded:
        raise _BadRequestError("Invalid characters in request path")
    for segment in decoded.split("/"):
        if segment == ".." or ".." in segment:
            raise _BadRequestError("Path traversal is not allowed")


def _validate_safe_segment(raw_value: str, label: str) -> str:
    """Decode and strictly validate a single URL path parameter."""
    if not raw_value:
        raise _NotFoundError(f"Missing {label}")
    lowered = raw_value.lower()
    if "\x00" in raw_value or "%00" in lowered or "\\" in raw_value or "%5c" in lowered:
        raise _BadRequestError(f"Invalid {label}")

    decoded = unquote(raw_value)
    if (
        not decoded
        or decoded in {".", ".."}
        or ".." in decoded
        or "/" in decoded
        or "\\" in decoded
        or "\x00" in decoded
        or any(ord(ch) < 32 or ord(ch) == 127 for ch in decoded)
    ):
        raise _BadRequestError(f"Invalid {label}")
    return decoded


def _resolve_contained_file(base_dir: Path, filename: str) -> Path:
    """Resolve base_dir / filename and verify it remains strictly inside base_dir."""
    base_resolved = base_dir.resolve()
    candidate = (base_resolved / filename).resolve()
    if candidate == base_resolved or not candidate.is_relative_to(base_resolved):
        raise _BadRequestError("Path escapes allowed directory")
    return candidate


def _guess_content_type(path: Path) -> str:
    ext = path.suffix.lower()
    if ext in _STATIC_CONTENT_TYPES:
        return _STATIC_CONTENT_TYPES[ext]
    guessed, _ = mimetypes.guess_type(path.name)
    return guessed or "application/octet-stream"


def _make_weak_etag(st: Any) -> str:
    """Build a weak ETag derived from file size and nanosecond mtime."""
    return f'W/"{st.st_size:x}-{st.st_mtime_ns:x}"'


def _strip_weak_etag_prefix(tag: str) -> str:
    return tag[2:] if tag.startswith("W/") else tag


def _if_none_match_matches(raw_headers: list[str] | None, current_etag: str) -> bool:
    """Evaluate If-None-Match header(s) using RFC 9110 weak comparison."""
    if not raw_headers:
        return False
    current_opaque = _strip_weak_etag_prefix(current_etag)
    for raw_val in raw_headers:
        if raw_val.strip() == "*":
            return True
        for token in _ETAG_TOKEN_RE.findall(raw_val):
            if _strip_weak_etag_prefix(token) == current_opaque:
                return True
    return False


def _parse_single_byte_range(
    raw_range: str | None,
    total_size: int,
) -> tuple[str, tuple[int, int] | None]:
    """Parse a single RFC 9110 byte-range request header.

    Returns:
        - ``("none", None)`` when Range is absent, non-bytes, multi-range, or malformed.
        - ``("unsatisfiable", None)`` when a single byte range cannot be satisfied.
        - ``("ok", (start, end))`` with inclusive byte offsets for 206 Partial Content.
    """
    if not raw_range:
        return ("none", None)

    stripped = raw_range.strip()
    eq_idx = stripped.find("=")
    if eq_idx <= 0:
        return ("none", None)

    unit = stripped[:eq_idx].strip().lower()
    if unit != "bytes":
        return ("none", None)

    range_set = stripped[eq_idx + 1 :].strip()
    if not range_set or "," in range_set:
        return ("none", None)

    match = _SINGLE_BYTE_RANGE_RE.fullmatch(range_set)
    if not match:
        return ("none", None)

    raw_start, raw_end = match.group(1), match.group(2)
    if not raw_start and not raw_end:
        return ("none", None)

    if not raw_start:
        suffix_len = int(raw_end)
        if suffix_len <= 0 or total_size <= 0:
            return ("unsatisfiable", None)
        start = max(0, total_size - suffix_len)
        end = total_size - 1
        return ("ok", (start, end))

    start = int(raw_start)
    if not raw_end:
        if start >= total_size:
            return ("unsatisfiable", None)
        return ("ok", (start, total_size - 1))

    end = int(raw_end)
    if start > end or start >= total_size:
        return ("unsatisfiable", None)
    if end >= total_size:
        end = total_size - 1
    return ("ok", (start, end))


def _format_not_found_message(exc: Exception, fallback: str) -> str:
    if isinstance(exc, KeyError) and exc.args:
        return f"{fallback}: {exc.args[0]}"
    msg = str(exc).strip()
    return msg or fallback


class ToeicHTTPServer(ThreadingHTTPServer):
    """Multi-threaded local HTTP server carrying TOEIC app path configuration."""

    allow_reuse_address = True
    daemon_threads = True

    def __init__(
        self,
        server_address: tuple[str, int],
        request_handler_class: type[BaseHTTPRequestHandler],
        *,
        plan_dir: Path,
        error_log_path: Path,
        static_dir: Path,
        history_path: Path,
        vocab_path: Path,
        sync_config_path: Path | None = None,
        override_static_dir: Path | None = None,
        override_runtime_dir: Path | None = None,
        bundled_plan_dir: Path | None = None,
        ota_state_path: Path | None = None,
        on_restart_requested: Callable[[], None] | None = None,
    ) -> None:
        self.plan_dir: Path = plan_dir.resolve()
        self.bundled_plan_dir: Path = (
            bundled_plan_dir.resolve() if bundled_plan_dir is not None else self.plan_dir
        )
        self.error_log_path: Path = error_log_path.resolve()
        self.static_dir: Path = static_dir.resolve()
        self.history_path: Path = history_path.resolve()
        self.vocab_path: Path = vocab_path.resolve()
        self.sync_config_path: Path = (
            sync_config_path.resolve()
            if sync_config_path is not None
            else (self.history_path.parent / "sync_config.json").resolve()
        )
        self.override_static_dir: Path | None = (
            override_static_dir.resolve() if override_static_dir is not None else None
        )
        self.override_runtime_dir: Path | None = (
            override_runtime_dir.resolve() if override_runtime_dir is not None else None
        )
        env_rt = (os.environ.get("TOEIC_OTA_RUNTIME_ROOT") or "").strip()
        self.runtime_active_at_boot: bool = bool(
            self.override_runtime_dir is not None
            and env_rt
            and Path(env_rt).expanduser().resolve() == self.override_runtime_dir
        )
        self.ota_state_path: Path = (
            ota_state_path.resolve()
            if ota_state_path is not None
            else (self.history_path.parent / "ota_state.json").resolve()
        )
        self.on_restart_requested: Callable[[], None] | None = on_restart_requested
        super().__init__(server_address, request_handler_class)


    def handle_error(self, request: Any, client_address: Any) -> None:
        if sys.stderr is None:
            return
        super().handle_error(request, client_address)


class ToeicRequestHandler(BaseHTTPRequestHandler):
    """HTTP request handler for static UI, audio players, and JSON REST APIs."""

    server: ToeicHTTPServer
    protocol_version = "HTTP/1.1"

    def log_message(self, format: str, *args: Any) -> None:
        if sys.stderr is None:
            return
        super().log_message(format, *args)

    def do_GET(self) -> None:
        self._dispatch("GET")

    def do_HEAD(self) -> None:
        self._dispatch("HEAD")

    def do_POST(self) -> None:
        self._dispatch("POST")

    def do_PUT(self) -> None:
        self._dispatch("PUT")

    def do_DELETE(self) -> None:
        self._dispatch("DELETE")

    def do_PATCH(self) -> None:
        self._dispatch("PATCH")

    def do_OPTIONS(self) -> None:
        self._dispatch("OPTIONS")

    # ------------------------------------------------------------------
    # Response helpers
    # ------------------------------------------------------------------

    def _is_api_path(self, raw_path: str) -> bool:
        return raw_path == "/api" or raw_path.startswith("/api/")

    def _request_has_body(self) -> bool:
        """Return True if the request declares Transfer-Encoding or a non-zero Content-Length."""
        if self.headers.get_all("Transfer-Encoding"):
            return True
        cl_values = self.headers.get_all("Content-Length") or []
        return any(val.strip() not in {"", "0"} for val in cl_values)

    def _has_unread_request_body(self) -> bool:
        """Return True when unread request payload bytes could poison an HTTP/1.1 keep-alive socket."""
        if getattr(self, "_body_consumed", False):
            return False
        return self._request_has_body()

    def _drain_optional_body(self) -> None:
        """Consume small optional request bodies (e.g. '{}') so HTTP/1.1 keep-alive stays synchronized."""
        if getattr(self, "_body_consumed", False):
            return
        if self.headers.get_all("Transfer-Encoding"):
            return
        cl_values = self.headers.get_all("Content-Length") or []
        if not cl_values:
            self._body_consumed = True
            return
        normalized_cl: set[int] = set()
        for raw_val in cl_values:
            try:
                normalized_cl.add(int(raw_val.strip()))
            except ValueError:
                return
        if len(normalized_cl) != 1:
            return
        content_length = next(iter(normalized_cl))
        if content_length == 0:
            self._body_consumed = True
            return
        if content_length < 0 or content_length > MAX_JSON_BODY_BYTES:
            return
        raw_bytes = self.rfile.read(content_length)
        if len(raw_bytes) == content_length:
            self._body_consumed = True

    def _send_bytes(
        self,
        status: int,
        body: bytes,
        content_type: str,
        *,
        extra_headers: dict[str, str] | None = None,
        no_store: bool = False,
        send_body: bool = True,
    ) -> None:
        should_close = status >= 400 or self._has_unread_request_body()
        if should_close:
            self.close_connection = True
        try:
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("X-Content-Type-Options", "nosniff")
            if no_store:
                self.send_header("Cache-Control", "no-store")
            if should_close:
                self.send_header("Connection", "close")
            if extra_headers:
                for k, v in extra_headers.items():
                    self.send_header(k, v)
            self.end_headers()
            if send_body and body:
                self.wfile.write(body)
        except _CLIENT_DISCONNECT_ERRORS:
            self.close_connection = True
            return

    def _send_json(
        self,
        status: int,
        payload: dict[str, Any],
        *,
        extra_headers: dict[str, str] | None = None,
        no_store: bool = True,
        send_body: bool = True,
    ) -> None:
        raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self._send_bytes(
            status,
            raw,
            "application/json; charset=utf-8",
            extra_headers=extra_headers,
            no_store=no_store,
            send_body=send_body,
        )

    def _serve_file(
        self,
        file_path: Path,
        content_type: str,
        *,
        send_body: bool = True,
    ) -> None:
        try:
            st = file_path.stat()
        except OSError as exc:
            raise _NotFoundError("File not found") from exc
        if not stat.S_ISREG(st.st_mode):
            raise _NotFoundError("File not found")

        total = st.st_size
        etag = _make_weak_etag(st)
        has_unexpected_body = self._has_unread_request_body()

        if _if_none_match_matches(self.headers.get_all("If-None-Match"), etag):
            if has_unexpected_body:
                self.close_connection = True
            try:
                self.send_response(HTTPStatus.NOT_MODIFIED)
                self.send_header("ETag", etag)
                self.send_header("Cache-Control", _FILE_CACHE_CONTROL)
                self.send_header("Accept-Ranges", "bytes")
                self.send_header("X-Content-Type-Options", "nosniff")
                if has_unexpected_body:
                    self.send_header("Connection", "close")
                self.end_headers()
            except _CLIENT_DISCONNECT_ERRORS:
                self.close_connection = True
                return
            return

        raw_range_values = self.headers.get_all("Range")
        raw_range = ", ".join(raw_range_values) if raw_range_values else None
        range_state, range_bounds = _parse_single_byte_range(raw_range, total)

        if range_state == "unsatisfiable":
            self.close_connection = True
            try:
                self.send_response(HTTPStatus.REQUESTED_RANGE_NOT_SATISFIABLE)
                self.send_header("Content-Range", f"bytes */{total}")
                self.send_header("Content-Length", "0")
                self.send_header("Accept-Ranges", "bytes")
                self.send_header("ETag", etag)
                self.send_header("Cache-Control", "no-store")
                self.send_header("X-Content-Type-Options", "nosniff")
                self.send_header("Connection", "close")
                self.end_headers()
            except _CLIENT_DISCONNECT_ERRORS:
                self.close_connection = True
                return
            return

        if range_state == "ok" and range_bounds is not None:
            start, end = range_bounds
            length = end - start + 1
            status = HTTPStatus.PARTIAL_CONTENT
        else:
            start = 0
            end = total - 1
            length = total
            status = HTTPStatus.OK

        if has_unexpected_body:
            self.close_connection = True

        fh = None
        headers_sent = False
        try:
            if send_body and length > 0:
                try:
                    fh = file_path.open("rb")
                    if start > 0:
                        fh.seek(start)
                except OSError as exc:
                    raise _NotFoundError("File not found") from exc

            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(length))
            if range_state == "ok" and range_bounds is not None:
                self.send_header("Content-Range", f"bytes {start}-{end}/{total}")
            self.send_header("Accept-Ranges", "bytes")
            self.send_header("ETag", etag)
            self.send_header("Cache-Control", _FILE_CACHE_CONTROL)
            self.send_header("X-Content-Type-Options", "nosniff")
            if has_unexpected_body:
                self.send_header("Connection", "close")
            self.end_headers()
            headers_sent = True

            if fh is not None:
                remaining = length
                while remaining > 0:
                    chunk = fh.read(min(_FILE_STREAM_CHUNK_SIZE, remaining))
                    if not chunk:
                        self.close_connection = True
                        break
                    self.wfile.write(chunk)
                    remaining -= len(chunk)
        except _CLIENT_DISCONNECT_ERRORS:
            self.close_connection = True
            return
        except Exception:
            if headers_sent:
                self.close_connection = True
                traceback.print_exc(file=sys.stderr)
                return
            raise
        finally:
            if fh is not None:
                fh.close()

    def _serve_bytes(
        self,
        data: bytes,
        content_type: str,
        etag: str,
        *,
        send_body: bool = True,
    ) -> None:
        total = len(data)
        has_unexpected_body = self._has_unread_request_body()

        if _if_none_match_matches(self.headers.get_all("If-None-Match"), etag):
            if has_unexpected_body:
                self.close_connection = True
            try:
                self.send_response(HTTPStatus.NOT_MODIFIED)
                self.send_header("ETag", etag)
                self.send_header("Cache-Control", _FILE_CACHE_CONTROL)
                self.send_header("Accept-Ranges", "bytes")
                self.send_header("X-Content-Type-Options", "nosniff")
                if has_unexpected_body:
                    self.send_header("Connection", "close")
                self.end_headers()
            except _CLIENT_DISCONNECT_ERRORS:
                self.close_connection = True
                return
            return

        raw_range_values = self.headers.get_all("Range")
        raw_range = ", ".join(raw_range_values) if raw_range_values else None
        range_state, range_bounds = _parse_single_byte_range(raw_range, total)

        if range_state == "unsatisfiable":
            self.close_connection = True
            try:
                self.send_response(HTTPStatus.REQUESTED_RANGE_NOT_SATISFIABLE)
                self.send_header("Content-Range", f"bytes */{total}")
                self.send_header("Content-Length", "0")
                self.send_header("Accept-Ranges", "bytes")
                self.send_header("ETag", etag)
                self.send_header("Cache-Control", "no-store")
                self.send_header("X-Content-Type-Options", "nosniff")
                self.send_header("Connection", "close")
                self.end_headers()
            except _CLIENT_DISCONNECT_ERRORS:
                self.close_connection = True
                return
            return

        if range_state == "ok" and range_bounds is not None:
            start, end = range_bounds
            length = end - start + 1
            status = HTTPStatus.PARTIAL_CONTENT
        else:
            start = 0
            end = total - 1
            length = total
            status = HTTPStatus.OK

        if has_unexpected_body:
            self.close_connection = True

        headers_sent = False
        try:
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(length))
            if range_state == "ok" and range_bounds is not None:
                self.send_header("Content-Range", f"bytes {start}-{end}/{total}")
            self.send_header("Accept-Ranges", "bytes")
            self.send_header("ETag", etag)
            self.send_header("Cache-Control", _FILE_CACHE_CONTROL)
            self.send_header("X-Content-Type-Options", "nosniff")
            if has_unexpected_body:
                self.send_header("Connection", "close")
            self.end_headers()
            headers_sent = True

            if send_body and length > 0:
                view = memoryview(data)[start : end + 1]
                for offset in range(0, length, _FILE_STREAM_CHUNK_SIZE):
                    self.wfile.write(view[offset : offset + _FILE_STREAM_CHUNK_SIZE])
        except _CLIENT_DISCONNECT_ERRORS:
            self.close_connection = True
            return
        except Exception:
            if headers_sent:
                self.close_connection = True
                traceback.print_exc(file=sys.stderr)
                return
            raise

    def _read_json_body(self) -> dict[str, Any]:
        if self.headers.get_all("Transfer-Encoding"):
            raise _BadRequestError("Transfer-Encoding is not supported for JSON requests")
        cl_values = self.headers.get_all("Content-Length")
        if not cl_values:
            raise _BadRequestError("Missing Content-Length header")
        normalized_cl: set[int] = set()
        for raw_val in cl_values:
            try:
                normalized_cl.add(int(raw_val.strip()))
            except ValueError as exc:
                raise _BadRequestError("Invalid Content-Length header") from exc
        if len(normalized_cl) != 1:
            raise _BadRequestError("Conflicting Content-Length headers")
        content_length = next(iter(normalized_cl))

        if content_length <= 0:
            raise _BadRequestError("Request body must be a non-empty JSON object")
        if content_length > MAX_JSON_BODY_BYTES:
            raise _BadRequestError(
                f"Request body exceeds maximum size of {MAX_JSON_BODY_BYTES} bytes"
            )

        raw_bytes = self.rfile.read(content_length)
        if len(raw_bytes) != content_length:
            raise _BadRequestError("Incomplete request body")
        self._body_consumed = True

        try:
            text = raw_bytes.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise _BadRequestError("Request body must be valid UTF-8") from exc

        try:
            parsed = json.loads(text)
        except json.JSONDecodeError as exc:
            raise _BadRequestError(f"Malformed JSON body: {exc.msg}") from exc

        if not isinstance(parsed, dict):
            raise _BadRequestError("JSON body must be an object")
        return parsed

    # ------------------------------------------------------------------
    # Main router
    # ------------------------------------------------------------------

    def _dispatch(self, method: str) -> None:
        self._body_consumed = False
        parsed = urlsplit(self.path)
        raw_path = parsed.path or "/"
        send_body = method != "HEAD"

        try:
            _check_raw_path_safety(raw_path)
            self._route(method, raw_path, parsed.query, send_body=send_body)
        except _HTTPError as exc:
            self._send_json(
                exc.status,
                {"error": exc.message},
                extra_headers=exc.headers,
                no_store=True,
                send_body=send_body,
            )
        except _CLIENT_DISCONNECT_ERRORS:
            return
        except Exception as exc:
            traceback.print_exc(file=sys.stderr)
            self._send_json(
                HTTPStatus.INTERNAL_SERVER_ERROR,
                {"error": str(exc)},
                no_store=True,
                send_body=send_body,
            )

    def _require_get_or_head(self, method: str) -> None:
        if method not in {"GET", "HEAD"}:
            raise _MethodNotAllowedError(("GET", "HEAD"))

    def _require_post(self, method: str) -> None:
        if method != "POST":
            raise _MethodNotAllowedError(("POST",))

    def _resolve_static_asset(self, filename: str) -> Path:
        """Prefer live UI override, else booted OTA runtime static, else built-in bundle static."""
        ov_dir = self.server.override_static_dir
        if ov_dir is not None and ov_dir.is_dir() and not ov_dir.is_symlink():
            raw_ov = ov_dir.resolve() / filename
            if not raw_ov.is_symlink():
                ov_candidate = _resolve_contained_file(ov_dir, filename)
                if ov_candidate.is_file():
                    return ov_candidate
        rt_dir = self.server.override_runtime_dir
        if (
            self.server.runtime_active_at_boot
            and rt_dir is not None
            and rt_dir.is_dir()
            and not rt_dir.is_symlink()
        ):
            rt_static = rt_dir / "toeic_web" / "static"
            if rt_static.is_dir() and not rt_static.is_symlink():
                raw_rt = rt_static.resolve() / filename
                if not raw_rt.is_symlink():
                    rt_candidate = _resolve_contained_file(rt_static, filename)
                    if rt_candidate.is_file():
                        return rt_candidate
        return _resolve_contained_file(self.server.static_dir, filename)

    def _route(
        self,
        method: str,
        raw_path: str,
        raw_query: str,
        *,
        send_body: bool,
    ) -> None:
        # Static UI entrypoint
        if raw_path == "/":
            self._require_get_or_head(method)
            index_path = self._resolve_static_asset("index.html")
            if not index_path.is_file():
                raise _NotFoundError("index.html not found")
            self._serve_file(
                index_path,
                "text/html; charset=utf-8",
                send_body=send_body,
            )
            return

        # Static assets
        if raw_path.startswith("/static/"):
            self._require_get_or_head(method)
            raw_name = raw_path[len("/static/") :]
            filename = _validate_safe_segment(raw_name, "static filename")
            file_path = self._resolve_static_asset(filename)
            if not file_path.is_file():
                raise _NotFoundError(f"Static file not found: {filename}")
            self._serve_file(
                file_path,
                _guess_content_type(file_path),
                send_body=send_body,
            )
            return

        # Source PDFs and editable Markdown transcriptions bundled with the study plan
        if raw_path.startswith("/source/"):
            self._require_get_or_head(method)
            raw_name = raw_path[len("/source/") :]
            filename = _validate_safe_segment(raw_name, "source filename")
            suffix = Path(filename).suffix.lower()
            if suffix not in {".pdf", ".md"}:
                raise _BadRequestError("Only PDF or Markdown source files are permitted")

            candidate_plans: list[Path] = [self.server.plan_dir]
            if suffix == ".pdf" and self.server.bundled_plan_dir != self.server.plan_dir:
                candidate_plans.append(self.server.bundled_plan_dir)

            file_path: Path | None = None
            for base_plan in candidate_plans:
                sources_dir = base_plan / "sources"
                if sources_dir.is_symlink():
                    raise _BadRequestError("Symbolic links are not permitted")
                if not sources_dir.is_dir():
                    continue
                resolved_sources_dir = sources_dir.resolve()
                if not resolved_sources_dir.is_relative_to(base_plan):
                    raise _BadRequestError("Sources directory escapes allowed directory")
                raw_candidate = resolved_sources_dir / filename
                if raw_candidate.is_symlink():
                    raise _BadRequestError("Symbolic links are not permitted")
                resolved_cand = _resolve_contained_file(resolved_sources_dir, filename)
                if resolved_cand.suffix.lower() not in {".pdf", ".md"}:
                    raise _BadRequestError("Only PDF or Markdown source files are permitted")
                if resolved_cand.is_file():
                    file_path = resolved_cand
                    break

            if file_path is None:
                raise _NotFoundError(f"Source file not found: {filename}")
            resolved_suffix = file_path.suffix.lower()
            content_type = (
                "text/plain; charset=utf-8"
                if resolved_suffix == ".md"
                else "application/pdf"
            )
            self._serve_file(
                file_path,
                content_type,
                send_body=send_body,
            )
            return

        # Health check
        if raw_path == "/api/health":
            self._require_get_or_head(method)
            self._send_json(HTTPStatus.OK, {"ok": True}, send_body=send_body)
            return

        # Packs collection (enriched with per-pack completion status)
        if raw_path == "/api/packs":
            self._require_get_or_head(method)
            packs = parser.list_packs(self.server.plan_dir)
            completion_map = analytics.get_pack_completion_map(self.server.history_path)
            enriched_packs = []
            for p in packs:
                item = dict(p)
                comp = completion_map.get(str(p.get("id") or ""))
                item["completed"] = bool(comp["completed"]) if comp else False
                item["attempts"] = int(comp["attempts"]) if comp else 0
                item["last_accuracy_pct"] = comp["last_accuracy_pct"] if comp else None
                item["best_accuracy_pct"] = comp["best_accuracy_pct"] if comp else None
                item["last_completed_at"] = comp["last_completed_at"] if comp else None
                enriched_packs.append(item)
            self._send_json(HTTPStatus.OK, {"packs": enriched_packs}, send_body=send_body)
            return

        # Pack detail, grading & completion toggle
        if raw_path.startswith("/api/packs/"):
            rest = raw_path[len("/api/packs/") :]
            if rest.endswith("/grade"):
                raw_pack_id = rest[: -len("/grade")]
                pack_id = _validate_safe_segment(raw_pack_id, "pack_id")
                self._require_post(method)
                self._handle_grade_pack(pack_id)
                return

            if rest.endswith("/status"):
                raw_pack_id = rest[: -len("/status")]
                pack_id = _validate_safe_segment(raw_pack_id, "pack_id")
                self._require_post(method)
                self._handle_set_pack_status(pack_id)
                return

            pack_id = _validate_safe_segment(rest, "pack_id")
            self._require_get_or_head(method)
            self._handle_load_pack(pack_id, send_body=send_body)
            return

        # Docs collection
        if raw_path == "/api/docs":
            self._require_get_or_head(method)
            docs = parser.list_docs(self.server.plan_dir)
            self._send_json(HTTPStatus.OK, {"docs": docs}, send_body=send_body)
            return

        # Doc detail
        if raw_path.startswith("/api/docs/"):
            raw_doc_id = raw_path[len("/api/docs/") :]
            doc_id = _validate_safe_segment(raw_doc_id, "doc_id")
            self._require_get_or_head(method)
            self._handle_load_doc(doc_id, send_body=send_body)
            return

        # Original full-test ETS Studio MP3 streaming (HTTP 206 byte ranges for seeking)
        if raw_path.startswith("/api/audio/ets/"):
            self._require_get_or_head(method)
            raw_track_file = raw_path[len("/api/audio/ets/") :]
            track_file = _validate_safe_segment(raw_track_file, "track_id")
            if not track_file.endswith(".mp3"):
                raise _NotFoundError("Only .mp3 ETS audio tracks are supported")
            track_id = track_file[:-4]
            if not track_id:
                raise _NotFoundError("Missing ETS track id")
            mp3_path = audio_bank.resolve_ets_mp3_path(
                self.server.plan_dir,
                track_id,
                fallback_plan_dir=self.server.bundled_plan_dir,
            )
            if mp3_path is None:
                raise _NotFoundError(f"ETS audio track not found: {track_id}")
            self._serve_file(mp3_path, "audio/mpeg", send_body=send_body)
            return

        # Source files listing
        if raw_path == "/api/sources":
            self._require_get_or_head(method)
            sources = parser.list_sources(
                self.server.plan_dir,
                fallback_plan_dir=self.server.bundled_plan_dir,
            )
            self._send_json(HTTPStatus.OK, {"sources": sources}, send_body=send_body)
            return

        # Rendered Markdown source document
        if raw_path.startswith("/api/sources/"):
            raw_filename = raw_path[len("/api/sources/") :]
            filename = _validate_safe_segment(raw_filename, "source filename")
            self._require_get_or_head(method)
            self._handle_load_source_markdown(filename, send_body=send_body)
            return

        # SR Status
        if raw_path == "/api/sr/status":
            self._require_get_or_head(method)
            self._handle_sr_status(raw_query, send_body=send_body)
            return

        # SR Due queue
        if raw_path == "/api/sr/due":
            self._require_get_or_head(method)
            self._handle_sr_due(raw_query, send_body=send_body)
            return

        # SR Log
        if raw_path == "/api/sr/log":
            self._require_post(method)
            self._handle_sr_log()
            return

        # Quick Drill bank catalog & per-Part presets (enriched with done/unseen & weak-topic stats)
        if raw_path == "/api/quick-drill/catalog":
            self._require_get_or_head(method)
            catalog = analytics.build_quick_drill_catalog(
                self.server.plan_dir,
                history_path=self.server.history_path,
                fallback_plan_dir=self.server.bundled_plan_dir,
            )
            self._send_json(HTTPStatus.OK, catalog, send_body=send_body)
            return

        # Quick Drill generation (5 / 10 / 15 min or single-Part bite-sized drills)
        if raw_path == "/api/quick-drill":
            self._require_post(method)
            self._handle_generate_quick_drill()
            return

        # Quick Drill grading & adaptive history recording
        if raw_path == "/api/quick-drill/grade":
            self._require_post(method)
            self._handle_grade_quick_drill()
            return

        # Persistent Done Questions list (wrong & correct) and retry drill generator
        if raw_path == "/api/done-questions":
            self._require_get_or_head(method)
            self._handle_list_done_questions(raw_query, send_body=send_body)
            return

        if raw_path == "/api/done-questions/drill":
            self._require_post(method)
            self._handle_generate_done_drill()
            return

        # Adaptive performance analytics & next-session recommendations
        if raw_path == "/api/analytics":
            self._require_get_or_head(method)
            self._handle_analytics(send_body=send_body)
            return

        # Cross-OS full progress backup export / import (Linux <-> Windows)
        if raw_path == "/api/backup/export":
            self._require_get_or_head(method)
            self._handle_backup_export(send_body=send_body)
            return

        if raw_path == "/api/backup/import":
            self._require_post(method)
            self._handle_backup_import()
            return

        # 1-Click Cloud Sync (Private GitHub Gist 2-way smart merge)
        if raw_path == "/api/sync/config":
            if method in {"GET", "HEAD"}:
                cfg = cloud_sync.get_public_config(self.server.sync_config_path)
                self._send_json(HTTPStatus.OK, cfg, send_body=send_body)
                return
            if method == "PUT":
                self._handle_sync_update_config()
                return
            if method == "DELETE":
                cleared = cloud_sync.clear_config(self.server.sync_config_path)
                self._send_json(HTTPStatus.OK, cleared)
                return
            raise _MethodNotAllowedError(("GET", "HEAD", "PUT", "DELETE"))

        if raw_path == "/api/sync/now":
            self._require_post(method)
            self._handle_sync_now()
            return

        # In-App Full-OTA Self-Updater (Windows EXE / Android APK)
        if raw_path == "/api/update/status":
            self._require_get_or_head(method)
            st = ota_updater.get_status(
                bundled_static_dir=self.server.static_dir,
                override_static_dir=self.server.override_static_dir,
                override_runtime_dir=self.server.override_runtime_dir,
                bundled_plan_dir=self.server.bundled_plan_dir,
                bundle_root=runtime_paths.get_bundle_root(),
                state_path=self.server.ota_state_path,
            )
            st["restart_supported"] = self.server.on_restart_requested is not None
            self._send_json(HTTPStatus.OK, st, send_body=send_body)
            return

        if raw_path == "/api/update/check":
            self._require_post(method)
            self._handle_ota_check()
            return

        if raw_path == "/api/update/apply":
            self._require_post(method)
            self._handle_ota_apply()
            return

        if raw_path == "/api/update/rollback":
            self._require_post(method)
            self._handle_ota_rollback()
            return

        if raw_path == "/api/update/restart":
            self._require_post(method)
            self._handle_ota_restart()
            return

        # Vocabulary learning module (luyentu-inspired, zero coins/xu)
        if raw_path == "/api/vocab/overview":
            self._require_get_or_head(method)
            self._handle_vocab_overview(send_body=send_body)
            return

        if raw_path == "/api/vocab/settings":
            if method != "PUT":
                raise _MethodNotAllowedError(("PUT",))
            self._handle_vocab_settings()
            return

        if raw_path == "/api/vocab/sets":
            if method in {"GET", "HEAD"}:
                sets = vocab.list_sets(self.server.vocab_path)
                self._send_json(HTTPStatus.OK, {"sets": sets}, send_body=send_body)
                return
            if method == "POST":
                self._handle_vocab_create_set()
                return
            raise _MethodNotAllowedError(("GET", "HEAD", "POST"))

        if raw_path.startswith("/api/vocab/sets/"):
            raw_set_id = raw_path[len("/api/vocab/sets/") :]
            set_id = _validate_safe_segment(raw_set_id, "set_id")
            if method == "PUT":
                self._handle_vocab_update_set(set_id)
                return
            if method == "DELETE":
                self._handle_vocab_delete_set(set_id)
                return
            raise _MethodNotAllowedError(("PUT", "DELETE"))

        if raw_path == "/api/vocab/words":
            if method in {"GET", "HEAD"}:
                self._handle_vocab_list_words(raw_query, send_body=send_body)
                return
            if method == "POST":
                self._handle_vocab_add_word()
                return
            raise _MethodNotAllowedError(("GET", "HEAD", "POST"))

        if raw_path.startswith("/api/vocab/words/"):
            raw_word_id = raw_path[len("/api/vocab/words/") :]
            word_id = _validate_safe_segment(raw_word_id, "word_id")
            if method == "PUT":
                self._handle_vocab_update_word(word_id)
                return
            if method == "DELETE":
                self._handle_vocab_delete_word(word_id)
                return
            raise _MethodNotAllowedError(("PUT", "DELETE"))

        if raw_path == "/api/vocab/import":
            self._require_post(method)
            self._handle_vocab_import()
            return

        if raw_path == "/api/vocab/export":
            self._require_get_or_head(method)
            self._handle_vocab_export(raw_query, send_body=send_body)
            return

        if raw_path == "/api/vocab/roadmap":
            self._require_get_or_head(method)
            roadmaps = vocab.list_roadmap_sets(self.server.plan_dir)
            self._send_json(HTTPStatus.OK, {"roadmaps": roadmaps}, send_body=send_body)
            return

        if raw_path.startswith("/api/vocab/roadmap/"):
            rest = raw_path[len("/api/vocab/roadmap/") :]
            if rest.endswith("/adopt"):
                raw_rid = rest[: -len("/adopt")]
                roadmap_id = _validate_safe_segment(raw_rid, "roadmap_id")
                self._require_post(method)
                self._handle_vocab_adopt_roadmap(roadmap_id)
                return
            raise _NotFoundError(f"Endpoint not found: {raw_path}")

        if raw_path == "/api/vocab/session/start":
            self._require_post(method)
            self._handle_vocab_session_start()
            return

        if raw_path == "/api/vocab/session/submit":
            self._require_post(method)
            self._handle_vocab_session_submit()
            return

        if raw_path == "/api/vocab/lookup":
            self._require_get_or_head(method)
            self._handle_vocab_lookup(raw_query, send_body=send_body)
            return

        if raw_path == "/api/vocab/translate":
            self._require_post(method)
            self._handle_vocab_translate()
            return

        if raw_path == "/api/vocab/quick-add":
            self._require_post(method)
            self._handle_vocab_quick_add()
            return

        if raw_path == "/api/vocab/auto-extract":
            self._require_post(method)
            self._handle_vocab_auto_extract()
            return

        raise _NotFoundError(f"Endpoint not found: {raw_path}")

    # ------------------------------------------------------------------
    # Endpoint handlers
    # ------------------------------------------------------------------

    def _handle_load_pack(self, pack_id: str, *, send_body: bool) -> None:
        try:
            pack = parser.load_pack(pack_id, self.server.plan_dir)
        except (FileNotFoundError, KeyError) as exc:
            raise _NotFoundError(
                _format_not_found_message(exc, f"Pack not found: {pack_id}")
            ) from exc
        except ValueError as exc:
            raise _BadRequestError(str(exc)) from exc

        if pack is None:
            raise _NotFoundError(f"Pack not found: {pack_id}")
        audio_bank.attach_audio_to_pack(
            pack,
            self.server.plan_dir,
            fallback_plan_dir=self.server.bundled_plan_dir,
        )
        self._send_json(HTTPStatus.OK, pack, send_body=send_body)

    def _handle_grade_pack(self, pack_id: str) -> None:
        body = self._read_json_body()

        if "answers" not in body or not isinstance(body["answers"], dict):
            raise _BadRequestError("Field 'answers' is required and must be an object")

        validated_answers: dict[str, str] = {}
        for qid, choice in body["answers"].items():
            if not isinstance(qid, str) or not qid.strip():
                raise _BadRequestError("Every key in 'answers' must be a non-empty string")
            if not isinstance(choice, str):
                raise _BadRequestError(
                    f"Answer for question '{qid}' must be a string"
                )
            validated_answers[qid] = choice

        raw_section_index = body.get("section_index")
        section_index: int | None
        if raw_section_index is None:
            section_index = None
        elif (
            isinstance(raw_section_index, bool)
            or not isinstance(raw_section_index, int)
            or raw_section_index < 0
        ):
            raise _BadRequestError("Field 'section_index' must be a non-negative integer or null")
        else:
            section_index = raw_section_index

        raw_timings = body.get("timings")
        timings: dict[str, float] | None
        if raw_timings is None:
            timings = None
        elif not isinstance(raw_timings, dict):
            raise _BadRequestError("Field 'timings' must be an object or null")
        else:
            timings = {}
            for qid, seconds in raw_timings.items():
                if not isinstance(qid, str) or not qid.strip():
                    raise _BadRequestError(
                        "Every key in 'timings' must be a non-empty string"
                    )
                if (
                    isinstance(seconds, bool)
                    or not isinstance(seconds, (int, float))
                    or not math.isfinite(float(seconds))
                    or float(seconds) < 0.0
                ):
                    raise _BadRequestError(
                        f"Timing for question '{qid}' must be a finite number >= 0"
                    )
                timings[qid] = float(seconds)

        try:
            result = parser.grade_pack(
                pack_id,
                validated_answers,
                section_index=section_index,
                timings=timings,
                plan_dir=self.server.plan_dir,
            )
        except (FileNotFoundError, KeyError) as exc:
            raise _NotFoundError(
                _format_not_found_message(
                    exc, f"Pack or answer key not found: {pack_id}"
                )
            ) from exc
        except (ValueError, IndexError) as exc:
            raise _BadRequestError(str(exc)) from exc

        session_rec = analytics.record_session(
            self.server.history_path,
            session_type="pack",
            source_id=pack_id if section_index is None else f"{pack_id}#s{section_index}",
            title=str(result.get("title") or pack_id),
            grade_result=result,
        )
        updated_analytics = analytics.build_analytics(
            plan_dir=self.server.plan_dir,
            history_path=self.server.history_path,
            error_log_path=self.server.error_log_path,
        )
        result["session"] = {
            "recorded": bool(session_rec.get("recorded", True)),
            "session_id": session_rec["session_id"],
            "by_part": session_rec["by_part"],
        }
        result["pack_completion"] = analytics.get_pack_completion_map(
            self.server.history_path
        ).get(pack_id)
        result["next_recommendations"] = updated_analytics["recommendations"][:3]

        self._send_json(HTTPStatus.OK, result)

    def _handle_set_pack_status(self, pack_id: str) -> None:
        known_ids = {str(p.get("id") or "") for p in parser.list_packs(self.server.plan_dir)}
        if pack_id not in known_ids:
            raise _NotFoundError(f"Pack not found: {pack_id}")

        body = self._read_json_body()
        completed = body.get("completed")
        if not isinstance(completed, bool):
            raise _BadRequestError("Field 'completed' is required and must be a boolean")

        updated = analytics.set_pack_completed(
            self.server.history_path,
            pack_id,
            completed,
        )
        self._send_json(HTTPStatus.OK, updated)

    def _handle_load_doc(self, doc_id: str, *, send_body: bool) -> None:
        try:
            doc = parser.load_doc(doc_id, self.server.plan_dir)
        except (FileNotFoundError, KeyError) as exc:
            raise _NotFoundError(
                _format_not_found_message(exc, f"Document not found: {doc_id}")
            ) from exc
        except ValueError as exc:
            raise _BadRequestError(str(exc)) from exc

        if doc is None:
            raise _NotFoundError(f"Document not found: {doc_id}")
        self._send_json(HTTPStatus.OK, doc, send_body=send_body)

    def _handle_load_source_markdown(self, filename: str, *, send_body: bool) -> None:
        try:
            doc = parser.load_source_markdown(filename, self.server.plan_dir)
        except FileNotFoundError as exc:
            raise _NotFoundError(
                _format_not_found_message(exc, f"Source markdown not found: {filename}")
            ) from exc
        except ValueError as exc:
            raise _BadRequestError(str(exc)) from exc

        self._send_json(HTTPStatus.OK, doc, send_body=send_body)

    def _handle_sr_status(self, raw_query: str, *, send_body: bool) -> None:
        query = parse_qs(raw_query, keep_blank_values=True)
        weekly_minutes = 270.0
        if "weekly_minutes" in query and query["weekly_minutes"][-1].strip():
            raw_wm = query["weekly_minutes"][-1].strip()
            try:
                weekly_minutes = float(raw_wm)
            except ValueError as exc:
                raise _BadRequestError("Query parameter 'weekly_minutes' must be a number") from exc
            if not math.isfinite(weekly_minutes) or weekly_minutes <= 0.0:
                raise _BadRequestError("Query parameter 'weekly_minutes' must be > 0")

        try:
            status_data = sr_bridge.get_sr_status(
                self.server.error_log_path,
                weekly_minutes=weekly_minutes,
            )
        except sr_bridge.SRValidationError as exc:
            raise _BadRequestError(str(exc)) from exc
        except FileNotFoundError as exc:
            raise _NotFoundError(str(exc)) from exc

        self._send_json(HTTPStatus.OK, status_data, send_body=send_body)

    def _handle_sr_due(self, raw_query: str, *, send_body: bool) -> None:
        query = parse_qs(raw_query, keep_blank_values=True)

        limit = 20
        if "limit" in query and query["limit"][-1].strip():
            raw_limit = query["limit"][-1].strip()
            try:
                limit = int(raw_limit)
            except ValueError as exc:
                raise _BadRequestError("Query parameter 'limit' must be an integer") from exc
            if limit < 0:
                raise _BadRequestError("Query parameter 'limit' must be >= 0")

        part: str | None = None
        if "part" in query and query["part"][-1].strip():
            part = query["part"][-1].strip()

        try:
            due_data = sr_bridge.get_sr_due(
                self.server.error_log_path,
                limit=limit,
                part=part,
            )
        except sr_bridge.SRValidationError as exc:
            raise _BadRequestError(str(exc)) from exc
        except FileNotFoundError as exc:
            raise _NotFoundError(str(exc)) from exc

        self._send_json(HTTPStatus.OK, due_data, send_body=send_body)

    def _handle_sr_log(self) -> None:
        body = self._read_json_body()

        if "items" in body:
            raw_items = body["items"]
            if not isinstance(raw_items, list):
                raise _BadRequestError("Field 'items' must be a JSON array")
        else:
            raw_items = [body]

        validated_items: list[dict[str, Any]] = []
        for idx, raw_item in enumerate(raw_items):
            if not isinstance(raw_item, dict):
                raise _BadRequestError(f"Item at index {idx} must be a JSON object")

            item_id = raw_item.get("id")
            if not isinstance(item_id, str) or not item_id.strip():
                raise _BadRequestError(
                    f"Item at index {idx} requires non-empty string field 'id'"
                )

            result = raw_item.get("result")
            if not isinstance(result, str) or result.strip().lower() not in {"correct", "wrong"}:
                raise _BadRequestError(
                    f"Item at index {idx} requires 'result' to be 'correct' or 'wrong'"
                )

            optional_str_fields: dict[str, str | None] = {}
            for field in ("part", "chosen", "answer", "dang_cau", "de_bai", "cause"):
                val = raw_item.get(field)
                if val is not None and not isinstance(val, str):
                    raise _BadRequestError(
                        f"Item at index {idx} field '{field}' must be a string or null"
                    )
                optional_str_fields[field] = val

            part_val = optional_str_fields["part"]
            if part_val is not None and part_val.strip():
                try:
                    optional_str_fields["part"] = sr_bridge.normalize_part(part_val)
                except sr_bridge.SRValidationError as exc:
                    raise _BadRequestError(f"Item at index {idx}: {exc}") from exc

            sister = raw_item.get("sister", False)
            if not isinstance(sister, bool):
                raise _BadRequestError(
                    f"Item at index {idx} field 'sister' must be a boolean"
                )

            validated_items.append(
                {
                    "item_id": item_id.strip(),
                    "result": result.strip().lower(),
                    "part": optional_str_fields["part"],
                    "chosen": optional_str_fields["chosen"],
                    "answer": optional_str_fields["answer"],
                    "dang_cau": optional_str_fields["dang_cau"],
                    "de_bai": optional_str_fields["de_bai"],
                    "cause": optional_str_fields["cause"],
                    "sister": sister,
                }
            )

        outcomes: list[dict[str, Any]] = []
        for item in validated_items:
            try:
                outcome = sr_bridge.log_sr_result(
                    self.server.error_log_path,
                    item_id=item["item_id"],
                    result=item["result"],
                    part=item["part"],
                    chosen=item["chosen"],
                    answer=item["answer"],
                    dang_cau=item["dang_cau"],
                    de_bai=item["de_bai"],
                    cause=item["cause"],
                    sister=item["sister"],
                )
            except sr_bridge.SRValidationError as exc:
                raise _BadRequestError(str(exc)) from exc
            except FileNotFoundError as exc:
                raise _NotFoundError(str(exc)) from exc
            outcomes.append(outcome)

        self._send_json(
            HTTPStatus.OK,
            {"logged": len(outcomes), "outcomes": outcomes},
        )

    def _handle_generate_quick_drill(self) -> None:
        body = self._read_json_body()

        duration = body.get("duration_minutes", 10)
        if isinstance(duration, bool) or not isinstance(duration, int):
            raise _BadRequestError("Field 'duration_minutes' must be an integer")

        mode = body.get("mode", "balanced")
        if not isinstance(mode, str) or not mode.strip():
            raise _BadRequestError("Field 'mode' must be a non-empty string")

        part = body.get("part")
        if part is not None and (not isinstance(part, str) or not part.strip()):
            raise _BadRequestError("Field 'part' must be a non-empty string or null")

        parts_filter = body.get("parts")
        if parts_filter is not None:
            if not isinstance(parts_filter, list) or not all(
                isinstance(p, str) for p in parts_filter
            ):
                raise _BadRequestError("Field 'parts' must be an array of Part strings or null")

        count = body.get("count")
        if count is not None and (isinstance(count, bool) or not isinstance(count, int)):
            raise _BadRequestError("Field 'count' must be an integer or null")

        unit = body.get("unit")
        if unit is not None and (not isinstance(unit, str) or not unit.strip()):
            raise _BadRequestError("Field 'unit' must be 'questions' or 'groups' or null")

        passage_type = body.get("passage_type", "all")
        if passage_type is None:
            passage_type = "all"
        if not isinstance(passage_type, str) or not passage_type.strip():
            raise _BadRequestError("Field 'passage_type' must be 'all', 'single', or 'multi'")

        exclude_qids = body.get("exclude_qids")
        if exclude_qids is not None:
            if not isinstance(exclude_qids, list):
                raise _BadRequestError("Field 'exclude_qids' must be an array of QID strings or null")
            if len(exclude_qids) > analytics.MAX_EXCLUDE_QIDS:
                raise _BadRequestError(
                    f"Field 'exclude_qids' cannot exceed {analytics.MAX_EXCLUDE_QIDS} items"
                )
            if not all(isinstance(q, str) and q.strip() for q in exclude_qids):
                raise _BadRequestError("Every item in 'exclude_qids' must be a non-empty string")

        exclude_done = body.get("exclude_done", True)
        if not isinstance(exclude_done, bool):
            raise _BadRequestError("Field 'exclude_done' must be a boolean")

        seed = body.get("seed")
        if seed is not None and (isinstance(seed, bool) or not isinstance(seed, int)):
            raise _BadRequestError("Field 'seed' must be an integer or null")

        try:
            drill = analytics.generate_quick_drill(
                duration_minutes=duration,
                mode=mode,
                parts_filter=parts_filter,
                part=part,
                count=count,
                unit=unit,
                passage_type=passage_type,
                exclude_qids=exclude_qids,
                exclude_done=exclude_done,
                plan_dir=self.server.plan_dir,
                fallback_plan_dir=self.server.bundled_plan_dir,
                history_path=self.server.history_path,
                error_log_path=self.server.error_log_path,
                seed=seed,
            )
        except (ValueError, sr_bridge.SRValidationError) as exc:
            raise _BadRequestError(str(exc)) from exc

        self._send_json(HTTPStatus.OK, drill)

    def _handle_list_done_questions(self, raw_query: str, *, send_body: bool) -> None:
        qs = parse_qs(raw_query, keep_blank_values=False)
        status_val = (qs.get("status") or ["all"])[-1].strip() or "all"
        part_val = (qs.get("part") or [""])[-1].strip() or None
        topic_val = (qs.get("topic_key") or [""])[-1].strip() or None
        query_val = (qs.get("q") or [""])[-1].strip()
        sort_val = (qs.get("sort") or ["recent"])[-1].strip() or "recent"

        limit = 500
        if "limit" in qs and qs["limit"][-1].strip():
            try:
                limit = int(qs["limit"][-1].strip())
            except ValueError as exc:
                raise _BadRequestError("Query parameter 'limit' must be an integer") from exc

        offset = 0
        if "offset" in qs and qs["offset"][-1].strip():
            try:
                offset = int(qs["offset"][-1].strip())
            except ValueError as exc:
                raise _BadRequestError("Query parameter 'offset' must be an integer") from exc

        try:
            data = analytics.list_done_questions(
                status=status_val,
                part=part_val,
                topic_key=topic_val,
                query=query_val,
                sort=sort_val,
                limit=limit,
                offset=offset,
                plan_dir=self.server.plan_dir,
                history_path=self.server.history_path,
            )
        except (ValueError, sr_bridge.SRValidationError) as exc:
            raise _BadRequestError(str(exc)) from exc

        self._send_json(HTTPStatus.OK, data, send_body=send_body)

    def _handle_generate_done_drill(self) -> None:
        body = self._read_json_body()

        status_val = body.get("status", "wrong")
        if status_val is None:
            status_val = "wrong"
        if not isinstance(status_val, str) or not status_val.strip():
            raise _BadRequestError("Field 'status' must be 'all', 'wrong', 'ever_wrong', or 'correct'")

        part_val = body.get("part")
        if part_val is not None and (not isinstance(part_val, str) or not part_val.strip()):
            raise _BadRequestError("Field 'part' must be a non-empty string or null")

        topic_val = body.get("topic_key")
        if topic_val is not None and (not isinstance(topic_val, str) or not topic_val.strip()):
            raise _BadRequestError("Field 'topic_key' must be a non-empty string or null")

        qids_val = body.get("qids")
        if qids_val is not None:
            if not isinstance(qids_val, list) or not qids_val:
                raise _BadRequestError("Field 'qids' must be a non-empty array of QID strings or null")
            if len(qids_val) > analytics.MAX_DONE_DRILL_COUNT:
                raise _BadRequestError(
                    f"Field 'qids' cannot exceed {analytics.MAX_DONE_DRILL_COUNT} items"
                )
            if not all(isinstance(q, str) and q.strip() for q in qids_val):
                raise _BadRequestError("Every item in 'qids' must be a non-empty string")

        count_val = body.get("count")
        if count_val is not None and (isinstance(count_val, bool) or not isinstance(count_val, int)):
            raise _BadRequestError("Field 'count' must be an integer or null")

        order_val = body.get("order", "wrong_first")
        if order_val is None:
            order_val = "wrong_first"
        if not isinstance(order_val, str) or not order_val.strip():
            raise _BadRequestError("Field 'order' must be a non-empty string")

        seed_val = body.get("seed")
        if seed_val is not None and (isinstance(seed_val, bool) or not isinstance(seed_val, int)):
            raise _BadRequestError("Field 'seed' must be an integer or null")

        try:
            drill = analytics.generate_done_drill(
                status=status_val,
                part=part_val,
                topic_key=topic_val,
                qids=qids_val,
                count=count_val,
                order=order_val,
                plan_dir=self.server.plan_dir,
                fallback_plan_dir=self.server.bundled_plan_dir,
                history_path=self.server.history_path,
                seed=seed_val,
            )
        except (ValueError, sr_bridge.SRValidationError) as exc:
            raise _BadRequestError(str(exc)) from exc

        self._send_json(HTTPStatus.OK, drill)

    def _handle_grade_quick_drill(self) -> None:
        body = self._read_json_body()

        raw_items = body.get("items")
        if not isinstance(raw_items, list) or not raw_items:
            raise _BadRequestError("Field 'items' is required and must be a non-empty array")
        if len(raw_items) > analytics.MAX_GRADE_ITEMS:
            raise _BadRequestError(
                f"Field 'items' cannot exceed {analytics.MAX_GRADE_ITEMS} questions"
            )

        validated_items: list[dict[str, str]] = []
        seen_pairs: set[tuple[str, str]] = set()
        for idx, item in enumerate(raw_items):
            if not isinstance(item, dict):
                raise _BadRequestError(f"Item at index {idx} must be an object")
            qid = item.get("qid")
            src = item.get("source_pack")
            if not isinstance(qid, str) or not qid.strip():
                raise _BadRequestError(f"Item at index {idx} requires non-empty string 'qid'")
            if not isinstance(src, str) or not src.strip():
                raise _BadRequestError(
                    f"Item at index {idx} requires non-empty string 'source_pack'"
                )
            safe_src = _validate_safe_segment(src.strip(), f"items[{idx}].source_pack")
            pair = (safe_src, qid.strip())
            if pair in seen_pairs:
                raise _BadRequestError(f"Duplicate item at index {idx}: {safe_src}/{qid.strip()}")
            seen_pairs.add(pair)
            validated_items.append({"qid": qid.strip(), "source_pack": safe_src})

        if "answers" not in body or not isinstance(body["answers"], dict):
            raise _BadRequestError("Field 'answers' is required and must be an object")

        validated_answers: dict[str, str] = {}
        for qid, choice in body["answers"].items():
            if not isinstance(qid, str) or not qid.strip():
                raise _BadRequestError("Every key in 'answers' must be a non-empty string")
            if not isinstance(choice, str):
                raise _BadRequestError(f"Answer for question '{qid}' must be a string")
            validated_answers[qid] = choice

        raw_timings = body.get("timings")
        timings: dict[str, float] | None = None
        if raw_timings is not None:
            if not isinstance(raw_timings, dict):
                raise _BadRequestError("Field 'timings' must be an object or null")
            timings = {}
            for qid, seconds in raw_timings.items():
                if not isinstance(qid, str) or not qid.strip():
                    raise _BadRequestError("Every key in 'timings' must be a non-empty string")
                if (
                    isinstance(seconds, bool)
                    or not isinstance(seconds, (int, float))
                    or not math.isfinite(float(seconds))
                    or float(seconds) < 0.0
                ):
                    raise _BadRequestError(
                        f"Timing for question '{qid}' must be a finite number >= 0"
                    )
                timings[qid] = float(seconds)

        title = body.get("title")
        if title is not None:
            if not isinstance(title, str) or len(title) > 240:
                raise _BadRequestError("Field 'title' must be a string (<= 240 chars) or null")

        duration_minutes = body.get("duration_minutes")
        if duration_minutes is not None and (
            isinstance(duration_minutes, bool)
            or not isinstance(duration_minutes, int)
            or not (1 <= duration_minutes <= 240)
        ):
            raise _BadRequestError("Field 'duration_minutes' must be an integer (1..240) or null")

        mode = body.get("mode")
        if mode is not None and (not isinstance(mode, str) or len(mode) > 40):
            raise _BadRequestError("Field 'mode' must be a string (<= 40 chars) or null")

        part = body.get("part")
        if part is not None and (not isinstance(part, str) or not part.strip()):
            raise _BadRequestError("Field 'part' must be a non-empty string or null")

        try:
            graded = analytics.grade_quick_drill(
                items=validated_items,
                answers=validated_answers,
                timings=timings,
                title=title or "Luyện nhanh",
                duration_minutes=duration_minutes,
                mode=mode,
                part=part,
                plan_dir=self.server.plan_dir,
                history_path=self.server.history_path,
                error_log_path=self.server.error_log_path,
            )
        except (FileNotFoundError, KeyError) as exc:
            raise _NotFoundError(_format_not_found_message(exc, "Quick drill source not found")) from exc
        except ValueError as exc:
            raise _BadRequestError(str(exc)) from exc

        self._send_json(HTTPStatus.OK, graded)

    def _handle_analytics(self, *, send_body: bool) -> None:
        data = analytics.build_analytics(
            plan_dir=self.server.plan_dir,
            history_path=self.server.history_path,
            error_log_path=self.server.error_log_path,
        )
        self._send_json(HTTPStatus.OK, data, send_body=send_body)

    # ------------------------------------------------------------------
    # Vocabulary endpoints (/api/vocab/*)
    # ------------------------------------------------------------------

    def _handle_vocab_overview(self, *, send_body: bool) -> None:
        data = vocab.get_overview(self.server.vocab_path)
        self._send_json(HTTPStatus.OK, data, send_body=send_body)

    def _handle_vocab_settings(self) -> None:
        body = self._read_json_body()
        try:
            updated = vocab.update_settings(body, vocab_path=self.server.vocab_path)
        except ValueError as exc:
            raise _BadRequestError(str(exc)) from exc
        self._send_json(HTTPStatus.OK, updated)

    def _handle_vocab_create_set(self) -> None:
        body = self._read_json_body()
        try:
            created = vocab.create_set(
                title=body.get("title"),
                description=body.get("description", ""),
                emoji=body.get("emoji", "📚"),
                folder=body.get("folder", ""),
                vocab_path=self.server.vocab_path,
            )
        except ValueError as exc:
            raise _BadRequestError(str(exc)) from exc
        self._send_json(HTTPStatus.CREATED, {"set": created})

    def _handle_vocab_update_set(self, set_id: str) -> None:
        body = self._read_json_body()
        try:
            updated = vocab.update_set(set_id, body, vocab_path=self.server.vocab_path)
        except KeyError as exc:
            raise _NotFoundError(_format_not_found_message(exc, f"Set not found: {set_id}")) from exc
        except ValueError as exc:
            raise _BadRequestError(str(exc)) from exc
        self._send_json(HTTPStatus.OK, {"set": updated})

    def _handle_vocab_delete_set(self, set_id: str) -> None:
        try:
            deleted = vocab.delete_set(set_id, vocab_path=self.server.vocab_path)
        except KeyError as exc:
            raise _NotFoundError(_format_not_found_message(exc, f"Set not found: {set_id}")) from exc
        except ValueError as exc:
            raise _BadRequestError(str(exc)) from exc
        self._send_json(HTTPStatus.OK, deleted)

    def _handle_vocab_list_words(self, raw_query: str, *, send_body: bool) -> None:
        qs = parse_qs(raw_query, keep_blank_values=False)
        set_id = (qs.get("set_id") or [""])[0].strip() or None
        status = (qs.get("status") or ["all"])[0].strip() or "all"
        query = (qs.get("q") or [""])[0].strip()
        raw_lvl = (qs.get("srs_level") or [""])[0].strip()
        srs_level: int | None = None
        if raw_lvl:
            try:
                srs_level = int(raw_lvl)
            except ValueError as exc:
                raise _BadRequestError("Query parameter 'srs_level' must be an integer 0..5") from exc
            if not (0 <= srs_level <= 5):
                raise _BadRequestError("Query parameter 'srs_level' must be between 0 and 5")

        try:
            data = vocab.list_words(
                set_id=set_id,
                status=status,
                srs_level=srs_level,
                query=query,
                vocab_path=self.server.vocab_path,
            )
        except KeyError as exc:
            raise _NotFoundError(_format_not_found_message(exc, "Set not found")) from exc
        except ValueError as exc:
            raise _BadRequestError(str(exc)) from exc
        self._send_json(HTTPStatus.OK, data, send_body=send_body)

    def _handle_vocab_add_word(self) -> None:
        body = self._read_json_body()
        try:
            res = vocab.add_word(
                set_id=body.get("set_id"),
                word=body.get("word"),
                meaning=body.get("meaning"),
                phonetic=body.get("phonetic", ""),
                pos=body.get("pos", ""),
                example=body.get("example", ""),
                note=body.get("note", ""),
                mastered=body.get("mastered", False),
                srs_level=body.get("srs_level", 0),
                source=body.get("source", "manual"),
                vocab_path=self.server.vocab_path,
            )
        except KeyError as exc:
            raise _NotFoundError(_format_not_found_message(exc, "Set not found")) from exc
        except ValueError as exc:
            raise _BadRequestError(str(exc)) from exc
        status_code = HTTPStatus.CREATED if res.get("status") == "added" else HTTPStatus.OK
        self._send_json(status_code, res)

    def _handle_vocab_update_word(self, word_id: str) -> None:
        body = self._read_json_body()
        try:
            updated = vocab.update_word(word_id, body, vocab_path=self.server.vocab_path)
        except KeyError as exc:
            raise _NotFoundError(_format_not_found_message(exc, f"Word not found: {word_id}")) from exc
        except ValueError as exc:
            raise _BadRequestError(str(exc)) from exc
        self._send_json(HTTPStatus.OK, {"word": updated})

    def _handle_vocab_delete_word(self, word_id: str) -> None:
        try:
            deleted = vocab.delete_word(word_id, vocab_path=self.server.vocab_path)
        except KeyError as exc:
            raise _NotFoundError(_format_not_found_message(exc, f"Word not found: {word_id}")) from exc
        except ValueError as exc:
            raise _BadRequestError(str(exc)) from exc
        self._send_json(HTTPStatus.OK, deleted)

    def _handle_vocab_import(self) -> None:
        body = self._read_json_body()
        try:
            res = vocab.import_vocab(
                fmt=str(body.get("format") or "csv").strip().lower(),
                content=body.get("content"),
                items=body.get("items"),
                set_id=body.get("set_id") or None,
                new_set_title=body.get("new_set_title") or None,
                new_set_emoji=body.get("new_set_emoji", "📚"),
                new_set_description=body.get("new_set_description", ""),
                source=body.get("source", "import"),
                vocab_path=self.server.vocab_path,
            )
        except KeyError as exc:
            raise _NotFoundError(_format_not_found_message(exc, "Set not found")) from exc
        except ValueError as exc:
            raise _BadRequestError(str(exc)) from exc
        self._send_json(HTTPStatus.OK, res)

    def _handle_vocab_export(self, raw_query: str, *, send_body: bool) -> None:
        qs = parse_qs(raw_query, keep_blank_values=False)
        fmt = (qs.get("format") or ["csv"])[0].strip().lower()
        set_id = (qs.get("set_id") or [""])[0].strip() or None
        try:
            payload, content_type, dl_name = vocab.export_vocab(
                fmt=fmt,
                set_id=set_id,
                vocab_path=self.server.vocab_path,
            )
        except KeyError as exc:
            raise _NotFoundError(_format_not_found_message(exc, "Set not found")) from exc
        except ValueError as exc:
            raise _BadRequestError(str(exc)) from exc
        self._send_bytes(
            HTTPStatus.OK,
            payload,
            content_type,
            extra_headers={"Content-Disposition": f'attachment; filename="{dl_name}"'},
            no_store=True,
            send_body=send_body,
        )

    def _handle_vocab_adopt_roadmap(self, roadmap_id: str) -> None:
        self._drain_optional_body()
        try:
            res = vocab.adopt_roadmap_set(
                roadmap_id,
                plan_dir=self.server.plan_dir,
                vocab_path=self.server.vocab_path,
            )
        except KeyError as exc:
            raise _NotFoundError(_format_not_found_message(exc, f"Roadmap not found: {roadmap_id}")) from exc
        except ValueError as exc:
            raise _BadRequestError(str(exc)) from exc
        self._send_json(HTTPStatus.OK, res)

    def _handle_vocab_session_start(self) -> None:
        body = self._read_json_body()
        word_ids = body.get("word_ids")
        if word_ids is not None and not isinstance(word_ids, list):
            raise _BadRequestError("Field 'word_ids' must be a list of strings or null")
        try:
            session = vocab.start_session(
                mode=str(body.get("mode") or "flashcard").strip().lower(),
                set_id=str(body.get("set_id") or "all").strip(),
                status_filter=str(body.get("status_filter") or "unmastered").strip().lower(),
                order=str(body.get("order") or "random").strip().lower(),
                count=body.get("count", 20),
                quiz_submode=str(body.get("quiz_submode") or "en_to_vi").strip().lower(),
                special_submode=str(body.get("special_submode") or "mixed").strip().lower(),
                word_ids=word_ids,
                vocab_path=self.server.vocab_path,
            )
        except KeyError as exc:
            raise _NotFoundError(_format_not_found_message(exc, "Set not found")) from exc
        except ValueError as exc:
            raise _BadRequestError(str(exc)) from exc
        self._send_json(HTTPStatus.OK, session)

    def _handle_vocab_session_submit(self) -> None:
        body = self._read_json_body()
        try:
            summary = vocab.submit_session(
                mode=str(body.get("mode") or "").strip().lower(),
                results=body.get("results"),
                set_id=str(body.get("set_id") or "all").strip(),
                submode=str(body.get("submode") or "").strip(),
                duration_seconds=body.get("duration_seconds", 0),
                vocab_path=self.server.vocab_path,
            )
        except KeyError as exc:
            raise _NotFoundError(_format_not_found_message(exc, "Word or set not found")) from exc
        except ValueError as exc:
            raise _BadRequestError(str(exc)) from exc
        self._send_json(HTTPStatus.OK, summary)

    def _handle_vocab_lookup(self, raw_query: str, *, send_body: bool) -> None:
        qs = parse_qs(raw_query, keep_blank_values=False)
        term = (qs.get("term") or [""])[0].strip()
        try:
            data = vocab.lookup_word_hint(
                term,
                vocab_path=self.server.vocab_path,
                plan_dir=self.server.plan_dir,
            )
        except ValueError as exc:
            raise _BadRequestError(str(exc)) from exc
        self._send_json(HTTPStatus.OK, data, send_body=send_body)

    def _handle_vocab_translate(self) -> None:
        body = self._read_json_body()
        source_lang = body.get("source_lang", "auto")
        target_lang = body.get("target_lang", "auto")
        allow_online = body.get("allow_online", True)
        force_online = body.get("force_online", False)
        if source_lang is not None and not isinstance(source_lang, str):
            raise _BadRequestError("Field 'source_lang' must be a string")
        if target_lang is not None and not isinstance(target_lang, str):
            raise _BadRequestError("Field 'target_lang' must be a string")
        if not isinstance(allow_online, bool):
            raise _BadRequestError("Field 'allow_online' must be a boolean")
        if not isinstance(force_online, bool):
            raise _BadRequestError("Field 'force_online' must be a boolean")
        try:
            data = translator.translate_text(
                body.get("text"),
                source_lang=source_lang or "auto",
                target_lang=target_lang or "auto",
                allow_online=allow_online,
                force_online=force_online,
                vocab_path=self.server.vocab_path,
                plan_dir=self.server.plan_dir,
                cache_path=self.server.vocab_path.parent / translator.CACHE_FILENAME,
            )
        except ValueError as exc:
            raise _BadRequestError(str(exc)) from exc
        self._send_json(HTTPStatus.OK, data)

    def _handle_vocab_quick_add(self) -> None:
        body = self._read_json_body()
        try:
            res = vocab.quick_add_word(
                word=body.get("word"),
                meaning=body.get("meaning", ""),
                phonetic=body.get("phonetic", ""),
                pos=body.get("pos", ""),
                example=body.get("example", ""),
                note=body.get("note", ""),
                set_id=body.get("set_id") or None,
                vocab_path=self.server.vocab_path,
                plan_dir=self.server.plan_dir,
            )
        except KeyError as exc:
            raise _NotFoundError(_format_not_found_message(exc, "Set not found")) from exc
        except ValueError as exc:
            raise _BadRequestError(str(exc)) from exc
        status_code = HTTPStatus.CREATED if res.get("status") == "added" else HTTPStatus.OK
        self._send_json(status_code, res)

    def _handle_backup_export(self, *, send_body: bool) -> None:
        bundle, filename = backup.export_backup(
            history_path=self.server.history_path,
            error_log_path=self.server.error_log_path,
            vocab_path=self.server.vocab_path,
        )
        encoded = (json.dumps(bundle, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
        self._send_bytes(
            HTTPStatus.OK,
            encoded,
            "application/json; charset=utf-8",
            extra_headers={"Content-Disposition": f'attachment; filename="{filename}"'},
            no_store=True,
            send_body=send_body,
        )

    def _handle_backup_import(self) -> None:
        body = self._read_json_body()
        raw_bundle = body.get("backup") if isinstance(body.get("backup"), dict) else body
        mode = body.get("mode", "merge")
        dry_run = body.get("dry_run", True)
        try:
            result = backup.import_backup(
                raw_bundle,
                history_path=self.server.history_path,
                error_log_path=self.server.error_log_path,
                vocab_path=self.server.vocab_path,
                mode=mode,
                dry_run=dry_run,
            )
        except ValueError as exc:
            raise _BadRequestError(str(exc)) from exc
        self._send_json(HTTPStatus.OK, result)

    def _handle_vocab_auto_extract(self) -> None:
        body = self._read_json_body()
        auto_save = body.get("auto_save", True)
        include_correct = body.get("include_correct", False)
        if not isinstance(auto_save, bool) or not isinstance(include_correct, bool):
            raise _BadRequestError("Fields 'auto_save' and 'include_correct' must be booleans")
        try:
            res = vocab.auto_extract_from_graded(
                items=body.get("items"),
                auto_save=auto_save,
                include_correct=include_correct,
                set_id=body.get("set_id") or None,
                vocab_path=self.server.vocab_path,
                plan_dir=self.server.plan_dir,
            )
        except KeyError as exc:
            raise _NotFoundError(_format_not_found_message(exc, "Set not found")) from exc
        except ValueError as exc:
            raise _BadRequestError(str(exc)) from exc
        self._send_json(HTTPStatus.OK, res)

    def _handle_sync_update_config(self) -> None:
        body = self._read_json_body()
        try:
            updated = cloud_sync.update_config(self.server.sync_config_path, body)
        except ValueError as exc:
            raise _BadRequestError(str(exc)) from exc
        self._send_json(HTTPStatus.OK, updated)

    def _handle_sync_now(self) -> None:
        self._drain_optional_body()
        try:
            res = cloud_sync.sync_now(
                config_path=self.server.sync_config_path,
                history_path=self.server.history_path,
                error_log_path=self.server.error_log_path,
                vocab_path=self.server.vocab_path,
            )
        except cloud_sync.SyncError as exc:
            raise _HTTPError(exc.status_code, exc.message) from exc
        self._send_json(HTTPStatus.OK, res)

    def _handle_ota_check(self) -> None:
        self._drain_optional_body()
        try:
            res = ota_updater.check_update(
                bundled_static_dir=self.server.static_dir,
                override_static_dir=self.server.override_static_dir,
                override_runtime_dir=self.server.override_runtime_dir,
                bundled_plan_dir=self.server.bundled_plan_dir,
                bundle_root=runtime_paths.get_bundle_root(),
                state_path=self.server.ota_state_path,
                sync_config_path=self.server.sync_config_path,
            )
        except (ota_updater.OtaError, ValueError) as exc:
            status = exc.status_code if isinstance(exc, ota_updater.OtaError) else HTTPStatus.BAD_REQUEST
            raise _HTTPError(status, str(exc)) from exc
        if isinstance(res.get("status"), dict):
            res["status"]["restart_supported"] = self.server.on_restart_requested is not None
        self._send_json(HTTPStatus.OK, res)

    def _handle_ota_apply(self) -> None:
        self._drain_optional_body()
        try:
            res = ota_updater.apply_update(
                bundled_static_dir=self.server.static_dir,
                override_static_dir=self.server.override_static_dir,
                override_runtime_dir=self.server.override_runtime_dir,
                bundled_plan_dir=self.server.bundled_plan_dir,
                bundle_root=runtime_paths.get_bundle_root(),
                state_path=self.server.ota_state_path,
                sync_config_path=self.server.sync_config_path,
            )
        except (ota_updater.OtaError, ValueError) as exc:
            status = exc.status_code if isinstance(exc, ota_updater.OtaError) else HTTPStatus.BAD_REQUEST
            raise _HTTPError(status, str(exc)) from exc
        if isinstance(res.get("status"), dict):
            res["status"]["restart_supported"] = self.server.on_restart_requested is not None
        self._send_json(HTTPStatus.OK, res)

    def _handle_ota_rollback(self) -> None:
        self._drain_optional_body()
        res = ota_updater.rollback_update(
            bundled_static_dir=self.server.static_dir,
            override_static_dir=self.server.override_static_dir,
            override_runtime_dir=self.server.override_runtime_dir,
            bundled_plan_dir=self.server.bundled_plan_dir,
            bundle_root=runtime_paths.get_bundle_root(),
            state_path=self.server.ota_state_path,
        )
        if isinstance(res.get("status"), dict):
            res["status"]["restart_supported"] = self.server.on_restart_requested is not None
        self._send_json(HTTPStatus.OK, res)

    def _handle_ota_restart(self) -> None:
        self._drain_optional_body()
        cb = self.server.on_restart_requested
        if cb is None:
            raise _BadRequestError(
                "Môi trường này không hỗ trợ tự khởi động lại — vui lòng tắt và mở lại ứng dụng."
            )
        self._send_json(HTTPStatus.OK, {"ok": True, "restarting": True})
        timer = threading.Timer(0.15, cb)
        timer.daemon = True
        timer.start()


def create_server(
    host: str = "127.0.0.1",
    port: int = 8765,
    plan_dir: Path | None = None,
    bundled_plan_dir: Path | None = None,
    error_log_path: Path | None = None,
    history_path: Path | None = None,
    vocab_path: Path | None = None,
    sync_config_path: Path | None = None,
    override_static_dir: Path | None = None,
    override_runtime_dir: Path | None = None,
    ota_state_path: Path | None = None,
    on_restart_requested: Callable[[], None] | None = None,
) -> ThreadingHTTPServer:
    """Create and bind a configured ThreadingHTTPServer for the TOEIC Web App."""
    if not isinstance(host, str) or not host.strip():
        raise ValueError("host must be a non-empty string")
    if isinstance(port, bool) or not isinstance(port, int) or not (0 <= port <= 65535):
        raise ValueError("port must be an integer between 0 and 65535")

    resolved_plan_dir = (
        Path(plan_dir).resolve()
        if plan_dir is not None
        else runtime_paths.get_default_plan_dir()
    )
    resolved_bundled_plan = (
        Path(bundled_plan_dir).resolve()
        if bundled_plan_dir is not None
        else resolved_plan_dir
    )
    resolved_error_log = (
        Path(error_log_path).resolve()
        if error_log_path is not None
        else sr_bridge.DEFAULT_ERROR_LOG.resolve()
    )
    resolved_history = (
        Path(history_path).resolve()
        if history_path is not None
        else analytics.DEFAULT_HISTORY_PATH.resolve()
    )
    resolved_vocab = (
        Path(vocab_path).resolve()
        if vocab_path is not None
        else vocab.DEFAULT_VOCAB_PATH.resolve()
    )
    static_dir = runtime_paths.get_static_dir()

    resolved_sync_config = (
        Path(sync_config_path).resolve()
        if sync_config_path is not None
        else (resolved_history.parent / "sync_config.json").resolve()
    )
    resolved_ota_state = (
        Path(ota_state_path).resolve()
        if ota_state_path is not None
        else (resolved_history.parent / "ota_state.json").resolve()
    )

    return ToeicHTTPServer(
        (host.strip(), port),
        ToeicRequestHandler,
        plan_dir=resolved_plan_dir,
        bundled_plan_dir=resolved_bundled_plan,
        error_log_path=resolved_error_log,
        static_dir=static_dir,
        history_path=resolved_history,
        vocab_path=resolved_vocab,
        sync_config_path=resolved_sync_config,
        override_static_dir=override_static_dir,
        override_runtime_dir=override_runtime_dir,
        ota_state_path=resolved_ota_state,
        on_restart_requested=on_restart_requested,
    )
