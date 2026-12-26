"""End-to-end tests for In-App OTA UI Self-Updater (Windows EXE / Android APK).

Pure Python 3.12 stdlib using a real local mock GitHub Contents/Commits HTTP server.
"""

from __future__ import annotations

import hashlib
import json
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from toeic_web import cloud_sync, ota_updater, parser
from toeic_web.server import create_server

_REPO_ROOT = Path(__file__).resolve().parent.parent
_REAL_STATIC = _REPO_ROOT / "toeic_web" / "static"


def _git_sha(data: bytes) -> str:
    return hashlib.sha1(f"blob {len(data)}\0".encode("ascii") + data).hexdigest()


class _MockGitHubOtaState:
    def __init__(self, files: dict[str, bytes], sha: str, *, require_token: str | None = None) -> None:
        self.files = dict(files)
        self.sha = sha
        self.commit_message = "Add Flashcard 1/2/3/Space shortcuts"
        self.require_token = require_token
        self.corrupt_file: str | None = None
        self.fail_file: str | None = None
        self.compare_files: list[str] = ["toeic_web/static/vocab.js"]


def _start_mock_github_ota(state: _MockGitHubOtaState) -> tuple[ThreadingHTTPServer, threading.Thread, str]:
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: Any) -> None:
            return

        def _send(self, status: int, body: bytes, content_type: str = "application/json; charset=utf-8") -> None:
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self) -> None:
            if state.require_token:
                if self.headers.get("Authorization") != f"Bearer {state.require_token}":
                    self._send(404, json.dumps({"message": "Not Found"}).encode("utf-8"))
                    return

            parsed = urlsplit(self.path)
            path = parsed.path

            if path.endswith("/commits/main"):
                payload = {
                    "sha": state.sha,
                    "commit": {
                        "message": f"{state.commit_message}\n\nExtra details",
                        "committer": {"date": "2026-12-26T01:30:00Z"},
                    },
                }
                self._send(200, json.dumps(payload).encode("utf-8"))
                return

            if "/compare/" in path:
                payload = {"files": [{"filename": f} for f in state.compare_files]}
                self._send(200, json.dumps(payload).encode("utf-8"))
                return

            if path.endswith("/contents/toeic_web/static"):
                listing = [
                    {
                        "name": name,
                        "type": "file",
                        "sha": _git_sha(raw),
                        "size": len(raw),
                    }
                    for name, raw in state.files.items()
                ]
                self._send(200, json.dumps(listing).encode("utf-8"))
                return

            marker = "/contents/toeic_web/static/"
            if marker in path:
                fname = path.split(marker, 1)[1]
                if state.fail_file == fname:
                    self._send(500, b'{"message":"simulated network drop"}')
                    return
                if fname not in state.files:
                    self._send(404, b'{"message":"Not Found"}')
                    return
                raw = state.files[fname]
                if state.corrupt_file == fname:
                    raw = raw + b"/* tampered */"
                self._send(200, raw, "application/octet-stream")
                return

            self._send(404, b'{"message":"Unknown"}')

    srv = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    th = threading.Thread(target=srv.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
    th.start()
    host, port = srv.server_address[:2]
    return srv, th, f"http://{host}:{port}"


class TestOtaUpdaterEndToEnd(unittest.TestCase):
    def _build_remote_files(self, vocab_marker: bytes) -> dict[str, bytes]:
        files: dict[str, bytes] = {}
        for name in ota_updater.ALLOWED_STATIC_FILES:
            raw = (_REAL_STATIC / name).read_bytes()
            if name == "vocab.js":
                raw = raw + b"\n// " + vocab_marker + b"\n"
            files[name] = raw
        return files

    def test_ota_check_apply_live_serve_and_rollback(self) -> None:
        marker = b"OTA_V2_LIVE_MARKER_2026"
        remote_files = self._build_remote_files(marker)
        sha_v2 = "a1b2c3d4e5f60718293a4b5c6d7e8f9012345678"
        mock_state = _MockGitHubOtaState(remote_files, sha_v2)
        gh_srv, gh_th, api_base = _start_mock_github_ota(mock_state)
        try:
            with tempfile.TemporaryDirectory(prefix="toeic_ota_") as tmp:
                tmp_root = Path(tmp)
                override_dir = tmp_root / "data" / "overrides" / "static"
                state_path = tmp_root / "data" / "ota_state.json"

                # 1. Check detects vocab.js changed vs bundled static dir
                chk = ota_updater.check_update(
                    bundled_static_dir=_REAL_STATIC,
                    override_static_dir=override_dir,
                    state_path=state_path,
                    api_base=api_base,
                )
                self.assertTrue(chk["ok"])
                self.assertTrue(chk["ui_update_available"])
                self.assertFalse(chk["up_to_date"])
                self.assertEqual(chk["changed_ui_files"], ["vocab.js"])
                self.assertEqual(chk["latest_short_sha"], sha_v2[:7])

                # 2. Boot real ToeicHTTPServer with override_static_dir -> initially serves bundled vocab.js
                httpd = create_server(
                    host="127.0.0.1",
                    port=0,
                    plan_dir=parser.PLAN_DIR,
                    override_static_dir=override_dir,
                    ota_state_path=state_path,
                )
                h_host, h_port = httpd.server_address[:2]
                h_base = f"http://{h_host}:{h_port}"
                h_th = threading.Thread(target=httpd.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
                h_th.start()
                opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
                try:
                    with opener.open(f"{h_base}/static/vocab.js", timeout=5) as r0:
                        self.assertNotIn(marker, r0.read())

                    # 3. Apply OTA update -> server IMMEDIATELY serves updated vocab.js!
                    applied = ota_updater.apply_update(
                        bundled_static_dir=_REAL_STATIC,
                        override_static_dir=override_dir,
                        state_path=state_path,
                        api_base=api_base,
                    )
                    self.assertTrue(applied["ok"])
                    self.assertEqual(applied["applied_sha"], sha_v2)
                    self.assertEqual(applied["files_updated"], ["vocab.js"])

                    with opener.open(f"{h_base}/static/vocab.js", timeout=5) as r1:
                        self.assertIn(marker, r1.read())

                    with opener.open(f"{h_base}/api/update/status", timeout=5) as rs:
                        st_json = json.loads(rs.read().decode("utf-8"))
                        self.assertTrue(st_json["supported"])
                        self.assertTrue(st_json["has_override"])
                        self.assertEqual(st_json["applied_short_sha"], sha_v2[:7])

                    # 4. Subsequent check sees up_to_date = True
                    chk2 = ota_updater.check_update(
                        bundled_static_dir=_REAL_STATIC,
                        override_static_dir=override_dir,
                        state_path=state_path,
                        api_base=api_base,
                    )
                    self.assertTrue(chk2["up_to_date"])
                    self.assertEqual(chk2["changed_ui_files"], [])

                    # 5. Tampered checksum or mid-download error preserves existing live override!
                    mock_state.corrupt_file = "vocab.js"
                    with self.assertRaises(ota_updater.OtaError) as err_ctx:
                        ota_updater.apply_update(
                            bundled_static_dir=_REAL_STATIC,
                            override_static_dir=override_dir,
                            state_path=state_path,
                            api_base=api_base,
                        )
                    self.assertIn("checksum", err_ctx.exception.message.lower())
                    mock_state.corrupt_file = None

                    # Live override is STILL intact after aborted apply
                    with opener.open(f"{h_base}/static/vocab.js", timeout=5) as r2:
                        self.assertIn(marker, r2.read())

                    # 6. Rollback via REST API immediately restores built-in bundled vocab.js
                    req_rb = urllib.request.Request(
                        f"{h_base}/api/update/rollback",
                        data=b"{}",
                        headers={"Content-Type": "application/json"},
                        method="POST",
                    )
                    with opener.open(req_rb, timeout=5) as r_rb:
                        rb_json = json.loads(r_rb.read().decode("utf-8"))
                        self.assertTrue(rb_json["ok"])
                        self.assertTrue(rb_json["rolled_back"])
                        self.assertFalse(rb_json["status"]["has_override"])

                    with opener.open(f"{h_base}/static/vocab.js", timeout=5) as r3:
                        self.assertNotIn(marker, r3.read())
                finally:
                    httpd.shutdown()
                    httpd.server_close()
                    h_th.join(timeout=5.0)
        finally:
            gh_srv.shutdown()
            gh_srv.server_close()
            gh_th.join(timeout=5.0)

    def test_private_repo_auth_and_source_tree_guard(self) -> None:
        token = "ghp_PrivateRepoOtaTestToken123456"
        remote_files = self._build_remote_files(b"PRIVATE_REPO_MARKER")
        mock_state = _MockGitHubOtaState(
            remote_files,
            "11223344556677889900aabbccddeeff00112233",
            require_token=token,
        )
        gh_srv, gh_th, api_base = _start_mock_github_ota(mock_state)
        try:
            with tempfile.TemporaryDirectory(prefix="toeic_ota_priv_") as tmp:
                tmp_root = Path(tmp)
                sync_cfg = tmp_root / "sync_config.json"
                override_dir = tmp_root / "overrides" / "static"
                state_path = tmp_root / "ota_state.json"

                # Without token -> 404 private repo guidance
                with self.assertRaises(ota_updater.OtaError) as ctx404:
                    ota_updater.check_update(
                        bundled_static_dir=_REAL_STATIC,
                        override_static_dir=override_dir,
                        state_path=state_path,
                        sync_config_path=sync_cfg,
                        api_base=api_base,
                    )
                self.assertEqual(ctx404.exception.status_code, 404)

                # With sync_config.json token -> succeeds cleanly
                cloud_sync.update_config(sync_cfg, {"token": token})
                res = ota_updater.check_update(
                    bundled_static_dir=_REAL_STATIC,
                    override_static_dir=override_dir,
                    state_path=state_path,
                    sync_config_path=sync_cfg,
                    api_base=api_base,
                )
                self.assertTrue(res["ui_update_available"])

                # Applying when override_static_dir is None (Linux source-tree) rejects with 400
                with self.assertRaises(ota_updater.OtaError) as ctx_src:
                    ota_updater.apply_update(
                        bundled_static_dir=_REAL_STATIC,
                        override_static_dir=None,
                        state_path=state_path,
                        sync_config_path=sync_cfg,
                        api_base=api_base,
                    )
                self.assertEqual(ctx_src.exception.status_code, 400)
        finally:
            gh_srv.shutdown()
            gh_srv.server_close()
            gh_th.join(timeout=5.0)


if __name__ == "__main__":
    unittest.main()
