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
        self.assertIn('id="btn-topbar-sync"', index_html)
        self.assertIn('id="chk-sync-auto"', index_html)
        self.assertIn('id="app-sync-toast"', index_html)
        self.assertIn("triggerTopbarSync", app_js)
        self.assertIn("toeic:vocabSubmitted", app_js)
        self.assertIn("TOEICBridge", vocab_js)
        self.assertIn("exportUrlAsFile", vocab_js)
        self.assertIn("handleBack", vocab_js)
        self.assertIn("toeic:vocabSubmitted", vocab_js)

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

    def test_vocab_flashcard_auto_read_flip_read_and_123_space_shortcuts(self) -> None:
        node_bin = shutil.which("node")
        if not node_bin:
            self.skipTest("node binary not available in test environment")

        vocab_harness = r"""
const assert = require("assert");
const fs = require("fs");
const vm = require("vm");
const { createPlatformBridge } = require(process.argv[1]);
const vocabCode = fs.readFileSync(process.argv[2], "utf-8");

class FakeClassList {
  constructor() { this.set = new Set(); }
  add(...cs) { for (const c of cs) if (c) this.set.add(c); }
  remove(...cs) { for (const c of cs) this.set.delete(c); }
  contains(c) { return this.set.has(c); }
  toggle(c, force) {
    if (force === undefined) {
      if (this.set.has(c)) { this.set.delete(c); return false; }
      this.set.add(c); return true;
    }
    if (force) this.set.add(c); else this.set.delete(c);
    return Boolean(force);
  }
}

class FakeElement {
  constructor(tag) {
    this.tagName = String(tag || "DIV").toUpperCase();
    this.children = [];
    this.listeners = {};
    this.dataset = {};
    this.style = {};
    this.classList = new FakeClassList();
    this.hidden = false;
    this.value = "";
    this.textContent = "";
    this.disabled = false;
  }
  set className(v) {
    this._className = String(v || "");
    this.classList = new FakeClassList();
    for (const tok of this._className.split(/\s+/)) if (tok) this.classList.add(tok);
  }
  get className() { return Array.from(this.classList.set).join(" "); }
  appendChild(ch) { this.children.push(ch); return ch; }
  replaceChildren(...nodes) { this.children = [...nodes]; }
  setAttribute(k, v) { this[k] = v; }
  addEventListener(evt, fn) {
    (this.listeners[evt] = this.listeners[evt] || []).push(fn);
  }
  removeEventListener(evt, fn) {
    if (!this.listeners[evt]) return;
    this.listeners[evt] = this.listeners[evt].filter((f) => f !== fn);
  }
  click() {
    for (const fn of (this.listeners.click || [])) fn({ preventDefault() {}, stopPropagation() {}, target: this });
  }
  findFirst(pred) {
    if (pred(this)) return this;
    for (const ch of this.children) {
      if (ch && typeof ch.findFirst === "function") {
        const found = ch.findFirst(pred);
        if (found) return found;
      }
    }
    return null;
  }
}

const byId = new Map();
const arena = new FakeElement("div");
const modalBackdrop = new FakeElement("div");
modalBackdrop.hidden = true;
byId.set("vocab-arena", arena);
byId.set("vocab-modal-backdrop", modalBackdrop);

const spokenWords = [];
const submittedPayloads = [];
const winListeners = {};

const fakeDoc = {
  readyState: "complete",
  activeElement: null,
  documentElement: new FakeElement("html"),
  body: new FakeElement("body"),
  getElementById: (id) => {
    if (!byId.has(id)) byId.set(id, new FakeElement("div"));
    return byId.get(id);
  },
  createElement: (tag) => new FakeElement(tag),
  createTextNode: (t) => ({ nodeType: 3, textContent: String(t) }),
  addEventListener: () => {},
  querySelectorAll: () => [],
};

const fakeWin = {
  document: fakeDoc,
  Node: FakeElement,
  setTimeout,
  clearTimeout,
  setInterval,
  clearInterval,
  requestAnimationFrame: () => 0,
  cancelAnimationFrame: () => {},
  addEventListener: (evt, fn) => {
    (winListeners[evt] = winListeners[evt] || []).push(fn);
  },
  removeEventListener: (evt, fn) => {
    if (!winListeners[evt]) return;
    winListeners[evt] = winListeners[evt].filter((f) => f !== fn);
  },
  AndroidTTS: {
    speak: (_id, text) => spokenWords.push(text),
    stop: () => {},
  },
  fetch: async (url, opts) => {
    if (String(url).startsWith("/api/vocab/overview")) {
      return {
        ok: true,
        status: 200,
        json: async () => ({
          profile: { settings: { auto_play_audio: true, sound_effects: false, volume: 70, tts_rate: 1.0, accent: "en-US" } },
          stats: { total_sets: 1, total_words: 2, mastered_words: 0, unmastered_words: 2, due_words: 2, mastery_pct: 0, srs_levels: {} },
          sets: [{ id: "s1", title: "Demo", word_count: 2 }],
          sessions: [],
        }),
      };
    }
    if (String(url).startsWith("/api/vocab/session/start")) {
      return {
        ok: true,
        status: 200,
        json: async () => ({
          mode: "flashcard",
          cards: [
            { word_id: "w1", word: "itinerary", meaning: "lịch trình", pos: "n", phonetic: "/aɪˈtɪnəreri/", srs_level: 0 },
            { word_id: "w2", word: "reimburse", meaning: "hoàn tiền", pos: "v", phonetic: "/ˌriːɪmˈbɜːrs/", srs_level: 0 },
          ],
        }),
      };
    }
    if (String(url).startsWith("/api/vocab/session/submit")) {
      submittedPayloads.push(JSON.parse(opts.body));
      return { ok: true, status: 200, json: async () => ({ summary: { accuracy_pct: 50, correct: 1, total: 2, wrong_word_ids: ["w1"] } }) };
    }
    return { ok: true, status: 200, json: async () => ({}) };
  },
};

fakeWin.TOEICBridge = createPlatformBridge(fakeWin);

const ctx = vm.createContext({
  window: fakeWin,
  document: fakeDoc,
  Node: FakeElement,
  fetch: fakeWin.fetch,
  setTimeout,
  clearTimeout,
  setInterval,
  clearInterval,
  console,
  URLSearchParams,
  encodeURIComponent,
  decodeURIComponent,
});

vm.runInContext(vocabCode, ctx);

function fireKey(opts) {
  let prevented = false;
  const evt = Object.assign(
    {
      key: "",
      code: "",
      ctrlKey: false,
      altKey: false,
      metaKey: false,
      repeat: false,
      preventDefault() { prevented = true; },
    },
    opts
  );
  for (const fn of (winListeners.keydown || [])) fn(evt);
  return prevented;
}

(async () => {
  await fakeWin.TOEICVocab.launchPracticeSession("flashcard");

  // 1. Initial card display auto-speaks card 1
  assert.deepStrictEqual(spokenWords, ["itinerary"]);

  const cardEl = arena.findFirst((n) => n.classList && n.classList.contains("vfc-card"));
  assert.ok(cardEl, "Flashcard element must render");
  assert.strictEqual(cardEl.classList.contains("is-flipped"), false);

  // 2. Space flips front -> back AND speaks the word
  assert.strictEqual(fireKey({ code: "Space", key: " " }), true);
  assert.strictEqual(cardEl.classList.contains("is-flipped"), true);
  assert.deepStrictEqual(spokenWords, ["itinerary", "itinerary"]);

  // 3. Space flips back -> front AND speaks the word again
  assert.strictEqual(fireKey({ code: "Space", key: " " }), true);
  assert.strictEqual(cardEl.classList.contains("is-flipped"), false);
  assert.deepStrictEqual(spokenWords, ["itinerary", "itinerary", "itinerary"]);

  // 4. Clicking card also flips AND speaks
  cardEl.click();
  assert.strictEqual(cardEl.classList.contains("is-flipped"), true);
  assert.strictEqual(spokenWords.length, 4);

  // 5. Key '2' (and Numpad2) reads the word without changing card
  assert.strictEqual(fireKey({ key: "2", code: "Digit2" }), true);
  assert.strictEqual(fireKey({ key: "2", code: "Numpad2" }), true);
  assert.strictEqual(spokenWords.length, 6);

  // 6. Repeat keydown is ignored; typing inside <input> or open modal is ignored
  fireKey({ key: "1", code: "Digit1", repeat: true });
  assert.strictEqual(spokenWords.length, 6);

  const inputEl = arena.findFirst((n) => n.tagName === "INPUT");
  assert.ok(inputEl);
  fakeDoc.activeElement = inputEl;
  assert.strictEqual(fireKey({ key: "1", code: "Digit1" }), false);
  assert.strictEqual(fireKey({ code: "Space", key: " " }), false);
  fakeDoc.activeElement = null;

  modalBackdrop.hidden = false;
  assert.strictEqual(fireKey({ key: "3", code: "Digit3" }), false);
  modalBackdrop.hidden = true;

  // 7. Key '1' grades card 1 as NOT KNOWN (false), advances to card 2, and auto-speaks card 2
  assert.strictEqual(fireKey({ key: "1", code: "Digit1" }), true);
  assert.strictEqual(spokenWords[spokenWords.length - 1], "reimburse");

  // 8. Key '3' grades card 2 as KNOWN (true) and submits session results [w1:false, w2:true]
  assert.strictEqual(fireKey({ key: "3", code: "Digit3" }), true);
  await new Promise((r) => setTimeout(r, 20));

  assert.strictEqual(submittedPayloads.length, 1);
  const resById = Object.fromEntries(submittedPayloads[0].results.map((r) => [r.word_id, r.is_correct]));
  assert.deepStrictEqual(resById, { w1: false, w2: true });

  console.log(JSON.stringify({ ok: true, spoken_count: spokenWords.length, results: resById }));
})();
"""
        proc = subprocess.run(
            [
                node_bin,
                "-e",
                vocab_harness,
                str(_STATIC_DIR / "platform_bridge.js"),
                str(_STATIC_DIR / "vocab.js"),
            ],
            capture_output=True,
            text=True,
            timeout=15,
        )
        self.assertEqual(
            proc.returncode,
            0,
            f"vocab.js flashcard test failed:\nSTDOUT: {proc.stdout}\nSTDERR: {proc.stderr}",
        )
        parsed = json.loads(proc.stdout.strip())
        self.assertTrue(parsed.get("ok"))
        self.assertEqual(parsed.get("results"), {"w1": False, "w2": True})


if __name__ == "__main__":
    unittest.main()
