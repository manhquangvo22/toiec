"""Private GitHub Gist 2-way smart-merge cloud sync for TOEIC Study (Linux <-> Windows <-> Android).

Pure Python 3.12 standard library (uses ``certifi`` when available on Android Chaquopy,
with automatic fallback to Android/system TLS trust stores).

Security guarantees:
- Credentials live exclusively in ``sync_config.json`` (mode 0600 on POSIX), NEVER inside
  exported backup bundles or packaged application assets.
- Public config endpoints mask tokens and never echo raw secrets.
- Every created Gist is strictly private (``public: false``).
- Remote bundles pass through ``backup.import_backup(..., mode="merge")`` with full schema,
  checksum, and atomic rollback guarantees so parallel offline study on multiple devices
  never loses progress.
"""

from __future__ import annotations

import gzip
import http.client
import io
import json
import os
import platform
import re
import ssl
import threading
import time
import urllib.error
import urllib.request
import zlib
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, TypeVar
from urllib.parse import urlsplit

from . import backup, runtime_paths

DEFAULT_GITHUB_API_BASE = "https://api.github.com"
SYNC_GIST_FILENAME = "toeic-study-sync-v1.json"
SYNC_GIST_DESCRIPTION = "TOEIC Study Private Sync (study_history + error_log + vocab_data)"
MAX_REMOTE_BYTES = 10 * 1024 * 1024  # 10 MiB
DEFAULT_TIMEOUT_SECONDS = 45.0
DEFAULT_HTTP_RETRIES = 3

_ErrT = TypeVar("_ErrT", bound=Exception)

_GIST_ID_RE = re.compile(r"^[A-Za-z0-9]{8,64}$")
_CONTROL_CHAR_RE = re.compile(r"[\r\n\x00-\x1f\x7f]")
_ALLOWED_RAW_HOSTS = frozenset({"gist.githubusercontent.com", "raw.githubusercontent.com"})

_SYNC_LOCK = threading.RLock()


class SyncError(Exception):
    """Structured error raised by cloud sync operations."""

    def __init__(self, message: str, *, status_code: int = 502) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _default_device_name() -> str:
    if os.environ.get("ANDROID_ROOT") or os.environ.get("ANDROID_DATA"):
        return "Android"
    sys_name = platform.system().strip()
    if sys_name == "Windows":
        return "Windows"
    if sys_name == "Darwin":
        return "macOS"
    return sys_name or "Linux"


def mask_token(token: str) -> str:
    clean = (token or "").strip()
    if not clean:
        return ""
    if len(clean) <= 8:
        return "••••" + clean[-2:]
    prefix = "github_pat_" if clean.startswith("github_pat_") else clean[:4]
    return f"{prefix}••••{clean[-4:]}"


def _build_ssl_context() -> ssl.SSLContext:
    """Build a verified TLS context that works on Linux, Windows, macOS, and Android Chaquopy."""
    try:
        import certifi  # type: ignore[import-not-found]

        return ssl.create_default_context(cafile=certifi.where())
    except ImportError:
        pass

    for android_ca_dir in (
        "/apex/com.android.conscrypt/cacerts",
        "/system/etc/security/cacerts",
    ):
        if os.path.isdir(android_ca_dir):
            return ssl.create_default_context(capath=android_ca_dir)
    return ssl.create_default_context()


def _default_config_dict() -> dict[str, Any]:
    return {
        "version": 1,
        "provider": "github_gist",
        "token": "",
        "gist_id": "",
        "device_name": _default_device_name(),
        "last_sync_at": None,
        "last_sync_status": "",
        "last_sync_action": "",
        "last_sync_summary": None,
        "last_error": "",
    }


def _load_raw_config(config_path: Path) -> dict[str, Any]:
    cfg = _default_config_dict()
    path = Path(config_path)
    if not path.is_file():
        return cfg
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return cfg
    if not isinstance(raw, dict):
        return cfg
    for key in cfg:
        if key in raw:
            cfg[key] = raw[key]
    if not isinstance(cfg.get("token"), str):
        cfg["token"] = ""
    if not isinstance(cfg.get("gist_id"), str):
        cfg["gist_id"] = ""
    if not isinstance(cfg.get("device_name"), str) or not cfg["device_name"].strip():
        cfg["device_name"] = _default_device_name()
    return cfg


def _save_raw_config(config_path: Path, cfg: dict[str, Any]) -> None:
    runtime_paths.atomic_write_json(Path(config_path), cfg, chmod_mode=0o600)


def sanitize_public_config(cfg: dict[str, Any]) -> dict[str, Any]:
    """Return a frontend-safe view of sync configuration without exposing the raw token."""
    token = str(cfg.get("token") or "").strip()
    return {
        "provider": "github_gist",
        "configured": bool(token),
        "token_masked": mask_token(token),
        "gist_id": str(cfg.get("gist_id") or "").strip(),
        "device_name": str(cfg.get("device_name") or _default_device_name()).strip(),
        "last_sync_at": cfg.get("last_sync_at"),
        "last_sync_status": str(cfg.get("last_sync_status") or ""),
        "last_sync_action": str(cfg.get("last_sync_action") or ""),
        "last_sync_summary": cfg.get("last_sync_summary"),
        "last_error": str(cfg.get("last_error") or ""),
    }


def get_public_config(config_path: Path) -> dict[str, Any]:
    with _SYNC_LOCK:
        return sanitize_public_config(_load_raw_config(config_path))


def update_config(
    config_path: Path,
    payload: dict[str, Any],
) -> dict[str, Any]:
    """Validate and persist sync configuration (token, gist_id, device_name)."""
    if not isinstance(payload, dict):
        raise ValueError("Payload cấu hình đồng bộ phải là JSON object")

    with _SYNC_LOCK:
        cfg = _load_raw_config(config_path)

        if payload.get("clear_token") is True:
            cfg["token"] = ""
            cfg["last_sync_status"] = ""
            cfg["last_error"] = ""
        elif "token" in payload and payload["token"] is not None:
            raw_token = payload["token"]
            if not isinstance(raw_token, str):
                raise ValueError("Field 'token' phải là chuỗi ký tự")
            clean_token = raw_token.strip()
            if clean_token:
                if _CONTROL_CHAR_RE.search(clean_token) or " " in clean_token:
                    raise ValueError("Token chứa ký tự không hợp lệ (không được có khoảng trắng hoặc xuống dòng)")
                if len(clean_token) < 10 or len(clean_token) > 256:
                    raise ValueError("Độ dài GitHub token không hợp lệ (10–256 ký tự)")
                cfg["token"] = clean_token

        if "gist_id" in payload and payload["gist_id"] is not None:
            raw_gid = payload["gist_id"]
            if not isinstance(raw_gid, str):
                raise ValueError("Field 'gist_id' phải là chuỗi ký tự")
            clean_gid = raw_gid.strip()
            if clean_gid and not _GIST_ID_RE.fullmatch(clean_gid):
                raise ValueError("Gist ID không hợp lệ (chỉ gồm chữ/số dài 8–64 ký tự hoặc để trống)")
            cfg["gist_id"] = clean_gid

        if "device_name" in payload and payload["device_name"] is not None:
            raw_dev = payload["device_name"]
            if not isinstance(raw_dev, str):
                raise ValueError("Field 'device_name' phải là chuỗi ký tự")
            clean_dev = _CONTROL_CHAR_RE.sub("", raw_dev).strip()[:60]
            cfg["device_name"] = clean_dev or _default_device_name()

        _save_raw_config(config_path, cfg)
        return sanitize_public_config(cfg)


def clear_config(config_path: Path) -> dict[str, Any]:
    """Disconnect cloud sync by removing saved token and gist_id."""
    with _SYNC_LOCK:
        cfg = _default_config_dict()
        _save_raw_config(config_path, cfg)
        return sanitize_public_config(cfg)


def _is_connection_refused(exc: BaseException) -> bool:
    if isinstance(exc, ConnectionRefusedError):
        return True
    reason = getattr(exc, "reason", None)
    return isinstance(reason, ConnectionRefusedError)


def _read_http_response_bytes(
    resp: Any,
    *,
    max_bytes: int,
    error_cls: type[_ErrT],
    too_large_msg: str,
) -> bytes:
    """Read an HTTP response completely, verify Content-Length, and safely decompress gzip."""
    expected_cl: int | None = None
    raw_cl = resp.headers.get("Content-Length") if getattr(resp, "headers", None) is not None else None
    if isinstance(raw_cl, str) and raw_cl.strip():
        try:
            parsed_cl = int(raw_cl.strip())
            if parsed_cl >= 0:
                expected_cl = parsed_cl
        except ValueError:
            expected_cl = None

    if expected_cl is not None and expected_cl > max_bytes:
        raise error_cls(too_large_msg, status_code=502)

    chunks: list[bytes] = []
    wire_len = 0
    while True:
        piece = resp.read(65536)
        if not piece:
            break
        wire_len += len(piece)
        if wire_len > max_bytes:
            raise error_cls(too_large_msg, status_code=502)
        chunks.append(piece)

    raw = b"".join(chunks)
    if expected_cl is not None and len(raw) < expected_cl:
        raise http.client.IncompleteRead(raw, expected_cl - len(raw))

    content_encoding = ""
    if getattr(resp, "headers", None) is not None:
        content_encoding = str(resp.headers.get("Content-Encoding") or "").strip().lower()

    if content_encoding in {"gzip", "x-gzip"}:
        try:
            with gzip.GzipFile(fileobj=io.BytesIO(raw), mode="rb") as gz:
                out_chunks: list[bytes] = []
                out_len = 0
                while True:
                    piece = gz.read(65536)
                    if not piece:
                        break
                    out_len += len(piece)
                    if out_len > max_bytes:
                        raise error_cls(too_large_msg, status_code=502)
                    out_chunks.append(piece)
                return b"".join(out_chunks)
        except error_cls:
            raise
        except (EOFError, OSError, zlib.error) as exc:
            raise http.client.IncompleteRead(raw) from exc

    return raw


def _github_request(
    method: str,
    url: str,
    *,
    token: str,
    body: dict[str, Any] | None = None,
    timeout: float = DEFAULT_TIMEOUT_SECONDS,
    ssl_context: ssl.SSLContext | None = None,
) -> tuple[int, Any]:
    headers = {
        "Accept": "application/vnd.github+json",
        "Accept-Encoding": "gzip",
        "Authorization": f"Bearer {token}",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "TOEIC-Study-Sync/1.0",
    }
    data_bytes: bytes | None = None
    if body is not None:
        data_bytes = json.dumps(body, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        headers["Content-Type"] = "application/json; charset=utf-8"

    is_https = urlsplit(url).scheme.lower() == "https"
    ctx = (ssl_context or _build_ssl_context()) if is_https else None
    max_attempts = DEFAULT_HTTP_RETRIES if method.upper() in {"GET", "PATCH"} else 1

    last_net_err: BaseException | None = None
    for attempt in range(max_attempts):
        req = urllib.request.Request(url, data=data_bytes, headers=headers, method=method)
        try:
            with urllib.request.urlopen(req, timeout=timeout, context=ctx) as resp:
                raw = _read_http_response_bytes(
                    resp,
                    max_bytes=MAX_REMOTE_BYTES,
                    error_cls=SyncError,
                    too_large_msg="Dữ liệu từ GitHub Gist vượt quá giới hạn 10 MB",
                )
                text = raw.decode("utf-8")
                parsed = json.loads(text) if text.strip() else {}
                return int(resp.status), parsed
        except urllib.error.HTTPError as exc:
            code = int(exc.code)
            exc.close()
            if code == 401:
                raise SyncError(
                    "GitHub Token không hợp lệ hoặc đã hết hạn. Vui lòng cập nhật lại token.",
                    status_code=401,
                ) from exc
            if code == 403:
                raise SyncError(
                    "GitHub từ chối quyền truy cập (hãy chắc chắn Token có quyền 'gist').",
                    status_code=403,
                ) from exc
            if code == 404:
                raise SyncError(
                    "Không tìm thấy Gist đồng bộ trên GitHub (có thể Gist ID sai hoặc đã bị xóa; hãy xóa Gist ID để tự tìm/tạo mới).",
                    status_code=404,
                ) from exc
            raise SyncError(f"GitHub API trả về lỗi HTTP {code}.", status_code=502) from exc
        except (http.client.IncompleteRead, urllib.error.URLError, TimeoutError, OSError) as exc:
            last_net_err = exc
            if attempt + 1 < max_attempts and not _is_connection_refused(exc):
                time.sleep(0.25 * (attempt + 1))
                continue
            raise SyncError(
                "Không thể kết nối GitHub (kiểm tra mạng Internet). Bạn vẫn có thể học offline bình thường và đồng bộ sau.",
                status_code=502,
            ) from exc
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise SyncError("Phản hồi từ GitHub Gist không phải JSON hợp lệ.", status_code=502) from exc

    raise SyncError(
        "Không thể kết nối GitHub (kiểm tra mạng Internet). Bạn vẫn có thể học offline bình thường và đồng bộ sau.",
        status_code=502,
    ) from last_net_err


def _fetch_raw_gist_content(
    raw_url: str,
    *,
    token: str,
    api_base: str,
    timeout: float,
    ssl_context: ssl.SSLContext | None,
) -> str:
    parsed_raw = urlsplit(raw_url)
    parsed_base = urlsplit(api_base)
    raw_host = (parsed_raw.hostname or "").lower()
    base_host = (parsed_base.hostname or "").lower()
    allowed_hosts = set(_ALLOWED_RAW_HOSTS)
    if base_host:
        allowed_hosts.add(base_host)
    if parsed_raw.scheme.lower() not in {"https", "http"} or raw_host not in allowed_hosts:
        raise SyncError("URL tải nội dung Gist không nằm trong tên miền GitHub hợp lệ.", status_code=502)
    if parsed_base.scheme.lower() == "https" and parsed_raw.scheme.lower() != "https":
        raise SyncError("Từ chối tải nội dung Gist qua HTTP không mã hóa.", status_code=502)

    headers = {
        "Accept-Encoding": "gzip",
        "Authorization": f"Bearer {token}",
        "User-Agent": "TOEIC-Study-Sync/1.0",
    }
    ctx = (ssl_context or _build_ssl_context()) if parsed_raw.scheme.lower() == "https" else None
    last_err: BaseException | None = None
    for attempt in range(DEFAULT_HTTP_RETRIES):
        req = urllib.request.Request(raw_url, headers=headers, method="GET")
        try:
            with urllib.request.urlopen(req, timeout=timeout, context=ctx) as resp:
                raw = _read_http_response_bytes(
                    resp,
                    max_bytes=MAX_REMOTE_BYTES,
                    error_cls=SyncError,
                    too_large_msg="Tệp đồng bộ trên Gist vượt quá giới hạn 10 MB.",
                )
                return raw.decode("utf-8")
        except (http.client.IncompleteRead, urllib.error.URLError, TimeoutError, OSError) as exc:
            last_err = exc
            if attempt + 1 < DEFAULT_HTTP_RETRIES and not _is_connection_refused(exc):
                time.sleep(0.25 * (attempt + 1))
                continue
            raise SyncError("Không thể tải đầy đủ tệp đồng bộ từ GitHub Gist.", status_code=502) from exc
        except UnicodeDecodeError as exc:
            raise SyncError("Nội dung tệp đồng bộ trên Gist không phải UTF-8 hợp lệ.", status_code=502) from exc
    raise SyncError("Không thể tải đầy đủ tệp đồng bộ từ GitHub Gist.", status_code=502) from last_err


def _extract_bundle_from_gist(
    gist_obj: dict[str, Any],
    *,
    token: str,
    api_base: str,
    timeout: float,
    ssl_context: ssl.SSLContext | None,
) -> dict[str, Any] | None:
    files = gist_obj.get("files")
    if not isinstance(files, dict):
        return None
    file_entry = files.get(SYNC_GIST_FILENAME)
    if not isinstance(file_entry, dict):
        return None

    content = file_entry.get("content")
    if file_entry.get("truncated") is True and isinstance(file_entry.get("raw_url"), str):
        content = _fetch_raw_gist_content(
            file_entry["raw_url"],
            token=token,
            api_base=api_base,
            timeout=timeout,
            ssl_context=ssl_context,
        )

    if not isinstance(content, str) or not content.strip():
        return None
    try:
        parsed = json.loads(content)
    except json.JSONDecodeError as exc:
        raise SyncError("Nội dung JSON trong Gist đồng bộ bị hỏng.", status_code=502) from exc
    if not isinstance(parsed, dict):
        raise SyncError("Tệp đồng bộ trên Gist phải là JSON object.", status_code=502)
    return parsed


def _discover_existing_sync_gist_id(
    *,
    api_base: str,
    token: str,
    timeout: float,
    ssl_context: ssl.SSLContext | None,
    per_page: int = 100,
    max_pages: int = 5,
) -> str | None:
    base = api_base.rstrip("/")
    for page in range(1, max(1, max_pages) + 1):
        _, gists = _github_request(
            "GET",
            f"{base}/gists?per_page={per_page}&page={page}",
            token=token,
            timeout=timeout,
            ssl_context=ssl_context,
        )
        if not isinstance(gists, list) or not gists:
            return None
        for entry in gists:
            if not isinstance(entry, dict):
                continue
            if entry.get("public") is True:
                continue
            files = entry.get("files")
            if isinstance(files, dict) and SYNC_GIST_FILENAME in files:
                gid = str(entry.get("id") or "").strip()
                if gid and _GIST_ID_RE.fullmatch(gid):
                    return gid
        if len(gists) < per_page:
            return None
    return None


def sync_now(
    *,
    config_path: Path,
    history_path: Path,
    error_log_path: Path,
    vocab_path: Path | None = None,
    api_base: str = DEFAULT_GITHUB_API_BASE,
    timeout: float = DEFAULT_TIMEOUT_SECONDS,
    ssl_context: ssl.SSLContext | None = None,
) -> dict[str, Any]:
    """Perform an atomic 2-way smart merge between local progress and a private GitHub Gist."""
    with _SYNC_LOCK:
        cfg = _load_raw_config(config_path)
        token = str(cfg.get("token") or "").strip()
        if not token:
            raise SyncError(
                "Chưa cấu hình GitHub Token. Hãy mở 'Cấu hình' và dán Personal Access Token có quyền 'gist'.",
                status_code=400,
            )

        base_url = api_base.rstrip("/")
        device_name = str(cfg.get("device_name") or _default_device_name()).strip()
        gist_id = str(cfg.get("gist_id") or "").strip()

        try:
            remote_gist: dict[str, Any] | None = None
            remote_bundle: dict[str, Any] | None = None
            remote_pulled = False
            remote_pushed = False

            if not gist_id:
                discovered = _discover_existing_sync_gist_id(
                    api_base=base_url,
                    token=token,
                    timeout=timeout,
                    ssl_context=ssl_context,
                )
                if discovered:
                    gist_id = discovered

            if gist_id:
                _, fetched = _github_request(
                    "GET",
                    f"{base_url}/gists/{gist_id}",
                    token=token,
                    timeout=timeout,
                    ssl_context=ssl_context,
                )
                if not isinstance(fetched, dict):
                    raise SyncError("Phản hồi Gist không hợp lệ.", status_code=502)
                remote_gist = fetched
                remote_bundle = _extract_bundle_from_gist(
                    remote_gist,
                    token=token,
                    api_base=base_url,
                    timeout=timeout,
                    ssl_context=ssl_context,
                )

            # Snapshot pre-merge checksums so clients know whether remote data actually changed local state
            before_bundle, _ = backup.export_backup(
                history_path=history_path,
                error_log_path=error_log_path,
                vocab_path=vocab_path,
            )
            before_checksums = before_bundle.get("checksums") or {}

            # Pull & merge remote progress into local storage (non-destructive merge)
            if remote_bundle is not None:
                try:
                    backup.import_backup(
                        remote_bundle,
                        history_path=history_path,
                        error_log_path=error_log_path,
                        vocab_path=vocab_path,
                        mode="merge",
                        dry_run=False,
                    )
                    remote_pulled = True
                except ValueError as exc:
                    raise SyncError(f"Dữ liệu trên Gist không hợp lệ: {exc}", status_code=502) from exc

            # Re-export unified local state (includes both local + merged remote items)
            merged_bundle, _ = backup.export_backup(
                history_path=history_path,
                error_log_path=error_log_path,
                vocab_path=vocab_path,
            )
            now_iso = _utc_now_iso()
            merged_bundle["sync_meta"] = {
                "device": device_name,
                "synced_at": now_iso,
            }
            serialized = json.dumps(merged_bundle, ensure_ascii=False, separators=(",", ":"))

            remote_checksums = (
                remote_bundle.get("checksums")
                if isinstance(remote_bundle, dict) and isinstance(remote_bundle.get("checksums"), dict)
                else None
            )
            local_checksums = merged_bundle.get("checksums") or {}
            local_changed = before_checksums != local_checksums

            if not gist_id:
                _, created = _github_request(
                    "POST",
                    f"{base_url}/gists",
                    token=token,
                    body={
                        "description": SYNC_GIST_DESCRIPTION,
                        "public": False,
                        "files": {SYNC_GIST_FILENAME: {"content": serialized}},
                    },
                    timeout=timeout,
                    ssl_context=ssl_context,
                )
                new_id = str(created.get("id") or "").strip() if isinstance(created, dict) else ""
                if not new_id:
                    raise SyncError("GitHub không trả về ID cho Gist mới tạo.", status_code=502)
                gist_id = new_id
                remote_pushed = True
                action = "created"
            elif remote_checksums == local_checksums:
                action = "up_to_date"
            else:
                _github_request(
                    "PATCH",
                    f"{base_url}/gists/{gist_id}",
                    token=token,
                    body={
                        "description": SYNC_GIST_DESCRIPTION,
                        "files": {SYNC_GIST_FILENAME: {"content": serialized}},
                    },
                    timeout=timeout,
                    ssl_context=ssl_context,
                )
                remote_pushed = True
                action = "merged"

            summary = merged_bundle.get("summary") or {}
            cfg["gist_id"] = gist_id
            cfg["last_sync_at"] = now_iso
            cfg["last_sync_status"] = "ok"
            cfg["last_sync_action"] = action
            cfg["last_sync_summary"] = summary
            cfg["last_error"] = ""
            _save_raw_config(config_path, cfg)

            return {
                "ok": True,
                "action": action,
                "gist_id": gist_id,
                "synced_at": now_iso,
                "remote_pulled": remote_pulled,
                "remote_pushed": remote_pushed,
                "local_changed": local_changed,
                "summary": summary,
                "config": sanitize_public_config(cfg),
            }
        except SyncError as exc:
            cfg["last_sync_status"] = "error"
            cfg["last_error"] = exc.message
            _save_raw_config(config_path, cfg)
            raise
