"""Cross-platform packaging, in-process SR, backup/restore, and desktop launcher tests.

Pure Python 3.12 standard library (runs cleanly on both Linux and Windows).
"""

from __future__ import annotations

import concurrent.futures
import json
import os
import shutil
import struct
import subprocess
import sys
import tempfile
import time
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from unittest import mock

import desktop_app
import types
from toeic_web import analytics, backup, bundle_manifest, parser, runtime_paths, sr_bridge, sr_engine
from toeic_web.server import create_server

_REPO_ROOT = Path(__file__).resolve().parent.parent
_REAL_ERROR_LOG = parser.PLAN_DIR / "error_log.json"


class TestVendoredSrEngineInProcess(unittest.TestCase):
    def test_inprocess_sr_bridge_zero_subprocess_parity_and_concurrency(self) -> None:
        with tempfile.TemporaryDirectory(prefix="toeic_sr_inproc_") as tmp:
            tmp_log = Path(tmp) / "error_log.json"
            shutil.copy2(_REAL_ERROR_LOG, tmp_log)

            # Assert subprocess.run is NEVER called by get_sr_status / get_sr_due / log_sr_result
            with mock.patch.object(
                subprocess,
                "run",
                side_effect=AssertionError("subprocess.run must not be called in-process"),
            ):
                t0 = time.perf_counter()
                status = sr_bridge.get_sr_status(tmp_log)
                due = sr_bridge.get_sr_due(tmp_log, limit=10)
                elapsed = time.perf_counter() - t0
                self.assertLess(elapsed, 0.5, f"In-process SR too slow: {elapsed:.3f}s")
                self.assertIn("summary", status)
                self.assertIn("weights", status)
                self.assertLessEqual(len(due.get("items", [])), 10)

                # Concurrent writes under shared RLock must produce valid JSON with zero lost items
                def _log_one(i: int) -> dict:
                    return sr_bridge.log_sr_result(
                        tmp_log,
                        item_id=f"CONC_TEST_Q{i:02d}",
                        result="wrong",
                        part="Part 5",
                        chosen="B",
                        answer="A",
                        dang_cau="Ngữ pháp",
                        de_bai=f"Concurrent test {i}",
                    )

                with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:
                    outcomes = list(pool.map(_log_one, range(8)))
                self.assertEqual(len(outcomes), 8)

            saved = json.loads(tmp_log.read_text(encoding="utf-8"))
            for i in range(8):
                self.assertIn(f"CONC_TEST_Q{i:02d}", saved["items"])

            # Verify exact structural parity with vendored sr_engine CLI
            cli_summary = sr_bridge._run_sr_engine_json(
                ["summary", "--log", str(tmp_log), "--json"]
            )
            inproc_summary = sr_bridge.get_sr_status(tmp_log)["summary"]
            self.assertEqual(inproc_summary["total_items"], cli_summary["total_items"])
            self.assertEqual(inproc_summary["active_open"], cli_summary["active_open"])


class TestRuntimePathsAndFrozenSeeding(unittest.TestCase):
    def test_data_dir_and_mocked_frozen_meipass_seeding(self) -> None:
        with tempfile.TemporaryDirectory(prefix="toeic_paths_") as tmp:
            root = Path(tmp)
            fake_bundle = root / "bundle"
            (fake_bundle / "toeic_web" / "static").mkdir(parents=True)
            (fake_bundle / "toeic_plan").mkdir(parents=True)
            shutil.copy2(_REAL_ERROR_LOG, fake_bundle / "toeic_plan" / "error_log.json")
            (fake_bundle / "toeic_web" / "study_history.json").write_text(
                json.dumps({"version": 1, "sessions": [], "pack_status": {"week1": {"completed": True, "updated_at": "2026-01-01T00:00:00+00:00"}}}),
                encoding="utf-8",
            )

            # 1. Explicit --data-dir seeds missing files once and never overwrites user edits
            user_data = root / "user_data"
            paths = runtime_paths.resolve_runtime_paths(
                plan_dir=fake_bundle / "toeic_plan",
                data_dir=user_data,
                seed_writable=True,
            )
            self.assertEqual(paths.data_dir, user_data.resolve())
            self.assertEqual(paths.error_log_path, (user_data / "error_log.json").resolve())
            self.assertEqual(paths.history_path, (user_data / "study_history.json").resolve())
            self.assertTrue(paths.error_log_path.is_file())
            self.assertTrue(paths.history_path.is_file())

            # Mutate user history, re-resolve, verify user data is NOT overwritten
            paths.history_path.write_text('{"version": 1, "sessions": [{"session_id": "keep"}], "pack_status": {}}', encoding="utf-8")
            runtime_paths.resolve_runtime_paths(
                plan_dir=fake_bundle / "toeic_plan",
                data_dir=user_data,
                seed_writable=True,
            )
            self.assertIn("keep", paths.history_path.read_text(encoding="utf-8"))

            # 2. Mock PyInstaller frozen bundle with portable.flag next to executable
            exe_dir = root / "portable_dist"
            exe_dir.mkdir()
            (exe_dir / "portable.flag").write_text("", encoding="utf-8")
            fake_exe = exe_dir / "TOEICStudy.exe"
            with (
                mock.patch.object(sys, "frozen", True, create=True),
                mock.patch.object(sys, "_MEIPASS", str(fake_bundle), create=True),
                mock.patch.object(sys, "executable", str(fake_exe)),
                mock.patch.dict(os.environ, {"TOEIC_DATA_DIR": ""}, clear=False),
            ):
                frozen_paths = runtime_paths.resolve_runtime_paths(seed_writable=True)
                self.assertEqual(frozen_paths.bundle_root, fake_bundle.resolve())
                self.assertEqual(frozen_paths.static_dir, (fake_bundle / "toeic_web" / "static").resolve())
                self.assertEqual(frozen_paths.data_dir, (exe_dir / "data").resolve())
                self.assertTrue((exe_dir / "data" / "error_log.json").is_file())


class TestBackupExportImportAndRollback(unittest.TestCase):
    def test_backup_api_export_dry_run_merge_replace_and_rollback(self) -> None:
        with tempfile.TemporaryDirectory(prefix="toeic_bkp_") as tmp:
            tmp_dir = Path(tmp)
            err_log = tmp_dir / "error_log.json"
            hist = tmp_dir / "study_history.json"
            voc = tmp_dir / "vocab_data.json"
            shutil.copy2(_REAL_ERROR_LOG, err_log)
            hist.write_text(
                json.dumps(
                    {
                        "version": 1,
                        "sessions": [
                            {"session_id": "ses_local_1", "timestamp": "2026-12-20T00:00:00+00:00", "session_type": "pack", "source_id": "week1", "accuracy_pct": 80.0, "items": []}
                        ],
                        "pack_status": {"week1": {"completed": True, "updated_at": "2026-12-20T00:00:00+00:00"}},
                    }
                ),
                encoding="utf-8",
            )
            voc.write_text(
                json.dumps({"version": 1, "sets": [{"id": "s1", "title": "Local"}], "words": [{"id": "w1", "word": "invoice", "srs": {"level": 2, "review_count": 3}}], "sessions": []}),
                encoding="utf-8",
            )

            httpd = create_server(
                host="127.0.0.1",
                port=0,
                plan_dir=parser.PLAN_DIR,
                error_log_path=err_log,
                history_path=hist,
                vocab_path=voc,
            )
            host, port = httpd.server_address[:2]
            base = f"http://{host}:{port}"
            import threading

            th = threading.Thread(target=httpd.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
            th.start()
            opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
            try:
                # 1. Export JSON backup -> 200, attachment, sanitized meta paths, valid checksums
                with opener.open(f"{base}/api/backup/export", timeout=5) as resp:
                    self.assertEqual(resp.status, 200)
                    self.assertIn("attachment", resp.headers.get("Content-Disposition", ""))
                    self.assertIn("no-store", resp.headers.get("Cache-Control", ""))
                    exported = json.loads(resp.read().decode("utf-8"))

                self.assertEqual(exported["bundle_version"], 1)
                self.assertNotIn("/home/", str(exported["error_log"]["meta"].get("source_csv", "")))
                self.assertNotIn("/home/", str(exported["error_log"]["meta"].get("source_stats", "")))
                self.assertEqual(exported["summary"]["sessions"], 1)
                self.assertEqual(exported["summary"]["vocab_words"], 1)

                # 2. Construct an incoming backup from "Windows machine" with an extra session + word
                win_bundle = json.loads(json.dumps(exported))
                win_bundle.pop("checksums", None)
                win_bundle["study_history"]["sessions"].append(
                    {"session_id": "ses_win_2", "timestamp": "2026-12-25T10:00:00+00:00", "session_type": "pack", "source_id": "week3", "accuracy_pct": 92.0, "items": []}
                )
                win_bundle["study_history"]["pack_status"]["week3"] = {
                    "completed": True,
                    "updated_at": "2026-12-25T10:00:00+00:00",
                }
                win_bundle["vocab_data"]["words"].append(
                    {"id": "w2", "word": "itinerary", "srs": {"level": 1, "review_count": 1}}
                )

                def _post(path: str, body: dict) -> tuple[int, dict]:
                    req = urllib.request.Request(
                        f"{base}{path}",
                        data=json.dumps(body).encode("utf-8"),
                        headers={"Content-Type": "application/json"},
                        method="POST",
                    )
                    try:
                        with opener.open(req, timeout=5) as r:
                            return r.status, json.loads(r.read().decode("utf-8"))
                    except urllib.error.HTTPError as e:
                        return e.code, json.loads(e.read().decode("utf-8"))

                # 3. Dry-run preview must NOT write files
                st_dry, dry_res = _post("/api/backup/import", {"backup": win_bundle, "mode": "merge", "dry_run": True})
                self.assertEqual(st_dry, 200)
                self.assertFalse(dry_res["applied"])
                self.assertEqual(dry_res["resulting"]["sessions"], 2)
                self.assertEqual(dry_res["resulting"]["vocab_words"], 2)
                self.assertEqual(len(analytics.load_history(hist)["sessions"]), 1)

                # 4. Apply merge -> combines both Linux + Windows sessions & words
                st_apply, apply_res = _post("/api/backup/import", {"backup": win_bundle, "mode": "merge", "dry_run": False})
                self.assertEqual(st_apply, 200)
                self.assertTrue(apply_res["applied"])
                self.assertEqual(len(analytics.load_history(hist)["sessions"]), 2)
                self.assertEqual(len(json.loads(voc.read_text(encoding="utf-8"))["words"]), 2)

                # 5. Tampered checksum & bad version rejected with 400
                bad_chk = json.loads(json.dumps(exported))
                bad_chk["checksums"]["study_history"] = "0" * 64
                st_chk, _ = _post("/api/backup/import", {"backup": bad_chk, "mode": "replace", "dry_run": False})
                self.assertEqual(st_chk, 400)

                # 6. Mid-import write failure triggers byte-for-byte rollback of earlier files
                hist_before = hist.read_bytes()
                err_before = err_log.read_bytes()
                call_count = 0
                real_write = runtime_paths.atomic_write_json

                def _fail_on_second(path: Path, data: object, **kw: object) -> None:
                    nonlocal call_count
                    call_count += 1
                    if call_count == 2:
                        raise OSError("Simulated disk failure")
                    real_write(path, data, **kw)  # type: ignore[arg-type]

                with mock.patch.object(runtime_paths, "atomic_write_json", side_effect=_fail_on_second):
                    with self.assertRaises(OSError):
                        backup.import_backup(
                            win_bundle,
                            history_path=hist,
                            error_log_path=err_log,
                            vocab_path=voc,
                            mode="replace",
                            dry_run=False,
                        )
                self.assertEqual(hist.read_bytes(), hist_before)
                self.assertEqual(err_log.read_bytes(), err_before)
            finally:
                httpd.shutdown()
                httpd.server_close()
                th.join(timeout=5.0)

    def test_backup_export_import_with_real_vocab_dict_schema(self) -> None:
        from toeic_web import vocab

        with tempfile.TemporaryDirectory(prefix="toeic_backup_vocab_dict_") as tmp:
            root = Path(tmp)
            hist = root / "study_history.json"
            err = root / "error_log.json"
            voc = root / "vocab_data.json"
            hist.write_text(json.dumps({"version": 1, "sessions": [], "pack_status": {}}), encoding="utf-8")
            err.write_text(json.dumps({"meta": {"version": 1}, "part_metrics": {}, "items": {}}), encoding="utf-8")

            added = vocab.quick_add_word(word="logistics", meaning="hậu cần", vocab_path=voc)["word"]
            vocab.submit_session(
                mode="quiz",
                results=[{"word_id": added["id"], "is_correct": True}],
                set_id=vocab.AUTO_PRACTICE_SET_ID,
                vocab_path=voc,
            )

            bundle, _ = backup.export_backup(history_path=hist, error_log_path=err, vocab_path=voc)
            self.assertIsInstance(bundle["vocab_data"]["sets"], dict)
            self.assertIsInstance(bundle["vocab_data"]["words"], dict)
            self.assertEqual(bundle["summary"]["vocab_words"], 1)

            # Dry-run & apply merge on real dict-schema bundle must succeed with checksum intact
            dry = backup.import_backup(
                bundle, history_path=hist, error_log_path=err, vocab_path=voc, mode="merge", dry_run=True
            )
            self.assertEqual(dry["resulting"]["vocab_words"], 1)
            applied = backup.import_backup(
                bundle, history_path=hist, error_log_path=err, vocab_path=voc, mode="merge", dry_run=False
            )
            self.assertTrue(applied["applied"])
            ov = vocab.get_overview(vocab_path=voc)
            self.assertEqual(ov["stats"]["total_words"], 1)

            # Reject malformed mixed schema (sets=dict, words=list)
            bad = json.loads(json.dumps(bundle))
            bad.pop("checksums", None)
            bad["vocab_data"]["words"] = []
            with self.assertRaises(ValueError):
                backup.import_backup(
                    bad, history_path=hist, error_log_path=err, vocab_path=voc, mode="merge", dry_run=True
                )


class TestDesktopLauncherAndWindowsAssets(unittest.TestCase):
    def test_desktop_app_background_server_bootstrap_and_shutdown(self) -> None:
        with tempfile.TemporaryDirectory(prefix="toeic_desk_") as tmp:
            data_dir = Path(tmp) / "data"
            srv, thread, url, resolved_data = desktop_app.start_background_server(
                host="127.0.0.1",
                port=0,
                plan_dir=parser.PLAN_DIR,
                data_dir=data_dir,
            )
            try:
                self.assertEqual(resolved_data, data_dir.resolve())
                self.assertTrue(desktop_app._is_health_ok(url))
                self.assertTrue((data_dir / "error_log.json").is_file())
            finally:
                desktop_app.stop_background_server(srv, thread)
            self.assertFalse(thread.is_alive())

    def test_windows_ico_and_packaging_files_valid(self) -> None:
        ico_path = _REPO_ROOT / "toeic_web" / "static" / "icon.ico"
        self.assertTrue(ico_path.is_file(), "Missing Windows icon.ico")
        raw = ico_path.read_bytes()
        reserved, ico_type, count = struct.unpack("<HHH", raw[:6])
        self.assertEqual(reserved, 0)
        self.assertEqual(ico_type, 1)
        self.assertGreaterEqual(count, 5)

        for rel in (
            "toeic_web/bundle_manifest.py",
            "packaging/windows/toeic_study.spec",
            "packaging/windows/toeic_study.iss",
            "packaging/windows/run_windows.bat",
            "packaging/windows/build_local_windows.ps1",
            "packaging/windows/generate_ico.py",
            ".github/workflows/build-windows.yml",
        ):
            self.assertTrue((_REPO_ROOT / rel).is_file(), f"Missing packaging asset: {rel}")

        spec_text = (_REPO_ROOT / "packaging/windows/toeic_study.spec").read_text(encoding="utf-8")
        self.assertIn("from toeic_web.bundle_manifest import collect_pyinstaller_datas", spec_text)
        self.assertNotIn("from packaging.bundle_manifest", spec_text)

        wf_text = (_REPO_ROOT / ".github/workflows/build-windows.yml").read_text(encoding="utf-8")
        self.assertIn("--smoke-test", wf_text)
        self.assertIn("--smoke-report", wf_text)

        ps1_text = (_REPO_ROOT / "packaging/windows/build_local_windows.ps1").read_text(encoding="utf-8")
        self.assertIn("--smoke-test", ps1_text)
        self.assertIn("--smoke-report", ps1_text)

    def test_bundle_manifest_covers_all_required_repo_assets(self) -> None:
        plan_dir = _REPO_ROOT / "toeic_plan"
        static_dir = _REPO_ROOT / "toeic_web" / "static"

        expected_json_packs = {p.name for p in (plan_dir / "packs").glob("*.json")}
        expected_md_sources = {p.name for p in (plan_dir / "sources").glob("*.md")}
        expected_pdf_sources = {p.name for p in (plan_dir / "sources").glob("*.pdf")}
        expected_root_md = {p.name for p in plan_dir.glob("*.md")}

        self.assertGreaterEqual(len(expected_json_packs), 55)
        self.assertFalse((static_dir / "part1_images").exists())
        self.assertFalse((plan_dir / "audio_players").exists())
        self.assertGreaterEqual(len(expected_pdf_sources), 1)

        for variant in ("full", "lite"):
            entries = bundle_manifest.collect_bundle_entries(_REPO_ROOT, variant=variant)
            by_dest: dict[str, set[str]] = {}
            for src, dest_posix in entries:
                self.assertTrue(src.is_file(), f"Missing manifest source: {src}")
                by_dest.setdefault(dest_posix, set()).add(src.name)

            self.assertEqual(by_dest.get("toeic_plan/packs", set()), expected_json_packs)
            self.assertNotIn("toeic_web/static/part1_images", by_dest)
            self.assertNotIn("toeic_plan/audio_players", by_dest)
            self.assertTrue(expected_root_md.issubset(by_dest.get("toeic_plan", set())))
            self.assertIn("error_log.json", by_dest.get("toeic_plan", set()))
            self.assertIn("vocab_data.json", by_dest.get("toeic_web", set()))
            self.assertIn("icon.ico", by_dest.get("toeic_web/static", set()))

            for excluded in bundle_manifest.EXCLUDED_PLAN_ROOT_FILES:
                self.assertNotIn(excluded, by_dest.get("toeic_plan", set()))

            bundled_sources = by_dest.get("toeic_plan/sources", set())
            self.assertTrue(expected_md_sources.issubset(bundled_sources))
            if variant == "full":
                self.assertTrue(expected_pdf_sources.issubset(bundled_sources))
            else:
                self.assertTrue(expected_pdf_sources.isdisjoint(bundled_sources))

        with self.assertRaises(ValueError):
            bundle_manifest.collect_bundle_entries(_REPO_ROOT, variant="invalid")

    def test_simulated_frozen_bundle_smoke_test_full_and_lite(self) -> None:
        expected_total_packs = len(parser.list_packs(parser.PLAN_DIR))
        expected_json_packs = len(list((parser.PLAN_DIR / "packs").glob("*.json")))
        expected_pdfs = len(list((parser.PLAN_DIR / "sources").glob("*.pdf")))

        for variant in ("lite", "full"):
            with tempfile.TemporaryDirectory(prefix=f"toeic_frozen_{variant}_") as tmp:
                root = Path(tmp)
                bundle_root = root / "_internal"
                exe_dir = root / "TOEICStudy"
                exe_dir.mkdir()
                (exe_dir / "portable.flag").write_text("", encoding="utf-8")
                fake_exe = exe_dir / "TOEICStudy.exe"
                report_path = root / f"smoke_{variant}.json"

                stats = bundle_manifest.materialize_bundle(_REPO_ROOT, bundle_root, variant=variant)
                self.assertGreater(stats["files"], 100)

                with (
                    mock.patch.object(sys, "frozen", True, create=True),
                    mock.patch.object(sys, "_MEIPASS", str(bundle_root), create=True),
                    mock.patch.object(sys, "executable", str(fake_exe)),
                    mock.patch.dict(os.environ, {"TOEIC_DATA_DIR": "", "TOEIC_BUNDLE_ROOT": ""}, clear=False),
                ):
                    report = desktop_app.run_smoke_test(report_path=report_path)

                self.assertTrue(report.get("ok"), f"Smoke test failed for {variant}: {report}")
                checks = report["checks"]
                self.assertEqual(checks["total_packs"], expected_total_packs)
                self.assertEqual(checks["json_packs"], expected_json_packs)
                self.assertTrue(str(checks.get("sample_listening_pack") or "").startswith("ets"))
                self.assertEqual(checks["source_pdf"], expected_pdfs if variant == "full" else 0)
                self.assertGreater(checks["vocab_total_words"], 0)
                self.assertGreater(checks["sr_total_items"], 0)

                written = json.loads(report_path.read_text(encoding="utf-8"))
                self.assertEqual(written, report)

    def test_runtime_paths_bundle_root_env_relocation(self) -> None:
        with tempfile.TemporaryDirectory(prefix="toeic_broot_") as tmp:
            fake_root = Path(tmp) / "relocated_bundle"
            static_dir = fake_root / "toeic_web" / "static"
            static_dir.mkdir(parents=True)
            (fake_root / "toeic_plan").mkdir(parents=True)

            with mock.patch.dict(os.environ, {"TOEIC_BUNDLE_ROOT": str(fake_root)}, clear=False):
                self.assertEqual(runtime_paths.get_bundle_root(), fake_root.resolve())
                self.assertEqual(runtime_paths.get_static_dir(), static_dir.resolve())

    def test_pywebview_enables_downloads_and_gracefully_falls_back(self) -> None:
        class FakeWebViewError(Exception):
            pass

        events: list[tuple[str, object]] = []
        fake_webview = types.ModuleType("webview")
        fake_errors = types.ModuleType("webview.errors")
        fake_errors.WebViewException = FakeWebViewError  # type: ignore[attr-defined]
        fake_webview.errors = fake_errors  # type: ignore[attr-defined]
        fake_webview.settings = {"ALLOW_DOWNLOADS": False}  # type: ignore[attr-defined]

        def _create_window(title: str, url: str, **kwargs: object) -> None:
            events.append(("allow_at_create", fake_webview.settings["ALLOW_DOWNLOADS"]))  # type: ignore[attr-defined]
            events.append(("text_select", kwargs.get("text_select")))

        def _start(**kwargs: object) -> None:
            events.append(("started", kwargs.get("gui")))

        fake_webview.create_window = _create_window  # type: ignore[attr-defined]
        fake_webview.start = _start  # type: ignore[attr-defined]

        with mock.patch.dict(sys.modules, {"webview": fake_webview, "webview.errors": fake_errors}):
            ok = desktop_app._launch_pywebview("http://127.0.0.1:12345")
            self.assertTrue(ok)
            self.assertEqual(events[0], ("allow_at_create", True))
            self.assertEqual(events[1], ("text_select", True))

            fake_webview.start = mock.Mock(side_effect=FakeWebViewError("WebView2 missing"))  # type: ignore[attr-defined]
            fallback = desktop_app._launch_pywebview("http://127.0.0.1:12345")
            self.assertFalse(fallback)


if __name__ == "__main__":
    unittest.main()
