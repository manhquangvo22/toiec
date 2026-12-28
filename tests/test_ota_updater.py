"""End-to-end tests for In-App OTA UI Self-Updater (Windows EXE / Android APK).

Pure Python 3.12 stdlib using a real local mock GitHub Contents/Commits HTTP server.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import toeic_ota_loader
from toeic_web import audio_bank, cloud_sync, ota_updater, parser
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


class _MockGitHubFullTreeState:
    def __init__(self, repo_files: dict[str, bytes], sha: str) -> None:
        self.repo_files: dict[str, bytes] = dict(repo_files)
        self.sha = sha
        self.tree_sha = sha
        self.commit_message = "Full-OTA feature release"
        self.compare_files: list[str] = ["toeic_web/translator.py", "toeic_web/static/app.js"]
        self.corrupt_path: str | None = None
        self.downloaded_blobs: list[str] = []

    def blobs_by_sha(self) -> dict[str, tuple[str, bytes]]:
        out: dict[str, tuple[str, bytes]] = {}
        for rel_path, raw in self.repo_files.items():
            out[_git_sha(raw)] = (rel_path, raw)
        return out


def _start_mock_github_full_tree(
    state: _MockGitHubFullTreeState,
) -> tuple[ThreadingHTTPServer, threading.Thread, str]:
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
            path = urlsplit(self.path).path

            if path.endswith("/commits/main"):
                payload = {
                    "sha": state.sha,
                    "commit": {
                        "message": f"{state.commit_message}\n\nBody",
                        "committer": {"date": "2026-12-26T16:50:00Z"},
                        "tree": {"sha": state.tree_sha},
                    },
                }
                self._send(200, json.dumps(payload).encode("utf-8"))
                return

            if "/git/trees/" in path:
                tree_entries = [
                    {
                        "path": rel_path,
                        "type": "blob",
                        "sha": _git_sha(raw),
                        "size": len(raw),
                    }
                    for rel_path, raw in sorted(state.repo_files.items())
                ]
                self._send(200, json.dumps({"sha": state.tree_sha, "truncated": False, "tree": tree_entries}).encode("utf-8"))
                return

            if "/git/blobs/" in path:
                blob_sha = path.rsplit("/git/blobs/", 1)[1]
                mapping = state.blobs_by_sha()
                if blob_sha not in mapping:
                    self._send(404, b'{"message":"Blob not found"}')
                    return
                rel_path, raw = mapping[blob_sha]
                state.downloaded_blobs.append(rel_path)
                if state.corrupt_path == rel_path:
                    raw = raw + b"\n# tampered"
                self._send(200, raw, "application/octet-stream")
                return

            if "/compare/" in path:
                payload = {"files": [{"filename": f} for f in state.compare_files]}
                self._send(200, json.dumps(payload).encode("utf-8"))
                return

            self._send(404, b'{"message":"Unknown"}')

    srv = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    th = threading.Thread(target=srv.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
    th.start()
    host, port = srv.server_address[:2]
    return srv, th, f"http://{host}:{port}"


def _build_minimal_bundle(bundle_root: Path) -> dict[str, bytes]:
    """Create a realistic miniature bundle (Python + UI + Markdown + JSON pack + PDF + MP3)."""
    tracked: dict[str, bytes] = {}
    py_src_dir = _REPO_ROOT / "toeic_web"
    (bundle_root / "toeic_web" / "static").mkdir(parents=True, exist_ok=True)
    (bundle_root / "toeic_plan" / "packs").mkdir(parents=True, exist_ok=True)
    (bundle_root / "toeic_plan" / "sources").mkdir(parents=True, exist_ok=True)
    (bundle_root / "toeic_plan" / "ets_audio").mkdir(parents=True, exist_ok=True)

    for py_file in sorted(py_src_dir.glob("*.py")):
        raw = py_file.read_bytes()
        (bundle_root / "toeic_web" / py_file.name).write_bytes(raw)
        tracked[f"toeic_web/{py_file.name}"] = raw

    for name in ota_updater.ALLOWED_STATIC_FILES:
        raw = (_REAL_STATIC / name).read_bytes()
        (bundle_root / "toeic_web" / "static" / name).write_bytes(raw)
        tracked[f"toeic_web/static/{name}"] = raw

    plan_md = b"# Study Plan\n\nBaseline plan.\n"
    (bundle_root / "toeic_plan" / "study_plan.md").write_bytes(plan_md)
    tracked["toeic_plan/study_plan.md"] = plan_md

    pack_json = json.dumps({"id": "mini_pack", "title": "Mini Pack", "sections": []}, indent=2).encode("utf-8")
    (bundle_root / "toeic_plan" / "packs" / "mini_pack.json").write_bytes(pack_json)
    tracked["toeic_plan/packs/mini_pack.json"] = pack_json

    src_md = b"# Zenlish Source\n\nTest text.\n"
    (bundle_root / "toeic_plan" / "sources" / "Zenlish-Mini.md").write_bytes(src_md)
    tracked["toeic_plan/sources/Zenlish-Mini.md"] = src_md

    ts_json = json.dumps(
        {
            "tracks": {"demo_t01": {"file": "demo_t01.mp3", "duration_sec": 12.5}},
            "by_qid": {"DEMO_Q01": {"track_id": "demo_t01", "start_sec": 1.0, "end_sec": 4.0, "confidence": 0.95}},
            "by_group": {},
        }
    ).encode("utf-8")
    (bundle_root / "toeic_plan" / "ets_audio" / "timestamps.json").write_bytes(ts_json)
    tracked["toeic_plan/ets_audio/timestamps.json"] = ts_json

    # Heavy bundled binaries & user data (MUST NOT be touched by OTA)
    (bundle_root / "toeic_plan" / "sources" / "Zenlish-Mini.pdf").write_bytes(b"%PDF-1.4\n%%EOF\n")
    (bundle_root / "toeic_plan" / "ets_audio" / "demo_t01.mp3").write_bytes(b"ID3\x03\x00\x00\x00\x00\x00\x00FAKE_MP3")
    (bundle_root / "toeic_plan" / "error_log.json").write_text('{"items":{},"part_metrics":{}}', encoding="utf-8")
    return tracked


class TestFullOtaAndDynamicLoader(unittest.TestCase):
    def test_classify_ota_path_allowlist_and_strict_exclusions(self) -> None:
        self.assertEqual(ota_updater.classify_ota_path("toeic_web/server.py"), "python")
        self.assertEqual(ota_updater.classify_ota_path("toeic_web/translator.py"), "python")
        self.assertEqual(ota_updater.classify_ota_path("toeic_web/static/app.js"), "ui")
        self.assertEqual(ota_updater.classify_ota_path("toeic_web/static/new_widget.js"), "ui")
        self.assertEqual(ota_updater.classify_ota_path("toeic_plan/study_plan.md"), "content")
        self.assertEqual(ota_updater.classify_ota_path("toeic_plan/packs/ets2025_t01_reading.json"), "content")
        self.assertEqual(ota_updater.classify_ota_path("toeic_plan/sources/Zenlish-2020-Test01.md"), "content")
        self.assertEqual(ota_updater.classify_ota_path("toeic_plan/ets_audio/timestamps.json"), "content")

        forbidden = (
            "toeic_plan/error_log.json",
            "toeic_web/study_history.json",
            "toeic_web/vocab_data.json",
            "toeic_web/sync_config.json",
            "toeic_web/ota_state.json",
            "toeic_plan/sources/Zenlish-5-de-TOEIC-2020.pdf",
            "toeic_plan/ets_audio/ets2023_t01.mp3",
            "toeic_plan/qa_audit.py",
            "toeic_plan/quick_study.py",
            "toeic_plan/normalized_errors.csv",
            "toeic_web/__pycache__/server.pyc",
            "toeic_web/.secret.py",
            "../toeic_web/server.py",
            "toeic_web/../desktop_app.py",
            "desktop_app.py",
            "packaging/android/app/build.gradle.kts",
            "toeic_web\\server.py",
            "/etc/passwd",
        )
        for bad in forbidden:
            self.assertIsNone(ota_updater.classify_ota_path(bad), f"Expected exclusion for {bad}")

    def test_full_ota_incremental_sync_validation_restart_and_rollback(self) -> None:
        with tempfile.TemporaryDirectory(prefix="toeic_full_ota_") as tmp:
            root = Path(tmp)
            bundle_root = root / "bundle"
            data_dir = root / "data"
            data_dir.mkdir()
            tracked = _build_minimal_bundle(bundle_root)

            # Seed user data files that OTA must never overwrite
            user_err = data_dir / "error_log.json"
            user_err.write_text('{"items":{"KEEP_ME":{"part":"Part 5"}},"part_metrics":{}}', encoding="utf-8")

            # Prepare remote v2: change 1 python file, 1 UI file, add 1 JSON pack, and include forbidden files
            remote_files = dict(tracked)
            remote_files["toeic_web/translator.py"] = tracked["toeic_web/translator.py"] + b"\n# FULL_OTA_PY_V2\n"
            remote_files["toeic_web/static/app.js"] = tracked["toeic_web/static/app.js"] + b"\n// FULL_OTA_UI_V2\n"
            remote_files["toeic_plan/packs/ota_added_pack.json"] = json.dumps(
                {"id": "ota_added_pack", "title": "OTA Added Pack", "sections": []}, indent=2
            ).encode("utf-8")
            remote_files["toeic_plan/error_log.json"] = b'{"items":{"OVERWRITE_ATTEMPT":{}},"part_metrics":{}}'
            remote_files["toeic_web/study_history.json"] = b'{"version":1,"sessions":[]}'
            remote_files["toeic_plan/sources/Heavy.pdf"] = b"%PDF-1.4\nHEAVY"

            sha_v2 = "2222222222222222222222222222222222222222"
            mock_state = _MockGitHubFullTreeState(remote_files, sha_v2)
            gh_srv, gh_th, api_base = _start_mock_github_full_tree(mock_state)
            try:
                ov_runtime = data_dir / "overrides" / "runtime"
                ov_static = data_dir / "overrides" / "static"
                state_path = data_dir / "ota_state.json"

                # 1. Check detects exactly 1 python + 1 ui + 1 content file; excludes forbidden files
                chk = ota_updater.check_update(
                    bundled_static_dir=bundle_root / "toeic_web" / "static",
                    override_static_dir=ov_static,
                    override_runtime_dir=ov_runtime,
                    bundled_plan_dir=bundle_root / "toeic_plan",
                    bundle_root=bundle_root,
                    state_path=state_path,
                    api_base=api_base,
                )
                self.assertEqual(chk["mode"], "full")
                self.assertTrue(chk["update_available"])
                self.assertFalse(chk["up_to_date"])
                self.assertTrue(chk["requires_restart"])
                self.assertFalse(chk["native_changed"])
                self.assertEqual(chk["changed_python_files"], ["toeic_web/translator.py"])
                self.assertEqual(chk["changed_ui_files"], ["app.js"])
                self.assertEqual(chk["changed_content_files"], ["toeic_plan/packs/ota_added_pack.json"])

                # 2. Apply downloads ONLY the 3 changed blobs and reuses all unchanged local files
                applied = ota_updater.apply_update(
                    bundled_static_dir=bundle_root / "toeic_web" / "static",
                    override_static_dir=ov_static,
                    override_runtime_dir=ov_runtime,
                    bundled_plan_dir=bundle_root / "toeic_plan",
                    bundle_root=bundle_root,
                    state_path=state_path,
                    api_base=api_base,
                )
                self.assertTrue(applied["ok"])
                self.assertTrue(applied["requires_restart"])
                self.assertEqual(applied["downloaded_count"], 3)
                self.assertGreater(applied["reused_count"], 10)
                self.assertEqual(
                    sorted(mock_state.downloaded_blobs),
                    [
                        "toeic_plan/packs/ota_added_pack.json",
                        "toeic_web/static/app.js",
                        "toeic_web/translator.py",
                    ],
                )
                # Forbidden files were never materialized into overrides/runtime and user data is untouched
                self.assertFalse((ov_runtime / "toeic_plan" / "error_log.json").exists())
                self.assertFalse((ov_runtime / "toeic_web" / "study_history.json").exists())
                self.assertFalse((ov_runtime / "toeic_plan" / "sources" / "Heavy.pdf").exists())
                self.assertIn("KEEP_ME", user_err.read_text(encoding="utf-8"))
                # Live UI static override was NOT mutated while restart is pending (no UI/backend skew)
                self.assertFalse(ov_static.exists())
                self.assertTrue(applied["status"]["pending_restart"])

                # 3. Re-checking immediately reports up_to_date=True
                chk2 = ota_updater.check_update(
                    bundled_static_dir=bundle_root / "toeic_web" / "static",
                    override_static_dir=ov_static,
                    override_runtime_dir=ov_runtime,
                    bundled_plan_dir=bundle_root / "toeic_plan",
                    bundle_root=bundle_root,
                    state_path=state_path,
                    api_base=api_base,
                )
                self.assertTrue(chk2["up_to_date"])
                self.assertEqual(chk2["total_changed_files"], 0)

                # 4. Syntax error in remote .py file is rejected before atomic swap
                mock_state.repo_files["toeic_web/translator.py"] = b"def broken(:\n    pass\n"
                mock_state.sha = "3333333333333333333333333333333333333333"
                with self.assertRaises(ota_updater.OtaError) as syn_err:
                    ota_updater.apply_update(
                        bundled_static_dir=bundle_root / "toeic_web" / "static",
                        override_static_dir=ov_static,
                        override_runtime_dir=ov_runtime,
                        bundled_plan_dir=bundle_root / "toeic_plan",
                        bundle_root=bundle_root,
                        state_path=state_path,
                        api_base=api_base,
                    )
                self.assertIn("cú pháp", syn_err.exception.message.lower())
                # Previous valid v2 runtime override remains intact
                self.assertIn(b"FULL_OTA_PY_V2", (ov_runtime / "toeic_web" / "translator.py").read_bytes())

                # 5. Corrupt JSON pack is rejected before atomic swap
                mock_state.repo_files["toeic_web/translator.py"] = remote_files["toeic_web/translator.py"]
                mock_state.repo_files["toeic_plan/packs/ota_added_pack.json"] = b"{not valid json"
                with self.assertRaises(ota_updater.OtaError) as json_err:
                    ota_updater.apply_update(
                        bundled_static_dir=bundle_root / "toeic_web" / "static",
                        override_static_dir=ov_static,
                        override_runtime_dir=ov_runtime,
                        bundled_plan_dir=bundle_root / "toeic_plan",
                        bundle_root=bundle_root,
                        state_path=state_path,
                        api_base=api_base,
                    )
                self.assertIn("json", json_err.exception.message.lower())

                # 6. Pure UI-only update downloads 1 blob and mirrors live into override_static_dir
                mock_state.repo_files["toeic_plan/packs/ota_added_pack.json"] = remote_files[
                    "toeic_plan/packs/ota_added_pack.json"
                ]
                # Simulate post-restart state (pending_restart=False)
                st_cur = json.loads(state_path.read_text(encoding="utf-8"))
                st_cur["pending_restart"] = False
                state_path.write_text(json.dumps(st_cur), encoding="utf-8")

                mock_state.downloaded_blobs.clear()
                mock_state.repo_files["toeic_web/static/vocab.js"] = (
                    tracked["toeic_web/static/vocab.js"] + b"\n// UI_ONLY_V3\n"
                )
                mock_state.sha = "4444444444444444444444444444444444444444"
                applied_ui = ota_updater.apply_update(
                    bundled_static_dir=bundle_root / "toeic_web" / "static",
                    override_static_dir=ov_static,
                    override_runtime_dir=ov_runtime,
                    bundled_plan_dir=bundle_root / "toeic_plan",
                    bundle_root=bundle_root,
                    state_path=state_path,
                    api_base=api_base,
                )
                self.assertFalse(applied_ui["requires_restart"])
                self.assertEqual(applied_ui["downloaded_count"], 1)
                self.assertEqual(mock_state.downloaded_blobs, ["toeic_web/static/vocab.js"])
                self.assertIn(b"UI_ONLY_V3", (ov_static / "vocab.js").read_bytes())

                # 7. Restart endpoint & rollback via real ToeicHTTPServer
                restarted_evt = threading.Event()
                httpd = create_server(
                    host="127.0.0.1",
                    port=0,
                    plan_dir=ov_runtime / "toeic_plan",
                    bundled_plan_dir=bundle_root / "toeic_plan",
                    override_static_dir=ov_static,
                    override_runtime_dir=ov_runtime,
                    ota_state_path=state_path,
                    on_restart_requested=restarted_evt.set,
                )
                h_host, h_port = httpd.server_address[:2]
                h_base = f"http://{h_host}:{h_port}"
                h_th = threading.Thread(target=httpd.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
                h_th.start()
                opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
                try:
                    # PDF and ETS MP3 transparently fall back to bundled_plan_dir even though plan_dir is OTA runtime!
                    with opener.open(f"{h_base}/api/sources", timeout=5) as r_src:
                        src_names = {s["filename"] for s in json.loads(r_src.read().decode("utf-8"))["sources"]}
                        self.assertIn("Zenlish-Mini.md", src_names)
                        self.assertIn("Zenlish-Mini.pdf", src_names)

                    with opener.open(f"{h_base}/source/Zenlish-Mini.pdf", timeout=5) as r_pdf:
                        self.assertEqual(r_pdf.status, 200)
                        self.assertEqual(r_pdf.headers.get("Content-Type"), "application/pdf")
                        self.assertTrue(r_pdf.read().startswith(b"%PDF-1.4"))

                    with opener.open(f"{h_base}/api/audio/ets/demo_t01.mp3", timeout=5) as r_mp3:
                        self.assertEqual(r_mp3.status, 200)
                        self.assertEqual(r_mp3.headers.get("Content-Type"), "audio/mpeg")
                        self.assertIn(b"FAKE_MP3", r_mp3.read())

                    cov = audio_bank.get_ets_mp3_coverage(
                        ov_runtime / "toeic_plan",
                        fallback_plan_dir=bundle_root / "toeic_plan",
                    )
                    self.assertIn("DEMO_Q01", cov["part2_qids"])
                    self.assertEqual(cov["track_count"], 1)

                    # Status exposes restart_supported=True
                    with opener.open(f"{h_base}/api/update/status", timeout=5) as r_st:
                        st_payload = json.loads(r_st.read().decode("utf-8"))
                        self.assertTrue(st_payload["restart_supported"])
                        self.assertEqual(st_payload["mode"], "full")

                    # POST /api/update/restart returns 200 and fires callback
                    req_rs = urllib.request.Request(
                        f"{h_base}/api/update/restart",
                        data=b"{}",
                        headers={"Content-Type": "application/json"},
                        method="POST",
                    )
                    with opener.open(req_rs, timeout=5) as r_rs:
                        self.assertTrue(json.loads(r_rs.read().decode("utf-8"))["restarting"])
                    self.assertTrue(restarted_evt.wait(timeout=2.0))

                    # When on_restart_requested is not registered (e.g. Android), /api/update/restart returns 400
                    httpd.on_restart_requested = None
                    with self.assertRaises(urllib.error.HTTPError) as rs400:
                        opener.open(req_rs, timeout=5)
                    self.assertEqual(rs400.exception.code, 400)
                    rs400.exception.close()

                    # Rollback clears both runtime and static overrides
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
                    self.assertFalse(ov_runtime.exists())
                    self.assertFalse(ov_static.exists())
                finally:
                    httpd.shutdown()
                    httpd.server_close()
                    h_th.join(timeout=5.0)
            finally:
                gh_srv.shutdown()
                gh_srv.server_close()
                gh_th.join(timeout=5.0)

    def test_ota_loader_dynamic_import_auto_rollback_and_bundle_upgrade(self) -> None:
        with tempfile.TemporaryDirectory(prefix="toeic_loader_") as tmp:
            root = Path(tmp)
            bundle_root = root / "bundle"
            data_dir = root / "data"
            data_dir.mkdir()
            _build_minimal_bundle(bundle_root)
            (bundle_root / ".fingerprint").write_text("lite:1111111111111111\n", encoding="utf-8")

            ov_runtime = data_dir / "overrides" / "runtime"
            shutil.copytree(bundle_root / "toeic_web", ov_runtime / "toeic_web")
            shutil.copytree(bundle_root / "toeic_plan", ov_runtime / "toeic_plan")
            # Inject recognizable marker into overridden Python module
            tr_path = ov_runtime / "toeic_web" / "translator.py"
            tr_path.write_text(
                tr_path.read_text(encoding="utf-8") + '\nOTA_TEST_MARKER = "LOADED_FROM_OTA_OVERRIDE"\n',
                encoding="utf-8",
            )
            # Stale UI-only override must be cleared when runtime override activates
            stale_static = data_dir / "overrides" / "static"
            stale_static.mkdir(parents=True)
            (stale_static / "app.js").write_text("// STALE_UI", encoding="utf-8")

            state_path = data_dir / "ota_state.json"
            state_path.write_text(
                json.dumps(
                    {
                        "version": 2,
                        "applied_sha": "abcdef1234567890abcdef1234567890abcdef12",
                        "applied_short_sha": "abcdef1",
                        "base_bundle_fingerprint": "lite:1111111111111111",
                        "pending_restart": True,
                    }
                ),
                encoding="utf-8",
            )

            # 1. Fresh Python subprocess verifies MetaPathFinder overrides toeic_web BEFORE a high-priority FrozenImporter
            script_ok = (
                "import importlib.abc, json, sys\n"
                "from pathlib import Path\n"
                f"sys.path.insert(0, {str(_REPO_ROOT)!r})\n"
                "class _FakeFrozenImporter(importlib.abc.MetaPathFinder):\n"
                "    def find_spec(self, fullname, path=None, target=None):\n"
                "        if fullname == 'toeic_web' or fullname.startswith('toeic_web.'):\n"
                "            raise AssertionError('FrozenImporter must not intercept before ToeicWebOverrideFinder')\n"
                "        return None\n"
                "sys.meta_path.insert(0, _FakeFrozenImporter())\n"
                "import toeic_ota_loader\n"
                "def boot(info):\n"
                "    import toeic_web.translator as tr\n"
                "    from toeic_web import runtime_paths\n"
                f"    paths = runtime_paths.resolve_runtime_paths(plan_dir=Path({str(bundle_root / 'toeic_plan')!r}), data_dir=Path({str(data_dir)!r}))\n"
                "    return {\n"
                "        'active': info['active'],\n"
                "        'file': str(Path(tr.__file__).resolve()),\n"
                "        'marker': getattr(tr, 'OTA_TEST_MARKER', None),\n"
                "        'plan_dir': str(paths.plan_dir),\n"
                "        'bundled_plan_dir': str(paths.bundled_plan_dir),\n"
                "    }\n"
                f"res = toeic_ota_loader.boot_with_ota_fallback({str(data_dir)!r}, {str(bundle_root)!r}, boot)\n"
                "print(json.dumps(res))\n"
            )
            proc1 = subprocess.run(
                [sys.executable, "-c", script_ok],
                capture_output=True,
                text=True,
                check=True,
                timeout=20,
            )
            res1 = json.loads(proc1.stdout.strip())
            self.assertTrue(res1["active"])
            self.assertEqual(res1["marker"], "LOADED_FROM_OTA_OVERRIDE")
            self.assertTrue(Path(res1["file"]).is_relative_to(ov_runtime.resolve()))
            self.assertEqual(Path(res1["plan_dir"]), (ov_runtime / "toeic_plan").resolve())
            self.assertEqual(Path(res1["bundled_plan_dir"]), (bundle_root / "toeic_plan").resolve())
            self.assertFalse(stale_static.exists())
            st_after_boot = json.loads(state_path.read_text(encoding="utf-8"))
            self.assertFalse(st_after_boot["pending_restart"])
            self.assertTrue(st_after_boot["runtime_active"])

            # 2. Broken OTA module triggers automatic quarantine & fallback to bundled toeic_web
            (ov_runtime / "toeic_web" / "server.py").write_text(
                'raise RuntimeError("simulated_ota_boot_crash")\n',
                encoding="utf-8",
            )
            script_crash = (
                "import json, sys\n"
                "from pathlib import Path\n"
                f"sys.path.insert(0, {str(_REPO_ROOT)!r})\n"
                "import toeic_ota_loader\n"
                "def boot(info):\n"
                "    import toeic_web.server as srv\n"
                "    return {\n"
                "        'active': info['active'],\n"
                "        'reason': info['reason'],\n"
                "        'server_file': str(Path(srv.__file__).resolve()),\n"
                "    }\n"
                f"res = toeic_ota_loader.boot_with_ota_fallback({str(data_dir)!r}, {str(bundle_root)!r}, boot)\n"
                "print(json.dumps(res))\n"
            )
            proc2 = subprocess.run(
                [sys.executable, "-c", script_crash],
                capture_output=True,
                text=True,
                check=True,
                timeout=20,
            )
            res2 = json.loads(proc2.stdout.strip())
            self.assertFalse(res2["active"])
            self.assertEqual(res2["reason"], "rolled_back_after_boot_error")
            self.assertTrue(Path(res2["server_file"]).is_relative_to(_REPO_ROOT.resolve()))
            self.assertFalse(ov_runtime.exists())
            st_after_crash = json.loads(state_path.read_text(encoding="utf-8"))
            self.assertIn("simulated_ota_boot_crash", st_after_crash.get("last_boot_error", ""))

            # 3. Installing a newer APK/EXE (bundle fingerprint changes) auto-clears stale OTA override
            shutil.copytree(bundle_root / "toeic_web", ov_runtime / "toeic_web")
            shutil.copytree(bundle_root / "toeic_plan", ov_runtime / "toeic_plan")
            state_path.write_text(
                json.dumps(
                    {
                        "version": 2,
                        "applied_sha": "abcdef1234567890abcdef1234567890abcdef12",
                        "base_bundle_fingerprint": "lite:1111111111111111",
                    }
                ),
                encoding="utf-8",
            )
            (bundle_root / ".fingerprint").write_text("lite:9999999999999999\n", encoding="utf-8")
            upgrade_info = toeic_ota_loader.activate_runtime_override(data_dir, bundle_root)
            self.assertFalse(upgrade_info["active"])
            self.assertEqual(upgrade_info["reason"], "bundle_upgraded")
            self.assertFalse(ov_runtime.exists())

    def test_windows_permission_retry_on_atomic_swap_and_403_public_repo_fallback(self) -> None:
        from unittest import mock

        # 1. Transient PermissionError on rename (Windows Defender/Explorer lock) retries and succeeds
        with tempfile.TemporaryDirectory(prefix="toeic_ota_win_retry_") as tmp:
            root = Path(tmp)
            staging = root / ".staging"
            target = root / "runtime"
            backup = root / ".old"
            staging.mkdir()
            (staging / "marker.txt").write_text("NEW_V2", encoding="utf-8")
            target.mkdir()
            (target / "marker.txt").write_text("OLD_V1", encoding="utf-8")

            real_rename = Path.rename
            fail_budget = {"remaining": 2}

            def flaky_rename(self_path: Path, dst: Path):
                if self_path == staging and fail_budget["remaining"] > 0:
                    fail_budget["remaining"] -= 1
                    raise PermissionError("simulated Windows transient lock")
                return real_rename(self_path, dst)

            with (
                mock.patch.object(Path, "rename", flaky_rename),
                mock.patch.object(ota_updater.time, "sleep", lambda _d: None),
            ):
                ota_updater._atomic_swap_dir(staging, target, backup)

            self.assertEqual((target / "marker.txt").read_text(encoding="utf-8"), "NEW_V2")
            self.assertFalse(backup.exists())
            self.assertEqual(fail_budget["remaining"], 0)

        # 2. Fine-grained token with only gist scope returning 403 on public repo falls back to unauthenticated GET
        seen_auth_headers: list[str] = []

        class _FallbackHandler(BaseHTTPRequestHandler):
            def log_message(self, format: str, *args: Any) -> None:
                return

            def do_GET(self) -> None:
                auth = self.headers.get("Authorization", "")
                seen_auth_headers.append(auth)
                if auth:
                    raw = b'{"message":"Resource not accessible by personal access token"}'
                    self.send_response(403)
                    self.send_header("Content-Type", "application/json")
                    self.send_header("Content-Length", str(len(raw)))
                    self.end_headers()
                    self.wfile.write(raw)
                    return
                raw = b'{"ok":true}'
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)

        srv = ThreadingHTTPServer(("127.0.0.1", 0), _FallbackHandler)
        th = threading.Thread(target=srv.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
        th.start()
        try:
            host, port = srv.server_address[:2]
            data = ota_updater._gh_get_json(
                f"http://{host}:{port}/repos/manhquangvo22/toiec/commits/main",
                token="github_pat_gist_only_token",
                timeout=5.0,
                ssl_context=None,
            )
            self.assertEqual(data, {"ok": True})
            self.assertEqual(len(seen_auth_headers), 2)
            self.assertTrue(seen_auth_headers[0].startswith("Bearer "))
            self.assertEqual(seen_auth_headers[1], "")
        finally:
            srv.shutdown()
            srv.server_close()
            th.join(timeout=5.0)

        # 3. OTA _gh_get requests gzip, retries truncated Content-Length, and decompresses cleanly
        import gzip

        ota_calls = {"n": 0, "accept_gzip": False}

        class _GzipRetryHandler(BaseHTTPRequestHandler):
            def log_message(self, format: str, *args: Any) -> None:
                return

            def do_GET(self) -> None:
                ota_calls["n"] += 1
                if "gzip" in (self.headers.get("Accept-Encoding") or "").lower():
                    ota_calls["accept_gzip"] = True
                payload = b'{"sha":"abcdef1234567890abcdef1234567890abcdef12","pad":"' + (b"z" * 1024) + b'"}'
                if ota_calls["n"] == 1:
                    self.send_response(200)
                    self.send_header("Content-Type", "application/json")
                    self.send_header("Content-Length", str(len(payload)))
                    self.end_headers()
                    self.wfile.write(payload[:200])
                    self.wfile.flush()
                    self.close_connection = True
                    return
                gz = gzip.compress(payload)
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Encoding", "gzip")
                self.send_header("Content-Length", str(len(gz)))
                self.end_headers()
                self.wfile.write(gz)

        srv2 = ThreadingHTTPServer(("127.0.0.1", 0), _GzipRetryHandler)
        th2 = threading.Thread(target=srv2.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
        th2.start()
        try:
            host2, port2 = srv2.server_address[:2]
            with mock.patch.object(ota_updater.time, "sleep", lambda _d: None):
                res_obj = ota_updater._gh_get_json(
                    f"http://{host2}:{port2}/repos/manhquangvo22/toiec/commits/main",
                    token="",
                    timeout=5.0,
                    ssl_context=None,
                )
            self.assertEqual(res_obj["sha"], "abcdef1234567890abcdef1234567890abcdef12")
            self.assertEqual(ota_calls["n"], 2)
            self.assertTrue(ota_calls["accept_gzip"])
        finally:
            srv2.shutdown()
            srv2.server_close()
            th2.join(timeout=5.0)


if __name__ == "__main__":
    unittest.main()
