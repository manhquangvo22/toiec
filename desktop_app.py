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
from typing import Any, Iterator

from toeic_web.runtime_paths import atomic_write_json, ensure_safe_stdio, resolve_runtime_paths
from toeic_web.server import create_server

APP_TITLE = "TOEIC Study — Luyện đề & Ôn tập"
_RUNNING_URL_FILE = ".running_url"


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
) -> tuple[Any, threading.Thread, str, Path | None]:
    """Create, bind, and start the HTTP server in a daemon thread; return (server, thread, url, data_dir)."""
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
        error_log_path=paths.error_log_path,
        history_path=paths.history_path,
        vocab_path=paths.vocab_path,
        sync_config_path=paths.sync_config_path,
        override_static_dir=paths.override_static_dir,
        ota_state_path=paths.ota_state_path,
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

            # Verify Part 1 pack image URL resolution and static image serving
            p1_image_url = ""
            p1_candidates = [p for p in packs if "Part 1" in (p.get("parts") or [])]
            if not p1_candidates:
                raise RuntimeError("No Part 1 pack available in bundle")
            for cand in p1_candidates:
                loaded_p1 = _get_json(f"/api/packs/{cand['id']}")
                for sec in loaded_p1.get("sections") or []:
                    for q in sec.get("questions") or []:
                        img_u = str(q.get("image_url") or "")
                        if img_u.startswith("/static/part1_images/"):
                            p1_image_url = img_u
                            break
                    if p1_image_url:
                        break
                if p1_image_url:
                    break
            if not p1_image_url:
                raise RuntimeError("Failed to resolve any Part 1 image URL from bundled packs")
            st_img, raw_img, _ = _fetch_local(opener, f"{url}{p1_image_url}")
            if st_img != 200 or not raw_img:
                raise RuntimeError(f"Failed to serve Part 1 image {p1_image_url} (status={st_img})")

            # Verify embedded Studio MP3 clip streaming (Part 2 audio_players)
            mp3_clip_url = ""
            p2_candidates = [p for p in packs if "Part 2" in (p.get("parts") or [])]
            for cand in p2_candidates:
                loaded_p2 = _get_json(f"/api/packs/{cand['id']}")
                for sec in loaded_p2.get("sections") or []:
                    for q in sec.get("questions") or []:
                        aud = q.get("audio") if isinstance(q.get("audio"), dict) else None
                        seq = aud.get("mp3_sequence") if aud else None
                        if isinstance(seq, list) and seq and seq[0].get("url"):
                            mp3_clip_url = str(seq[0]["url"])
                            break
                    if mp3_clip_url:
                        break
                if mp3_clip_url:
                    break
            if not mp3_clip_url:
                raise RuntimeError("No embedded Studio MP3 audio clip found in Part 2 packs")
            st_mp3, raw_mp3, ct_mp3 = _fetch_local(opener, f"{url}{mp3_clip_url}")
            if st_mp3 != 200 or not raw_mp3 or "audio/" not in ct_mp3:
                raise RuntimeError(f"Failed to stream MP3 clip {mp3_clip_url} (status={st_mp3}, ct={ct_mp3})")

            sr_status = _get_json("/api/sr/status")
            vocab_overview = _get_json("/api/vocab/overview")
            analytics_data = _get_json("/api/analytics")
            docs_data = _get_json("/api/docs")
            audio_data = _get_json("/api/audio")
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
                    "part1_image_url": p1_image_url,
                    "mp3_clip_url": mp3_clip_url,
                    "audio_players": len(audio_data.get("players") or []),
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
        atomic_write_json(report_path, report)
    return report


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
    ensure_safe_stdio()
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

    paths = resolve_runtime_paths(
        plan_dir=args.plan_dir,
        data_dir=args.data_dir,
        error_log_path=args.error_log,
        history_path=args.history_path,
        vocab_path=args.vocab_path,
    )
    identity = str(paths.data_dir or paths.history_path.parent)
    marker_path = (paths.data_dir / _RUNNING_URL_FILE) if paths.data_dir else None

    with _windows_single_instance_mutex(identity) as is_primary:
        if not is_primary and marker_path and marker_path.is_file():
            existing_url = marker_path.read_text(encoding="utf-8").strip()
            if existing_url and _is_health_ok(existing_url):
                _open_browser_app_or_tab(existing_url)
                return 0

        server, thread, url, _ = start_background_server(
            host=args.host,
            port=args.port,
            plan_dir=paths.plan_dir,
            data_dir=paths.data_dir,
            error_log_path=paths.error_log_path,
            history_path=paths.history_path,
            vocab_path=paths.vocab_path,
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

            if not launched_webview:
                print(f"TOEIC Study running at {url}", flush=True)
                print("Close this window or press Ctrl+C to stop.", flush=True)
                _open_browser_app_or_tab(url)

                stop_evt = threading.Event()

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

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
