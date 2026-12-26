"""Cross-platform path resolution, first-run data seeding, and Windows-safe atomic JSON I/O.

Pure Python 3.12 standard library. Supports:
- Standard source-tree runs (Linux / macOS / Windows) with backward-compatible paths.
- Explicit writable data directory via `--data-dir` or `TOEIC_DATA_DIR`.
- PyInstaller frozen bundles (`sys.frozen` / `sys._MEIPASS`), keeping read-only assets
  inside the bundle and writable progress (`error_log.json`, `study_history.json`,
  `vocab_data.json`) in either portable `./data` or `%LOCALAPPDATA%/TOEICStudy`.
"""

from __future__ import annotations

import json
import os
import shutil
import sys
import tempfile
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

APP_DIR_NAME_WINDOWS = "TOEICStudy"
APP_DIR_NAME_POSIX = "toeic-study"
PORTABLE_SENTINEL = "portable.flag"


@dataclass(frozen=True)
class RuntimePaths:
    bundle_root: Path
    static_dir: Path
    plan_dir: Path
    data_dir: Path | None
    error_log_path: Path
    history_path: Path
    vocab_path: Path
    sync_config_path: Path
    override_static_dir: Path | None = None
    ota_state_path: Path | None = None
    bundled_plan_dir: Path | None = None
    override_runtime_dir: Path | None = None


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
    return Path(__file__).resolve().parent.parent


def get_executable_dir() -> Path:
    if is_frozen_bundle():
        return Path(sys.executable).resolve().parent
    return get_bundle_root()


def get_static_dir() -> Path:
    candidate = get_bundle_root() / "toeic_web" / "static"
    if candidate.is_dir():
        return candidate.resolve()
    return (Path(__file__).resolve().parent / "static").resolve()


def get_default_plan_dir() -> Path:
    candidate = get_bundle_root() / "toeic_plan"
    if candidate.is_dir():
        return candidate.resolve()
    return (Path(__file__).resolve().parent.parent / "toeic_plan").resolve()


def resolve_data_dir(explicit_data_dir: Path | str | None = None) -> Path | None:
    """Resolve writable user data directory when explicitly requested or frozen."""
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


def _empty_error_log_schema() -> dict[str, Any]:
    now_iso = datetime.now(timezone.utc).replace(microsecond=0).isoformat()
    return {
        "meta": {
            "version": 1,
            "created_at": now_iso,
            "updated_at": now_iso,
            "source_csv": "",
            "source_stats": "",
        },
        "part_metrics": {
            f"Part {i}": {
                "answered": 0,
                "correct": 0,
                "wrong": 0,
                "accuracy_pct": None,
                "error_rate_pct": None,
            }
            for i in range(1, 8)
        },
        "items": {},
    }


def atomic_write_json(
    path: str | Path,
    data: Any,
    *,
    chmod_mode: int | None = 0o644,
    max_retries: int = 5,
    base_delay: float = 0.02,
) -> None:
    """Write UTF-8 JSON atomically via temp file + os.replace with Windows retry."""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(
        prefix=f".{target.name}.",
        suffix=".tmp",
        dir=str(target.parent),
    )
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as fh:
            json.dump(data, fh, indent=2, ensure_ascii=False)
            fh.write("\n")
        if os.name != "nt" and chmod_mode is not None:
            os.chmod(tmp_name, chmod_mode)

        last_err: OSError | None = None
        for attempt in range(max(1, max_retries)):
            try:
                os.replace(tmp_name, target)
                last_err = None
                break
            except PermissionError as exc:
                last_err = exc
                if attempt + 1 >= max_retries:
                    raise
                time.sleep(base_delay * (2**attempt))
        if last_err is not None:
            raise last_err
    except Exception:
        if os.path.exists(tmp_name):
            try:
                os.unlink(tmp_name)
            except OSError:
                pass
        raise


def _seed_file_if_missing(
    dest: Path,
    seed_src: Path | None,
    fallback_json: dict[str, Any] | None = None,
) -> None:
    if dest.exists():
        return
    dest.parent.mkdir(parents=True, exist_ok=True)
    if seed_src is not None and seed_src.is_file():
        shutil.copy2(seed_src, dest)
        return
    if fallback_json is not None:
        atomic_write_json(dest, fallback_json)


def resolve_runtime_paths(
    *,
    plan_dir: Path | str | None = None,
    data_dir: Path | str | None = None,
    error_log_path: Path | str | None = None,
    history_path: Path | str | None = None,
    vocab_path: Path | str | None = None,
    seed_writable: bool = True,
) -> RuntimePaths:
    """Resolve all read-only and writable paths cleanly across source & frozen runs."""
    bundle_root = get_bundle_root()
    static_dir = get_static_dir()
    resolved_bundled_plan = (
        Path(plan_dir).expanduser().resolve()
        if plan_dir is not None
        else get_default_plan_dir()
    )
    resolved_data_dir = resolve_data_dir(data_dir)
    resolved_override_runtime = (
        (resolved_data_dir / "overrides" / "runtime").resolve()
        if resolved_data_dir is not None
        else None
    )
    active_ota_root = (os.environ.get("TOEIC_OTA_RUNTIME_ROOT") or "").strip()
    ota_plan_candidate = (
        (resolved_override_runtime / "toeic_plan").resolve()
        if resolved_override_runtime is not None
        else None
    )
    if (
        resolved_override_runtime is not None
        and active_ota_root
        and Path(active_ota_root).expanduser().resolve() == resolved_override_runtime
        and ota_plan_candidate is not None
        and ota_plan_candidate.is_dir()
        and not ota_plan_candidate.is_symlink()
    ):
        resolved_plan = ota_plan_candidate
    else:
        resolved_plan = resolved_bundled_plan

    seed_error_log = resolved_bundled_plan / "error_log.json"
    seed_history = bundle_root / "toeic_web" / "study_history.json"
    seed_vocab = bundle_root / "toeic_web" / "vocab_data.json"

    if error_log_path is not None:
        resolved_error_log = Path(error_log_path).expanduser().resolve()
    elif resolved_data_dir is not None:
        resolved_error_log = (resolved_data_dir / "error_log.json").resolve()
    else:
        resolved_error_log = seed_error_log.resolve()

    if history_path is not None:
        resolved_history = Path(history_path).expanduser().resolve()
    elif resolved_data_dir is not None:
        resolved_history = (resolved_data_dir / "study_history.json").resolve()
    else:
        resolved_history = seed_history.resolve()

    if vocab_path is not None:
        resolved_vocab = Path(vocab_path).expanduser().resolve()
    elif resolved_data_dir is not None:
        resolved_vocab = (resolved_data_dir / "vocab_data.json").resolve()
    else:
        resolved_vocab = seed_vocab.resolve()

    if seed_writable and resolved_data_dir is not None:
        resolved_data_dir.mkdir(parents=True, exist_ok=True)
        if error_log_path is None:
            _seed_file_if_missing(
                resolved_error_log,
                seed_error_log if seed_error_log != resolved_error_log else None,
                fallback_json=_empty_error_log_schema(),
            )
        if history_path is None:
            _seed_file_if_missing(
                resolved_history,
                seed_history if seed_history != resolved_history else None,
                fallback_json={"version": 1, "sessions": [], "pack_status": {}},
            )
        if vocab_path is None:
            _seed_file_if_missing(
                resolved_vocab,
                seed_vocab if seed_vocab != resolved_vocab else None,
                fallback_json=None,
            )

    resolved_sync_config = (
        (resolved_data_dir / "sync_config.json").resolve()
        if resolved_data_dir is not None
        else (resolved_history.parent / "sync_config.json").resolve()
    )
    resolved_override_static = (
        (resolved_data_dir / "overrides" / "static").resolve()
        if resolved_data_dir is not None
        else None
    )
    resolved_ota_state = (
        (resolved_data_dir / "ota_state.json").resolve()
        if resolved_data_dir is not None
        else (resolved_history.parent / "ota_state.json").resolve()
    )

    return RuntimePaths(
        bundle_root=bundle_root,
        static_dir=static_dir,
        plan_dir=resolved_plan,
        data_dir=resolved_data_dir,
        error_log_path=resolved_error_log,
        history_path=resolved_history,
        vocab_path=resolved_vocab,
        sync_config_path=resolved_sync_config,
        override_static_dir=resolved_override_static,
        ota_state_path=resolved_ota_state,
        bundled_plan_dir=resolved_bundled_plan,
        override_runtime_dir=resolved_override_runtime,
    )


def ensure_safe_stdio() -> None:
    """Prevent crashes under PyInstaller --windowed on Windows where stdout/stderr are None."""
    if sys.stdout is None:
        sys.stdout = open(os.devnull, "w", encoding="utf-8")  # noqa: SIM115
    if sys.stderr is None:
        sys.stderr = open(os.devnull, "w", encoding="utf-8")  # noqa: SIM115
