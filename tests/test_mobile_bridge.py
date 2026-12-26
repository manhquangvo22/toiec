"""Tests for cross-platform mobile bridge (AndroidTTS / AndroidBridge) and mobile UI contract.

Pure Python 3.12 stdlib; runs real JS behavior checks with Node.js when available.
"""

from __future__ import annotations

import json
import shutil
import subprocess
import threading
import unittest
import urllib.request
from pathlib import Path

from toeic_web import bundle_manifest, parser
from toeic_web.server import create_server

_REPO_ROOT = Path(__file__).resolve().parent.parent
_STATIC_DIR = _REPO_ROOT / "toeic_web" / "static"


class TestMobileBridgeAndResponsiveContract(unittest.TestCase):
    def test_static_bridge_script_order_meta_and_bundle_inclusion(self) -> None:
        index_html = (_STATIC_DIR / "index.html").read_text(encoding="utf-8")
        style_css = (_STATIC_DIR / "style.css").read_text(encoding="utf-8")
        app_js = (_STATIC_DIR / "app.js").read_text(encoding="utf-8")
        vocab_js = (_STATIC_DIR / "vocab.js").read_text(encoding="utf-8")

        bridge_path = _STATIC_DIR / "platform_bridge.js"
        self.assertTrue(bridge_path.is_file(), "Missing platform_bridge.js")

        # platform_bridge.js must load BEFORE app.js and vocab.js
        idx_bridge = index_html.find('/static/platform_bridge.js')
        idx_app = index_html.find('/static/app.js')
        idx_vocab = index_html.find('/static/vocab.js')
        self.assertGreater(idx_bridge, 0)
        self.assertLess(idx_bridge, idx_app)
        self.assertLess(idx_app, idx_vocab)

        # Mobile safe-area viewport & theme-color meta tags
        self.assertIn("viewport-fit=cover", index_html)
        self.assertIn('name="theme-color"', index_html)

        # Safe-area & mobile drawer layout rules in CSS
        self.assertIn("env(safe-area-inset-top", style_css)
        self.assertIn("env(safe-area-inset-bottom", style_css)
        self.assertIn("100dvh", style_css)
        self.assertIn("touch-action: manipulation", style_css)

        # Integration hooks in app.js & vocab.js
        self.assertIn("TOEICBridge", app_js)
        self.assertIn("exportUrlAsFile", app_js)
        self.assertIn("handleBack", app_js)
        self.assertIn("TOEICBridge", vocab_js)
        self.assertIn("exportUrlAsFile", vocab_js)
        self.assertIn("handleBack", vocab_js)

        # Included in both Full and Lite bundle manifests
        for variant in ("full", "lite"):
            names = {
                src.name
                for src, dest in bundle_manifest.collect_bundle_entries(_REPO_ROOT, variant=variant)
                if dest == "toeic_web/static"
            }
            self.assertIn("platform_bridge.js", names)

    def test_server_serves_platform_bridge_js(self) -> None:
        httpd = create_server(host="127.0.0.1", port=0, plan_dir=parser.PLAN_DIR)
        host, port = httpd.server_address[:2]
        th = threading.Thread(target=httpd.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
        th.start()
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        try:
            with opener.open(f"http://{host}:{port}/static/platform_bridge.js", timeout=5) as resp:
                self.assertEqual(resp.status, 200)
                self.assertIn("javascript", resp.headers.get("Content-Type", ""))
                body = resp.read().decode("utf-8")
                self.assertIn("createPlatformBridge", body)
        finally:
            httpd.shutdown()
            httpd.server_close()
            th.join(timeout=5.0)

    def test_js_syntax_and_platform_bridge_runtime_behavior(self) -> None:
        node_bin = shutil.which("node")
        if not node_bin:
            self.skipTest("node binary not available in test environment")

        # 1. Syntax check every static JS file
        for js_name in ("platform_bridge.js", "app.js", "vocab.js"):
            proc = subprocess.run(
                [node_bin, "--check", str(_STATIC_DIR / js_name)],
                capture_output=True,
                text=True,
                timeout=15,
            )
            self.assertEqual(
                proc.returncode,
                0,
                f"JS syntax error in {js_name}:\n{proc.stderr}",
            )

        # 2. Functional unit test of AndroidTTS, Web Speech fallback, Native/Desktop export & handleBack
        js_harness = r"""
const assert = require("assert");
const { createPlatformBridge } = require(process.argv[1]);

(async () => {
  // --- Case A: Android WebView (AndroidTTS + AndroidBridge present, speechSynthesis ABSENT) ---
  const ttsCalls = [];
  const exportedFiles = [];
  const addedClasses = [];
  const androidWin = {
    document: { documentElement: { classList: { add: (c) => addedClasses.push(c) } } },
    AndroidTTS: {
      speak: (id, text, lang, rate, pitch, gender) => ttsCalls.push({ op: "speak", id, text, lang, rate, pitch, gender }),
      stop: () => ttsCalls.push({ op: "stop" }),
    },
    AndroidBridge: {
      exportTextFile: (filename, mime, content) => exportedFiles.push({ filename, mime, content }),
    },
    fetch: async (url) => ({
      ok: true,
      status: 200,
      headers: { get: (k) => (k.toLowerCase() === "content-disposition" ? 'attachment; filename="toeic-study-backup-20261225.json"' : "") },
      text: async () => '{"bundle_version":1}',
    }),
    TOEICApp: { handleBack: () => true },
  };

  const aBridge = createPlatformBridge(androidWin);
  assert.strictEqual(aBridge.isAndroidApp(), true);
  assert.strictEqual(aBridge.hasNativeTts(), true);
  assert.strictEqual(aBridge.hasWebSpeech(), false);
  assert.strictEqual(aBridge.hasSpeechSupport(), true);
  assert.strictEqual(aBridge.hasNativeFileExport(), true);
  assert.deepStrictEqual(addedClasses, ["is-android-app"]);

  let doneCount = 0;
  let errMsg = "";
  aBridge.speakUtterance({
    text: "Where is the meeting room?",
    lang: "en-GB",
    rate: 1.15,
    pitch: 0.92,
    gender: "male",
    onEnd: () => { doneCount += 1; },
    onError: (m) => { errMsg = m; },
  });
  assert.strictEqual(ttsCalls.length, 1);
  assert.strictEqual(ttsCalls[0].op, "speak");
  assert.strictEqual(ttsCalls[0].lang, "en-GB");
  assert.strictEqual(ttsCalls[0].gender, "male");
  const firstId = ttsCalls[0].id;
  assert.strictEqual(androidWin.__toeicAndroidTtsCallback(firstId, "done", ""), true);
  assert.strictEqual(doneCount, 1);
  // Duplicate callback must be ignored
  assert.strictEqual(androidWin.__toeicAndroidTtsCallback(firstId, "done", ""), false);
  assert.strictEqual(doneCount, 1);

  // Stopping must suppress stale callbacks from cancelled utterances
  let staleCalled = false;
  aBridge.speakUtterance({
    text: "Cancelled line",
    onEnd: () => { staleCalled = true; },
  });
  const cancelledId = ttsCalls[1].id;
  aBridge.stopSpeech();
  assert.strictEqual(ttsCalls[ttsCalls.length - 1].op, "stop");
  assert.strictEqual(androidWin.__toeicAndroidTtsCallback(cancelledId, "done", ""), false);
  assert.strictEqual(staleCalled, false);

  // Error callback propagates cleanly
  aBridge.speakUtterance({
    text: "Error line",
    onError: (m) => { errMsg = m; },
  });
  const errId = ttsCalls[ttsCalls.length - 1].id;
  assert.strictEqual(androidWin.__toeicAndroidTtsCallback(errId, "error", "tts_not_ready"), true);
  assert.strictEqual(errMsg, "tts_not_ready");

  // Native file export via AndroidBridge
  const expRes = await aBridge.exportUrlAsFile("/api/backup/export", "fallback.json", "application/json");
  assert.deepStrictEqual(expRes, { ok: true, native: true, filename: "toeic-study-backup-20261225.json" });
  assert.strictEqual(exportedFiles.length, 1);
  assert.strictEqual(exportedFiles[0].content, '{"bundle_version":1}');

  // Unsafe URLs must be rejected
  await assert.rejects(() => aBridge.exportUrlAsFile("https://evil.example/a", "x.json", "application/json"));
  await assert.rejects(() => aBridge.exportUrlAsFile("//evil.example/a", "x.json", "application/json"));

  // Content-Disposition sanitization
  assert.strictEqual(
    aBridge.parseContentDispositionFilename("attachment; filename*=UTF-8''backup%202026.json", "fb.json"),
    "backup 2026.json"
  );
  assert.strictEqual(
    aBridge.parseContentDispositionFilename('attachment; filename="../bad/name.json"', "fb.json"),
    ".._bad_name.json"
  );
  assert.strictEqual(aBridge.handleBack(), true);

  // --- Case B: Desktop Browser / Windows PyWebView (no Android globals) ---
  const spokenUtters = [];
  let cancelCalls = 0;
  let clickedHref = "";
  let removed = false;
  function FakeUtter(text) {
    this.text = text;
  }
  const desktopWin = {
    SpeechSynthesisUtterance: FakeUtter,
    speechSynthesis: {
      speak: (u) => spokenUtters.push(u),
      cancel: () => { cancelCalls += 1; },
    },
    document: {
      body: {
        appendChild: () => {},
      },
      createElement: () => ({
        href: "",
        download: "",
        click() { clickedHref = this.href; },
        remove() { removed = true; },
      }),
    },
  };
  const dBridge = createPlatformBridge(desktopWin);
  assert.strictEqual(dBridge.isAndroidApp(), false);
  assert.strictEqual(dBridge.hasNativeTts(), false);
  assert.strictEqual(dBridge.hasWebSpeech(), true);
  assert.strictEqual(dBridge.hasSpeechSupport(), true);
  assert.strictEqual(dBridge.hasNativeFileExport(), false);

  let webDone = 0;
  let webErr = 0;
  dBridge.speakUtterance({
    text: "Desktop voice test",
    lang: "en-US",
    rate: 0.85,
    volume: 0.7,
    onEnd: () => { webDone += 1; },
    onError: () => { webErr += 1; },
  });
  assert.strictEqual(spokenUtters.length, 1);
  assert.strictEqual(spokenUtters[0].rate, 0.85);
  assert.strictEqual(spokenUtters[0].volume, 0.7);
  spokenUtters[0].onerror({ error: "canceled" });
  assert.strictEqual(webErr, 0);
  spokenUtters[0].onend();
  assert.strictEqual(webDone, 1);

  dBridge.stopSpeech();
  assert.strictEqual(cancelCalls, 1);

  const dExp = await dBridge.exportUrlAsFile("/api/backup/export", "fallback.json", "application/json");
  assert.strictEqual(dExp.ok, true);
  assert.strictEqual(dExp.native, false);
  assert.strictEqual(clickedHref, "/api/backup/export");
  assert.strictEqual(removed, true);
  assert.strictEqual(dBridge.handleBack(), false);

  console.log(JSON.stringify({ ok: true, android_tts_calls: ttsCalls.length, desktop_utters: spokenUtters.length }));
})();
"""
        proc = subprocess.run(
            [node_bin, "-e", js_harness, str(_STATIC_DIR / "platform_bridge.js")],
            capture_output=True,
            text=True,
            timeout=15,
        )
        self.assertEqual(
            proc.returncode,
            0,
            f"platform_bridge.js runtime test failed:\nSTDOUT: {proc.stdout}\nSTDERR: {proc.stderr}",
        )
        parsed = json.loads(proc.stdout.strip())
        self.assertTrue(parsed.get("ok"))


if __name__ == "__main__":
    unittest.main()
