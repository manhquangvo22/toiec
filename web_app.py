#!/usr/bin/env python3
"""CLI entrypoint for the local TOEIC Study Web App."""

from __future__ import annotations

import argparse
import os
import signal
import socket
import threading
import webbrowser
from pathlib import Path
from typing import Any

from toeic_web.server import create_server


def sd_notify(state: str, *, socket_path: str | None = None) -> bool:
    """Send a systemd readiness/lifecycle notification via NOTIFY_SOCKET (POSIX stdlib).

    Returns True when a datagram was sent, or False when running outside systemd
    (or on platforms without AF_UNIX, such as Windows).
    """
    addr = socket_path if socket_path is not None else os.environ.get("NOTIFY_SOCKET")
    if not addr or not hasattr(socket, "AF_UNIX"):
        return False
    if addr.startswith("@"):
        addr = "\0" + addr[1:]
    with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as sock:
        sock.connect(addr)
        sock.sendall(state.encode("utf-8"))
    return True


def build_arg_parser() -> argparse.ArgumentParser:
    arg_parser = argparse.ArgumentParser(
        prog="web_app.py",
        description="Run the local TOEIC Study Web App HTTP server.",
    )
    arg_parser.add_argument(
        "--host",
        default="127.0.0.1",
        help="Host interface to bind (default: 127.0.0.1)",
    )
    arg_parser.add_argument(
        "--port",
        type=int,
        default=8765,
        help="TCP port to bind (default: 8765)",
    )
    arg_parser.add_argument(
        "--open",
        action="store_true",
        dest="open_browser",
        help="Open the app URL in the default web browser on startup",
    )
    arg_parser.add_argument(
        "--data-dir",
        type=Path,
        default=None,
        help="Optional writable user data directory (error_log.json, study_history.json, vocab_data.json)",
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
    return arg_parser


def _install_termination_handlers(server: Any) -> dict[int, Any]:
    """Register SIGTERM/SIGINT handlers that shut down serve_forever cleanly."""
    previous: dict[int, Any] = {}
    shutdown_started = threading.Event()

    def _request_shutdown(signum: int, _frame: Any) -> None:
        if shutdown_started.is_set():
            return
        shutdown_started.set()
        threading.Thread(
            target=server.shutdown,
            name="toeic-web-shutdown",
            daemon=True,
        ).start()

    for sig_name in ("SIGTERM", "SIGINT"):
        sig = getattr(signal, sig_name, None)
        if sig is not None:
            previous[sig] = signal.getsignal(sig)
            signal.signal(sig, _request_shutdown)
    return previous


def _restore_signal_handlers(previous: dict[int, Any]) -> None:
    for sig, handler in previous.items():
        signal.signal(sig, handler)


def main(argv: list[str] | None = None) -> int:
    from toeic_web.runtime_paths import ensure_safe_stdio, resolve_runtime_paths

    ensure_safe_stdio()
    args = build_arg_parser().parse_args(argv)
    paths = resolve_runtime_paths(
        plan_dir=args.plan_dir,
        data_dir=args.data_dir,
        error_log_path=args.error_log,
        history_path=args.history_path,
        vocab_path=args.vocab_path,
    )
    server = create_server(
        host=args.host,
        port=args.port,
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

    print(f"TOEIC Study Web App running at {url}", flush=True)
    print("Press Ctrl+C to stop.", flush=True)

    previous_handlers = _install_termination_handlers(server)
    try:
        try:
            sd_notify(f"READY=1\nSTATUS=Serving TOEIC Study at {url}")
        except OSError:
            pass

        if args.open_browser:
            webbrowser.open(url)

        server.serve_forever(poll_interval=0.25)
    except KeyboardInterrupt:
        print("\nShutting down server...", flush=True)
    finally:
        try:
            sd_notify("STOPPING=1")
        except OSError:
            pass
        _restore_signal_handlers(previous_handlers)
        server.server_close()

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
