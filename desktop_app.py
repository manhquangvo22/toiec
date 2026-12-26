#!/usr/bin/env python3
"""Standalone desktop application launcher for TOEIC Study (Windows / Linux / macOS).

Runs the local ThreadingHTTPServer on 127.0.0.1 (ephemeral port by default) in a
background daemon thread and opens a dedicated native window via PyWebView
(Edge WebView2 on Windows). Gracefully falls back to Edge/Chrome `--app` mode
or the default web browser if PyWebView is not installed.
"""

from __future__ import annotations

import argparse
import ctypes
import hashlib
import json
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import urllib.request
import webbrowser
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Callable, Iterator

import toeic_ota_loader

APP_TITLE = "TOEIC Study — Luyện đề & Ôn tập"
_RUNNING_URL_FILE = ".running_url"


def _ensure_safe_stdio() -> None:
    if sys.stdout is None:
        sys.stdout = open(os.devnull, "w", encoding="utf-8")  # noqa: SIM115
    if sys.stderr is None:
        sys.stderr = open(os.devnull, "w", encoding="utf-8")  # noqa: SIM115


def build_arg_parser() -> argparse.ArgumentParser:
    arg_parser = argparse.ArgumentParser(
        prog="desktop_app.py",
        description="Run TOEIC Study as a standalone desktop application.",
    )
    arg_parser.add_argument(
        "--host",
        default="127.0.0.1",
        help="Host interface to bind (default: 127.0.0.1)",
    )
    arg_parser.add_argument(
        "--port",
        type=int,
        default=0,
        help="TCP port to bind (default: 0 = automatic free local port)",
    )
    arg_parser.add_argument(
        "--data-dir",
        type=Path,
        default=None,
        help="Writable user data directory (default: portable ./data or %%LOCALAPPDATA%%\\TOEICStudy when frozen)",
    )
    arg_parser.add_argument(
        "--plan-dir",
        type=Path,
        default=None,
        help="Optional override path to toeic_plan directory",
    )
    arg_parser.add_argument(
        "--error-log",
        type=Path,
        default=None,
        help="Optional override path to error_log.json",
    )
    arg_parser.add_argument(
        "--history-path",
        type=Path,
        default=None,
        help="Optional override path to study_history.json",
    )
    arg_parser.add_argument(
        "--vocab-path",
        type=Path,
        default=None,
        help="Optional override path to vocab_data.json",
    )
    arg_parser.add_argument(
        "--browser-only",
        action="store_true",
        help="Launch in Edge/Chrome app mode or default browser instead of PyWebView",
    )
    arg_parser.add_argument(
        "--smoke-test",
        action="store_true",
        help="Boot the local server headlessly, verify core APIs/assets, and exit",
    )
    arg_parser.add_argument(
        "--smoke-report",
        type=Path,
        default=None,
        help="Optional path to write JSON results from --smoke-test (useful on Windows GUI builds)",
    )
    return arg_parser


def _is_health_ok(url: str, timeout: float = 1.0) -> bool:
    try:
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with opener.open(f"{url.rstrip('/')}/api/health", timeout=timeout) as resp:
            return int(resp.status) == 200
    except Exception:
        return False


@contextmanager
def _windows_single_instance_mutex(identity_key: str) -> Iterator[bool]:
    """Acquire a Windows named mutex to avoid duplicate frozen instances on one data dir.

    Yields True if this process owns the primary instance, False if another instance holds it.
    On non-Windows platforms always yields True.
    """
    if os.name != "nt":
        yield True
        return

    digest = hashlib.sha256(identity_key.encode("utf-8")).hexdigest()[:16]
    mutex_name = f"Local\\TOEICStudyApp_{digest}"
    kernel32 = ctypes.windll.kernel32  # type: ignore[attr-defined]
    handle = kernel32.CreateMutexW(None, False, mutex_name)
    last_err = kernel32.GetLastError()
    already_exists = last_err == 183  # ERROR_ALREADY_EXISTS
    try:
        yield not already_exists
    finally:
        if handle:
            kernel32.CloseHandle(handle)


def _find_chromium_app_browser() -> str | None:
    """Locate Edge or Chrome binary for clean `--app=` window fallback."""
    candidates: list[str] = []
    if os.name == "nt":
        pf = os.environ.get("ProgramFiles", r"C:\Program Files")
        pf86 = os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")
        la = os.environ.get("LOCALAPPDATA", "")
        candidates.extend(
            [
                str(Path(pf86) / "Microsoft" / "Edge" / "Application" / "msedge.exe"),
                str(Path(pf) / "Microsoft" / "Edge" / "Application" / "msedge.exe"),
                str(Path(pf) / "Google" / "Chrome" / "Application" / "chrome.exe"),
                str(Path(pf86) / "Google" / "Chrome" / "Application" / "chrome.exe"),
                str(Path(la) / "Google" / "Chrome" / "Application" / "chrome.exe"),
            ]
        )
    else:
        for cmd in ("microsoft-edge", "google-chrome", "chromium", "chromium-browser"):
            found = shutil.which(cmd)
            if found:
                candidates.append(found)

    for path_str in candidates:
        if path_str and Path(path_str).is_file():
            return path_str
    return None


def _open_browser_app_or_tab(url: str) -> None:
    browser_bin = _find_chromium_app_browser()
    if browser_bin:
        try:
            subprocess.Popen(
                [browser_bin, f"--app={url}"],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            return
        except OSError:
            pass
    webbrowser.open(url)


def start_background_server(
    *,
    host: str = "127.0.0.1",
    port: int = 0,
    plan_dir: Path | None = None,
    data_dir: Path | None = None,
    error_log_path: Path | None = None,
    history_path: Path | None = None,
    vocab_path: Path | None = None,
    on_restart_requested: Callable[[], None] | None = None,
) -> tuple[Any, threading.Thread, str, Path | None]:
    """Create, bind, and start the HTTP server in a daemon thread; return (server, thread, url, data_dir)."""
    resolved_data_hint = toeic_ota_loader.resolve_data_dir(data_dir)
    bundle_root = toeic_ota_loader.get_bundle_root()

    def _boot_once(_ota_info: dict[str, Any]) -> tuple[Any, Any]:
        from toeic_web.runtime_paths import resolve_runtime_paths
        from toeic_web.server import create_server

        paths = resolve_runtime_paths(
            plan_dir=plan_dir,
            data_dir=data_dir,
            error_log_path=error_log_path,
            history_path=history_path,
            vocab_path=vocab_path,
        )
        server = create_server(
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
            on_restart_requested=on_restart_requested,
        )
        return server, paths

    server, paths = toeic_ota_loader.boot_with_ota_fallback(
        resolved_data_hint,
        bundle_root,
        _boot_once,
    )
    bound_host, bound_port = server.server_address[:2]
    display_host = "127.0.0.1" if bound_host in {"0.0.0.0", ""} else bound_host
    url = f"http://{display_host}:{bound_port}"

    thread = threading.Thread(
        target=server.serve_forever,
        kwargs={"poll_interval": 0.2},
        name="toeic-desktop-http",
        daemon=True,
    )
    thread.start()
    return server, thread, url, paths.data_dir


def stop_background_server(server: Any, thread: threading.Thread, timeout: float = 5.0) -> None:
    try:
        server.shutdown()
    finally:
        server.server_close()
    thread.join(timeout=timeout)


def _fetch_local(opener: urllib.request.OpenerDirector, url: str, timeout: float = 10.0) -> tuple[int, bytes, str]:
    with opener.open(url, timeout=timeout) as resp:
        return int(resp.status), resp.read(), str(resp.headers.get("Content-Type") or "")


def run_smoke_test(
    *,
    plan_dir: Path | None = None,
    data_dir: Path | None = None,
    error_log_path: Path | None = None,
    history_path: Path | None = None,
    vocab_path: Path | None = None,
    report_path: Path | None = None,
) -> dict[str, Any]:
    """Run a headless end-to-end verification of the local/frozen bundle and APIs."""
    tmp_ctx: tempfile.TemporaryDirectory[str] | None = None
    effective_data_dir = data_dir
    if (
        effective_data_dir is None
        and error_log_path is None
        and history_path is None
        and vocab_path is None
    ):
        tmp_ctx = tempfile.TemporaryDirectory(prefix="toeic_smoke_")
        effective_data_dir = Path(tmp_ctx.name) / "data"

    report: dict[str, Any] = {"ok": False, "checks": {}}
    try:
        server, thread, url, resolved_data = start_background_server(
            host="127.0.0.1",
            port=0,
            plan_dir=plan_dir,
            data_dir=effective_data_dir,
            error_log_path=error_log_path,
            history_path=history_path,
            vocab_path=vocab_path,
        )
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        try:
            def _get_json(path: str) -> dict[str, Any]:
                status, raw, _ = _fetch_local(opener, f"{url}{path}")
                if status != 200:
                    raise RuntimeError(f"GET {path} returned HTTP {status}")
                parsed = json.loads(raw.decode("utf-8"))
                if not isinstance(parsed, dict):
                    raise RuntimeError(f"GET {path} did not return a JSON object")
                return parsed

            status_idx, raw_idx, ct_idx = _fetch_local(opener, f"{url}/")
            if status_idx != 200 or b"TOEIC Study" not in raw_idx:
                raise RuntimeError(f"GET / failed (status={status_idx}, ct={ct_idx})")

            health = _get_json("/api/health")
            if not health.get("ok"):
                raise RuntimeError(f"/api/health returned unexpected payload: {health}")

            packs_payload = _get_json("/api/packs")
            packs = packs_payload.get("packs")
            if not isinstance(packs, list) or not packs:
                raise RuntimeError("/api/packs returned no packs")

            json_packs = [p for p in packs if str(p.get("filename") or "").startswith("packs/")]
            md_packs = [p for p in packs if not str(p.get("filename") or "").startswith("packs/")]
            if not json_packs:
                raise RuntimeError("No bundled JSON packs found in /api/packs (missing toeic_plan/packs/)")
            if not md_packs:
                raise RuntimeError("No bundled Markdown packs found in /api/packs")

            # Verify loading a JSON ETS pack end-to-end
            sample_json_id = str(json_packs[0]["id"])
            loaded_json = _get_json(f"/api/packs/{sample_json_id}")
            if not loaded_json.get("sections"):
                raise RuntimeError(f"Loaded JSON pack '{sample_json_id}' has no sections")

            # Verify ETS Listening JSON pack loads cleanly with zero AI TTS modes
            p2_candidates = [
                p
                for p in json_packs
                if any(pt in (p.get("parts") or []) for pt in ("Part 2", "Part 3", "Part 4"))
            ]
            if not p2_candidates:
                raise RuntimeError("No ETS Listening JSON pack available in bundle")
            sample_listening_id = str(p2_candidates[0]["id"])
            loaded_listening = _get_json(f"/api/packs/{sample_listening_id}")
            ets_mp3_url = ""
            for sec in loaded_listening.get("sections") or []:
                for q in sec.get("questions") or []:
                    aud = q.get("audio") if isinstance(q.get("audio"), dict) else None
                    if aud is None:
                        continue
                    mode = str(aud.get("mode") or "")
                    if mode in {"tts_segments", "mp3_sequence"}:
                        raise RuntimeError(
                            f"Unexpected AI voice mode '{mode}' in {sample_listening_id}/{q.get('qid')}"
                        )
                    if mode == "mp3_segment" and not ets_mp3_url:
                        ets_mp3_url = str(aud.get("mp3_url") or "")

            if ets_mp3_url:
                st_mp3, raw_mp3, ct_mp3 = _fetch_local(opener, f"{url}{ets_mp3_url}")
                if st_mp3 != 200 or not raw_mp3 or "audio/" not in ct_mp3:
                    raise RuntimeError(
                        f"Failed to stream ETS MP3 {ets_mp3_url} (status={st_mp3}, ct={ct_mp3})"
                    )

            sr_status = _get_json("/api/sr/status")
            vocab_overview = _get_json("/api/vocab/overview")
            analytics_data = _get_json("/api/analytics")
            docs_data = _get_json("/api/docs")
            sources_data = _get_json("/api/sources")
            backup_data = _get_json("/api/backup/export")

            if backup_data.get("bundle_version") != 1:
                raise RuntimeError("Unexpected backup export bundle_version")

            sources_list = sources_data.get("sources") or []
            pdf_count = sum(
                1 for s in sources_list if str(s.get("filename") or "").lower().endswith(".pdf")
            )
            md_source_count = sum(
                1 for s in sources_list if str(s.get("filename") or "").lower().endswith(".md")
            )

            report = {
                "ok": True,
                "data_dir": str(resolved_data) if resolved_data else None,
                "checks": {
                    "total_packs": len(packs),
                    "json_packs": len(json_packs),
                    "markdown_packs": len(md_packs),
                    "sample_json_pack": sample_json_id,
                    "sample_listening_pack": sample_listening_id,
                    "ets_mp3_url": ets_mp3_url,
                    "docs": len(docs_data.get("docs") or []),
                    "source_md": md_source_count,
                    "source_pdf": pdf_count,
                    "sr_total_items": int((sr_status.get("summary") or {}).get("total_items", 0)),
                    "vocab_total_words": int((vocab_overview.get("stats") or {}).get("total_words", 0)),
                    "recommendations": len(analytics_data.get("recommendations") or []),
                },
            }
        finally:
            stop_background_server(server, thread)
    except Exception as exc:
        report["ok"] = False
        report["error"] = f"{type(exc).__name__}: {exc}"
    finally:
        if tmp_ctx is not None:
            tmp_ctx.cleanup()

    if report_path is not None:
        from toeic_web.runtime_paths import atomic_write_json

        atomic_write_json(report_path, report)
    return report


def _close_pywebview_windows() -> None:
    try:
        import webview  # type: ignore[import-not-found]
    except ImportError:
        return
    for win in list(getattr(webview, "windows", []) or []):
        try:
            win.destroy()
        except Exception:
            pass


def _spawn_restarted_process(raw_argv: list[str] | None) -> bool:
    """Spawn a clean replacement process after the current instance releases locks."""
    forwarded = list(raw_argv) if raw_argv is not None else list(sys.argv[1:])
    if toeic_ota_loader.is_frozen_bundle():
        cmd = [sys.executable, *forwarded]
    else:
        cmd = [sys.executable, str(Path(__file__).resolve()), *forwarded]
    try:
        subprocess.Popen(cmd, close_fds=(os.name != "nt"))
        return True
    except OSError:
        return False


def _launch_pywebview(url: str) -> bool:
    """Open the local app in a native PyWebView window (Edge WebView2 on Windows)."""
    try:
        import webview  # type: ignore[import-not-found]
    except ImportError:
        return False

    settings = getattr(webview, "settings", None)
    if isinstance(settings, dict):
        # Required by pywebview >= 5.0 so Backup JSON & Vocab CSV exports download cleanly
        settings["ALLOW_DOWNLOADS"] = True

    webview_exc_type = getattr(getattr(webview, "errors", None), "WebViewException", RuntimeError)
    try:
        webview.create_window(
            APP_TITLE,
            url,
            width=1280,
            height=840,
            min_size=(920, 620),
            text_select=True,
        )
        gui_backend = "edgechromium" if os.name == "nt" else None
        webview.start(gui=gui_backend)
        return True
    except (webview_exc_type, OSError, RuntimeError) as exc:
        print(
            f"PyWebView unavailable ({type(exc).__name__}: {exc}); falling back to browser app mode.",
            file=sys.stderr,
            flush=True,
        )
        return False


def main(argv: list[str] | None = None) -> int:
    _ensure_safe_stdio()
    args = build_arg_parser().parse_args(argv)

    if args.smoke_test:
        report = run_smoke_test(
            plan_dir=args.plan_dir,
            data_dir=args.data_dir,
            error_log_path=args.error_log,
            history_path=args.history_path,
            vocab_path=args.vocab_path,
            report_path=args.smoke_report,
        )
        print(json.dumps(report, ensure_ascii=False, indent=2), flush=True)
        return 0 if report.get("ok") else 1

    resolved_data_hint = toeic_ota_loader.resolve_data_dir(args.data_dir)
    bundle_root = toeic_ota_loader.get_bundle_root()
    toeic_ota_loader.activate_runtime_override(resolved_data_hint, bundle_root)

    identity = str(
        resolved_data_hint
        or (args.history_path.expanduser().resolve().parent if args.history_path else bundle_root)
    )
    marker_path = (resolved_data_hint / _RUNNING_URL_FILE) if resolved_data_hint else None

    restart_evt = threading.Event()
    stop_evt = threading.Event()

    def _request_restart() -> None:
        restart_evt.set()
        stop_evt.set()
        _close_pywebview_windows()

    with _windows_single_instance_mutex(identity) as is_primary:
        if not is_primary and marker_path and marker_path.is_file():
            existing_url = marker_path.read_text(encoding="utf-8").strip()
            if existing_url and _is_health_ok(existing_url):
                _open_browser_app_or_tab(existing_url)
                return 0

        server, thread, url, _ = start_background_server(
            host=args.host,
            port=args.port,
            plan_dir=args.plan_dir,
            data_dir=args.data_dir,
            error_log_path=args.error_log,
            history_path=args.history_path,
            vocab_path=args.vocab_path,
            on_restart_requested=_request_restart,
        )

        if marker_path is not None:
            try:
                marker_path.parent.mkdir(parents=True, exist_ok=True)
                marker_path.write_text(url + "\n", encoding="utf-8")
            except OSError:
                pass

        try:
            launched_webview = False
            if not args.browser_only:
                launched_webview = _launch_pywebview(url)

            if not launched_webview and not stop_evt.is_set():
                print(f"TOEIC Study running at {url}", flush=True)
                print("Close this window or press Ctrl+C to stop.", flush=True)
                _open_browser_app_or_tab(url)

                def _handle_sig(_signum: int, _frame: Any) -> None:
                    stop_evt.set()

                for sig_name in ("SIGTERM", "SIGINT"):
                    sig = getattr(signal, sig_name, None)
                    if sig is not None:
                        signal.signal(sig, _handle_sig)

                while not stop_evt.is_set():
                    stop_evt.wait(0.5)
        except KeyboardInterrupt:
            pass
        finally:
            if marker_path is not None and marker_path.is_file():
                try:
                    marker_path.unlink()
                except OSError:
                    pass
            stop_background_server(server, thread)

    if restart_evt.is_set():
        _spawn_restarted_process(argv)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
