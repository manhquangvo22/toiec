"""Tests for Android APK packaging, asset staging, embedded Python boot, and security contracts.

Pure Python 3.12 stdlib (runs identically on Linux and Windows).
"""

from __future__ import annotations

import importlib.util
import json
import os
import struct
import tempfile
import unittest
import urllib.request
import zipfile
from pathlib import Path
from unittest import mock

from toeic_web import parser

_REPO_ROOT = Path(__file__).resolve().parent.parent
_ANDROID_ROOT = _REPO_ROOT / "packaging" / "android"


def _load_module_from_file(mod_name: str, file_path: Path):
    spec = importlib.util.spec_from_file_location(mod_name, file_path)
    if spec is None or spec.loader is None:
        raise ImportError(f"Cannot load {file_path}")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class TestAndroidPackagingAndBoot(unittest.TestCase):
    def test_android_project_files_and_security_contracts(self) -> None:
        required_files = (
            "packaging/android/settings.gradle.kts",
            "packaging/android/build.gradle.kts",
            "packaging/android/gradle.properties",
            "packaging/android/.gitignore",
            "packaging/android/stage_assets.py",
            "packaging/android/python/toeic_android_boot.py",
            "packaging/android/app/build.gradle.kts",
            "packaging/android/app/proguard-rules.pro",
            "packaging/android/app/src/main/AndroidManifest.xml",
            "packaging/android/app/src/main/res/xml/network_security_config.xml",
            "packaging/android/app/src/main/res/xml/file_paths.xml",
            "packaging/android/app/src/main/res/values/strings.xml",
            "packaging/android/app/src/main/res/values/styles.xml",
            "packaging/android/app/src/main/res/layout/activity_main.xml",
            "packaging/android/app/src/main/java/com/toeicstudy/app/ToeicApp.kt",
            "packaging/android/app/src/main/java/com/toeicstudy/app/LocalServerManager.kt",
            "packaging/android/app/src/main/java/com/toeicstudy/app/AndroidTtsBridge.kt",
            "packaging/android/app/src/main/java/com/toeicstudy/app/AndroidFileBridge.kt",
            "packaging/android/app/src/main/java/com/toeicstudy/app/MainActivity.kt",
            ".github/workflows/build-android.yml",
        )
        for rel in required_files:
            self.assertTrue((_REPO_ROOT / rel).is_file(), f"Missing Android packaging file: {rel}")

        root_gradle = (_ANDROID_ROOT / "build.gradle.kts").read_text(encoding="utf-8")
        self.assertIn('id("com.chaquo.python") version "17.2.0"', root_gradle)

        app_gradle = (_ANDROID_ROOT / "app/build.gradle.kts").read_text(encoding="utf-8")
        self.assertIn('version = "3.12"', app_gradle)
        self.assertIn("minSdk = 24", app_gradle)
        self.assertIn("compileSdk = 35", app_gradle)
        self.assertIn('noCompress += listOf("zip")', app_gradle)

        manifest = (_ANDROID_ROOT / "app/src/main/AndroidManifest.xml").read_text(encoding="utf-8")
        self.assertIn('android:usesCleartextTraffic="false"', manifest)
        self.assertIn('android:networkSecurityConfig="@xml/network_security_config"', manifest)
        self.assertIn("android.intent.action.TTS_SERVICE", manifest)
        self.assertIn("androidx.core.content.FileProvider", manifest)

        net_cfg = (_ANDROID_ROOT / "app/src/main/res/xml/network_security_config.xml").read_text(encoding="utf-8")
        self.assertIn('<base-config cleartextTrafficPermitted="false"', net_cfg)
        self.assertIn("127.0.0.1", net_cfg)
        self.assertIn("localhost", net_cfg)

        tts_kt = (_ANDROID_ROOT / "app/src/main/java/com/toeicstudy/app/AndroidTtsBridge.kt").read_text(encoding="utf-8")
        self.assertIn("fun speak(", tts_kt)
        self.assertIn("fun stop()", tts_kt)
        self.assertIn("__toeicAndroidTtsCallback", tts_kt)
        self.assertIn("JSONObject.quote", tts_kt)

        file_kt = (_ANDROID_ROOT / "app/src/main/java/com/toeicstudy/app/AndroidFileBridge.kt").read_text(encoding="utf-8")
        self.assertIn("fun exportTextFile(", file_kt)
        self.assertIn("fun restartApp()", file_kt)
        self.assertIn("FileProvider.getUriForFile", file_kt)

        mgr_kt = (_ANDROID_ROOT / "app/src/main/java/com/toeicstudy/app/LocalServerManager.kt").read_text(encoding="utf-8")
        self.assertIn("fun restartServer(", mgr_kt)
        self.assertIn("hasPendingOtaRestart(", mgr_kt)
        self.assertIn('"restart_server"', mgr_kt)

        main_kt = (_ANDROID_ROOT / "app/src/main/java/com/toeicstudy/app/MainActivity.kt").read_text(encoding="utf-8")
        self.assertIn('addJavascriptInterface(tts, "AndroidTTS")', main_kt)
        self.assertIn('addJavascriptInterface(AndroidFileBridge(this), "AndroidBridge")', main_kt)
        self.assertIn("fun restartLocalServerAndReload()", main_kt)
        self.assertIn("onShowFileChooser", main_kt)
        self.assertIn("TOEICBridge.handleBack()", main_kt)

        wf_text = (_REPO_ROOT / ".github/workflows/build-android.yml").read_text(encoding="utf-8")
        self.assertIn('python-version: "3.12"', wf_text)
        self.assertIn("packaging/android/stage_assets.py", wf_text)
        self.assertIn("-PtoeicBuildPython=", wf_text)
        self.assertIn("assets/toeic_bundle.zip", wf_text)
        for line in wf_text.splitlines():
            stripped = line.strip()
            if stripped.startswith("if:"):
                self.assertNotIn("secrets.", stripped, "GitHub Actions disallows secrets.* inside step if:")

    def test_stage_assets_and_boot_end_to_end_with_upgrade_persistence(self) -> None:
        stage_mod = _load_module_from_file("_test_stage_assets", _ANDROID_ROOT / "stage_assets.py")
        boot_mod = _load_module_from_file("_test_android_boot", _ANDROID_ROOT / "python" / "toeic_android_boot.py")

        expected_total_packs = len(parser.list_packs(parser.PLAN_DIR))
        expected_json_packs = len(list((parser.PLAN_DIR / "packs").glob("*.json")))
        expected_pdfs = len(list((parser.PLAN_DIR / "sources").glob("*.pdf")))

        for variant in ("lite", "full"):
            with tempfile.TemporaryDirectory(prefix=f"toeic_android_{variant}_") as tmp:
                tmp_root = Path(tmp)
                staged_android = tmp_root / "android_project"
                summary = stage_mod.stage_android_project(
                    repo_root=_REPO_ROOT,
                    android_root=staged_android,
                    variant=variant,
                )

                self.assertEqual(summary["variant"], variant)
                self.assertTrue(summary["fingerprint"].startswith(f"{variant}:"))
                self.assertGreater(summary["bundle_files"], 100)
                self.assertGreater(summary["python_files"], 10)
                self.assertEqual(summary["icons_written"], 10)

                # Verify all 5 densities of PNG launcher icons have valid PNG headers and exact dimensions
                res_dir = staged_android / "app" / "src" / "main" / "res"
                for density_dir, expected_px in stage_mod.ANDROID_ICON_DENSITIES:
                    for icon_name in ("ic_launcher.png", "ic_launcher_round.png"):
                        raw_png = (res_dir / density_dir / icon_name).read_bytes()
                        self.assertEqual(raw_png[:8], b"\x89PNG\r\n\x1a\n")
                        w, h = struct.unpack(">II", raw_png[16:24])
                        self.assertEqual((w, h), (expected_px, expected_px))

                # Verify staged Python runtime modules exist
                py_dir = staged_android / "app" / "src" / "main" / "python"
                self.assertTrue((py_dir / "toeic_android_boot.py").is_file())
                self.assertTrue((py_dir / "toeic_ota_loader.py").is_file())
                self.assertTrue((py_dir / "toeic_web" / "server.py").is_file())
                self.assertTrue((py_dir / "toeic_web" / "sr_engine.py").is_file())

                # Simulate Android filesDir/bundle extraction & idempotent skip
                bundle_zip = Path(summary["bundle_zip"])
                files_dir = tmp_root / "android_files_dir"
                bundle_dir = files_dir / "bundle"
                data_dir = files_dir / "data"

                extracted_first = boot_mod.extract_bundle_zip(bundle_zip, bundle_dir, summary["fingerprint"])
                self.assertTrue(extracted_first)
                extracted_second = boot_mod.extract_bundle_zip(bundle_zip, bundle_dir, summary["fingerprint"])
                self.assertFalse(extracted_second)

                # Boot embedded server against extracted Android bundle + filesDir/data
                with mock.patch.dict(os.environ, {}, clear=False):
                    url = boot_mod.start_server(str(bundle_dir), str(data_dir))
                    try:
                        self.assertTrue(url.startswith("http://127.0.0.1:"))
                        self.assertEqual(boot_mod.get_server_url(), url)
                        # Calling start_server again returns the same active URL
                        self.assertEqual(boot_mod.start_server(str(bundle_dir), str(data_dir)), url)

                        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))

                        def _get_json(path: str) -> dict:
                            with opener.open(f"{url}{path}", timeout=5) as resp:
                                self.assertEqual(resp.status, 200)
                                return json.loads(resp.read().decode("utf-8"))

                        self.assertTrue(_get_json("/api/health")["ok"])
                        with opener.open(f"{url}/static/platform_bridge.js", timeout=5) as resp:
                            self.assertEqual(resp.status, 200)
                            self.assertIn(b"AndroidTTS", resp.read())

                        packs = _get_json("/api/packs")["packs"]
                        self.assertEqual(len(packs), expected_total_packs)
                        json_packs = [p for p in packs if str(p.get("filename") or "").startswith("packs/")]
                        self.assertEqual(len(json_packs), expected_json_packs)

                        # Verify ETS Listening JSON pack loads from extracted Android bundle with zero AI TTS
                        ets_listening = _get_json("/api/packs/ets2023_t01_listening")
                        self.assertGreater(len(ets_listening.get("sections") or []), 0)
                        for sec in ets_listening["sections"]:
                            for q in sec.get("questions") or []:
                                aud = q.get("audio")
                                if isinstance(aud, dict):
                                    self.assertNotIn(aud.get("mode"), {"tts_segments", "mp3_sequence"})

                        sources = _get_json("/api/sources")["sources"]
                        pdf_count = sum(1 for s in sources if str(s.get("filename") or "").endswith(".pdf"))
                        self.assertEqual(pdf_count, expected_pdfs if variant == "full" else 0)

                        self.assertEqual(_get_json("/api/backup/export")["bundle_version"], 1)
                        self.assertGreater(_get_json("/api/vocab/overview")["stats"]["total_words"], 0)
                        self.assertGreater(_get_json("/api/sr/status")["summary"]["total_items"], 0)

                        # Persist custom user progress in filesDir/data
                        hist_path = data_dir / "study_history.json"
                        hist_obj = json.loads(hist_path.read_text(encoding="utf-8"))
                        hist_obj["pack_status"]["week1"] = {
                            "completed": True,
                            "updated_at": "2026-12-25T19:00:00+00:00",
                        }
                        hist_path.write_text(json.dumps(hist_obj), encoding="utf-8")
                    finally:
                        boot_mod.stop_server()

                self.assertEqual(boot_mod.get_server_url(), "")

                # Simulate APK upgrade with new bundle fingerprint -> user progress in filesDir/data survives!
                upgraded = boot_mod.extract_bundle_zip(bundle_zip, bundle_dir, summary["fingerprint"] + "_v2")
                self.assertTrue(upgraded)
                saved_after_upgrade = json.loads((data_dir / "study_history.json").read_text(encoding="utf-8"))
                self.assertTrue(saved_after_upgrade["pack_status"]["week1"]["completed"])

    def test_extract_bundle_zip_rejects_zip_slip(self) -> None:
        boot_mod = _load_module_from_file("_test_android_boot_sec", _ANDROID_ROOT / "python" / "toeic_android_boot.py")
        with tempfile.TemporaryDirectory(prefix="toeic_zipslip_") as tmp:
            root = Path(tmp)
            evil_zip = root / "evil.zip"
            with zipfile.ZipFile(evil_zip, "w") as zf:
                zf.writestr("../escaped.txt", "pwned")

            with self.assertRaises(ValueError):
                boot_mod.extract_bundle_zip(evil_zip, root / "bundle", "fp_evil")
            self.assertFalse((root / "escaped.txt").exists())

    def test_android_boot_restarts_and_activates_pending_full_ota_in_process(self) -> None:
        import shutil
        import subprocess
        import sys

        with tempfile.TemporaryDirectory(prefix="toeic_android_ota_restart_") as tmp:
            root = Path(tmp)
            bundle_dir = root / "bundle"
            data_dir = root / "data"
            (bundle_dir / "toeic_web").mkdir(parents=True)
            shutil.copytree(_REPO_ROOT / "toeic_web" / "static", bundle_dir / "toeic_web" / "static")
            (bundle_dir / "toeic_plan" / "packs").mkdir(parents=True)
            (bundle_dir / "toeic_plan" / "sources").mkdir(parents=True)
            shutil.copy2(_REPO_ROOT / "toeic_plan" / "error_log.json", bundle_dir / "toeic_plan" / "error_log.json")
            (bundle_dir / ".fingerprint").write_text("lite:android_restart_test\n", encoding="utf-8")
            data_dir.mkdir(parents=True)

            # Prepare a staged Full-OTA runtime override directory that marks translator.py
            ov_runtime = data_dir / "overrides" / "runtime"
            (ov_runtime / "toeic_web").mkdir(parents=True)
            for py_src in (_REPO_ROOT / "toeic_web").glob("*.py"):
                shutil.copy2(py_src, ov_runtime / "toeic_web" / py_src.name)
            shutil.copytree(_REPO_ROOT / "toeic_web" / "static", ov_runtime / "toeic_web" / "static")
            shutil.copytree(bundle_dir / "toeic_plan", ov_runtime / "toeic_plan")
            (ov_runtime / "toeic_web" / "translator.py").write_text(
                (_REPO_ROOT / "toeic_web" / "translator.py").read_text(encoding="utf-8")
                + '\nANDROID_OTA_RELOAD_MARKER = "RELOADED_OK"\n',
                encoding="utf-8",
            )

            script = (
                "import json, sys, urllib.request\n"
                "from pathlib import Path\n"
                f"sys.path.insert(0, {str(_REPO_ROOT)!r})\n"
                f"sys.path.insert(0, {str(_ANDROID_ROOT / 'python')!r})\n"
                "import toeic_android_boot as boot\n"
                f"bundle_dir = Path({str(bundle_dir)!r})\n"
                f"data_dir = Path({str(data_dir)!r})\n"
                "# First boot BEFORE ota_state marks pending_restart (temporarily hide override)\n"
                "ov = data_dir / 'overrides' / 'runtime'\n"
                "ov_hidden = data_dir / 'overrides' / '.runtime_hidden'\n"
                "ov.rename(ov_hidden)\n"
                "url1 = boot.start_server(str(bundle_dir), str(data_dir))\n"
                "import toeic_web.translator as tr1\n"
                "marker_before = getattr(tr1, 'ANDROID_OTA_RELOAD_MARKER', None)\n"
                "# Now stage Full-OTA with pending_restart=True while server is still alive\n"
                "ov_hidden.rename(ov)\n"
                "(data_dir / 'ota_state.json').write_text(json.dumps({\n"
                "    'version': 2,\n"
                "    'applied_sha': '1234567890abcdef1234567890abcdef12345678',\n"
                "    'base_bundle_fingerprint': 'lite:android_restart_test',\n"
                "    'pending_restart': True,\n"
                "    'runtime_active': False,\n"
                "}), encoding='utf-8')\n"
                "# Calling start_server again (simulating Back-exit + reopen) must detect pending_restart and reload\n"
                "url2 = boot.start_server(str(bundle_dir), str(data_dir))\n"
                "import toeic_web.translator as tr2\n"
                "marker_after_reopen = getattr(tr2, 'ANDROID_OTA_RELOAD_MARKER', None)\n"
                "# Explicit restart_server() (simulating 1-tap button) must also succeed cleanly\n"
                "url3 = boot.restart_server(str(bundle_dir), str(data_dir))\n"
                "opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))\n"
                "with opener.open(f'{url3}/api/health', timeout=5) as resp:\n"
                "    health_ok = json.loads(resp.read().decode('utf-8')).get('ok')\n"
                "boot.stop_server()\n"
                "st = json.loads((data_dir / 'ota_state.json').read_text(encoding='utf-8'))\n"
                "print(json.dumps({\n"
                "    'marker_before': marker_before,\n"
                "    'marker_after_reopen': marker_after_reopen,\n"
                "    'health_ok': health_ok,\n"
                "    'pending_restart_after': st.get('pending_restart'),\n"
                "    'runtime_active_after': st.get('runtime_active'),\n"
                "    'urls_distinct': len({url1, url2, url3}) >= 2,\n"
                "}))\n"
            )
            proc = subprocess.run(
                [sys.executable, "-c", script],
                capture_output=True,
                text=True,
                check=True,
                timeout=30,
            )
            res = json.loads(proc.stdout.strip().splitlines()[-1])
            self.assertIsNone(res["marker_before"])
            self.assertEqual(res["marker_after_reopen"], "RELOADED_OK")
            self.assertTrue(res["health_ok"])
            self.assertFalse(res["pending_restart_after"])
            self.assertTrue(res["runtime_active_after"])


if __name__ == "__main__":
    unittest.main()
