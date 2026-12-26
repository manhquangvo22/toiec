/* ==========================================================================
   TOEIC Study — Cross-Platform Native Bridge (Web / Windows PyWebView / Android APK)
   Pure vanilla JS, zero dependencies.
   - Routes TTS to window.AndroidTTS inside Android APK WebView (where
     window.speechSynthesis is unavailable), with seamless fallback to Web Speech API.
   - Routes file exports (Backup JSON, Vocab CSV) to window.AndroidBridge when
     running inside Android APK, and standard <a download> on Desktop / Browser.
   ========================================================================== */

(function initPlatformBridge(globalObj) {
  "use strict";

  function createPlatformBridge(win) {
    let uttSeq = 0;
    const pendingUtterances = new Map();

    function hasNativeTts() {
      return Boolean(
        win &&
          win.AndroidTTS &&
          typeof win.AndroidTTS.speak === "function" &&
          typeof win.AndroidTTS.stop === "function"
      );
    }

    function hasWebSpeech() {
      return Boolean(
        win &&
          "speechSynthesis" in win &&
          win.speechSynthesis &&
          typeof win.SpeechSynthesisUtterance === "function"
      );
    }

    function hasNativeFileExport() {
      return Boolean(
        win &&
          win.AndroidBridge &&
          typeof win.AndroidBridge.exportTextFile === "function"
      );
    }

    function isAndroidApp() {
      return hasNativeTts() || hasNativeFileExport();
    }

    function hasSpeechSupport() {
      return hasNativeTts() || hasWebSpeech();
    }

    function handleAndroidTtsCallback(utteranceId, eventType, detail) {
      const key = String(utteranceId || "");
      const entry = pendingUtterances.get(key);
      if (!entry) return false;
      const evt = String(eventType || "").toLowerCase();
      if (evt === "done" || evt === "complete" || evt === "end") {
        pendingUtterances.delete(key);
        if (typeof entry.onEnd === "function") entry.onEnd();
        return true;
      }
      if (evt === "error") {
        pendingUtterances.delete(key);
        if (typeof entry.onError === "function") {
          entry.onError(String(detail || "Android TTS error"));
        }
        return true;
      }
      return false;
    }

    function stopSpeech() {
      pendingUtterances.clear();
      if (hasNativeTts()) {
        try {
          win.AndroidTTS.stop();
        } catch {
          // Ignore native TTS stop failure
        }
      }
      if (win && "speechSynthesis" in win && win.speechSynthesis) {
        try {
          win.speechSynthesis.cancel();
        } catch {
          // Ignore browser speechSynthesis cancel error
        }
      }
    }

    function speakUtterance(options) {
      const opts = options || {};
      const text = String(opts.text || "").trim();
      const lang = String(opts.lang || "en-US");
      const rateNum = Number(opts.rate);
      const rate = Number.isFinite(rateNum) && rateNum > 0 ? rateNum : 1.0;
      const pitchNum = Number(opts.pitch);
      const pitch = Number.isFinite(pitchNum) && pitchNum > 0 ? pitchNum : 1.0;
      const gender = String(opts.gender || "");
      const volNum = Number(opts.volume);
      const volume = Number.isFinite(volNum)
        ? Math.max(0.05, Math.min(1.0, volNum))
        : 1.0;
      const onEnd = typeof opts.onEnd === "function" ? opts.onEnd : () => {};
      const onError = typeof opts.onError === "function" ? opts.onError : () => {};

      if (!text) {
        onEnd();
        return () => {};
      }

      if (hasNativeTts()) {
        const utteranceId = `toeic_utt_${++uttSeq}`;
        let cancelled = false;
        pendingUtterances.set(utteranceId, {
          onEnd: () => {
            if (!cancelled) onEnd();
          },
          onError: (msg) => {
            if (!cancelled) onError(msg);
          },
        });
        try {
          win.AndroidTTS.speak(utteranceId, text, lang, rate, pitch, gender);
        } catch (err) {
          pendingUtterances.delete(utteranceId);
          onError(err && err.message ? err.message : "Android TTS speak error");
          return () => {};
        }
        return () => {
          cancelled = true;
          pendingUtterances.delete(utteranceId);
          if (hasNativeTts()) {
            try {
              win.AndroidTTS.stop();
            } catch {
              // Ignore stop error
            }
          }
        };
      }

      if (!hasWebSpeech()) {
        onError("Speech synthesis unavailable");
        return () => {};
      }

      let cancelled = false;
      try {
        const utter = new win.SpeechSynthesisUtterance(text);
        utter.lang = lang;
        utter.rate = rate;
        utter.pitch = pitch;
        utter.volume = volume;
        if (opts.voice) {
          utter.voice = opts.voice;
        }
        utter.onend = () => {
          if (!cancelled) onEnd();
        };
        utter.onerror = (evt) => {
          if (cancelled) return;
          if (evt && (evt.error === "canceled" || evt.error === "interrupted")) return;
          onError(evt && evt.error ? String(evt.error) : "Web Speech error");
        };
        win.speechSynthesis.speak(utter);
      } catch (err) {
        onError(err && err.message ? err.message : "Web Speech speak error");
        return () => {};
      }

      return () => {
        cancelled = true;
        if (win && "speechSynthesis" in win && win.speechSynthesis) {
          try {
            win.speechSynthesis.cancel();
          } catch {
            // Ignore cancel error
          }
        }
      };
    }

    function sanitizeFilename(rawName, fallback) {
      const cleaned = String(rawName || "")
        .replace(/["'<>|:*?\\\r\n/]+/g, "_")
        .trim();
      return cleaned || String(fallback || "toeic-study-export.json");
    }

    function parseContentDispositionFilename(headerVal, fallback) {
      const raw = String(headerVal || "");
      if (!raw) return sanitizeFilename("", fallback);
      const utf8Match = /filename\*\s*=\s*UTF-8''([^;]+)/i.exec(raw);
      if (utf8Match && utf8Match[1]) {
        try {
          return sanitizeFilename(decodeURIComponent(utf8Match[1].trim()), fallback);
        } catch {
          return sanitizeFilename(utf8Match[1].trim(), fallback);
        }
      }
      const basicMatch = /filename\s*=\s*"?([^";]+)"?/i.exec(raw);
      if (basicMatch && basicMatch[1]) {
        return sanitizeFilename(basicMatch[1].trim(), fallback);
      }
      return sanitizeFilename("", fallback);
    }

    async function exportUrlAsFile(url, fallbackFilename, mimeType) {
      const safeUrl = String(url || "").trim();
      if (!safeUrl.startsWith("/") || safeUrl.startsWith("//")) {
        throw new Error("Invalid export URL");
      }
      const resolvedMime = String(mimeType || "application/octet-stream");
      const fallback = sanitizeFilename(fallbackFilename, "toeic-study-export.json");

      if (hasNativeFileExport()) {
        const fetchFn = win.fetch ? win.fetch.bind(win) : fetch;
        const resp = await fetchFn(safeUrl, { cache: "no-store" });
        if (!resp.ok) {
          throw new Error(`HTTP ${resp.status}`);
        }
        const disp =
          resp.headers && typeof resp.headers.get === "function"
            ? resp.headers.get("Content-Disposition")
            : "";
        const filename = parseContentDispositionFilename(disp, fallback);
        const content = await resp.text();
        win.AndroidBridge.exportTextFile(filename, resolvedMime, content);
        return { ok: true, native: true, filename };
      }

      if (win && win.document && win.document.body) {
        const link = win.document.createElement("a");
        link.href = safeUrl;
        link.download = "";
        win.document.body.appendChild(link);
        link.click();
        link.remove();
        return { ok: true, native: false, filename: fallback };
      }

      throw new Error("Document unavailable for file download");
    }

    function handleBack() {
      if (win && win.TOEICApp && typeof win.TOEICApp.handleBack === "function") {
        return Boolean(win.TOEICApp.handleBack());
      }
      return false;
    }

    if (win) {
      win.__toeicAndroidTtsCallback = handleAndroidTtsCallback;
      if (isAndroidApp() && win.document && win.document.documentElement) {
        win.document.documentElement.classList.add("is-android-app");
      }
    }

    return {
      isAndroidApp,
      hasNativeTts,
      hasWebSpeech,
      hasSpeechSupport,
      hasNativeFileExport,
      stopSpeech,
      speakUtterance,
      exportUrlAsFile,
      parseContentDispositionFilename,
      handleAndroidTtsCallback,
      handleBack,
    };
  }

  if (typeof module !== "undefined" && module.exports) {
    module.exports = { createPlatformBridge };
  }
  if (globalObj && typeof globalObj === "object") {
    globalObj.TOEICBridge = createPlatformBridge(globalObj);
  }
})(typeof window !== "undefined" ? window : globalThis);
