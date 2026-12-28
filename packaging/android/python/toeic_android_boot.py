"""Embedded Python HTTP server entrypoint for the Android APK (via Chaquopy).

Pure Python 3.12 standard library. Invoked from Kotlin ``LocalServerManager``:
- Points ``TOEIC_BUNDLE_ROOT`` to the extracted read-only assets directory
  (``filesDir/bundle``) and ``TOEIC_DATA_DIR`` to persistent user storage
  (``filesDir/data``), ensuring APK upgrades never overwrite study progress.
- Starts ``toeic_web.server.create_server`` on ``127.0.0.1`` with an ephemeral
  port in a daemon thread and returns ``http://127.0.0.1:<port>``.
"""

from __future__ import annotations

import json
import os
import shutil
import threading
import zipfile
from pathlib import Path
from typing import Any

import toeic_ota_loader

_LOCK = threading.RLock()
_SERVER: Any | None = None
_THREAD: threading.Thread | None = None
_SERVER_URL: str = ""


def extract_bundle_zip(
    zip_path: str | Path,
    dest_dir: str | Path,
    fingerprint: str,
) -> bool:
    """Safely extract ``toeic_bundle.zip`` into ``dest_dir`` if fingerprint changed.

    Returns True if extraction ran, False if ``dest_dir`` already matches ``fingerprint``.
    Protects against Zip-Slip path traversal and uses atomic directory swap.
    """
    dest = Path(dest_dir).resolve()
    fp_file = dest / ".fingerprint"
    expected_fp = (fingerprint or "").strip()

    if expected_fp and fp_file.is_file():
        try:
            if fp_file.read_text(encoding="utf-8").strip() == expected_fp:
                return False
        except OSError:
            pass

    src_zip = Path(zip_path).resolve()
    if not src_zip.is_file():
        raise FileNotFoundError(f"Bundle archive not found: {src_zip}")

    staging = dest.parent / f".{dest.name}.staging"
    backup = dest.parent / f".{dest.name}.old"
    if staging.exists():
        shutil.rmtree(staging)
    staging.mkdir(parents=True, exist_ok=True)

    staging_resolved = staging.resolve()
    try:
        with zipfile.ZipFile(src_zip, "r") as zf:
            for info in zf.infolist():
                raw_name = info.filename
                if not raw_name or raw_name.startswith("/") or "\\" in raw_name:
                    raise ValueError(f"Unsafe zip entry path: {raw_name}")
                target = (staging_resolved / raw_name).resolve()
                if target != staging_resolved and not target.is_relative_to(staging_resolved):
                    raise ValueError(f"Zip-Slip entry rejected: {raw_name}")
                if info.is_dir():
                    target.mkdir(parents=True, exist_ok=True)
                    continue
                target.parent.mkdir(parents=True, exist_ok=True)
                with zf.open(info, "r") as src_stream, target.open("wb") as out_stream:
                    shutil.copyfileobj(src_stream, out_stream, length=65536)

        (staging_resolved / ".fingerprint").write_text(expected_fp + "\n", encoding="utf-8")

        if backup.exists():
            shutil.rmtree(backup)
        if dest.exists():
            dest.rename(backup)
        try:
            staging_resolved.rename(dest)
        except Exception:
            if backup.exists() and not dest.exists():
                backup.rename(dest)
            raise
        if backup.exists():
            shutil.rmtree(backup, ignore_errors=True)
    except Exception:
        if staging.exists():
            shutil.rmtree(staging, ignore_errors=True)
        raise

    return True


def _has_pending_ota_restart(data_dir: Path) -> bool:
    state_file = data_dir / "ota_state.json"
    if not state_file.is_file():
        return False
    try:
        parsed = json.loads(state_file.read_text(encoding="utf-8"))
        return isinstance(parsed, dict) and bool(parsed.get("pending_restart"))
    except (OSError, json.JSONDecodeError):
        return False


def start_server(
    bundle_root: str,
    data_dir: str,
    *,
    host: str = "127.0.0.1",
    port: int = 0,
    force_reload: bool = False,
) -> str:
    """Start (or reuse) the embedded loopback TOEIC Study HTTP server and return its URL."""
    global _SERVER, _THREAD, _SERVER_URL

    resolved_bundle = Path(bundle_root).expanduser().resolve()
    resolved_data = Path(data_dir).expanduser().resolve()
    needs_reload = bool(force_reload or _has_pending_ota_restart(resolved_data))
    if needs_reload:
        stop_server()

    with _LOCK:
        if (
            not needs_reload
            and _SERVER is not None
            and _THREAD is not None
            and _THREAD.is_alive()
            and _SERVER_URL
        ):
            return _SERVER_URL

        if not (resolved_bundle / "toeic_plan").is_dir():
            raise FileNotFoundError(f"Missing extracted toeic_plan directory under {resolved_bundle}")
        if not (resolved_bundle / "toeic_web" / "static").is_dir():
            raise FileNotFoundError(f"Missing extracted static directory under {resolved_bundle}")

        os.environ["TOEIC_BUNDLE_ROOT"] = str(resolved_bundle)
        os.environ["TOEIC_DATA_DIR"] = str(resolved_data)

        def _boot_server(_ota_info: dict[str, Any]) -> Any:
            from toeic_web import runtime_paths
            from toeic_web.server import create_server

            paths = runtime_paths.resolve_runtime_paths(
                plan_dir=resolved_bundle / "toeic_plan",
                data_dir=resolved_data,
                seed_writable=True,
            )
            return create_server(
                host=host,
                port=port,
                plan_dir=paths.plan_dir,
                bundled_plan_dir=paths.bundled_plan_dir,
                error_log_path=paths.error_log_path,
                history_path=paths.history_path,
                vocab_path=paths.vocab_path,
                sync_config_path=paths.sync_config_path,
                override_static_dir=paths.override_static_dir,
                override_runtime_dir=paths.override_runtime_dir,
                ota_state_path=paths.ota_state_path,
            )

        server = toeic_ota_loader.boot_with_ota_fallback(
            resolved_data,
            resolved_bundle,
            _boot_server,
            purge_loaded=needs_reload,
        )
        bound_host, bound_port = server.server_address[:2]
        display_host = "127.0.0.1" if bound_host in {"0.0.0.0", ""} else bound_host
        url = f"http://{display_host}:{bound_port}"

        thread = threading.Thread(
            target=server.serve_forever,
            kwargs={"poll_interval": 0.2},
            name="toeic-android-http",
            daemon=True,
        )
        thread.start()

        _SERVER = server
        _THREAD = thread
        _SERVER_URL = url
        return url


def restart_server(
    bundle_root: str,
    data_dir: str,
    *,
    host: str = "127.0.0.1",
    port: int = 0,
) -> str:
    """Stop any running server and boot fresh with Full-OTA module reload."""
    return start_server(
        bundle_root,
        data_dir,
        host=host,
        port=port,
        force_reload=True,
    )


def get_server_url() -> str:
    """Return the active loopback URL if the server is running, else empty string."""
    with _LOCK:
        if _SERVER is not None and _THREAD is not None and _THREAD.is_alive():
            return _SERVER_URL
        return ""


def stop_server(timeout: float = 5.0) -> None:
    """Cleanly stop the embedded HTTP server if running."""
    global _SERVER, _THREAD, _SERVER_URL

    with _LOCK:
        srv = _SERVER
        th = _THREAD
        _SERVER = None
        _THREAD = None
        _SERVER_URL = ""

    if srv is not None:
        try:
            srv.shutdown()
        finally:
            srv.server_close()
    if th is not None:
        th.join(timeout=timeout)
