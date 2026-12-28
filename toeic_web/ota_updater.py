"""In-app Full-OTA self-updater for standalone Windows EXE and Android APK builds.

Pure Python 3.12 standard library (reuses ``cloud_sync._build_ssl_context`` so Android
Chaquopy builds verify HTTPS via ``certifi``).

Supports two modes cleanly:
- **Full-OTA mode** (when ``override_runtime_dir`` is provided — default on frozen Windows
  EXE and Android APK): incrementally synchronizes allowlisted backend Python modules
  (``toeic_web/*.py``), frontend UI assets (``toeic_web/static/*``), and text/JSON study
  packs (``toeic_plan/*.md``, ``toeic_plan/packs/*.json``, ``toeic_plan/sources/*.md``,
  ``toeic_plan/ets_audio/timestamps.json``) from a pinned GitHub commit via the recursive
  Git Tree API. Heavy binary media (PDFs/MP3s) and all user-writable data files
  (``error_log.json``, ``study_history.json``, ``vocab_data.json``, ``sync_config.json``)
  are strictly excluded.
- **UI-only legacy mode** (when only ``override_static_dir`` is passed): synchronizes the
  6 core frontend static files under ``toeic_web/static/``.

Security & reliability invariants:
- Downloads exclusively from ``https://api.github.com`` pinned to an exact commit/blob SHA,
  verifying every file's Git Blob SHA-1, UTF-8 validity, size cap, Python syntax
  (``compile()``), JSON validity, and HTML sanity checks in a temporary staging directory
  before atomically swapping into ``overrides/runtime`` (and ``overrides/static`` for
  UI-only live updates).
- Prevents UI/backend version skew: when Python or content packs change, ``apply_update``
  stages the new runtime atomically and marks ``requires_restart=True`` without mutating
  the currently running process's live UI assets until restart.
- Supports both Public repos (zero config) and Private repos (automatically reuses any
  saved GitHub token from ``sync_config.json`` without ever exposing raw tokens).
- Provides 1-click atomic rollback to built-in bundled assets.
"""

from __future__ import annotations

import hashlib
import http.client
import json
import os
import re
import shutil
import ssl
import threading
import time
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
REQUIRED_PYTHON_FILES: tuple[str, ...] = (
    "toeic_web/__init__.py",
    "toeic_web/server.py",
    "toeic_web/runtime_paths.py",
    "toeic_web/ota_updater.py",
    "toeic_web/parser.py",
    "toeic_web/cloud_sync.py",
)

MAX_FILE_BYTES = 5 * 1024 * 1024  # 5 MiB per file
MAX_TOTAL_OTA_BYTES = 64 * 1024 * 1024  # 64 MiB total snapshot cap
DEFAULT_TIMEOUT_SECONDS = 25.0

_REPO_RE = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")
_BRANCH_RE = re.compile(r"^[A-Za-z0-9._/-]{1,64}$")
_SHA_RE = re.compile(r"^[0-9a-fA-F]{7,40}$")
_PY_MOD_FILE_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*\.py$")
_STATIC_FILE_RE = re.compile(r"^[A-Za-z0-9_.-]+\.(html|css|js|svg)$")
_SAFE_MD_RE = re.compile(r"^[A-Za-z0-9_.-]+\.md$")
_SAFE_JSON_RE = re.compile(r"^[A-Za-z0-9_.-]+\.json$")
_CONTROL_CHAR_RE = re.compile(r"[\x00-\x1f\x7f]")

_FORBIDDEN_EXACT_PATHS: frozenset[str] = frozenset(
    {
        "toeic_plan/error_log.json",
        "toeic_plan/qa_audit.py",
        "toeic_plan/quick_study.py",
        "toeic_plan/normalized_errors.csv",
        "toeic_web/study_history.json",
        "toeic_web/vocab_data.json",
        "toeic_web/sync_config.json",
        "toeic_web/ota_state.json",
        "toeic_web/translation_cache.json",
    }
)
_NATIVE_SHELL_FILES: frozenset[str] = frozenset(
    {
        "desktop_app.py",
        "toeic_ota_loader.py",
        "packaging/windows/toeic_study.spec",
        "packaging/android/python/toeic_android_boot.py",
    }
)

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


def classify_ota_path(rel_path: str) -> str | None:
    """Classify a POSIX repository relative path into ``python``, ``ui``, ``content``, or ``None``.

    Strictly rejects path traversal, hidden files, binary media (PDF/MP3), and all
    user-writable progress or credential files.
    """
    if not isinstance(rel_path, str) or not rel_path:
        return None
    if "\\" in rel_path or rel_path.startswith("/") or rel_path.endswith("/"):
        return None
    if _CONTROL_CHAR_RE.search(rel_path):
        return None
    if rel_path in _FORBIDDEN_EXACT_PATHS:
        return None

    parts = rel_path.split("/")
    if any(not seg or seg in {".", ".."} or seg.startswith(".") or seg == "__pycache__" for seg in parts):
        return None

    if len(parts) == 2 and parts[0] == "toeic_web" and _PY_MOD_FILE_RE.fullmatch(parts[1]):
        return "python"

    if len(parts) == 3 and parts[0] == "toeic_web" and parts[1] == "static" and _STATIC_FILE_RE.fullmatch(parts[2]):
        return "ui"

    if parts[0] == "toeic_plan":
        if len(parts) == 2 and (_SAFE_MD_RE.fullmatch(parts[1]) or parts[1] == "stats_report.json"):
            return "content"
        if len(parts) == 3 and parts[1] == "packs" and _SAFE_JSON_RE.fullmatch(parts[2]):
            return "content"
        if len(parts) == 3 and parts[1] == "sources" and _SAFE_MD_RE.fullmatch(parts[2]):
            return "content"
        if len(parts) == 3 and parts[1] == "ets_audio" and parts[2] == "timestamps.json":
            return "content"

    return None


def _compute_bundle_fingerprint(bundle_root: Path | None) -> str:
    env_fp = (os.environ.get("TOEIC_OTA_BUNDLE_FP") or "").strip()
    if bundle_root is None and env_fp:
        return env_fp
    try:
        import toeic_ota_loader  # type: ignore[import-not-found]

        return toeic_ota_loader.compute_bundle_fingerprint(bundle_root)
    except Exception:
        return env_fp


def _active_runtime_env_root() -> Path | None:
    raw = (os.environ.get("TOEIC_OTA_RUNTIME_ROOT") or "").strip()
    if not raw:
        return None
    try:
        return Path(raw).expanduser().resolve()
    except OSError:
        return None


def _is_valid_runtime_dir(runtime_dir: Path | None) -> bool:
    if runtime_dir is None or not runtime_dir.is_dir() or runtime_dir.is_symlink():
        return False
    pkg_dir = runtime_dir / "toeic_web"
    if not pkg_dir.is_dir() or pkg_dir.is_symlink():
        return False
    for req in REQUIRED_PYTHON_FILES:
        cand = runtime_dir / req
        if cand.is_symlink() or not cand.is_file():
            return False
    for name in ALLOWED_STATIC_FILES:
        cand = pkg_dir / "static" / name
        if cand.is_symlink() or not cand.is_file():
            return False
    return True


def _load_state(state_path: Path | None) -> dict[str, Any]:
    base: dict[str, Any] = {
        "version": 2,
        "mode": "ui_only",
        "repo": DEFAULT_REPO,
        "branch": DEFAULT_BRANCH,
        "applied_sha": "",
        "applied_short_sha": "",
        "commit_message": "",
        "updated_at": None,
        "base_bundle_fingerprint": "",
        "runtime_active": False,
        "pending_restart": False,
        "last_boot_error": "",
        "summary": {},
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


def _scan_dir_for_ota_files(
    base_dir: Path,
    prefix: str,
    out: dict[str, tuple[str, Path]],
    *,
    overwrite: bool = False,
) -> None:
    if not base_dir.is_dir() or base_dir.is_symlink():
        return
    resolved_base = base_dir.resolve()
    for path in sorted(resolved_base.rglob("*")):
        if path.is_symlink() or not path.is_file():
            continue
        try:
            rel_sub = path.relative_to(resolved_base).as_posix()
        except ValueError:
            continue
        rel_path = f"{prefix}/{rel_sub}" if prefix else rel_sub
        if classify_ota_path(rel_path) is None:
            continue
        if not overwrite and rel_path in out:
            continue
        try:
            out[rel_path] = (_git_blob_sha1(path.read_bytes()), path)
        except OSError:
            continue


def _collect_local_runtime_files(
    *,
    bundled_static_dir: Path,
    override_static_dir: Path | None,
    bundled_plan_dir: Path | None,
    override_runtime_dir: Path | None,
    bundle_root: Path | None,
) -> tuple[dict[str, tuple[str, Path]], bool]:
    """Collect ``rel_path -> (git_blob_sha1, local_path)`` for all allowlisted local files.

    Returns ``(local_map, from_runtime_override)``.
    """
    local_map: dict[str, tuple[str, Path]] = {}
    if override_runtime_dir is not None and _is_valid_runtime_dir(Path(override_runtime_dir)):
        rt_dir = Path(override_runtime_dir).resolve()
        _scan_dir_for_ota_files(rt_dir / "toeic_web", "toeic_web", local_map, overwrite=True)
        _scan_dir_for_ota_files(rt_dir / "toeic_plan", "toeic_plan", local_map, overwrite=True)
        return local_map, True

    # No full runtime override yet -> build baseline from active UI override + bundled assets
    if override_static_dir is not None:
        _scan_dir_for_ota_files(Path(override_static_dir), "toeic_web/static", local_map, overwrite=True)
    _scan_dir_for_ota_files(Path(bundled_static_dir), "toeic_web/static", local_map, overwrite=False)

    if bundled_plan_dir is not None:
        _scan_dir_for_ota_files(Path(bundled_plan_dir), "toeic_plan", local_map, overwrite=False)
    elif bundle_root is not None:
        _scan_dir_for_ota_files(Path(bundle_root) / "toeic_plan", "toeic_plan", local_map, overwrite=False)

    # Scan on-disk toeic_web/*.py (present in source tree & unpacked bundles)
    py_dirs: list[Path] = []
    if bundle_root is not None:
        py_dirs.append(Path(bundle_root) / "toeic_web")
    py_dirs.append(Path(__file__).resolve().parent)
    for py_dir in py_dirs:
        if not py_dir.is_dir() or py_dir.is_symlink():
            continue
        for py_file in sorted(py_dir.glob("*.py")):
            if py_file.is_symlink() or not py_file.is_file():
                continue
            rel_path = f"toeic_web/{py_file.name}"
            if classify_ota_path(rel_path) == "python" and rel_path not in local_map:
                try:
                    local_map[rel_path] = (_git_blob_sha1(py_file.read_bytes()), py_file)
                except OSError:
                    continue

    return local_map, False


def _count_categories(paths: Any) -> dict[str, int]:
    counts = {"python": 0, "ui": 0, "content": 0}
    for p in paths:
        cat = classify_ota_path(str(p))
        if cat in counts:
            counts[cat] += 1
    return counts


def get_status(
    *,
    bundled_static_dir: Path,
    override_static_dir: Path | None,
    state_path: Path | None,
    override_runtime_dir: Path | None = None,
    bundled_plan_dir: Path | None = None,
    bundle_root: Path | None = None,
) -> dict[str, Any]:
    """Return current OTA update state without making any network requests."""
    with _OTA_LOCK:
        st = _load_state(state_path)
        ov_static = Path(override_static_dir) if override_static_dir is not None else None
        ov_runtime = Path(override_runtime_dir) if override_runtime_dir is not None else None
        is_full_mode = ov_runtime is not None

        has_runtime_override = _is_valid_runtime_dir(ov_runtime)
        has_static_override = bool(
            ov_static is not None
            and ov_static.is_dir()
            and all((ov_static / name).is_file() for name in ALLOWED_STATIC_FILES)
        )
        has_override = has_runtime_override or has_static_override

        env_rt_root = _active_runtime_env_root()
        runtime_active = bool(
            ov_runtime is not None
            and env_rt_root is not None
            and env_rt_root == ov_runtime.resolve()
        )
        active_runtime_sha = (
            (os.environ.get("TOEIC_OTA_ACTIVE_SHA") or "").strip() if runtime_active else ""
        )
        applied_sha = str(st.get("applied_sha") or "") if has_override else ""
        pending_restart = bool(st.get("pending_restart")) if (has_override or runtime_active) else False
        if has_runtime_override and applied_sha and (not runtime_active or active_runtime_sha != applied_sha):
            # If the running process isn't on the newly applied runtime SHA, reflect restart state
            if st.get("pending_restart"):
                pending_restart = True

        if is_full_mode:
            local_map, _ = _collect_local_runtime_files(
                bundled_static_dir=bundled_static_dir,
                override_static_dir=ov_static,
                bundled_plan_dir=bundled_plan_dir,
                override_runtime_dir=ov_runtime,
                bundle_root=bundle_root,
            )
            counts = _count_categories(local_map.keys())
            active_file_count = len(local_map)
        else:
            local_ui = _active_local_blob_shas(bundled_static_dir, ov_static)
            counts = {"python": 0, "ui": len(local_ui), "content": 0}
            active_file_count = len(local_ui)

        return {
            "supported": ov_runtime is not None or ov_static is not None,
            "mode": "full" if is_full_mode else "ui_only",
            "repo": str(st.get("repo") or DEFAULT_REPO),
            "branch": str(st.get("branch") or DEFAULT_BRANCH),
            "has_override": has_override,
            "has_runtime_override": has_runtime_override,
            "runtime_active": runtime_active,
            "active_runtime_sha": active_runtime_sha,
            "active_runtime_short_sha": active_runtime_sha[:7] if active_runtime_sha else "",
            "pending_restart": pending_restart,
            "applied_sha": applied_sha,
            "applied_short_sha": str(st.get("applied_short_sha") or "") if has_override else "",
            "commit_message": str(st.get("commit_message") or "") if has_override else "",
            "updated_at": st.get("updated_at") if has_override else None,
            "last_boot_error": str(st.get("last_boot_error") or ""),
            "allowed_files": list(ALLOWED_STATIC_FILES),
            "active_file_count": active_file_count,
            "counts": counts,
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
    too_large_msg = f"Tệp cập nhật vượt quá giới hạn {max_bytes // (1024 * 1024)} MB"

    def _do_once(use_token: bool) -> bytes:
        headers = {
            "Accept": accept,
            "Accept-Encoding": "gzip",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "TOEIC-Study-OTA/2.0",
        }
        if use_token and token:
            headers["Authorization"] = f"Bearer {token}"
        ctx = (ssl_context or cloud_sync._build_ssl_context()) if url.lower().startswith("https://") else None
        last_err: BaseException | None = None
        for attempt in range(cloud_sync.DEFAULT_HTTP_RETRIES):
            req = urllib.request.Request(url, headers=headers, method="GET")
            try:
                with urllib.request.urlopen(req, timeout=timeout, context=ctx) as resp:
                    return cloud_sync._read_http_response_bytes(
                        resp,
                        max_bytes=max_bytes,
                        error_cls=OtaError,
                        too_large_msg=too_large_msg,
                    )
            except (http.client.IncompleteRead, urllib.error.URLError, TimeoutError, OSError) as exc:
                if isinstance(exc, urllib.error.HTTPError):
                    raise
                last_err = exc
                if attempt + 1 < cloud_sync.DEFAULT_HTTP_RETRIES and not cloud_sync._is_connection_refused(exc):
                    time.sleep(0.25 * (attempt + 1))
                    continue
                raise
        assert last_err is not None
        raise last_err

    try:
        return _do_once(bool(token))
    except urllib.error.HTTPError as exc:
        code = int(exc.code)
        exc.close()
        if code in {401, 403} and token:
            try:
                return _do_once(False)
            except urllib.error.HTTPError as exc2:
                # Preserve original 403/401 when unauthenticated retry fails with 404 (private repo)
                if int(exc2.code) != 404:
                    code = int(exc2.code)
                exc2.close()
            except (http.client.IncompleteRead, urllib.error.URLError, TimeoutError, OSError) as exc2:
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
    except (http.client.IncompleteRead, urllib.error.URLError, TimeoutError, OSError) as exc:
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


def _fetch_remote_head_commit(
    *,
    api_base: str,
    repo: str,
    branch: str,
    token: str,
    timeout: float,
    ssl_context: ssl.SSLContext | None,
) -> tuple[str, str, str, str | None]:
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

    tree_obj = commit_inner.get("tree") if isinstance(commit_inner.get("tree"), dict) else {}
    tree_sha = str(tree_obj.get("sha") or latest_sha).strip()
    if not _SHA_RE.fullmatch(tree_sha):
        tree_sha = latest_sha

    return latest_sha, tree_sha, latest_msg, latest_date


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
    latest_sha, _, latest_msg, latest_date = _fetch_remote_head_commit(
        api_base=api_base,
        repo=repo,
        branch=branch,
        token=token,
        timeout=timeout,
        ssl_context=ssl_context,
    )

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


def _inspect_remote_full_tree(
    *,
    api_base: str,
    repo: str,
    branch: str,
    token: str,
    timeout: float,
    ssl_context: ssl.SSLContext | None,
) -> tuple[str, str, str | None, dict[str, dict[str, Any]]]:
    base = api_base.rstrip("/")
    latest_sha, tree_sha, latest_msg, latest_date = _fetch_remote_head_commit(
        api_base=api_base,
        repo=repo,
        branch=branch,
        token=token,
        timeout=timeout,
        ssl_context=ssl_context,
    )

    tree_resp = _gh_get_json(
        f"{base}/repos/{repo}/git/trees/{tree_sha}?recursive=1",
        token=token,
        timeout=timeout,
        ssl_context=ssl_context,
    )
    if not isinstance(tree_resp, dict) or not isinstance(tree_resp.get("tree"), list):
        raise OtaError("Không đọc được cây tệp (Git Tree) từ GitHub.", status_code=502)
    if tree_resp.get("truncated") is True:
        raise OtaError("Cây tệp GitHub bị cắt ngắn; không thể cập nhật Full-OTA an toàn.", status_code=502)

    remote_files: dict[str, dict[str, Any]] = {}
    total_size = 0
    for entry in tree_resp["tree"]:
        if not isinstance(entry, dict) or entry.get("type") != "blob":
            continue
        rel_path = str(entry.get("path") or "")
        category = classify_ota_path(rel_path)
        if category is None:
            continue
        blob_sha = str(entry.get("sha") or "").strip()
        if not _SHA_RE.fullmatch(blob_sha):
            raise OtaError(f"Blob SHA không hợp lệ cho tệp '{rel_path}'.", status_code=502)
        size = int(entry.get("size") or 0)
        if size > MAX_FILE_BYTES:
            raise OtaError(
                f"Tệp '{rel_path}' vượt quá giới hạn OTA ({MAX_FILE_BYTES // (1024 * 1024)} MB).",
                status_code=502,
            )
        total_size += max(0, size)
        remote_files[rel_path] = {
            "sha": blob_sha,
            "size": size,
            "category": category,
        }

    if total_size > MAX_TOTAL_OTA_BYTES:
        raise OtaError("Tổng dung lượng gói cập nhật vượt quá giới hạn an toàn.", status_code=502)

    missing_py = [req for req in REQUIRED_PYTHON_FILES if req not in remote_files]
    if missing_py:
        raise OtaError(
            f"Thiếu tệp lõi Python bắt buộc trên GitHub: {', '.join(missing_py)}",
            status_code=502,
        )
    missing_ui = [
        name for name in ALLOWED_STATIC_FILES if f"toeic_web/static/{name}" not in remote_files
    ]
    if missing_ui:
        raise OtaError(
            f"Thiếu tệp giao diện bắt buộc trên GitHub: {', '.join(missing_ui)}",
            status_code=502,
        )

    return latest_sha, latest_msg, latest_date, remote_files


def _check_compare_changes(
    *,
    api_base: str,
    repo: str,
    from_sha: str,
    to_sha: str,
    token: str,
    timeout: float,
    ssl_context: ssl.SSLContext | None,
) -> tuple[bool, bool]:
    """Return ``(backend_changed, native_shell_changed)`` between two commits."""
    if not from_sha or not to_sha or from_sha == to_sha:
        return False, False
    try:
        comp = _gh_get_json(
            f"{api_base.rstrip('/')}/repos/{repo}/compare/{from_sha}...{to_sha}",
            token=token,
            timeout=timeout,
            ssl_context=ssl_context,
        )
    except OtaError:
        return False, False
    files = comp.get("files") if isinstance(comp, dict) else None
    if not isinstance(files, list):
        return False, False
    backend_changed = False
    native_changed = False
    for f in files:
        if not isinstance(f, dict):
            continue
        fname = str(f.get("filename") or "")
        if fname.endswith(".py") or fname.endswith(".kt") or fname.endswith(".kts"):
            backend_changed = True
        if fname.endswith(".kt") or fname.endswith(".kts") or fname in _NATIVE_SHELL_FILES:
            native_changed = True
    return backend_changed, native_changed


def _diff_full_tree(
    local_map: dict[str, tuple[str, Path]],
    remote_files: dict[str, dict[str, Any]],
    *,
    has_runtime_override: bool,
) -> dict[str, list[str]]:
    changed_py: list[str] = []
    changed_ui: list[str] = []
    changed_content: list[str] = []
    for rel_path in sorted(remote_files):
        meta = remote_files[rel_path]
        local_entry = local_map.get(rel_path)
        if local_entry is not None and local_entry[0] == meta["sha"]:
            continue
        cat = meta["category"]
        if cat == "python":
            changed_py.append(rel_path)
        elif cat == "ui":
            changed_ui.append(rel_path.split("/")[-1])
        elif cat == "content":
            changed_content.append(rel_path)

    removed: list[str] = []
    if has_runtime_override:
        for rel_path in sorted(local_map):
            if rel_path not in remote_files:
                removed.append(rel_path)
    else:
        for rel_path in sorted(local_map):
            if rel_path not in remote_files and rel_path.startswith("toeic_plan/"):
                removed.append(rel_path)

    return {
        "python": changed_py,
        "ui": changed_ui,
        "content": changed_content,
        "removed": removed,
    }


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
    override_runtime_dir: Path | None = None,
    bundled_plan_dir: Path | None = None,
    bundle_root: Path | None = None,
) -> dict[str, Any]:
    """Compare active local files against GitHub HEAD using exact Git Blob SHA-1s."""
    with _OTA_LOCK:
        st = _load_state(state_path)
        norm_repo = _normalize_repo(repo or st.get("repo"))
        norm_branch = _normalize_branch(branch or st.get("branch"))
        token = _read_optional_sync_token(sync_config_path)
        applied_sha = str(st.get("applied_sha") or "")

        if override_runtime_dir is None:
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
            backend_changed, native_changed = _check_compare_changes(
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
                "mode": "ui_only",
                "repo": norm_repo,
                "branch": norm_branch,
                "latest_sha": latest_sha,
                "latest_short_sha": latest_sha[:7],
                "latest_message": latest_msg,
                "latest_date": latest_date,
                "changed_ui_files": changed_ui_files,
                "changed_python_files": [],
                "changed_content_files": [],
                "removed_files": [],
                "total_changed_files": len(changed_ui_files),
                "ui_update_available": bool(changed_ui_files),
                "update_available": bool(changed_ui_files),
                "up_to_date": not changed_ui_files,
                "backend_changed": backend_changed,
                "native_changed": native_changed,
                "requires_restart": False,
                "status": get_status(
                    bundled_static_dir=bundled_static_dir,
                    override_static_dir=override_static_dir,
                    state_path=state_path,
                ),
            }

        latest_sha, latest_msg, latest_date, remote_files = _inspect_remote_full_tree(
            api_base=api_base,
            repo=norm_repo,
            branch=norm_branch,
            token=token,
            timeout=timeout,
            ssl_context=ssl_context,
        )
        local_map, has_rt = _collect_local_runtime_files(
            bundled_static_dir=bundled_static_dir,
            override_static_dir=override_static_dir,
            bundled_plan_dir=bundled_plan_dir,
            override_runtime_dir=override_runtime_dir,
            bundle_root=bundle_root,
        )
        diff = _diff_full_tree(local_map, remote_files, has_runtime_override=has_rt)
        changed_py = diff["python"]
        changed_ui = diff["ui"]
        changed_content = diff["content"]
        removed_files = diff["removed"]
        total_changed = len(changed_py) + len(changed_ui) + len(changed_content) + len(removed_files)

        _, native_changed = _check_compare_changes(
            api_base=api_base,
            repo=norm_repo,
            from_sha=applied_sha,
            to_sha=latest_sha,
            token=token,
            timeout=timeout,
            ssl_context=ssl_context,
        )
        requires_restart = bool(
            changed_py
            or changed_content
            or any(classify_ota_path(p) in {"python", "content"} for p in removed_files)
        )

        return {
            "ok": True,
            "supported": True,
            "mode": "full",
            "repo": norm_repo,
            "branch": norm_branch,
            "latest_sha": latest_sha,
            "latest_short_sha": latest_sha[:7],
            "latest_message": latest_msg,
            "latest_date": latest_date,
            "changed_ui_files": changed_ui,
            "changed_python_files": changed_py,
            "changed_content_files": changed_content,
            "removed_files": removed_files,
            "total_changed_files": total_changed,
            "ui_update_available": bool(changed_ui),
            "update_available": total_changed > 0,
            "up_to_date": total_changed == 0,
            "backend_changed": bool(changed_py),
            "native_changed": native_changed,
            "requires_restart": requires_restart,
            "status": get_status(
                bundled_static_dir=bundled_static_dir,
                override_static_dir=override_static_dir,
                state_path=state_path,
                override_runtime_dir=override_runtime_dir,
                bundled_plan_dir=bundled_plan_dir,
                bundle_root=bundle_root,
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


def _validate_ota_file(rel_path: str, category: str, raw: bytes, expected_git_sha: str) -> None:
    if len(raw) > MAX_FILE_BYTES:
        raise OtaError(f"Kích thước tệp '{rel_path}' vượt giới hạn ({len(raw)} bytes).", status_code=502)
    if not raw and not rel_path.endswith("__init__.py"):
        raise OtaError(f"Tệp '{rel_path}' rỗng không hợp lệ.", status_code=502)
    actual_git_sha = _git_blob_sha1(raw)
    if expected_git_sha and actual_git_sha != expected_git_sha:
        raise OtaError(f"Sai checksum Git Blob cho tệp '{rel_path}' (tệp bị lỗi khi tải).", status_code=502)
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise OtaError(f"Tệp '{rel_path}' không phải UTF-8 hợp lệ.", status_code=502) from exc

    if category == "ui":
        base_name = rel_path.rsplit("/", 1)[-1]
        if base_name == "index.html":
            if "<!DOCTYPE html>" not in text or "/static/platform_bridge.js" not in text or "/static/vocab.js" not in text:
                raise OtaError("Tệp index.html tải về không đúng cấu trúc TOEIC Study.", status_code=502)
        elif base_name == "icon.svg":
            if "<svg" not in text:
                raise OtaError("Tệp icon.svg tải về không hợp lệ.", status_code=502)
    elif category == "python":
        try:
            compile(text, rel_path, "exec")
        except SyntaxError as exc:
            raise OtaError(
                f"Tệp Python '{rel_path}' có lỗi cú pháp (dòng {exc.lineno}): {exc.msg}",
                status_code=502,
            ) from exc
    elif category == "content" and rel_path.endswith(".json"):
        try:
            json.loads(text)
        except json.JSONDecodeError as exc:
            raise OtaError(f"Tệp JSON '{rel_path}' không hợp lệ: {exc.msg}", status_code=502) from exc


def _rmtree_with_retry(
    path: Path,
    *,
    ignore_errors: bool = False,
    max_retries: int = 5,
    base_delay: float = 0.03,
) -> None:
    if not path.exists():
        return
    last_err: OSError | None = None
    for attempt in range(max(1, max_retries)):
        try:
            shutil.rmtree(path)
            return
        except FileNotFoundError:
            return
        except PermissionError as exc:
            last_err = exc
            if attempt + 1 >= max_retries:
                break
            time.sleep(base_delay * (2**attempt))
        except OSError as exc:
            last_err = exc
            break
    if not ignore_errors and last_err is not None:
        raise last_err


def _rename_with_retry(
    src: Path,
    dest: Path,
    *,
    max_retries: int = 5,
    base_delay: float = 0.03,
) -> None:
    last_err: OSError | None = None
    for attempt in range(max(1, max_retries)):
        try:
            src.rename(dest)
            return
        except PermissionError as exc:
            last_err = exc
            if attempt + 1 >= max_retries:
                break
            time.sleep(base_delay * (2**attempt))
    if last_err is not None:
        raise last_err


def _atomic_swap_dir(staging_dir: Path, target_dir: Path, backup_dir: Path) -> None:
    if backup_dir.exists():
        _rmtree_with_retry(backup_dir)
    if target_dir.exists():
        _rename_with_retry(target_dir, backup_dir)
    try:
        _rename_with_retry(staging_dir, target_dir)
    except Exception:
        if backup_dir.exists() and not target_dir.exists():
            try:
                _rename_with_retry(backup_dir, target_dir)
            except OSError:
                pass
        raise
    if backup_dir.exists():
        _rmtree_with_retry(backup_dir, ignore_errors=True)


def _apply_ui_only_update(
    *,
    bundled_static_dir: Path,
    override_static_dir: Path,
    state_path: Path | None,
    norm_repo: str,
    norm_branch: str,
    token: str,
    api_base: str,
    timeout: float,
    ssl_context: ssl.SSLContext | None,
) -> dict[str, Any]:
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
        _rmtree_with_retry(staging_dir)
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
        _atomic_swap_dir(staging_dir, ov_dir, backup_dir)
    except Exception:
        if staging_dir.exists():
            shutil.rmtree(staging_dir, ignore_errors=True)
        raise

    now_iso = _utc_now_iso()
    next_state = {
        "version": 1,
        "mode": "ui_only",
        "repo": norm_repo,
        "branch": norm_branch,
        "applied_sha": latest_sha,
        "applied_short_sha": latest_sha[:7],
        "commit_message": latest_msg,
        "updated_at": now_iso,
        "base_bundle_fingerprint": _compute_bundle_fingerprint(None),
        "runtime_active": False,
        "pending_restart": False,
        "last_boot_error": "",
        "files": file_meta,
    }
    _save_state(state_path, next_state)

    return {
        "ok": True,
        "mode": "ui_only",
        "applied_sha": latest_sha,
        "applied_short_sha": latest_sha[:7],
        "commit_message": latest_msg,
        "latest_date": latest_date,
        "updated_at": now_iso,
        "files_updated": changed_ui_files if changed_ui_files else list(ALLOWED_STATIC_FILES),
        "changed_python_files": [],
        "changed_ui_files": changed_ui_files,
        "changed_content_files": [],
        "removed_files": [],
        "downloaded_count": len(ALLOWED_STATIC_FILES),
        "reused_count": 0,
        "requires_restart": False,
        "status": get_status(
            bundled_static_dir=bundled_static_dir,
            override_static_dir=ov_dir,
            state_path=state_path,
        ),
    }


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
    override_runtime_dir: Path | None = None,
    bundled_plan_dir: Path | None = None,
    bundle_root: Path | None = None,
) -> dict[str, Any]:
    """Atomically download, verify, and activate the latest Full-OTA or UI-only update."""
    with _OTA_LOCK:
        if override_runtime_dir is None and override_static_dir is None:
            raise OtaError(
                "Đang chạy trực tiếp từ thư mục mã nguồn Linux — dùng 'git pull' thay cho tự cập nhật OTA.",
                status_code=400,
            )

        st = _load_state(state_path)
        norm_repo = _normalize_repo(repo or st.get("repo"))
        norm_branch = _normalize_branch(branch or st.get("branch"))
        token = _read_optional_sync_token(sync_config_path)

        if override_runtime_dir is None:
            assert override_static_dir is not None
            return _apply_ui_only_update(
                bundled_static_dir=bundled_static_dir,
                override_static_dir=override_static_dir,
                state_path=state_path,
                norm_repo=norm_repo,
                norm_branch=norm_branch,
                token=token,
                api_base=api_base,
                timeout=timeout,
                ssl_context=ssl_context,
            )

        latest_sha, latest_msg, latest_date, remote_files = _inspect_remote_full_tree(
            api_base=api_base,
            repo=norm_repo,
            branch=norm_branch,
            token=token,
            timeout=timeout,
            ssl_context=ssl_context,
        )
        local_map, has_rt = _collect_local_runtime_files(
            bundled_static_dir=bundled_static_dir,
            override_static_dir=override_static_dir,
            bundled_plan_dir=bundled_plan_dir,
            override_runtime_dir=override_runtime_dir,
            bundle_root=bundle_root,
        )
        diff = _diff_full_tree(local_map, remote_files, has_runtime_override=has_rt)
        changed_py = diff["python"]
        changed_ui = diff["ui"]
        changed_content = diff["content"]
        removed_files = diff["removed"]

        env_rt_root = _active_runtime_env_root()
        rt_dir = Path(override_runtime_dir).resolve()
        already_running_override = env_rt_root is not None and env_rt_root == rt_dir

        requires_restart = bool(
            changed_py
            or changed_content
            or any(classify_ota_path(p) in {"python", "content"} for p in removed_files)
            or (not already_running_override and bool(st.get("pending_restart")))
        )

        rt_dir.parent.mkdir(parents=True, exist_ok=True)
        staging_dir = rt_dir.parent / ".runtime.ota_staging"
        backup_dir = rt_dir.parent / ".runtime.ota_old"

        if staging_dir.exists():
            _rmtree_with_retry(staging_dir)
        staging_dir.mkdir(parents=True, exist_ok=True)
        staging_resolved = staging_dir.resolve()

        base = api_base.rstrip("/")
        downloaded_count = 0
        reused_count = 0
        file_meta: dict[str, dict[str, Any]] = {}
        total_written = 0

        try:
            for rel_path in sorted(remote_files):
                meta = remote_files[rel_path]
                category = meta["category"]
                expected_sha = meta["sha"]

                raw: bytes | None = None
                local_entry = local_map.get(rel_path)
                if local_entry is not None and local_entry[0] == expected_sha:
                    try:
                        cand_bytes = local_entry[1].read_bytes()
                        if _git_blob_sha1(cand_bytes) == expected_sha:
                            raw = cand_bytes
                            reused_count += 1
                    except OSError:
                        raw = None

                if raw is None:
                    raw = _gh_get(
                        f"{base}/repos/{norm_repo}/git/blobs/{expected_sha}",
                        token=token,
                        accept="application/vnd.github.raw+json",
                        timeout=timeout,
                        ssl_context=ssl_context,
                    )
                    downloaded_count += 1

                _validate_ota_file(rel_path, category, raw, expected_sha)
                total_written += len(raw)
                if total_written > MAX_TOTAL_OTA_BYTES:
                    raise OtaError("Tổng dung lượng tệp tải về vượt quá giới hạn an toàn.", status_code=502)

                target_file = (staging_resolved / rel_path).resolve()
                if not target_file.is_relative_to(staging_resolved):
                    raise OtaError(f"Đường dẫn tệp không an toàn: '{rel_path}'", status_code=502)
                target_file.parent.mkdir(parents=True, exist_ok=True)
                target_file.write_bytes(raw)
                file_meta[rel_path] = {
                    "category": category,
                    "git_sha": expected_sha,
                    "size": len(raw),
                }

            _atomic_swap_dir(staging_resolved, rt_dir, backup_dir)

            # For pure UI updates (no Python/content change), mirror static files into
            # override_static_dir immediately so the running server serves them on F5.
            if not requires_restart and override_static_dir is not None:
                ov_static = Path(override_static_dir).resolve()
                ov_static.parent.mkdir(parents=True, exist_ok=True)
                static_stage = ov_static.parent / ".static.ota_staging"
                static_backup = ov_static.parent / ".static.ota_old"
                if static_stage.exists():
                    _rmtree_with_retry(static_stage)
                shutil.copytree(rt_dir / "toeic_web" / "static", static_stage)
                _atomic_swap_dir(static_stage, ov_static, static_backup)
        except Exception:
            if staging_dir.exists():
                shutil.rmtree(staging_dir, ignore_errors=True)
            raise

        now_iso = _utc_now_iso()
        bundle_fp = _compute_bundle_fingerprint(bundle_root)
        counts = _count_categories(remote_files.keys())
        next_state = {
            "version": 2,
            "mode": "full",
            "repo": norm_repo,
            "branch": norm_branch,
            "applied_sha": latest_sha,
            "applied_short_sha": latest_sha[:7],
            "commit_message": latest_msg,
            "updated_at": now_iso,
            "base_bundle_fingerprint": bundle_fp,
            "runtime_active": already_running_override and not requires_restart,
            "pending_restart": requires_restart,
            "last_boot_error": "",
            "summary": {
                **counts,
                "downloaded": downloaded_count,
                "reused": reused_count,
            },
            "files": file_meta,
        }
        _save_state(state_path, next_state)

        files_updated = changed_py + [f"toeic_web/static/{n}" for n in changed_ui] + changed_content
        return {
            "ok": True,
            "mode": "full",
            "applied_sha": latest_sha,
            "applied_short_sha": latest_sha[:7],
            "commit_message": latest_msg,
            "latest_date": latest_date,
            "updated_at": now_iso,
            "files_updated": files_updated,
            "changed_python_files": changed_py,
            "changed_ui_files": changed_ui,
            "changed_content_files": changed_content,
            "removed_files": removed_files,
            "downloaded_count": downloaded_count,
            "reused_count": reused_count,
            "requires_restart": requires_restart,
            "status": get_status(
                bundled_static_dir=bundled_static_dir,
                override_static_dir=override_static_dir,
                state_path=state_path,
                override_runtime_dir=rt_dir,
                bundled_plan_dir=bundled_plan_dir,
                bundle_root=bundle_root,
            ),
        }


def rollback_update(
    *,
    bundled_static_dir: Path,
    override_static_dir: Path | None,
    state_path: Path | None,
    override_runtime_dir: Path | None = None,
    bundled_plan_dir: Path | None = None,
    bundle_root: Path | None = None,
) -> dict[str, Any]:
    """Remove all OTA runtime/UI overrides and restore the built-in bundled version."""
    with _OTA_LOCK:
        removed = False
        if override_runtime_dir is not None:
            rt_dir = Path(override_runtime_dir)
            if rt_dir.exists():
                _rmtree_with_retry(rt_dir)
                removed = True
        if override_static_dir is not None:
            ov_dir = Path(override_static_dir)
            if ov_dir.exists():
                _rmtree_with_retry(ov_dir)
                removed = True

        env_rt_root = _active_runtime_env_root()
        requires_restart = bool(
            override_runtime_dir is not None
            and env_rt_root is not None
            and env_rt_root == Path(override_runtime_dir).resolve()
        )

        st = _load_state(state_path)
        st["applied_sha"] = ""
        st["applied_short_sha"] = ""
        st["commit_message"] = ""
        st["updated_at"] = None
        st["runtime_active"] = False
        st["pending_restart"] = requires_restart
        st["last_boot_error"] = ""
        st["summary"] = {}
        st["files"] = {}
        _save_state(state_path, st)

        return {
            "ok": True,
            "rolled_back": removed,
            "requires_restart": requires_restart,
            "status": get_status(
                bundled_static_dir=bundled_static_dir,
                override_static_dir=override_static_dir,
                state_path=state_path,
                override_runtime_dir=override_runtime_dir,
                bundled_plan_dir=bundled_plan_dir,
                bundle_root=bundle_root,
            ),
        }
