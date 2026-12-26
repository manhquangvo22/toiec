"""Zero-dependency bootstrap loader for Full-OTA runtime overrides (Windows EXE & Android APK).

Pure Python 3.12 standard library. Deliberately imports NOTHING from ``toeic_web`` so it can
install a high-priority ``MetaPathFinder`` at ``sys.meta_path[0]`` BEFORE ``toeic_web`` is
loaded from PyInstaller's ``FrozenImporter`` or Chaquopy's ``AssetFinder``.

Safety guarantees:
- Intercepts ONLY the ``toeic_web`` package hierarchy (never stdlib or native bindings).
- Rejects symlinks and path traversal outside ``<data_dir>/overrides/runtime/toeic_web``.
- Tracks ``base_bundle_fingerprint`` so installing a newer APK/EXE automatically clears
  stale OTA overrides instead of letting an older override shadow the new binary.
- Provides automatic boot-time quarantine & rollback to bundled ``toeic_web`` if an OTA
  Python update raises any import or startup error.
"""

from __future__ import annotations

import hashlib
import importlib
import importlib.abc
import importlib.machinery
import importlib.util
import json
import os
import re
import shutil
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, TypeVar

T = TypeVar("T")

RUNTIME_OVERRIDE_REL = Path("overrides") / "runtime"
STATIC_OVERRIDE_REL = Path("overrides") / "static"

ENV_RUNTIME_ROOT = "TOEIC_OTA_RUNTIME_ROOT"
ENV_ACTIVE_SHA = "TOEIC_OTA_ACTIVE_SHA"
ENV_BUNDLE_FP = "TOEIC_OTA_BUNDLE_FP"

APP_DIR_NAME_WINDOWS = "TOEICStudy"
APP_DIR_NAME_POSIX = "toeic-study"
PORTABLE_SENTINEL = "portable.flag"

_SAFE_IDENT_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
_EXE_HASH_WINDOW = 65536


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def is_frozen_bundle() -> bool:
    return bool(getattr(sys, "frozen", False))


def get_bundle_root() -> Path:
    """Return read-only application root (PyInstaller _MEIPASS, env override, or repo root)."""
    meipass = getattr(sys, "_MEIPASS", None)
    if is_frozen_bundle() and meipass:
        return Path(meipass).resolve()
    env_root = (os.environ.get("TOEIC_BUNDLE_ROOT") or "").strip()
    if env_root:
        return Path(env_root).expanduser().resolve()
    return Path(__file__).resolve().parent


def get_executable_dir() -> Path:
    if is_frozen_bundle():
        return Path(sys.executable).resolve().parent
    return get_bundle_root()


def resolve_data_dir(explicit_data_dir: Path | str | None = None) -> Path | None:
    """Mirror ``toeic_web.runtime_paths.resolve_data_dir`` without importing ``toeic_web``."""
    if explicit_data_dir is not None and str(explicit_data_dir).strip():
        return Path(explicit_data_dir).expanduser().resolve()

    env_dir = (os.environ.get("TOEIC_DATA_DIR") or "").strip()
    if env_dir:
        return Path(env_dir).expanduser().resolve()

    if not is_frozen_bundle():
        return None

    exe_dir = get_executable_dir()
    if (exe_dir / PORTABLE_SENTINEL).is_file() or (exe_dir / "data").is_dir():
        return (exe_dir / "data").resolve()

    if os.name == "nt":
        base = (
            os.environ.get("LOCALAPPDATA")
            or os.environ.get("APPDATA")
            or str(Path.home())
        )
        return (Path(base) / APP_DIR_NAME_WINDOWS).resolve()

    xdg = (os.environ.get("XDG_DATA_HOME") or "").strip()
    base_posix = Path(xdg) if xdg else (Path.home() / ".local" / "share")
    return (base_posix / APP_DIR_NAME_POSIX).resolve()


def compute_bundle_fingerprint(bundle_root: Path | str | None = None) -> str:
    """Compute a deterministic fingerprint identifying the installed APK/EXE bundle.

    On Android, reuses ``<bundle_root>/.fingerprint`` written during bundle extraction.
    On Windows / source trees, hashes bundled static assets, on-disk Python sources (when
    present), pack manifest names/sizes, and (for frozen executables) executable identity
    slices so reinstalling a newer binary reliably invalidates older OTA overrides.
    """
    root = (
        Path(bundle_root).expanduser().resolve()
        if bundle_root is not None
        else get_bundle_root()
    )
    fp_file = root / ".fingerprint"
    if fp_file.is_file() and not fp_file.is_symlink():
        try:
            text = fp_file.read_text(encoding="utf-8").strip()
            if text:
                return text
        except OSError:
            pass

    hasher = hashlib.sha256()

    static_dir = root / "toeic_web" / "static"
    if static_dir.is_dir():
        for path in sorted(static_dir.rglob("*")):
            if path.is_file() and not path.is_symlink():
                try:
                    rel = path.relative_to(root).as_posix()
                    hasher.update(rel.encode("utf-8"))
                    hasher.update(b"\0")
                    hasher.update(path.read_bytes())
                    hasher.update(b"\0")
                except OSError:
                    continue

    py_dir = root / "toeic_web"
    if py_dir.is_dir():
        for path in sorted(py_dir.glob("*.py")):
            if path.is_file() and not path.is_symlink():
                try:
                    rel = path.relative_to(root).as_posix()
                    hasher.update(rel.encode("utf-8"))
                    hasher.update(b"\0")
                    hasher.update(path.read_bytes())
                    hasher.update(b"\0")
                except OSError:
                    continue

    packs_dir = root / "toeic_plan" / "packs"
    if packs_dir.is_dir():
        for path in sorted(packs_dir.glob("*.json")):
            if path.is_file() and not path.is_symlink():
                try:
                    st = path.stat()
                    hasher.update(f"pack:{path.name}:{st.st_size}\0".encode("utf-8"))
                except OSError:
                    continue

    if is_frozen_bundle():
        exe_path = Path(sys.executable)
        if exe_path.is_file():
            try:
                st = exe_path.stat()
                hasher.update(f"exe:{exe_path.name}:{st.st_size}\0".encode("utf-8"))
                with exe_path.open("rb") as fh:
                    hasher.update(fh.read(_EXE_HASH_WINDOW))
                    if st.st_size > _EXE_HASH_WINDOW:
                        fh.seek(max(0, st.st_size - _EXE_HASH_WINDOW))
                        hasher.update(fh.read(_EXE_HASH_WINDOW))
            except OSError:
                pass

    return f"bundle:{hasher.hexdigest()[:16]}"


def _is_contained_non_symlink(root: Path, rel_parts: tuple[str, ...]) -> Path | None:
    """Resolve ``root / *rel_parts`` ensuring zero symlinks and strict containment."""
    resolved_root = root.resolve()
    cur = resolved_root
    for part in rel_parts:
        cur = cur / part
        if cur.is_symlink():
            return None
    try:
        resolved = cur.resolve()
    except OSError:
        return None
    if resolved != resolved_root and not resolved.is_relative_to(resolved_root):
        return None
    return resolved


class ToeicWebOverrideFinder(importlib.abc.MetaPathFinder):
    """High-priority MetaPathFinder loading ``toeic_web`` from an OTA runtime directory."""

    def __init__(self, runtime_root: Path) -> None:
        self.runtime_root = Path(runtime_root).resolve()
        self.pkg_dir = (self.runtime_root / "toeic_web").resolve()

    def find_spec(
        self,
        fullname: str,
        path: Any = None,
        target: Any = None,
    ) -> importlib.machinery.ModuleSpec | None:
        if fullname != "toeic_web" and not fullname.startswith("toeic_web."):
            return None
        parts = fullname.split(".")
        if any(not _SAFE_IDENT_RE.fullmatch(seg) for seg in parts):
            return None
        if not self.pkg_dir.is_dir() or self.pkg_dir.is_symlink():
            return None

        if fullname == "toeic_web":
            init_file = _is_contained_non_symlink(self.pkg_dir, ("__init__.py",))
            if init_file is None or not init_file.is_file():
                return None
            return importlib.util.spec_from_file_location(
                "toeic_web",
                str(init_file),
                submodule_search_locations=[str(self.pkg_dir)],
            )

        sub_parts = tuple(parts[1:])
        pkg_init = _is_contained_non_symlink(self.pkg_dir, sub_parts + ("__init__.py",))
        if pkg_init is not None and pkg_init.is_file():
            return importlib.util.spec_from_file_location(
                fullname,
                str(pkg_init),
                submodule_search_locations=[str(pkg_init.parent)],
            )

        mod_file = _is_contained_non_symlink(
            self.pkg_dir,
            sub_parts[:-1] + (f"{sub_parts[-1]}.py",),
        )
        if mod_file is not None and mod_file.is_file():
            return importlib.util.spec_from_file_location(fullname, str(mod_file))
        return None


def _read_state(state_path: Path) -> dict[str, Any]:
    if not state_path.is_file():
        return {}
    try:
        parsed = json.loads(state_path.read_text(encoding="utf-8"))
        return parsed if isinstance(parsed, dict) else {}
    except (OSError, json.JSONDecodeError):
        return {}


def _atomic_write_json(path: Path, data: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(
        prefix=f".{path.name}.",
        suffix=".tmp",
        dir=str(path.parent),
    )
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as fh:
            json.dump(data, fh, indent=2, ensure_ascii=False)
            fh.write("\n")
        if os.name != "nt":
            os.chmod(tmp_name, 0o644)
        for attempt in range(5):
            try:
                os.replace(tmp_name, path)
                return
            except PermissionError:
                if attempt >= 4:
                    raise
                time.sleep(0.02 * (2**attempt))
    except Exception:
        if os.path.exists(tmp_name):
            try:
                os.unlink(tmp_name)
            except OSError:
                pass
        raise


def remove_override_finders() -> int:
    """Remove all ``ToeicWebOverrideFinder`` entries from ``sys.meta_path``."""
    before = len(sys.meta_path)
    sys.meta_path[:] = [
        f for f in sys.meta_path if not isinstance(f, ToeicWebOverrideFinder)
    ]
    removed = before - len(sys.meta_path)
    if removed:
        importlib.invalidate_caches()
    return removed


def purge_toeic_web_modules() -> list[str]:
    """Remove ``toeic_web`` and its submodules from ``sys.modules``."""
    removed = [
        name
        for name in list(sys.modules)
        if name == "toeic_web" or name.startswith("toeic_web.")
    ]
    for name in removed:
        sys.modules.pop(name, None)
    importlib.invalidate_caches()
    return removed


def is_valid_runtime_override_dir(runtime_dir: Path) -> bool:
    """Check whether ``runtime_dir`` contains a structurally complete Full-OTA snapshot."""
    if not runtime_dir.is_dir() or runtime_dir.is_symlink():
        return False
    pkg_dir = runtime_dir / "toeic_web"
    if not pkg_dir.is_dir() or pkg_dir.is_symlink():
        return False
    required = (
        pkg_dir / "__init__.py",
        pkg_dir / "server.py",
        pkg_dir / "runtime_paths.py",
        pkg_dir / "ota_updater.py",
        pkg_dir / "static" / "index.html",
    )
    for req in required:
        if req.is_symlink() or not req.is_file():
            return False
    return True


def activate_runtime_override(
    data_dir: Path | str | None,
    bundle_root: Path | str | None = None,
    *,
    ota_state_path: Path | str | None = None,
    purge_loaded: bool = False,
) -> dict[str, Any]:
    """Install the OTA ``MetaPathFinder`` if a valid, non-stale Full-OTA runtime exists."""
    current_fp = compute_bundle_fingerprint(bundle_root)
    os.environ[ENV_BUNDLE_FP] = current_fp

    if data_dir is None or not str(data_dir).strip():
        remove_override_finders()
        os.environ.pop(ENV_RUNTIME_ROOT, None)
        os.environ.pop(ENV_ACTIVE_SHA, None)
        return {
            "active": False,
            "reason": "no_data_dir",
            "bundle_fingerprint": current_fp,
        }

    data_path = Path(data_dir).expanduser().resolve()
    runtime_dir = (data_path / RUNTIME_OVERRIDE_REL).resolve()
    static_dir = (data_path / STATIC_OVERRIDE_REL).resolve()
    state_file = (
        Path(ota_state_path).expanduser().resolve()
        if ota_state_path is not None
        else (data_path / "ota_state.json").resolve()
    )
    state = _read_state(state_file)

    saved_fp = str(state.get("base_bundle_fingerprint") or "").strip()
    if saved_fp and current_fp and saved_fp != current_fp:
        # Installed APK/EXE changed since OTA was applied -> clear stale overrides
        if runtime_dir.exists():
            shutil.rmtree(runtime_dir, ignore_errors=True)
        if static_dir.exists():
            shutil.rmtree(static_dir, ignore_errors=True)
        state["applied_sha"] = ""
        state["applied_short_sha"] = ""
        state["commit_message"] = ""
        state["updated_at"] = None
        state["files"] = {}
        state["runtime_active"] = False
        state["pending_restart"] = False
        state["base_bundle_fingerprint"] = current_fp
        state["cleared_stale_from_bundle"] = saved_fp
        try:
            _atomic_write_json(state_file, state)
        except OSError:
            pass
        remove_override_finders()
        if purge_loaded:
            purge_toeic_web_modules()
        os.environ.pop(ENV_RUNTIME_ROOT, None)
        os.environ.pop(ENV_ACTIVE_SHA, None)
        return {
            "active": False,
            "reason": "bundle_upgraded",
            "bundle_fingerprint": current_fp,
            "cleared_stale_from": saved_fp,
        }

    if not is_valid_runtime_override_dir(runtime_dir):
        remove_override_finders()
        os.environ.pop(ENV_RUNTIME_ROOT, None)
        os.environ.pop(ENV_ACTIVE_SHA, None)
        return {
            "active": False,
            "reason": "not_installed",
            "bundle_fingerprint": current_fp,
        }

    # Clear any older UI-only override directory so the booted runtime snapshot's static UI is authoritative
    if static_dir.exists() and not static_dir.is_symlink():
        shutil.rmtree(static_dir, ignore_errors=True)

    remove_override_finders()
    if purge_loaded:
        purge_toeic_web_modules()
    sys.meta_path.insert(0, ToeicWebOverrideFinder(runtime_dir))
    importlib.invalidate_caches()

    applied_sha = str(state.get("applied_sha") or "").strip()
    os.environ[ENV_RUNTIME_ROOT] = str(runtime_dir)
    os.environ[ENV_ACTIVE_SHA] = applied_sha

    if state and (state.get("pending_restart") or not state.get("runtime_active")):
        state["pending_restart"] = False
        state["runtime_active"] = True
        state.pop("last_boot_error", None)
        try:
            _atomic_write_json(state_file, state)
        except OSError:
            pass

    plan_override = runtime_dir / "toeic_plan"
    return {
        "active": True,
        "reason": "activated",
        "runtime_dir": runtime_dir,
        "python_dir": runtime_dir / "toeic_web",
        "static_dir": runtime_dir / "toeic_web" / "static",
        "plan_dir": plan_override if plan_override.is_dir() and not plan_override.is_symlink() else None,
        "applied_sha": applied_sha,
        "bundle_fingerprint": current_fp,
    }


def deactivate_and_quarantine(
    data_dir: Path | str | None,
    reason: str,
    *,
    ota_state_path: Path | str | None = None,
) -> None:
    """Tear down a broken OTA runtime override and restore clean bundled imports."""
    remove_override_finders()
    purge_toeic_web_modules()
    os.environ.pop(ENV_RUNTIME_ROOT, None)
    os.environ.pop(ENV_ACTIVE_SHA, None)

    if data_dir is None or not str(data_dir).strip():
        return
    data_path = Path(data_dir).expanduser().resolve()
    runtime_dir = (data_path / RUNTIME_OVERRIDE_REL).resolve()
    if runtime_dir.exists():
        shutil.rmtree(runtime_dir, ignore_errors=True)

    state_file = (
        Path(ota_state_path).expanduser().resolve()
        if ota_state_path is not None
        else (data_path / "ota_state.json").resolve()
    )
    state = _read_state(state_file)
    state["applied_sha"] = ""
    state["applied_short_sha"] = ""
    state["commit_message"] = ""
    state["updated_at"] = None
    state["files"] = {}
    state["runtime_active"] = False
    state["pending_restart"] = False
    state["last_boot_error"] = str(reason or "unknown boot error")[:500]
    state["last_boot_error_at"] = _utc_now_iso()
    try:
        _atomic_write_json(state_file, state)
    except OSError:
        pass


def boot_with_ota_fallback(
    data_dir: Path | str | None,
    bundle_root: Path | str | None,
    start_fn: Callable[[dict[str, Any]], T],
    *,
    ota_state_path: Path | str | None = None,
    purge_loaded: bool = False,
) -> T:
    """Activate Full-OTA runtime (if present), run ``start_fn``, and auto-rollback on error."""
    info = activate_runtime_override(
        data_dir,
        bundle_root,
        ota_state_path=ota_state_path,
        purge_loaded=purge_loaded,
    )
    try:
        return start_fn(info)
    except Exception as exc:
        if not info.get("active"):
            raise
        reason = f"{type(exc).__name__}: {exc}"
        if sys.stderr is not None:
            print(
                f"[TOEIC OTA] Runtime override boot failed ({reason}); rolling back to bundled version.",
                file=sys.stderr,
                flush=True,
            )
        deactivate_and_quarantine(data_dir, reason, ota_state_path=ota_state_path)
        fallback_info = {
            "active": False,
            "reason": "rolled_back_after_boot_error",
            "boot_error": reason,
            "bundle_fingerprint": info.get("bundle_fingerprint", ""),
        }
        return start_fn(fallback_info)
