(() => {
  "use strict";

  const AUTO_PRACTICE_SET_ID = "auto_practice";
  const EMOJI_CHOICES = ["📚", "📖", "📝", "✏️", "📕", "⭐", "🎯", "💡", "🔥", "💎", "🎓", "🌟", "✨"];

  const MODE_LABELS = {
    flashcard: "Flashcard",
    quiz: "Trắc nghiệm",
    matching: "Nối từ với nghĩa",
    typing: "Gõ từ vựng",
    dictation: "Nghe viết",
    special: "Đặc biệt",
    srs: "Ôn tập SRS",
  };

  const SUBMODE_LABELS = {
    en_to_vi: "Từ → Nghĩa",
    context: "Ngữ cảnh",
    vi_to_en: "Nghĩa → Từ",
    mixed: "Hỗn hợp",
    meteor: "Bắn thiên thạch",
  };

  const els = {
    viewVocab: document.getElementById("view-vocab"),
    kpiStrip: document.getElementById("vocab-kpi-strip"),
    arena: document.getElementById("vocab-arena"),
    vtabPractice: document.getElementById("vtab-practice"),
    vtabMine: document.getElementById("vtab-mine"),
    vtabRoadmap: document.getElementById("vtab-roadmap"),
    vtabSrs: document.getElementById("vtab-srs"),
    vpanelPractice: document.getElementById("vpanel-practice"),
    vpanelMine: document.getElementById("vpanel-mine"),
    vpanelRoadmap: document.getElementById("vpanel-roadmap"),
    vpanelSrs: document.getElementById("vpanel-srs"),
    filterSet: document.getElementById("vocab-filter-set"),
    filterStatus: document.getElementById("vocab-filter-status"),
    filterOrder: document.getElementById("vocab-filter-order"),
    filterCount: document.getElementById("vocab-filter-count"),
    btnSettings: document.getElementById("btn-vocab-settings"),
    btnSoundToggle: document.getElementById("btn-vocab-sound-toggle"),
    readyPill: document.getElementById("vocab-ready-pill"),
    modeGrid: document.getElementById("vocab-mode-grid"),
    srsDueSummary: document.getElementById("vocab-srs-due-summary"),
    btnOpenSrs: document.getElementById("btn-vocab-open-srs"),
    btnStartSrs: document.getElementById("btn-vocab-start-srs"),
    historyList: document.getElementById("vocab-history-list"),
    btnNewSet: document.getElementById("btn-vocab-new-set"),
    btnNewWord: document.getElementById("btn-vocab-new-word"),
    btnOpenImport: document.getElementById("btn-vocab-open-import"),
    btnExportAll: document.getElementById("btn-vocab-export-all"),
    setsGrid: document.getElementById("vocab-sets-grid"),
    setDetail: document.getElementById("vocab-set-detail"),
    roadmapList: document.getElementById("vocab-roadmap-list"),
    srsOverviewRoot: document.getElementById("vocab-srs-overview-root"),
    modalBackdrop: document.getElementById("vocab-modal-backdrop"),
    modalDialog: document.getElementById("vocab-modal-dialog"),
    selectionBar: document.getElementById("vocab-selection-bar"),
    btnSelectionTranslate: document.getElementById("btn-selection-translate"),
    btnSelectionAdd: document.getElementById("btn-selection-add"),
    quickAddPopover: document.getElementById("vocab-quick-add-popover"),
    toast: document.getElementById("vocab-toast"),
    chkAutoAdd: document.getElementById("chk-auto-add-vocab"),
    quizVocabBanner: document.getElementById("quiz-vocab-banner"),
    quizBody: document.getElementById("quiz-body"),
    docContent: document.getElementById("doc-content"),
    sourceMdContent: document.getElementById("source-md-content"),
  };

  const state = {
    activeSubtab: "practice",
    loaded: false,
    loading: false,
    overview: null,
    roadmaps: null,
    selectedSetId: null,
    setDetailFilter: "all",
    setDetailQuery: "",
    setWords: [],
    srsFilterSet: "all",
    srsFilterLevel: "due",
    srsQuery: "",
    srsWords: [],
    arenaActive: false,
    session: null,
    audioCtx: null,
    toastTimer: null,
    pendingSelection: null,
    selectionTimerId: null,
    translateReqSeq: 0,
    lastTranslation: null,
    keyHandler: null,
    activeTimerId: null,
    autoAdvanceTimerId: null,
    meteorRafId: null,
    modalOnClose: null,
  };

  // ---------------------------------------------------------------------------
  // Safe DOM & API helpers (100% textContent — zero innerHTML)
  // ---------------------------------------------------------------------------

  function el(tag, attrs, ...children) {
    const node = document.createElement(tag);
    if (attrs && typeof attrs === "object") {
      for (const [key, val] of Object.entries(attrs)) {
        if (val === null || val === undefined || val === false) continue;
        if (key === "className") {
          node.className = String(val);
        } else if (key === "dataset" && typeof val === "object") {
          for (const [dKey, dVal] of Object.entries(val)) {
            if (dVal !== null && dVal !== undefined) node.dataset[dKey] = String(dVal);
          }
        } else if (key === "style" && typeof val === "object") {
          for (const [sKey, sVal] of Object.entries(val)) node.style[sKey] = String(sVal);
        } else if (key.startsWith("on") && typeof val === "function") {
          node.addEventListener(key.slice(2).toLowerCase(), val);
        } else if (key === "value" && ("value" in node)) {
          node.value = String(val);
        } else if (key === "checked" && ("checked" in node)) {
          node.checked = Boolean(val);
        } else if (val === true) {
          node.setAttribute(key, "");
        } else {
          node.setAttribute(key, String(val));
        }
      }
    }
    for (const child of children) {
      if (child === null || child === undefined || child === false) continue;
      if (Array.isArray(child)) {
        for (const item of child) {
          if (item === null || item === undefined || item === false) continue;
          node.appendChild(item instanceof Node ? item : document.createTextNode(String(item)));
        }
      } else {
        node.appendChild(child instanceof Node ? child : document.createTextNode(String(child)));
      }
    }
    return node;
  }

  function clearEl(node) {
    if (node) node.replaceChildren();
  }

  function setVisible(node, visible) {
    if (!node) return;
    node.hidden = !visible;
    node.classList.toggle("hidden", !visible);
  }

  const NON_MUTATING_VOCAB_POST_PATHS = new Set([
    "/api/vocab/session/start",
    "/api/vocab/translate",
  ]);

  async function apiJson(url, options) {
    const resp = await window.fetch(url, options);
    let data = null;
    try {
      data = await resp.json();
    } catch {
      data = null;
    }
    if (!resp.ok) {
      const msg = (data && (data.error || data.message)) || `HTTP ${resp.status}`;
      throw new Error(String(msg));
    }
    const method = String((options && options.method) || "GET").toUpperCase();
    const urlPath = String(url || "").split("?")[0];
    if (
      (method === "POST" || method === "PUT" || method === "PATCH" || method === "DELETE") &&
      urlPath.startsWith("/api/vocab/") &&
      !NON_MUTATING_VOCAB_POST_PATHS.has(urlPath) &&
      typeof window !== "undefined" &&
      typeof window.dispatchEvent === "function" &&
      typeof CustomEvent === "function"
    ) {
      window.dispatchEvent(
        new CustomEvent("toeic:vocabMutated", {
          detail: { method, url: urlPath },
        })
      );
    }
    return data;
  }

  function showToast(message, tone = "ok") {
    if (!els.toast) return;
    els.toast.textContent = message;
    els.toast.className = `vocab-toast vocab-toast-${tone}`;
    setVisible(els.toast, true);
    if (state.toastTimer) window.clearTimeout(state.toastTimer);
    state.toastTimer = window.setTimeout(() => {
      setVisible(els.toast, false);
    }, 3200);
  }

  function normalizeAnswer(str) {
    return String(str || "")
      .normalize("NFKC")
      .trim()
      .toLowerCase()
      .replace(/[\u2018\u2019]/g, "'")
      .replace(/[\u201c\u201d]/g, '"')
      .replace(/^[\s.,!?;:"'()\[\]]+|[\s.,!?;:"'()\[\]]+$/g, "")
      .replace(/\s+/g, " ");
  }

  function formatSec(totalSec) {
    const s = Math.max(0, Math.floor(Number(totalSec) || 0));
    const m = Math.floor(s / 60);
    const r = s % 60;
    return `${String(m).padStart(2, "0")}:${String(r).padStart(2, "0")}`;
  }

  function formatShortDate(iso) {
    if (!iso) return "—";
    try {
      const d = new Date(iso);
      if (Number.isNaN(d.getTime())) return iso;
      return d.toLocaleString("vi-VN", {
        day: "2-digit",
        month: "2-digit",
        hour: "2-digit",
        minute: "2-digit",
      });
    } catch {
      return iso;
    }
  }

  function getSettings() {
    return (
      (state.overview && state.overview.profile && state.overview.profile.settings) || {
        sound_effects: true,
        volume: 70,
        question_timer_sec: 30,
        auto_advance: true,
        auto_advance_sec: 3,
        quiz_direction: "en_to_vi",
        accent: "en-US",
        tts_rate: 1.0,
        auto_play_audio: true,
        srs_lv5_interval_days: 0,
        srs_mode_map: { "0": "quiz", "1": "quiz", "2": "typing", "3": "dictation", "4": "dictation" },
        auto_add_on_submit: true,
      }
    );
  }

  // ---------------------------------------------------------------------------
  // TTS (Web Speech API) & Subtle Feedback Tones (no coin sounds)
  // ---------------------------------------------------------------------------

  function speakText(text, rateOverride) {
    const clean = String(text || "").trim();
    if (!clean) return false;
    const bridge =
      typeof window !== "undefined" && window.TOEICBridge ? window.TOEICBridge : null;
    const settings = getSettings();
    const accent = settings.accent || "en-US";
    const rate = Number(rateOverride || settings.tts_rate || 1.0);
    const volume = Math.max(0.1, Math.min(1, Number(settings.volume ?? 70) / 100));

    if (bridge && bridge.hasSpeechSupport()) {
      try {
        bridge.stopSpeech();
        let voice = null;
        if (!bridge.hasNativeTts() && bridge.hasWebSpeech()) {
          const voices = window.speechSynthesis.getVoices() || [];
          const exact = voices.find((v) => v.lang && v.lang.toLowerCase() === accent.toLowerCase());
          const prefix = voices.find((v) => v.lang && v.lang.toLowerCase().startsWith("en"));
          voice = exact || prefix || null;
        }
        bridge.speakUtterance({
          text: clean,
          lang: accent,
          rate,
          volume,
          voice,
        });
        return true;
      } catch {
        return false;
      }
    }

    if (typeof window === "undefined" || !("speechSynthesis" in window) || !window.speechSynthesis) {
      return false;
    }
    try {
      window.speechSynthesis.cancel();
      const utter = new SpeechSynthesisUtterance(clean);
      utter.lang = accent;
      utter.rate = rate;
      utter.volume = volume;
      const voices = window.speechSynthesis.getVoices() || [];
      const exact = voices.find((v) => v.lang && v.lang.toLowerCase() === accent.toLowerCase());
      const prefix = voices.find((v) => v.lang && v.lang.toLowerCase().startsWith("en"));
      if (exact) utter.voice = exact;
      else if (prefix) utter.voice = prefix;
      window.speechSynthesis.speak(utter);
      return true;
    } catch {
      return false;
    }
  }

  function hasSpeechSupport() {
    if (
      typeof window !== "undefined" &&
      window.TOEICBridge &&
      typeof window.TOEICBridge.hasSpeechSupport === "function"
    ) {
      return window.TOEICBridge.hasSpeechSupport();
    }
    return typeof window !== "undefined" && "speechSynthesis" in window && Boolean(window.speechSynthesis);
  }

  function playTone(kind) {
    const settings = getSettings();
    if (!settings.sound_effects || Number(settings.volume || 0) <= 0) return;
    const AudioCtx = window.AudioContext || window.webkitAudioContext;
    if (!AudioCtx) return;
    try {
      if (!state.audioCtx) state.audioCtx = new AudioCtx();
      const ctx = state.audioCtx;
      if (ctx.state === "suspended") ctx.resume().catch(() => {});
      const osc = ctx.createOscillator();
      const gain = ctx.createGain();
      const vol = Math.max(0.02, Math.min(0.25, (Number(settings.volume || 70) / 100) * 0.2));
      osc.connect(gain);
      gain.connect(ctx.destination);
      const now = ctx.currentTime;
      if (kind === "correct") {
        osc.type = "sine";
        osc.frequency.setValueAtTime(523.25, now);
        osc.frequency.exponentialRampToValueAtTime(783.99, now + 0.12);
        gain.gain.setValueAtTime(vol, now);
        gain.gain.exponentialRampToValueAtTime(0.001, now + 0.18);
        osc.start(now);
        osc.stop(now + 0.19);
      } else {
        osc.type = "triangle";
        osc.frequency.setValueAtTime(240, now);
        osc.frequency.exponentialRampToValueAtTime(165, now + 0.16);
        gain.gain.setValueAtTime(vol, now);
        gain.gain.exponentialRampToValueAtTime(0.001, now + 0.2);
        osc.start(now);
        osc.stop(now + 0.21);
      }
    } catch {
      // Audio playback blocked by browser policy; ignore cleanly
    }
  }

  // ---------------------------------------------------------------------------
  // Modal Infrastructure
  // ---------------------------------------------------------------------------

  function openModal(contentNode, wide = false, onClose = null) {
    if (!els.modalBackdrop || !els.modalDialog) return;
    state.modalOnClose = typeof onClose === "function" ? onClose : null;
    clearEl(els.modalDialog);
    els.modalDialog.classList.toggle("vocab-modal-wide", Boolean(wide));
    els.modalDialog.appendChild(contentNode);
    setVisible(els.modalBackdrop, true);
  }

  function closeModal() {
    if (!els.modalBackdrop || !els.modalDialog) return;
    const onCloseCb = state.modalOnClose;
    state.modalOnClose = null;
    setVisible(els.modalBackdrop, false);
    clearEl(els.modalDialog);
    if (typeof onCloseCb === "function") {
      onCloseCb();
    }
  }

  // ---------------------------------------------------------------------------
  // Overview & Subtab Switching
  // ---------------------------------------------------------------------------

  async function refreshOverview(silent = false) {
    if (state.loading && silent) return;
    state.loading = true;
    try {
      const data = await apiJson("/api/vocab/overview");
      state.overview = data;
      state.loaded = true;
      syncAutoAddCheckbox();
      renderKpiStrip();
      renderPracticeHub();
      if (state.activeSubtab === "mine") {
        renderSetsGrid();
        if (state.selectedSetId) await loadSetDetail(state.selectedSetId);
      } else if (state.activeSubtab === "srs") {
        await loadSrsOverview();
      }
    } catch (err) {
      if (!silent) showToast(`Không tải được dữ liệu từ vựng: ${err.message}`, "err");
    } finally {
      state.loading = false;
    }
  }

  function syncAutoAddCheckbox() {
    if (!els.chkAutoAdd) return;
    const settings = getSettings();
    els.chkAutoAdd.checked = settings.auto_add_on_submit !== false;
  }

  function switchSubtab(name) {
    const valid = ["practice", "mine", "roadmap", "srs"];
    if (!valid.includes(name)) return;
    if (state.arenaActive) {
      stopArenaTimers();
      state.arenaActive = false;
      state.session = null;
      setVisible(els.arena, false);
    }
    state.activeSubtab = name;
    const map = {
      practice: [els.vtabPractice, els.vpanelPractice],
      mine: [els.vtabMine, els.vpanelMine],
      roadmap: [els.vtabRoadmap, els.vpanelRoadmap],
      srs: [els.vtabSrs, els.vpanelSrs],
    };
    for (const [k, [btn, panel]] of Object.entries(map)) {
      const active = k === name;
      if (btn) {
        btn.classList.toggle("active", active);
        btn.setAttribute("aria-selected", String(active));
      }
      setVisible(panel, active);
    }
    if (name === "mine") {
      renderSetsGrid();
    } else if (name === "roadmap") {
      loadRoadmaps();
    } else if (name === "srs") {
      loadSrsOverview();
    }
  }

  function renderKpiStrip() {
    if (!els.kpiStrip || !state.overview) return;
    clearEl(els.kpiStrip);
    const { stats, profile } = state.overview;
    const streak = Number(profile.streak_days || 0);
    const reviewedToday = Number((profile.daily_progress && profile.daily_progress.reviewed) || 0);
    const goal = Number(profile.daily_goal || 20);

    els.kpiStrip.appendChild(
      el("span", { className: "vocab-kpi-pill vocab-kpi-streak" }, `🔥 Chuỗi ${streak} ngày`)
    );
    els.kpiStrip.appendChild(
      el(
        "span",
        { className: "vocab-kpi-pill vocab-kpi-mastery" },
        `Đã thuộc ${stats.mastered_words}/${stats.total_words} (${stats.mastery_pct}%)`
      )
    );
    els.kpiStrip.appendChild(
      el(
        "span",
        { className: "vocab-kpi-pill vocab-kpi-goal" },
        `Hôm nay: ${reviewedToday}/${goal} lượt`
      )
    );
  }

  // ---------------------------------------------------------------------------
  // Sub-panel 1: Practice Hub (Filters, 6 Cards, SRS Banner, History)
  // ---------------------------------------------------------------------------

  function computeReadyCount() {
    if (!state.overview) return 0;
    const setId = (els.filterSet && els.filterSet.value) || "all";
    const status = (els.filterStatus && els.filterStatus.value) || "unmastered";
    if (setId === "all") {
      const st = state.overview.stats;
      if (status === "unmastered") return st.unmastered_words;
      if (status === "mastered") return st.mastered_words;
      if (status === "due") return st.due_words;
      return st.total_words;
    }
    const found = (state.overview.sets || []).find((s) => s.id === setId);
    if (!found) return 0;
    if (status === "unmastered") return found.unmastered_count;
    if (status === "mastered") return found.mastered_count;
    if (status === "due") return found.due_count;
    return found.total_words;
  }

  function updateReadyBadge() {
    const ready = computeReadyCount();
    if (els.readyPill) {
      els.readyPill.textContent = `${ready} từ sẵn sàng`;
      els.readyPill.classList.toggle("is-empty", ready === 0);
    }
    if (els.modeGrid) {
      for (const btn of els.modeGrid.querySelectorAll("button[data-vmode]")) {
        const mode = btn.dataset.vmode;
        const disabled = mode === "matching" ? ready < 2 : ready === 0;
        btn.disabled = disabled;
      }
    }
  }

  function renderPracticeHub() {
    if (!state.overview) return;
    const { sets, stats, sessions } = state.overview;
    const settings = getSettings();

    // Populate Set selector preserving current choice
    if (els.filterSet) {
      const prev = els.filterSet.value || "all";
      clearEl(els.filterSet);
      els.filterSet.appendChild(
        el("option", { value: "all" }, `Tất cả bộ từ (${stats.total_words} từ)`)
      );
      for (const s of sets) {
        els.filterSet.appendChild(
          el(
            "option",
            { value: s.id },
            `${s.emoji || "📚"} ${s.title} (${s.unmastered_count} chưa thuộc / ${s.total_words})`
          )
        );
      }
      if (prev === "all" || sets.some((s) => s.id === prev)) {
        els.filterSet.value = prev;
      }
    }

    if (els.btnSoundToggle) {
      const muted = !settings.sound_effects || Number(settings.volume || 0) === 0;
      els.btnSoundToggle.textContent = muted ? "🔇 Đang tắt âm" : `🔊 Âm lượng ${settings.volume}%`;
      els.btnSoundToggle.classList.toggle("is-muted", muted);
    }

    if (els.srsDueSummary) {
      els.srsDueSummary.textContent =
        stats.due_words > 0
          ? `Hiện có ${stats.due_words} từ đến hạn ôn tập theo chu kỳ SRS 6 cấp (Lv0→Lv5). Học ít, nhớ lâu!`
          : "Tuyệt vời! Bạn đã ôn hết các từ đến hạn hôm nay.";
    }
    if (els.btnStartSrs) {
      els.btnStartSrs.disabled = stats.due_words === 0;
      els.btnStartSrs.textContent =
        stats.due_words > 0 ? `▶ Bắt đầu ôn tập (${Math.min(20, stats.due_words)} từ)` : "Đã ôn xong hôm nay";
    }

    updateReadyBadge();
    renderHistoryList(sessions || []);
  }

  function renderHistoryList(sessions) {
    if (!els.historyList) return;
    clearEl(els.historyList);
    if (!sessions.length) {
      els.historyList.appendChild(
        el("div", { className: "vocab-empty-box" }, "Chưa có lịch sử luyện tập. Hãy chọn một dạng bài bên trên nhé!")
      );
      return;
    }
    const table = el(
      "table",
      { className: "vocab-table" },
      el(
        "thead",
        null,
        el(
          "tr",
          null,
          el("th", null, "Thời gian"),
          el("th", null, "Dạng bài"),
          el("th", null, "Bộ từ"),
          el("th", null, "Kết quả"),
          el("th", null, "Thời lượng"),
          el("th", null, "Hành động")
        )
      ),
      el(
        "tbody",
        null,
        sessions.slice(0, 15).map((s) => {
          const modeLabel =
            (MODE_LABELS[s.mode] || s.mode) +
            (s.submode && SUBMODE_LABELS[s.submode] ? ` · ${SUBMODE_LABELS[s.submode]}` : "");
          const hasWrong = Array.isArray(s.wrong_word_ids) && s.wrong_word_ids.length > 0;
          return el(
            "tr",
            null,
            el("td", null, formatShortDate(s.timestamp)),
            el("td", null, el("strong", null, modeLabel)),
            el("td", null, s.set_title || "Tất cả bộ từ"),
            el(
              "td",
              null,
              el(
                "span",
                { className: `badge ${s.accuracy_pct >= 80 ? "badge-ok" : "badge-warn"}` },
                `${s.correct_count}/${s.total} (${s.accuracy_pct}%)`
              )
            ),
            el("td", null, formatSec(s.duration_seconds)),
            el(
              "td",
              null,
              hasWrong
                ? el(
                    "button",
                    {
                      type: "button",
                      className: "btn btn-secondary btn-sm",
                      onClick: () => launchPracticeSession("flashcard", { word_ids: s.wrong_word_ids }),
                    },
                    `Ôn ${s.wrong_word_ids.length} từ sai`
                  )
                : el("span", { className: "badge badge-ok" }, "Chuẩn 100%")
            )
          );
        })
      )
    );
    els.historyList.appendChild(el("div", { className: "table-wrap" }, table));
  }

  // ---------------------------------------------------------------------------
  // Game Settings & Sub-mode Pickers (ZERO xu settings)
  // ---------------------------------------------------------------------------

  function openSettingsModal() {
    const s = getSettings();
    const draft = {
      sound_effects: Boolean(s.sound_effects),
      volume: Number(s.volume ?? 70),
      question_timer_sec: Number(s.question_timer_sec ?? 30),
      auto_advance: Boolean(s.auto_advance),
      auto_advance_sec: Number(s.auto_advance_sec ?? 3),
      accent: s.accent || "en-US",
      tts_rate: Number(s.tts_rate || 1.0),
      auto_play_audio: Boolean(s.auto_play_audio),
      auto_add_on_submit: s.auto_add_on_submit !== false,
    };

    const volLabel = el("span", null, `${draft.volume}%`);
    const delayLabel = el("span", null, `${draft.auto_advance_sec}s`);
    const chkSound = el("input", { type: "checkbox", checked: draft.sound_effects });
    const rngVol = el("input", {
      type: "range",
      min: "0",
      max: "100",
      step: "5",
      value: String(draft.volume),
      onInput: (e) => {
        draft.volume = Number(e.target.value);
        volLabel.textContent = `${draft.volume}%`;
      },
    });
    const selTimer = el(
      "select",
      { className: "select-input" },
      ...[
        [0, "Không giới hạn"],
        [15, "15 giây"],
        [30, "30 giây"],
        [45, "45 giây"],
        [60, "60 giây"],
      ].map(([v, label]) => el("option", { value: String(v), selected: draft.question_timer_sec === v }, label))
    );
    const chkAutoAdv = el("input", { type: "checkbox", checked: draft.auto_advance });
    const rngDelay = el("input", {
      type: "range",
      min: "1",
      max: "10",
      step: "1",
      value: String(draft.auto_advance_sec),
      onInput: (e) => {
        draft.auto_advance_sec = Number(e.target.value);
        delayLabel.textContent = `${draft.auto_advance_sec}s`;
      },
    });
    const selAccent = el(
      "select",
      { className: "select-input" },
      el("option", { value: "en-US", selected: draft.accent === "en-US" }, "Tiếng Anh — Mỹ (en-US)"),
      el("option", { value: "en-GB", selected: draft.accent === "en-GB" }, "Tiếng Anh — Anh (en-GB)")
    );
    const selRate = el(
      "select",
      { className: "select-input" },
      el("option", { value: "0.75", selected: draft.tts_rate === 0.75 }, "0.75x (Chậm rõ)"),
      el("option", { value: "1", selected: draft.tts_rate === 1 }, "1.0x (Chuẩn)"),
      el("option", { value: "1.25", selected: draft.tts_rate === 1.25 }, "1.25x (Nhanh)")
    );
    const chkAutoPlay = el("input", { type: "checkbox", checked: draft.auto_play_audio });
    const chkAutoSubmit = el("input", { type: "checkbox", checked: draft.auto_add_on_submit });

    const box = el(
      "div",
      { className: "vocab-modal-body" },
      el(
        "div",
        { className: "vocab-modal-header" },
        el("h3", null, "Cài đặt luyện từ vựng"),
        el("button", { type: "button", className: "btn btn-secondary btn-sm", onClick: closeModal }, "Đóng")
      ),
      el(
        "div",
        { className: "vocab-form-grid" },
        el("label", { className: "vocab-check-row" }, chkSound, el("span", null, "Âm thanh hiệu ứng đúng/sai")),
        el(
          "div",
          { className: "vocab-range-row" },
          el("span", null, "Âm lượng:"),
          rngVol,
          volLabel,
          el(
            "button",
            {
              type: "button",
              className: "btn btn-secondary btn-sm",
              onClick: () => speakText("wrap up", Number(selRate.value)),
            },
            "Thử phát âm"
          )
        ),
        el("label", { className: "vocab-field" }, el("span", null, "Thời gian mỗi câu hỏi"), selTimer),
        el("label", { className: "vocab-check-row" }, chkAutoAdv, el("span", null, "Tự động chuyển câu sau khi trả lời đúng")),
        el("div", { className: "vocab-range-row" }, el("span", null, "Thời gian chờ:"), rngDelay, delayLabel),
        el("label", { className: "vocab-field" }, el("span", null, "Giọng phát âm (TTS)"), selAccent),
        el("label", { className: "vocab-field" }, el("span", null, "Tốc độ phát âm"), selRate),
        el("label", { className: "vocab-check-row" }, chkAutoPlay, el("span", null, "Tự động đọc phát âm khi hiện từ mới")),
        el("label", { className: "vocab-check-row" }, chkAutoSubmit, el("span", null, "Tự động nạp từ mới từ câu sai khi nộp đề TOEIC"))
      ),
      el(
        "div",
        { className: "vocab-modal-footer" },
        el("button", { type: "button", className: "btn btn-secondary", onClick: closeModal }, "Hủy"),
        el(
          "button",
          {
            type: "button",
            className: "btn btn-primary",
            onClick: async () => {
              try {
                await apiJson("/api/vocab/settings", {
                  method: "PUT",
                  headers: { "Content-Type": "application/json" },
                  body: JSON.stringify({
                    sound_effects: chkSound.checked,
                    volume: draft.volume,
                    question_timer_sec: Number(selTimer.value),
                    auto_advance: chkAutoAdv.checked,
                    auto_advance_sec: draft.auto_advance_sec,
                    accent: selAccent.value,
                    tts_rate: Number(selRate.value),
                    auto_play_audio: chkAutoPlay.checked,
                    auto_add_on_submit: chkAutoSubmit.checked,
                  }),
                });
                closeModal();
                await refreshOverview();
                showToast("Đã lưu cài đặt luyện từ vựng.");
              } catch (err) {
                showToast(`Lỗi lưu cài đặt: ${err.message}`, "err");
              }
            },
          },
          "Lưu cài đặt"
        )
      )
    );
    openModal(box);
  }

  function openQuizSubmodePicker() {
    const choices = [
      { id: "en_to_vi", title: "Từ → Nghĩa", desc: "Xem từ tiếng Anh + phát âm, chọn nghĩa tiếng Việt đúng." },
      { id: "context", title: "Ngữ cảnh (Điền câu)", desc: "Điền đúng từ còn thiếu vào câu ví dụ thực tế." },
      { id: "vi_to_en", title: "Nghĩa → Từ", desc: "Xem nghĩa tiếng Việt, chọn đúng từ tiếng Anh tương ứng." },
    ];
    const box = el(
      "div",
      { className: "vocab-modal-body" },
      el(
        "div",
        { className: "vocab-modal-header" },
        el("h3", null, "Chọn chế độ Trắc nghiệm"),
        el("button", { type: "button", className: "btn btn-secondary btn-sm", onClick: closeModal }, "Đóng")
      ),
      el(
        "div",
        { className: "vocab-submode-list" },
        choices.map((c) =>
          el(
            "button",
            {
              type: "button",
              className: "vocab-submode-card",
              onClick: () => {
                closeModal();
                launchPracticeSession("quiz", { quiz_submode: c.id });
              },
            },
            el("strong", null, c.title),
            el("span", null, c.desc)
          )
        )
      )
    );
    openModal(box);
  }

  function openSpecialSubmodePicker() {
    const choices = [
      {
        id: "mixed",
        badge: "Mặc định",
        title: "Luyện tập Hỗn hợp",
        desc: "Trộn luân phiên Trắc nghiệm, Ngữ cảnh, Gõ từ vựng và Nghe viết trong một phiên.",
      },
      {
        id: "meteor",
        badge: "Arcade",
        title: "☄️ Bắn thiên thạch",
        desc: "5 tim · 3 tốc độ rơi · Gõ đúng từ tiếng Anh trước khi thiên thạch rơi chạm đất!",
      },
    ];
    const box = el(
      "div",
      { className: "vocab-modal-body" },
      el(
        "div",
        { className: "vocab-modal-header" },
        el("h3", null, "Chế độ Đặc biệt"),
        el("button", { type: "button", className: "btn btn-secondary btn-sm", onClick: closeModal }, "Đóng")
      ),
      el(
        "div",
        { className: "vocab-submode-list" },
        choices.map((c) =>
          el(
            "button",
            {
              type: "button",
              className: "vocab-submode-card",
              onClick: () => {
                closeModal();
                launchPracticeSession("special", { special_submode: c.id });
              },
            },
            el("div", { className: "vocab-submode-top" }, el("strong", null, c.title), el("span", { className: "badge badge-primary" }, c.badge)),
            el("span", null, c.desc)
          )
        )
      )
    );
    openModal(box);
  }

  // ---------------------------------------------------------------------------
  // Sub-panel 2: My Sets CRUD, Inline Word Table & Bulk Import/Export
  // ---------------------------------------------------------------------------

  function renderSetsGrid() {
    if (!els.setsGrid || !state.overview) return;
    clearEl(els.setsGrid);
    const sets = state.overview.sets || [];
    if (!sets.length) {
      els.setsGrid.appendChild(
        el("div", { className: "vocab-empty-box" }, "Chưa có bộ từ nào. Bấm '+ Tạo bộ từ' hoặc 'Nhập CSV / Nhanh' để bắt đầu.")
      );
      return;
    }

    for (const s of sets) {
      const isSelected = s.id === state.selectedSetId;
      const bar = el("div", { className: "vocab-progress-track" }, el("div", { className: "vocab-progress-fill", style: { width: `${s.mastery_pct}%` } }));
      const card = el(
        "div",
        { className: `vocab-set-card${isSelected ? " is-selected" : ""}` },
        el(
          "div",
          { className: "vocab-set-card-head" },
          el("span", { className: "vocab-set-emoji", "aria-hidden": "true" }, s.emoji || "📚"),
          el(
            "div",
            { className: "vocab-set-meta" },
            el("strong", null, s.title),
            el("span", { className: "vocab-set-sub" }, s.description || `${s.total_words} từ vựng`)
          ),
          el("span", { className: "badge badge-muted" }, `${s.total_words} từ`)
        ),
        el(
          "div",
          { className: "vocab-set-progress" },
          bar,
          el(
            "div",
            { className: "vocab-set-counts" },
            el("span", null, `${s.mastered_count}/${s.total_words} đã thuộc (${s.mastery_pct}%)`),
            s.unmastered_count > 0
              ? el("span", { className: "badge badge-warn" }, `${s.unmastered_count} chưa thuộc`)
              : el("span", { className: "badge badge-ok" }, "Đã thuộc hết")
          )
        ),
        el(
          "div",
          { className: "vocab-set-actions" },
          el(
            "button",
            {
              type: "button",
              className: "btn btn-primary btn-sm",
              disabled: s.total_words === 0,
              onClick: () => {
                if (els.filterSet) els.filterSet.value = s.id;
                if (els.filterStatus) els.filterStatus.value = s.unmastered_count > 0 ? "unmastered" : "all";
                switchSubtab("practice");
                updateReadyBadge();
              },
            },
            "▶ Học"
          ),
          el(
            "button",
            {
              type: "button",
              className: "btn btn-secondary btn-sm",
              onClick: () => loadSetDetail(s.id),
            },
            "Xem từ"
          ),
          el(
            "button",
            {
              type: "button",
              className: "btn btn-secondary btn-sm",
              onClick: () => openSetModal(s),
            },
            "Sửa"
          ),
          el(
            "a",
            {
              className: "btn btn-secondary btn-sm",
              href: `/api/vocab/export?format=csv&set_id=${encodeURIComponent(s.id)}`,
              download: "",
              onClick: (evt) => {
                if (
                  typeof window !== "undefined" &&
                  window.TOEICBridge &&
                  window.TOEICBridge.hasNativeFileExport()
                ) {
                  evt.preventDefault();
                  window.TOEICBridge.exportUrlAsFile(
                    `/api/vocab/export?format=csv&set_id=${encodeURIComponent(s.id)}`,
                    `toeic-vocab-${s.id}.csv`,
                    "text/csv"
                  ).catch((err) => showToast(`Lỗi xuất CSV: ${err.message}`, "err"));
                }
              },
            },
            "CSV"
          ),
          el(
            "button",
            {
              type: "button",
              className: "btn btn-secondary btn-sm vocab-btn-danger",
              onClick: () => confirmDeleteSet(s),
            },
            "Xóa"
          )
        )
      );
      els.setsGrid.appendChild(card);
    }
  }

  async function loadSetDetail(setId) {
    state.selectedSetId = setId;
    renderSetsGrid();
    if (!els.setDetail) return;
    setVisible(els.setDetail, true);
    clearEl(els.setDetail);
    els.setDetail.appendChild(el("div", { className: "vocab-empty-box" }, "Đang tải danh sách từ..."));

    try {
      const qs = new URLSearchParams({
        set_id: setId,
        status: state.setDetailFilter,
      });
      if (state.setDetailQuery.trim()) qs.set("q", state.setDetailQuery.trim());
      const data = await apiJson(`/api/vocab/words?${qs.toString()}`);
      state.setWords = data.words || [];
      renderSetDetailPanel();
      els.setDetail.scrollIntoView({ behavior: "smooth", block: "nearest" });
    } catch (err) {
      clearEl(els.setDetail);
      els.setDetail.appendChild(el("div", { className: "vocab-empty-box" }, `Lỗi tải bộ từ: ${err.message}`));
    }
  }

  function renderSetDetailPanel() {
    if (!els.setDetail || !state.overview || !state.selectedSetId) return;
    const setObj = (state.overview.sets || []).find((s) => s.id === state.selectedSetId);
    if (!setObj) {
      setVisible(els.setDetail, false);
      return;
    }
    clearEl(els.setDetail);

    const searchInput = el("input", {
      type: "search",
      className: "vocab-input vocab-search-inline",
      placeholder: "Tìm từ hoặc nghĩa trong bộ này...",
      value: state.setDetailQuery,
      onInput: (e) => {
        state.setDetailQuery = e.target.value;
        loadSetDetail(state.selectedSetId);
      },
    });

    const filterBtns = [
      ["all", `Tất cả (${setObj.total_words})`],
      ["unmastered", `Chưa thuộc (${setObj.unmastered_count})`],
      ["mastered", `Đã thuộc (${setObj.mastered_count})`],
    ].map(([val, label]) =>
      el(
        "button",
        {
          type: "button",
          className: `filter-btn${state.setDetailFilter === val ? " active" : ""}`,
          onClick: () => {
            state.setDetailFilter = val;
            loadSetDetail(state.selectedSetId);
          },
        },
        label
      )
    );

    const header = el(
      "div",
      { className: "vocab-detail-header" },
      el(
        "div",
        null,
        el("h3", null, `${setObj.emoji || "📚"} ${setObj.title}`),
        el("p", { className: "panel-subtitle" }, setObj.description || `${setObj.total_words} từ vựng`)
      ),
      el(
        "div",
        { className: "vocab-detail-actions" },
        el("button", { type: "button", className: "btn btn-primary btn-sm", onClick: () => openWordModal(null, setObj.id) }, "+ Thêm từ"),
        el("button", { type: "button", className: "btn btn-secondary btn-sm", onClick: () => openImportModal(setObj.id) }, "Nhập thêm vào bộ"),
        el(
          "button",
          {
            type: "button",
            className: "btn btn-secondary btn-sm",
            onClick: () => {
              state.selectedSetId = null;
              setVisible(els.setDetail, false);
              renderSetsGrid();
            },
          },
          "Đóng"
        )
      )
    );

    const toolbar = el(
      "div",
      { className: "vocab-detail-toolbar" },
      el("div", { className: "vocab-filter-pills" }, filterBtns),
      searchInput
    );

    els.setDetail.appendChild(header);
    els.setDetail.appendChild(toolbar);

    if (!state.setWords.length) {
      els.setDetail.appendChild(el("div", { className: "vocab-empty-box" }, "Không có từ nào khớp bộ lọc hiện tại."));
      return;
    }

    const tbody = el(
      "tbody",
      null,
      state.setWords.map((w, idx) => {
        const lvlSelect = el(
          "select",
          {
            className: "vocab-mini-select",
            "aria-label": `Cấp SRS của ${w.word}`,
            onChange: async (e) => {
              try {
                await apiJson(`/api/vocab/words/${encodeURIComponent(w.id)}`, {
                  method: "PUT",
                  headers: { "Content-Type": "application/json" },
                  body: JSON.stringify({ srs_level: Number(e.target.value) }),
                });
                await refreshOverview(true);
              } catch (err) {
                showToast(`Lỗi cập nhật cấp độ: ${err.message}`, "err");
              }
            },
          },
          ...[0, 1, 2, 3, 4, 5].map((lv) =>
            el("option", { value: String(lv), selected: Number(w.srs_level) === lv }, `Lv ${lv}`)
          )
        );

        const masteredToggle = el("input", {
          type: "checkbox",
          checked: Boolean(w.mastered),
          "aria-label": `Đánh dấu đã thuộc ${w.word}`,
          onChange: async (e) => {
            try {
              await apiJson(`/api/vocab/words/${encodeURIComponent(w.id)}`, {
                method: "PUT",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ mastered: e.target.checked }),
              });
              await refreshOverview(true);
            } catch (err) {
              showToast(`Lỗi cập nhật trạng thái: ${err.message}`, "err");
            }
          },
        });

        return el(
          "tr",
          null,
          el("td", null, String(idx + 1)),
          el(
            "td",
            null,
            el(
              "div",
              { className: "vocab-word-cell" },
              el(
                "button",
                {
                  type: "button",
                  className: "vocab-speak-btn",
                  title: "Nghe phát âm",
                  onClick: () => speakText(w.word),
                },
                "🔊"
              ),
              el(
                "div",
                null,
                el("strong", null, w.word),
                w.phonetic ? el("div", { className: "vocab-phonetic" }, w.phonetic) : null
              )
            )
          ),
          el("td", null, w.meaning),
          el("td", null, w.pos ? el("span", { className: "badge badge-muted" }, w.pos) : "—"),
          el("td", { className: "vocab-example-cell" }, w.example || "—"),
          el("td", null, lvlSelect),
          el("td", null, el("label", { className: "vocab-mastered-switch" }, masteredToggle, el("span", null, w.mastered ? "Thuộc" : "Chưa"))),
          el(
            "td",
            null,
            el(
              "div",
              { className: "vocab-row-actions" },
              el("button", { type: "button", className: "btn btn-secondary btn-sm", onClick: () => openWordModal(w, w.set_id) }, "Sửa"),
              el(
                "button",
                {
                  type: "button",
                  className: "btn btn-secondary btn-sm vocab-btn-danger",
                  onClick: async () => {
                    try {
                      await apiJson(`/api/vocab/words/${encodeURIComponent(w.id)}`, { method: "DELETE" });
                      showToast(`Đã xóa "${w.word}"`);
                      await refreshOverview(true);
                    } catch (err) {
                      showToast(`Lỗi xóa từ: ${err.message}`, "err");
                    }
                  },
                },
                "Xóa"
              )
            )
          )
        );
      })
    );

    const table = el(
      "table",
      { className: "vocab-table" },
      el(
        "thead",
        null,
        el(
          "tr",
          null,
          el("th", null, "#"),
          el("th", null, "Từ vựng"),
          el("th", null, "Nghĩa"),
          el("th", null, "Loại từ"),
          el("th", null, "Ví dụ"),
          el("th", null, "SRS"),
          el("th", null, "Thuộc"),
          el("th", null, "")
        )
      ),
      tbody
    );
    els.setDetail.appendChild(el("div", { className: "table-wrap" }, table));
  }

  function openSetModal(existingSet) {
    let selectedEmoji = (existingSet && existingSet.emoji) || "📚";
    const inpTitle = el("input", {
      type: "text",
      className: "vocab-input",
      placeholder: "VD: Bộ 23 — TOEIC Part 5",
      value: (existingSet && existingSet.title) || "",
    });
    const inpDesc = el("input", {
      type: "text",
      className: "vocab-input",
      placeholder: "Mô tả ngắn (không bắt buộc)",
      value: (existingSet && existingSet.description) || "",
    });
    const emojiRow = el("div", { className: "vocab-emoji-picker" });
    const renderEmojis = () => {
      clearEl(emojiRow);
      for (const em of EMOJI_CHOICES) {
        emojiRow.appendChild(
          el(
            "button",
            {
              type: "button",
              className: `vocab-emoji-btn${em === selectedEmoji ? " active" : ""}`,
              onClick: () => {
                selectedEmoji = em;
                renderEmojis();
              },
            },
            em
          )
        );
      }
    };
    renderEmojis();

    const box = el(
      "div",
      { className: "vocab-modal-body" },
      el(
        "div",
        { className: "vocab-modal-header" },
        el("h3", null, existingSet ? "Chỉnh sửa bộ từ" : "Tạo bộ từ mới"),
        el("button", { type: "button", className: "btn btn-secondary btn-sm", onClick: closeModal }, "Đóng")
      ),
      el(
        "div",
        { className: "vocab-form-grid" },
        el("label", { className: "vocab-field" }, el("span", null, "Tên bộ từ *"), inpTitle),
        el("label", { className: "vocab-field" }, el("span", null, "Mô tả"), inpDesc),
        el("div", { className: "vocab-field" }, el("span", null, "Biểu tượng"), emojiRow)
      ),
      el(
        "div",
        { className: "vocab-modal-footer" },
        el("button", { type: "button", className: "btn btn-secondary", onClick: closeModal }, "Hủy"),
        el(
          "button",
          {
            type: "button",
            className: "btn btn-primary",
            onClick: async () => {
              const title = inpTitle.value.trim();
              if (!title) {
                showToast("Vui lòng nhập tên bộ từ.", "err");
                return;
              }
              try {
                if (existingSet) {
                  await apiJson(`/api/vocab/sets/${encodeURIComponent(existingSet.id)}`, {
                    method: "PUT",
                    headers: { "Content-Type": "application/json" },
                    body: JSON.stringify({ title, description: inpDesc.value.trim(), emoji: selectedEmoji }),
                  });
                  showToast("Đã cập nhật bộ từ.");
                } else {
                  await apiJson("/api/vocab/sets", {
                    method: "POST",
                    headers: { "Content-Type": "application/json" },
                    body: JSON.stringify({ title, description: inpDesc.value.trim(), emoji: selectedEmoji }),
                  });
                  showToast(`Đã tạo bộ từ "${title}".`);
                }
                closeModal();
                await refreshOverview();
              } catch (err) {
                showToast(`Lỗi lưu bộ từ: ${err.message}`, "err");
              }
            },
          },
          existingSet ? "Lưu thay đổi" : "Tạo bộ từ"
        )
      )
    );
    openModal(box);
    inpTitle.focus();
  }

  function confirmDeleteSet(setObj) {
    const box = el(
      "div",
      { className: "vocab-modal-body" },
      el("h3", null, `Xóa bộ "${setObj.title}"?`),
      el("p", null, `Hành động này sẽ xóa vĩnh viễn bộ từ này cùng toàn bộ ${setObj.total_words} từ bên trong.`),
      el(
        "div",
        { className: "vocab-modal-footer" },
        el("button", { type: "button", className: "btn btn-secondary", onClick: closeModal }, "Hủy"),
        el(
          "button",
          {
            type: "button",
            className: "btn btn-primary vocab-btn-danger-fill",
            onClick: async () => {
              try {
                await apiJson(`/api/vocab/sets/${encodeURIComponent(setObj.id)}`, { method: "DELETE" });
                if (state.selectedSetId === setObj.id) {
                  state.selectedSetId = null;
                  setVisible(els.setDetail, false);
                }
                closeModal();
                await refreshOverview();
                showToast(`Đã xóa bộ "${setObj.title}".`);
              } catch (err) {
                showToast(`Lỗi xóa bộ từ: ${err.message}`, "err");
              }
            },
          },
          "Xóa vĩnh viễn"
        )
      )
    );
    openModal(box);
  }

  function openWordModal(existingWord, defaultSetId, options = {}) {
    const sets = (state.overview && state.overview.sets) || [];
    const wordId = existingWord ? existingWord.id || existingWord.word_id : null;
    const isEdit = Boolean(wordId);
    const targetSetId = (existingWord && existingWord.set_id) || defaultSetId;
    const selSet = el(
      "select",
      { className: "select-input" },
      sets.map((s) =>
        el(
          "option",
          { value: s.id, selected: s.id === targetSetId },
          `${s.emoji || "📚"} ${s.title}`
        )
      )
    );
    if (!sets.length) {
      selSet.appendChild(el("option", { value: AUTO_PRACTICE_SET_ID }, "✨ Từ mới khi làm bài"));
    }

    const inpWord = el("input", { type: "text", className: "vocab-input", placeholder: "VD: wrap up", value: (existingWord && existingWord.word) || "" });
    const inpPhon = el("input", { type: "text", className: "vocab-input", placeholder: "/ræp ʌp/", value: (existingWord && existingWord.phonetic) || "" });
    const inpMeaning = el("input", { type: "text", className: "vocab-input", placeholder: "hoàn thành, kết thúc", value: (existingWord && existingWord.meaning) || "" });
    const inpPos = el("input", { type: "text", className: "vocab-input", placeholder: "noun / verb / adjective / phrasal verb...", value: (existingWord && existingWord.pos) || "" });
    const inpExample = el("textarea", { className: "vocab-textarea", rows: "2", placeholder: "Câu ví dụ tiếng Anh..." }, (existingWord && existingWord.example) || "");
    const inpNote = el("input", { type: "text", className: "vocab-input", placeholder: "Ghi chú / bẫy TOEIC...", value: (existingWord && existingWord.note) || "" });

    let savedSuccessfully = false;
    let saving = false;
    const btnSave = el(
      "button",
      { type: "submit", className: "btn btn-primary" },
      isEdit ? "Lưu thay đổi" : "Thêm từ"
    );

    const handleSave = async (evt) => {
      if (evt && typeof evt.preventDefault === "function") evt.preventDefault();
      if (saving) return;
      const payload = {
        set_id: selSet.value || targetSetId || AUTO_PRACTICE_SET_ID,
        word: inpWord.value.trim(),
        meaning: inpMeaning.value.trim(),
        phonetic: inpPhon.value.trim(),
        pos: inpPos.value.trim(),
        example: inpExample.value.trim(),
        note: inpNote.value.trim(),
      };
      if (!payload.word || !payload.meaning) {
        showToast("Cần nhập đủ Từ vựng và Nghĩa tiếng Việt.", "err");
        return;
      }
      saving = true;
      btnSave.disabled = true;
      try {
        let savedWord = null;
        if (isEdit) {
          const resp = await apiJson(`/api/vocab/words/${encodeURIComponent(wordId)}`, {
            method: "PUT",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(payload),
          });
          savedWord = (resp && resp.word) || { ...(existingWord || {}), ...payload, id: wordId };
          showToast(`Đã cập nhật "${payload.word}".`);
        } else {
          const resp = await apiJson("/api/vocab/words", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(payload),
          });
          savedWord = (resp && resp.word) || payload;
          showToast(`Đã thêm "${payload.word}".`);
        }
        savedSuccessfully = true;
        closeModal();
        if (typeof options.onSaved === "function") {
          options.onSaved(savedWord, payload);
        }
        if (options.skipRefresh !== true) {
          await refreshOverview(Boolean(options.silentRefresh));
        }
      } catch (err) {
        showToast(`Lỗi lưu từ: ${err.message}`, "err");
      } finally {
        saving = false;
        btnSave.disabled = false;
      }
    };

    const form = el(
      "form",
      { className: "vocab-modal-body", onSubmit: handleSave },
      el(
        "div",
        { className: "vocab-modal-header" },
        el("h3", null, options.title || (isEdit ? "Sửa từ vựng" : "Thêm từ vựng mới")),
        el("button", { type: "button", className: "btn btn-secondary btn-sm", onClick: closeModal }, "Đóng")
      ),
      el(
        "div",
        { className: "vocab-form-grid" },
        el("label", { className: "vocab-field" }, el("span", null, "Bộ từ"), selSet),
        el("label", { className: "vocab-field" }, el("span", null, "Từ vựng *"), inpWord),
        el("label", { className: "vocab-field" }, el("span", null, "Nghĩa tiếng Việt *"), inpMeaning),
        el(
          "div",
          { className: "vocab-two-col" },
          el("label", { className: "vocab-field" }, el("span", null, "Phiên âm (IPA)"), inpPhon),
          el("label", { className: "vocab-field" }, el("span", null, "Loại từ"), inpPos)
        ),
        el("label", { className: "vocab-field" }, el("span", null, "Ví dụ"), inpExample),
        el("label", { className: "vocab-field" }, el("span", null, "Ghi chú"), inpNote)
      ),
      el(
        "div",
        { className: "vocab-modal-footer" },
        el("button", { type: "button", className: "btn btn-secondary", onClick: closeModal }, "Hủy"),
        btnSave
      )
    );
    openModal(form, false, () => {
      if (typeof options.onClose === "function") {
        options.onClose(savedSuccessfully);
      }
    });
    if (options.focusField === "meaning") {
      inpMeaning.focus();
      if (typeof inpMeaning.select === "function") inpMeaning.select();
    } else {
      inpWord.focus();
    }
  }

  function openImportModal(defaultSetId) {
    const sets = (state.overview && state.overview.sets) || [];
    const selTarget = el(
      "select",
      { className: "select-input" },
      el("option", { value: "" }, "+ Tạo bộ từ mới"),
      sets.map((s) => el("option", { value: s.id, selected: s.id === defaultSetId }, `${s.emoji || "📚"} ${s.title}`))
    );
    const inpNewTitle = el("input", { type: "text", className: "vocab-input", placeholder: "Tên bộ từ mới (nếu tạo mới)..." });
    const selFmt = el(
      "select",
      { className: "select-input" },
      el("option", { value: "csv" }, "CSV chuẩn luyentu.com (Từ vựng,Phiên âm,Nghĩa,Loại từ,Ví dụ,Ghi chú)"),
      el("option", { value: "text" }, "Nhập nhanh từng dòng (word - nghĩa  hoặc  word [Tab] nghĩa)"),
      el("option", { value: "json" }, "JSON (danh sách từ hoặc file xuất JSON)")
    );
    const txtContent = el("textarea", {
      className: "vocab-textarea",
      rows: "8",
      placeholder: "Dán nội dung CSV / danh sách từ hoặc chọn file .csv / .json bên dưới...",
    });
    const fileInput = el("input", {
      type: "file",
      accept: ".csv,.json,.txt",
      onChange: (e) => {
        const f = e.target.files && e.target.files[0];
        if (!f) return;
        if (f.name.toLowerCase().endsWith(".json")) selFmt.value = "json";
        else if (f.name.toLowerCase().endsWith(".csv")) selFmt.value = "csv";
        else selFmt.value = "text";
        if (!selTarget.value && !inpNewTitle.value.trim()) {
          inpNewTitle.value = f.name.replace(/\.[^.]+$/, "");
        }
        const reader = new FileReader();
        reader.onload = () => {
          txtContent.value = String(reader.result || "");
        };
        reader.readAsText(f, "utf-8");
      },
    });

    const box = el(
      "div",
      { className: "vocab-modal-body" },
      el(
        "div",
        { className: "vocab-modal-header" },
        el("h3", null, "Nhập từ vựng hàng loạt"),
        el("button", { type: "button", className: "btn btn-secondary btn-sm", onClick: closeModal }, "Đóng")
      ),
      el(
        "div",
        { className: "vocab-form-grid" },
        el("label", { className: "vocab-field" }, el("span", null, "Nạp vào bộ từ"), selTarget),
        el("label", { className: "vocab-field" }, el("span", null, "Tên bộ mới (khi chọn Tạo bộ từ mới)"), inpNewTitle),
        el("label", { className: "vocab-field" }, el("span", null, "Định dạng"), selFmt),
        el("label", { className: "vocab-field" }, el("span", null, "Hoặc chọn file từ máy (.csv / .json / .txt)"), fileInput),
        el("label", { className: "vocab-field" }, el("span", null, "Nội dung nhập"), txtContent)
      ),
      el(
        "div",
        { className: "vocab-modal-footer" },
        el("button", { type: "button", className: "btn btn-secondary", onClick: closeModal }, "Hủy"),
        el(
          "button",
          {
            type: "button",
            className: "btn btn-primary",
            onClick: async () => {
              if (!txtContent.value.trim()) {
                showToast("Vui lòng dán nội dung hoặc chọn file cần nhập.", "err");
                return;
              }
              try {
                const res = await apiJson("/api/vocab/import", {
                  method: "POST",
                  headers: { "Content-Type": "application/json" },
                  body: JSON.stringify({
                    format: selFmt.value,
                    content: txtContent.value,
                    set_id: selTarget.value || null,
                    new_set_title: inpNewTitle.value.trim() || null,
                  }),
                });
                closeModal();
                await refreshOverview();
                showToast(`Đã nhập ${res.added} từ mới (gộp trùng ${res.merged_duplicates}).`);
              } catch (err) {
                showToast(`Lỗi nhập từ: ${err.message}`, "err");
              }
            },
          },
          "Nhập ngay"
        )
      )
    );
    openModal(box, true);
  }

  // ---------------------------------------------------------------------------
  // Sub-panel 3: Built-in TOEIC Roadmap Sets
  // ---------------------------------------------------------------------------

  async function loadRoadmaps() {
    if (!els.roadmapList) return;
    if (!state.roadmaps) {
      clearEl(els.roadmapList);
      els.roadmapList.appendChild(el("div", { className: "vocab-empty-box" }, "Đang tải lộ trình TOEIC..."));
      try {
        const data = await apiJson("/api/vocab/roadmap");
        state.roadmaps = data.roadmaps || [];
      } catch (err) {
        clearEl(els.roadmapList);
        els.roadmapList.appendChild(el("div", { className: "vocab-empty-box" }, `Lỗi tải lộ trình: ${err.message}`));
        return;
      }
    }
    renderRoadmaps();
  }

  function renderRoadmaps() {
    if (!els.roadmapList) return;
    clearEl(els.roadmapList);
    const adoptedIds = new Set(((state.overview && state.overview.sets) || []).map((s) => s.id));

    for (const rm of state.roadmaps || []) {
      const isAdopted = adoptedIds.has(rm.id);
      const previewWrap = el("div", { className: "vocab-roadmap-preview", hidden: true });

      const btnPreview = el(
        "button",
        {
          type: "button",
          className: "btn btn-secondary btn-sm",
          onClick: () => {
            const open = previewWrap.hidden;
            setVisible(previewWrap, open);
            if (open && !previewWrap.childElementCount) {
              const rows = rm.words.slice(0, 15).map((w) =>
                el("li", null, el("strong", null, w.word), ` — ${w.meaning}`)
              );
              previewWrap.appendChild(el("ul", { className: "vocab-preview-ul" }, rows));
              if (rm.words.length > 15) {
                previewWrap.appendChild(el("p", { className: "vocab-muted-note" }, `... và ${rm.words.length - 15} cụm từ khác.`));
              }
            }
          },
        },
        "Xem trước từ"
      );

      const btnAdopt = el(
        "button",
        {
          type: "button",
          className: "btn btn-primary btn-sm",
          onClick: async () => {
            try {
              const res = await apiJson(`/api/vocab/roadmap/${encodeURIComponent(rm.id)}/adopt`, { method: "POST" });
              await refreshOverview();
              renderRoadmaps();
              showToast(`Đã nạp "${rm.title}" (+${res.added} từ mới).`);
            } catch (err) {
              showToast(`Lỗi nạp lộ trình: ${err.message}`, "err");
            }
          },
        },
        isAdopted ? "Cập nhật bộ từ" : "+ Thêm vào Bộ từ của tôi"
      );

      els.roadmapList.appendChild(
        el(
          "div",
          { className: "panel-card vocab-roadmap-card" },
          el(
            "div",
            { className: "vocab-roadmap-head" },
            el("span", { className: "vocab-set-emoji", "aria-hidden": "true" }, rm.emoji || "🎯"),
            el(
              "div",
              { className: "vocab-roadmap-copy" },
              el("div", { className: "vocab-roadmap-badges" }, el("span", { className: "badge badge-primary" }, rm.category), el("span", { className: "badge badge-muted" }, `${rm.total_words} cụm từ`), isAdopted ? el("span", { className: "badge badge-ok" }, "Đã thêm") : null),
              el("h3", null, rm.title),
              el("p", null, rm.description)
            ),
            el("div", { className: "vocab-roadmap-actions" }, btnPreview, btnAdopt)
          ),
          previewWrap
        )
      );
    }
  }

  // ---------------------------------------------------------------------------
  // Sub-panel 4: SRS Overview (6-Level Chart, Filterable Table & SRS Settings)
  // ---------------------------------------------------------------------------

  async function loadSrsOverview() {
    if (!els.srsOverviewRoot || !state.overview) return;
    const qs = new URLSearchParams();
    if (state.srsFilterSet && state.srsFilterSet !== "all") qs.set("set_id", state.srsFilterSet);
    if (state.srsFilterLevel === "due") qs.set("status", "due");
    else if (/^[0-5]$/.test(state.srsFilterLevel)) qs.set("srs_level", state.srsFilterLevel);
    if (state.srsQuery.trim()) qs.set("q", state.srsQuery.trim());

    try {
      const data = await apiJson(`/api/vocab/words?${qs.toString()}`);
      state.srsWords = data.words || [];
      renderSrsOverview();
    } catch (err) {
      clearEl(els.srsOverviewRoot);
      els.srsOverviewRoot.appendChild(el("div", { className: "vocab-empty-box" }, `Lỗi tải SRS: ${err.message}`));
    }
  }

  function renderSrsOverview() {
    if (!els.srsOverviewRoot || !state.overview) return;
    clearEl(els.srsOverviewRoot);
    const { stats, sets } = state.overview;
    const settings = getSettings();
    const lvCounts = stats.srs_levels || {};
    const maxVal = Math.max(1, ...[0, 1, 2, 3, 4, 5].map((lv) => Number(lvCounts[String(lv)] || 0)));
    const lvNames = ["Lv 0 · Mới", "Lv 1 · 1 ngày", "Lv 2 · 3 ngày", "Lv 3 · 7 ngày", "Lv 4 · 14 ngày", "Lv 5 · Thuộc"];

    const chart = el(
      "div",
      { className: "vocab-srs-chart" },
      [0, 1, 2, 3, 4, 5].map((lv) => {
        const c = Number(lvCounts[String(lv)] || 0);
        const hPct = Math.max(6, Math.round((c / maxVal) * 100));
        return el(
          "button",
          {
            type: "button",
            className: `vocab-srs-bar-col${state.srsFilterLevel === String(lv) ? " active" : ""}`,
            onClick: () => {
              state.srsFilterLevel = String(lv);
              loadSrsOverview();
            },
          },
          el("span", { className: "vocab-srs-bar-num" }, String(c)),
          el("div", { className: "vocab-srs-bar-track" }, el("div", { className: `vocab-srs-bar-fill lv-${lv}`, style: { height: `${hPct}%` } })),
          el("span", { className: "vocab-srs-bar-lbl" }, lvNames[lv])
        );
      })
    );

    const selSet = el(
      "select",
      {
        className: "select-input",
        onChange: (e) => {
          state.srsFilterSet = e.target.value;
          loadSrsOverview();
        },
      },
      el("option", { value: "all", selected: state.srsFilterSet === "all" }, "Tất cả bộ từ"),
      sets.map((s) => el("option", { value: s.id, selected: state.srsFilterSet === s.id }, `${s.emoji || "📚"} ${s.title}`))
    );

    const selLvl = el(
      "select",
      {
        className: "select-input",
        onChange: (e) => {
          state.srsFilterLevel = e.target.value;
          loadSrsOverview();
        },
      },
      el("option", { value: "due", selected: state.srsFilterLevel === "due" }, `Cần ôn ngay (${stats.due_words})`),
      el("option", { value: "all", selected: state.srsFilterLevel === "all" }, "Tất cả cấp độ"),
      ...[0, 1, 2, 3, 4, 5].map((lv) => el("option", { value: String(lv), selected: state.srsFilterLevel === String(lv) }, lvNames[lv]))
    );

    const inpSearch = el("input", {
      type: "search",
      className: "vocab-input vocab-search-inline",
      placeholder: "Tìm từ trong SRS...",
      value: state.srsQuery,
      onInput: (e) => {
        state.srsQuery = e.target.value;
        loadSrsOverview();
      },
    });

    const srsModeMap = settings.srs_mode_map || { "0": "quiz", "1": "quiz", "2": "typing", "3": "dictation", "4": "dictation" };
    const modeOptions = [
      ["flashcard", "Flashcard"],
      ["quiz", "Trắc nghiệm"],
      ["context", "Ngữ cảnh"],
      ["typing", "Gõ từ"],
      ["dictation", "Nghe viết"],
    ];

    const lv5Select = el(
      "select",
      {
        className: "select-input",
        onChange: async (e) => {
          await apiJson("/api/vocab/settings", {
            method: "PUT",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ srs_lv5_interval_days: Number(e.target.value) }),
          });
          await refreshOverview(true);
          showToast("Đã cập nhật chu kỳ Lv 5.");
        },
      },
      ...[
        [0, "Không ôn lại (Đã thuộc hẳn)"],
        [15, "Ôn lại mỗi 15 ngày"],
        [30, "Ôn lại mỗi 30 ngày"],
        [45, "Ôn lại mỗi 45 ngày"],
        [60, "Ôn lại mỗi 60 ngày"],
      ].map(([v, lbl]) => el("option", { value: String(v), selected: Number(settings.srs_lv5_interval_days || 0) === v }, lbl))
    );

    const modeMapRow = el(
      "div",
      { className: "vocab-srs-map-grid" },
      ["0", "1", "2"].map((k) =>
        el(
          "label",
          { className: "vocab-field" },
          el("span", null, `Cấp ${k} → ${Number(k) + 1}`),
          el(
            "select",
            {
              className: "select-input",
              onChange: async (e) => {
                const nextMap = { ...srsModeMap, [k]: e.target.value };
                await apiJson("/api/vocab/settings", {
                  method: "PUT",
                  headers: { "Content-Type": "application/json" },
                  body: JSON.stringify({ srs_mode_map: nextMap }),
                });
                await refreshOverview(true);
                showToast("Đã lưu dạng bài SRS.");
              },
            },
            modeOptions.map(([val, lbl]) => el("option", { value: val, selected: srsModeMap[k] === val }, lbl))
          )
        )
      ),
      el("div", { className: "vocab-field" }, el("span", null, "Cấp 3 → 4 & 4 → 5 🔒"), el("span", { className: "badge badge-muted" }, "Nghe viết (không gợi ý)")),
      el("label", { className: "vocab-field" }, el("span", null, "Chu kỳ cấp 5"), lv5Select)
    );

    els.srsOverviewRoot.appendChild(
      el(
        "div",
        { className: "panel-card" },
        el(
          "div",
          { className: "vocab-detail-header" },
          el(
            "div",
            null,
            el("h3", { className: "panel-card-title" }, "Phân bổ 6 cấp độ SRS (Lv 0 → Lv 5)"),
            el("p", { className: "panel-subtitle" }, "Trả lời đúng tăng +1 cấp (giãn chu kỳ 1→3→7→14 ngày). Trả lời sai giảm -1 cấp và nhắc ôn lại ngay.")
          ),
          el(
            "button",
            {
              type: "button",
              className: "btn btn-primary",
              disabled: stats.due_words === 0,
              onClick: () =>
                launchPracticeSession("srs", {
                  set_id: state.srsFilterSet || "all",
                  count: 20,
                }),
            },
            `▶ Ôn tập SRS (${Math.min(20, stats.due_words)} từ)`
          )
        ),
        chart,
        modeMapRow
      )
    );

    const rows = state.srsWords.slice(0, 80).map((w) => {
      const sel = el(
        "select",
        {
          className: "vocab-mini-select",
          onChange: async (e) => {
            await apiJson(`/api/vocab/words/${encodeURIComponent(w.id)}`, {
              method: "PUT",
              headers: { "Content-Type": "application/json" },
              body: JSON.stringify({ srs_level: Number(e.target.value) }),
            });
            await refreshOverview(true);
          },
        },
        ...[0, 1, 2, 3, 4, 5].map((lv) => el("option", { value: String(lv), selected: Number(w.srs_level) === lv }, `Lv ${lv}`))
      );
      return el(
        "tr",
        null,
        el("td", null, el("strong", null, w.word), w.phonetic ? el("span", { className: "vocab-phonetic-inline" }, ` ${w.phonetic}`) : null),
        el("td", null, w.meaning),
        el("td", null, w.set_title || ""),
        el("td", null, sel),
        el(
          "td",
          null,
          w.is_due
            ? el("span", { className: "badge badge-warn" }, "Ngay bây giờ")
            : el("span", { className: "badge badge-ok" }, w.due_at ? formatShortDate(w.due_at) : "Đã thuộc hẳn")
        )
      );
    });

    els.srsOverviewRoot.appendChild(
      el(
        "div",
        { className: "panel-card" },
        el("div", { className: "vocab-detail-toolbar" }, selSet, selLvl, inpSearch, el("span", { className: "badge badge-muted" }, `${state.srsWords.length} từ`)),
        rows.length
          ? el(
              "div",
              { className: "table-wrap" },
              el(
                "table",
                { className: "vocab-table" },
                el("thead", null, el("tr", null, el("th", null, "Từ vựng"), el("th", null, "Nghĩa"), el("th", null, "Bộ từ"), el("th", null, "Mức độ"), el("th", null, "Lịch ôn"))),
                el("tbody", null, rows)
              )
            )
          : el("div", { className: "vocab-empty-box" }, "Không có từ nào phù hợp bộ lọc.")
      )
    );
  }

  // ---------------------------------------------------------------------------
  // Active Practice Arena (6 Modes + SRS Progressive + Meteor Arcade)
  // ---------------------------------------------------------------------------

  function stopArenaTimers() {
    if (state.activeTimerId) {
      window.clearInterval(state.activeTimerId);
      state.activeTimerId = null;
    }
    if (state.autoAdvanceTimerId) {
      window.clearTimeout(state.autoAdvanceTimerId);
      state.autoAdvanceTimerId = null;
    }
    if (state.meteorRafId) {
      window.cancelAnimationFrame(state.meteorRafId);
      state.meteorRafId = null;
    }
    if (state.keyHandler) {
      window.removeEventListener("keydown", state.keyHandler);
      state.keyHandler = null;
    }
  }

  async function launchPracticeSession(mode, extra = {}) {
    stopArenaTimers();
    const payload = {
      mode,
      set_id: extra.set_id || (els.filterSet && els.filterSet.value) || "all",
      status_filter: extra.status_filter || (els.filterStatus && els.filterStatus.value) || "unmastered",
      order: extra.order || (els.filterOrder && els.filterOrder.value) || "random",
      count: extra.count !== undefined ? extra.count : Number((els.filterCount && els.filterCount.value) || 20),
      quiz_submode: extra.quiz_submode || "en_to_vi",
      special_submode: extra.special_submode || "mixed",
      word_ids: extra.word_ids || null,
    };

    try {
      const data = await apiJson("/api/vocab/session/start", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      if (!data.cards || !data.cards.length) {
        showToast("Không có từ phù hợp với bộ lọc hiện tại. Hãy đổi bộ lọc!", "err");
        return;
      }

      state.session = {
        ...data,
        startedAtMs: Date.now(),
        index: 0,
        flipped: false,
        fcDirection: "en_to_vi",
        typingDirection: "vi_to_en",
        answeredCurrent: false,
        hintLevel: 0,
        showExample: false,
        resultsMap: new Map(),
        dictationRate: Number((data.settings && data.settings.tts_rate) || 1.0),
        matchingState: null,
        meteorState: null,
      };
      state.arenaActive = true;

      for (const p of [els.vpanelPractice, els.vpanelMine, els.vpanelRoadmap, els.vpanelSrs]) {
        setVisible(p, false);
      }
      setVisible(els.arena, true);

      if (mode === "matching") {
        initMatchingSession();
      } else if (mode === "special" && data.submode === "meteor") {
        initMeteorSession();
      } else {
        renderArenaCard();
      }
    } catch (err) {
      showToast(`Không khởi tạo được bài luyện: ${err.message}`, "err");
    }
  }

  function exitArena(askConfirm = true) {
    if (askConfirm && state.session && state.session.resultsMap && state.session.resultsMap.size > 0 && !state.session.finished) {
      const box = el(
        "div",
        { className: "vocab-modal-body" },
        el("h3", null, "Thoát phiên luyện?"),
        el("p", null, "Tiến trình chưa nộp của phiên hiện tại sẽ không được lưu."),
        el(
          "div",
          { className: "vocab-modal-footer" },
          el("button", { type: "button", className: "btn btn-secondary", onClick: closeModal }, "Tiếp tục học"),
          el(
            "button",
            {
              type: "button",
              className: "btn btn-primary",
              onClick: () => {
                closeModal();
                exitArena(false);
              },
            },
            "Thoát"
          )
        )
      );
      openModal(box);
      return;
    }
    stopArenaTimers();
    state.arenaActive = false;
    state.session = null;
    setVisible(els.arena, false);
    switchSubtab(state.activeSubtab || "practice");
  }

  function buildArenaHeader(titleText, progressText, extraRight = null) {
    const sess = state.session;
    const pct = sess.total > 0 ? Math.min(100, Math.round(((sess.index + 1) / sess.total) * 100)) : 0;
    const header = el(
      "div",
      { className: "vocab-arena-top" },
      el(
        "div",
        { className: "vocab-arena-head-row" },
        el(
          "div",
          { className: "vocab-arena-title-wrap" },
          el("span", { className: "badge badge-primary" }, titleText),
          el("strong", null, progressText),
          el("span", { className: "vocab-muted-note" }, `· ${sess.set_title}`)
        ),
        el(
          "div",
          { className: "vocab-arena-controls" },
          extraRight,
          el(
            "button",
            {
              type: "button",
              className: "btn btn-secondary btn-sm",
              onClick: () => launchPracticeSession(sess.mode, { set_id: sess.set_id, quiz_submode: sess.submode || "en_to_vi", special_submode: sess.submode || "mixed" }),
            },
            "Chơi lại"
          ),
          el(
            "button",
            {
              type: "button",
              className: "btn btn-secondary btn-sm",
              onClick: () => exitArena(true),
            },
            "Thoát"
          )
        )
      ),
      el("div", { className: "vocab-progress-track" }, el("div", { className: "vocab-progress-fill", style: { width: `${pct}%` } }))
    );
    return header;
  }

  function startQuestionCountdown(timerBadgeEl, onTimeout) {
    if (state.activeTimerId) {
      window.clearInterval(state.activeTimerId);
      state.activeTimerId = null;
    }
    const secLimit = Number(getSettings().question_timer_sec || 0);
    const noopCtrl = { pause: () => {}, resume: () => {} };
    if (!timerBadgeEl) return noopCtrl;
    if (secLimit <= 0) {
      timerBadgeEl.textContent = "∞";
      return noopCtrl;
    }
    let left = secLimit;
    let finished = false;
    timerBadgeEl.textContent = `${left}s`;
    timerBadgeEl.classList.remove("is-urgent");

    const tick = () => {
      left -= 1;
      timerBadgeEl.textContent = `${Math.max(0, left)}s`;
      if (left <= 5) timerBadgeEl.classList.add("is-urgent");
      if (left <= 0) {
        finished = true;
        if (state.activeTimerId) {
          window.clearInterval(state.activeTimerId);
          state.activeTimerId = null;
        }
        if (typeof onTimeout === "function") onTimeout();
      }
    };

    const resume = () => {
      if (finished || left <= 0 || state.activeTimerId) return;
      state.activeTimerId = window.setInterval(tick, 1000);
    };
    const pause = () => {
      if (state.activeTimerId) {
        window.clearInterval(state.activeTimerId);
        state.activeTimerId = null;
      }
    };

    resume();
    return { pause, resume };
  }

  function applyEditedWordToSession(savedWord) {
    if (!state.session || !Array.isArray(state.session.cards) || !savedWord) return;
    const wid = savedWord.id || savedWord.word_id;
    if (!wid) return;
    for (const c of state.session.cards) {
      if (!c || c.word_id !== wid) continue;
      c.word = savedWord.word ?? c.word;
      c.meaning = savedWord.meaning ?? c.meaning;
      c.phonetic = savedWord.phonetic ?? c.phonetic;
      c.pos = savedWord.pos ?? c.pos;
      c.example = savedWord.example ?? c.example;
      c.note = savedWord.note ?? c.note;
      if (savedWord.set_id) c.set_id = savedWord.set_id;
      if (Array.isArray(c.options)) {
        const dir = c.quiz_direction || "en_to_vi";
        for (const opt of c.options) {
          if (opt && opt.is_correct) {
            opt.text = dir === "en_to_vi" ? c.meaning : c.word;
          }
        }
      }
      if (c.cloze_sentence && c.example && c.word) {
        const escaped = c.word.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
        const re = new RegExp(`\\b${escaped}\\b`, "i");
        if (re.test(c.example)) {
          c.cloze_sentence = c.example.replace(re, "______");
        }
      }
    }
  }

  function openArenaEditWordModal(card, opts = {}) {
    if (!card || !(card.word_id || card.id)) return;
    if (opts.timerCtrl && typeof opts.timerCtrl.pause === "function") {
      opts.timerCtrl.pause();
    } else if (state.activeTimerId) {
      window.clearInterval(state.activeTimerId);
      state.activeTimerId = null;
    }
    if (state.autoAdvanceTimerId) {
      window.clearTimeout(state.autoAdvanceTimerId);
      state.autoAdvanceTimerId = null;
    }

    const wordObj = {
      id: card.word_id || card.id,
      set_id: card.set_id || (state.session && state.session.set_id) || AUTO_PRACTICE_SET_ID,
      word: card.word || "",
      meaning: card.meaning || "",
      phonetic: card.phonetic || "",
      pos: card.pos || "",
      example: card.example || "",
      note: card.note || "",
    };

    openWordModal(wordObj, wordObj.set_id, {
      title: "Sửa nghĩa từ đang học",
      focusField: "meaning",
      silentRefresh: true,
      onSaved: (savedWord) => {
        applyEditedWordToSession(savedWord);
        if (typeof opts.onAfterSave === "function") {
          opts.onAfterSave(savedWord);
        }
      },
      onClose: (wasSaved) => {
        if (!wasSaved && typeof opts.onCancel === "function") {
          opts.onCancel();
        }
      },
    });
  }

  function recordCardResult(wordId, isCorrect) {
    if (!state.session) return;
    if (!state.session.resultsMap.has(wordId)) {
      state.session.resultsMap.set(wordId, { word_id: wordId, is_correct: Boolean(isCorrect) });
    } else if (!isCorrect) {
      state.session.resultsMap.set(wordId, { word_id: wordId, is_correct: false });
    }
  }

  function advanceOrFinish() {
    if (!state.session) return;
    stopArenaTimers();
    if (state.session.index + 1 < state.session.cards.length) {
      state.session.index += 1;
      state.session.flipped = false;
      state.session.answeredCurrent = false;
      state.session.hintLevel = 0;
      state.session.showExample = false;
      renderArenaCard();
    } else {
      finishAndSubmitSession();
    }
  }

  function scheduleAutoAdvance() {
    const settings = getSettings();
    if (!settings.auto_advance) return;
    const ms = Math.max(800, Number(settings.auto_advance_sec || 3) * 1000);
    state.autoAdvanceTimerId = window.setTimeout(() => {
      advanceOrFinish();
    }, ms);
  }

  function renderArenaCard() {
    if (!els.arena || !state.session) return;
    stopArenaTimers();
    clearEl(els.arena);

    const sess = state.session;
    const card = sess.cards[sess.index];
    const exType = card.exercise_type || sess.mode;
    const modeTitle =
      sess.mode === "srs"
        ? `SRS · Lv ${card.srs_level} → ${Math.min(5, card.srs_level + 1)}`
        : sess.mode === "special"
        ? `Đặc biệt · ${MODE_LABELS[exType] || exType}`
        : MODE_LABELS[sess.mode] || sess.mode;

    if (exType === "flashcard") {
      renderFlashcardView(card, modeTitle);
    } else if (exType === "quiz" || exType === "context") {
      renderQuizCardView(card, modeTitle);
    } else if (exType === "typing" || exType === "dictation") {
      renderTypingDictationView(card, modeTitle, exType === "dictation");
    } else {
      renderQuizCardView(card, modeTitle);
    }
  }

  // ---- MODE 1: Flashcard ----
  function renderFlashcardView(card, modeTitle) {
    const sess = state.session;
    const editBtn = el(
      "button",
      {
        type: "button",
        className: "btn btn-secondary btn-sm",
        title: "Sửa nghĩa hoặc thông tin từ đang học",
        onClick: () =>
          openArenaEditWordModal(card, {
            onAfterSave: () => {
              sess.suppressNextAutoSpeak = true;
              renderArenaCard();
            },
          }),
      },
      "✎ Sửa nghĩa"
    );
    const dirBtn = el(
      "button",
      {
        type: "button",
        className: "btn btn-secondary btn-sm",
        onClick: () => {
          sess.fcDirection = sess.fcDirection === "en_to_vi" ? "vi_to_en" : "en_to_vi";
          sess.flipped = false;
          renderArenaCard();
        },
      },
      sess.fcDirection === "en_to_vi" ? "EN → VN" : "VN → EN"
    );

    els.arena.appendChild(
      buildArenaHeader(
        modeTitle,
        `Thẻ ${sess.index + 1} / ${sess.total}`,
        el("div", { className: "vocab-inline-flex" }, editBtn, dirBtn)
      )
    );

    const isEnFront = sess.fcDirection === "en_to_vi";
    const front = el(
      "div",
      { className: "vfc-face vfc-front" },
      el(
        "span",
        { className: "vfc-caption" },
        isEnFront
          ? "Từ tiếng Anh · Space: Lật · 1: Không thuộc · 2: Đọc · 3: Thuộc"
          : "Nghĩa tiếng Việt · Space: Lật · 1: Không thuộc · 2: Đọc · 3: Thuộc"
      ),
      el("div", { className: "vfc-main-word" }, isEnFront ? card.word : card.meaning),
      isEnFront && card.pos ? el("span", { className: "badge badge-primary" }, card.pos) : null,
      isEnFront && card.phonetic ? el("div", { className: "vfc-ipa" }, card.phonetic) : null
    );

    const back = el(
      "div",
      { className: "vfc-face vfc-back" },
      el(
        "span",
        { className: "vfc-caption" },
        isEnFront
          ? "Nghĩa tiếng Việt · Bấm thẻ hoặc Space để lật lại"
          : "Từ tiếng Anh · Bấm thẻ hoặc Space để lật lại"
      ),
      el("div", { className: "vfc-main-word" }, isEnFront ? card.meaning : card.word),
      !isEnFront && card.phonetic ? el("div", { className: "vfc-ipa" }, card.phonetic) : null,
      card.example
        ? el(
            "div",
            { className: "vfc-example" },
            el("p", null, card.example),
            el(
              "button",
              {
                type: "button",
                className: "btn btn-secondary btn-sm",
                onClick: (e) => {
                  e.stopPropagation();
                  speakText(card.example);
                },
              },
              "🔊 Nghe ví dụ"
            )
          )
        : null,
      card.note ? el("p", { className: "vfc-note" }, `Ghi chú: ${card.note}`) : null
    );

    const cardEl = el(
      "div",
      {
        className: `vfc-card${sess.flipped ? " is-flipped" : ""}`,
        role: "button",
        tabIndex: "0",
        onClick: () => toggleFlip(),
      },
      el("div", { className: "vfc-inner" }, front, back)
    );

    const btnKnow = el(
      "button",
      {
        type: "button",
        className: "btn btn-success",
        onClick: () => gradeFlashcard(true),
      },
      "✓ Thuộc (3)"
    );

    const btnForget = el(
      "button",
      {
        type: "button",
        className: "btn btn-secondary vocab-btn-danger",
        onClick: () => gradeFlashcard(false),
      },
      "✕ Không thuộc (1)"
    );

    const btnSpeak = el(
      "button",
      {
        type: "button",
        className: "btn btn-secondary",
        onClick: () => speakText(card.word),
      },
      "🔊 Đọc (2)"
    );

    const selfInput = el("input", {
      type: "text",
      className: "vocab-input",
      placeholder: isEnFront ? "Tự kiểm tra nhanh nghĩa (không bắt buộc)..." : "Tự gõ từ tiếng Anh để kiểm tra...",
    });
    const selfFeedback = el("span", { className: "vocab-self-feedback" });
    const selfRow = el(
      "form",
      {
        className: "vfc-self-check",
        onSubmit: (e) => {
          e.preventDefault();
          const val = normalizeAnswer(selfInput.value);
          if (!val) return;
          if (!sess.flipped) toggleFlip();
          const target = normalizeAnswer(isEnFront ? card.meaning : card.word);
          const ok = target.includes(val) || val === target;
          selfFeedback.textContent = ok ? "✓ Khớp!" : `Đáp án: ${isEnFront ? card.meaning : card.word}`;
          selfFeedback.className = `vocab-self-feedback ${ok ? "is-ok" : "is-wrong"}`;
        },
      },
      selfInput,
      el("button", { type: "submit", className: "btn btn-secondary btn-sm" }, "Kiểm tra"),
      selfFeedback
    );

    const toggleFlip = () => {
      sess.flipped = !sess.flipped;
      cardEl.classList.toggle("is-flipped", sess.flipped);
      speakText(card.word);
    };

    const gradeFlashcard = (known) => {
      playTone(known ? "correct" : "wrong");
      recordCardResult(card.word_id, known);
      advanceOrFinish();
    };

    const dock = el(
      "div",
      { className: "vfc-dock" },
      el(
        "button",
        {
          type: "button",
          className: "btn btn-secondary",
          disabled: sess.index === 0,
          onClick: () => {
            if (sess.index > 0) {
              sess.index -= 1;
              sess.flipped = false;
              renderArenaCard();
            }
          },
        },
        "← Trước"
      ),
      btnForget,
      btnSpeak,
      btnKnow,
      el(
        "button",
        {
          type: "button",
          className: "btn btn-secondary",
          onClick: () => {
            recordCardResult(card.word_id, sess.flipped);
            advanceOrFinish();
          },
        },
        "Tiếp →"
      )
    );

    els.arena.appendChild(el("div", { className: "vfc-stage" }, cardEl, selfRow, dock));

    if (sess.suppressNextAutoSpeak) {
      sess.suppressNextAutoSpeak = false;
    } else {
      speakText(card.word);
    }

    state.keyHandler = (e) => {
      if (els.modalBackdrop && !els.modalBackdrop.hidden) return;
      const active = document.activeElement;
      const tag = active && active.tagName ? String(active.tagName).toUpperCase() : "";
      if (
        active === selfInput ||
        tag === "INPUT" ||
        tag === "TEXTAREA" ||
        tag === "SELECT" ||
        (active && active.isContentEditable)
      ) {
        return;
      }
      if (e.altKey || e.metaKey) return;

      if (e.code === "Space" || e.key === " ") {
        if (e.repeat) return;
        e.preventDefault();
        toggleFlip();
      } else if (!e.ctrlKey && (e.key === "1" || e.code === "Digit1" || e.code === "Numpad1")) {
        if (e.repeat) return;
        e.preventDefault();
        gradeFlashcard(false);
      } else if (!e.ctrlKey && (e.key === "2" || e.code === "Digit2" || e.code === "Numpad2")) {
        if (e.repeat) return;
        e.preventDefault();
        speakText(card.word);
      } else if (!e.ctrlKey && (e.key === "3" || e.code === "Digit3" || e.code === "Numpad3")) {
        if (e.repeat) return;
        e.preventDefault();
        gradeFlashcard(true);
      } else if (e.ctrlKey && e.key === "ArrowLeft" && sess.index > 0) {
        e.preventDefault();
        sess.index -= 1;
        sess.flipped = false;
        renderArenaCard();
      } else if (e.ctrlKey && e.key === "ArrowRight") {
        e.preventDefault();
        advanceOrFinish();
      }
    };
    window.addEventListener("keydown", state.keyHandler);
  }

  // ---- MODE 2: Trắc nghiệm (Từ→Nghĩa / Ngữ cảnh / Nghĩa→Từ) ----
  function renderQuizCardView(card, modeTitle) {
    const sess = state.session;
    const timerBadge = el("span", { className: "vocab-timer-badge" }, "30s");
    let timerCtrl = { pause: () => {}, resume: () => {} };
    let lastOutcome = null;

    const dir = card.quiz_direction || "en_to_vi";
    const promptWrap = el("div", { className: "vquiz-prompt" });
    const renderPrompt = () => {
      clearEl(promptWrap);
      if (dir === "context" && card.cloze_sentence) {
        promptWrap.appendChild(el("span", { className: "badge badge-primary" }, "Điền từ vào ngữ cảnh"));
        promptWrap.appendChild(el("p", { className: "vquiz-cloze" }, card.cloze_sentence));
        if (card.meaning) promptWrap.appendChild(el("p", { className: "vocab-muted-note" }, `Gợi ý nghĩa: ${card.meaning}`));
      } else if (dir === "vi_to_en") {
        promptWrap.appendChild(el("span", { className: "badge badge-primary" }, "Chọn từ tiếng Anh tương ứng"));
        promptWrap.appendChild(el("div", { className: "vquiz-big-word" }, card.meaning));
        if (card.pos) promptWrap.appendChild(el("span", { className: "badge badge-muted" }, card.pos));
      } else {
        promptWrap.appendChild(
          el(
            "div",
            { className: "vquiz-word-row" },
            el("div", { className: "vquiz-big-word" }, card.word),
            el("button", { type: "button", className: "vocab-speak-btn", title: "Nghe phát âm (Ctrl+X)", onClick: () => speakText(card.word) }, "🔊")
          )
        );
        if (card.pos || card.phonetic) {
          promptWrap.appendChild(
            el(
              "div",
              { className: "vquiz-meta-row" },
              card.pos ? el("span", { className: "badge badge-muted" }, card.pos) : null,
              card.phonetic ? el("span", { className: "vocab-phonetic" }, card.phonetic) : null
            )
          );
        }
      }
    };
    renderPrompt();

    const feedbackBox = el("div", { className: "vquiz-feedback", hidden: true });
    const renderFeedback = (isCorrect, timedOut) => {
      clearEl(feedbackBox);
      feedbackBox.className = `vquiz-feedback ${isCorrect ? "is-ok" : "is-wrong"}`;
      feedbackBox.appendChild(
        el(
          "strong",
          null,
          timedOut
            ? `⏱ Hết giờ! Đáp án đúng: ${card.word} — ${card.meaning}`
            : isCorrect
            ? `✓ Chính xác! ${card.word} — ${card.meaning}`
            : `✕ Chưa đúng! Đáp án: ${card.word} — ${card.meaning}`
        )
      );
      if (card.example) feedbackBox.appendChild(el("p", null, `Ví dụ: ${card.example}`));
    };

    const options = card.options || [];
    const optButtons = [];

    const editBtn = el(
      "button",
      {
        type: "button",
        className: "btn btn-secondary btn-sm",
        title: "Sửa nghĩa hoặc thông tin từ đang học",
        onClick: () =>
          openArenaEditWordModal(card, {
            timerCtrl,
            onAfterSave: () => {
              renderPrompt();
              for (const item of optButtons) {
                if (item.textSpan) item.textSpan.textContent = item.opt.text;
              }
              if (sess.answeredCurrent && lastOutcome) {
                renderFeedback(lastOutcome.isCorrect, lastOutcome.timedOut);
              } else {
                timerCtrl.resume();
              }
            },
            onCancel: () => {
              if (!sess.answeredCurrent) timerCtrl.resume();
            },
          }),
      },
      "✎ Sửa nghĩa"
    );

    els.arena.appendChild(
      buildArenaHeader(
        modeTitle,
        `Câu ${sess.index + 1} / ${sess.total}`,
        el("div", { className: "vocab-inline-flex" }, editBtn, timerBadge)
      )
    );

    const btnNext = el("button", { type: "button", className: "btn btn-primary", hidden: true, onClick: advanceOrFinish }, sess.index + 1 < sess.total ? "Câu tiếp theo →" : "Xem tổng kết");

    const chooseOption = (chosenOpt, timedOut = false) => {
      if (sess.answeredCurrent) return;
      sess.answeredCurrent = true;
      timerCtrl.pause();
      const isCorrect = Boolean(!timedOut && chosenOpt && chosenOpt.is_correct);
      lastOutcome = { isCorrect, timedOut };
      playTone(isCorrect ? "correct" : "wrong");
      recordCardResult(card.word_id, isCorrect);

      optButtons.forEach(({ btn, opt }) => {
        btn.disabled = true;
        if (opt.is_correct) btn.classList.add("is-correct");
        else if (chosenOpt && opt.key === chosenOpt.key) btn.classList.add("is-wrong");
      });

      if (dir !== "en_to_vi") speakText(card.word);

      renderFeedback(isCorrect, timedOut);
      setVisible(feedbackBox, true);
      setVisible(btnNext, true);
      if (isCorrect) scheduleAutoAdvance();
    };

    const optGrid = el(
      "div",
      { className: "vquiz-options" },
      options.map((opt) => {
        const textSpan = el("span", { className: "vquiz-opt-text" }, opt.text);
        const btn = el(
          "button",
          {
            type: "button",
            className: "vquiz-opt-btn",
            onClick: () => chooseOption(opt, false),
          },
          el("span", { className: "vquiz-opt-key" }, opt.key),
          textSpan
        );
        optButtons.push({ btn, opt, textSpan });
        return btn;
      })
    );

    els.arena.appendChild(el("div", { className: "vquiz-card" }, promptWrap, optGrid, feedbackBox, el("div", { className: "vquiz-footer" }, btnNext)));

    if (getSettings().auto_play_audio && dir === "en_to_vi") speakText(card.word);
    timerCtrl = startQuestionCountdown(timerBadge, () => chooseOption(null, true));

    state.keyHandler = (e) => {
      if (els.modalBackdrop && !els.modalBackdrop.hidden) return;
      const active = document.activeElement;
      const tag = active && active.tagName ? String(active.tagName).toUpperCase() : "";
      if (tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT" || (active && active.isContentEditable)) {
        return;
      }
      if (e.ctrlKey && e.key.toLowerCase() === "x") {
        e.preventDefault();
        speakText(card.word);
        return;
      }
      if (!sess.answeredCurrent && /^[1-4]$/.test(e.key)) {
        const found = optButtons.find((item) => item.opt.key === e.key);
        if (found) {
          e.preventDefault();
          chooseOption(found.opt, false);
        }
      } else if (sess.answeredCurrent && (e.key === "Enter" || e.code === "Space")) {
        e.preventDefault();
        advanceOrFinish();
      }
    };
    window.addEventListener("keydown", state.keyHandler);
  }

  // ---- MODE 3: Nối từ với nghĩa (Multi-round Matching) ----
  function initMatchingSession() {
    const sess = state.session;
    const cards = sess.cards;
    const batchSize = cards.length >= 12 ? 8 : Math.min(6, cards.length);
    const rounds = [];
    for (let i = 0; i < cards.length; i += batchSize) {
      rounds.push(cards.slice(i, i + batchSize));
    }
    if (rounds.length > 1 && rounds[rounds.length - 1].length === 1) {
      const prev = rounds[rounds.length - 2];
      const last = rounds[rounds.length - 1];
      last.unshift(prev.pop());
    }
    sess.matchingState = {
      rounds,
      roundIdx: 0,
      matchedTotal: 0,
      mistakes: 0,
      wrongIds: new Set(),
      selectedLeft: null,
      selectedRight: null,
      matchedInRound: new Set(),
    };
    renderMatchingRound();
  }

  function renderMatchingRound() {
    if (!els.arena || !state.session || !state.session.matchingState) return;
    stopArenaTimers();
    clearEl(els.arena);

    const sess = state.session;
    const ms = sess.matchingState;
    const roundCards = ms.rounds[ms.roundIdx];
    const leftItems = [...roundCards];
    const rightItems = [...roundCards].sort(() => Math.random() - 0.5);

    const statusBadge = el(
      "span",
      { className: "badge badge-muted" },
      `Lỗi: ${ms.mistakes}`
    );
    els.arena.appendChild(
      buildArenaHeader(
        "Nối từ với nghĩa",
        `Vòng ${ms.roundIdx + 1}/${ms.rounds.length} · Đã ghép ${ms.matchedTotal}/${sess.total}`,
        statusBadge
      )
    );

    const leftCol = el("div", { className: "vmatch-col" }, el("h4", null, "Tiếng Anh"));
    const rightCol = el("div", { className: "vmatch-col" }, el("h4", null, "Tiếng Việt"));
    const leftBtns = new Map();
    const rightBtns = new Map();

    const tryMatch = () => {
      if (!ms.selectedLeft || !ms.selectedRight) return;
      const lCard = ms.selectedLeft;
      const rCard = ms.selectedRight;
      const lBtn = leftBtns.get(lCard.word_id);
      const rBtn = rightBtns.get(rCard.word_id);

      const matched =
        lCard.word_id === rCard.word_id ||
        normalizeAnswer(lCard.meaning) === normalizeAnswer(rCard.meaning);

      if (matched) {
        playTone("correct");
        ms.matchedInRound.add(lCard.word_id);
        ms.matchedInRound.add(rCard.word_id);
        ms.matchedTotal += 1;
        recordCardResult(lCard.word_id, !ms.wrongIds.has(lCard.word_id));
        if (lBtn) {
          lBtn.classList.remove("is-selected");
          lBtn.classList.add("is-matched");
          lBtn.disabled = true;
        }
        if (rBtn) {
          rBtn.classList.remove("is-selected");
          rBtn.classList.add("is-matched");
          rBtn.disabled = true;
        }
        ms.selectedLeft = null;
        ms.selectedRight = null;
        if (ms.matchedInRound.size >= roundCards.length) {
          window.setTimeout(() => {
            if (ms.roundIdx + 1 < ms.rounds.length) {
              ms.roundIdx += 1;
              ms.matchedInRound = new Set();
              renderMatchingRound();
            } else {
              finishAndSubmitSession();
            }
          }, 420);
        }
      } else {
        playTone("wrong");
        ms.mistakes += 1;
        ms.wrongIds.add(lCard.word_id);
        ms.wrongIds.add(rCard.word_id);
        statusBadge.textContent = `Lỗi: ${ms.mistakes}`;
        if (lBtn) lBtn.classList.add("is-shake");
        if (rBtn) rBtn.classList.add("is-shake");
        window.setTimeout(() => {
          if (lBtn) lBtn.classList.remove("is-selected", "is-shake");
          if (rBtn) rBtn.classList.remove("is-selected", "is-shake");
        }, 380);
        ms.selectedLeft = null;
        ms.selectedRight = null;
      }
    };

    for (const c of leftItems) {
      const b = el(
        "button",
        {
          type: "button",
          className: "vmatch-btn",
          onClick: () => {
            if (b.disabled) return;
            for (const btn of leftBtns.values()) btn.classList.remove("is-selected");
            ms.selectedLeft = c;
            b.classList.add("is-selected");
            speakText(c.word);
            tryMatch();
          },
        },
        el("strong", null, c.word),
        c.phonetic ? el("span", { className: "vocab-phonetic-inline" }, ` ${c.phonetic}`) : null
      );
      leftBtns.set(c.word_id, b);
      leftCol.appendChild(b);
    }

    for (const c of rightItems) {
      const b = el(
        "button",
        {
          type: "button",
          className: "vmatch-btn",
          onClick: () => {
            if (b.disabled) return;
            for (const btn of rightBtns.values()) btn.classList.remove("is-selected");
            ms.selectedRight = c;
            b.classList.add("is-selected");
            tryMatch();
          },
        },
        c.meaning
      );
      rightBtns.set(c.word_id, b);
      rightCol.appendChild(b);
    }

    els.arena.appendChild(el("div", { className: "vmatch-grid" }, leftCol, rightCol));
  }

  // ---- MODE 4 & 5: Gõ từ vựng & Nghe viết ----
  function renderTypingDictationView(card, modeTitle, isDictation) {
    const sess = state.session;
    const timerBadge = el("span", { className: "vocab-timer-badge" }, "30s");
    let timerCtrl = { pause: () => {}, resume: () => {} };
    let lastOutcome = null;

    const extraCtrl = isDictation
      ? el(
          "button",
          {
            type: "button",
            className: "btn btn-secondary btn-sm",
            onClick: () => {
              sess.dictationRate = sess.dictationRate === 1 ? 0.75 : 1;
              renderArenaCard();
            },
          },
          `Tốc độ: ${sess.dictationRate}x (Ctrl+H)`
        )
      : null;

    const hintEl = el("div", { className: "vtype-hint" }, card.hints_disabled ? "Cấp độ SRS cao — Đã tắt gợi ý" : "Chưa dùng gợi ý");
    const exampleEl = el("p", { className: "vtype-example", hidden: true }, card.example || "Từ này chưa có câu ví dụ.");
    const inputEl = el("input", {
      type: "text",
      className: "vocab-input vtype-input",
      placeholder: isDictation ? "Gõ từ bạn nghe được..." : "Gõ từ tiếng Anh...",
      autocomplete: "off",
      spellcheck: "false",
    });
    const feedbackEl = el("div", { className: "vquiz-feedback", hidden: true });
    const btnNext = el("button", { type: "button", className: "btn btn-primary", hidden: true, onClick: advanceOrFinish }, sess.index + 1 < sess.total ? "Câu tiếp theo →" : "Xem tổng kết");

    const promptHeader = el("div");
    const renderPromptHeader = () => {
      clearEl(promptHeader);
      promptHeader.className = isDictation ? "vdict-hero" : "vquiz-prompt";
      if (isDictation) {
        promptHeader.appendChild(
          el(
            "button",
            {
              type: "button",
              className: "vdict-play-btn",
              onClick: () => speakText(card.word, sess.dictationRate),
            },
            "🔊 Nghe phát âm (Ctrl+X)"
          )
        );
        promptHeader.appendChild(el("p", { className: "vocab-muted-note" }, "Nghe và gõ từ tiếng Anh"));
        if (card.pos) promptHeader.appendChild(el("span", { className: "badge badge-muted" }, card.pos));
        if (!hasSpeechSupport()) {
          promptHeader.appendChild(
            el("p", { className: "badge badge-warn" }, `Trình duyệt không hỗ trợ giọng đọc TTS — gợi ý nghĩa: ${card.meaning}`)
          );
        }
      } else {
        promptHeader.appendChild(el("span", { className: "badge badge-primary" }, "Nhìn nghĩa tiếng Việt và gõ từ tiếng Anh"));
        promptHeader.appendChild(el("div", { className: "vquiz-big-word" }, card.meaning));
        promptHeader.appendChild(
          el(
            "div",
            { className: "vquiz-meta-row" },
            card.pos ? el("span", { className: "badge badge-muted" }, card.pos) : null,
            el("button", { type: "button", className: "vocab-speak-btn", title: "Nghe phát âm (Ctrl+X)", onClick: () => speakText(card.word) }, "🔊")
          )
        );
      }
    };
    renderPromptHeader();

    const renderTypingFeedback = (isCorrect, timedOut, typedRaw) => {
      clearEl(feedbackEl);
      feedbackEl.className = `vquiz-feedback ${isCorrect ? "is-ok" : "is-wrong"}`;
      feedbackEl.appendChild(
        el(
          "strong",
          null,
          timedOut
            ? `⏱ Hết giờ! Đáp án: ${card.word} (${card.meaning})`
            : isCorrect
            ? `✓ Chính xác! ${card.word} — ${card.meaning}`
            : `✕ Chưa đúng (bạn gõ: "${typedRaw || "trống"}"). Đáp án: ${card.word} — ${card.meaning}`
        )
      );
      if (card.phonetic) feedbackEl.appendChild(el("div", { className: "vocab-phonetic" }, card.phonetic));
      if (card.example) feedbackEl.appendChild(el("p", null, `Ví dụ: ${card.example}`));
    };

    const editBtn = el(
      "button",
      {
        type: "button",
        className: "btn btn-secondary btn-sm",
        title: "Sửa nghĩa hoặc thông tin từ đang học",
        onClick: () =>
          openArenaEditWordModal(card, {
            timerCtrl,
            onAfterSave: () => {
              renderPromptHeader();
              if (sess.showExample) {
                const safeEx = card.example ? card.example.replace(new RegExp(card.word.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"), "gi"), "______") : "Chưa có câu ví dụ.";
                exampleEl.textContent = `Ví dụ: ${safeEx}`;
              }
              if (sess.answeredCurrent && lastOutcome) {
                renderTypingFeedback(lastOutcome.isCorrect, lastOutcome.timedOut, lastOutcome.typedRaw);
              } else {
                timerCtrl.resume();
                inputEl.focus();
              }
            },
            onCancel: () => {
              if (!sess.answeredCurrent) {
                timerCtrl.resume();
                inputEl.focus();
              }
            },
          }),
      },
      "✎ Sửa nghĩa"
    );

    els.arena.appendChild(
      buildArenaHeader(
        modeTitle,
        `Câu ${sess.index + 1} / ${sess.total}`,
        el("div", { className: "vocab-inline-flex" }, editBtn, extraCtrl, timerBadge)
      )
    );

    const revealHint = () => {
      if (card.hints_disabled || sess.answeredCurrent) return;
      if (sess.hintLevel >= 3) return;
      sess.hintLevel += 1;
      const letters = card.word.split("");
      const revealCount = Math.min(letters.length, Math.max(1, Math.ceil((letters.length * sess.hintLevel) / 4)));
      const masked = letters
        .map((ch, idx) => (ch === " " ? "   " : idx < revealCount || !/[a-zA-Z0-9]/.test(ch) ? ch : "_"))
        .join(" ");
      hintEl.textContent = `Gợi ý (${sess.hintLevel}/3): ${masked}`;
      btnHint.textContent = `Gợi ý (${3 - sess.hintLevel})`;
      if (sess.hintLevel >= 3) btnHint.disabled = true;
    };

    const btnHint = el(
      "button",
      {
        type: "button",
        className: "btn btn-secondary btn-sm",
        disabled: Boolean(card.hints_disabled),
        onClick: revealHint,
      },
      card.hints_disabled ? "Gợi ý 🔒" : "Gợi ý (3) · Ctrl+Space"
    );

    const btnExample = el(
      "button",
      {
        type: "button",
        className: "btn btn-secondary btn-sm",
        onClick: () => {
          sess.showExample = !sess.showExample;
          if (sess.showExample) {
            const safeEx = card.example ? card.example.replace(new RegExp(card.word.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"), "gi"), "______") : "Chưa có câu ví dụ.";
            exampleEl.textContent = `Ví dụ: ${safeEx}`;
          }
          setVisible(exampleEl, sess.showExample);
        },
      },
      "Xem ví dụ (Ctrl+E)"
    );

    const checkAnswer = (timedOut = false) => {
      if (sess.answeredCurrent) return;
      sess.answeredCurrent = true;
      timerCtrl.pause();
      const typedRaw = inputEl.value.trim();
      const userNorm = normalizeAnswer(inputEl.value);
      const targetNorm = normalizeAnswer(card.word);
      const isCorrect = !timedOut && userNorm === targetNorm;
      lastOutcome = { isCorrect, timedOut, typedRaw };
      playTone(isCorrect ? "correct" : "wrong");
      recordCardResult(card.word_id, isCorrect);
      inputEl.disabled = true;

      renderTypingFeedback(isCorrect, timedOut, typedRaw);
      setVisible(feedbackEl, true);
      setVisible(btnNext, true);
      speakText(card.word, sess.dictationRate);
      if (isCorrect) scheduleAutoAdvance();
    };

    const form = el(
      "form",
      {
        className: "vtype-form",
        onSubmit: (e) => {
          e.preventDefault();
          if (sess.answeredCurrent) advanceOrFinish();
          else checkAnswer(false);
        },
      },
      inputEl,
      el(
        "div",
        { className: "vtype-actions" },
        btnExample,
        btnHint,
        el("button", { type: "submit", className: "btn btn-primary" }, "Kiểm tra (Enter)")
      )
    );

    els.arena.appendChild(
      el("div", { className: "vquiz-card" }, promptHeader, hintEl, exampleEl, form, feedbackEl, el("div", { className: "vquiz-footer" }, btnNext))
    );
    inputEl.focus();

    if (isDictation) speakText(card.word, sess.dictationRate);
    timerCtrl = startQuestionCountdown(timerBadge, () => checkAnswer(true));

    state.keyHandler = (e) => {
      if (els.modalBackdrop && !els.modalBackdrop.hidden) return;
      if (e.ctrlKey && e.code === "Space") {
        e.preventDefault();
        revealHint();
      } else if (e.ctrlKey && e.key.toLowerCase() === "e") {
        e.preventDefault();
        btnExample.click();
      } else if (e.ctrlKey && e.key.toLowerCase() === "x") {
        e.preventDefault();
        speakText(card.word, sess.dictationRate);
      } else if (isDictation && e.ctrlKey && e.key.toLowerCase() === "h") {
        e.preventDefault();
        sess.dictationRate = sess.dictationRate === 1 ? 0.75 : 1;
        renderArenaCard();
      } else if (sess.answeredCurrent && e.key === "Enter") {
        e.preventDefault();
        advanceOrFinish();
      }
    };
    window.addEventListener("keydown", state.keyHandler);
  }

  // ---- MODE 6B: Bắn thiên thạch (Meteor Arcade) ----
  function initMeteorSession() {
    if (!els.arena || !state.session) return;
    stopArenaTimers();
    clearEl(els.arena);
    const sess = state.session;
    const ms = {
      hearts: 5,
      speed: 28, // px per second
      queueIdx: 0,
      destroyed: 0,
      active: [],
      lastTs: 0,
      spawnCooldown: 0,
    };
    sess.meteorState = ms;

    const heartsEl = el("span", { className: "vmeteor-hearts" }, "❤️❤️❤️❤️❤️");
    const scoreEl = el("span", { className: "badge badge-ok" }, `0 / ${sess.total}`);
    const speedBtns = [
      ["🐢 Chậm", 20],
      ["🚶 Vừa", 32],
      ["🚀 Nhanh", 48],
    ].map(([lbl, spd]) =>
      el(
        "button",
        {
          type: "button",
          className: `filter-btn${spd === 32 ? " active" : ""}`,
          onClick: (e) => {
            ms.speed = spd;
            for (const b of e.target.parentElement.querySelectorAll(".filter-btn")) b.classList.remove("active");
            e.target.classList.add("active");
          },
        },
        lbl
      )
    );

    els.arena.appendChild(
      buildArenaHeader("☄️ Bắn thiên thạch", `Tiêu diệt ${sess.total} từ`, el("div", { className: "vocab-inline-flex" }, heartsEl, scoreEl))
    );

    const stage = el("div", { className: "vmeteor-stage" });
    const inp = el("input", {
      type: "text",
      className: "vocab-input vtype-input",
      placeholder: "Gõ từ tiếng Anh của thiên thạch đang rơi rồi nhấn Enter...",
      autocomplete: "off",
      spellcheck: "false",
    });

    const spawnMeteor = () => {
      if (ms.queueIdx >= sess.cards.length) return;
      const card = sess.cards[ms.queueIdx++];
      const laneLeft = 8 + Math.floor(Math.random() * 62);
      const node = el(
        "div",
        { className: "vmeteor-item", style: { left: `${laneLeft}%`, top: "0px" } },
        el("div", { className: "vmeteor-meaning" }, `☄️ ${card.meaning}`),
        el("div", { className: "vmeteor-mask" }, card.masked_hint)
      );
      stage.appendChild(node);
      ms.active.push({ card, y: 0, node });
    };

    const endMeteor = () => {
      stopArenaTimers();
      for (const rem of ms.active) {
        recordCardResult(rem.card.word_id, false);
      }
      finishAndSubmitSession();
    };

    const form = el(
      "form",
      {
        className: "vmeteor-controls",
        onSubmit: (e) => {
          e.preventDefault();
          const typed = normalizeAnswer(inp.value);
          if (!typed) return;
          const hitIdx = ms.active.findIndex((m) => normalizeAnswer(m.card.word) === typed);
          if (hitIdx >= 0) {
            const [hit] = ms.active.splice(hitIdx, 1);
            hit.node.remove();
            playTone("correct");
            speakText(hit.card.word);
            recordCardResult(hit.card.word_id, true);
            ms.destroyed += 1;
            scoreEl.textContent = `${ms.destroyed} / ${sess.total}`;
            inp.value = "";
            if (ms.queueIdx >= sess.cards.length && ms.active.length === 0) {
              endMeteor();
            }
          } else {
            playTone("wrong");
            inp.classList.add("is-shake");
            window.setTimeout(() => inp.classList.remove("is-shake"), 300);
          }
        },
      },
      el("div", { className: "vocab-filter-pills" }, speedBtns),
      inp,
      el("button", { type: "submit", className: "btn btn-primary" }, "Bắn (Enter)")
    );

    els.arena.appendChild(stage);
    els.arena.appendChild(form);
    inp.focus();

    spawnMeteor();

    const tick = (ts) => {
      if (!state.arenaActive || !state.session || state.session.meteorState !== ms) return;
      if (!ms.lastTs) ms.lastTs = ts;
      const dtSec = Math.min(0.1, (ts - ms.lastTs) / 1000);
      ms.lastTs = ts;

      ms.spawnCooldown -= dtSec;
      if (ms.spawnCooldown <= 0 && ms.active.length < 3 && ms.queueIdx < sess.cards.length) {
        spawnMeteor();
        ms.spawnCooldown = 3.2;
      }

      const maxH = Math.max(240, stage.clientHeight - 72);
      for (let i = ms.active.length - 1; i >= 0; i -= 1) {
        const m = ms.active[i];
        m.y += ms.speed * dtSec;
        m.node.style.top = `${Math.round(m.y)}px`;
        if (m.y >= maxH) {
          m.node.remove();
          ms.active.splice(i, 1);
          ms.hearts -= 1;
          playTone("wrong");
          recordCardResult(m.card.word_id, false);
          heartsEl.textContent = "❤️".repeat(Math.max(0, ms.hearts)) + "🖤".repeat(Math.max(0, 5 - ms.hearts));
          if (ms.hearts <= 0) {
            endMeteor();
            return;
          }
        }
      }

      if (ms.queueIdx >= sess.cards.length && ms.active.length === 0) {
        endMeteor();
        return;
      }
      state.meteorRafId = window.requestAnimationFrame(tick);
    };
    state.meteorRafId = window.requestAnimationFrame(tick);
  }

  // ---- End-of-Session Submit & Summary ----
  async function finishAndSubmitSession() {
    stopArenaTimers();
    if (!els.arena || !state.session) return;
    const sess = state.session;
    sess.finished = true;

    const results = [];
    for (const c of sess.cards) {
      const rec = sess.resultsMap.get(c.word_id);
      if (rec) results.push(rec);
    }
    if (!results.length) {
      exitArena(false);
      return;
    }

    const durationSec = Math.max(1, Math.round((Date.now() - sess.startedAtMs) / 1000));
    clearEl(els.arena);
    els.arena.appendChild(el("div", { className: "vocab-empty-box" }, "Đang lưu kết quả và cập nhật SRS..."));

    try {
      const summary = await apiJson("/api/vocab/session/submit", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          mode: sess.mode,
          submode: sess.submode || "",
          set_id: sess.set_id || "all",
          duration_seconds: durationSec,
          results,
        }),
      });
      await refreshOverview(true);
      renderSessionSummary(summary);
      if (typeof window !== "undefined" && typeof window.dispatchEvent === "function" && typeof CustomEvent === "function") {
        window.dispatchEvent(new CustomEvent("toeic:vocabSubmitted", { detail: summary }));
      }
    } catch (err) {
      clearEl(els.arena);
      els.arena.appendChild(
        el(
          "div",
          { className: "panel-card" },
          el("strong", null, `Lỗi lưu kết quả: ${err.message}`),
          el("div", { style: { marginTop: "12px" } }, el("button", { type: "button", className: "btn btn-primary", onClick: () => exitArena(false) }, "Quay lại"))
        )
      );
    }
  }

  function renderSessionSummary(summary) {
    if (!els.arena) return;
    clearEl(els.arena);
    const s = summary.session;
    const items = summary.items || [];
    const wrongIds = s.wrong_word_ids || [];

    const cardMap = new Map(
      ((state.session && state.session.cards) || []).map((c) => [c.word_id, c])
    );

    const rows = items.map((it) => {
      const wordStrong = el("strong", null, it.word);
      const meaningTd = el("td", null, it.meaning);
      const editRowBtn = el(
        "button",
        {
          type: "button",
          className: "btn btn-secondary btn-sm",
          title: "Sửa nghĩa hoặc thông tin từ này",
          onClick: () => {
            const orig = cardMap.get(it.word_id) || {};
            const wordObj = {
              id: it.word_id,
              set_id: it.set_id || orig.set_id || (s.set_id && s.set_id !== "all" ? s.set_id : AUTO_PRACTICE_SET_ID),
              word: it.word || orig.word || "",
              meaning: it.meaning || orig.meaning || "",
              phonetic: it.phonetic !== undefined ? it.phonetic : orig.phonetic || "",
              pos: it.pos !== undefined ? it.pos : orig.pos || "",
              example: it.example !== undefined ? it.example : orig.example || "",
              note: it.note !== undefined ? it.note : orig.note || "",
            };
            openWordModal(wordObj, wordObj.set_id, {
              title: "Sửa nghĩa từ vựng",
              focusField: "meaning",
              silentRefresh: true,
              onSaved: (saved) => {
                it.word = saved.word ?? it.word;
                it.meaning = saved.meaning ?? it.meaning;
                it.phonetic = saved.phonetic ?? it.phonetic;
                it.pos = saved.pos ?? it.pos;
                it.example = saved.example ?? it.example;
                it.note = saved.note ?? it.note;
                if (saved.set_id) it.set_id = saved.set_id;
                wordStrong.textContent = it.word;
                meaningTd.textContent = it.meaning;
              },
            });
          },
        },
        "✎ Sửa"
      );
      return el(
        "tr",
        null,
        el("td", null, wordStrong),
        meaningTd,
        el("td", null, el("span", { className: `badge ${it.is_correct ? "badge-ok" : "badge-warn"}` }, it.is_correct ? "Đúng" : "Cần ôn lại")),
        el("td", null, `Lv ${it.prev_level} → Lv ${it.new_level}`),
        el("td", null, editRowBtn)
      );
    });

    els.arena.appendChild(
      el(
        "div",
        { className: "panel-card vocab-summary-card" },
        el("h2", null, `Hoàn thành phiên ${MODE_LABELS[s.mode] || s.mode}!`),
        el(
          "div",
          { className: "vocab-summary-metrics" },
          el("div", { className: "vocab-metric-box" }, el("span", null, "Chính xác"), el("strong", null, `${s.accuracy_pct}%`)),
          el("div", { className: "vocab-metric-box" }, el("span", null, "Đúng / Tổng"), el("strong", null, `${s.correct_count}/${s.total}`)),
          el("div", { className: "vocab-metric-box" }, el("span", null, "Thời gian"), el("strong", null, formatSec(s.duration_seconds))),
          el("div", { className: "vocab-metric-box" }, el("span", null, "Chuỗi học"), el("strong", null, `🔥 ${summary.profile.streak_days} ngày`))
        ),
        el(
          "div",
          { className: "vocab-summary-actions" },
          wrongIds.length
            ? el(
                "button",
                {
                  type: "button",
                  className: "btn btn-primary",
                  onClick: () => launchPracticeSession("flashcard", { word_ids: wrongIds }),
                },
                `Ôn ngay ${wrongIds.length} từ sai`
              )
            : null,
          el(
            "button",
            {
              type: "button",
              className: "btn btn-secondary",
              onClick: () => exitArena(false),
            },
            "Quay lại Học từ vựng"
          )
        ),
        el(
          "div",
          { className: "table-wrap" },
          el(
            "table",
            { className: "vocab-table" },
            el("thead", null, el("tr", null, el("th", null, "Từ vựng"), el("th", null, "Nghĩa"), el("th", null, "Kết quả"), el("th", null, "Cập nhật SRS"), el("th", null, "Sửa"))),
            el("tbody", null, rows)
          )
        )
      )
    );
  }

  // ---------------------------------------------------------------------------
  // Auto-Add New Words While Practicing TOEIC
  // Flow 1: Highlight / Select any English word/phrase in Quiz, Docs, or Sources
  // Flow 2: Auto-extract & auto-add from wrong answers on `toeic:quizGraded`
  // ---------------------------------------------------------------------------

  const MAX_HIGHLIGHT_TRANSLATE_LEN = 300;
  const MAX_VOCAB_WORD_LEN = 140;

  function isSelectableHighlightNode(node) {
    const target = node && node.nodeType === 3 ? node.parentElement : node;
    if (!target || typeof target.closest !== "function") return false;
    if (
      target.closest(
        'input, textarea, select, option, [contenteditable="true"], [contenteditable=""], #vocab-selection-bar, #vocab-quick-add-popover, #vocab-toast, #app-sync-toast, header.topbar'
      )
    ) {
      return false;
    }
    return true;
  }

  function cleanHighlightedText(raw) {
    const collapsed = String(raw || "")
      .replace(/\s+/g, " ")
      .trim()
      .replace(/^[\s.,!?;:"'()\[\]{}<>«»“”‘’•·–—-]+|[\s.,!?;:"'()\[\]{}<>«»“”‘’•·–—-]+$/g, "")
      .trim();
    if (!collapsed || collapsed.length < 2 || collapsed.length > MAX_HIGHLIGHT_TRANSLATE_LEN) {
      return "";
    }
    let hasLetters = false;
    try {
      hasLetters = /\p{L}{2,}/u.test(collapsed);
    } catch {
      hasLetters = /[A-Za-zÀ-ỹ]{2,}/.test(collapsed);
    }
    return hasLetters ? collapsed : "";
  }

  function extractSentenceAroundSelection(sel) {
    try {
      const anchor = sel.anchorNode;
      if (!anchor) return "";
      const baseEl = anchor.nodeType === 3 ? anchor.parentElement : anchor;
      const block =
        baseEl && typeof baseEl.closest === "function"
          ? baseEl.closest("p, li, .question-stem, .option-text, .option-label, .explanation-box, td, .vfc-example, .sr-item-stem")
          : null;
      const full = (block ? block.textContent : anchor.textContent || "").replace(/\s+/g, " ").trim();
      if (!full) return "";
      return full.length > 260 ? full.slice(0, 257) + "..." : full;
    } catch {
      return "";
    }
  }

  function isAndroidTouchViewport() {
    if (
      typeof window !== "undefined" &&
      window.TOEICBridge &&
      typeof window.TOEICBridge.isAndroidApp === "function" &&
      window.TOEICBridge.isAndroidApp()
    ) {
      return true;
    }
    return Boolean(typeof window !== "undefined" && window.innerWidth <= 680);
  }

  function positionFloatingBar(rect) {
    if (!els.selectionBar || !rect) return;
    const vw = Number(window.innerWidth) || 1024;
    const vh = Number(window.innerHeight) || 768;
    const barW = els.selectionBar.offsetWidth || 220;
    const barH = els.selectionBar.offsetHeight || 40;

    const centeredLeft = rect.left + (rect.width || 0) / 2 - barW / 2;
    const left = Math.max(10, Math.min(vw - barW - 10, centeredLeft));

    const preferBelow = isAndroidTouchViewport() || rect.top < 76;
    let top;
    if (preferBelow) {
      top = rect.bottom + 12;
      if (top + barH > vh - 12 && rect.top - barH - 10 >= 62) {
        top = rect.top - barH - 10;
      }
    } else {
      top = rect.top - barH - 10;
      if (top < 62) {
        top = rect.bottom + 12;
      }
    }
    top = Math.max(60, Math.min(vh - barH - 10, top));
    els.selectionBar.style.left = `${Math.round(left)}px`;
    els.selectionBar.style.top = `${Math.round(top)}px`;
  }

  function positionQuickPopover(rect) {
    if (!els.quickAddPopover || !rect) return;
    const vw = Number(window.innerWidth) || 1024;
    const vh = Number(window.innerHeight) || 768;
    const popW = Math.min(372, Math.max(240, vw - 24));
    const popH = els.quickAddPopover.offsetHeight || 320;

    const left = Math.max(12, Math.min(vw - popW - 12, rect.left));
    let top = rect.bottom + 12;
    if (top + popH > vh - 16 && rect.top - popH - 12 >= 64) {
      top = rect.top - popH - 12;
    }
    top = Math.max(64, Math.min(Math.max(64, vh - popH - 16), top));
    els.quickAddPopover.style.left = `${Math.round(left)}px`;
    els.quickAddPopover.style.top = `${Math.round(top)}px`;
  }

  function clearSelectionTimer() {
    if (state.selectionTimerId) {
      window.clearTimeout(state.selectionTimerId);
      state.selectionTimerId = null;
    }
  }

  function hideSelectionBar() {
    if (els.selectionBar) setVisible(els.selectionBar, false);
  }

  function hideSelectionQuickAdd() {
    clearSelectionTimer();
    state.translateReqSeq += 1;
    hideSelectionBar();
    if (els.quickAddPopover) setVisible(els.quickAddPopover, false);
  }

  function scheduleSelectionCheck(delayMs) {
    clearSelectionTimer();
    state.selectionTimerId = window.setTimeout(() => {
      state.selectionTimerId = null;
      handleSelectionChange();
    }, delayMs);
  }

  function handleSelectionChange() {
    if (!els.selectionBar) return;
    const sel = window.getSelection ? window.getSelection() : null;
    if (!sel || sel.isCollapsed || sel.rangeCount === 0) {
      hideSelectionBar();
      return;
    }
    if (!isSelectableHighlightNode(sel.anchorNode)) {
      hideSelectionBar();
      return;
    }
    if (sel.focusNode && !isSelectableHighlightNode(sel.focusNode)) {
      hideSelectionBar();
      return;
    }

    const cleaned = cleanHighlightedText(sel.toString());
    if (!cleaned) {
      hideSelectionBar();
      return;
    }

    let rect = null;
    try {
      rect = sel.getRangeAt(0).getBoundingClientRect();
    } catch {
      rect = null;
    }
    if (!rect || (rect.width === 0 && rect.height === 0)) {
      hideSelectionBar();
      return;
    }

    state.pendingSelection = {
      word: cleaned,
      example: extractSentenceAroundSelection(sel),
      rect: {
        left: Number(rect.left) || 0,
        top: Number(rect.top) || 0,
        right: Number(rect.right) || 0,
        bottom: Number(rect.bottom) || 0,
        width: Number(rect.width) || 0,
        height: Number(rect.height) || 0,
      },
    };

    setVisible(els.selectionBar, true);
    positionFloatingBar(state.pendingSelection.rect);
  }

  async function requestTranslation(text) {
    return apiJson("/api/vocab/translate", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ text }),
    });
  }

  function deriveVocabDraft(picked, tr) {
    const rawWord = String((picked && picked.word) || "").trim();
    const exampleFromContext = String((picked && picked.example) || "").trim();
    if (tr && tr.translated && tr.source_lang === "vi" && tr.target_lang === "en" && tr.translation) {
      return {
        word: String(tr.translation).trim().slice(0, MAX_VOCAB_WORD_LEN),
        meaning: rawWord,
        phonetic: String(tr.phonetic || "").trim(),
        pos: String(tr.pos || "").trim(),
        example: exampleFromContext || String(tr.example || "").trim(),
      };
    }
    const existing = tr && tr.existing_word ? tr.existing_word : null;
    const firstSugg = tr && Array.isArray(tr.suggestions) && tr.suggestions[0] ? tr.suggestions[0] : null;
    return {
      word: rawWord.slice(0, MAX_VOCAB_WORD_LEN),
      meaning: String((tr && tr.translated && tr.translation) || (existing && existing.meaning) || (firstSugg && firstSugg.meaning) || "").trim(),
      phonetic: String((tr && tr.phonetic) || (existing && existing.phonetic) || (firstSugg && firstSugg.phonetic) || "").trim(),
      pos: String((tr && tr.pos) || (existing && existing.pos) || (firstSugg && firstSugg.pos) || "").trim(),
      example: exampleFromContext || String((tr && tr.example) || (existing && existing.example) || (firstSugg && firstSugg.example) || "").trim(),
    };
  }

  function renderTranslationPopoverBody(picked, tr, isLoading, errMessage) {
    const reqWord = picked.word;
    const dirLabel = tr
      ? `${String(tr.source_lang || "en").toUpperCase()} → ${String(tr.target_lang || "vi").toUpperCase()}`
      : isLoading
        ? "Đang dịch..."
        : "Dịch nhanh";

    const speakTarget =
      tr && tr.source_lang === "vi" && tr.target_lang === "en" && tr.translation
        ? tr.translation
        : reqWord;

    const nodes = [
      el(
        "div",
        { className: "vocab-modal-header" },
        el(
          "div",
          { className: "vocab-tr-head-left" },
          el("strong", null, "Dịch nhanh"),
          el("span", { className: "vocab-tr-lang-pill" }, dirLabel)
        ),
        el("button", { type: "button", className: "btn btn-secondary btn-sm", onClick: hideSelectionQuickAdd, "aria-label": "Đóng" }, "×")
      ),
      el(
        "div",
        { className: "vocab-tr-word-row" },
        el(
          "div",
          { className: "vocab-tr-term-block" },
          el("div", { className: "vocab-tr-term" }, reqWord),
          tr && (tr.phonetic || tr.pos)
            ? el(
                "div",
                { className: "vocab-tr-meta-row" },
                tr.phonetic ? el("span", { className: "vocab-tr-ipa" }, tr.phonetic) : null,
                tr.pos ? el("span", { className: "vocab-tr-pos" }, tr.pos) : null
              )
            : null
        ),
        hasSpeechSupport()
          ? el(
              "button",
              {
                type: "button",
                className: "vocab-tr-speak-btn",
                title: "Nghe phát âm",
                onClick: () => speakText(speakTarget),
              },
              "🔊 Nghe"
            )
          : null
      ),
    ];

    if (tr && tr.found_in_deck && tr.existing_word) {
      const ew = tr.existing_word;
      nodes.push(
        el(
          "div",
          { className: "badge badge-ok", style: { marginBottom: "10px", display: "inline-block" } },
          `✓ Đã có trong "${ew.set_title}" (${ew.mastered ? "Đã thuộc" : `Chưa thuộc · Lv${Number(ew.srs_level || 0)}`})`
        )
      );
    }

    if (isLoading) {
      nodes.push(el("div", { className: "vocab-tr-loading" }, "Đang tra nghĩa và phiên âm..."));
    } else if (errMessage) {
      nodes.push(
        el(
          "div",
          { className: "vocab-tr-offline-box" },
          `Không tra được bản dịch (${errMessage}). Bạn vẫn có thể bấm "+ Thêm vào từ mới" để tự nhập nghĩa.`
        )
      );
    } else if (tr) {
      if (tr.translated && tr.translation) {
        nodes.push(
          el(
            "div",
            { className: "vocab-tr-main-box" },
            el("div", { className: "vocab-tr-main-text" }, tr.translation)
          )
        );
      } else {
        nodes.push(
          el(
            "div",
            { className: "vocab-tr-offline-box" },
            tr.error || "Chưa có kết nối mạng và chưa có trong từ điển cục bộ. Bạn vẫn có thể thêm từ mới thủ công."
          )
        );
      }

      // Extra POS-grouped definitions when richer than single translation line
      const defs = Array.isArray(tr.definitions) ? tr.definitions : [];
      const hasExtraDefs =
        defs.length > 1 ||
        (defs.length === 1 && Array.isArray(defs[0].meanings) && defs[0].meanings.length > 1);
      if (hasExtraDefs) {
        nodes.push(
          el(
            "div",
            { className: "vocab-tr-defs" },
            defs.map((d) =>
              el(
                "div",
                { className: "vocab-tr-def-row" },
                d.pos ? el("span", { className: "vocab-tr-pos" }, d.pos) : null,
                el("span", null, Array.isArray(d.meanings) ? d.meanings.join(", ") : "")
              )
            )
          )
        );
      }

      if (Array.isArray(tr.english_definitions) && tr.english_definitions.length > 0) {
        const firstEn = tr.english_definitions[0];
        if (firstEn && firstEn.definition) {
          nodes.push(el("div", { className: "vocab-tr-en-def" }, firstEn.definition));
        }
      }

      if (!tr.translated && Array.isArray(tr.suggestions) && tr.suggestions.length > 0) {
        nodes.push(
          el(
            "div",
            { className: "vocab-tr-sugg-list" },
            tr.suggestions.slice(0, 3).map((s) =>
              el("div", { className: "vocab-tr-sugg-item" }, el("strong", null, s.word), ` — ${s.meaning}`)
            )
          )
        );
      }

      const showExample = picked.example && picked.example.toLowerCase() !== reqWord.toLowerCase();
      if (showExample) {
        nodes.push(el("div", { className: "vocab-tr-example" }, `“${picked.example}”`));
      }

      if (tr.source_label) {
        nodes.push(el("div", { className: "vocab-tr-source" }, `Nguồn: ${tr.source_label}`));
      }
    }

    const addBtnLabel =
      tr && tr.found_in_deck ? "+ Cập nhật / Lưu từ mới" : "+ Thêm vào từ mới";

    nodes.push(
      el(
        "div",
        { className: "vocab-modal-footer" },
        el("button", { type: "button", className: "btn btn-secondary btn-sm", onClick: hideSelectionQuickAdd }, "Đóng"),
        el(
          "button",
          {
            type: "button",
            className: "btn btn-primary btn-sm",
            onClick: () => openQuickAddPopover(tr || null, picked),
          },
          addBtnLabel
        )
      )
    );

    return el("div", { className: "vocab-quick-pop-inner" }, ...nodes);
  }

  async function openTranslatePopover(pickedOverride) {
    if (!els.quickAddPopover) return;
    const picked = pickedOverride || state.pendingSelection;
    if (!picked || !picked.word) return;
    clearSelectionTimer();
    hideSelectionBar();

    const reqId = ++state.translateReqSeq;
    clearEl(els.quickAddPopover);
    els.quickAddPopover.appendChild(renderTranslationPopoverBody(picked, null, true, ""));
    setVisible(els.quickAddPopover, true);
    positionQuickPopover(picked.rect);

    try {
      const tr = await requestTranslation(picked.word);
      if (reqId !== state.translateReqSeq || els.quickAddPopover.hidden) return;
      state.lastTranslation = { word: picked.word, data: tr };
      clearEl(els.quickAddPopover);
      els.quickAddPopover.appendChild(renderTranslationPopoverBody(picked, tr, false, ""));
      positionQuickPopover(picked.rect);
    } catch (err) {
      if (reqId !== state.translateReqSeq || els.quickAddPopover.hidden) return;
      clearEl(els.quickAddPopover);
      els.quickAddPopover.appendChild(
        renderTranslationPopoverBody(picked, null, false, (err && err.message) || "Lỗi kết nối")
      );
      positionQuickPopover(picked.rect);
    }
  }

  async function openQuickAddPopover(prefetchedTranslation = null, pickedOverride = null) {
    if (!els.quickAddPopover) return;
    const picked = pickedOverride || state.pendingSelection;
    if (!picked || !picked.word) return;
    clearSelectionTimer();
    hideSelectionBar();

    const reqId = ++state.translateReqSeq;
    if (!state.loaded) await refreshOverview(true);
    if (reqId !== state.translateReqSeq) return;

    const cachedTr =
      prefetchedTranslation ||
      (state.lastTranslation && state.lastTranslation.word === picked.word ? state.lastTranslation.data : null);

    const draft = deriveVocabDraft(picked, cachedTr);
    const sets = (state.overview && state.overview.sets) || [];

    let wordDirty = false;
    let meaningDirty = false;
    let phoneticDirty = false;
    let posDirty = false;

    const inpWord = el("input", {
      type: "text",
      className: "vocab-input",
      maxlength: String(MAX_VOCAB_WORD_LEN),
      value: draft.word,
      onInput: () => {
        wordDirty = true;
      },
    });
    const inpMeaning = el("input", {
      type: "text",
      className: "vocab-input",
      placeholder: cachedTr ? "Nhập nghĩa tiếng Việt..." : "Đang tự động dịch nghĩa...",
      value: draft.meaning,
      onInput: () => {
        meaningDirty = true;
      },
    });
    const inpPhon = el("input", {
      type: "text",
      className: "vocab-input",
      placeholder: "/IPA/",
      value: draft.phonetic,
      onInput: () => {
        phoneticDirty = true;
      },
    });
    const inpPos = el("input", {
      type: "text",
      className: "vocab-input",
      placeholder: "Loại từ",
      value: draft.pos,
      onInput: () => {
        posDirty = true;
      },
    });
    const inpEx = el("textarea", { className: "vocab-textarea", rows: "2" }, draft.example);
    const selSet = el(
      "select",
      { className: "select-input" },
      el("option", { value: AUTO_PRACTICE_SET_ID }, "✨ Từ mới khi làm bài (Mặc định)"),
      sets.filter((s) => s.id !== AUTO_PRACTICE_SET_ID).map((s) => el("option", { value: s.id }, `${s.emoji || "📚"} ${s.title}`))
    );

    const deckBadgeSlot = el("div");
    const autoHintSlot = el(
      "div",
      { className: "vocab-tr-hint-status" },
      cachedTr
        ? cachedTr.translated
          ? `Đã điền sẵn nghĩa từ ${cachedTr.source_label || "bản dịch"}.`
          : cachedTr.error || ""
        : "Đang tự động dịch nghĩa & phiên âm..."
    );

    function renderDeckBadge(trData) {
      clearEl(deckBadgeSlot);
      if (trData && trData.found_in_deck && trData.existing_word) {
        const ew = trData.existing_word;
        deckBadgeSlot.appendChild(
          el(
            "div",
            { className: "badge badge-ok", style: { marginBottom: "8px", display: "inline-block" } },
            `Đã có trong "${ew.set_title}" (${ew.mastered ? "Đã thuộc" : "Chưa thuộc"})`
          )
        );
      }
    }

    renderDeckBadge(cachedTr);

    clearEl(els.quickAddPopover);
    els.quickAddPopover.appendChild(
      el(
        "div",
        { className: "vocab-quick-pop-inner" },
        el(
          "div",
          { className: "vocab-modal-header" },
          el("strong", null, "Thêm từ mới để học"),
          el(
            "div",
            { className: "vocab-tr-footer-left" },
            el(
              "button",
              {
                type: "button",
                className: "btn btn-secondary btn-sm",
                title: "Xem bản dịch đầy đủ",
                onClick: () => openTranslatePopover({ ...picked, word: inpWord.value.trim() || picked.word }),
              },
              "🌐 Dịch"
            ),
            el("button", { type: "button", className: "btn btn-secondary btn-sm", onClick: hideSelectionQuickAdd, "aria-label": "Đóng" }, "×")
          )
        ),
        deckBadgeSlot,
        autoHintSlot,
        el(
          "div",
          { className: "vocab-form-grid" },
          el("label", { className: "vocab-field" }, el("span", null, "Từ / Cụm từ"), inpWord),
          el("label", { className: "vocab-field" }, el("span", null, "Nghĩa tiếng Việt"), inpMeaning),
          el(
            "div",
            { className: "vocab-two-col" },
            el("label", { className: "vocab-field" }, el("span", null, "Phiên âm"), inpPhon),
            el("label", { className: "vocab-field" }, el("span", null, "Loại từ"), inpPos)
          ),
          el("label", { className: "vocab-field" }, el("span", null, "Câu ví dụ ngữ cảnh"), inpEx),
          el("label", { className: "vocab-field" }, el("span", null, "Lưu vào bộ"), selSet)
        ),
        el(
          "div",
          { className: "vocab-modal-footer" },
          el(
            "div",
            { className: "vocab-tr-footer-left" },
            hasSpeechSupport()
              ? el(
                  "button",
                  {
                    type: "button",
                    className: "btn btn-secondary btn-sm",
                    title: "Nghe phát âm",
                    onClick: () => speakText(inpWord.value.trim() || picked.word),
                  },
                  "🔊 Nghe"
                )
              : null,
            el("button", { type: "button", className: "btn btn-secondary btn-sm", onClick: hideSelectionQuickAdd }, "Đóng")
          ),
          el(
            "button",
            {
              type: "button",
              className: "btn btn-primary btn-sm",
              onClick: async () => {
                const wordVal = inpWord.value.trim();
                if (!wordVal) {
                  showToast("Vui lòng nhập từ vựng cần lưu.", "err");
                  inpWord.focus();
                  return;
                }
                try {
                  const res = await apiJson("/api/vocab/quick-add", {
                    method: "POST",
                    headers: { "Content-Type": "application/json" },
                    body: JSON.stringify({
                      word: wordVal,
                      meaning: inpMeaning.value.trim(),
                      phonetic: inpPhon.value.trim(),
                      pos: inpPos.value.trim(),
                      example: inpEx.value.trim(),
                      set_id: selSet.value || AUTO_PRACTICE_SET_ID,
                    }),
                  });
                  hideSelectionQuickAdd();
                  await refreshOverview(true);
                  if (
                    typeof window !== "undefined" &&
                    typeof window.dispatchEvent === "function" &&
                    typeof CustomEvent === "function"
                  ) {
                    window.dispatchEvent(
                      new CustomEvent("toeic:vocabSubmitted", { detail: { action: "quick_add", word: res.word } })
                    );
                  }
                  showToast(
                    res.status === "added"
                      ? `Đã thêm "${res.word.word}" vào bộ từ mới để học!`
                      : `Đã cập nhật "${res.word.word}" trong bộ từ.`
                  );
                } catch (err) {
                  showToast(`Lỗi lưu từ: ${err.message}`, "err");
                }
              },
            },
            "Lưu để học"
          )
        )
      )
    );

    setVisible(els.quickAddPopover, true);
    positionQuickPopover(picked.rect);
    if (typeof inpMeaning.focus === "function") inpMeaning.focus();

    if (!cachedTr) {
      try {
        const tr = await requestTranslation(picked.word);
        if (reqId !== state.translateReqSeq || els.quickAddPopover.hidden) return;
        state.lastTranslation = { word: picked.word, data: tr };
        renderDeckBadge(tr);
        const autoDraft = deriveVocabDraft(picked, tr);
        if (!wordDirty && autoDraft.word) inpWord.value = autoDraft.word;
        if (!meaningDirty && !inpMeaning.value.trim() && autoDraft.meaning) inpMeaning.value = autoDraft.meaning;
        if (!phoneticDirty && !inpPhon.value.trim() && autoDraft.phonetic) inpPhon.value = autoDraft.phonetic;
        if (!posDirty && !inpPos.value.trim() && autoDraft.pos) inpPos.value = autoDraft.pos;
        if (!inpEx.value.trim() && autoDraft.example) inpEx.value = autoDraft.example;
        inpMeaning.placeholder = "Nhập nghĩa tiếng Việt...";
        autoHintSlot.textContent = tr.translated
          ? `Đã tự động điền từ ${tr.source_label || "bản dịch"}.`
          : tr.error || "Chưa dịch được tự động — bạn có thể nhập nghĩa thủ công.";
        positionQuickPopover(picked.rect);
      } catch {
        if (reqId !== state.translateReqSeq || els.quickAddPopover.hidden) return;
        inpMeaning.placeholder = "Nhập nghĩa tiếng Việt...";
        autoHintSlot.textContent = "Không tự dịch được lúc này — bạn có thể nhập nghĩa thủ công.";
      }
    }
  }

  async function handleQuizGradedAutoExtract(evt) {
    if (!els.quizVocabBanner) return;
    const detail = (evt && evt.detail) || {};
    const result = detail.result;
    const questions = Array.isArray(detail.questions) ? detail.questions : [];
    const gradedItems = (result && (result.results || result.items)) || [];
    const answeredItems = gradedItems.filter((it) => Boolean(it && (it.is_answered ?? it.chosen)));
    if (!answeredItems.length) return;

    const qMap = new Map(questions.map((q) => [q.qid, q]));
    const enriched = answeredItems.map((it) => {
      const q = qMap.get(it.qid) || {};
      return {
        qid: it.qid,
        is_correct: Boolean(it.is_correct),
        correct: it.correct || it.correct_answer || "",
        stem_html: q.stem_html || q.stem || "",
        explanation_html: it.explanation_html || "",
      };
    });

    const autoSave = els.chkAutoAdd ? els.chkAutoAdd.checked : true;

    try {
      const res = await apiJson("/api/vocab/auto-extract", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          items: enriched,
          auto_save: autoSave,
          include_correct: false,
        }),
      });
      renderQuizAutoExtractBanner(res, autoSave);
      if (res.auto_saved) await refreshOverview(true);
    } catch {
      // Non-blocking helper; never interfere with quiz results
    }
  }

  function renderQuizAutoExtractBanner(res, autoSave) {
    if (!els.quizVocabBanner) return;
    clearEl(els.quizVocabBanner);

    const added = res.added || [];
    const candidates = res.candidates || [];
    if (!added.length && !candidates.length) {
      setVisible(els.quizVocabBanner, false);
      return;
    }

    const openVocabPractice = () => {
      if (window.TOEICApp && typeof window.TOEICApp.switchTab === "function") {
        window.TOEICApp.switchTab("vocab");
      }
      window.setTimeout(() => {
        if (els.filterSet) els.filterSet.value = res.set_id || AUTO_PRACTICE_SET_ID;
        if (els.filterStatus) els.filterStatus.value = "unmastered";
        switchSubtab("practice");
        updateReadyBadge();
      }, 120);
    };

    if (autoSave && added.length > 0) {
      const chips = el(
        "div",
        { className: "vocab-auto-chips" },
        added.map((w) => {
          const chip = el(
            "span",
            { className: "vocab-auto-chip" },
            el("strong", null, w.word),
            ` — ${w.meaning}`,
            el(
              "button",
              {
                type: "button",
                className: "vocab-chip-del",
                title: "Hoàn tác (xóa từ này)",
                onClick: async () => {
                  await apiJson(`/api/vocab/words/${encodeURIComponent(w.id)}`, { method: "DELETE" });
                  chip.remove();
                  await refreshOverview(true);
                },
              },
              "×"
            )
          );
          return chip;
        })
      );

      els.quizVocabBanner.appendChild(
        el(
          "div",
          { className: "vocab-auto-banner-inner" },
          el(
            "div",
            { className: "vocab-auto-banner-head" },
            el("strong", null, `✨ Đã tự động thêm ${added.length} từ mới vào bộ "${res.set_title}"`),
            el("button", { type: "button", className: "btn btn-primary btn-sm", onClick: openVocabPractice }, "Luyện ngay →")
          ),
          chips
        )
      );
      setVisible(els.quizVocabBanner, true);
      return;
    }

    // Manual confirmation mode (autoSave OFF)
    const selectedSet = new Set(candidates.map((_, i) => i));
    const listWrap = el(
      "div",
      { className: "vocab-auto-chips" },
      candidates.map((c, idx) =>
        el(
          "label",
          { className: "vocab-auto-chip vocab-auto-chip-check" },
          el("input", {
            type: "checkbox",
            checked: true,
            onChange: (e) => {
              if (e.target.checked) selectedSet.add(idx);
              else selectedSet.delete(idx);
            },
          }),
          el("strong", null, c.word),
          ` — ${c.meaning}`
        )
      )
    );

    els.quizVocabBanner.appendChild(
      el(
        "div",
        { className: "vocab-auto-banner-inner" },
        el(
          "div",
          { className: "vocab-auto-banner-head" },
          el("strong", null, `💡 Phát hiện ${candidates.length} từ mới từ các câu sai`),
          el(
            "button",
            {
              type: "button",
              className: "btn btn-primary btn-sm",
              onClick: async () => {
                const chosen = candidates.filter((_, idx) => selectedSet.has(idx));
                if (!chosen.length) return;
                try {
                  for (const c of chosen) {
                    await apiJson("/api/vocab/quick-add", {
                      method: "POST",
                      headers: { "Content-Type": "application/json" },
                      body: JSON.stringify({ ...c, set_id: res.set_id || AUTO_PRACTICE_SET_ID }),
                    });
                  }
                  await refreshOverview(true);
                  showToast(`Đã thêm ${chosen.length} từ vào "${res.set_title}".`);
                  openVocabPractice();
                } catch (err) {
                  showToast(`Lỗi lưu từ: ${err.message}`, "err");
                }
              },
            },
            "Thêm các từ đã chọn"
          )
        ),
        listWrap
      )
    );
    setVisible(els.quizVocabBanner, true);
  }

  // ---------------------------------------------------------------------------
  // Event Binding & Lifecycle Bridge
  // ---------------------------------------------------------------------------

  function bindEvents() {
    if (els.vtabPractice) els.vtabPractice.addEventListener("click", () => switchSubtab("practice"));
    if (els.vtabMine) els.vtabMine.addEventListener("click", () => switchSubtab("mine"));
    if (els.vtabRoadmap) els.vtabRoadmap.addEventListener("click", () => switchSubtab("roadmap"));
    if (els.vtabSrs) els.vtabSrs.addEventListener("click", () => switchSubtab("srs"));

    for (const sel of [els.filterSet, els.filterStatus, els.filterOrder, els.filterCount]) {
      if (sel) sel.addEventListener("change", updateReadyBadge);
    }

    if (els.btnSettings) els.btnSettings.addEventListener("click", openSettingsModal);
    if (els.btnSoundToggle) {
      els.btnSoundToggle.addEventListener("click", async () => {
        const cur = getSettings();
        const nextEnabled = !cur.sound_effects;
        try {
          await apiJson("/api/vocab/settings", {
            method: "PUT",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ sound_effects: nextEnabled }),
          });
          await refreshOverview(true);
        } catch (err) {
          showToast(`Lỗi đổi âm thanh: ${err.message}`, "err");
        }
      });
    }

    if (els.modeGrid) {
      els.modeGrid.addEventListener("click", (evt) => {
        const btn = evt.target.closest("button[data-vmode]");
        if (!btn || btn.disabled) return;
        const mode = btn.dataset.vmode;
        if (mode === "quiz") openQuizSubmodePicker();
        else if (mode === "special") openSpecialSubmodePicker();
        else launchPracticeSession(mode);
      });
    }

    if (els.btnStartSrs) {
      els.btnStartSrs.addEventListener("click", () => launchPracticeSession("srs", { set_id: "all", count: 20 }));
    }
    if (els.btnOpenSrs) {
      els.btnOpenSrs.addEventListener("click", () => switchSubtab("srs"));
    }

    if (els.btnNewSet) els.btnNewSet.addEventListener("click", () => openSetModal(null));
    if (els.btnNewWord) els.btnNewWord.addEventListener("click", () => openWordModal(null, state.selectedSetId));
    if (els.btnOpenImport) els.btnOpenImport.addEventListener("click", () => openImportModal(state.selectedSetId));
    if (els.btnExportAll) {
      els.btnExportAll.addEventListener("click", () => {
        if (
          typeof window !== "undefined" &&
          window.TOEICBridge &&
          typeof window.TOEICBridge.exportUrlAsFile === "function"
        ) {
          window.TOEICBridge.exportUrlAsFile(
            "/api/vocab/export?format=csv",
            "toeic-vocab-all.csv",
            "text/csv"
          ).catch((err) => showToast(`Lỗi xuất CSV: ${err.message}`, "err"));
        } else {
          window.location.href = "/api/vocab/export?format=csv";
        }
      });
    }

    if (els.modalBackdrop) {
      els.modalBackdrop.addEventListener("click", (evt) => {
        if (evt.target === els.modalBackdrop) closeModal();
      });
    }

    if (els.chkAutoAdd) {
      els.chkAutoAdd.addEventListener("change", async () => {
        try {
          await apiJson("/api/vocab/settings", {
            method: "PUT",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ auto_add_on_submit: els.chkAutoAdd.checked }),
          });
        } catch {
          // Keep UI responsive
        }
      });
    }

    if (els.btnSelectionTranslate) {
      els.btnSelectionTranslate.addEventListener("mousedown", (e) => e.preventDefault());
      els.btnSelectionTranslate.addEventListener("click", () => openTranslatePopover());
    }
    if (els.btnSelectionAdd) {
      els.btnSelectionAdd.addEventListener("mousedown", (e) => e.preventDefault());
      els.btnSelectionAdd.addEventListener("click", () => openQuickAddPopover(null));
    }

    const isInsideFloatingUi = (target) => {
      if (!target) return false;
      const inPopover = Boolean(
        els.quickAddPopover &&
          typeof els.quickAddPopover.contains === "function" &&
          els.quickAddPopover.contains(target)
      );
      const inBar = Boolean(
        els.selectionBar &&
          typeof els.selectionBar.contains === "function" &&
          els.selectionBar.contains(target)
      );
      return inPopover || inBar;
    };

    document.addEventListener("mouseup", (evt) => {
      if (isInsideFloatingUi(evt && evt.target)) return;
      scheduleSelectionCheck(16);
    });
    document.addEventListener("keydown", (evt) => {
      if (evt && evt.key === "Escape") {
        if (els.modalBackdrop && !els.modalBackdrop.hidden) {
          evt.preventDefault();
          closeModal();
          return;
        }
        if (
          (els.quickAddPopover && !els.quickAddPopover.hidden) ||
          (els.selectionBar && !els.selectionBar.hidden)
        ) {
          evt.preventDefault();
          hideSelectionQuickAdd();
        }
      }
    });
    document.addEventListener("keyup", (evt) => {
      if (evt && evt.key === "Escape") return;
      if (isInsideFloatingUi(evt && evt.target)) return;
      scheduleSelectionCheck(30);
    });
    document.addEventListener("selectionchange", () => {
      scheduleSelectionCheck(180);
    });
    const outsideEvent = typeof window !== "undefined" && "PointerEvent" in window ? "pointerdown" : "mousedown";
    document.addEventListener(outsideEvent, (evt) => {
      if (els.quickAddPopover && !els.quickAddPopover.hidden && !isInsideFloatingUi(evt && evt.target)) {
        hideSelectionQuickAdd();
      }
    });
    window.addEventListener(
      "scroll",
      () => {
        if (els.selectionBar && !els.selectionBar.hidden) hideSelectionBar();
      },
      { passive: true }
    );
    window.addEventListener("resize", () => {
      if (els.selectionBar && !els.selectionBar.hidden) hideSelectionBar();
    });

    window.addEventListener("toeic:quizGraded", handleQuizGradedAutoExtract);
  }

  function onEnter() {
    if (!state.loaded) refreshOverview();
    else refreshOverview(true);
  }

  function onLeave() {
    stopArenaTimers();
  }

  function handleBack() {
    if (els.modalBackdrop && !els.modalBackdrop.hidden) {
      closeModal();
      return true;
    }
    if (els.quickAddPopover && !els.quickAddPopover.hidden) {
      hideSelectionQuickAdd();
      return true;
    }
    if (els.selectionBar && !els.selectionBar.hidden) {
      hideSelectionBar();
      return true;
    }
    if (els.arena && !els.arena.hidden) {
      exitArena(true);
      return true;
    }
    if (els.setDetail && !els.setDetail.hidden && state.selectedSetId) {
      state.selectedSetId = null;
      setVisible(els.setDetail, false);
      return true;
    }
    return false;
  }

  window.TOEICVocab = {
    onEnter,
    onLeave,
    handleBack,
    refreshOverview,
    launchPracticeSession,
    handleSelectionChange,
  };

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", () => {
      bindEvents();
      refreshOverview(true);
    });
  } else {
    bindEvents();
    refreshOverview(true);
  }
})();
