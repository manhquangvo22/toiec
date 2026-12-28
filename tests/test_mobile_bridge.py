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
        self.assertIn('id="vocab-selection-bar"', index_html)
        self.assertIn('id="btn-selection-translate"', index_html)
        self.assertIn('id="btn-selection-add"', index_html)
        self.assertIn(".vocab-selection-bar", style_css)
        self.assertIn("/api/vocab/translate", vocab_js)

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

    def test_vocab_highlight_two_option_bar_translate_and_quick_add(self) -> None:
        node_bin = shutil.which("node")
        if not node_bin:
            self.skipTest("node binary not available in test environment")

        harness = r"""
const assert = require("assert");
const fs = require("fs");
const vm = require("vm");
const { createPlatformBridge } = require(process.argv[1]);
const vocabCode = fs.readFileSync(process.argv[2], "utf8");

class FakeClassList {
  constructor() { this.set = new Set(); }
  add(...xs) { for (const x of xs) if (x) this.set.add(x); }
  remove(...xs) { for (const x of xs) this.set.delete(x); }
  toggle(x, force) {
    if (force === undefined) {
      if (this.set.has(x)) { this.set.delete(x); return false; }
      this.set.add(x); return true;
    }
    if (force) this.set.add(x); else this.set.delete(x);
    return Boolean(force);
  }
  contains(x) { return this.set.has(x); }
}

class FakeElement {
  constructor(tag, id = "") {
    this.nodeType = 1;
    this.tagName = String(tag || "div").toUpperCase();
    this.id = id;
    this.children = [];
    this.parentElement = null;
    this.listeners = {};
    this.style = {};
    this.dataset = {};
    this.classList = new FakeClassList();
    this.hidden = false;
    this.disabled = false;
    this.value = "";
    this.textContent = "";
    this.offsetWidth = 220;
    this.offsetHeight = 40;
  }
  set className(v) {
    this.classList = new FakeClassList();
    for (const tok of String(v || "").split(/\s+/)) if (tok) this.classList.add(tok);
  }
  get className() { return Array.from(this.classList.set).join(" "); }
  appendChild(ch) {
    if (ch && typeof ch === "object") ch.parentElement = this;
    this.children.push(ch);
    return ch;
  }
  replaceChildren(...nodes) {
    this.children = [];
    for (const n of nodes) this.appendChild(n);
  }
  setAttribute(k, v) { this[k] = v; }
  addEventListener(evt, fn) { (this.listeners[evt] = this.listeners[evt] || []).push(fn); }
  removeEventListener(evt, fn) {
    if (!this.listeners[evt]) return;
    this.listeners[evt] = this.listeners[evt].filter((f) => f !== fn);
  }
  contains(target) {
    let cur = target;
    while (cur) {
      if (cur === this) return true;
      cur = cur.parentElement;
    }
    return false;
  }
  closest(selector) {
    const parts = String(selector).split(",").map((s) => s.trim()).filter(Boolean);
    let cur = this;
    while (cur) {
      for (const p of parts) {
        if (p.startsWith("#") && cur.id === p.slice(1)) return cur;
        if (p.startsWith(".") && cur.classList && cur.classList.contains(p.slice(1))) return cur;
        if (p === "header.topbar" && cur.tagName === "HEADER" && cur.classList.contains("topbar")) return cur;
        if (/^[a-z]+$/i.test(p) && cur.tagName === p.toUpperCase()) return cur;
      }
      cur = cur.parentElement;
    }
    return null;
  }
  focus() {}
  click() {
    for (const fn of (this.listeners.click || [])) fn({ preventDefault() {}, stopPropagation() {}, target: this });
  }
  findAll(pred, out = []) {
    if (pred(this)) out.push(this);
    for (const ch of this.children) {
      if (ch && typeof ch.findAll === "function") ch.findAll(pred, out);
    }
    return out;
  }
  collectText() {
    let out = this.textContent || "";
    for (const ch of this.children) {
      if (!ch) continue;
      if (typeof ch.collectText === "function") out += " " + ch.collectText();
      else if (ch.textContent) out += " " + ch.textContent;
    }
    return out.replace(/\s+/g, " ").trim();
  }
}

const byId = new Map();
function getEl(id, tag = "div") {
  if (!byId.has(id)) byId.set(id, new FakeElement(tag, id));
  return byId.get(id);
}
const selectionBar = getEl("vocab-selection-bar", "div");
selectionBar.hidden = true;
const btnTranslate = getEl("btn-selection-translate", "button");
const btnAdd = getEl("btn-selection-add", "button");
selectionBar.appendChild(btnTranslate);
selectionBar.appendChild(btnAdd);
const popover = getEl("vocab-quick-add-popover", "div");
popover.hidden = true;
const modalBackdrop = getEl("vocab-modal-backdrop", "div");
modalBackdrop.hidden = true;
const arena = getEl("vocab-arena", "div");
arena.hidden = true;
const setDetail = getEl("vocab-set-detail", "div");
setDetail.hidden = true;

let currentSelection = null;
const translateCalls = [];
const quickAddCalls = [];
const dispatchedEvents = [];
const spoken = [];

const fakeDoc = {
  readyState: "complete",
  activeElement: null,
  documentElement: new FakeElement("html"),
  body: new FakeElement("body"),
  getElementById: (id) => getEl(id),
  createElement: (tag) => new FakeElement(tag),
  createTextNode: (t) => ({ nodeType: 3, textContent: String(t) }),
  addEventListener: () => {},
  querySelectorAll: () => [],
};

class FakeCustomEvent {
  constructor(type, init) {
    this.type = type;
    this.detail = init && init.detail;
  }
}

const fakeWin = {
  document: fakeDoc,
  Node: FakeElement,
  CustomEvent: FakeCustomEvent,
  innerWidth: 1200,
  innerHeight: 800,
  getSelection: () => currentSelection,
  dispatchEvent: (ev) => { dispatchedEvents.push(ev.type); return true; },
  setTimeout,
  clearTimeout,
  setInterval,
  clearInterval,
  requestAnimationFrame: () => 0,
  cancelAnimationFrame: () => {},
  addEventListener: () => {},
  removeEventListener: () => {},
  AndroidTTS: { speak: (_id, text) => spoken.push(text), stop: () => {} },
  fetch: async (url, opts) => {
    const u = String(url);
    if (u.startsWith("/api/vocab/overview")) {
      return {
        ok: true,
        status: 200,
        json: async () => ({
          profile: { settings: { auto_play_audio: true, sound_effects: false, volume: 70, tts_rate: 1.0, accent: "en-US" } },
          stats: { total_sets: 1, total_words: 1, mastered_words: 0, unmastered_words: 1, due_words: 1, mastery_pct: 0, srs_levels: {} },
          sets: [{ id: "auto_practice", title: "Từ mới khi làm bài", total_words: 1, mastered_count: 0, unmastered_count: 1, due_count: 1 }],
          sessions: [],
        }),
      };
    }
    if (u === "/api/vocab/translate") {
      const payload = JSON.parse(opts.body);
      translateCalls.push(payload);
      return {
        ok: true,
        status: 200,
        json: async () => ({
          text: payload.text,
          source_lang: "en",
          target_lang: "vi",
          translated: true,
          offline: false,
          cached: false,
          provider: "google_translate",
          source: "online",
          source_label: "Google Translate",
          translation: "tỉ mỉ, kỹ lưỡng",
          phonetic: "/məˈtɪk.jə.ləs/",
          pos: "adjective",
          example: "She is meticulous about details.",
          definitions: [{ pos: "adjective", meanings: ["tỉ mỉ", "kỹ lưỡng"] }],
          english_definitions: [{ pos: "adjective", definition: "Showing great attention to detail." }],
          found_in_deck: false,
          existing_word: null,
          suggestions: [],
          error: "",
        }),
      };
    }
    if (u === "/api/vocab/quick-add") {
      const payload = JSON.parse(opts.body);
      quickAddCalls.push(payload);
      return {
        ok: true,
        status: 201,
        json: async () => ({ status: "added", word: { id: "w_new", ...payload } }),
      };
    }
    return { ok: true, status: 200, json: async () => ({}) };
  },
};

fakeWin.TOEICBridge = createPlatformBridge(fakeWin);

const ctx = vm.createContext({
  window: fakeWin,
  document: fakeDoc,
  Node: FakeElement,
  CustomEvent: FakeCustomEvent,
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

function makeSelection(text, parentEl) {
  const txtNode = { nodeType: 3, textContent: parentEl.textContent || text, parentElement: parentEl };
  return {
    isCollapsed: false,
    rangeCount: 1,
    anchorNode: txtNode,
    focusNode: txtNode,
    toString: () => text,
    getRangeAt: () => ({
      getBoundingClientRect: () => ({ left: 200, top: 240, right: 310, bottom: 262, width: 110, height: 22 }),
    }),
  };
}

(async () => {
  await new Promise((r) => setTimeout(r, 20));

  // 1. Highlighting inside an <input> must NOT show the 2-option bar
  const inpNode = new FakeElement("input");
  currentSelection = makeSelection("meticulous", inpNode);
  fakeWin.TOEICVocab.handleSelectionChange();
  assert.strictEqual(selectionBar.hidden, true, "Selection inside <input> must be ignored");

  // 2. Highlighting inside arbitrary readable area (e.g. SR review paragraph) shows 2-option bar
  const srView = new FakeElement("section", "view-sr");
  const srPara = new FakeElement("p");
  srPara.textContent = "The inspector conducted a meticulous review of the warehouse.";
  srView.appendChild(srPara);
  currentSelection = makeSelection("meticulous", srPara);
  fakeWin.TOEICVocab.handleSelectionChange();
  assert.strictEqual(selectionBar.hidden, false, "2-option bar must appear on any readable highlight");

  // 3. Option 1: Click "Dịch" -> calls /api/vocab/translate and renders translation + IPA + "+ Thêm vào từ mới"
  btnTranslate.click();
  await new Promise((r) => setTimeout(r, 30));
  assert.strictEqual(selectionBar.hidden, true);
  assert.strictEqual(popover.hidden, false);
  assert.strictEqual(translateCalls.length, 1);
  assert.strictEqual(translateCalls[0].text, "meticulous");
  const popText = popover.collectText();
  assert.ok(popText.includes("tỉ mỉ, kỹ lưỡng"), "Translation must render in popover");
  assert.ok(popText.includes("/məˈtɪk.jə.ləs/"), "IPA must render in popover");

  // Speak button works
  const speakBtn = popover.findAll((n) => n.tagName === "BUTTON" && n.collectText().includes("Nghe"))[0];
  assert.ok(speakBtn, "Speak button must exist in translation popover");
  speakBtn.click();
  assert.deepStrictEqual(spoken, ["meticulous"]);

  // 4. Transition from translation popover -> "+ Thêm vào từ mới" (reuses prefetched translation, zero extra API call!)
  const toAddBtn = popover.findAll((n) => n.tagName === "BUTTON" && n.collectText().includes("Thêm vào từ mới"))[0];
  assert.ok(toAddBtn, "Add button must exist in translation popover");
  toAddBtn.click();
  await new Promise((r) => setTimeout(r, 20));
  assert.strictEqual(translateCalls.length, 1, "Must reuse prefetched translation without re-fetching");
  const inputs = popover.findAll((n) => n.tagName === "INPUT");
  assert.strictEqual(inputs[0].value, "meticulous");
  assert.strictEqual(inputs[1].value, "tỉ mỉ, kỹ lưỡng");
  assert.strictEqual(inputs[2].value, "/məˈtɪk.jə.ləs/");
  assert.strictEqual(inputs[3].value, "adjective");

  // 5. Save to vocabulary -> POST /api/vocab/quick-add + dispatch toeic:vocabSubmitted
  const saveBtn = popover.findAll((n) => n.tagName === "BUTTON" && n.collectText().includes("Lưu để học"))[0];
  assert.ok(saveBtn, "Save button must exist in quick-add form");
  saveBtn.click();
  await new Promise((r) => setTimeout(r, 30));
  assert.strictEqual(quickAddCalls.length, 1);
  assert.strictEqual(quickAddCalls[0].word, "meticulous");
  assert.strictEqual(quickAddCalls[0].meaning, "tỉ mỉ, kỹ lưỡng");
  assert.strictEqual(quickAddCalls[0].set_id, "auto_practice");
  assert.ok(dispatchedEvents.includes("toeic:vocabSubmitted"), "Must dispatch toeic:vocabSubmitted for sync");
  assert.strictEqual(popover.hidden, true);

  // 6. Option 2 directly: Highlight a fresh word -> click "+ Thêm từ mới" -> auto-translates & handleBack closes it
  currentSelection = makeSelection("follow-up", srPara);
  fakeWin.TOEICVocab.handleSelectionChange();
  assert.strictEqual(selectionBar.hidden, false);
  btnAdd.click();
  await new Promise((r) => setTimeout(r, 30));
  assert.strictEqual(popover.hidden, false);
  assert.strictEqual(translateCalls.length, 2);
  assert.strictEqual(translateCalls[1].text, "follow-up");
  assert.strictEqual(fakeWin.TOEICVocab.handleBack(), true, "handleBack must close popover");
  assert.strictEqual(popover.hidden, true);

  console.log(JSON.stringify({ ok: true, translateCalls: translateCalls.length, quickAddWord: quickAddCalls[0].word }));
})();
"""
        proc = subprocess.run(
            [
                node_bin,
                "-e",
                harness,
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
            f"vocab.js highlight translate/add test failed:\nSTDOUT: {proc.stdout}\nSTDERR: {proc.stderr}",
        )
        parsed = json.loads(proc.stdout.strip())
        self.assertTrue(parsed.get("ok"))
        self.assertEqual(parsed.get("translateCalls"), 2)
        self.assertEqual(parsed.get("quickAddWord"), "meticulous")

    def test_vocab_inline_edit_meaning_during_flashcard_and_quiz_sessions(self) -> None:
        node_bin = shutil.which("node")
        if not node_bin:
            self.skipTest("node binary not available in test environment")

        harness = r"""
const assert = require("assert");
const fs = require("fs");
const vm = require("vm");

const bridgeCode = fs.readFileSync(process.argv[1], "utf8");
const vocabCode = fs.readFileSync(process.argv[2], "utf8");

function makeClassList(el) {
  const set = new Set();
  return {
    add(...cls) { cls.forEach((c) => { if (c) set.add(c); }); el.className = Array.from(set).join(" "); },
    remove(...cls) { cls.forEach((c) => set.delete(c)); el.className = Array.from(set).join(" "); },
    toggle(c, force) {
      const next = force === undefined ? !set.has(c) : Boolean(force);
      if (next) set.add(c); else set.delete(c);
      el.className = Array.from(set).join(" ");
      return next;
    },
    contains(c) { return set.has(c); },
  };
}

class FakeElement {
  constructor(tag, id = "") {
    this.tagName = String(tag || "div").toUpperCase();
    this.id = id;
    this.children = [];
    this.parentNode = null;
    this.listeners = {};
    this.dataset = {};
    this.style = {};
    this.hidden = false;
    this.disabled = false;
    this.value = "";
    this.selected = false;
    this.focused = false;
    this.selectedAll = false;
    this._text = "";
    this.classList = makeClassList(this);
  }
  set className(val) {
    this._className = String(val || "");
    if (this.classList) {
      this._classTokens = new Set(this._className.split(/\s+/).filter(Boolean));
      this.classList.contains = (c) => this._classTokens.has(c);
      this.classList.add = (...cs) => { cs.forEach((x) => this._classTokens.add(x)); this._className = Array.from(this._classTokens).join(" "); };
      this.classList.remove = (...cs) => { cs.forEach((x) => this._classTokens.delete(x)); this._className = Array.from(this._classTokens).join(" "); };
      this.classList.toggle = (c, f) => {
        const next = f === undefined ? !this._classTokens.has(c) : Boolean(f);
        if (next) this._classTokens.add(c); else this._classTokens.delete(c);
        this._className = Array.from(this._classTokens).join(" ");
        return next;
      };
    }
  }
  get className() { return this._className || ""; }
  set textContent(v) { this._text = String(v ?? ""); this.children = []; }
  get textContent() {
    if (this.children.length === 0) return this._text;
    return this._text + this.children.map((c) => c.textContent).join("");
  }
  appendChild(child) {
    if (!child) return child;
    child.parentNode = this;
    this.children.push(child);
    if (this.tagName === "SELECT" && child.tagName === "OPTION" && (child.selected || !this.value)) {
      this.value = child.value;
    }
    return child;
  }
  replaceChildren(...nodes) {
    this.children = [];
    for (const n of nodes) this.appendChild(n);
  }
  removeChild(child) { this.children = this.children.filter((c) => c !== child); }
  get firstChild() { return this.children[0] || null; }
  addEventListener(type, fn) { (this.listeners[type] = this.listeners[type] || []).push(fn); }
  removeEventListener(type, fn) {
    if (this.listeners[type]) this.listeners[type] = this.listeners[type].filter((f) => f !== fn);
  }
  setAttribute(k, v) { this[k] = v; }
  focus() { this.focused = true; fakeDoc.activeElement = this; }
  select() { this.selectedAll = true; }
  click() {
    for (const fn of (this.listeners.click || [])) fn({ target: this, preventDefault() {}, stopPropagation() {} });
  }
  submit() {
    for (const fn of (this.listeners.submit || [])) fn({ target: this, preventDefault() {}, stopPropagation() {} });
  }
  findAll(pred, out = []) {
    if (pred(this)) out.push(this);
    for (const c of this.children) { if (c && c.findAll) c.findAll(pred, out); }
    return out;
  }
  findFirst(pred) {
    if (pred(this)) return this;
    for (const c of this.children) {
      if (c && c.findFirst) {
        const hit = c.findFirst(pred);
        if (hit) return hit;
      }
    }
    return null;
  }
}

const byId = {};
const arena = new FakeElement("div", "vocab-arena");
arena.hidden = true;
const modalBackdrop = new FakeElement("div", "vocab-modal-backdrop");
modalBackdrop.hidden = true;
const modalDialog = new FakeElement("div", "vocab-modal-dialog");
const toast = new FakeElement("div", "vocab-toast");
for (const node of [arena, modalBackdrop, modalDialog, toast]) byId[node.id] = node;

const winListeners = {};
const docListeners = {};
const fakeDoc = {
  readyState: "complete",
  activeElement: null,
  documentElement: new FakeElement("html"),
  body: new FakeElement("body"),
  getElementById(id) {
    if (!byId[id]) byId[id] = new FakeElement("div", id);
    return byId[id];
  },
  createElement(tag) { return new FakeElement(tag); },
  createTextNode(txt) { const n = new FakeElement("#text"); n._text = String(txt ?? ""); return n; },
  addEventListener(type, fn) { (docListeners[type] = docListeners[type] || []).push(fn); },
  querySelectorAll() { return []; },
};

const spokenWords = [];
const putCalls = [];
let activeMode = "flashcard";

const fakeWin = {
  location: { href: "http://127.0.0.1:8765/" },
  innerWidth: 1280,
  innerHeight: 800,
  navigator: { userAgent: "Mozilla/5.0" },
  document: fakeDoc,
  Node: FakeElement,
  requestAnimationFrame: () => 0,
  cancelAnimationFrame: () => {},
  CustomEvent: function CustomEvent(name, init) { this.type = name; this.detail = init && init.detail; },
  dispatchEvent() {},
  addEventListener(type, fn) { (winListeners[type] = winListeners[type] || []).push(fn); },
  removeEventListener(type, fn) { winListeners[type] = (winListeners[type] || []).filter((f) => f !== fn); },
  setTimeout,
  clearTimeout,
  setInterval,
  clearInterval,
  confirm: () => true,
  SpeechSynthesisUtterance: function (text) { this.text = text; this.lang = "en-US"; this.rate = 1; },
  speechSynthesis: {
    cancel() {},
    speak(u) { spokenWords.push(u.text); },
  },
  fetch: async (url, opts = {}) => {
    const u = String(url);
    if (u.startsWith("/api/vocab/overview")) {
      return {
        ok: true,
        status: 200,
        json: async () => ({
          sets: [{ id: "set1", title: "Core Set", emoji: "📘" }],
          stats: { total_words: 2, mastered_words: 0, due_words: 2 },
          sessions: [],
          profile: { streak_days: 1, settings: { auto_play_audio: true, auto_advance: false, question_timer_sec: 30, sound_effects: false } },
        }),
      };
    }
    if (u.startsWith("/api/vocab/session/start")) {
      if (activeMode === "flashcard") {
        return {
          ok: true,
          status: 200,
          json: async () => ({
            mode: "flashcard",
            set_id: "set1",
            set_title: "Core Set",
            total: 1,
            cards: [
              { word_id: "w1", set_id: "set1", word: "itinerary", meaning: "lịch trình", pos: "noun", phonetic: "/aɪˈtɪnəreri/", example: "Check the itinerary.", note: "hay gặp Part 7", srs_level: 0 },
            ],
          }),
        };
      }
      return {
        ok: true,
        status: 200,
        json: async () => ({
          mode: "quiz",
          set_id: "set1",
          set_title: "Core Set",
          total: 1,
          cards: [
            {
              word_id: "w2",
              set_id: "set1",
              word: "reimburse",
              meaning: "hoàn tiền",
              pos: "verb",
              phonetic: "/ˌriːɪmˈbɜːrs/",
              example: "We reimburse travel costs.",
              note: "",
              srs_level: 0,
              exercise_type: "quiz",
              quiz_direction: "en_to_vi",
              options: [
                { key: "1", text: "hoàn tiền", is_correct: true },
                { key: "2", text: "từ chối", is_correct: false },
                { key: "3", text: "gia hạn", is_correct: false },
                { key: "4", text: "thông báo", is_correct: false },
              ],
            },
          ],
        }),
      };
    }
    if (u.startsWith("/api/vocab/words/") && opts.method === "PUT") {
      const wid = decodeURIComponent(u.slice("/api/vocab/words/".length));
      const body = JSON.parse(opts.body);
      putCalls.push({ wid, body });
      return { ok: true, status: 200, json: async () => ({ word: Object.assign({ id: wid }, body) }) };
    }
    return { ok: true, status: 200, json: async () => ({}) };
  },
};

const bridgeSandbox = vm.createContext({ window: fakeWin, document: fakeDoc, navigator: fakeWin.navigator });
vm.runInContext(bridgeCode, bridgeSandbox);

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
  const evt = Object.assign({ key: "", code: "", ctrlKey: false, altKey: false, metaKey: false, repeat: false, preventDefault() { prevented = true; } }, opts);
  for (const fn of (winListeners.keydown || [])) fn(evt);
  return prevented;
}

(async () => {
  // === Part A: Flashcard inline meaning edit ===
  activeMode = "flashcard";
  await fakeWin.TOEICVocab.launchPracticeSession("flashcard");
  const cardEl = arena.findFirst((n) => n.classList.contains("vfc-card"));
  assert.ok(cardEl);
  // Flip card to back face
  cardEl.click();
  assert.strictEqual(cardEl.classList.contains("is-flipped"), true);
  const spokenBeforeEdit = spokenWords.length;

  const editBtnFc = arena.findFirst((n) => n.tagName === "BUTTON" && n.textContent.includes("Sửa nghĩa"));
  assert.ok(editBtnFc, "Flashcard header must show Sửa nghĩa button");
  editBtnFc.click();
  assert.strictEqual(modalBackdrop.hidden, false, "Edit modal must open");

  // Shortcuts blocked while edit modal is open
  assert.strictEqual(fireKey({ code: "Space", key: " " }), false);
  assert.strictEqual(fireKey({ key: "3", code: "Digit3" }), false);

  const inputs = modalDialog.findAll((n) => n.tagName === "INPUT");
  const meaningInp = inputs.find((i) => i.value === "lịch trình");
  assert.ok(meaningInp && meaningInp.focused, "Meaning input must be focused by default");
  meaningInp.value = "lịch trình chi tiết";

  const formEl = modalDialog.findFirst((n) => n.tagName === "FORM");
  assert.ok(formEl, "Word edit modal must submit via form");
  formEl.submit();
  await new Promise((r) => setTimeout(r, 30));

  assert.strictEqual(modalBackdrop.hidden, true);
  assert.strictEqual(putCalls.length, 1);
  assert.strictEqual(putCalls[0].wid, "w1");
  assert.strictEqual(putCalls[0].body.meaning, "lịch trình chi tiết");
  const updatedCardEl = arena.findFirst((n) => n.classList.contains("vfc-card"));
  assert.strictEqual(updatedCardEl.classList.contains("is-flipped"), true, "Flipped state must be preserved");
  assert.ok(updatedCardEl.textContent.includes("lịch trình chi tiết"), "Updated meaning must render immediately");
  assert.strictEqual(spokenWords.length, spokenBeforeEdit, "Saving edited meaning must not unexpectedly re-speak word");

  // === Part B: Quiz inline meaning edit updates option & feedback live ===
  activeMode = "quiz";
  await fakeWin.TOEICVocab.launchPracticeSession("quiz");
  const editBtnQuiz = arena.findFirst((n) => n.tagName === "BUTTON" && n.textContent.includes("Sửa nghĩa"));
  assert.ok(editBtnQuiz, "Quiz header must show Sửa nghĩa button");
  editBtnQuiz.click();
  assert.strictEqual(modalBackdrop.hidden, false);

  // Key '1' must be blocked while modal is open so user can type digits in modal safely
  assert.strictEqual(fireKey({ key: "1", code: "Digit1" }), false);

  const qInputs = modalDialog.findAll((n) => n.tagName === "INPUT");
  const qMeaningInp = qInputs.find((i) => i.value === "hoàn tiền");
  assert.ok(qMeaningInp && qMeaningInp.focused);
  qMeaningInp.value = "hoàn trả chi phí";
  modalDialog.findFirst((n) => n.tagName === "FORM").submit();
  await new Promise((r) => setTimeout(r, 30));

  assert.strictEqual(putCalls.length, 2);
  assert.strictEqual(putCalls[1].wid, "w2");
  const optBtns = arena.findAll((n) => n.classList.contains("vquiz-opt-btn"));
  assert.ok(optBtns[0].textContent.includes("hoàn trả chi phí"), "Correct quiz option must update immediately");

  // Answer option 1 and confirm feedback box displays new meaning
  optBtns[0].click();
  const fb = arena.findFirst((n) => n.classList.contains("vquiz-feedback"));
  assert.ok(fb && !fb.hidden && fb.textContent.includes("hoàn trả chi phí"));

  console.log(JSON.stringify({ ok: true, putCount: putCalls.length }));
})();
"""
        proc = subprocess.run(
            [
                node_bin,
                "-e",
                harness,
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
            f"vocab.js inline edit test failed:\nSTDOUT: {proc.stdout}\nSTDERR: {proc.stderr}",
        )
        parsed = json.loads(proc.stdout.strip())
        self.assertTrue(parsed.get("ok"))
        self.assertEqual(parsed.get("putCount"), 2)


if __name__ == "__main__":
    unittest.main()
