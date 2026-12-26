"""In-app OTA UI self-updater for standalone Windows EXE and Android APK builds.

Pure Python 3.12 standard library (reuses ``cloud_sync._build_ssl_context`` so Android
Chaquopy builds verify HTTPS via ``certifi``).

Security & reliability invariants:
- Strictly limited to a fixed allowlist of frontend UI files under ``toeic_web/static/``.
- Downloads exclusively from ``https://api.github.com`` pinned to an exact commit SHA,
  verifying every file's Git Blob SHA-1, UTF-8 validity, size cap, and HTML sanity checks
  in a temporary staging directory before atomically swapping into ``overrides/static``.
- Supports both Public repos (zero config) and Private repos (automatically reuses any
  saved GitHub token from ``sync_config.json`` without ever exposing raw tokens).
- Provides 1-click atomic rollback to built-in bundled assets.
"""

from __future__ import annotations

import hashlib
import json
import re
import shutil
import ssl
import threading
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from . import cloud_sync, runtime_paths

DEFAULT_REPO = "manhquangvo22/toiec"
DEFAULT_BRANCH = "main"
DEFAULT_GITHUB_API_BASE = "https://api.github.com"

ALLOWED_STATIC_FILES: tuple[str, ...] = (
    "index.html",
    "style.css",
    "app.js",
    "vocab.js",
    "platform_bridge.js",
    "icon.svg",
)
MAX_FILE_BYTES = 2 * 1024 * 1024  # 2 MiB per static file
DEFAULT_TIMEOUT_SECONDS = 20.0

_REPO_RE = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")
_BRANCH_RE = re.compile(r"^[A-Za-z0-9._/-]{1,64}$")
_SHA_RE = re.compile(r"^[0-9a-fA-F]{7,40}$")

_OTA_LOCK = threading.RLock()


class OtaError(Exception):
    """Structured error raised by OTA update checks/applies."""

    def __init__(self, message: str, *, status_code: int = 502) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _git_blob_sha1(raw: bytes) -> str:
    header = f"blob {len(raw)}\0".encode("ascii")
    return hashlib.sha1(header + raw).hexdigest()


def _normalize_repo(repo: str | None) -> str:
    val = (repo or DEFAULT_REPO).strip()
    if not _REPO_RE.fullmatch(val) or ".." in val:
        raise ValueError("Repo GitHub không hợp lệ (định dạng owner/repo)")
    return val


def _normalize_branch(branch: str | None) -> str:
    val = (branch or DEFAULT_BRANCH).strip()
    if not _BRANCH_RE.fullmatch(val) or ".." in val or val.startswith("/") or val.endswith("/"):
        raise ValueError("Tên nhánh Git không hợp lệ")
    return val


def _load_state(state_path: Path | None) -> dict[str, Any]:
    base: dict[str, Any] = {
        "version": 1,
        "repo": DEFAULT_REPO,
        "branch": DEFAULT_BRANCH,
        "applied_sha": "",
        "applied_short_sha": "",
        "commit_message": "",
        "updated_at": None,
        "files": {},
    }
    if state_path is None or not Path(state_path).is_file():
        return base
    try:
        parsed = json.loads(Path(state_path).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return base
    if not isinstance(parsed, dict):
        return base
    for k in base:
        if k in parsed:
            base[k] = parsed[k]
    return base


def _save_state(state_path: Path | None, state: dict[str, Any]) -> None:
    if state_path is None:
        return
    runtime_paths.atomic_write_json(Path(state_path), state, chmod_mode=0o644)


def _read_optional_sync_token(sync_config_path: Path | None) -> str:
    if sync_config_path is None or not Path(sync_config_path).is_file():
        return ""
    try:
        raw = json.loads(Path(sync_config_path).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return ""
    if not isinstance(raw, dict):
        return ""
    tok = raw.get("token")
    return tok.strip() if isinstance(tok, str) else ""


def _active_local_blob_shas(
    bundled_static_dir: Path,
    override_static_dir: Path | None,
) -> dict[str, str]:
    shas: dict[str, str] = {}
    for name in ALLOWED_STATIC_FILES:
        src: Path | None = None
        if override_static_dir is not None:
            cand = Path(override_static_dir) / name
            if cand.is_file() and not cand.is_symlink():
                src = cand
        if src is None:
            cand_b = Path(bundled_static_dir) / name
            if cand_b.is_file() and not cand_b.is_symlink():
                src = cand_b
        if src is not None:
            try:
                shas[name] = _git_blob_sha1(src.read_bytes())
            except OSError:
                continue
    return shas


def get_status(
    *,
    bundled_static_dir: Path,
    override_static_dir: Path | None,
    state_path: Path | None,
) -> dict[str, Any]:
    """Return current OTA update state without making any network requests."""
    with _OTA_LOCK:
        st = _load_state(state_path)
        ov_dir = Path(override_static_dir) if override_static_dir is not None else None
        has_override = bool(
            ov_dir is not None
            and ov_dir.is_dir()
            and all((ov_dir / name).is_file() for name in ALLOWED_STATIC_FILES)
        )
        return {
            "supported": ov_dir is not None,
            "repo": str(st.get("repo") or DEFAULT_REPO),
            "branch": str(st.get("branch") or DEFAULT_BRANCH),
            "has_override": has_override,
            "applied_sha": str(st.get("applied_sha") or "") if has_override else "",
            "applied_short_sha": str(st.get("applied_short_sha") or "") if has_override else "",
            "commit_message": str(st.get("commit_message") or "") if has_override else "",
            "updated_at": st.get("updated_at") if has_override else None,
            "allowed_files": list(ALLOWED_STATIC_FILES),
            "active_file_count": len(_active_local_blob_shas(bundled_static_dir, ov_dir)),
        }


def _gh_get(
    url: str,
    *,
    token: str,
    accept: str,
    timeout: float,
    ssl_context: ssl.SSLContext | None,
    max_bytes: int = MAX_FILE_BYTES,
) -> bytes:
    def _do_once(use_token: bool) -> bytes:
        headers = {
            "Accept": accept,
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "TOEIC-Study-OTA/1.0",
        }
        if use_token and token:
            headers["Authorization"] = f"Bearer {token}"
        req = urllib.request.Request(url, headers=headers, method="GET")
        ctx = (ssl_context or cloud_sync._build_ssl_context()) if url.lower().startswith("https://") else None
        with urllib.request.urlopen(req, timeout=timeout, context=ctx) as resp:
            raw = resp.read(max_bytes + 1)
            if len(raw) > max_bytes:
                raise OtaError(f"Tệp cập nhật vượt quá giới hạn {max_bytes // (1024 * 1024)} MB", status_code=502)
            return raw

    try:
        return _do_once(bool(token))
    except urllib.error.HTTPError as exc:
        code = int(exc.code)
        exc.close()
        # If saved sync token expired/invalid, retry unauthenticated once for public repo
        if code == 401 and token:
            try:
                return _do_once(False)
            except urllib.error.HTTPError as exc2:
                code = int(exc2.code)
                exc2.close()
            except (urllib.error.URLError, TimeoutError, OSError) as exc2:
                raise OtaError(
                    "Không có kết nối mạng để kiểm tra cập nhật (app vẫn chạy offline bình thường).",
                    status_code=502,
                ) from exc2
        if code == 404:
            raise OtaError(
                "Không truy cập được repo GitHub (nếu repo đang ở chế độ Private, hãy dán GitHub Token có quyền 'repo' trong mục Đồng bộ Cloud).",
                status_code=404,
            ) from exc
        if code == 403:
            raise OtaError(
                "GitHub giới hạn lượt truy cập API hoặc token thiếu quyền 'repo'. Vui lòng thử lại sau ít phút.",
                status_code=403,
            ) from exc
        raise OtaError(f"GitHub API trả về lỗi HTTP {code}.", status_code=502) from exc
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise OtaError(
            "Không thể kết nối GitHub (kiểm tra mạng Internet). App vẫn hoạt động offline bình thường.",
            status_code=502,
        ) from exc


def _gh_get_json(
    url: str,
    *,
    token: str,
    timeout: float,
    ssl_context: ssl.SSLContext | None,
) -> Any:
    raw = _gh_get(
        url,
        token=token,
        accept="application/vnd.github+json",
        timeout=timeout,
        ssl_context=ssl_context,
    )
    try:
        return json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise OtaError("Phản hồi JSON từ GitHub không hợp lệ.", status_code=502) from exc


def _inspect_remote_head_and_static(
    *,
    api_base: str,
    repo: str,
    branch: str,
    token: str,
    timeout: float,
    ssl_context: ssl.SSLContext | None,
) -> tuple[str, str, str | None, dict[str, dict[str, Any]]]:
    base = api_base.rstrip("/")
    commit_obj = _gh_get_json(
        f"{base}/repos/{repo}/commits/{branch}",
        token=token,
        timeout=timeout,
        ssl_context=ssl_context,
    )
    if not isinstance(commit_obj, dict) or not isinstance(commit_obj.get("sha"), str):
        raise OtaError("Không đọc được commit mới nhất từ GitHub.", status_code=502)

    latest_sha = commit_obj["sha"].strip()
    if not _SHA_RE.fullmatch(latest_sha):
        raise OtaError("Commit SHA trả về không hợp lệ.", status_code=502)

    commit_inner = commit_obj.get("commit") if isinstance(commit_obj.get("commit"), dict) else {}
    raw_msg = str(commit_inner.get("message") or "").splitlines()
    latest_msg = (raw_msg[0].strip() if raw_msg else "")[:140]
    committer = commit_inner.get("committer") if isinstance(commit_inner.get("committer"), dict) else {}
    latest_date = committer.get("date") if isinstance(committer.get("date"), str) else None

    listing = _gh_get_json(
        f"{base}/repos/{repo}/contents/toeic_web/static?ref={latest_sha}",
        token=token,
        timeout=timeout,
        ssl_context=ssl_context,
    )
    if not isinstance(listing, list):
        raise OtaError("Không đọc được danh sách file giao diện từ GitHub.", status_code=502)

    remote_files: dict[str, dict[str, Any]] = {}
    for entry in listing:
        if not isinstance(entry, dict) or entry.get("type") != "file":
            continue
        name = str(entry.get("name") or "")
        if name in ALLOWED_STATIC_FILES:
            remote_files[name] = {
                "sha": str(entry.get("sha") or ""),
                "size": int(entry.get("size") or 0),
            }

    missing = [name for name in ALLOWED_STATIC_FILES if name not in remote_files]
    if missing:
        raise OtaError(f"Thiếu file giao diện bắt buộc trên GitHub: {', '.join(missing)}", status_code=502)

    return latest_sha, latest_msg, latest_date, remote_files


def _check_backend_changed(
    *,
    api_base: str,
    repo: str,
    from_sha: str,
    to_sha: str,
    token: str,
    timeout: float,
    ssl_context: ssl.SSLContext | None,
) -> bool:
    if not from_sha or not to_sha or from_sha == to_sha:
        return False
    try:
        comp = _gh_get_json(
            f"{api_base.rstrip('/')}/repos/{repo}/compare/{from_sha}...{to_sha}",
            token=token,
            timeout=timeout,
            ssl_context=ssl_context,
        )
    except OtaError:
        return False
    files = comp.get("files") if isinstance(comp, dict) else None
    if not isinstance(files, list):
        return False
    for f in files:
        if not isinstance(f, dict):
            continue
        fname = str(f.get("filename") or "")
        if fname.endswith(".py") or fname.endswith(".kt") or fname.endswith(".kts"):
            return True
    return False


def check_update(
    *,
    bundled_static_dir: Path,
    override_static_dir: Path | None,
    state_path: Path | None,
    sync_config_path: Path | None = None,
    repo: str | None = None,
    branch: str | None = None,
    api_base: str = DEFAULT_GITHUB_API_BASE,
    timeout: float = DEFAULT_TIMEOUT_SECONDS,
    ssl_context: ssl.SSLContext | None = None,
) -> dict[str, Any]:
    """Compare active local UI files against GitHub HEAD using exact Git Blob SHA-1s."""
    with _OTA_LOCK:
        st = _load_state(state_path)
        norm_repo = _normalize_repo(repo or st.get("repo"))
        norm_branch = _normalize_branch(branch or st.get("branch"))
        token = _read_optional_sync_token(sync_config_path)

        latest_sha, latest_msg, latest_date, remote_files = _inspect_remote_head_and_static(
            api_base=api_base,
            repo=norm_repo,
            branch=norm_branch,
            token=token,
            timeout=timeout,
            ssl_context=ssl_context,
        )

        local_shas = _active_local_blob_shas(bundled_static_dir, override_static_dir)
        changed_ui_files = [
            name
            for name in ALLOWED_STATIC_FILES
            if local_shas.get(name) != remote_files[name]["sha"]
        ]
        applied_sha = str(st.get("applied_sha") or "")
        backend_changed = _check_backend_changed(
            api_base=api_base,
            repo=norm_repo,
            from_sha=applied_sha,
            to_sha=latest_sha,
            token=token,
            timeout=timeout,
            ssl_context=ssl_context,
        )

        return {
            "ok": True,
            "supported": override_static_dir is not None,
            "repo": norm_repo,
            "branch": norm_branch,
            "latest_sha": latest_sha,
            "latest_short_sha": latest_sha[:7],
            "latest_message": latest_msg,
            "latest_date": latest_date,
            "changed_ui_files": changed_ui_files,
            "ui_update_available": bool(changed_ui_files),
            "up_to_date": not changed_ui_files,
            "backend_changed": backend_changed,
            "status": get_status(
                bundled_static_dir=bundled_static_dir,
                override_static_dir=override_static_dir,
                state_path=state_path,
            ),
        }


def _validate_downloaded_file(name: str, raw: bytes, expected_git_sha: str) -> None:
    if not raw or len(raw) > MAX_FILE_BYTES:
        raise OtaError(f"Kích thước tệp '{name}' không hợp lệ ({len(raw)} bytes).", status_code=502)
    actual_git_sha = _git_blob_sha1(raw)
    if expected_git_sha and actual_git_sha != expected_git_sha:
        raise OtaError(f"Sai checksum Git Blob cho tệp '{name}' (tệp bị lỗi khi tải).", status_code=502)
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise OtaError(f"Tệp '{name}' không phải UTF-8 hợp lệ.", status_code=502) from exc

    if name == "index.html":
        if "<!DOCTYPE html>" not in text or "/static/platform_bridge.js" not in text or "/static/vocab.js" not in text:
            raise OtaError("Tệp index.html tải về không đúng cấu trúc TOEIC Study.", status_code=502)
    elif name == "icon.svg":
        if "<svg" not in text:
            raise OtaError("Tệp icon.svg tải về không hợp lệ.", status_code=502)


def apply_update(
    *,
    bundled_static_dir: Path,
    override_static_dir: Path | None,
    state_path: Path | None,
    sync_config_path: Path | None = None,
    repo: str | None = None,
    branch: str | None = None,
    api_base: str = DEFAULT_GITHUB_API_BASE,
    timeout: float = DEFAULT_TIMEOUT_SECONDS,
    ssl_context: ssl.SSLContext | None = None,
) -> dict[str, Any]:
    """Atomically download, verify, and activate the latest UI files into ``overrides/static``."""
    with _OTA_LOCK:
        if override_static_dir is None:
            raise OtaError(
                "Đang chạy trực tiếp từ thư mục mã nguồn Linux — dùng 'git pull' thay cho tự cập nhật OTA.",
                status_code=400,
            )

        st = _load_state(state_path)
        norm_repo = _normalize_repo(repo or st.get("repo"))
        norm_branch = _normalize_branch(branch or st.get("branch"))
        token = _read_optional_sync_token(sync_config_path)

        latest_sha, latest_msg, latest_date, remote_files = _inspect_remote_head_and_static(
            api_base=api_base,
            repo=norm_repo,
            branch=norm_branch,
            token=token,
            timeout=timeout,
            ssl_context=ssl_context,
        )

        local_shas = _active_local_blob_shas(bundled_static_dir, override_static_dir)
        changed_ui_files = [
            name
            for name in ALLOWED_STATIC_FILES
            if local_shas.get(name) != remote_files[name]["sha"]
        ]

        ov_dir = Path(override_static_dir).resolve()
        ov_dir.parent.mkdir(parents=True, exist_ok=True)
        staging_dir = ov_dir.parent / ".static.ota_staging"
        backup_dir = ov_dir.parent / ".static.ota_old"

        if staging_dir.exists():
            shutil.rmtree(staging_dir)
        staging_dir.mkdir(parents=True, exist_ok=True)

        file_meta: dict[str, dict[str, Any]] = {}
        base = api_base.rstrip("/")
        try:
            for name in ALLOWED_STATIC_FILES:
                raw = _gh_get(
                    f"{base}/repos/{norm_repo}/contents/toeic_web/static/{name}?ref={latest_sha}",
                    token=token,
                    accept="application/vnd.github.raw+json",
                    timeout=timeout,
                    ssl_context=ssl_context,
                )
                _validate_downloaded_file(name, raw, remote_files[name]["sha"])
                (staging_dir / name).write_bytes(raw)
                file_meta[name] = {
                    "git_sha": remote_files[name]["sha"],
                    "sha256": hashlib.sha256(raw).hexdigest(),
                    "size": len(raw),
                }

            if backup_dir.exists():
                shutil.rmtree(backup_dir)
            if ov_dir.exists():
                ov_dir.rename(backup_dir)
            try:
                staging_dir.rename(ov_dir)
            except Exception:
                if backup_dir.exists() and not ov_dir.exists():
                    backup_dir.rename(ov_dir)
                raise
            if backup_dir.exists():
                shutil.rmtree(backup_dir, ignore_errors=True)
        except Exception:
            if staging_dir.exists():
                shutil.rmtree(staging_dir, ignore_errors=True)
            raise

        now_iso = _utc_now_iso()
        next_state = {
            "version": 1,
            "repo": norm_repo,
            "branch": norm_branch,
            "applied_sha": latest_sha,
            "applied_short_sha": latest_sha[:7],
            "commit_message": latest_msg,
            "updated_at": now_iso,
            "files": file_meta,
        }
        _save_state(state_path, next_state)

        return {
            "ok": True,
            "applied_sha": latest_sha,
            "applied_short_sha": latest_sha[:7],
            "commit_message": latest_msg,
            "latest_date": latest_date,
            "updated_at": now_iso,
            "files_updated": changed_ui_files if changed_ui_files else list(ALLOWED_STATIC_FILES),
            "status": get_status(
                bundled_static_dir=bundled_static_dir,
                override_static_dir=ov_dir,
                state_path=state_path,
            ),
        }


def rollback_update(
    *,
    bundled_static_dir: Path,
    override_static_dir: Path | None,
    state_path: Path | None,
) -> dict[str, Any]:
    """Remove OTA UI overrides and restore the built-in bundled UI immediately."""
    with _OTA_LOCK:
        removed = False
        if override_static_dir is not None:
            ov_dir = Path(override_static_dir)
            if ov_dir.exists():
                shutil.rmtree(ov_dir)
                removed = True

        st = _load_state(state_path)
        st["applied_sha"] = ""
        st["applied_short_sha"] = ""
        st["commit_message"] = ""
        st["updated_at"] = None
        st["files"] = {}
        _save_state(state_path, st)

        return {
            "ok": True,
            "rolled_back": removed,
            "status": get_status(
                bundled_static_dir=bundled_static_dir,
                override_static_dir=override_static_dir,
                state_path=state_path,
            ),
        }
