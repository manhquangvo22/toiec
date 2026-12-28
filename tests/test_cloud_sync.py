"""End-to-end tests for private GitHub Gist 2-way smart-merge cloud sync.

Pure Python 3.12 stdlib using a real local mock GitHub Gist HTTP server.
"""

from __future__ import annotations

import json
import os
import stat
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

from toeic_web import analytics, bundle_manifest, cloud_sync, parser
from toeic_web.server import create_server

_REPO_ROOT = Path(__file__).resolve().parent.parent


class _MockGistState:
    def __init__(self, expected_token: str) -> None:
        self.expected_token = expected_token
        self.gists: dict[str, dict[str, Any]] = {}
        self.seq = 0
        self.force_status: int | None = None
        self.truncate_files: bool = False
        self.requests: list[tuple[str, str]] = []


def _start_mock_gist_server(state: _MockGistState) -> tuple[ThreadingHTTPServer, threading.Thread, str]:
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: Any) -> None:
            return

        def _send_json(self, status: int, obj: Any) -> None:
            raw = json.dumps(obj, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def _check_auth(self) -> bool:
            if state.force_status is not None:
                self._send_json(state.force_status, {"message": "forced error"})
                return False
            auth = self.headers.get("Authorization", "")
            if auth != f"Bearer {state.expected_token}":
                self._send_json(401, {"message": "Bad credentials"})
                return False
            return True

        def _serialize_gist(self, gid: str) -> dict[str, Any]:
            g = state.gists[gid]
            files_out: dict[str, Any] = {}
            for fname, content in g["files"].items():
                if state.truncate_files:
                    files_out[fname] = {
                        "filename": fname,
                        "truncated": True,
                        "content": content[:20],
                        "raw_url": f"http://127.0.0.1:{self.server.server_address[1]}/raw/{gid}/{fname}",
                    }
                else:
                    files_out[fname] = {
                        "filename": fname,
                        "truncated": False,
                        "content": content,
                    }
            return {
                "id": gid,
                "public": g["public"],
                "description": g["description"],
                "files": files_out,
            }

        def do_GET(self) -> None:
            state.requests.append(("GET", self.path))
            if not self._check_auth():
                return
            if self.path.startswith("/raw/"):
                parts = self.path[len("/raw/") :].split("/", 1)
                gid, fname = parts[0], parts[1]
                g = state.gists.get(gid)
                if not g or fname not in g["files"]:
                    self._send_json(404, {"message": "Not found"})
                    return
                raw = g["files"][fname].encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "text/plain; charset=utf-8")
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)
                return

            if self.path.startswith("/gists?"):
                from urllib.parse import parse_qs, urlsplit

                qs = parse_qs(urlsplit(self.path).query)
                per_page = int((qs.get("per_page") or ["100"])[0])
                page = int((qs.get("page") or ["1"])[0])
                all_items = [self._serialize_gist(gid) for gid in state.gists]
                start = max(0, (page - 1) * per_page)
                self._send_json(200, all_items[start : start + per_page])
                return

            if self.path.startswith("/gists/"):
                gid = self.path[len("/gists/") :].split("?", 1)[0]
                if gid not in state.gists:
                    self._send_json(404, {"message": "Not Found"})
                    return
                self._send_json(200, self._serialize_gist(gid))
                return

            self._send_json(404, {"message": "Unknown route"})

        def do_POST(self) -> None:
            state.requests.append(("POST", self.path))
            if not self._check_auth():
                return
            if self.path == "/gists":
                length = int(self.headers.get("Content-Length", "0"))
                body = json.loads(self.rfile.read(length).decode("utf-8"))
                state.seq += 1
                gid = f"gistdeadbeef{state.seq:04d}"
                files_map = {k: str(v.get("content") or "") for k, v in (body.get("files") or {}).items()}
                state.gists[gid] = {
                    "public": bool(body.get("public", False)),
                    "description": str(body.get("description") or ""),
                    "files": files_map,
                }
                self._send_json(201, self._serialize_gist(gid))
                return
            self._send_json(404, {"message": "Unknown route"})

        def do_PATCH(self) -> None:
            state.requests.append(("PATCH", self.path))
            if not self._check_auth():
                return
            if self.path.startswith("/gists/"):
                gid = self.path[len("/gists/") :].split("?", 1)[0]
                if gid not in state.gists:
                    self._send_json(404, {"message": "Not Found"})
                    return
                length = int(self.headers.get("Content-Length", "0"))
                body = json.loads(self.rfile.read(length).decode("utf-8"))
                for k, v in (body.get("files") or {}).items():
                    state.gists[gid]["files"][k] = str(v.get("content") or "")
                self._send_json(200, self._serialize_gist(gid))
                return
            self._send_json(404, {"message": "Unknown route"})

    srv = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    th = threading.Thread(target=srv.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
    th.start()
    host, port = srv.server_address[:2]
    return srv, th, f"http://{host}:{port}"


def _write_device_state(
    root: Path,
    *,
    sessions: list[dict[str, Any]],
    pack_status: dict[str, Any],
    sr_items: dict[str, Any],
    vocab_words: list[dict[str, Any]],
) -> tuple[Path, Path, Path, Path]:
    root.mkdir(parents=True, exist_ok=True)
    hist = root / "study_history.json"
    err = root / "error_log.json"
    voc = root / "vocab_data.json"
    cfg = root / "sync_config.json"

    hist.write_text(
        json.dumps({"version": 1, "sessions": sessions, "pack_status": pack_status}),
        encoding="utf-8",
    )
    err.write_text(
        json.dumps(
            {
                "meta": {"version": 1, "updated_at": "2026-12-25T10:00:00+00:00"},
                "part_metrics": {},
                "items": sr_items,
            }
        ),
        encoding="utf-8",
    )
    voc.write_text(
        json.dumps(
            {
                "version": 1,
                "sets": [{"id": "s_core", "title": "Core TOEIC"}],
                "words": vocab_words,
                "sessions": [],
            }
        ),
        encoding="utf-8",
    )
    return cfg, hist, err, voc


class TestCloudSyncPrivateGist(unittest.TestCase):
    def test_two_devices_parallel_offline_study_converge_identically(self) -> None:
        token = "ghp_TestSecretTokenForToeicSync123456"
        mock_state = _MockGistState(expected_token=token)
        mock_srv, mock_th, api_base = _start_mock_gist_server(mock_state)
        try:
            with tempfile.TemporaryDirectory(prefix="toeic_sync_2dev_") as tmp:
                tmp_root = Path(tmp)

                # Device A (Android): studied week1, logged ANDROID_Q1, invoice level 2
                a_cfg, a_hist, a_err, a_voc = _write_device_state(
                    tmp_root / "android",
                    sessions=[
                        {
                            "session_id": "ses_android_1",
                            "timestamp": "2026-12-25T08:00:00+00:00",
                            "session_type": "pack",
                            "source_id": "week1",
                            "accuracy_pct": 85.0,
                            "items": [],
                        }
                    ],
                    pack_status={
                        "week1": {"completed": True, "updated_at": "2026-12-25T08:00:00+00:00"}
                    },
                    sr_items={
                        "ANDROID_Q1": {
                            "part": "Part 2",
                            "mistake_count": 1,
                            "history": [{"date": "2026-12-25", "result": "wrong"}],
                        }
                    },
                    vocab_words=[
                        {"id": "w_inv", "word": "invoice", "srs": {"level": 2, "review_count": 2}}
                    ],
                )

                # Device B (Windows): studied week3 in parallel, logged WIN_Q2, upgraded invoice to level 4 + learned itinerary
                b_cfg, b_hist, b_err, b_voc = _write_device_state(
                    tmp_root / "windows",
                    sessions=[
                        {
                            "session_id": "ses_win_1",
                            "timestamp": "2026-12-25T19:00:00+00:00",
                            "session_type": "pack",
                            "source_id": "week3",
                            "accuracy_pct": 92.0,
                            "items": [],
                        }
                    ],
                    pack_status={
                        "week3": {"completed": True, "updated_at": "2026-12-25T19:00:00+00:00"}
                    },
                    sr_items={
                        "WIN_Q2": {
                            "part": "Part 5",
                            "mistake_count": 2,
                            "history": [
                                {"date": "2026-12-24", "result": "wrong"},
                                {"date": "2026-12-25", "result": "wrong"},
                            ],
                        }
                    },
                    vocab_words=[
                        {"id": "w_inv", "word": "invoice", "srs": {"level": 4, "review_count": 5}},
                        {"id": "w_iti", "word": "itinerary", "srs": {"level": 3, "review_count": 3}},
                    ],
                )

                cloud_sync.update_config(a_cfg, {"token": token, "device_name": "Android"})
                cloud_sync.update_config(b_cfg, {"token": token, "device_name": "Windows"})

                # 1. Android syncs first -> creates strictly PRIVATE Gist
                r1 = cloud_sync.sync_now(
                    config_path=a_cfg,
                    history_path=a_hist,
                    error_log_path=a_err,
                    vocab_path=a_voc,
                    api_base=api_base,
                )
                self.assertEqual(r1["action"], "created")
                self.assertTrue(r1["remote_pushed"])
                self.assertFalse(r1["remote_pulled"])
                created_gid = r1["gist_id"]
                self.assertFalse(mock_state.gists[created_gid]["public"], "Sync Gist MUST be private")

                # 2. Windows syncs with NO gist_id -> auto-discovers Android's private Gist & merges 2-way!
                r2 = cloud_sync.sync_now(
                    config_path=b_cfg,
                    history_path=b_hist,
                    error_log_path=b_err,
                    vocab_path=b_voc,
                    api_base=api_base,
                )
                self.assertEqual(r2["action"], "merged")
                self.assertEqual(r2["gist_id"], created_gid)
                self.assertTrue(r2["remote_pulled"])
                self.assertTrue(r2["remote_pushed"])
                self.assertEqual(r2["summary"]["sessions"], 2)
                self.assertEqual(r2["summary"]["sr_items"], 2)
                self.assertEqual(r2["summary"]["vocab_words"], 2)

                # 3. Android syncs again -> pulls Windows changes; local now matches remote so zero extra PATCH!
                r3 = cloud_sync.sync_now(
                    config_path=a_cfg,
                    history_path=a_hist,
                    error_log_path=a_err,
                    vocab_path=a_voc,
                    api_base=api_base,
                )
                self.assertEqual(r3["action"], "up_to_date")
                self.assertTrue(r3["remote_pulled"])
                self.assertFalse(r3["remote_pushed"])

                # Both Android & Windows must now hold identical merged progress
                for label, h_p, e_p, v_p in (
                    ("android", a_hist, a_err, a_voc),
                    ("windows", b_hist, b_err, b_voc),
                ):
                    h_data = analytics.load_history(h_p)
                    sids = {s["session_id"] for s in h_data["sessions"]}
                    self.assertEqual(sids, {"ses_android_1", "ses_win_1"}, label)
                    self.assertTrue(h_data["pack_status"]["week1"]["completed"], label)
                    self.assertTrue(h_data["pack_status"]["week3"]["completed"], label)

                    e_data = json.loads(e_p.read_text(encoding="utf-8"))
                    self.assertEqual(set(e_data["items"].keys()), {"ANDROID_Q1", "WIN_Q2"}, label)

                    v_data = json.loads(v_p.read_text(encoding="utf-8"))
                    by_word = {w["word"]: w["srs"]["level"] for w in v_data["words"]}
                    self.assertEqual(by_word, {"invoice": 4, "itinerary": 3}, label)

                # 4. Truncated Gist (>1MB) fetches raw_url seamlessly
                mock_state.truncate_files = True
                r4 = cloud_sync.sync_now(
                    config_path=b_cfg,
                    history_path=b_hist,
                    error_log_path=b_err,
                    vocab_path=b_voc,
                    api_base=api_base,
                )
                self.assertEqual(r4["action"], "up_to_date")
                self.assertTrue(any(p.startswith("/raw/") for _, p in mock_state.requests))
        finally:
            mock_srv.shutdown()
            mock_srv.server_close()
            mock_th.join(timeout=5.0)

    def test_sync_rest_api_security_masking_and_error_handling(self) -> None:
        secret_token = "ghp_SuperSecretNeverLeakToken987654"
        with tempfile.TemporaryDirectory(prefix="toeic_sync_api_") as tmp:
            tmp_dir = Path(tmp)
            cfg_path, hist_path, err_path, voc_path = _write_device_state(
                tmp_dir,
                sessions=[],
                pack_status={},
                sr_items={},
                vocab_words=[],
            )
            httpd = create_server(
                host="127.0.0.1",
                port=0,
                plan_dir=parser.PLAN_DIR,
                error_log_path=err_path,
                history_path=hist_path,
                vocab_path=voc_path,
                sync_config_path=cfg_path,
            )
            host, port = httpd.server_address[:2]
            base = f"http://{host}:{port}"
            th = threading.Thread(target=httpd.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
            th.start()
            opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))

            def _req(method: str, path: str, body: dict | None = None) -> tuple[int, dict, str]:
                raw = json.dumps(body).encode("utf-8") if body is not None else None
                headers = {"Content-Type": "application/json"} if raw is not None else {}
                req = urllib.request.Request(f"{base}{path}", data=raw, headers=headers, method=method)
                try:
                    with opener.open(req, timeout=5) as r:
                        txt = r.read().decode("utf-8")
                        return r.status, json.loads(txt), txt
                except urllib.error.HTTPError as e:
                    with e:
                        txt = e.read().decode("utf-8")
                        return e.code, json.loads(txt), txt

            try:
                # 1. Initially unconfigured -> POST /api/sync/now returns 400
                st0, c0, _ = _req("GET", "/api/sync/config")
                self.assertEqual(st0, 200)
                self.assertFalse(c0["configured"])

                st_unconf, err_unconf, _ = _req("POST", "/api/sync/now", {})
                self.assertEqual(st_unconf, 400)
                self.assertIn("Token", err_unconf["error"])

                # 2. Invalid token with whitespace / invalid gist_id rejected with 400
                st_bad1, _, _ = _req("PUT", "/api/sync/config", {"token": "ghp_bad token\nwith newline"})
                self.assertEqual(st_bad1, 400)
                st_bad2, _, _ = _req("PUT", "/api/sync/config", {"gist_id": "../evil"})
                self.assertEqual(st_bad2, 400)

                # 3. Valid save -> masked response NEVER contains raw token; POSIX mode is 0600
                st_put, c1, raw_c1 = _req(
                    "PUT",
                    "/api/sync/config",
                    {"token": secret_token, "device_name": "My Phone"},
                )
                self.assertEqual(st_put, 200)
                self.assertTrue(c1["configured"])
                self.assertEqual(c1["device_name"], "My Phone")
                self.assertNotIn(secret_token, raw_c1)
                self.assertTrue(c1["token_masked"].endswith("7654"))

                if os.name != "nt":
                    mode = stat.S_IMODE(cfg_path.stat().st_mode)
                    self.assertEqual(mode, 0o600)

                # 4. Updating device_name without passing token preserves saved token
                st_put2, c2, _ = _req("PUT", "/api/sync/config", {"device_name": "Work PC"})
                self.assertEqual(st_put2, 200)
                self.assertTrue(c2["configured"])
                self.assertEqual(c2["device_name"], "Work PC")

                # 5. Exported backup bundle NEVER contains sync_config or secret token
                st_exp, _, raw_exp = _req("GET", "/api/backup/export")
                self.assertEqual(st_exp, 200)
                self.assertNotIn(secret_token, raw_exp)
                self.assertNotIn("sync_config", raw_exp)

                # 6. Bundle manifest NEVER packages sync_config.json
                for variant in ("full", "lite"):
                    names = {src.name for src, _ in bundle_manifest.collect_bundle_entries(_REPO_ROOT, variant=variant)}
                    self.assertNotIn("sync_config.json", names)

                # 7. DELETE /api/sync/config cleanly removes saved token
                st_del, c3, _ = _req("DELETE", "/api/sync/config")
                self.assertEqual(st_del, 200)
                self.assertFalse(c3["configured"])
                self.assertEqual(c3["token_masked"], "")
            finally:
                httpd.shutdown()
                httpd.server_close()
                th.join(timeout=5.0)

    def test_auth_and_offline_errors_recorded_cleanly(self) -> None:
        mock_state = _MockGistState(expected_token="ghp_ValidToken123456")
        mock_srv, mock_th, api_base = _start_mock_gist_server(mock_state)
        try:
            with tempfile.TemporaryDirectory(prefix="toeic_sync_err_") as tmp:
                cfg, hist, err, voc = _write_device_state(
                    Path(tmp),
                    sessions=[],
                    pack_status={},
                    sr_items={},
                    vocab_words=[],
                )
                cloud_sync.update_config(cfg, {"token": "ghp_WrongToken999999"})
                with self.assertRaises(cloud_sync.SyncError) as ctx:
                    cloud_sync.sync_now(
                        config_path=cfg,
                        history_path=hist,
                        error_log_path=err,
                        vocab_path=voc,
                        api_base=api_base,
                    )
                self.assertEqual(ctx.exception.status_code, 401)
                pub = cloud_sync.get_public_config(cfg)
                self.assertEqual(pub["last_sync_status"], "error")
                self.assertIn("Token", pub["last_error"])

                mock_state.force_status = 403
                with self.assertRaises(cloud_sync.SyncError) as ctx403:
                    cloud_sync.sync_now(
                        config_path=cfg,
                        history_path=hist,
                        error_log_path=err,
                        vocab_path=voc,
                        api_base=api_base,
                    )
                self.assertEqual(ctx403.exception.status_code, 403)
        finally:
            mock_srv.shutdown()
            mock_srv.server_close()
            mock_th.join(timeout=5.0)

        # Offline / unreachable server -> 502 with clear offline message
        with tempfile.TemporaryDirectory(prefix="toeic_sync_off_") as tmp:
            cfg, hist, err, voc = _write_device_state(
                Path(tmp),
                sessions=[],
                pack_status={},
                sr_items={},
                vocab_words=[],
            )
            cloud_sync.update_config(cfg, {"token": "ghp_ValidToken123456"})
            with self.assertRaises(cloud_sync.SyncError) as ctx_off:
                cloud_sync.sync_now(
                    config_path=cfg,
                    history_path=hist,
                    error_log_path=err,
                    vocab_path=voc,
                    api_base="http://127.0.0.1:1",
                    timeout=2.0,
                )
            self.assertEqual(ctx_off.exception.status_code, 502)
            self.assertIn("offline", ctx_off.exception.message.lower())

    def test_real_vocab_dict_store_two_way_gist_sync_and_overview(self) -> None:
        """Regression test: real vocab.py dict-schema vocab_data.json syncs 2-way cleanly without validation errors."""
        import datetime as dt
        from toeic_web import vocab

        token = "ghp_RealVocabDictSchemaSyncToken12345"
        mock_state = _MockGistState(expected_token=token)
        mock_srv, mock_th, api_base = _start_mock_gist_server(mock_state)
        try:
            with tempfile.TemporaryDirectory(prefix="toeic_sync_vocab_dict_") as tmp:
                tmp_root = Path(tmp)
                t1 = dt.datetime(2026, 12, 26, 9, 0, tzinfo=dt.timezone.utc)
                t2 = dt.datetime(2026, 12, 26, 14, 0, tzinfo=dt.timezone.utc)
                t3 = dt.datetime(2026, 12, 27, 8, 0, tzinfo=dt.timezone.utc)

                def _init_empty_device(dev_dir: Path) -> tuple[Path, Path, Path, Path]:
                    dev_dir.mkdir(parents=True, exist_ok=True)
                    cfg = dev_dir / "sync_config.json"
                    hist = dev_dir / "study_history.json"
                    err = dev_dir / "error_log.json"
                    voc = dev_dir / "vocab_data.json"
                    hist.write_text(json.dumps({"version": 1, "sessions": [], "pack_status": {}}), encoding="utf-8")
                    err.write_text(
                        json.dumps({"meta": {"version": 1}, "part_metrics": {}, "items": {}}),
                        encoding="utf-8",
                    )
                    return cfg, hist, err, voc

                a_cfg, a_hist, a_err, a_voc = _init_empty_device(tmp_root / "linux")
                b_cfg, b_hist, b_err, b_voc = _init_empty_device(tmp_root / "android")

                # Device A creates real dict-schema vocab_data.json via vocab.py APIs
                wa_inv = vocab.quick_add_word(
                    word="invoice", meaning="hóa đơn", vocab_path=a_voc, now=t1
                )["word"]
                vocab.quick_add_word(
                    word="reimburse", meaning="hoàn tiền", vocab_path=a_voc, now=t1
                )
                vocab.submit_session(
                    mode="quiz",
                    results=[{"word_id": wa_inv["id"], "is_correct": True}],
                    set_id=vocab.AUTO_PRACTICE_SET_ID,
                    vocab_path=a_voc,
                    now=t1,
                )

                # Device B independently adds same word 'invoice' (different random id) + 'itinerary' and studies 'invoice' twice
                wb_inv = vocab.quick_add_word(
                    word="invoice", meaning="hóa đơn thương mại", vocab_path=b_voc, now=t2
                )["word"]
                vocab.quick_add_word(
                    word="itinerary", meaning="lịch trình", vocab_path=b_voc, now=t2
                )
                vocab.submit_session(
                    mode="quiz",
                    results=[{"word_id": wb_inv["id"], "is_correct": True}],
                    set_id=vocab.AUTO_PRACTICE_SET_ID,
                    vocab_path=b_voc,
                    now=t2,
                )
                vocab.submit_session(
                    mode="typing",
                    results=[{"word_id": wb_inv["id"], "is_correct": True}],
                    set_id=vocab.AUTO_PRACTICE_SET_ID,
                    vocab_path=b_voc,
                    now=t3,
                )

                self.assertIsInstance(json.loads(a_voc.read_text(encoding="utf-8"))["sets"], dict)
                self.assertIsInstance(json.loads(a_voc.read_text(encoding="utf-8"))["words"], dict)

                cloud_sync.update_config(a_cfg, {"token": token, "device_name": "Linux"})
                cloud_sync.update_config(b_cfg, {"token": token, "device_name": "Android"})

                # 1. Linux creates Gist
                r1 = cloud_sync.sync_now(
                    config_path=a_cfg,
                    history_path=a_hist,
                    error_log_path=a_err,
                    vocab_path=a_voc,
                    api_base=api_base,
                )
                self.assertEqual(r1["action"], "created")
                self.assertFalse(r1["local_changed"])
                self.assertEqual(r1["summary"]["vocab_words"], 2)

                # 2. Linux syncs a second time against its own dict-schema Gist -> must succeed (previously threw vocab_data list error!)
                r1_again = cloud_sync.sync_now(
                    config_path=a_cfg,
                    history_path=a_hist,
                    error_log_path=a_err,
                    vocab_path=a_voc,
                    api_base=api_base,
                )
                self.assertEqual(r1_again["action"], "up_to_date")
                self.assertTrue(r1_again["remote_pulled"])
                self.assertFalse(r1_again["remote_pushed"])
                self.assertFalse(r1_again["local_changed"])

                # 3. Android discovers Gist & merges both devices' real dict-schema stores
                r2 = cloud_sync.sync_now(
                    config_path=b_cfg,
                    history_path=b_hist,
                    error_log_path=b_err,
                    vocab_path=b_voc,
                    api_base=api_base,
                )
                self.assertEqual(r2["action"], "merged")
                self.assertTrue(r2["local_changed"])
                self.assertEqual(r2["summary"]["vocab_words"], 3)

                # 4. Linux pulls merged Gist -> local state updates (local_changed=True) with zero extra PATCH
                r3 = cloud_sync.sync_now(
                    config_path=a_cfg,
                    history_path=a_hist,
                    error_log_path=a_err,
                    vocab_path=a_voc,
                    api_base=api_base,
                )
                self.assertEqual(r3["action"], "up_to_date")
                self.assertTrue(r3["remote_pulled"])
                self.assertFalse(r3["remote_pushed"])
                self.assertTrue(r3["local_changed"])

                # 5. Linux syncs once more immediately -> idle no-op (local_changed=False)
                r4 = cloud_sync.sync_now(
                    config_path=a_cfg,
                    history_path=a_hist,
                    error_log_path=a_err,
                    vocab_path=a_voc,
                    api_base=api_base,
                )
                self.assertEqual(r4["action"], "up_to_date")
                self.assertFalse(r4["remote_pushed"])
                self.assertFalse(r4["local_changed"])

                # Both devices must load cleanly in vocab.get_overview() with zero corrupt backups
                for label, vp in (("linux", a_voc), ("android", b_voc)):
                    ov = vocab.get_overview(vocab_path=vp, now=t3)
                    self.assertEqual(ov["stats"]["total_words"], 3, label)
                    self.assertEqual(list(vp.parent.glob("vocab_data.corrupt.*.json")), [], label)
                    raw = json.loads(vp.read_text(encoding="utf-8"))
                    self.assertIsInstance(raw["sets"], dict, label)
                    self.assertIsInstance(raw["words"], dict, label)
                    by_norm = {w["normalized"]: w for w in raw["words"].values()}
                    self.assertEqual(set(by_norm.keys()), {"invoice", "reimburse", "itinerary"}, label)
                    self.assertEqual(by_norm["invoice"]["srs_level"], 2, label)
                    self.assertEqual(by_norm["invoice"]["total_reviews"], 2, label)
                    self.assertEqual(len(raw["sessions"]), 3, label)
        finally:
            mock_srv.shutdown()
            mock_srv.server_close()
            mock_th.join(timeout=5.0)

    def test_frontend_auto_sync_triggers_and_js_syntax(self) -> None:
        import shutil
        import subprocess

        app_js = (_REPO_ROOT / "toeic_web" / "static" / "app.js").read_text(encoding="utf-8")
        vocab_js = (_REPO_ROOT / "toeic_web" / "static" / "vocab.js").read_text(encoding="utf-8")
        style_css = (_REPO_ROOT / "toeic_web" / "static" / "style.css").read_text(encoding="utf-8")

        for required_snippet in (
            'window.addEventListener("toeic:quizGraded"',
            'window.addEventListener("toeic:vocabSubmitted"',
            'window.addEventListener("toeic:vocabMutated"',
            'window.addEventListener("toeic:progressMutated"',
            'document.addEventListener("visibilitychange"',
            'window.addEventListener("focus"',
            'window.addEventListener("online"',
            "FOREGROUND_SYNC_COOLDOWN_MS",
            "autoSyncPendingWhileInFlight",
            "lastSyncAttemptAtMs",
            'classList.toggle("is-error"',
            '"Lỗi đồng bộ"',
            "hasNativeAndroidRestart",
            "window.AndroidBridge.restartApp()",
            "res.local_changed",
            'action: "pack_status"',
            'action: "sr_log"',
            'action: "sr_review"',
        ):
            self.assertIn(required_snippet, app_js)

        self.assertIn(".topbar-sync-btn.is-error", style_css)

        for required_vocab_snippet in (
            "NON_MUTATING_VOCAB_POST_PATHS",
            '"/api/vocab/session/start"',
            '"/api/vocab/translate"',
            'new CustomEvent("toeic:vocabMutated"',
        ):
            self.assertIn(required_vocab_snippet, vocab_js)

        node_bin = shutil.which("node")
        if node_bin:
            for js_file in (
                _REPO_ROOT / "toeic_web" / "static" / "app.js",
                _REPO_ROOT / "toeic_web" / "static" / "vocab.js",
            ):
                proc = subprocess.run(
                    [node_bin, "--check", str(js_file)],
                    capture_output=True,
                    text=True,
                    check=False,
                )
                self.assertEqual(
                    proc.returncode,
                    0,
                    f"JS syntax check failed for {js_file.name}: {proc.stderr}",
                )

    def test_srs_demotion_manual_edit_deletion_tombstones_and_readd_sync(self) -> None:
        """Verify wrong SRS review, manual edits, word/set deletion tombstones, and re-add sync cleanly."""
        import datetime as dt
        from toeic_web import vocab

        token = "ghp_TombstoneAndSrsDemotionToken12345"
        state = _MockGistState(token)
        mock_srv, mock_th, api_base = _start_mock_gist_server(state)
        try:
            t1 = dt.datetime(2026, 12, 28, 1, 0, 0, tzinfo=dt.timezone.utc)
            t2 = dt.datetime(2026, 12, 28, 2, 0, 0, tzinfo=dt.timezone.utc)
            t3 = dt.datetime(2026, 12, 28, 3, 0, 0, tzinfo=dt.timezone.utc)
            t4 = dt.datetime(2026, 12, 28, 4, 0, 0, tzinfo=dt.timezone.utc)
            t5 = dt.datetime(2026, 12, 28, 5, 0, 0, tzinfo=dt.timezone.utc)

            with tempfile.TemporaryDirectory(prefix="toeic_sync_tombstone_") as tmp:
                tmp_root = Path(tmp)

                def _init_dev(dev_dir: Path) -> tuple[Path, Path, Path, Path]:
                    dev_dir.mkdir(parents=True, exist_ok=True)
                    cfg = dev_dir / "sync_config.json"
                    hist = dev_dir / "study_history.json"
                    err = dev_dir / "error_log.json"
                    voc = dev_dir / "vocab_data.json"
                    hist.write_text(json.dumps({"version": 1, "sessions": [], "pack_status": {}}), encoding="utf-8")
                    err.write_text(
                        json.dumps({"meta": {"version": 1}, "part_metrics": {}, "items": {}}),
                        encoding="utf-8",
                    )
                    return cfg, hist, err, voc

                a_cfg, a_hist, a_err, a_voc = _init_dev(tmp_root / "windows")
                b_cfg, b_hist, b_err, b_voc = _init_dev(tmp_root / "android")

                cloud_sync.update_config(a_cfg, {"token": token, "device_name": "Windows"})
                cloud_sync.update_config(b_cfg, {"token": token, "device_name": "Android"})

                # 1. Windows creates custom set + words and advances 'invoice' to SRS Lv4 (mastered=True, reviews=4)
                custom_set = vocab.create_set(title="Business Travel", vocab_path=a_voc, now=t1)
                custom_sid = custom_set["id"]
                w_inv = vocab.quick_add_word(word="invoice", meaning="hóa đơn", vocab_path=a_voc, now=t1)["word"]
                w_rei = vocab.quick_add_word(word="reimburse", meaning="hoàn tiền", vocab_path=a_voc, now=t1)["word"]
                vocab.add_word(set_id=custom_sid, word="itinerary", meaning="lịch trình", vocab_path=a_voc, now=t1)

                for step_min in range(4):
                    vocab.submit_session(
                        mode="quiz",
                        results=[{"word_id": w_inv["id"], "is_correct": True}],
                        set_id=vocab.AUTO_PRACTICE_SET_ID,
                        vocab_path=a_voc,
                        now=t1 + dt.timedelta(minutes=step_min + 1),
                    )
                vocab.update_word(w_rei["id"], {"mastered": True, "srs_level": 3}, vocab_path=a_voc, now=t1 + dt.timedelta(minutes=5))

                # Sync Windows -> Gist -> Android
                cloud_sync.sync_now(config_path=a_cfg, history_path=a_hist, error_log_path=a_err, vocab_path=a_voc, api_base=api_base)
                cloud_sync.sync_now(config_path=b_cfg, history_path=b_hist, error_log_path=b_err, vocab_path=b_voc, api_base=api_base)

                # 2. Android reviews 'invoice' WRONG (drops Lv4 -> Lv3, mastered=False, reviews=5)
                #    and manually edits 'reimburse' (un-marks mastered=False + updates meaning)
                b_words = {w["normalized"]: w for w in json.loads(b_voc.read_text(encoding="utf-8"))["words"].values()}
                vocab.submit_session(
                    mode="srs",
                    results=[{"word_id": b_words["invoice"]["id"], "is_correct": False}],
                    set_id=vocab.AUTO_PRACTICE_SET_ID,
                    vocab_path=b_voc,
                    now=t2,
                )
                vocab.update_word(
                    b_words["reimburse"]["id"],
                    {"mastered": False, "meaning": "hoàn trả chi phí"},
                    vocab_path=b_voc,
                    now=t2,
                )

                # Android pushes -> Windows pulls: wrong review & manual edit MUST win over stale Lv4/mastered=True on Gist
                r_b_push = cloud_sync.sync_now(config_path=b_cfg, history_path=b_hist, error_log_path=b_err, vocab_path=b_voc, api_base=api_base)
                self.assertEqual(r_b_push["action"], "merged")
                r_a_pull = cloud_sync.sync_now(config_path=a_cfg, history_path=a_hist, error_log_path=a_err, vocab_path=a_voc, api_base=api_base)
                self.assertTrue(r_a_pull["local_changed"])

                for label, vp in (("windows", a_voc), ("android", b_voc)):
                    by_norm = {w["normalized"]: w for w in json.loads(vp.read_text(encoding="utf-8"))["words"].values()}
                    self.assertEqual(by_norm["invoice"]["srs_level"], 3, label)
                    self.assertEqual(by_norm["invoice"]["total_reviews"], 5, label)
                    self.assertFalse(by_norm["invoice"]["mastered"], label)
                    self.assertFalse(by_norm["reimburse"]["mastered"], label)
                    self.assertEqual(by_norm["reimburse"]["meaning"], "hoàn trả chi phí", label)

                # 3. Windows deletes 'invoice' AND deletes entire custom set 'Business Travel' at t3
                a_words = {w["normalized"]: w for w in json.loads(a_voc.read_text(encoding="utf-8"))["words"].values()}
                vocab.delete_word(a_words["invoice"]["id"], vocab_path=a_voc, now=t3)
                vocab.delete_set(custom_sid, vocab_path=a_voc, now=t3)

                # Sync Windows -> Gist -> Android: deleted word & set MUST NOT resurrect on either device
                r_del_push = cloud_sync.sync_now(config_path=a_cfg, history_path=a_hist, error_log_path=a_err, vocab_path=a_voc, api_base=api_base)
                self.assertEqual(r_del_push["action"], "merged")
                r_del_pull = cloud_sync.sync_now(config_path=b_cfg, history_path=b_hist, error_log_path=b_err, vocab_path=b_voc, api_base=api_base)
                self.assertTrue(r_del_pull["local_changed"])

                for label, vp in (("windows", a_voc), ("android", b_voc)):
                    raw = json.loads(vp.read_text(encoding="utf-8"))
                    norms = {w["normalized"] for w in raw["words"].values()}
                    self.assertNotIn("invoice", norms, label)
                    self.assertNotIn("itinerary", norms, label)
                    self.assertIn("reimburse", norms, label)
                    self.assertNotIn(custom_sid, raw["sets"], label)

                # 4. Android re-adds 'invoice' at t4 > t3 -> tombstone cleared & word syncs back to Windows
                vocab.quick_add_word(word="invoice", meaning="hóa đơn mới", vocab_path=b_voc, now=t4)
                cloud_sync.sync_now(config_path=b_cfg, history_path=b_hist, error_log_path=b_err, vocab_path=b_voc, api_base=api_base)
                r_readd = cloud_sync.sync_now(config_path=a_cfg, history_path=a_hist, error_log_path=a_err, vocab_path=a_voc, api_base=api_base)
                self.assertTrue(r_readd["local_changed"])

                for label, vp in (("windows", a_voc), ("android", b_voc)):
                    by_norm = {w["normalized"]: w for w in json.loads(vp.read_text(encoding="utf-8"))["words"].values()}
                    self.assertIn("invoice", by_norm, label)
                    self.assertEqual(by_norm["invoice"]["meaning"], "hóa đơn mới", label)
                    ov = vocab.get_overview(vocab_path=vp, now=t5)
                    self.assertEqual(ov["stats"]["total_words"], 2, label)
        finally:
            mock_srv.shutdown()
            mock_srv.server_close()
            mock_th.join(timeout=5.0)

    def test_discover_existing_sync_gist_paginates_beyond_first_100_gists(self) -> None:
        token = "ghp_PaginatedGistDiscoveryToken12345"
        state = _MockGistState(token)
        for i in range(105):
            gid = f"dummyGist{i:04d}abcd"
            state.gists[gid] = {
                "public": False,
                "description": f"Unrelated {i}",
                "files": {"notes.txt": "hello"},
            }
        target_gid = "targetSyncGist9999"
        state.gists[target_gid] = {
            "public": False,
            "description": cloud_sync.SYNC_GIST_DESCRIPTION,
            "files": {cloud_sync.SYNC_GIST_FILENAME: "{}"},
        }
        mock_srv, mock_th, api_base = _start_mock_gist_server(state)
        try:
            discovered = cloud_sync._discover_existing_sync_gist_id(
                api_base=api_base,
                token=token,
                timeout=5.0,
                ssl_context=None,
            )
            self.assertEqual(discovered, target_gid)
            gist_list_reqs = [p for m, p in state.requests if m == "GET" and p.startswith("/gists?")]
            self.assertEqual(len(gist_list_reqs), 2)
            self.assertIn("page=1", gist_list_reqs[0])
            self.assertIn("page=2", gist_list_reqs[1])
        finally:
            mock_srv.shutdown()
            mock_srv.server_close()
            mock_th.join(timeout=5.0)

    def test_gzip_response_truncated_content_length_retry_and_gzip_bomb_guard(self) -> None:
        import gzip
        from unittest import mock

        attempts = {"truncated": 0, "gzip_seen": False}

        class _TransportHandler(BaseHTTPRequestHandler):
            def log_message(self, format: str, *args: Any) -> None:
                return

            def do_GET(self) -> None:
                if "gzip" in (self.headers.get("Accept-Encoding") or "").lower():
                    attempts["gzip_seen"] = True

                if self.path == "/gists/truncated1234":
                    attempts["truncated"] += 1
                    full_body = json.dumps({"id": "truncated1234", "ok": True, "pad": "x" * 2048}).encode("utf-8")
                    if attempts["truncated"] == 1:
                        # Declare full Content-Length but drop connection early (repro of 935584/949821 bug)
                        self.send_response(200)
                        self.send_header("Content-Type", "application/json; charset=utf-8")
                        self.send_header("Content-Length", str(len(full_body)))
                        self.end_headers()
                        self.wfile.write(full_body[:500])
                        self.wfile.flush()
                        self.close_connection = True
                        return
                    gz = gzip.compress(full_body)
                    self.send_response(200)
                    self.send_header("Content-Type", "application/json; charset=utf-8")
                    self.send_header("Content-Encoding", "gzip")
                    self.send_header("Content-Length", str(len(gz)))
                    self.end_headers()
                    self.wfile.write(gz)
                    return

                if self.path == "/gists/bomb1234":
                    # Small compressed payload that expands beyond max_bytes
                    gz_bomb = gzip.compress(b"A" * (64 * 1024))
                    self.send_response(200)
                    self.send_header("Content-Type", "application/json; charset=utf-8")
                    self.send_header("Content-Encoding", "gzip")
                    self.send_header("Content-Length", str(len(gz_bomb)))
                    self.end_headers()
                    self.wfile.write(gz_bomb)
                    return

                self.send_response(404)
                self.end_headers()

        srv = ThreadingHTTPServer(("127.0.0.1", 0), _TransportHandler)
        th = threading.Thread(target=srv.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
        th.start()
        try:
            host, port = srv.server_address[:2]
            with mock.patch.object(cloud_sync.time, "sleep", lambda _d: None):
                status, parsed = cloud_sync._github_request(
                    "GET",
                    f"http://{host}:{port}/gists/truncated1234",
                    token="ghp_TestGzipRetryToken12345",
                    timeout=5.0,
                    ssl_context=None,
                )
            self.assertEqual(status, 200)
            self.assertTrue(parsed["ok"])
            self.assertEqual(attempts["truncated"], 2)
            self.assertTrue(attempts["gzip_seen"])

            # Gzip bomb guard rejects payload expanding past MAX_REMOTE_BYTES
            with (
                mock.patch.object(cloud_sync, "MAX_REMOTE_BYTES", 8192),
                self.assertRaises(cloud_sync.SyncError) as bomb_ctx,
            ):
                cloud_sync._github_request(
                    "GET",
                    f"http://{host}:{port}/gists/bomb1234",
                    token="ghp_TestGzipRetryToken12345",
                    timeout=5.0,
                    ssl_context=None,
                )
            self.assertIn("vượt quá giới hạn", bomb_ctx.exception.message.lower())
        finally:
            srv.shutdown()
            srv.server_close()
            th.join(timeout=5.0)


if __name__ == "__main__":
    unittest.main()
