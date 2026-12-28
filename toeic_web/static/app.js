(() => {
  "use strict";

  const THEME_STORAGE_KEY = "toeic_theme";
  const AUTO_SYNC_STORAGE_KEY = "toeic_auto_sync";
  const DRAFT_PREFIX = "toeic_draft_";
  const MOBILE_BREAKPOINT_QUERY = "(max-width: 900px)";

  const els = {
    tabPacks: document.getElementById("tab-packs"),
    tabDone: document.getElementById("tab-done"),
    tabDoneBadge: document.getElementById("tab-done-badge"),
    tabVocab: document.getElementById("tab-vocab"),
    tabAnalytics: document.getElementById("tab-analytics"),
    tabSr: document.getElementById("tab-sr"),
    tabDocs: document.getElementById("tab-docs"),
    tabSources: document.getElementById("tab-sources"),
    btnTopbarSync: document.getElementById("btn-topbar-sync"),
    topbarSyncLabel: document.getElementById("topbar-sync-label"),
    appSyncToast: document.getElementById("app-sync-toast"),
    btnTheme: document.getElementById("btn-theme"),
    btnToggleSidebar: document.getElementById("btn-toggle-sidebar"),
    btnCloseSidebar: document.getElementById("btn-close-sidebar"),
    sidebarBackdrop: document.getElementById("sidebar-backdrop"),
    sidebar: document.getElementById("sidebar"),
    sidebarSearch: document.getElementById("sidebar-search"),
    sidebarList: document.getElementById("sidebar-list"),
    viewPacks: document.getElementById("view-packs"),
    viewDone: document.getElementById("view-done"),
    viewVocab: document.getElementById("view-vocab"),
    viewAnalytics: document.getElementById("view-analytics"),
    viewSr: document.getElementById("view-sr"),
    viewDocs: document.getElementById("view-docs"),
    viewSources: document.getElementById("view-sources"),
    packEmpty: document.getElementById("pack-empty"),
    btnEmptyOpenAnalytics: document.getElementById("btn-empty-open-analytics"),
    btnHomeOpenDone: document.getElementById("btn-home-open-done"),
    btnHomeQuickDrill: document.getElementById("btn-home-quick-drill"),
    homeQuickStatus: document.getElementById("home-quick-status"),
    homeWeakTopicsStrip: document.getElementById("home-weak-topics-strip"),
    homePartDrillParts: document.getElementById("home-part-drill-parts"),
    homePartDrillSizes: document.getElementById("home-part-drill-sizes"),
    homePartDrillPtypeWrap: document.getElementById("home-part-drill-ptype-wrap"),
    homePartDrillPtype: document.getElementById("home-part-drill-ptype"),
    homePartDrillNote: document.getElementById("home-part-drill-note"),
    btnHomeStartPartDrill: document.getElementById("btn-home-start-part-drill"),
    homePartDrillStatus: document.getElementById("home-part-drill-status"),
    btnDoneRefresh: document.getElementById("btn-done-refresh"),
    doneSummaryCards: document.getElementById("done-summary-cards"),
    doneWeakTopicsCard: document.getElementById("done-weak-topics-card"),
    doneWeakTopicsList: document.getElementById("done-weak-topics-list"),
    doneStatusTabs: document.getElementById("done-status-tabs"),
    donePartFilter: document.getElementById("done-part-filter"),
    doneTopicFilter: document.getElementById("done-topic-filter"),
    doneSortSelect: document.getElementById("done-sort-select"),
    doneSearchInput: document.getElementById("done-search-input"),
    chkDoneSelectAll: document.getElementById("chk-done-select-all"),
    doneRetryCount: document.getElementById("done-retry-count"),
    btnDoneRetryWrong: document.getElementById("btn-done-retry-wrong"),
    btnDoneRetryFiltered: document.getElementById("btn-done-retry-filtered"),
    btnDoneRetrySelected: document.getElementById("btn-done-retry-selected"),
    btnDoneClearSelection: document.getElementById("btn-done-clear-selection"),
    doneRetryStatus: document.getElementById("done-retry-status"),
    doneListMeta: document.getElementById("done-list-meta"),
    doneQuestionsList: document.getElementById("done-questions-list"),
    packCatalog: document.getElementById("pack-catalog"),
    packCatalogSummary: document.getElementById("pack-catalog-summary"),
    packCatalogSearch: document.getElementById("pack-catalog-search"),
    packStatusFilters: document.getElementById("pack-status-filters"),
    packCategoryFilters: document.getElementById("pack-category-filters"),
    packWorkspace: document.getElementById("pack-workspace"),
    btnBackPackCatalog: document.getElementById("btn-back-pack-catalog"),
    packTitle: document.getElementById("pack-title"),
    packMeta: document.getElementById("pack-meta"),
    quickDrillBanner: document.getElementById("quick-drill-banner"),
    sectionTabs: document.getElementById("section-tabs"),
    quizTimerLabel: document.getElementById("quiz-timer-label"),
    quizTimer: document.getElementById("quiz-timer"),
    btnTimerToggle: document.getElementById("btn-timer-toggle"),
    btnTimerReset: document.getElementById("btn-timer-reset"),
    answeredCount: document.getElementById("answered-count"),
    quizBody: document.getElementById("quiz-body"),
    quizNavigator: document.getElementById("quiz-navigator"),
    resultBanner: document.getElementById("result-banner"),
    quizVocabBanner: document.getElementById("quiz-vocab-banner"),
    resultRecommendations: document.getElementById("result-recommendations"),
    resultFilters: document.getElementById("result-filters"),
    btnSubmitQuiz: document.getElementById("btn-submit-quiz"),
    btnResetQuiz: document.getElementById("btn-reset-quiz"),
    btnLogSr: document.getElementById("btn-log-sr"),
    srLogStatus: document.getElementById("sr-log-status"),
    btnAnalyticsRefresh: document.getElementById("btn-analytics-refresh"),
    analyticsOverview: document.getElementById("analytics-overview"),
    qdTabByPart: document.getElementById("qd-tab-by-part"),
    qdTabByTime: document.getElementById("qd-tab-by-time"),
    qdPanelByPart: document.getElementById("qd-panel-by-part"),
    qdPanelByTime: document.getElementById("qd-panel-by-time"),
    analyticsWeakTopicsStrip: document.getElementById("analytics-weak-topics-strip"),
    analyticsPartDrillParts: document.getElementById("analytics-part-drill-parts"),
    analyticsPartDrillSizes: document.getElementById("analytics-part-drill-sizes"),
    analyticsPartDrillPtypeWrap: document.getElementById("analytics-part-drill-ptype-wrap"),
    analyticsPartDrillPtype: document.getElementById("analytics-part-drill-ptype"),
    analyticsPartDrillNote: document.getElementById("analytics-part-drill-note"),
    btnAnalyticsStartPartDrill: document.getElementById("btn-analytics-start-part-drill"),
    qdDurationGroup: document.getElementById("qd-duration-group"),
    qdModeSelect: document.getElementById("qd-mode-select"),
    btnStartQuickDrill: document.getElementById("btn-start-quick-drill"),
    qdLauncherStatus: document.getElementById("qd-launcher-status"),
    analyticsRecommendations: document.getElementById("analytics-recommendations"),
    analyticsPartTable: document.getElementById("analytics-part-table"),
    analyticsWeakTopics: document.getElementById("analytics-weak-topics"),
    analyticsStrongTopics: document.getElementById("analytics-strong-topics"),
    analyticsRecentSessions: document.getElementById("analytics-recent-sessions"),
    analyticsBackupCard: document.getElementById("analytics-backup-card"),
    btnBackupExport: document.getElementById("btn-backup-export"),
    btnBackupChoose: document.getElementById("btn-backup-choose"),
    inputBackupFile: document.getElementById("input-backup-file"),
    backupPreviewBox: document.getElementById("backup-preview-box"),
    backupStatus: document.getElementById("backup-status"),
    syncBadge: document.getElementById("sync-badge"),
    syncMetaLine: document.getElementById("sync-meta-line"),
    chkSyncAuto: document.getElementById("chk-sync-auto"),
    btnSyncNow: document.getElementById("btn-sync-now"),
    btnSyncToggleConfig: document.getElementById("btn-sync-toggle-config"),
    syncConfigPanel: document.getElementById("sync-config-panel"),
    inputSyncToken: document.getElementById("input-sync-token"),
    inputSyncDevice: document.getElementById("input-sync-device"),
    inputSyncGistId: document.getElementById("input-sync-gist-id"),
    btnSyncSave: document.getElementById("btn-sync-save"),
    btnSyncDisconnect: document.getElementById("btn-sync-disconnect"),
    syncStatus: document.getElementById("sync-status"),
    otaBadge: document.getElementById("ota-badge"),
    otaMetaLine: document.getElementById("ota-meta-line"),
    btnOtaCheck: document.getElementById("btn-ota-check"),
    btnOtaApply: document.getElementById("btn-ota-apply"),
    btnOtaRestart: document.getElementById("btn-ota-restart"),
    btnOtaRollback: document.getElementById("btn-ota-rollback"),
    otaStatus: document.getElementById("ota-status"),
    srSummaryCards: document.getElementById("sr-summary-cards"),
    srWeights: document.getElementById("sr-weights"),
    srPartFilter: document.getElementById("sr-part-filter"),
    btnSrRefresh: document.getElementById("btn-sr-refresh"),
    srDueList: document.getElementById("sr-due-list"),
    docTitle: document.getElementById("doc-title"),
    docToc: document.getElementById("doc-toc"),
    docContent: document.getElementById("doc-content"),
    sourcesList: document.getElementById("sources-list"),
    sourceFrameWrap: document.getElementById("source-frame-wrap"),
    sourceFrame: document.getElementById("source-frame"),
    sourceFrameTitle: document.getElementById("source-frame-title"),
    sourceOpenNew: document.getElementById("source-open-new"),
    sourceMdWrap: document.getElementById("source-md-wrap"),
    sourceMdTitle: document.getElementById("source-md-title"),
    sourceMdRaw: document.getElementById("source-md-raw"),
    sourceMdDownload: document.getElementById("source-md-download"),
    sourceMdToc: document.getElementById("source-md-toc"),
    sourceMdContent: document.getElementById("source-md-content"),
  };

  const state = {
    activeTab: "packs",
    searchQuery: "",
    catalogSearch: "",
    catalogCategory: "all",
    catalogStatusFilter: "all",
    packStatusInFlight: new Set(),

    packs: [],
    packsLoaded: false,
    packsError: null,
    currentPackId: null,
    currentPack: null,
    packCache: new Map(),
    activeSectionIndex: null,
    answers: {},
    timings: {},
    gradeResult: null,
    gradedSectionIndex: null,
    resultFilter: "all",
    srLoggedForCurrentGrade: false,

    timerSeconds: 0,
    timerRunning: false,
    timerIntervalId: null,
    lastActivityMs: null,

    isQuickDrill: false,
    quickDrillMeta: null,
    quickDrillInFlight: false,
    returnTabAfterWorkspace: "packs",
    doneLoaded: false,
    doneLoading: false,
    doneError: null,
    doneData: null,
    doneStatus: "all",
    donePart: "",
    doneTopicKey: "",
    doneSort: "recent",
    doneSearch: "",
    doneSelectedQids: new Set(),
    doneReqSeq: 0,
    doneDrillInFlight: false,
    doneSearchTimerId: null,
    countdownTotalSeconds: 0,
    qdDurationMinutes: 10,
    qdMode: "balanced",
    qdLauncherTab: "part",
    qdCatalog: null,
    qdPart: "Part 5",
    qdPartCount: 10,
    qdPartUnit: "questions",
    qdPassageType: "all",
    qdLastRequest: null,
    qdSeenByKey: new Map(),

    audioPlaybackRate: 1.0,
    audioActiveId: null,
    audioStopFn: null,
    audioRevealMap: new Map(),
    audioLoopMap: new Map(),
    audioPosMap: new Map(),
    etsAudioElements: new Map(),
    etsAudioSession: 0,
    fullAudioPosMap: new Map(),
    fullAudioIncludeDirections: true,
    p2AutoNext: false,
    part2GlobalBlind: true,
    activeFullAudioCtrl: null,
    p2InlineStarters: [],
    pendingBackupBundle: null,
    backupInFlight: false,
    syncConfig: null,
    syncInFlight: false,
    syncToastTimerId: null,
    autoSyncTimerId: null,
    autoSyncPendingWhileInFlight: false,
    lastSyncCompletedAtMs: 0,
    lastSyncAttemptAtMs: 0,
    otaStatusData: null,
    otaInFlight: false,

    analyticsLoaded: false,
    analyticsData: null,
    analyticsError: null,
    analyticsReqSeq: 0,

    srLoaded: false,
    srStatus: null,
    srDue: null,
    srReviewed: new Map(),

    docs: [],
    docsLoaded: false,
    docsError: null,
    currentDocId: null,
    docCache: new Map(),

    sources: [],
    sourcesLoaded: false,
    sourcesLoading: false,
    sourcesListReqSeq: 0,
    sourcesError: null,
    currentSourceId: null,
    sourceMdCache: new Map(),
    sourceReqSeq: 0,

    packReqSeq: 0,
    docReqSeq: 0,
    srReqSeq: 0,
  };

  // ---------------------------------------------------------------------------
  // Safe DOM, Storage, Formatting & API Helpers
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
            if (dVal !== null && dVal !== undefined) {
              node.dataset[dKey] = String(dVal);
            }
          }
        } else if (key === "style" && typeof val === "object") {
          for (const [sKey, sVal] of Object.entries(val)) {
            node.style[sKey] = String(sVal);
          }
        } else if (key.startsWith("on") && typeof val === "function") {
          node.addEventListener(key.slice(2).toLowerCase(), val);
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
          node.appendChild(
            item instanceof Node ? item : document.createTextNode(String(item))
          );
        }
      } else {
        node.appendChild(
          child instanceof Node ? child : document.createTextNode(String(child))
        );
      }
    }
    return node;
  }

  function clearEl(node) {
    if (!node) return;
    node.replaceChildren();
  }

  function setVisible(node, visible) {
    if (!node) return;
    node.hidden = !visible;
    node.classList.toggle("hidden", !visible);
    if (visible && node.style.display === "none") {
      node.style.display = "";
    }
  }

  function setViewVisible(node, active) {
    if (!node) return;
    node.hidden = !active;
    node.classList.toggle("active", active);
    node.classList.toggle("hidden", !active);
    if (active && node.style.display === "none") {
      node.style.display = "";
    }
  }

  /**
   * Mount ONLY trusted server-rendered HTML fields from the API contract:
   * intro_html, stem_html, option.html, context_html, explanation_html,
   * transcript_html, doc.html. Never pass raw user input here.
   */
  function mountTrustedHtml(container, trustedHtml) {
    if (!container) return;
    if (!trustedHtml || typeof trustedHtml !== "string") {
      clearEl(container);
      return;
    }
    container.innerHTML = trustedHtml;
  }

  function storageGet(key) {
    try {
      return window.localStorage.getItem(key);
    } catch (_err) {
      return null;
    }
  }

  function storageSet(key, value) {
    try {
      window.localStorage.setItem(key, value);
    } catch (_err) {
      // Ignore storage quota / privacy mode restrictions cleanly
    }
  }

  function storageRemove(key) {
    try {
      window.localStorage.removeItem(key);
    } catch (_err) {
      // Ignore storage errors cleanly
    }
  }

  function normalizeSearchText(str) {
    return String(str || "")
      .normalize("NFD")
      .replace(/[\u0300-\u036f]/g, "")
      .replace(/đ/g, "d")
      .replace(/Đ/g, "d")
      .toLowerCase()
      .trim();
  }

  function matchesSearch(fields, query) {
    const q = normalizeSearchText(query);
    if (!q) return true;
    const haystack = normalizeSearchText(fields.filter(Boolean).join(" "));
    return haystack.includes(q);
  }

  function formatDuration(totalSeconds) {
    const secs = Math.max(0, Math.floor(Number(totalSeconds) || 0));
    const hrs = Math.floor(secs / 3600);
    const mins = Math.floor((secs % 3600) / 60);
    const rem = secs % 60;
    const mm = String(mins).padStart(2, "0");
    const ss = String(rem).padStart(2, "0");
    if (hrs > 0) {
      return `${String(hrs).padStart(2, "0")}:${mm}:${ss}`;
    }
    return `${mm}:${ss}`;
  }

  function formatBytes(bytes) {
    const num = Number(bytes);
    if (!Number.isFinite(num) || num <= 0) return "";
    if (num < 1024) return `${num} B`;
    if (num < 1024 * 1024) return `${(num / 1024).toFixed(1)} KB`;
    return `${(num / (1024 * 1024)).toFixed(1)} MB`;
  }

  function isSafeUrl(url) {
    if (typeof url !== "string") return false;
    const trimmed = url.trim();
    return (
      (trimmed.startsWith("/") && !trimmed.startsWith("//")) ||
      trimmed.startsWith("http://") ||
      trimmed.startsWith("https://")
    );
  }

  async function fetchJson(url, options) {
    let response;
    try {
      response = await window.fetch(url, options);
    } catch (networkErr) {
      throw new Error(
        `Không thể kết nối máy chủ (${networkErr.message || "lỗi mạng"}).`
      );
    }

    let payload = null;
    const contentType = response.headers.get("content-type") || "";
    if (contentType.includes("application/json")) {
      try {
        payload = await response.json();
      } catch (_parseErr) {
        payload = null;
      }
    } else {
      const text = await response.text().catch(() => "");
      try {
        payload = text ? JSON.parse(text) : null;
      } catch (_parseErr) {
        payload = text ? { error: text } : null;
      }
    }

    if (!response.ok) {
      const detail =
        (payload && (payload.error || payload.detail || payload.message)) ||
        `HTTP ${response.status} ${response.statusText || ""}`.trim();
      throw new Error(String(detail));
    }

    return payload;
  }

  function createErrorBanner(message, onRetry) {
    const actions = [];
    if (typeof onRetry === "function") {
      actions.push(
        el(
          "button",
          {
            type: "button",
            className: "btn btn-secondary",
            onClick: onRetry,
          },
          "Thử lại"
        )
      );
    }
    return el(
      "div",
      { className: "question-card is-wrong", role: "alert" },
      el("strong", null, "Đã xảy ra lỗi: "),
      el("span", null, message || "Không thể tải dữ liệu."),
      actions.length ? el("div", { style: { marginTop: "0.75rem" } }, actions) : null
    );
  }

  function createLoadingBox(text) {
    return el(
      "div",
      { className: "question-card", role: "status", "aria-live": "polite" },
      el("span", { className: "badge badge-muted" }, text || "Đang tải...")
    );
  }

  // ---------------------------------------------------------------------------
  // Theme Persistence
  // ---------------------------------------------------------------------------

  function applyTheme(theme) {
    const normalized = theme === "dark" ? "dark" : "light";
    document.documentElement.dataset.theme = normalized;
    storageSet(THEME_STORAGE_KEY, normalized);
    if (els.btnTheme) {
      els.btnTheme.textContent =
        normalized === "dark" ? "Giao diện sáng" : "Giao diện tối";
      els.btnTheme.setAttribute(
        "aria-pressed",
        normalized === "dark" ? "true" : "false"
      );
      els.btnTheme.title =
        normalized === "dark"
          ? "Chuyển sang giao diện sáng"
          : "Chuyển sang giao diện tối";
    }
  }

  function initTheme() {
    const saved = storageGet(THEME_STORAGE_KEY);
    if (saved === "dark" || saved === "light") {
      applyTheme(saved);
      return;
    }
    const prefersDark =
      window.matchMedia &&
      window.matchMedia("(prefers-color-scheme: dark)").matches;
    applyTheme(prefersDark ? "dark" : "light");
  }

  function toggleTheme() {
    const current = document.documentElement.dataset.theme;
    applyTheme(current === "dark" ? "light" : "dark");
  }

  // ---------------------------------------------------------------------------
  // Sidebar Toggle & Responsive Drawer
  // ---------------------------------------------------------------------------

  function isNarrowViewport() {
    return Boolean(
      window.matchMedia && window.matchMedia(MOBILE_BREAKPOINT_QUERY).matches
    );
  }

  function toggleSidebar(forceOpen) {
    if (!els.sidebar) return;
    if (els.sidebar.hidden && forceOpen !== false) return;
    const nextCollapsed =
      typeof forceOpen === "boolean"
        ? !forceOpen
        : !els.sidebar.classList.contains("collapsed");
    els.sidebar.classList.toggle("collapsed", nextCollapsed);
    els.sidebar.classList.toggle("open", !nextCollapsed);
    if (els.sidebarBackdrop) {
      setVisible(els.sidebarBackdrop, !nextCollapsed);
    }
    if (els.btnToggleSidebar) {
      els.btnToggleSidebar.setAttribute(
        "aria-expanded",
        String(!nextCollapsed)
      );
    }
    if (!nextCollapsed && els.sidebarSearch) {
      window.setTimeout(() => {
        try {
          els.sidebarSearch.focus({ preventScroll: true });
        } catch {
          // ignore focus error
        }
      }, 60);
    }
  }

  function closeSidebarOnMobile() {
    if (!els.sidebar) return;
    els.sidebar.classList.add("collapsed");
    els.sidebar.classList.remove("open");
    if (els.sidebarBackdrop) {
      setVisible(els.sidebarBackdrop, false);
    }
    if (els.btnToggleSidebar) {
      els.btnToggleSidebar.setAttribute("aria-expanded", "false");
    }
  }

  // ---------------------------------------------------------------------------
  // Draft Persistence (localStorage)
  // ---------------------------------------------------------------------------

  function getDraftKey(packId) {
    return `${DRAFT_PREFIX}${packId}`;
  }

  function loadDraft(packId) {
    if (!packId) return null;
    const raw = storageGet(getDraftKey(packId));
    if (!raw) return null;
    try {
      const parsed = JSON.parse(raw);
      if (!parsed || typeof parsed !== "object") return null;
      const cleanAnswers = {};
      if (parsed.answers && typeof parsed.answers === "object") {
        for (const [k, v] of Object.entries(parsed.answers)) {
          if (typeof v === "string" && /^[A-D]$/i.test(v.trim())) {
            cleanAnswers[k] = v.trim().toUpperCase();
          }
        }
      }
      const cleanTimings = {};
      if (parsed.timings && typeof parsed.timings === "object") {
        for (const [k, v] of Object.entries(parsed.timings)) {
          const num = Number(v);
          if (Number.isFinite(num) && num >= 0) {
            cleanTimings[k] = Math.round(num);
          }
        }
      }
      return {
        answers: cleanAnswers,
        timings: cleanTimings,
        timerSeconds: Math.max(0, Math.floor(Number(parsed.timerSeconds) || 0)),
        activeSectionIndex:
          typeof parsed.activeSectionIndex === "number"
            ? parsed.activeSectionIndex
            : null,
      };
    } catch (_err) {
      return null;
    }
  }

  function saveCurrentDraft() {
    if (
      !state.currentPackId ||
      state.isQuickDrill ||
      !state.currentPack ||
      state.currentPack.id !== state.currentPackId
    ) {
      return;
    }
    const payload = {
      answers: state.answers,
      timings: state.timings,
      timerSeconds: state.timerSeconds,
      activeSectionIndex: state.activeSectionIndex,
      updatedAt: Date.now(),
    };
    storageSet(getDraftKey(state.currentPackId), JSON.stringify(payload));
  }

  function clearDraft(packId) {
    if (!packId) return;
    storageRemove(getDraftKey(packId));
  }

  function getDraftAnsweredCount(packId) {
    if (
      packId === state.currentPackId &&
      !state.isQuickDrill &&
      state.currentPack &&
      state.currentPack.id === packId
    ) {
      return Object.keys(state.answers).length;
    }
    const draft = loadDraft(packId);
    return draft ? Object.keys(draft.answers).length : 0;
  }

  // ---------------------------------------------------------------------------
  // Quiz Timer
  // ---------------------------------------------------------------------------

  function renderTimer() {
    const isCountdown = state.isQuickDrill && state.countdownTotalSeconds > 0;
    if (els.quizTimerLabel) {
      els.quizTimerLabel.textContent = isCountdown ? "Còn lại:" : "Thời gian:";
    }
    if (els.quizTimer) {
      if (isCountdown) {
        const remaining = Math.max(0, state.countdownTotalSeconds - state.timerSeconds);
        els.quizTimer.textContent = formatDuration(remaining);
        els.quizTimer.classList.toggle("is-warning", remaining <= 60);
      } else {
        els.quizTimer.textContent = formatDuration(state.timerSeconds);
        els.quizTimer.classList.remove("is-warning");
      }
    }
    if (els.btnTimerToggle) {
      const isExpired =
        isCountdown && state.timerSeconds >= state.countdownTotalSeconds;
      if (state.timerRunning) {
        els.btnTimerToggle.textContent = "Tạm dừng";
      } else if (isExpired) {
        els.btnTimerToggle.textContent = "Bắt đầu lại";
      } else if (state.timerSeconds > 0) {
        els.btnTimerToggle.textContent = "Tiếp tục";
      } else {
        els.btnTimerToggle.textContent = "Bắt đầu";
      }
    }
  }

  function startTimer() {
    if (state.timerRunning) return;
    const isCountdown = state.isQuickDrill && state.countdownTotalSeconds > 0;
    if (isCountdown && state.timerSeconds >= state.countdownTotalSeconds) {
      state.timerSeconds = 0;
    }
    if (state.timerIntervalId !== null) {
      window.clearInterval(state.timerIntervalId);
    }
    state.timerRunning = true;
    state.lastActivityMs = Date.now();
    state.timerIntervalId = window.setInterval(() => {
      state.timerSeconds += 1;
      renderTimer();
      if (
        state.isQuickDrill &&
        state.countdownTotalSeconds > 0 &&
        state.timerSeconds >= state.countdownTotalSeconds
      ) {
        pauseTimer();
        return;
      }
      if (!state.isQuickDrill && state.timerSeconds % 5 === 0) {
        saveCurrentDraft();
      }
    }, 1000);
    renderTimer();
  }

  function pauseTimer() {
    if (state.timerIntervalId !== null) {
      window.clearInterval(state.timerIntervalId);
      state.timerIntervalId = null;
    }
    if (state.timerRunning) {
      state.timerRunning = false;
      saveCurrentDraft();
    }
    renderTimer();
  }

  function resetTimer() {
    pauseTimer();
    state.timerSeconds = 0;
    state.lastActivityMs = null;
    saveCurrentDraft();
    renderTimer();
  }

  function toggleTimer() {
    if (state.timerRunning) {
      pauseTimer();
    } else {
      startTimer();
    }
  }

  // ---------------------------------------------------------------------------
  // Tab Switching & Sidebar Rendering
  // ---------------------------------------------------------------------------

  function switchTab(tabName) {
    const validTabs = ["packs", "done", "vocab", "analytics", "sr", "docs", "sources"];
    if (!validTabs.includes(tabName)) return;

    if (state.activeTab === "packs" && tabName !== "packs") {
      pauseTimer();
      stopInlineAudio();
    }
    if (
      state.activeTab === "vocab" &&
      tabName !== "vocab" &&
      window.TOEICVocab &&
      typeof window.TOEICVocab.onLeave === "function"
    ) {
      window.TOEICVocab.onLeave();
    }

    state.activeTab = tabName;
    closeSidebarOnMobile();
    syncSidebarVisibility();

    const tabMap = {
      packs: [els.tabPacks, els.viewPacks],
      done: [els.tabDone, els.viewDone],
      vocab: [els.tabVocab, els.viewVocab],
      analytics: [els.tabAnalytics, els.viewAnalytics],
      sr: [els.tabSr, els.viewSr],
      docs: [els.tabDocs, els.viewDocs],
      sources: [els.tabSources, els.viewSources],
    };

    for (const [key, [tabBtn, viewEl]] of Object.entries(tabMap)) {
      const isActive = key === tabName;
      if (tabBtn) {
        tabBtn.classList.toggle("active", isActive);
        if (isActive) {
          tabBtn.setAttribute("aria-current", "page");
        } else {
          tabBtn.removeAttribute("aria-current");
        }
      }
      setViewVisible(viewEl, isActive);
    }

    if (els.sidebarSearch) {
      const placeholders = {
        packs: "Tìm nhanh bộ đề luyện tập...",
        analytics: "Tìm nhanh bộ đề hoặc chế độ luyện...",
        sr: "Lọc nhanh Part hoặc bộ đề...",
        docs: "Tìm nhanh tài liệu / sổ tay...",
      };
      els.sidebarSearch.placeholder =
        placeholders[tabName] || "Tìm nhanh bộ đề / tài liệu...";
    }

    renderSidebar();
    if (tabName === "packs") renderPackCatalog();

    if (tabName === "done") {
      if (!state.doneLoaded && !state.doneLoading) {
        loadDoneQuestions();
      } else {
        renderDoneQuestionsView();
      }
    } else if (tabName === "vocab") {
      if (window.TOEICVocab && typeof window.TOEICVocab.onEnter === "function") {
        window.TOEICVocab.onEnter();
      }
    } else if (tabName === "analytics" && !state.analyticsLoaded) {
      loadAnalyticsDashboard();
    } else if (tabName === "sr" && !state.srLoaded) {
      loadSrDashboard();
    } else if (tabName === "docs" && !state.docsLoaded) {
      loadDocsList(true);
    } else if (tabName === "sources" && !state.sourcesLoaded && !state.sourcesLoading) {
      loadSourcesList();
    }
  }

  function syncSidebarVisibility() {
    const hideSidebar =
      state.activeTab === "sources" ||
      state.activeTab === "vocab" ||
      state.activeTab === "done" ||
      (state.activeTab === "packs" && !state.currentPackId);
    if (els.sidebar) {
      els.sidebar.hidden = hideSidebar;
      els.sidebar.classList.toggle("hidden", hideSidebar);
      if (hideSidebar) {
        els.sidebar.classList.add("collapsed");
        els.sidebar.classList.remove("open");
        if (els.sidebarBackdrop) setVisible(els.sidebarBackdrop, false);
      }
    }
    if (els.btnToggleSidebar) {
      els.btnToggleSidebar.hidden = hideSidebar;
      const isExpanded = Boolean(
        !hideSidebar &&
          els.sidebar &&
          !els.sidebar.classList.contains("collapsed")
      );
      els.btnToggleSidebar.setAttribute("aria-expanded", String(isExpanded));
    }
  }

  function renderSidebar() {
    if (!els.sidebarList) return;
    clearEl(els.sidebarList);

    const query = state.searchQuery;

    if (state.activeTab === "packs") {
      renderPacksSidebar(query);
    } else if (state.activeTab === "analytics") {
      renderAnalyticsSidebar(query);
    } else if (state.activeTab === "docs") {
      renderDocsSidebar(query);
    } else if (state.activeTab === "sr") {
      renderSrSidebar(query);
    }
  }

  function renderPacksSidebar(query) {
    if (!state.packsLoaded && !state.packsError) {
      els.sidebarList.appendChild(createLoadingBox("Đang tải bộ đề..."));
      return;
    }
    if (state.packsError) {
      els.sidebarList.appendChild(
        createErrorBanner(state.packsError, () => loadPacksList())
      );
      return;
    }

    const filtered = state.packs.filter((p) =>
      matchesSearch(
        [
          p.title,
          p.filename,
          p.category,
          p.id,
          Array.isArray(p.parts) ? p.parts.join(" ") : "",
        ],
        query
      )
    );

    if (filtered.length === 0) {
      els.sidebarList.appendChild(
        el(
          "div",
          { className: "sidebar-group-title" },
          query ? "Không tìm thấy bộ đề phù hợp." : "Chưa có bộ đề nào."
        )
      );
      return;
    }

    const todoPacks = filtered.filter((p) => !p.completed);
    const donePacks = filtered.filter((p) => Boolean(p.completed));

    const appendSidebarPackBtn = (pack) => {
      const isActive = pack.id === state.currentPackId;
      const isCompleted = Boolean(pack.completed);
      const draftDone = getDraftAnsweredCount(pack.id);
      const badges = [
        el(
          "span",
          { className: "badge badge-muted" },
          `${pack.question_count ?? 0} câu`
        ),
      ];
      if (isCompleted) {
        const accLabel =
          typeof pack.last_accuracy_pct === "number"
            ? `✓ Đã làm · ${Math.round(pack.last_accuracy_pct)}%`
            : "✓ Đã làm";
        badges.push(el("span", { className: "badge badge-ok" }, accLabel));
      } else {
        badges.push(
          pack.has_answers
            ? el("span", { className: "badge badge-muted" }, "Có đáp án")
            : el("span", { className: "badge badge-warn" }, "Chưa có ĐA")
        );
        if (draftDone > 0) {
          badges.push(
            el(
              "span",
              { className: "badge badge-primary" },
              `Đang làm ${draftDone}/${pack.question_count ?? "?"}`
            )
          );
        }
      }

      const itemBtn = el(
        "button",
        {
          type: "button",
          className: `sidebar-item${isActive ? " active" : ""}${
            isCompleted ? " is-completed" : ""
          }`,
          style: { flexDirection: "column", alignItems: "flex-start", gap: "5px" },
          dataset: { packId: pack.id, completed: String(isCompleted) },
          onClick: () => {
            selectPack(pack.id);
            closeSidebarOnMobile();
          },
        },
        el("span", { className: "sidebar-item-title" }, pack.title || pack.id),
        el(
          "span",
          {
            className: "sidebar-item-meta",
            style: { display: "flex", flexWrap: "wrap", gap: "4px" },
          },
          badges
        )
      );
      els.sidebarList.appendChild(itemBtn);
    };

    const grouped = new Map();
    for (const pack of todoPacks) {
      const cat = (pack.category && String(pack.category).trim()) || "Bộ đề khác";
      if (!grouped.has(cat)) grouped.set(cat, []);
      grouped.get(cat).push(pack);
    }

    for (const [category, items] of grouped.entries()) {
      els.sidebarList.appendChild(
        el("div", { className: "sidebar-group-title" }, category)
      );
      for (const pack of items) {
        appendSidebarPackBtn(pack);
      }
    }

    if (donePacks.length > 0) {
      els.sidebarList.appendChild(
        el(
          "div",
          { className: "sidebar-group-title" },
          `✓ Đã làm xong (${donePacks.length})`
        )
      );
      for (const pack of donePacks) {
        appendSidebarPackBtn(pack);
      }
    }
  }

  function applyPackCompletionUpdate(packId, comp) {
    if (!packId || !comp) return;
    const entry = state.packs.find((p) => p.id === packId);
    if (!entry) return;
    entry.completed = Boolean(comp.completed);
    if (typeof comp.attempts === "number") entry.attempts = comp.attempts;
    if (comp.last_accuracy_pct !== undefined) {
      entry.last_accuracy_pct = comp.last_accuracy_pct;
    }
    if (comp.best_accuracy_pct !== undefined) {
      entry.best_accuracy_pct = comp.best_accuracy_pct;
    }
    if (comp.last_completed_at !== undefined) {
      entry.last_completed_at = comp.last_completed_at;
    }
  }

  async function togglePackCompleted(packId, nextCompleted) {
    if (!packId || state.packStatusInFlight.has(packId)) return;
    state.packStatusInFlight.add(packId);
    renderPackCatalog();
    if (state.currentPackId === packId && !state.isQuickDrill) {
      renderPackHeader();
    }
    try {
      const updated = await fetchJson(
        `/api/packs/${encodeURIComponent(packId)}/status`,
        {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ completed: Boolean(nextCompleted) }),
        }
      );
      applyPackCompletionUpdate(packId, updated);
      window.dispatchEvent(
        new CustomEvent("toeic:progressMutated", {
          detail: { action: "pack_status", packId, completed: Boolean(nextCompleted) },
        })
      );
    } catch (err) {
      console.error(`Failed to update pack status for ${packId}:`, err);
    } finally {
      state.packStatusInFlight.delete(packId);
      renderPackCatalog();
      renderSidebar();
      if (state.currentPackId === packId && !state.isQuickDrill) {
        renderPackHeader();
      }
    }
  }

  function renderPackCatalog() {
    if (!els.packCatalog) return;
    clearEl(els.packCatalog);

    if (!state.packsLoaded && !state.packsError) {
      if (els.packCatalogSummary) {
        els.packCatalogSummary.textContent = "Đang tải danh sách bộ đề...";
      }
      els.packCatalog.appendChild(createLoadingBox("Đang tải bộ đề..."));
      return;
    }

    if (state.packsError) {
      if (els.packCatalogSummary) {
        els.packCatalogSummary.textContent = "Chưa tải được danh sách bộ đề.";
      }
      els.packCatalog.appendChild(
        createErrorBanner(state.packsError, () => loadPacksList())
      );
      return;
    }

    if (state.packs.length === 0) {
      if (els.packCategoryFilters) {
        clearEl(els.packCategoryFilters);
        delete els.packCategoryFilters.dataset.categoriesKey;
      }
      if (els.packCatalogSummary) {
        els.packCatalogSummary.textContent = "Chưa có bộ đề nào.";
      }
      els.packCatalog.appendChild(
        el(
          "div",
          { className: "catalog-empty" },
          el("strong", null, "Chưa có bộ đề nào."),
          el("span", null, "Hãy thêm bộ đề luyện tập vào thư mục học tập rồi tải lại.")
        )
      );
      return;
    }

    const categories = [...new Set(
      state.packs.map((pack) =>
        (pack.category && String(pack.category).trim()) || "Bộ đề khác"
      )
    )];
    if (state.catalogCategory !== "all" && !categories.includes(state.catalogCategory)) {
      state.catalogCategory = "all";
    }
    const filterOptions = ["Tất cả bộ đề", ...categories];
    const categoriesKey = JSON.stringify(categories);
    if (els.packCategoryFilters) {
      if (els.packCategoryFilters.dataset.categoriesKey !== categoriesKey) {
        clearEl(els.packCategoryFilters);
        filterOptions.forEach((category, index) => {
          const value = index === 0 ? "all" : category;
          const button = el(
            "button",
            {
              type: "button",
              className: `catalog-filter${state.catalogCategory === value ? " active" : ""}`,
              dataset: { category: value },
              "aria-pressed": String(state.catalogCategory === value),
            },
            category
          );
          els.packCategoryFilters.appendChild(button);
        });
        els.packCategoryFilters.dataset.categoriesKey = categoriesKey;
      } else {
        const buttons = els.packCategoryFilters.querySelectorAll("button[data-category]");
        for (const button of buttons) {
          const isActive = (button.dataset.category || "all") === state.catalogCategory;
          button.classList.toggle("active", isActive);
          button.setAttribute("aria-pressed", String(isActive));
        }
      }
    }

    const baseFiltered = state.packs.filter((pack) => {
      const category = (pack.category && String(pack.category).trim()) || "Bộ đề khác";
      const matchesCategory =
        state.catalogCategory === "all" || category === state.catalogCategory;
      const matchesQuery = matchesSearch(
        [
          pack.title,
          pack.filename,
          pack.category,
          pack.id,
          Array.isArray(pack.parts) ? pack.parts.join(" ") : "",
        ],
        state.catalogSearch
      );
      return matchesCategory && matchesQuery;
    });

    const todoPacks = baseFiltered.filter((pack) => !pack.completed);
    const donePacks = baseFiltered.filter((pack) => Boolean(pack.completed));

    if (els.packStatusFilters) {
      clearEl(els.packStatusFilters);
      const statusOptions = [
        { key: "all", label: `Tất cả (${baseFiltered.length})` },
        { key: "todo", label: `Chưa làm (${todoPacks.length})` },
        { key: "done", label: `Đã làm (${donePacks.length})` },
      ];
      for (const opt of statusOptions) {
        const isActive = state.catalogStatusFilter === opt.key;
        els.packStatusFilters.appendChild(
          el(
            "button",
            {
              type: "button",
              className: `filter-btn${isActive ? " active" : ""}`,
              dataset: { statusFilter: opt.key },
              "aria-pressed": String(isActive),
              onClick: () => {
                state.catalogStatusFilter = opt.key;
                renderPackCatalog();
              },
            },
            opt.label
          )
        );
      }
    }

    const visibleTodo = state.catalogStatusFilter === "done" ? [] : todoPacks;
    const visibleDone = state.catalogStatusFilter === "todo" ? [] : donePacks;
    const visibleTotal = visibleTodo.length + visibleDone.length;

    if (els.packCatalogSummary) {
      const totalDoneAll = state.packs.filter((p) => Boolean(p.completed)).length;
      if (state.catalogStatusFilter === "todo") {
        els.packCatalogSummary.textContent = `${visibleTodo.length} bộ đề chưa làm · Đề đã làm xong được ẩn tạm thời.`;
      } else if (state.catalogStatusFilter === "done") {
        els.packCatalogSummary.textContent = `${visibleDone.length} bộ đề đã hoàn thành · Chọn đề để làm lại hoặc ôn tập.`;
      } else {
        els.packCatalogSummary.textContent =
          totalDoneAll > 0
            ? `${visibleTotal} bộ đề (${todoPacks.length} chưa làm · ${donePacks.length} đã làm đẩy xuống dưới).`
            : `${visibleTotal} bộ đề · Chọn đề phù hợp với mục tiêu của bạn.`;
      }
    }

    if (visibleTotal === 0) {
      const emptyTitle =
        state.catalogStatusFilter === "todo" && donePacks.length > 0
          ? "Tuyệt vời! Bạn đã hoàn thành tất cả bộ đề trong nhóm này."
          : state.catalogStatusFilter === "done"
          ? "Chưa có bộ đề nào được đánh dấu đã làm."
          : "Chưa tìm thấy bộ đề phù hợp.";
      const emptySub =
        state.catalogStatusFilter === "todo" && donePacks.length > 0
          ? "Chuyển sang mục 'Đã làm' hoặc 'Tất cả' để ôn lại các đề cũ."
          : state.catalogStatusFilter === "done"
          ? "Hoàn thành và nộp bài bất kỳ bộ đề nào, hoặc bấm 'Đánh dấu xong' trên thẻ đề."
          : "Thử đổi từ khóa hoặc chọn nhóm khác.";
      els.packCatalog.appendChild(
        el(
          "div",
          { className: "catalog-empty" },
          el("strong", null, emptyTitle),
          el("span", null, emptySub)
        )
      );
      return;
    }

    const buildPackCard = (pack) => {
      const total = Number(pack.question_count || 0);
      const answered = Math.min(total || Infinity, getDraftAnsweredCount(pack.id));
      const isCompleted = Boolean(pack.completed);
      const isToggling = state.packStatusInFlight.has(pack.id);
      const hasProgress = !isCompleted && answered > 0;
      const progressPct = total > 0 ? Math.min(100, Math.round((answered / total) * 100)) : 0;
      const category = (pack.category && String(pack.category).trim()) || "Bộ đề khác";

      let statusClass = "pack-card-status";
      let statusText = "Sẵn sàng";
      if (isCompleted) {
        statusClass += " is-completed";
        statusText =
          typeof pack.last_accuracy_pct === "number"
            ? `✓ Đã làm · ${Math.round(pack.last_accuracy_pct)}%`
            : "✓ Đã làm";
      } else if (hasProgress) {
        statusClass += " in-progress";
        statusText = "Đang làm";
      }

      let middleEl;
      if (isCompleted) {
        const attempts = Number(pack.attempts || 0);
        const detailParts = [];
        if (attempts > 0) {
          detailParts.push(`Đã nộp ${attempts} lần`);
          if (typeof pack.best_accuracy_pct === "number") {
            detailParts.push(`Cao nhất ${Math.round(pack.best_accuracy_pct)}%`);
          }
        } else {
          detailParts.push("Đã đánh dấu hoàn thành");
        }
        middleEl = el("div", { className: "pack-completed-summary" }, detailParts.join(" · "));
      } else if (hasProgress) {
        middleEl = el(
          "div",
          { className: "pack-progress-wrap" },
          el(
            "div",
            { className: "pack-progress-label" },
            el("span", null, "Tiến độ"),
            el("span", null, `${answered}/${total} câu`)
          ),
          el(
            "div",
            {
              className: "pack-progress-track",
              role: "progressbar",
              "aria-label": `Tiến độ ${pack.title || pack.id}`,
              "aria-valuemin": "0",
              "aria-valuemax": String(total),
              "aria-valuenow": String(answered),
            },
            el("span", { className: "pack-progress-value", style: { width: `${progressPct}%` } })
          )
        );
      } else {
        middleEl = el("div", { className: "pack-card-spacer", "aria-hidden": "true" });
      }

      const mainBtnLabel = isCompleted
        ? "Làm lại đề"
        : hasProgress
        ? "Tiếp tục làm đề"
        : "Bắt đầu làm đề";

      return el(
        "article",
        {
          className: `pack-card${isCompleted ? " is-completed" : ""}`,
          dataset: { packId: pack.id, completed: String(isCompleted) },
        },
        el(
          "div",
          { className: "pack-card-topline" },
          el("span", { className: "pack-card-category" }, category),
          el("span", { className: statusClass }, statusText)
        ),
        el(
          "h3",
          { className: "pack-card-title", title: pack.title || pack.id },
          pack.title || pack.id
        ),
        el(
          "div",
          { className: "pack-card-meta" },
          el("span", null, `${total} câu`),
          el("span", { className: "pack-meta-divider", "aria-hidden": "true" }, "·"),
          el(
            "span",
            { className: pack.has_answers ? "pack-answer-ready" : "pack-answer-missing" },
            pack.has_answers ? "Có đáp án" : "Chưa có đáp án"
          )
        ),
        middleEl,
        el(
          "div",
          { className: "pack-card-actions" },
          el(
            "button",
            {
              type: "button",
              className: `btn ${isCompleted || hasProgress ? "btn-secondary" : "btn-primary"} pack-card-action`,
              "aria-label": `${mainBtnLabel}: ${pack.title || pack.id}`,
              onClick: () => selectPack(pack.id),
            },
            mainBtnLabel
          ),
          el(
            "button",
            {
              type: "button",
              className: `pack-done-toggle${isCompleted ? " is-done" : ""}`,
              disabled: isToggling,
              title: isCompleted
                ? "Bỏ đánh dấu đã làm (đưa lại lên trên)"
                : "Đánh dấu đề này đã làm xong (đẩy xuống dưới)",
              "aria-pressed": String(isCompleted),
              onClick: () => togglePackCompleted(pack.id, !isCompleted),
            },
            isToggling ? "..." : isCompleted ? "✓ Đã làm" : "Đánh dấu xong"
          )
        )
      );
    };

    for (const pack of visibleTodo) {
      els.packCatalog.appendChild(buildPackCard(pack));
    }

    if (visibleDone.length > 0 && state.catalogStatusFilter === "all") {
      els.packCatalog.appendChild(
        el(
          "div",
          { className: "catalog-completed-divider", role: "separator" },
          `✓ Đề đã làm xong (${visibleDone.length})`
        )
      );
    }

    for (const pack of visibleDone) {
      els.packCatalog.appendChild(buildPackCard(pack));
    }
  }

  function renderDocsSidebar(query) {
    if (!state.docsLoaded && !state.docsError) {
      els.sidebarList.appendChild(createLoadingBox("Đang tải tài liệu..."));
      return;
    }
    if (state.docsError) {
      els.sidebarList.appendChild(
        createErrorBanner(state.docsError, () => loadDocsList(false))
      );
      return;
    }

    const filtered = state.docs.filter((doc) =>
      matchesSearch([doc.title, doc.description, doc.filename, doc.id], query)
    );

    els.sidebarList.appendChild(
      el("div", { className: "sidebar-group-title" }, "Tài liệu & Sổ tay")
    );

    if (filtered.length === 0) {
      els.sidebarList.appendChild(
        el(
          "div",
          { className: "sidebar-group-title" },
          query ? "Không tìm thấy tài liệu phù hợp." : "Chưa có tài liệu nào."
        )
      );
      return;
    }

    for (const doc of filtered) {
      const isActive = doc.id === state.currentDocId;
      const sizeStr = formatBytes(doc.size_bytes);
      const btn = el(
        "button",
        {
          type: "button",
          className: `sidebar-item${isActive ? " active" : ""}`,
          style: { flexDirection: "column", alignItems: "flex-start", gap: "5px" },
          dataset: { docId: doc.id },
          onClick: () => {
            selectDoc(doc.id);
            closeSidebarOnMobile();
          },
        },
        el("span", { className: "sidebar-item-title" }, doc.title || doc.id),
        sizeStr
          ? el(
              "span",
              {
                className: "sidebar-item-meta",
                style: { display: "flex", flexWrap: "wrap", gap: "4px" },
              },
              el("span", { className: "badge badge-muted" }, sizeStr)
            )
          : null
      );
      els.sidebarList.appendChild(btn);
    }
  }

  function renderSrSidebar(query) {
    const selectedPart = els.srPartFilter ? els.srPartFilter.value : "";
    const parts = [
      { value: "", label: "Tất cả các Part" },
      { value: "Part 1", label: "Part 1" },
      { value: "Part 2", label: "Part 2" },
      { value: "Part 3", label: "Part 3" },
      { value: "Part 4", label: "Part 4" },
      { value: "Part 5", label: "Part 5" },
      { value: "Part 6", label: "Part 6" },
      { value: "Part 7", label: "Part 7" },
    ];

    const weightsByPart = new Map();
    if (
      state.srStatus &&
      state.srStatus.weights &&
      Array.isArray(state.srStatus.weights.parts)
    ) {
      for (const row of state.srStatus.weights.parts) {
        weightsByPart.set(row.part, row);
      }
    }

    const matchingParts = parts.filter((p) => matchesSearch([p.label, p.value], query));
    if (matchingParts.length > 0) {
      els.sidebarList.appendChild(
        el("div", { className: "sidebar-group-title" }, "Lọc nhanh SR theo Part")
      );
      for (const p of matchingParts) {
        const weightInfo = p.value ? weightsByPart.get(p.value) : null;
        const badgeText = weightInfo
          ? `${Number(weightInfo.weight_pct ?? 0).toFixed(0)}%`
          : p.value === "" && state.srStatus && state.srStatus.summary
          ? `${state.srStatus.summary.due_as_of_date ?? 0} đến hạn`
          : "";
        const btn = el(
          "button",
          {
            type: "button",
            className: `sidebar-item${selectedPart === p.value ? " active" : ""}`,
            onClick: () => {
              if (els.srPartFilter) {
                els.srPartFilter.value = p.value;
              }
              renderSidebar();
              loadSrDueOnly();
              closeSidebarOnMobile();
            },
          },
          el("span", { className: "sidebar-item-title" }, p.label),
          badgeText
            ? el(
                "span",
                { className: "sidebar-item-meta" },
                el(
                  "span",
                  {
                    className:
                      p.value === "" ? "badge badge-warn" : "badge badge-muted",
                  },
                  badgeText
                )
              )
            : null
        );
        els.sidebarList.appendChild(btn);
      }
    }

    if (state.packs.length > 0) {
      const matchingPacks = state.packs.filter((pack) =>
        matchesSearch([pack.title, pack.category, pack.filename, pack.id], query)
      );
      if (matchingPacks.length > 0) {
        els.sidebarList.appendChild(
          el("div", { className: "sidebar-group-title" }, "Mở nhanh bộ đề luyện tập")
        );
        for (const pack of matchingPacks) {
          const btn = el(
            "button",
            {
              type: "button",
              className: "sidebar-item",
              onClick: () => {
                switchTab("packs");
                selectPack(pack.id);
                closeSidebarOnMobile();
              },
            },
            el("span", { className: "sidebar-item-title" }, pack.title || pack.id),
            el(
              "span",
              { className: "sidebar-item-meta" },
              el(
                "span",
                { className: "badge badge-muted" },
                `${pack.question_count ?? 0} câu`
              )
            )
          );
          els.sidebarList.appendChild(btn);
        }
      }
    }
  }

  // ---------------------------------------------------------------------------
  // Practice Packs (Luyện đề)
  // ---------------------------------------------------------------------------

  async function loadPacksList() {
    state.packsError = null;
    state.packsLoaded = false;
    renderPackCatalog();
    if (state.activeTab === "packs") {
      renderSidebar();
    }

    try {
      const data = await fetchJson("/api/packs");
      const packs = Array.isArray(data && data.packs) ? data.packs : [];
      state.packs = packs;
      state.packsLoaded = true;
      renderSidebar();
      renderPackCatalog();

      if (packs.length === 0 && !state.currentPackId) {
        setVisible(els.packEmpty, true);
        setVisible(els.packWorkspace, false);
      }
    } catch (err) {
      console.error("Failed to load /api/packs:", err);
      state.packsError = err.message || "Không thể tải danh sách bộ đề.";
      state.packsLoaded = true;
      renderSidebar();
      renderPackCatalog();
      if (!state.currentPack) {
        setVisible(els.packEmpty, true);
        setVisible(els.packWorkspace, false);
      }
    }
  }

  async function selectPack(packId) {
    if (!packId) return;

    pauseTimer();
    stopInlineAudio();
    saveCurrentDraft();

    const reqSeq = ++state.packReqSeq;
    state.currentPack = null;
    state.isQuickDrill = false;
    state.quickDrillMeta = null;
    state.countdownTotalSeconds = 0;
    state.audioRevealMap.clear();
    state.fullAudioPosMap.clear();
    state.activeFullAudioCtrl = null;
    state.p2InlineStarters = [];
    state.currentPackId = packId;
    closeSidebarOnMobile();
    syncSidebarVisibility();
    window.scrollTo({ top: 0, behavior: "auto" });
    setVisible(els.quickDrillBanner, false);
    setVisible(els.resultRecommendations, false);
    renderSidebar();

    setVisible(els.packEmpty, false);
    setVisible(els.packWorkspace, true);

    if (!state.packCache.has(packId)) {
      if (els.packTitle) els.packTitle.textContent = "Đang tải bộ đề...";
      clearEl(els.packMeta);
      clearEl(els.sectionTabs);
      clearEl(els.quizBody);
      els.quizBody.appendChild(createLoadingBox("Đang tải câu hỏi..."));
      setVisible(els.resultBanner, false);
      setVisible(els.resultFilters, false);
      setVisible(els.btnLogSr, false);
      if (els.srLogStatus) els.srLogStatus.textContent = "";
    }

    try {
      let pack = state.packCache.get(packId);
      if (!pack) {
        pack = await fetchJson(`/api/packs/${encodeURIComponent(packId)}`);
        state.packCache.set(packId, pack);
      }

      if (reqSeq !== state.packReqSeq) return;

      pauseTimer();
      state.gradeResult = null;
      state.gradedSectionIndex = null;
      state.resultFilter = "all";
      state.srLoggedForCurrentGrade = false;

      const draft = loadDraft(packId);
      state.answers = draft ? draft.answers : {};
      state.timings = draft ? draft.timings : {};
      state.timerSeconds = draft ? draft.timerSeconds : 0;
      state.lastActivityMs = null;

      const sections = Array.isArray(pack.sections) ? pack.sections : [];
      const hasValidDraftSection =
        draft &&
        draft.activeSectionIndex !== null &&
        sections.some((s) => s.index === draft.activeSectionIndex);
      state.activeSectionIndex = hasValidDraftSection
        ? draft.activeSectionIndex
        : null;

      state.currentPack = pack;

      setVisible(els.resultBanner, false);
      setVisible(els.resultFilters, false);
      setVisible(els.btnLogSr, false);
      if (els.srLogStatus) els.srLogStatus.textContent = "";

      renderPackHeader();
      renderSectionPills();
      renderTimer();
      renderQuizBody();
      updateAnsweredCount();
      syncSubmitButtonState();
      renderSidebar();
    } catch (err) {
      if (reqSeq !== state.packReqSeq) return;
      console.error(`Failed to load pack ${packId}:`, err);
      clearEl(els.quizBody);
      els.quizBody.appendChild(
        createErrorBanner(
          `Không thể tải bộ đề "${packId}": ${err.message || "lỗi không xác định"}`,
          () => selectPack(packId)
        )
      );
    }
  }

  function returnToPackCatalog(forceTargetTab) {
    const returnTab = forceTargetTab || state.returnTabAfterWorkspace || "packs";
    state.returnTabAfterWorkspace = "packs";
    pauseTimer();
    stopInlineAudio();
    saveCurrentDraft();
    ++state.packReqSeq;
    state.currentPackId = null;
    state.currentPack = null;
    state.isQuickDrill = false;
    state.quickDrillMeta = null;
    state.countdownTotalSeconds = 0;
    state.audioRevealMap.clear();
    state.fullAudioPosMap.clear();
    state.activeFullAudioCtrl = null;
    state.p2InlineStarters = [];
    state.activeSectionIndex = null;
    state.answers = {};
    state.timings = {};
    state.timerSeconds = 0;
    state.lastActivityMs = null;
    state.gradeResult = null;
    state.gradedSectionIndex = null;
    state.resultFilter = "all";
    state.srLoggedForCurrentGrade = false;

    setVisible(els.packWorkspace, false);
    if (els.packWorkspace) {
      els.packWorkspace.classList.remove("has-split-reading");
    }
    if (els.viewPacks) {
      els.viewPacks.classList.remove("has-split-reading");
    }
    if (els.quizNavigator) {
      clearEl(els.quizNavigator);
      setVisible(els.quizNavigator, false);
    }
    setVisible(els.quickDrillBanner, false);
    setVisible(els.resultBanner, false);
    if (els.quizVocabBanner) {
      clearEl(els.quizVocabBanner);
      setVisible(els.quizVocabBanner, false);
    }
    setVisible(els.resultRecommendations, false);
    setVisible(els.resultFilters, false);
    setVisible(els.btnLogSr, false);
    if (els.srLogStatus) els.srLogStatus.textContent = "";
    setVisible(els.packEmpty, true);
    syncSubmitButtonState();

    syncSidebarVisibility();
    renderTimer();
    renderPackCatalog();

    if (returnTab === "done") {
      switchTab("done");
      loadDoneQuestions();
    }
  }

  function renderPackHeader() {
    const pack = state.currentPack;
    if (!pack) return;

    if (els.packTitle) {
      els.packTitle.textContent = pack.title || pack.filename || pack.id;
    }

    if (els.packMeta) {
      clearEl(els.packMeta);
      const summaryEntry = state.packs.find((p) => p.id === pack.id);
      const sectionCount = Array.isArray(pack.sections) ? pack.sections.length : 0;

      els.packMeta.appendChild(
        el(
          "span",
          { className: "badge badge-muted" },
          `${pack.question_count ?? getAllPackQuestions().length} câu hỏi`
        )
      );
      if (state.isQuickDrill && state.quickDrillMeta) {
        const cdSec = Number(
          state.countdownTotalSeconds ||
            state.quickDrillMeta.countdown_seconds ||
            (state.quickDrillMeta.duration_minutes || 10) * 60
        );
        const cdLabel =
          cdSec > 0 && cdSec % 60 === 0
            ? `Đếm ngược ${Math.round(cdSec / 60)} phút`
            : `Đếm ngược ${formatDuration(cdSec)}`;
        els.packMeta.appendChild(
          el("span", { className: "badge badge-primary" }, cdLabel)
        );
        if (state.quickDrillMeta.mode === "part" && state.quickDrillMeta.group_count && state.quickDrillMeta.unit === "groups") {
          els.packMeta.appendChild(
            el(
              "span",
              { className: "badge badge-muted" },
              `${state.quickDrillMeta.group_count} nhóm/bài`
            )
          );
        }
        const breakdown = state.quickDrillMeta.part_breakdown || {};
        for (const [partName, count] of Object.entries(breakdown)) {
          els.packMeta.appendChild(
            el("span", { className: "badge badge-muted" }, `${partName}: ${count}`)
          );
        }
        return;
      }
      if (sectionCount > 0) {
        els.packMeta.appendChild(
          el("span", { className: "badge badge-muted" }, `${sectionCount} phần`)
        );
      }
      if (pack.has_answers) {
        els.packMeta.appendChild(
          el("span", { className: "badge badge-ok" }, "Có đáp án & giải thích")
        );
      } else {
        els.packMeta.appendChild(
          el("span", { className: "badge badge-warn" }, "Chưa có file đáp án")
        );
      }
      if (summaryEntry && Array.isArray(summaryEntry.parts)) {
        for (const part of summaryEntry.parts) {
          els.packMeta.appendChild(
            el("span", { className: "badge badge-muted" }, part)
          );
        }
      }
      if (summaryEntry) {
        const isCompleted = Boolean(summaryEntry.completed);
        const isToggling = state.packStatusInFlight.has(pack.id);
        els.packMeta.appendChild(
          el(
            "button",
            {
              type: "button",
              className: `btn btn-sm ${isCompleted ? "btn-success" : "btn-secondary"}`,
              disabled: isToggling,
              "aria-pressed": String(isCompleted),
              onClick: () => togglePackCompleted(pack.id, !isCompleted),
            },
            isToggling
              ? "Đang lưu..."
              : isCompleted
              ? "✓ Đã làm xong (bấm để bỏ)"
              : "Đánh dấu đã làm"
          )
        );
      }
    }
  }

  function formatSectionLabel(section, position) {
    const rawTitle = (section.title || "").trim();
    const count =
      typeof section.question_count === "number"
        ? section.question_count
        : Array.isArray(section.questions)
        ? section.questions.length
        : 0;
    if (!rawTitle) {
      return `Phần ${position} (${count})`;
    }
    const alreadyPrefixed = /^(phần|part|section)\b/i.test(rawTitle);
    const label = alreadyPrefixed ? rawTitle : `Phần ${position}: ${rawTitle}`;
    return `${label} (${count})`;
  }

  function formatSectionTabLabel(section, position) {
    const count =
      typeof section.question_count === "number"
        ? section.question_count
        : Array.isArray(section.questions)
        ? section.questions.length
        : 0;
    const hint = String(section.part_hint || "").trim();
    const rawTitle = String(section.title || "").trim();
    const partMatch =
      hint.match(/^Part\s*\d+/i) || rawTitle.match(/^Part\s*\d+/i);
    if (partMatch) {
      const cleanPart = partMatch[0].replace(/\s+/g, " ");
      return `${cleanPart} (${count})`;
    }
    return formatSectionLabel(section, position);
  }

  function renderSectionPills() {
    if (!els.sectionTabs || !state.currentPack) return;
    clearEl(els.sectionTabs);

    if (state.isQuickDrill) {
      return;
    }

    const sections = Array.isArray(state.currentPack.sections)
      ? state.currentPack.sections
      : [];
    const totalCount =
      state.currentPack.question_count ?? getAllPackQuestions().length;

    const allActive = state.activeSectionIndex === null;
    els.sectionTabs.appendChild(
      el(
        "button",
        {
          type: "button",
          role: "tab",
          className: `section-pill${allActive ? " active" : ""}`,
          "aria-selected": String(allActive),
          onClick: () => selectSection(null),
        },
        `Tất cả (${totalCount})`
      )
    );

    sections.forEach((section, idx) => {
      const isActive = state.activeSectionIndex === section.index;
      els.sectionTabs.appendChild(
        el(
          "button",
          {
            type: "button",
            role: "tab",
            className: `section-pill${isActive ? " active" : ""}`,
            "aria-selected": String(isActive),
            title: formatSectionLabel(section, idx + 1),
            onClick: () => selectSection(section.index),
          },
          formatSectionTabLabel(section, idx + 1)
        )
      );
    });
  }

  function selectSection(sectionIndex) {
    if (state.activeSectionIndex === sectionIndex) return;
    state.activeSectionIndex = sectionIndex;
    saveCurrentDraft();

    // If previous grading only covered a different single section, hide stale banner
    if (
      state.gradeResult &&
      state.gradedSectionIndex !== null &&
      state.gradedSectionIndex !== sectionIndex
    ) {
      setVisible(els.resultBanner, false);
      setVisible(els.resultFilters, false);
      setVisible(els.btnLogSr, false);
    } else if (state.gradeResult) {
      const gradedAnswered = Number(state.gradeResult.answered ?? 0);
      setVisible(els.resultBanner, true);
      setVisible(els.resultFilters, true);
      setVisible(els.btnLogSr, gradedAnswered > 0);
    }

    renderSectionPills();
    renderQuizBody();
    updateAnsweredCount();
    syncSubmitButtonState();
  }

  function getAllPackQuestions() {
    if (!state.currentPack || !Array.isArray(state.currentPack.sections)) {
      return [];
    }
    const all = [];
    for (const sec of state.currentPack.sections) {
      if (Array.isArray(sec.questions)) {
        for (const q of sec.questions) all.push(q);
      }
    }
    return all;
  }

  function getVisibleSections() {
    if (!state.currentPack || !Array.isArray(state.currentPack.sections)) {
      return [];
    }
    if (state.activeSectionIndex === null) {
      return state.currentPack.sections;
    }
    return state.currentPack.sections.filter(
      (s) => s.index === state.activeSectionIndex
    );
  }

  function getScopedQuestions() {
    const out = [];
    for (const sec of getVisibleSections()) {
      if (Array.isArray(sec.questions)) {
        for (const q of sec.questions) out.push(q);
      }
    }
    return out;
  }

  function getGradeResultsMap() {
    const map = new Map();
    if (state.gradeResult && Array.isArray(state.gradeResult.results)) {
      for (const r of state.gradeResult.results) {
        if (r && r.qid) map.set(r.qid, r);
      }
    }
    return map;
  }

  // ---------------------------------------------------------------------------
  // Inline Audio Player (Original ETS MP3 Segments Only for Parts 2-4)
  // ---------------------------------------------------------------------------

  function stopInlineAudio() {
    if (typeof state.audioStopFn === "function") {
      const stopFn = state.audioStopFn;
      state.audioStopFn = null;
      state.audioActiveId = null;
      try {
        stopFn();
      } catch {
        // Ignore browser audio cleanup error
      }
    } else {
      state.audioActiveId = null;
    }
  }

  function formatAudioClock(sec) {
    const safe = Math.max(0, Math.floor(Number.isFinite(sec) ? sec : 0));
    const m = Math.floor(safe / 60);
    const s = safe % 60;
    return `${m}:${String(s).padStart(2, "0")}`;
  }

  function setAudioPlaybackRate(rateVal) {
    state.audioPlaybackRate = rateVal;
    const allSpeedBtns = document.querySelectorAll(".inline-audio-speed-btn");
    for (const b of allSpeedBtns) {
      b.classList.toggle("active", Number(b.dataset.rate) === rateVal);
    }
    for (const audioEl of state.etsAudioElements.values()) {
      audioEl.playbackRate = rateVal;
    }
  }

  function buildAudioSpeedGroup() {
    const speedGroup = el("div", {
      className: "inline-audio-controls",
      role: "group",
      "aria-label": "Tốc độ phát audio",
    });
    for (const rateVal of [0.75, 0.85, 1.0, 1.15, 1.25]) {
      speedGroup.appendChild(
        el(
          "button",
          {
            type: "button",
            className: `inline-audio-speed-btn${
              state.audioPlaybackRate === rateVal ? " active" : ""
            }`,
            dataset: { rate: String(rateVal) },
            onClick: () => setAudioPlaybackRate(rateVal),
          },
          `${rateVal}×`
        )
      );
    }
    return speedGroup;
  }

  function syncStickyTopOffset() {
    const topbar = document.querySelector(".topbar");
    if (!topbar) return;
    const h = Math.round(topbar.getBoundingClientRect().height);
    if (h > 0) {
      document.documentElement.style.setProperty("--sticky-top-offset", `${h}px`);
    }
  }

  function clearActiveAudioHighlight() {
    if (!els.quizBody) return;
    const prev = els.quizBody.querySelectorAll(".is-active-audio");
    for (const node of prev) {
      node.classList.remove("is-active-audio");
    }
  }

  function setActiveAudioHighlight(node) {
    clearActiveAudioHighlight();
    if (node && node.classList) {
      node.classList.add("is-active-audio");
    }
  }

  function syncPart2BlindState(nextBlind) {
    state.part2GlobalBlind = Boolean(nextBlind);
    if (els.quizBody) {
      const p2Cards = els.quizBody.querySelectorAll(".question-card[data-part2-blind-key]");
      for (const card of p2Cards) {
        const key = card.dataset.part2BlindKey;
        if (key) {
          state.audioRevealMap.set(key, state.part2GlobalBlind);
        }
        card.classList.toggle("is-blind-listening", state.part2GlobalBlind);
        const btn = card.querySelector("[data-part2-blind-btn]");
        if (btn) {
          btn.textContent = state.part2GlobalBlind ? "Hiện chữ" : "Ẩn chữ (Nghe thuần)";
        }
      }
    }
    const chks = document.querySelectorAll("[data-part2-global-blind-chk]");
    for (const chk of chks) {
      chk.checked = state.part2GlobalBlind;
      chk.indeterminate = false;
    }
  }

  function syncGlobalPart2BlindCheckboxFromCards() {
    if (!els.quizBody) return;
    const p2Cards = els.quizBody.querySelectorAll(".question-card[data-part2-blind-key]");
    if (p2Cards.length === 0) return;
    let blindCount = 0;
    for (const card of p2Cards) {
      if (card.classList.contains("is-blind-listening")) blindCount += 1;
    }
    const allBlind = blindCount === p2Cards.length;
    const noneBlind = blindCount === 0;
    if (allBlind) state.part2GlobalBlind = true;
    else if (noneBlind) state.part2GlobalBlind = false;

    const chks = document.querySelectorAll("[data-part2-global-blind-chk]");
    for (const chk of chks) {
      if (allBlind) {
        chk.checked = true;
        chk.indeterminate = false;
      } else if (noneBlind) {
        chk.checked = false;
        chk.indeterminate = false;
      } else {
        chk.checked = true;
        chk.indeterminate = true;
      }
    }
  }

  function buildPart2BlindToggleCheckbox() {
    const chk = el("input", {
      type: "checkbox",
      checked: Boolean(state.part2GlobalBlind),
      dataset: { part2GlobalBlindChk: "true" },
      onChange: () => syncPart2BlindState(chk.checked),
    });
    return el(
      "label",
      {
        className: "full-audio-toggle",
        title: "Ẩn chữ câu hỏi và đáp án Part 2 để luyện nghe thuần như đi thi",
      },
      chk,
      el("span", null, "Ẩn chữ Part 2 (Nghe thuần)")
    );
  }

  function getOrCreateEtsAudio(mp3Url) {
    const existing = state.etsAudioElements.get(mp3Url);
    if (existing) {
      // Refresh LRU insertion order
      state.etsAudioElements.delete(mp3Url);
      state.etsAudioElements.set(mp3Url, existing);
      return existing;
    }
    while (state.etsAudioElements.size >= 3) {
      const oldestKey = state.etsAudioElements.keys().next().value;
      const oldestEl = state.etsAudioElements.get(oldestKey);
      state.etsAudioElements.delete(oldestKey);
      if (oldestEl) {
        try {
          oldestEl.pause();
          oldestEl.removeAttribute("src");
          oldestEl.load();
        } catch {
          // Ignore element teardown error
        }
      }
    }
    const audioEl = new Audio();
    audioEl.preload = "metadata";
    audioEl.src = mp3Url;
    audioEl.playbackRate = state.audioPlaybackRate;
    state.etsAudioElements.set(mp3Url, audioEl);
    return audioEl;
  }

  function computeFullAudioTimeline(spec, includeDirections) {
    const rawSpans = Array.isArray(spec && spec.spans) ? spec.spans : [];
    const rawCues = Array.isArray(spec && spec.cues) ? spec.cues : [];
    const firstRaw = rawSpans[0] || null;
    const rawDirStart =
      firstRaw &&
      firstRaw.directions_start_sec !== null &&
      firstRaw.directions_start_sec !== undefined
        ? Number(firstRaw.directions_start_sec)
        : NaN;
    const firstStart = firstRaw ? Number(firstRaw.start_sec) : NaN;
    const hasDir = Boolean(
      spec &&
        spec.has_directions &&
        firstRaw &&
        Number.isFinite(rawDirStart) &&
        Number.isFinite(firstStart) &&
        rawDirStart >= 0 &&
        rawDirStart < firstStart
    );
    const useDir = Boolean(includeDirections && hasDir);
    const dirLead = useDir ? Math.max(0, firstStart - rawDirStart) : 0;

    const spans = [];
    let acc = 0;
    for (let i = 0; i < rawSpans.length; i++) {
      const sp = rawSpans[i];
      const startSec = Number(sp && sp.start_sec);
      const endSec = Number(sp && sp.end_sec);
      if (
        !sp ||
        typeof sp.mp3_url !== "string" ||
        !isSafeUrl(sp.mp3_url) ||
        !Number.isFinite(startSec) ||
        !Number.isFinite(endSec) ||
        endSec <= startSec
      ) {
        continue;
      }
      const effStartSec = i === 0 && useDir ? rawDirStart : startSec;
      const dur = Math.max(0.5, endSec - effStartSec);
      spans.push({
        rawIndex: i,
        track_id: sp.track_id || "",
        mp3_url: sp.mp3_url,
        start_sec: startSec,
        end_sec: endSec,
        effStartSec,
        effEndSec: endSec,
        tStart: acc,
        tEnd: acc + dur,
        dur,
        parts: Array.isArray(sp.parts) ? sp.parts : [],
      });
      acc += dur;
    }

    const spanByRawIndex = new Map();
    spans.forEach((sp, idx) => {
      sp.spanIndex = idx;
      spanByRawIndex.set(sp.rawIndex, sp);
    });

    const cues = [];
    for (const cue of rawCues) {
      const sp = spanByRawIndex.get(Number(cue.span_index));
      if (!sp) continue;
      const trStart = Number(cue.track_start_sec);
      const trEnd = Number(cue.track_end_sec);
      const tStart =
        sp.tStart +
        Math.max(0, (Number.isFinite(trStart) ? trStart : sp.start_sec) - sp.effStartSec);
      const tEnd =
        sp.tStart +
        Math.max(0, (Number.isFinite(trEnd) ? trEnd : sp.end_sec) - sp.effStartSec);
      cues.push({
        ...cue,
        cueIndex: cues.length,
        spanIndex: sp.spanIndex,
        tStart,
        tEnd: Math.max(tStart, tEnd),
      });
    }

    const firstPart =
      (spans[0] && spans[0].parts && spans[0].parts[0]) ||
      (Array.isArray(spec && spec.parts) && spec.parts[0]) ||
      "Listening";

    return {
      hasDir,
      useDir,
      dirLead,
      spans,
      cues,
      totalDur: acc,
      firstPart,
    };
  }

  function mapTimelineToSpan(tl, tPos) {
    if (!tl || !Array.isArray(tl.spans) || tl.spans.length === 0) return null;
    const clamped = Math.max(0, Math.min(tl.totalDur, Number.isFinite(tPos) ? tPos : 0));
    for (let i = 0; i < tl.spans.length; i++) {
      const sp = tl.spans[i];
      if (clamped < sp.tEnd - 0.001 || i === tl.spans.length - 1) {
        const offsetInSpan = Math.max(0, Math.min(sp.dur, clamped - sp.tStart));
        return {
          spanIndex: i,
          span: sp,
          trackTime: sp.effStartSec + offsetInSpan,
          timelinePos: clamped,
        };
      }
    }
    return null;
  }

  function findCueAtTimeline(tl, tPos) {
    if (!tl) {
      return { inDirections: false, cueIndex: -1, cue: null, part: "" };
    }
    if (tl.useDir && tPos < tl.dirLead - 0.05) {
      return {
        inDirections: true,
        cueIndex: -1,
        cue: null,
        part: tl.firstPart,
      };
    }
    if (!Array.isArray(tl.cues) || tl.cues.length === 0) {
      return { inDirections: false, cueIndex: -1, cue: null, part: tl.firstPart };
    }
    let bestIdx = 0;
    for (let i = 0; i < tl.cues.length; i++) {
      if (tPos + 0.15 >= tl.cues[i].tStart) {
        bestIdx = i;
      } else {
        break;
      }
    }
    const cue = tl.cues[bestIdx] || null;
    return {
      inDirections: false,
      cueIndex: cue ? bestIdx : -1,
      cue,
      part: cue ? cue.part : tl.firstPart,
    };
  }

  function resolveCueTargetNode(cue) {
    if (!cue || !els.quizBody) return null;
    if (cue.kind === "group") {
      if (cue.audio_group_id) {
        const gNode = els.quizBody.querySelector(
          `.passage-group[data-audio-group-id="${CSS.escape(cue.audio_group_id)}"]`
        );
        if (gNode) return gNode;
      }
      if (Array.isArray(cue.qids) && cue.qids[0]) {
        const qCard = els.quizBody.querySelector(
          `.question-card[data-qid="${CSS.escape(cue.qids[0])}"]`
        );
        if (qCard) return qCard.closest(".passage-group") || qCard;
      }
    } else if (Array.isArray(cue.qids) && cue.qids[0]) {
      return els.quizBody.querySelector(
        `.question-card[data-qid="${CSS.escape(cue.qids[0])}"]`
      );
    }
    return null;
  }

  function buildPart2Toolbar(fullAudioSpec, hasUngradedPart2) {
    const isMissing = !fullAudioSpec || fullAudioSpec.mode !== "mp3_continuous";
    const autoNextChk = el("input", {
      type: "checkbox",
      checked: Boolean(state.p2AutoNext),
      onChange: () => {
        state.p2AutoNext = Boolean(autoNextChk.checked);
      },
    });
    const autoNextToggle = el(
      "label",
      {
        className: "full-audio-toggle",
        title: "Khi bật, phát xong 1 câu Part 2 sẽ tự động chuyển sang câu kế tiếp",
      },
      autoNextChk,
      el("span", null, "Tự chuyển câu kế")
    );

    const topRow = el(
      "div",
      { className: "p2-toolbar-row" },
      el(
        "div",
        { className: "p2-toolbar-badges" },
        el("span", { className: "badge badge-primary" }, "Part 2 · Tách từng câu đầy đủ"),
        isMissing
          ? el("span", { className: "badge badge-warn" }, "Thiếu MP3 ETS")
          : el("span", { className: "badge badge-ok" }, "Giọng gốc ETS")
      ),
      !isMissing ? buildAudioSpeedGroup() : null,
      el(
        "div",
        { className: "p2-toolbar-toggles" },
        hasUngradedPart2 ? buildPart2BlindToggleCheckbox() : null,
        !isMissing ? autoNextToggle : null
      )
    );

    const noteEl =
      isMissing && fullAudioSpec && fullAudioSpec.audio_note
        ? el("div", { className: "inline-audio-note" }, String(fullAudioSpec.audio_note))
        : null;

    return el(
      "div",
      {
        className: `p2-listening-toolbar${isMissing ? " is-missing" : ""}`,
        role: "region",
        "aria-label": "Thanh công cụ nghe Part 2",
      },
      topRow,
      noteEl
    );
  }

  function buildFullAudioBar(fullAudioSpec, scopeKey, options = {}) {
    const showPart2BlindToggle = Boolean(options.showPart2BlindToggle);
    const fullPlayerId = `full::${scopeKey}`;
    let timeline = computeFullAudioTimeline(fullAudioSpec, state.fullAudioIncludeDirections);
    const hasPlayable =
      Boolean(fullAudioSpec) &&
      fullAudioSpec.mode === "mp3_continuous" &&
      timeline.spans.length > 0 &&
      timeline.totalDur > 0;

    if (!hasPlayable) {
      state.activeFullAudioCtrl = null;
      const missingPlayBtn = el(
        "button",
        {
          type: "button",
          className: "btn btn-primary btn-sm full-audio-play-btn",
          disabled: true,
        },
        "Chưa có MP3 gốc ETS"
      );
      return el(
        "div",
        {
          className: "full-audio-bar is-missing",
          role: "region",
          "aria-label": "Trình phát Full Audio Listening",
        },
        el(
          "div",
          { className: "full-audio-top" },
          missingPlayBtn,
          el(
            "span",
            { className: "full-audio-active-badge" },
            (fullAudioSpec && fullAudioSpec.title) || "Full Audio Listening"
          ),
          el("span", { className: "badge badge-warn full-audio-status-badge" }, "Thiếu MP3 ETS"),
          showPart2BlindToggle
            ? el("div", { className: "full-audio-toggles" }, buildPart2BlindToggleCheckbox())
            : null
        ),
        el(
          "div",
          { className: "inline-audio-note" },
          (fullAudioSpec && fullAudioSpec.audio_note) ||
            "Chưa có file MP3 gốc ETS trên máy này (không dùng giọng đọc AI)."
        )
      );
    }

    let savedPos = Math.max(
      0,
      Math.min(timeline.totalDur, Number(state.fullAudioPosMap.get(scopeKey)) || 0)
    );
    let activeAudioRef = null;
    let activeSpanIdx = 0;
    let activeRaf = null;
    let activeTimeUpdate = null;
    let activeErrHandler = null;
    let activeLoadedHandler = null;
    let scrubbing = false;
    let lastHighlightedCueIdx = -2;
    let pendingSeekTarget = null;
    let pendingSeekUntilMs = 0;
    const cueTimeRegistry = [];

    const streamStatusLabel = () => {
      if (timeline.spans.length === 1) {
        return "1 luồng MP3 gốc liền mạch";
      }
      if (!fullAudioSpec.is_quick_drill && Number(fullAudioSpec.skipped_gap_count) > 0) {
        return `${timeline.spans.length} đoạn liền mạch · tự qua câu thiếu`;
      }
      return `Nối liền mạch ${timeline.cues.length} đoạn`;
    };

    const playBtnLabel = (pos) => {
      if (pos > 0.5 && pos < timeline.totalDur - 0.5) {
        return `▶ Tiếp tục (${formatAudioClock(pos)})`;
      }
      return "▶ Phát full bài nghe";
    };

    const formatActiveBadgeText = (cueInfo, mode) => {
      const prefix =
        mode === "playing"
          ? "Đang phát: "
          : mode === "paused"
            ? "Tạm dừng: "
            : mode === "ended"
              ? "Đã phát xong · "
              : "Sẵn sàng: ";
      if (cueInfo && cueInfo.inDirections) {
        return `${prefix}Directions (${cueInfo.part})`;
      }
      if (cueInfo && cueInfo.cue && cueInfo.cue.label) {
        return `${prefix}${cueInfo.cue.label}`;
      }
      return `${prefix}${fullAudioSpec.title || "Full Audio"}`;
    };

    const playBtn = el(
      "button",
      {
        type: "button",
        className: "btn btn-primary btn-sm full-audio-play-btn",
      },
      playBtnLabel(savedPos)
    );

    const initialCueInfo = findCueAtTimeline(timeline, savedPos);
    const activeBadgeEl = el(
      "span",
      { className: "full-audio-active-badge" },
      formatActiveBadgeText(initialCueInfo, savedPos > 0.5 ? "paused" : "ready")
    );

    const statusBadgeEl = el(
      "span",
      {
        className: `badge ${
          timeline.spans.length === 1 ? "badge-ok" : "badge-primary"
        } full-audio-status-badge`,
      },
      streamStatusLabel()
    );

    const errNoteEl = el("div", { className: "inline-audio-note", hidden: true });

    const curTimeEl = el("span", { className: "inline-audio-time" }, formatAudioClock(savedPos));
    const durTimeEl = el(
      "span",
      { className: "inline-audio-time" },
      formatAudioClock(timeline.totalDur)
    );
    const scrubberEl = el("input", {
      type: "range",
      className: "inline-audio-scrubber",
      min: "0",
      max: timeline.totalDur.toFixed(1),
      step: "0.1",
      value: savedPos.toFixed(1),
      "aria-label": "Tua dòng thời gian Full Audio",
    });

    const updateScrubberUi = (pos) => {
      const clamped = Math.max(0, Math.min(timeline.totalDur, pos));
      scrubberEl.value = clamped.toFixed(1);
      const pct = timeline.totalDur > 0 ? Math.min(100, (clamped / timeline.totalDur) * 100) : 0;
      scrubberEl.style.setProperty("--scrub-pct", `${pct.toFixed(1)}%`);
      curTimeEl.textContent = formatAudioClock(clamped);
    };
    updateScrubberUi(savedPos);

    const syncCueTimestampBadges = () => {
      for (const entry of cueTimeRegistry) {
        const c = timeline.cues[entry.cueIdx];
        if (c && entry.node) {
          entry.node.textContent = `Mốc ${formatAudioClock(c.tStart)}`;
        }
      }
    };

    const getCurrentTimelinePos = () => {
      if (
        state.audioActiveId === fullPlayerId &&
        activeAudioRef &&
        activeAudioRef.readyState >= 1 &&
        !activeAudioRef.seeking
      ) {
        const sp = timeline.spans[activeSpanIdx];
        if (sp && Number.isFinite(activeAudioRef.currentTime)) {
          const off = Math.max(0, Math.min(sp.dur, activeAudioRef.currentTime - sp.effStartSec));
          return sp.tStart + off;
        }
      }
      return savedPos;
    };

    const updateActiveCueUi = (cueInfo, isActivePlayback, scrollToTarget = false) => {
      activeBadgeEl.textContent = formatActiveBadgeText(
        cueInfo,
        isActivePlayback ? "playing" : savedPos > 0.5 ? "paused" : "ready"
      );
      if (isActivePlayback) {
        const nextIdx = cueInfo.inDirections ? -1 : cueInfo.cueIndex;
        if (nextIdx !== lastHighlightedCueIdx || scrollToTarget) {
          lastHighlightedCueIdx = nextIdx;
          const targetNode = cueInfo.cue ? resolveCueTargetNode(cueInfo.cue) : null;
          setActiveAudioHighlight(targetNode);
          if (scrollToTarget && targetNode && !targetNode.hidden) {
            targetNode.scrollIntoView({ behavior: "smooth", block: "nearest" });
          }
        }
      } else if (scrollToTarget && cueInfo && cueInfo.cue) {
        const targetNode = resolveCueTargetNode(cueInfo.cue);
        if (targetNode && !targetNode.hidden) {
          targetNode.scrollIntoView({ behavior: "smooth", block: "nearest" });
        }
      }
    };

    const detachListeners = (audioEl) => {
      if (activeRaf !== null) {
        window.cancelAnimationFrame(activeRaf);
        activeRaf = null;
      }
      if (audioEl && activeTimeUpdate) {
        audioEl.removeEventListener("timeupdate", activeTimeUpdate);
        activeTimeUpdate = null;
      }
      if (audioEl && activeErrHandler) {
        audioEl.removeEventListener("error", activeErrHandler);
        activeErrHandler = null;
      }
      if (audioEl && activeLoadedHandler) {
        audioEl.removeEventListener("loadedmetadata", activeLoadedHandler);
        activeLoadedHandler = null;
      }
    };

    const stopSelf = (saveCurrentPos = true, errMsg = "") => {
      const audioEl = activeAudioRef;
      let posToSave = savedPos;
      if (saveCurrentPos && audioEl && audioEl.readyState >= 1 && !audioEl.seeking) {
        const sp = timeline.spans[activeSpanIdx];
        if (sp && Number.isFinite(audioEl.currentTime)) {
          const off = Math.max(0, Math.min(sp.dur, audioEl.currentTime - sp.effStartSec));
          posToSave = sp.tStart + off;
        }
      }
      detachListeners(audioEl);
      if (audioEl) {
        try {
          audioEl.pause();
        } catch {
          // Ignore pause error
        }
      }
      activeAudioRef = null;
      pendingSeekTarget = null;
      lastHighlightedCueIdx = -2;
      clearActiveAudioHighlight();
      bar.classList.remove("is-playing");
      savedPos = posToSave >= timeline.totalDur - 0.25 ? 0 : Math.max(0, posToSave);
      state.fullAudioPosMap.set(scopeKey, savedPos);
      if (state.audioActiveId === fullPlayerId) {
        state.audioActiveId = null;
        state.audioStopFn = null;
      }
      playBtn.textContent = playBtnLabel(savedPos);
      const cueInfo = findCueAtTimeline(timeline, savedPos);
      activeBadgeEl.textContent = formatActiveBadgeText(
        cueInfo,
        savedPos > 0.5 ? "paused" : "ready"
      );
      if (errMsg) {
        errNoteEl.textContent = errMsg;
        setVisible(errNoteEl, true);
      }
    };

    const startSpanAt = (spanIdx, targetTrackTime, mySession, scrollToTarget = false) => {
      const sp = timeline.spans[spanIdx];
      if (!sp || mySession !== state.etsAudioSession || state.audioActiveId !== fullPlayerId) {
        return;
      }

      const prevAudioRef = activeAudioRef;
      if (prevAudioRef) {
        detachListeners(prevAudioRef);
      }

      activeSpanIdx = spanIdx;
      const audioEl = getOrCreateEtsAudio(sp.mp3_url);
      if (prevAudioRef && prevAudioRef !== audioEl) {
        try {
          prevAudioRef.pause();
        } catch {
          // Ignore pause error
        }
      }
      activeAudioRef = audioEl;
      audioEl.playbackRate = state.audioPlaybackRate;

      const clampedTrackTime = Math.max(
        sp.effStartSec,
        Math.min(sp.effEndSec - 0.05, targetTrackTime)
      );
      savedPos = sp.tStart + Math.max(0, clampedTrackTime - sp.effStartSec);
      state.fullAudioPosMap.set(scopeKey, savedPos);
      updateScrubberUi(savedPos);
      updateActiveCueUi(findCueAtTimeline(timeline, savedPos), true, scrollToTarget);

      const handleProgressTick = () => {
        if (mySession !== state.etsAudioSession || state.audioActiveId !== fullPlayerId) {
          return false;
        }
        const curSp = timeline.spans[activeSpanIdx];
        if (!curSp) return false;
        if (audioEl.seeking) return true;
        if (pendingSeekTarget !== null) {
          if (
            Math.abs(audioEl.currentTime - pendingSeekTarget) <= 1.5 ||
            Date.now() > pendingSeekUntilMs
          ) {
            pendingSeekTarget = null;
          } else {
            return true;
          }
        }

        const curTrackTime = audioEl.currentTime;
        if (curTrackTime >= curSp.effEndSec - 0.06 || audioEl.ended) {
          const nextIdx = activeSpanIdx + 1;
          if (nextIdx < timeline.spans.length) {
            const nextSp = timeline.spans[nextIdx];
            if (nextSp.mp3_url === curSp.mp3_url) {
              activeSpanIdx = nextIdx;
              savedPos = nextSp.tStart;
              state.fullAudioPosMap.set(scopeKey, savedPos);
              updateScrubberUi(savedPos);
              updateActiveCueUi(findCueAtTimeline(timeline, savedPos), true, false);
              try {
                pendingSeekTarget = nextSp.effStartSec;
                pendingSeekUntilMs = Date.now() + 600;
                audioEl.currentTime = nextSp.effStartSec;
              } catch {
                pendingSeekTarget = null;
              }
              if (audioEl.paused) {
                const np = audioEl.play();
                if (np && typeof np.catch === "function") np.catch(() => {});
              }
              return true;
            }
            // Different MP3 track (e.g. Quick Drill multi-track): switch seamlessly
            activeBadgeEl.textContent = "Đang chuyển sang đoạn tiếp theo...";
            startSpanAt(nextIdx, nextSp.effStartSec, mySession, false);
            return false;
          }

          // Reached final end of Full Audio timeline
          detachListeners(audioEl);
          try {
            audioEl.pause();
          } catch {
            // Ignore pause error
          }
          activeAudioRef = null;
          lastHighlightedCueIdx = -2;
          clearActiveAudioHighlight();
          bar.classList.remove("is-playing");
          savedPos = 0;
          state.fullAudioPosMap.set(scopeKey, 0);
          updateScrubberUi(timeline.totalDur);
          if (state.audioActiveId === fullPlayerId) {
            state.audioActiveId = null;
            state.audioStopFn = null;
          }
          playBtn.textContent = "▶ Phát lại từ đầu";
          activeBadgeEl.textContent = "Đã phát xong full bài nghe";
          return false;
        }

        if (!scrubbing && Number.isFinite(curTrackTime)) {
          const off = Math.max(0, Math.min(curSp.dur, curTrackTime - curSp.effStartSec));
          savedPos = curSp.tStart + off;
          state.fullAudioPosMap.set(scopeKey, savedPos);
          updateScrubberUi(savedPos);
          updateActiveCueUi(findCueAtTimeline(timeline, savedPos), true, false);
        }
        return true;
      };

      const checkFrame = () => {
        if (!handleProgressTick()) return;
        activeRaf = window.requestAnimationFrame(checkFrame);
      };

      activeTimeUpdate = () => {
        handleProgressTick();
      };
      activeErrHandler = () => {
        if (mySession !== state.etsAudioSession || state.audioActiveId !== fullPlayerId) return;
        stopSelf(false, "Không tải được file MP3 gốc ETS (không dùng giọng đọc AI).");
      };

      audioEl.addEventListener("timeupdate", activeTimeUpdate);
      audioEl.addEventListener("error", activeErrHandler);

      const beginPlayback = () => {
        if (mySession !== state.etsAudioSession || state.audioActiveId !== fullPlayerId) return;
        try {
          if (Math.abs(audioEl.currentTime - clampedTrackTime) > 0.15) {
            pendingSeekTarget = clampedTrackTime;
            pendingSeekUntilMs = Date.now() + 600;
            audioEl.currentTime = clampedTrackTime;
          }
        } catch {
          pendingSeekTarget = null;
        }
        audioEl.playbackRate = state.audioPlaybackRate;
        const pp = audioEl.play();
        activeRaf = window.requestAnimationFrame(checkFrame);
        if (pp && typeof pp.catch === "function") {
          pp.catch(() => {
            if (mySession !== state.etsAudioSession || state.audioActiveId !== fullPlayerId) return;
            stopSelf(false, "Trình duyệt chặn tự phát audio. Hãy bấm nút Phát lại.");
          });
        }
      };

      if (audioEl.readyState >= 1) {
        beginPlayback();
      } else {
        activeBadgeEl.textContent = "Đang nạp audio gốc ETS...";
        activeLoadedHandler = () => {
          activeLoadedHandler = null;
          beginPlayback();
        };
        audioEl.addEventListener("loadedmetadata", activeLoadedHandler, { once: true });
        if (audioEl.error) {
          activeErrHandler();
        } else if (audioEl.networkState === 0 || audioEl.networkState === 3) {
          audioEl.load();
        }
      }
    };

    const startTimelineAt = (tPos, scrollToTarget = false) => {
      const clamped = Math.max(0, Math.min(Math.max(0, timeline.totalDur - 0.05), tPos));
      const mapped = mapTimelineToSpan(timeline, clamped);
      if (!mapped) return;

      stopInlineAudio();
      if (!state.timerRunning && state.currentPack) {
        startTimer();
      }
      setVisible(errNoteEl, false);
      errNoteEl.textContent = "";

      const mySession = ++state.etsAudioSession;
      state.audioActiveId = fullPlayerId;
      state.audioStopFn = () => stopSelf(true);
      lastHighlightedCueIdx = -2;
      bar.classList.add("is-playing");
      playBtn.textContent = "⏸ Tạm dừng";

      startSpanAt(mapped.spanIndex, mapped.trackTime, mySession, scrollToTarget);
    };

    const seekToTime = (targetPos, shouldPlay = false, scrollToTarget = false) => {
      const clamped = Math.max(0, Math.min(Math.max(0, timeline.totalDur - 0.05), targetPos));
      const isPlaying = state.audioActiveId === fullPlayerId;
      savedPos = clamped;
      state.fullAudioPosMap.set(scopeKey, savedPos);
      updateScrubberUi(savedPos);
      const cueInfo = findCueAtTimeline(timeline, savedPos);

      if (shouldPlay || isPlaying) {
        const mapped = mapTimelineToSpan(timeline, savedPos);
        if (!mapped) return;
        if (
          isPlaying &&
          activeAudioRef &&
          activeSpanIdx === mapped.spanIndex &&
          activeAudioRef.readyState >= 1
        ) {
          try {
            pendingSeekTarget = mapped.trackTime;
            pendingSeekUntilMs = Date.now() + 600;
            activeAudioRef.currentTime = mapped.trackTime;
          } catch {
            pendingSeekTarget = null;
            startTimelineAt(savedPos, scrollToTarget);
            return;
          }
          updateActiveCueUi(cueInfo, true, scrollToTarget);
          if (activeAudioRef.paused) {
            const pp = activeAudioRef.play();
            if (pp && typeof pp.catch === "function") pp.catch(() => {});
          }
        } else {
          startTimelineAt(savedPos, scrollToTarget);
        }
      } else {
        playBtn.textContent = playBtnLabel(savedPos);
        updateActiveCueUi(cueInfo, false, scrollToTarget);
      }
    };

    const seekToCue = (cueIdx, autoPlay = true, scrollToTarget = false) => {
      const cue = timeline.cues[cueIdx];
      if (!cue) return;
      seekToTime(cue.tStart, autoPlay, scrollToTarget);
    };

    // Event wiring for Play/Pause, Scrubber, Transport buttons, Directions toggle
    playBtn.addEventListener("click", () => {
      if (state.audioActiveId === fullPlayerId) {
        stopInlineAudio();
        return;
      }
      const startFrom = savedPos >= timeline.totalDur - 0.25 ? 0 : savedPos;
      startTimelineAt(startFrom, false);
    });

    scrubberEl.addEventListener("pointerdown", () => {
      scrubbing = true;
    });
    scrubberEl.addEventListener("pointerup", () => {
      scrubbing = false;
    });
    scrubberEl.addEventListener("pointercancel", () => {
      scrubbing = false;
    });
    scrubberEl.addEventListener("input", () => {
      scrubbing = true;
      const val = parseFloat(scrubberEl.value);
      if (Number.isFinite(val)) {
        updateScrubberUi(val);
        const previewInfo = findCueAtTimeline(timeline, val);
        activeBadgeEl.textContent = formatActiveBadgeText(
          previewInfo,
          state.audioActiveId === fullPlayerId ? "playing" : "paused"
        );
      }
    });
    scrubberEl.addEventListener("change", () => {
      scrubbing = false;
      const val = parseFloat(scrubberEl.value);
      if (Number.isFinite(val)) {
        seekToTime(val, false, false);
      }
    });

    const btnPrevCue = el(
      "button",
      { type: "button", className: "inline-audio-jump-btn", title: "Chuyển về đoạn nghe trước" },
      "⏮ Đoạn trước"
    );
    const btnBack5 = el(
      "button",
      { type: "button", className: "inline-audio-jump-btn", title: "Tua lùi 5 giây" },
      "↺ -5s"
    );
    const btnFwd5 = el(
      "button",
      { type: "button", className: "inline-audio-jump-btn", title: "Tua tới 5 giây" },
      "+5s ↻"
    );
    const btnNextCue = el(
      "button",
      { type: "button", className: "inline-audio-jump-btn", title: "Chuyển sang đoạn nghe tiếp theo" },
      "Đoạn sau ⏭"
    );
    const btnRestart = el(
      "button",
      { type: "button", className: "inline-audio-jump-btn", title: "Phát lại từ đầu bài nghe" },
      "⟲ Từ đầu"
    );

    btnPrevCue.addEventListener("click", () => {
      const isPlaying = state.audioActiveId === fullPlayerId;
      const curPos = getCurrentTimelinePos();
      const cueInfo = findCueAtTimeline(timeline, curPos);
      if (cueInfo.inDirections) {
        seekToTime(0, isPlaying, false);
      } else if (cueInfo.cueIndex >= 0) {
        const curCue = timeline.cues[cueInfo.cueIndex];
        if (isPlaying && curPos - curCue.tStart > 3.0) {
          seekToCue(cueInfo.cueIndex, true, true);
        } else if (cueInfo.cueIndex > 0) {
          seekToCue(cueInfo.cueIndex - 1, isPlaying, true);
        } else if (timeline.useDir) {
          seekToTime(0, isPlaying, false);
        } else {
          seekToCue(0, isPlaying, true);
        }
      }
    });

    btnBack5.addEventListener("click", () => {
      const isPlaying = state.audioActiveId === fullPlayerId;
      seekToTime(getCurrentTimelinePos() - 5, isPlaying, false);
    });

    btnFwd5.addEventListener("click", () => {
      const isPlaying = state.audioActiveId === fullPlayerId;
      seekToTime(getCurrentTimelinePos() + 5, isPlaying, false);
    });

    btnNextCue.addEventListener("click", () => {
      const isPlaying = state.audioActiveId === fullPlayerId;
      const curPos = getCurrentTimelinePos();
      const cueInfo = findCueAtTimeline(timeline, curPos);
      if (cueInfo.inDirections && timeline.cues.length > 0) {
        seekToCue(0, isPlaying, true);
      } else if (cueInfo.cueIndex >= 0 && cueInfo.cueIndex + 1 < timeline.cues.length) {
        seekToCue(cueInfo.cueIndex + 1, isPlaying, true);
      }
    });

    btnRestart.addEventListener("click", () => {
      startTimelineAt(0, false);
    });

    let dirToggleEl = null;
    if (timeline.hasDir) {
      const dirChk = el("input", {
        type: "checkbox",
        checked: Boolean(state.fullAudioIncludeDirections),
        onChange: () => {
          const isPlaying = state.audioActiveId === fullPlayerId;
          const oldTimeline = timeline;
          const oldPos = getCurrentTimelinePos();
          state.fullAudioIncludeDirections = Boolean(dirChk.checked);
          timeline = computeFullAudioTimeline(fullAudioSpec, state.fullAudioIncludeDirections);

          let nextPos = oldPos;
          if (!oldTimeline.useDir && timeline.useDir) {
            nextPos = !isPlaying && oldPos <= 0.1 ? 0 : Math.min(timeline.totalDur, oldPos + timeline.dirLead);
          } else if (oldTimeline.useDir && !timeline.useDir) {
            nextPos = Math.max(0, Math.min(timeline.totalDur, oldPos - oldTimeline.dirLead));
          } else {
            nextPos = Math.min(timeline.totalDur, oldPos);
          }

          scrubberEl.max = timeline.totalDur.toFixed(1);
          durTimeEl.textContent = formatAudioClock(timeline.totalDur);
          savedPos = nextPos;
          state.fullAudioPosMap.set(scopeKey, savedPos);
          updateScrubberUi(savedPos);
          syncCueTimestampBadges();

          if (isPlaying && oldTimeline.useDir && !timeline.useDir && oldPos < oldTimeline.dirLead) {
            seekToTime(0, true, false);
          } else {
            const cueInfo = findCueAtTimeline(timeline, savedPos);
            activeBadgeEl.textContent = formatActiveBadgeText(
              cueInfo,
              isPlaying ? "playing" : savedPos > 0.5 ? "paused" : "ready"
            );
            if (!isPlaying) {
              playBtn.textContent = playBtnLabel(savedPos);
            }
          }
        },
      });
      dirToggleEl = el(
        "label",
        {
          className: "full-audio-toggle",
          title: "Bật để nghe cả phần đọc hướng dẫn (Directions) đầu Part như thi thật",
        },
        dirChk,
        el("span", null, "Gồm đọc Directions đầu Part")
      );
    }

    const togglesWrap =
      dirToggleEl || showPart2BlindToggle
        ? el(
            "div",
            { className: "full-audio-toggles" },
            dirToggleEl,
            showPart2BlindToggle ? buildPart2BlindToggleCheckbox() : null
          )
        : null;

    const bar = el(
      "div",
      {
        className: "full-audio-bar",
        role: "region",
        "aria-label": "Trình phát Full Audio Listening",
        dataset: { scopeKey },
      },
      el(
        "div",
        { className: "full-audio-top" },
        playBtn,
        activeBadgeEl,
        statusBadgeEl,
        togglesWrap
      ),
      el("div", { className: "full-audio-seek-row" }, curTimeEl, scrubberEl, durTimeEl),
      el(
        "div",
        { className: "full-audio-controls-row" },
        el(
          "div",
          {
            className: "full-audio-transport",
            role: "group",
            "aria-label": "Điều khiển đoạn Full Audio",
          },
          btnPrevCue,
          btnBack5,
          btnFwd5,
          btnNextCue,
          btnRestart
        ),
        buildAudioSpeedGroup()
      ),
      errNoteEl
    );

    const findCueIndexForGroup = (audioGroupId, firstQid) => {
      if (audioGroupId) {
        const idx = timeline.cues.findIndex((c) => c.audio_group_id === audioGroupId);
        if (idx >= 0) return idx;
      }
      if (firstQid) {
        const idx = timeline.cues.findIndex(
          (c) => Array.isArray(c.qids) && c.qids.includes(firstQid)
        );
        if (idx >= 0) return idx;
      }
      return -1;
    };

    const findCueIndexForQid = (qid) => {
      if (!qid) return -1;
      return timeline.cues.findIndex(
        (c) => Array.isArray(c.qids) && c.qids.includes(qid)
      );
    };

    state.activeFullAudioCtrl = {
      scopeKey,
      spec: fullAudioSpec,
      getTimeline: () => timeline,
      getCueTimeSec: (cueIdx) => {
        const c = timeline.cues[cueIdx];
        return c ? c.tStart : null;
      },
      seekToCue,
      seekToTime,
      registerCueTimeEl: (cueIdx, node) => {
        cueTimeRegistry.push({ cueIdx, node });
      },
      findCueIndexForGroup,
      findCueIndexForQid,
    };

    return bar;
  }

  function buildGroupAudioStrip(group, playerKey, isGroupGraded, fullCtrl, opts = {}) {
    const audioSpec = group.groupAudio || {};
    const pairedWithInline = opts.pairedWithInline !== false;
    const firstQid =
      Array.isArray(group.questions) && group.questions[0] ? group.questions[0].qid : "";
    const cueIdx = fullCtrl ? fullCtrl.findCueIndexForGroup(group.audioGroupId, firstQid) : -1;
    const scriptLines = Array.isArray(audioSpec.script_lines) ? audioSpec.script_lines : [];
    const partLabel = audioSpec.part || (group.questions[0] && group.questions[0].part) || "Part 3";
    const rangeLabel = audioSpec.group_label || "";
    const stripTitle = rangeLabel ? `${partLabel} · ${rangeLabel}` : partLabel;

    let timeBadge = null;
    if (cueIdx >= 0 && fullCtrl) {
      const cueSec = fullCtrl.getCueTimeSec(cueIdx);
      timeBadge = el(
        "span",
        { className: "badge badge-muted group-audio-time-badge" },
        `Mốc ${formatAudioClock(cueSec)}`
      );
      fullCtrl.registerCueTimeEl(cueIdx, timeBadge);
    } else if (!pairedWithInline && audioSpec.mode === "ets_audio_missing") {
      timeBadge = el("span", { className: "badge badge-warn" }, "Thiếu MP3 ETS");
    }

    const jumpBtn =
      cueIdx >= 0 && fullCtrl
        ? el(
            "button",
            {
              type: "button",
              className: "btn btn-secondary btn-sm group-audio-jump-btn",
              title: "Phát liên tục từ đoạn hội thoại / bài nói này trên thanh Full Audio",
              onClick: () => fullCtrl.seekToCue(cueIdx, true, false),
            },
            "▶ Nghe full từ đây"
          )
        : null;

    let revealBtn = null;
    let scriptPreviewEl = null;
    if (!pairedWithInline && !isGroupGraded && scriptLines.length > 0) {
      const isShown = state.audioRevealMap.get(playerKey) === true;
      scriptPreviewEl = el("div", {
        className: "inline-audio-script-preview",
        hidden: !isShown,
      });
      for (const line of scriptLines) {
        scriptPreviewEl.appendChild(
          el(
            "p",
            { className: "inline-audio-script-line" },
            el("strong", null, `${line.speaker || "Speaker"}: `),
            line.text || ""
          )
        );
      }
      revealBtn = el(
        "button",
        {
          type: "button",
          className: "btn btn-secondary btn-sm",
          onClick: () => {
            const nextShown = !(state.audioRevealMap.get(playerKey) === true);
            state.audioRevealMap.set(playerKey, nextShown);
            setVisible(scriptPreviewEl, nextShown);
            revealBtn.textContent = nextShown ? "Ẩn script" : "Hiện script";
          },
        },
        isShown ? "Ẩn script" : "Hiện script"
      );
    }

    const missingNote =
      !pairedWithInline && !isGroupGraded && audioSpec.mode === "ets_audio_missing" && audioSpec.audio_note
        ? el("div", { className: "inline-audio-note" }, String(audioSpec.audio_note))
        : null;

    return el(
      "div",
      {
        className: `group-audio-strip${isGroupGraded ? " is-graded" : ""}`,
        dataset: { audioStripKey: playerKey },
      },
      el(
        "div",
        { className: "group-audio-strip-row" },
        el(
          "div",
          { className: "group-audio-strip-info" },
          el("span", { className: "group-audio-strip-label" }, stripTitle),
          timeBadge
        ),
        el("div", { className: "group-audio-strip-actions" }, jumpBtn, revealBtn)
      ),
      missingNote,
      scriptPreviewEl
    );
  }

  function buildInlineAudioPlayer(audioSpec, playerKey, targetNode, isGraded, opts = {}) {
    const isGroup = audioSpec.scope === "group";
    const startSec = Number(audioSpec.start_sec);
    const endSec = Number(audioSpec.end_sec);
    const hasMp3Segment =
      audioSpec.mode === "mp3_segment" &&
      typeof audioSpec.mp3_url === "string" &&
      isSafeUrl(audioSpec.mp3_url) &&
      Number.isFinite(startSec) &&
      Number.isFinite(endSec) &&
      endSec > startSec;
    const segDur = hasMp3Segment ? Math.max(0.5, endSec - startSec) : 0;
    const dlgStartSec = Number(audioSpec.dialogue_start_sec);
    const hasDlgJump =
      hasMp3Segment &&
      isGroup &&
      Number.isFinite(dlgStartSec) &&
      dlgStartSec > startSec + 1.0 &&
      dlgStartSec < endSec - 1.0;
    const scriptLines = Array.isArray(audioSpec.script_lines) ? audioSpec.script_lines : [];

    const statusEl = el(
      "span",
      { className: "inline-audio-status" },
      hasMp3Segment ? `Sẵn sàng · ${formatAudioClock(segDur)}` : "Chưa có file MP3 gốc ETS"
    );

    let savedRel = hasMp3Segment
      ? Math.max(0, Math.min(segDur, Number(state.audioPosMap.get(playerKey)) || 0))
      : 0;

    const playBtnLabel = (rel) => {
      if (!hasMp3Segment) {
        return "Chưa có MP3 gốc ETS";
      }
      if (rel > 0.3 && rel < segDur - 0.3) {
        return `▶ Tiếp tục (${formatAudioClock(rel)})`;
      }
      return isGroup ? "▶ Nghe hội thoại / bài nói" : "▶ Nghe audio";
    };

    const playBtn = el(
      "button",
      {
        type: "button",
        className: "btn btn-primary btn-sm inline-audio-play-btn",
        disabled: !hasMp3Segment,
      },
      playBtnLabel(savedRel)
    );

    const speedGroup = hasMp3Segment ? buildAudioSpeedGroup() : null;

    // Optional blind-listening / script reveal toggle (before grading)
    let revealBtn = null;
    let scriptPreviewEl = null;

    if (!isGraded) {
      if (isGroup && scriptLines.length > 0) {
        const isShown = state.audioRevealMap.get(playerKey) === true;
        scriptPreviewEl = el("div", {
          className: "inline-audio-script-preview",
          hidden: !isShown,
        });
        for (const line of scriptLines) {
          scriptPreviewEl.appendChild(
            el(
              "p",
              { className: "inline-audio-script-line" },
              el("strong", null, `${line.speaker || "Speaker"}: `),
              line.text || ""
            )
          );
        }
        revealBtn = el(
          "button",
          {
            type: "button",
            className: "btn btn-secondary btn-sm",
            onClick: () => {
              const nextShown = !(state.audioRevealMap.get(playerKey) === true);
              state.audioRevealMap.set(playerKey, nextShown);
              setVisible(scriptPreviewEl, nextShown);
              revealBtn.textContent = nextShown ? "Ẩn script" : "Hiện script";
            },
          },
          isShown ? "Ẩn script" : "Hiện script"
        );
      } else if (!isGroup && targetNode) {
        const blindClass = "is-blind-listening";
        const isPart2 = audioSpec.part === "Part 2";
        const defaultBlind = isPart2
          ? audioSpec.mode === "mp3_segment"
            ? Boolean(state.part2GlobalBlind)
            : Boolean(audioSpec.hide_text_default)
          : Boolean(audioSpec.hide_text_default);
        const curBlind = state.audioRevealMap.has(playerKey)
          ? Boolean(state.audioRevealMap.get(playerKey))
          : defaultBlind;
        targetNode.classList.toggle(blindClass, curBlind);
        if (isPart2) {
          targetNode.dataset.part2BlindKey = playerKey;
        }

        const labelFor = (blind) => (blind ? "Hiện chữ" : "Ẩn chữ (Nghe thuần)");

        revealBtn = el(
          "button",
          {
            type: "button",
            className: "btn btn-secondary btn-sm",
            dataset: isPart2 ? { part2BlindBtn: "true" } : null,
            onClick: () => {
              const nowBlind = !targetNode.classList.contains(blindClass);
              targetNode.classList.toggle(blindClass, nowBlind);
              state.audioRevealMap.set(playerKey, nowBlind);
              revealBtn.textContent = labelFor(nowBlind);
              if (isPart2) {
                syncGlobalPart2BlindCheckboxFromCards();
              }
            },
          },
          labelFor(curBlind)
        );
      }
    }

    let seekRow = null;
    let jumpRow = null;
    let scrubberEl = null;
    let curTimeEl = null;
    let loopBtn = null;

    const updateScrubberUi = (rel) => {
      if (!hasMp3Segment || !scrubberEl || !curTimeEl) return;
      const clamped = Math.max(0, Math.min(segDur, rel));
      scrubberEl.value = clamped.toFixed(1);
      const pct = segDur > 0 ? Math.min(100, (clamped / segDur) * 100) : 0;
      scrubberEl.style.setProperty("--scrub-pct", `${pct.toFixed(1)}%`);
      curTimeEl.textContent = formatAudioClock(clamped);
    };

    if (hasMp3Segment) {
      curTimeEl = el("span", { className: "inline-audio-time" }, formatAudioClock(savedRel));
      const durTimeEl = el("span", { className: "inline-audio-time" }, formatAudioClock(segDur));
      scrubberEl = el("input", {
        type: "range",
        className: "inline-audio-scrubber",
        min: "0",
        max: segDur.toFixed(1),
        step: "0.1",
        value: savedRel.toFixed(1),
        "aria-label": "Tua vị trí đoạn nghe",
      });
      updateScrubberUi(savedRel);

      seekRow = el("div", { className: "inline-audio-seek-row" }, curTimeEl, scrubberEl, durTimeEl);

      const isLoopOn = state.audioLoopMap.get(playerKey) === true;
      loopBtn = el(
        "button",
        {
          type: "button",
          className: `inline-audio-jump-btn${isLoopOn ? " active" : ""}`,
          "aria-pressed": isLoopOn ? "true" : "false",
          title: "Tự động lặp lại đoạn nghe này",
        },
        isLoopOn ? "🔁 Đang lặp" : "🔁 Lặp đoạn"
      );

      const btnBack3 = el(
        "button",
        { type: "button", className: "inline-audio-jump-btn", title: "Tua lùi 3 giây" },
        "↺ -3s"
      );
      const btnBack5 = el(
        "button",
        { type: "button", className: "inline-audio-jump-btn", title: "Tua lùi 5 giây" },
        "-5s"
      );
      const btnFwd5 = el(
        "button",
        { type: "button", className: "inline-audio-jump-btn", title: "Tua tới 5 giây" },
        "+5s"
      );
      const btnRestart = el(
        "button",
        { type: "button", className: "inline-audio-jump-btn", title: "Phát lại từ đầu đoạn" },
        "⟲ Từ đầu"
      );
      const btnDlg = hasDlgJump
        ? el(
            "button",
            {
              type: "button",
              className: "inline-audio-jump-btn",
              title: "Bỏ qua lời giới thiệu, nhảy thẳng vào hội thoại/bài nói",
            },
            "↳ Hội thoại"
          )
        : null;

      jumpRow = el(
        "div",
        { className: "inline-audio-jump-row", role: "group", "aria-label": "Điều khiển tua đoạn nghe" },
        btnBack3,
        btnBack5,
        btnFwd5,
        btnRestart,
        btnDlg,
        loopBtn
      );

      let activeAudioRef = null;
      let activeRaf = null;
      let activeTimeUpdate = null;
      let activeErrHandler = null;
      let activeLoadedHandler = null;
      let scrubbing = false;

      const setIdleSegUi = (msg, relForLabel) => {
        box.classList.remove("is-playing");
        if (targetNode && targetNode.classList) {
          targetNode.classList.remove("is-active-audio");
        }
        const r = typeof relForLabel === "number" ? relForLabel : savedRel;
        playBtn.textContent =
          r > 0.3 && r < segDur - 0.3
            ? `▶ Tiếp tục (${formatAudioClock(r)})`
            : isGroup
              ? "▶ Nghe lại hội thoại / bài nói"
              : "▶ Nghe lại";
        if (msg) statusEl.textContent = msg;
      };

      const detachListeners = (audioEl) => {
        if (activeRaf !== null) {
          window.cancelAnimationFrame(activeRaf);
          activeRaf = null;
        }
        if (audioEl && activeTimeUpdate) {
          audioEl.removeEventListener("timeupdate", activeTimeUpdate);
          activeTimeUpdate = null;
        }
        if (audioEl && activeErrHandler) {
          audioEl.removeEventListener("error", activeErrHandler);
          activeErrHandler = null;
        }
        if (audioEl && activeLoadedHandler) {
          audioEl.removeEventListener("loadedmetadata", activeLoadedHandler);
          activeLoadedHandler = null;
        }
      };

      const startSegmentAt = (relOffset) => {
        const clampedRel = Math.max(0, Math.min(segDur - 0.1, relOffset));
        stopInlineAudio();
        if (!state.timerRunning && state.currentPack) {
          startTimer();
        }

        const mySession = ++state.etsAudioSession;
        state.audioActiveId = playerKey;
        savedRel = clampedRel;
        state.audioPosMap.set(playerKey, savedRel);
        updateScrubberUi(savedRel);
        box.classList.add("is-playing");
        setActiveAudioHighlight(targetNode);
        playBtn.textContent = "⏸ Tạm dừng";
        statusEl.textContent = "Đang nạp audio gốc...";

        const audioEl = getOrCreateEtsAudio(audioSpec.mp3_url);
        activeAudioRef = audioEl;
        audioEl.playbackRate = state.audioPlaybackRate;

        const stopSelf = (saveCurrentPos = true, msg = "Đã tạm dừng") => {
          detachListeners(audioEl);
          let posToSave = savedRel;
          if (saveCurrentPos && activeAudioRef && !activeAudioRef.seeking) {
            const rawRel = activeAudioRef.currentTime - startSec;
            if (Number.isFinite(rawRel)) {
              posToSave = Math.max(0, Math.min(segDur, rawRel));
            }
          }
          try {
            audioEl.pause();
          } catch {
            // Ignore pause error
          }
          activeAudioRef = null;
          savedRel = posToSave >= segDur - 0.25 ? 0 : posToSave;
          state.audioPosMap.set(playerKey, savedRel);
          if (state.audioActiveId === playerKey) {
            state.audioActiveId = null;
            state.audioStopFn = null;
          }
          setIdleSegUi(msg, savedRel);
        };

        state.audioStopFn = () => stopSelf(true, "Đã tạm dừng");

        const handleSegProgress = () => {
          if (mySession !== state.etsAudioSession || state.audioActiveId !== playerKey) {
            return false;
          }
          if (audioEl.seeking) return true;
          const curRel = audioEl.currentTime - startSec;
          if (curRel >= segDur - 0.05 || audioEl.ended) {
            if (state.audioLoopMap.get(playerKey) === true) {
              audioEl.currentTime = startSec;
              savedRel = 0;
              state.audioPosMap.set(playerKey, 0);
              updateScrubberUi(0);
              statusEl.textContent = `Đang lặp đoạn · ${state.audioPlaybackRate}×`;
              const lp = audioEl.play();
              if (lp && typeof lp.catch === "function") lp.catch(() => {});
              return true;
            }
            detachListeners(audioEl);
            try {
              audioEl.pause();
            } catch {
              // Ignore pause error
            }
            activeAudioRef = null;
            savedRel = 0;
            state.audioPosMap.set(playerKey, 0);
            updateScrubberUi(segDur);
            if (state.audioActiveId === playerKey) {
              state.audioActiveId = null;
              state.audioStopFn = null;
            }
            setIdleSegUi("Đã phát xong", 0);

            // Optional Part 2 auto-advance ONLY when explicitly enabled on Part 2 toolbar
            if (opts.allowP2AutoNext && state.p2AutoNext === true) {
              const myIdx = state.p2InlineStarters.findIndex((s) => s.playerKey === playerKey);
              if (myIdx >= 0) {
                for (let nxt = myIdx + 1; nxt < state.p2InlineStarters.length; nxt++) {
                  const candidate = state.p2InlineStarters[nxt];
                  if (candidate && candidate.card && !candidate.card.hidden) {
                    candidate.card.scrollIntoView({ behavior: "smooth", block: "center" });
                    candidate.start();
                    break;
                  }
                }
              }
            }
            return false;
          }
          if (!scrubbing && Number.isFinite(curRel)) {
            savedRel = Math.max(0, curRel);
            state.audioPosMap.set(playerKey, savedRel);
            updateScrubberUi(savedRel);
          }
          return true;
        };

        const checkFrame = () => {
          if (!handleSegProgress()) return;
          activeRaf = window.requestAnimationFrame(checkFrame);
        };

        activeTimeUpdate = () => {
          handleSegProgress();
        };
        activeErrHandler = () => {
          if (mySession !== state.etsAudioSession || state.audioActiveId !== playerKey) return;
          stopSelf(false, "Không tải được file MP3 gốc ETS (không dùng giọng đọc AI)");
        };

        audioEl.addEventListener("timeupdate", activeTimeUpdate);
        audioEl.addEventListener("error", activeErrHandler);

        const beginPlayback = () => {
          if (mySession !== state.etsAudioSession || state.audioActiveId !== playerKey) return;
          const targetAbs = startSec + clampedRel;
          try {
            if (Math.abs(audioEl.currentTime - targetAbs) > 0.15) {
              audioEl.currentTime = targetAbs;
            }
          } catch {
            // Seek will apply after metadata stabilizes
          }
          audioEl.playbackRate = state.audioPlaybackRate;
          const pp = audioEl.play();
          statusEl.textContent =
            state.audioLoopMap.get(playerKey) === true
              ? `Đang lặp đoạn · ${state.audioPlaybackRate}×`
              : `Giọng gốc ETS · ${state.audioPlaybackRate}×`;
          activeRaf = window.requestAnimationFrame(checkFrame);
          if (pp && typeof pp.catch === "function") {
            pp.catch(() => {
              if (mySession !== state.etsAudioSession || state.audioActiveId !== playerKey) return;
              stopSelf(false, "Trình duyệt chặn tự phát");
            });
          }
        };

        if (audioEl.readyState >= 1) {
          beginPlayback();
        } else {
          activeLoadedHandler = () => {
            activeLoadedHandler = null;
            beginPlayback();
          };
          audioEl.addEventListener("loadedmetadata", activeLoadedHandler, { once: true });
          if (audioEl.error) {
            activeErrHandler();
          } else if (audioEl.networkState === 0 || audioEl.networkState === 3) {
            audioEl.load();
          }
        }
      };

      if (opts.registerP2Starter && audioSpec.part === "Part 2" && !isGroup) {
        state.p2InlineStarters.push({
          playerKey,
          card: targetNode,
          start: () => startSegmentAt(0),
        });
      }

      const seekRelative = (targetRel, autoPlay = false) => {
        const clamped = Math.max(0, Math.min(segDur - 0.05, targetRel));
        savedRel = clamped;
        state.audioPosMap.set(playerKey, savedRel);
        updateScrubberUi(savedRel);
        if (state.audioActiveId === playerKey && activeAudioRef && activeAudioRef.readyState >= 1) {
          activeAudioRef.currentTime = startSec + savedRel;
        } else if (autoPlay) {
          startSegmentAt(savedRel);
        } else {
          playBtn.textContent = playBtnLabel(savedRel);
          statusEl.textContent = `Vị trí ${formatAudioClock(savedRel)} / ${formatAudioClock(segDur)}`;
        }
      };

      playBtn.addEventListener("click", () => {
        if (state.audioActiveId === playerKey) {
          stopInlineAudio();
          return;
        }
        const startFrom = savedRel >= segDur - 0.25 ? 0 : savedRel;
        startSegmentAt(startFrom);
      });

      scrubberEl.addEventListener("pointerdown", () => {
        scrubbing = true;
      });
      scrubberEl.addEventListener("pointerup", () => {
        scrubbing = false;
      });
      scrubberEl.addEventListener("pointercancel", () => {
        scrubbing = false;
      });
      scrubberEl.addEventListener("input", () => {
        scrubbing = true;
        const val = parseFloat(scrubberEl.value);
        if (Number.isFinite(val)) {
          updateScrubberUi(val);
        }
      });
      scrubberEl.addEventListener("change", () => {
        scrubbing = false;
        const val = parseFloat(scrubberEl.value);
        if (Number.isFinite(val)) {
          seekRelative(val, false);
        }
      });

      const currentPos = () => {
        if (state.audioActiveId === playerKey && activeAudioRef && activeAudioRef.readyState >= 1) {
          return Math.max(0, Math.min(segDur, activeAudioRef.currentTime - startSec));
        }
        return savedRel;
      };

      btnBack3.addEventListener("click", () => seekRelative(currentPos() - 3, false));
      btnBack5.addEventListener("click", () => seekRelative(currentPos() - 5, false));
      btnFwd5.addEventListener("click", () => seekRelative(currentPos() + 5, false));
      btnRestart.addEventListener("click", () => startSegmentAt(0));
      if (btnDlg) {
        btnDlg.addEventListener("click", () => startSegmentAt(dlgStartSec - startSec));
      }
      loopBtn.addEventListener("click", () => {
        const nextLoop = !(state.audioLoopMap.get(playerKey) === true);
        state.audioLoopMap.set(playerKey, nextLoop);
        loopBtn.classList.toggle("active", nextLoop);
        loopBtn.setAttribute("aria-pressed", nextLoop ? "true" : "false");
        loopBtn.textContent = nextLoop ? "🔁 Đang lặp" : "🔁 Lặp đoạn";
        if (state.audioActiveId === playerKey) {
          statusEl.textContent = nextLoop
            ? `Đang lặp đoạn · ${state.audioPlaybackRate}×`
            : `Giọng gốc ETS · ${state.audioPlaybackRate}×`;
        }
      });
    }

    const noteEl = audioSpec.audio_note
      ? el("div", { className: "inline-audio-note" }, String(audioSpec.audio_note))
      : null;

    const box = el(
      "div",
      {
        className: `inline-audio-box${hasMp3Segment ? " is-ets-segment" : ""}`,
        dataset: { audioKey: playerKey },
      },
      el(
        "div",
        { className: "inline-audio-top" },
        playBtn,
        el(
          "span",
          { className: "inline-audio-title" },
          audioSpec.group_label
            ? `${audioSpec.group_label} · ${audioSpec.source_label || "Audio ETS"}`
            : audioSpec.source_label || "Giọng gốc ETS"
        ),
        hasMp3Segment
          ? el("span", { className: "badge badge-ok" }, "Giọng gốc ETS")
          : el("span", { className: "badge badge-muted" }, "Thiếu MP3 ETS"),
        speedGroup,
        revealBtn,
        statusEl
      ),
      seekRow,
      jumpRow,
      noteEl,
      scriptPreviewEl
    );

    return box;
  }

  function groupConsecutiveContextQuestions(questions) {
    const groups = [];
    for (const q of questions) {
      const ctxId =
        q.context_id !== null && q.context_id !== undefined
          ? String(q.context_id).trim()
          : "";
      const audGroupId =
        q.audio_group_id !== null && q.audio_group_id !== undefined
          ? String(q.audio_group_id).trim()
          : "";
      const groupKey = ctxId || audGroupId;
      const prev = groups.length > 0 ? groups[groups.length - 1] : null;
      if (groupKey && prev && prev.groupKey === groupKey) {
        prev.questions.push(q);
        if (!prev.contextHtml && q.context_html) {
          prev.contextHtml = q.context_html;
        }
        if (!prev.groupAudio && q.audio && q.audio.scope === "group") {
          prev.groupAudio = q.audio;
        }
      } else {
        groups.push({
          groupKey,
          contextId: ctxId,
          contextHtml: ctxId ? q.context_html || "" : "",
          audioGroupId: audGroupId,
          groupAudio: q.audio && q.audio.scope === "group" ? q.audio : null,
          questions: [q],
        });
      }
    }
    return groups;
  }

  function buildQuestionCard(q, gradeRes, audioOpts = {}) {
    const chosenLetter = state.answers[q.qid] || "";
    const isGradedAnswered = Boolean(gradeRes && (gradeRes.is_answered ?? gradeRes.chosen));
    const cardClasses = ["question-card"];
    if (gradeRes) {
      cardClasses.push(
        !isGradedAnswered ? "is-unanswered" : gradeRes.is_correct ? "is-correct" : "is-wrong"
      );
    }

    const headerBadges = [];
    if (audioOpts.fullAudioCtrl && q.part === "Part 2") {
      const cueIdx = audioOpts.fullAudioCtrl.findCueIndexForQid(q.qid);
      if (cueIdx >= 0) {
        headerBadges.push(
          el(
            "button",
            {
              type: "button",
              className: "btn btn-secondary btn-sm p2-full-jump-btn",
              title: "Nghe full liên tục từ câu Part 2 này trên thanh Full Audio",
              onClick: () => audioOpts.fullAudioCtrl.seekToCue(cueIdx, true, false),
            },
            "▶ Nghe full từ đây"
          )
        );
      }
    }
    if (q.part) {
      headerBadges.push(el("span", { className: "badge badge-muted" }, q.part));
    }
    if (q.ets_target) {
      headerBadges.push(
        el("span", { className: "badge badge-muted" }, `Mục tiêu ${q.ets_target}s`)
      );
    }
    if (gradeRes) {
      if (gradeRes.is_correct) {
        headerBadges.push(el("span", { className: "badge badge-ok" }, "✓ Đúng"));
      } else if (isGradedAnswered) {
        headerBadges.push(el("span", { className: "badge badge-warn" }, "✗ Sai"));
      } else {
        headerBadges.push(
          el("span", { className: "badge badge-muted" }, "Chưa chọn")
        );
      }
      if (
        typeof gradeRes.seconds === "number" &&
        Number.isFinite(gradeRes.seconds) &&
        gradeRes.seconds > 0
      ) {
        headerBadges.push(
          el(
            "span",
            {
              className: `badge ${
                gradeRes.pace_ok === false ? "badge-warn" : "badge-ok"
              }`,
            },
            `${Math.round(gradeRes.seconds)}s`
          )
        );
      }
    }

    const qNumLabel =
      q.global_num !== undefined && q.global_num !== null
        ? `Câu ${q.global_num}`
        : q.local_num !== undefined && q.local_num !== null
        ? `Câu ${q.local_num}`
        : q.qid;

    const headerEl = el(
      "div",
      { className: "question-header" },
      el(
        "div",
        {
          className: "question-title-wrap",
          style: { display: "flex", flexWrap: "wrap", alignItems: "center", gap: "6px" },
        },
        el("strong", null, qNumLabel),
        q.qid
          ? el("span", { className: "badge badge-muted" }, q.qid)
          : null
      ),
      el(
        "div",
        {
          className: "question-badges",
          style: { display: "flex", flexWrap: "wrap", alignItems: "center", gap: "6px" },
        },
        headerBadges
      )
    );

    const stemEl = el("div", { className: "question-stem" });
    if (q.stem_html) {
      mountTrustedHtml(stemEl, q.stem_html);
    } else if (q.stem) {
      stemEl.textContent = q.stem;
    }

    const stemNodeToMount = q.stem_html || q.stem ? stemEl : null;

    const optionListEl = el("div", {
      className: "option-list",
      role: "radiogroup",
      "aria-label": `${qNumLabel} đáp án`,
    });

    const options = Array.isArray(q.options) ? q.options : [];
    const radioName = `quiz_opt_${state.currentPackId || "pack"}_${q.qid}`;

    for (const opt of options) {
      const optKey = String(opt.key || "").trim().toUpperCase();
      const isSelected = chosenLetter === optKey;
      const optClasses = ["option-label"];
      if (isSelected) optClasses.push("selected");
      if (gradeRes) {
        if (gradeRes.correct && optKey === String(gradeRes.correct).toUpperCase()) {
          optClasses.push("opt-correct");
        } else if (
          gradeRes.chosen &&
          optKey === String(gradeRes.chosen).toUpperCase() &&
          !gradeRes.is_correct
        ) {
          optClasses.push("opt-wrong");
        }
      }

      const radioInput = el("input", {
        type: "radio",
        name: radioName,
        value: optKey,
        checked: isSelected,
      });

      const optTextEl = el("span", { className: "option-text" });
      if (opt.html) {
        mountTrustedHtml(optTextEl, opt.html);
      } else {
        optTextEl.textContent = opt.text || "";
      }

      const labelEl = el(
        "label",
        { className: optClasses.join(" "), dataset: { optionKey: optKey } },
        radioInput,
        el("span", { className: "option-key" }, `(${optKey})`),
        optTextEl
      );

      labelEl.addEventListener("click", (evt) => {
        if (evt.target === radioInput) return;
        const sel = window.getSelection ? window.getSelection() : null;
        if (sel && !sel.isCollapsed && String(sel.toString() || "").trim().length > 0) {
          evt.preventDefault();
        }
      });

      radioInput.addEventListener("change", () => {
        if (!radioInput.checked) return;
        handleOptionSelect(q.qid, optKey, optionListEl);
      });

      optionListEl.appendChild(labelEl);
    }

    const card = el(
      "article",
      {
        className: cardClasses.join(" "),
        dataset: {
          qid: q.qid,
          isAnswered: gradeRes ? String(isGradedAnswered) : "",
          isCorrect: gradeRes ? String(Boolean(gradeRes.is_correct)) : "",
        },
      },
      headerEl,
      stemNodeToMount,
      optionListEl
    );

    if (q.audio && q.audio.scope === "question") {
      const qAudioBox = buildInlineAudioPlayer(
        q.audio,
        `q_${state.currentPackId || "pack"}_${q.qid}`,
        card,
        Boolean(gradeRes),
        {
          registerP2Starter: Boolean(audioOpts.allowP2AutoNext),
          allowP2AutoNext: Boolean(audioOpts.allowP2AutoNext),
        }
      );
      card.insertBefore(qAudioBox, headerEl.nextSibling);
    }

    if (gradeRes) {
      const summaryParts = [];
      if (gradeRes.correct) {
        summaryParts.push(
          `Đáp án đúng: (${gradeRes.correct})${
            gradeRes.answer_text ? ` ${gradeRes.answer_text}` : ""
          }`
        );
      }
      summaryParts.push(
        gradeRes.chosen ? `Bạn chọn: (${gradeRes.chosen})` : "Bạn chưa chọn đáp án"
      );

      const expBox = el(
        "div",
        { className: "explanation-box" },
        el("div", { className: "explanation-summary" }, el("strong", null, summaryParts.join(" · "))),
        gradeRes.dang_cau
          ? el(
              "div",
              { className: "explanation-meta" },
              el("span", { className: "badge badge-muted" }, gradeRes.dang_cau)
            )
          : null
      );

      if (gradeRes.explanation_html) {
        const expHtmlWrap = el("div", { className: "explanation-body" });
        mountTrustedHtml(expHtmlWrap, gradeRes.explanation_html);
        expBox.appendChild(expHtmlWrap);
      }
      card.appendChild(expBox);

      if (gradeRes.transcript_html && String(gradeRes.transcript_html).trim()) {
        const transWrap = el("div", { className: "transcript-body" });
        mountTrustedHtml(transWrap, gradeRes.transcript_html);
        const transBox = el(
          "div",
          { className: "transcript-box" },
          el("div", { className: "transcript-title" }, el("strong", null, "Transcript / Nội dung nghe")),
          transWrap
        );
        card.appendChild(transBox);
      }
    }

    return card;
  }

  function handleOptionSelect(qid, letter, optionListEl) {
    const now = Date.now();
    if (!state.timerRunning) {
      startTimer();
    }

    let deltaSec = 1;
    if (state.lastActivityMs !== null) {
      const rawDelta = Math.round((now - state.lastActivityMs) / 1000);
      deltaSec = Math.max(1, Math.min(rawDelta, 600));
    }
    state.timings[qid] = (state.timings[qid] || 0) + deltaSec;
    state.lastActivityMs = now;

    state.answers[qid] = letter;

    if (optionListEl) {
      const labels = optionListEl.querySelectorAll(".option-label");
      for (const lbl of labels) {
        lbl.classList.toggle("selected", lbl.dataset.optionKey === letter);
      }
      const splitCard = optionListEl.closest(".question-card-split");
      if (splitCard) {
        splitCard.classList.add("is-answered");
      }
    }

    saveCurrentDraft();
    updateAnsweredCount();
    updateQuizNavigatorState(qid);
    updateSidebarPackBadge(state.currentPackId);
  }

  function updateQuizNavigatorState(singleQid) {
    if (!els.quizNavigator || els.quizNavigator.hidden) return;
    const resultsMap = getGradeResultsMap();
    const selector = singleQid
      ? `.qnav-cell[data-qid="${CSS.escape(singleQid)}"]`
      : ".qnav-cell[data-qid]";
    const cells = els.quizNavigator.querySelectorAll(selector);
    for (const cell of cells) {
      const qid = cell.dataset.qid;
      const gRes = resultsMap.get(qid);
      const gAnswered = Boolean(gRes && (gRes.is_answered ?? gRes.chosen));
      const answered = Boolean(state.answers[qid]);
      cell.classList.toggle("is-answered", !gRes && answered);
      cell.classList.toggle("is-correct", Boolean(gRes && gRes.is_correct));
      cell.classList.toggle("is-wrong", Boolean(gRes && gAnswered && !gRes.is_correct));
      cell.classList.toggle("is-unanswered", Boolean(gRes && !gAnswered));
    }
    const progEl = els.quizNavigator.querySelector(".qnav-progress-badge");
    if (progEl) {
      const scoped = getScopedQuestions();
      let done = 0;
      for (const q of scoped) {
        if (state.answers[q.qid]) done += 1;
      }
      progEl.textContent = `${done}/${scoped.length}`;
    }
  }

  function jumpToQuestionFromNavigator(qid, sectionIndex) {
    if (!qid) return;
    const needSwitch =
      state.activeSectionIndex !== null &&
      sectionIndex !== undefined &&
      sectionIndex !== null &&
      state.activeSectionIndex !== sectionIndex;
    if (needSwitch) {
      selectSection(sectionIndex);
    }
    window.requestAnimationFrame(() => {
      if (!els.quizBody) return;
      const target = els.quizBody.querySelector(
        `.question-card[data-qid="${CSS.escape(qid)}"]`
      );
      if (target) {
        if (target.hidden && state.resultFilter !== "all") {
          applyResultFilter("all");
        }
        target.scrollIntoView({ behavior: "smooth", block: "center" });
        target.classList.remove("is-pulse");
        void target.offsetWidth;
        target.classList.add("is-pulse");
      }
    });
  }

  function renderQuizNavigator() {
    if (!els.quizNavigator) return;
    clearEl(els.quizNavigator);

    if (!state.currentPack) {
      setVisible(els.quizNavigator, false);
      return;
    }

    const visibleSections = getVisibleSections();
    const allVisibleQs = visibleSections.flatMap((s) =>
      Array.isArray(s.questions) ? s.questions : []
    );
    if (allVisibleQs.length === 0) {
      setVisible(els.quizNavigator, false);
      return;
    }

    const resultsMap = getGradeResultsMap();
    const doneCount = allVisibleQs.filter((q) => Boolean(state.answers[q.qid])).length;

    const head = el(
      "div",
      { className: "qnav-head" },
      el("span", { className: "qnav-title" }, "Danh sách câu hỏi"),
      el("span", { className: "qnav-progress-badge" }, `${doneCount}/${allVisibleQs.length}`)
    );
    els.quizNavigator.appendChild(head);

    const hasSectionGrade = Boolean(
      state.gradeResult && allVisibleQs.some((q) => resultsMap.has(q.qid))
    );
    if (!hasSectionGrade) {
      els.quizNavigator.appendChild(
        el(
          "button",
          {
            type: "button",
            className: "btn btn-primary btn-sm qnav-submit-btn",
            onClick: () => submitQuiz(),
          },
          "Nộp bài & Chấm điểm"
        )
      );
    } else {
      const gradedVisible = allVisibleQs.filter((q) => resultsMap.has(q.qid));
      const answeredVisible = gradedVisible.filter((q) => {
        const r = resultsMap.get(q.qid);
        return Boolean(r && (r.is_answered ?? r.chosen));
      });
      const okN = answeredVisible.filter((q) => resultsMap.get(q.qid).is_correct).length;
      const wrongN = answeredVisible.length - okN;
      const skippedN = gradedVisible.length - answeredVisible.length;
      els.quizNavigator.appendChild(
        el(
          "div",
          { className: "qnav-score-strip" },
          el("span", { className: "qnav-score-ok" }, `✓ ${okN} đúng`),
          el("span", { className: "qnav-score-wrong" }, `✗ ${wrongN} sai`),
          skippedN > 0
            ? el("span", { className: "qnav-score-skipped" }, `• ${skippedN} bỏ qua`)
            : null
        )
      );
    }

    const groupsWrap = el("div", { className: "qnav-groups" });
    visibleSections.forEach((sec, idx) => {
      const qs = Array.isArray(sec.questions) ? sec.questions : [];
      if (qs.length === 0) return;

      const secLabel = formatSectionTabLabel(sec, idx + 1).replace(/\s*\(\d+\)$/, "");
      const secBlock = el(
        "div",
        { className: "qnav-group" },
        el("div", { className: "qnav-group-title" }, secLabel)
      );
      const grid = el("div", { className: "qnav-grid" });

      for (const q of qs) {
        const gRes = resultsMap.get(q.qid);
        const gAnswered = Boolean(gRes && (gRes.is_answered ?? gRes.chosen));
        const isAns = Boolean(state.answers[q.qid]);
        const cls = ["qnav-cell"];
        if (gRes) {
          cls.push(!gAnswered ? "is-unanswered" : gRes.is_correct ? "is-correct" : "is-wrong");
        } else if (isAns) {
          cls.push("is-answered");
        }
        const numLabel =
          q.local_num !== undefined && q.local_num !== null
            ? String(q.local_num)
            : q.global_num !== undefined && q.global_num !== null
            ? String(q.global_num)
            : q.qid;
        grid.appendChild(
          el(
            "button",
            {
              type: "button",
              className: cls.join(" "),
              dataset: { qid: q.qid },
              title: `Câu ${numLabel}`,
              onClick: () => jumpToQuestionFromNavigator(q.qid, sec.index),
            },
            numLabel
          )
        );
      }

      secBlock.appendChild(grid);
      groupsWrap.appendChild(secBlock);
    });

    els.quizNavigator.appendChild(groupsWrap);
    setVisible(els.quizNavigator, true);
  }

  function isSplitReadingGroup(group, section) {
    if (!group || group.groupAudio) return false;
    if (!group.contextId || !group.contextHtml || !String(group.contextHtml).trim()) {
      return false;
    }
    const secHint = String((section && section.part_hint) || "").trim();
    if (/^Part\s*[67]\b/i.test(secHint)) return true;
    return Array.isArray(group.questions) && group.questions.some((q) => {
      const p = String((q && q.part) || "").trim();
      return /^Part\s*[67]\b/i.test(p);
    });
  }

  function isPlaceholderPart6Stem(q) {
    if (!q || !/^Part\s*6\b/i.test(String(q.part || "").trim())) return false;
    let plain = String(q.stem || "").trim();
    if (!plain && q.stem_html) {
      const tmp = document.createElement("div");
      mountTrustedHtml(tmp, q.stem_html);
      plain = String(tmp.textContent || "").trim();
    }
    if (!plain) return true;
    return (
      /^Blank\s*\[?\d+\]?\.?$/i.test(plain) ||
      /^Chọn\s+đáp\s+án\s+(?:thích\s+hợp|phù\s+hợp|đúng)\s+điền\s+vào\s+chỗ\s+trống\s*\[?\d+\]?\.?$/i.test(plain) ||
      /^(?:Điền\s+vào\s+)?Chỗ\s+trống\s*\[?\d+\]?\.?$/i.test(plain) ||
      /^Question\s+\d+\.?$/i.test(plain) ||
      /^\[?\d+\]?\.?$/.test(plain)
    );
  }

  function decorateSplitPassageBlanks(passageBox, groupWrap, isPart6Group, groupQuestions = []) {
    if (!passageBox) return;

    const p6MetaByKey = new Map();
    const validP6Nums = new Set();
    if (isPart6Group && Array.isArray(groupQuestions)) {
      groupQuestions.forEach((q, idx) => {
        if (!q) return;
        const opts = Array.isArray(q.options) ? q.options : [];
        const nonEmptyOpts = opts
          .map((o) => String((o && (o.text || o.html)) || "").replace(/<[^>]+>/g, "").trim())
          .filter(Boolean);
        const sentCount = nonEmptyOpts.filter((t) => /[.?!]["”']?$/.test(t)).length;
        const isSentenceBlank =
          nonEmptyOpts.length > 0 &&
          (sentCount >= Math.min(3, nonEmptyOpts.length));

        const localStr =
          q.local_num !== undefined && q.local_num !== null ? String(q.local_num) : "";
        const qidStr = String(q.qid || "");
        const qidNumMatch = qidStr.match(/(\d{1,3})$/);
        const qidNumStr = qidNumMatch ? String(Number(qidNumMatch[1])) : "";
        const relPosStr = String(idx + 1);

        const meta = {
          qid: qidStr,
          localNum: localStr,
          displayNum: qidNumStr || localStr || relPosStr,
          isSentenceBlank,
        };
        if (localStr) {
          validP6Nums.add(localStr);
          p6MetaByKey.set(localStr, meta);
        }
        if (qidNumStr) {
          validP6Nums.add(qidNumStr);
          p6MetaByKey.set(qidNumStr, meta);
        }
        if (!localStr && !qidNumStr) {
          validP6Nums.add(relPosStr);
          if (!p6MetaByKey.has(relPosStr)) {
            p6MetaByKey.set(relPosStr, meta);
          }
        }
        if (qidStr) {
          p6MetaByKey.set(qidStr, meta);
        }
      });
    }

    const getBlockPrefixText = (tNode, matchIndex) => {
      const textBefore = (tNode.nodeValue || "").slice(0, matchIndex);
      const block = tNode.parentElement
        ? tNode.parentElement.closest("p, li, td, th, blockquote, div")
        : null;
      if (!block) return textBefore;
      try {
        const range = document.createRange();
        range.setStart(block, 0);
        range.setEnd(tNode, matchIndex);
        return range.toString();
      } catch {
        return textBefore;
      }
    };

    const shouldDropTrailingDot = (beforeBlockText, afterDotText, meta) => {
      const beforeTrim = String(beforeBlockText || "").trim();
      const afterTrim = String(afterDotText || "").trimStart();
      const isAfterSentenceEnd = beforeTrim === "" || /[.?!][”"»']?$/.test(beforeTrim);
      const isLowercaseAfter = /^[a-z]/.test(afterTrim);
      const isSentenceBlank = Boolean(meta && meta.isSentenceBlank);
      return isLowercaseAfter || isSentenceBlank || isAfterSentenceEnd;
    };

    const walker = document.createTreeWalker(passageBox, NodeFilter.SHOW_TEXT);
    const textNodes = [];
    const markerTestRe = isPart6Group
      ? /(?:\b(\d{1,3})\s*[—–_-]{1,10}\s*[\[(]\1[\])]\s*[—–_-]{1,10}|[—–_-]{1,10}\s*[\[(][A-Za-z0-9_]*\d{1,3}[\])]\s*[—–_-]{1,10}|--\(\d{1,3}\)--|\[\d{1,3}\]|(?:^|[\s(])(13[1-9]|14[0-6])\.(?=\s|$))/
      : /(?:[—–-]{1,4}\s*[\[(]\d{1,3}[\])]\s*[—–-]{1,4}|--\(\d{1,3}\)--)/;
    let node;
    while ((node = walker.nextNode())) {
      const parent = node.parentElement;
      if (!parent || parent.closest("code, pre, button, h1, h2, h3, h4, .passage-blank-marker")) continue;
      if (markerTestRe.test(node.nodeValue || "")) {
        textNodes.push(node);
      }
    }
    const markerRe = isPart6Group
      ? /(?:\b(\d{1,3})\s*[—–_-]{1,10}\s*[\[(]\1[\])]\s*[—–_-]{1,10}|[—–_-]{1,10}\s*[\[(](?:[A-Za-z0-9_]*?)(\d{1,3})[\])]\s*[—–_-]{1,10}|--\((\d{1,3})\)--|\[(\d{1,3})\]|(?<=^|[\s(])(13[1-9]|14[0-6])\.(?=\s|$))/g
      : /(?:[—–-]{1,4}\s*[\[(](\d{1,3})[\])]\s*[—–-]{1,4}|--\((\d{1,3})\)--)/g;

    let hasInactiveP6Blank = false;
    for (const tNode of textNodes) {
      const text = tNode.nodeValue || "";
      markerRe.lastIndex = 0;
      let lastIdx = 0;
      let match;
      let replacedAny = false;
      const frag = document.createDocumentFragment();
      let lastDroppedMeta = null;
      let lastMatchEndedAtTextEnd = false;

      while ((match = markerRe.exec(text)) !== null) {
        const rawNum = match[1] || match[2] || match[3] || match[4] || match[5] || "";
        const isBareBracket = Boolean(isPart6Group && match[4]);
        const numStr = rawNum ? String(Number(rawNum)) : "";
        if (!numStr) continue;
        if (isBareBracket && !validP6Nums.has(numStr)) {
          continue;
        }

        const numVal = Number(numStr);
        const isPart6Blank = isPart6Group || (numVal >= 131 && numVal <= 146);
        const meta = isPart6Group ? p6MetaByKey.get(numStr) || null : null;
        const label = isPart6Blank ? `---${numStr}---` : `[${numStr}]`;

        let segStart = match.index;
        let segEnd = match.index + match[0].length;
        const prefixSlice = text.slice(lastIdx, segStart);

        if (prefixSlice) {
          frag.appendChild(document.createTextNode(prefixSlice));
        }
        if (isPart6Blank && segStart > 0 && /[A-Za-z0-9]$/.test(text.slice(0, segStart))) {
          frag.appendChild(document.createTextNode(" "));
        }

        if (isPart6Blank) {
          const remaining = text.slice(segEnd);
          const trailingDotMatch = remaining.match(/^(\s*)\./);
          if (trailingDotMatch) {
            const afterDot = remaining.slice(trailingDotMatch[0].length);
            const beforeBlock = getBlockPrefixText(tNode, segStart);
            if (shouldDropTrailingDot(beforeBlock, afterDot, meta)) {
              segEnd += trailingDotMatch[0].length;
            }
          }
        }

        const targetQid = meta && meta.qid ? meta.qid : "";
        const targetLocal = meta && meta.localNum ? meta.localNum : numStr;
        const isInactiveP6Blank = Boolean(isPart6Group && isPart6Blank && !meta);
        if (isInactiveP6Blank) {
          hasInactiveP6Blank = true;
        }
        const blankClasses = [
          "passage-blank-marker",
          isPart6Blank ? "is-p6-blank" : "is-p7-slot",
        ];
        if (isPart6Group && isPart6Blank) {
          blankClasses.push(isInactiveP6Blank ? "is-inactive-blank" : "is-active-blank");
        }
        const markerBtn = el(
          "button",
          {
            type: "button",
            className: blankClasses.join(" "),
            disabled: isInactiveP6Blank,
            dataset: { blankNum: numStr },
            title: isInactiveP6Blank
              ? `Chỗ trống ${numStr} (không nằm trong lượt làm này)`
              : isPart6Blank
              ? `Chuyển tới câu ${numStr}`
              : `Vị trí chèn câu [${numStr}]`,
            onClick: () => {
              if (!groupWrap || !isPart6Blank || isInactiveP6Blank) return;
              const targetCard =
                (targetQid &&
                  groupWrap.querySelector(
                    `.question-card-split[data-qid="${CSS.escape(targetQid)}"]`
                  )) ||
                groupWrap.querySelector(
                  `.question-card-split[data-local-num="${CSS.escape(targetLocal)}"]`
                ) ||
                groupWrap.querySelector(
                  `.question-card-split[data-local-num="${CSS.escape(numStr)}"]`
                );
              if (targetCard) {
                targetCard.scrollIntoView({ behavior: "smooth", block: "nearest" });
                targetCard.classList.remove("is-pulse");
                void targetCard.offsetWidth;
                targetCard.classList.add("is-pulse");
              }
            },
          },
          label
        );
        frag.appendChild(markerBtn);

        if (isPart6Blank && segEnd < text.length && /^[A-Za-z0-9]/.test(text.slice(segEnd))) {
          frag.appendChild(document.createTextNode(" "));
        }

        replacedAny = true;
        lastIdx = segEnd;
        markerRe.lastIndex = segEnd;
        lastDroppedMeta = meta;
        lastMatchEndedAtTextEnd = segEnd === text.length;
      }

      if (replacedAny) {
        if (lastIdx < text.length) {
          frag.appendChild(document.createTextNode(text.slice(lastIdx)));
        }
        const parentEl = tNode.parentElement;
        tNode.parentNode.replaceChild(frag, tNode);

        // Handle stray dot right after <strong>_____(2)_____</strong>.
        if (
          isPart6Group &&
          lastMatchEndedAtTextEnd &&
          parentEl &&
          (parentEl.tagName === "STRONG" || parentEl.tagName === "B" || parentEl.tagName === "EM") &&
          parentEl.nextSibling &&
          parentEl.nextSibling.nodeType === 3
        ) {
          const nextTxt = parentEl.nextSibling.nodeValue || "";
          const dotMatch = nextTxt.match(/^(\s*)\./);
          if (dotMatch) {
            const afterDot = nextTxt.slice(dotMatch[0].length);
            const block = parentEl.closest("p, li, td, th, blockquote, div");
            let beforeBlock = "";
            if (block) {
              try {
                const r = document.createRange();
                r.setStart(block, 0);
                r.setEndBefore(parentEl);
                beforeBlock = r.toString();
              } catch {
                beforeBlock = "";
              }
            }
            if (shouldDropTrailingDot(beforeBlock, afterDot, lastDroppedMeta)) {
              parentEl.nextSibling.nodeValue = afterDot;
            }
          }
        }
      }
    }

    if (isPart6Group && hasInactiveP6Blank) {
      passageBox.classList.add("has-partial-blanks");
    }
  }

  function buildSplitQuestionCard(q, gradeRes) {
    const chosenLetter = state.answers[q.qid] || "";
    const isPart6 = /^Part\s*6\b/i.test(String(q.part || "").trim());
    // In 2-column Split-Pane mode, Part 6 passages sit right beside the options,
    // so always keep the right column crisp (circular number badge + 4 options A-D).
    const hideStem = isPart6 || isPlaceholderPart6Stem(q);
    const numDisplay =
      q.local_num !== undefined && q.local_num !== null
        ? String(q.local_num)
        : q.global_num !== undefined && q.global_num !== null
        ? String(q.global_num)
        : q.qid;

    const isGradedAnswered = Boolean(gradeRes && (gradeRes.is_answered ?? gradeRes.chosen));
    const cardClasses = ["question-card", "question-card-split"];
    if (isPart6) cardClasses.push("is-split-p6");
    if (chosenLetter) cardClasses.push("is-answered");
    if (gradeRes) {
      cardClasses.push(
        !isGradedAnswered ? "is-unanswered" : gradeRes.is_correct ? "is-correct" : "is-wrong"
      );
    }

    const numBadge = el(
      "div",
      {
        className: "split-q-num",
        title: q.qid ? `Câu ${numDisplay} · ${q.qid}` : `Câu ${numDisplay}`,
      },
      numDisplay
    );

    const bodyChildren = [];

    if (!hideStem && (q.stem_html || q.stem)) {
      const stemEl = el("div", { className: "question-stem split-q-stem" });
      if (q.stem_html) {
        mountTrustedHtml(stemEl, q.stem_html);
      } else {
        stemEl.textContent = q.stem;
      }
      bodyChildren.push(stemEl);
    }

    const optionListEl = el("div", {
      className: "option-list split-option-list",
      role: "radiogroup",
      "aria-label": `Câu ${numDisplay} đáp án`,
    });

    const options = Array.isArray(q.options) ? q.options : [];
    const radioName = `quiz_opt_${state.currentPackId || "pack"}_${q.qid}`;

    for (const opt of options) {
      const optKey = String(opt.key || "").trim().toUpperCase();
      const isSelected = chosenLetter === optKey;
      const optClasses = ["option-label", "split-option-label"];
      if (isSelected) optClasses.push("selected");
      if (gradeRes) {
        if (gradeRes.correct && optKey === String(gradeRes.correct).toUpperCase()) {
          optClasses.push("opt-correct");
        } else if (
          gradeRes.chosen &&
          optKey === String(gradeRes.chosen).toUpperCase() &&
          !gradeRes.is_correct
        ) {
          optClasses.push("opt-wrong");
        }
      }

      const radioInput = el("input", {
        type: "radio",
        name: radioName,
        value: optKey,
        checked: isSelected,
      });

      const optTextEl = el("span", { className: "option-text" });
      if (opt.html) {
        mountTrustedHtml(optTextEl, opt.html);
      } else {
        optTextEl.textContent = opt.text || "";
      }

      const labelEl = el(
        "label",
        { className: optClasses.join(" "), dataset: { optionKey: optKey } },
        radioInput,
        el("span", { className: "option-key split-option-key" }, `${optKey}.`),
        optTextEl
      );

      labelEl.addEventListener("click", (evt) => {
        if (evt.target === radioInput) return;
        const sel = window.getSelection ? window.getSelection() : null;
        if (sel && !sel.isCollapsed && String(sel.toString() || "").trim().length > 0) {
          evt.preventDefault();
        }
      });

      radioInput.addEventListener("change", () => {
        if (!radioInput.checked) return;
        handleOptionSelect(q.qid, optKey, optionListEl);
      });

      optionListEl.appendChild(labelEl);
    }

    bodyChildren.push(optionListEl);

    if (gradeRes) {
      const verdictParts = [];
      if (gradeRes.correct) {
        verdictParts.push(
          el(
            "span",
            { className: "split-answer-inline" },
            `Đáp án đúng: ${gradeRes.correct}`
          )
        );
      }
      if (!gradeRes.chosen) {
        verdictParts.push(
          el("span", { className: "split-verdict-tag is-unanswered" }, "Chưa chọn")
        );
      } else if (gradeRes.is_correct) {
        verdictParts.push(
          el("span", { className: "split-verdict-tag is-ok" }, "✓ Đúng")
        );
      } else {
        verdictParts.push(
          el("span", { className: "split-verdict-tag is-wrong" }, `✗ Bạn chọn ${gradeRes.chosen}`)
        );
      }
      if (
        typeof gradeRes.seconds === "number" &&
        Number.isFinite(gradeRes.seconds) &&
        gradeRes.seconds > 0
      ) {
        verdictParts.push(
          el(
            "span",
            {
              className: `split-verdict-tag ${
                gradeRes.pace_ok === false ? "is-wrong" : "is-muted"
              }`,
            },
            `${Math.round(gradeRes.seconds)}s`
          )
        );
      }
      bodyChildren.push(el("div", { className: "split-grade-line" }, verdictParts));

      const expBox = el(
        "div",
        { className: "explanation-box split-explanation-box" },
        gradeRes.dang_cau
          ? el(
              "div",
              { className: "explanation-meta" },
              el("span", { className: "badge badge-muted" }, gradeRes.dang_cau)
            )
          : null
      );

      if (gradeRes.explanation_html) {
        const expHtmlWrap = el("div", { className: "explanation-body" });
        mountTrustedHtml(expHtmlWrap, gradeRes.explanation_html);
        expBox.appendChild(expHtmlWrap);
      }

      const expDetails = el(
        "details",
        { className: "split-explanation-details" },
        el(
          "summary",
          { className: "split-explanation-toggle" },
          "Giải thích chi tiết đáp án"
        ),
        expBox
      );
      bodyChildren.push(expDetails);
    }

    const qBody = el("div", { className: "split-q-body" }, bodyChildren);

    return el(
      "article",
      {
        className: cardClasses.join(" "),
        dataset: {
          qid: q.qid,
          localNum: numDisplay,
          isAnswered: gradeRes ? String(isGradedAnswered) : "",
          isCorrect: gradeRes ? String(Boolean(gradeRes.is_correct)) : "",
        },
      },
      numBadge,
      qBody
    );
  }

  function updateSidebarPackBadge(packId) {
    if (!packId || state.activeTab !== "packs") return;
    renderSidebar();
  }

  function renderQuizBody() {
    if (!els.quizBody || !state.currentPack) return;
    stopInlineAudio();
    state.activeFullAudioCtrl = null;
    state.p2InlineStarters = [];
    clearEl(els.quizBody);

    const visibleSections = getVisibleSections();
    const resultsMap = getGradeResultsMap();

    if (visibleSections.length === 0) {
      if (els.packWorkspace) els.packWorkspace.classList.remove("has-split-reading");
      if (els.viewPacks) els.viewPacks.classList.remove("has-split-reading");
      if (
        state.activeSectionIndex === null &&
        state.currentPack.intro_html &&
        String(state.currentPack.intro_html).trim()
      ) {
        const introBox = el("div", { className: "passage-box" });
        mountTrustedHtml(introBox, state.currentPack.intro_html);
        els.quizBody.appendChild(introBox);
      }
      els.quizBody.appendChild(
        el("div", { className: "question-card" }, "Bộ đề này chưa có câu hỏi nào.")
      );
      return;
    }

    // Select active Full Audio / Listening toolbar spec for current scope
    let fullAudioSpec = null;
    if (visibleSections.length === 1) {
      const onlySec = visibleSections[0];
      const secHasListening =
        Array.isArray(onlySec.questions) &&
        onlySec.questions.some((q) => {
          const p = String(q.part || "");
          return p === "Part 2" || p === "Part 3" || p === "Part 4" || Boolean(q.audio);
        });
      fullAudioSpec =
        onlySec.full_audio ||
        (secHasListening ? state.currentPack.full_audio || null : null);
    } else {
      fullAudioSpec = state.currentPack.full_audio || null;
    }

    const scopeKey = `${state.currentPackId || "pack"}::${
      state.activeSectionIndex === null ? "all" : state.activeSectionIndex
    }`;
    const scopeKind = fullAudioSpec ? fullAudioSpec.scope_kind : null;
    const allVisibleQs = visibleSections.flatMap((s) =>
      Array.isArray(s.questions) ? s.questions : []
    );
    const hasUngradedPart2 = allVisibleQs.some(
      (q) => String(q.part || "") === "Part 2" && !resultsMap.has(q.qid)
    );

    if (scopeKind === "part2_only") {
      els.quizBody.appendChild(buildPart2Toolbar(fullAudioSpec, hasUngradedPart2));
      syncStickyTopOffset();
    } else if (scopeKind === "part34_continuous") {
      els.quizBody.appendChild(
        buildFullAudioBar(fullAudioSpec, scopeKey, { showPart2BlindToggle: false })
      );
      syncStickyTopOffset();
    } else if (scopeKind === "full_listening") {
      els.quizBody.appendChild(
        buildFullAudioBar(fullAudioSpec, scopeKey, {
          showPart2BlindToggle: hasUngradedPart2,
        })
      );
      syncStickyTopOffset();
    }

    if (
      state.activeSectionIndex === null &&
      state.currentPack.intro_html &&
      String(state.currentPack.intro_html).trim()
    ) {
      const introBox = el("div", { className: "passage-box" });
      mountTrustedHtml(introBox, state.currentPack.intro_html);
      els.quizBody.appendChild(introBox);
    }

    const showSectionHeadings = visibleSections.length > 1;
    let hasAnySplitReading = false;
    const cardAudioOpts = {
      allowP2AutoNext: scopeKind === "part2_only",
      fullAudioCtrl: scopeKind === "full_listening" ? state.activeFullAudioCtrl : null,
    };

    visibleSections.forEach((section, secIdx) => {
      const questions = Array.isArray(section.questions) ? section.questions : [];
      if (questions.length === 0) return;

      const secContainer = el("div", {
        className: "quiz-section-block",
        dataset: { sectionIndex: section.index },
      });

      if (showSectionHeadings) {
        secContainer.appendChild(
          el(
            "h3",
            { className: "sidebar-group-title" },
            formatSectionLabel(section, secIdx + 1)
          )
        );
      }

      const groups = groupConsecutiveContextQuestions(questions);
      for (const group of groups) {
        const hasPassage = Boolean(
          group.contextId &&
            group.contextHtml &&
            String(group.contextHtml).trim()
        );
        const hasGroupAudio = Boolean(group.groupAudio);
        const useSplitReading = isSplitReadingGroup(group, section);

        if (useSplitReading) {
          hasAnySplitReading = true;
          const groupWrap = el("div", {
            className: "passage-group passage-group-split",
            dataset: { contextId: group.groupKey || "" },
          });

          const passagePane = el("div", { className: "split-passage-pane" });
          const passageBox = el("div", { className: "passage-box split-passage-box" });
          mountTrustedHtml(passageBox, group.contextHtml);
          const isP6Grp = group.questions.some((q) => /^Part\s*6\b/i.test(String(q.part || "")));
          decorateSplitPassageBlanks(passageBox, groupWrap, isP6Grp, group.questions);
          passagePane.appendChild(passageBox);
          groupWrap.appendChild(passagePane);

          const questionsPane = el("div", { className: "split-questions-pane" });
          for (const q of group.questions) {
            questionsPane.appendChild(
              buildSplitQuestionCard(q, resultsMap.get(q.qid) || null)
            );
          }
          groupWrap.appendChild(questionsPane);
          secContainer.appendChild(groupWrap);
        } else if (hasPassage || hasGroupAudio) {
          const groupWrap = el("div", {
            className: "passage-group",
            dataset: {
              contextId: group.groupKey || "",
              audioGroupId: group.audioGroupId || "",
            },
          });
          if (hasGroupAudio) {
            const isGroupGraded = group.questions.some((q) => resultsMap.has(q.qid));
            const groupPlayerKey = `g_${state.currentPackId || "pack"}_${group.groupKey}`;
            const useFullGroupMode =
              (scopeKind === "part34_continuous" || scopeKind === "full_listening") &&
              Boolean(state.activeFullAudioCtrl) &&
              group.groupAudio.mode === "mp3_segment";
            if (useFullGroupMode) {
              groupWrap.appendChild(
                buildGroupAudioStrip(
                  group,
                  groupPlayerKey,
                  isGroupGraded,
                  state.activeFullAudioCtrl,
                  { pairedWithInline: true }
                )
              );
            }
            groupWrap.appendChild(
              buildInlineAudioPlayer(
                group.groupAudio,
                groupPlayerKey,
                groupWrap,
                isGroupGraded
              )
            );
          }
          if (hasPassage) {
            const passageBox = el("div", { className: "passage-box" });
            mountTrustedHtml(passageBox, group.contextHtml);
            groupWrap.appendChild(passageBox);
          }
          for (const q of group.questions) {
            groupWrap.appendChild(
              buildQuestionCard(q, resultsMap.get(q.qid) || null, cardAudioOpts)
            );
          }
          secContainer.appendChild(groupWrap);
        } else {
          for (const q of group.questions) {
            secContainer.appendChild(
              buildQuestionCard(q, resultsMap.get(q.qid) || null, cardAudioOpts)
            );
          }
        }
      }

      els.quizBody.appendChild(secContainer);
    });

    if (hasUngradedPart2) {
      syncGlobalPart2BlindCheckboxFromCards();
    }

    if (els.packWorkspace) {
      els.packWorkspace.classList.toggle("has-split-reading", hasAnySplitReading);
    }
    if (els.viewPacks) {
      els.viewPacks.classList.toggle("has-split-reading", hasAnySplitReading);
    }

    renderQuizNavigator();

    if (state.gradeResult) {
      applyResultFilter(state.resultFilter);
    }
  }

  function updateAnsweredCount() {
    if (!els.answeredCount) return;
    const scoped = getScopedQuestions();
    let done = 0;
    for (const q of scoped) {
      if (state.answers[q.qid]) done += 1;
    }
    els.answeredCount.textContent = `Đã làm: ${done}/${scoped.length} câu`;
  }

  function isCurrentScopeGraded() {
    if (!state.currentPack || !state.gradeResult) return false;
    if (state.gradedSectionIndex === null) return true;
    return state.gradedSectionIndex === state.activeSectionIndex;
  }

  function syncSubmitButtonState() {
    if (!els.btnSubmitQuiz) return;
    const graded = isCurrentScopeGraded();
    els.btnSubmitQuiz.disabled = false;
    els.btnSubmitQuiz.dataset.mode = graded ? "exit" : "submit";
    els.btnSubmitQuiz.textContent = graded
      ? "← Thoát về màn hình chính"
      : "Nộp bài & Chấm điểm";
  }

  function applyResultFilter(filterMode) {
    state.resultFilter =
      filterMode === "wrong" || filterMode === "answered" ? filterMode : "all";

    if (els.resultFilters) {
      const btns = els.resultFilters.querySelectorAll(".filter-btn");
      for (const btn of btns) {
        const isActive = btn.dataset.filter === state.resultFilter;
        btn.classList.toggle("active", isActive);
        btn.setAttribute("aria-pressed", String(isActive));
      }
    }

    if (!els.quizBody) return;

    const existingEmptyNote = els.quizBody.querySelector("[data-filter-empty-note]");
    if (existingEmptyNote) existingEmptyNote.remove();

    const cards = els.quizBody.querySelectorAll(".question-card[data-qid]");
    let visibleCount = 0;

    for (const card of cards) {
      const isWrong = card.classList.contains("is-wrong");
      const isAnswered = card.dataset.isAnswered === "true";
      const show =
        state.resultFilter === "all" ||
        (state.resultFilter === "answered" && isAnswered) ||
        (state.resultFilter === "wrong" && isWrong);
      setVisible(card, show);
      if (show) visibleCount += 1;
    }

    // Hide passage groups that have no visible questions under the active filter
    const passageGroups = els.quizBody.querySelectorAll(".passage-group");
    for (const pg of passageGroups) {
      const pgCards = pg.querySelectorAll(".question-card[data-qid]");
      const anyVisible = Array.from(pgCards).some((c) => !c.hidden);
      setVisible(pg, anyVisible);
    }

    // Hide section wrappers whose questions are all hidden
    const secBlocks = els.quizBody.querySelectorAll(".quiz-section-block");
    for (const block of secBlocks) {
      const blockCards = block.querySelectorAll(".question-card[data-qid]");
      const anyVisible = Array.from(blockCards).some((c) => !c.hidden);
      setVisible(block, anyVisible);
    }

    if (state.resultFilter === "wrong" && visibleCount === 0 && cards.length > 0) {
      const hasAnswered = Array.from(cards).some((c) => c.dataset.isAnswered === "true");
      els.quizBody.appendChild(
        el(
          "div",
          {
            className: `question-card ${hasAnswered ? "is-correct" : "is-unanswered"}`,
            dataset: { filterEmptyNote: "true" },
          },
          hasAnswered ? el("strong", null, "Xuất sắc! ") : null,
          hasAnswered
            ? "Bạn không sai câu nào trong các câu đã bấm chọn."
            : "Bạn chưa bấm chọn câu nào trong phần này."
        )
      );
    }
  }

  function renderResultFilters(totalCount, answeredCount, wrongCount, unansweredCount) {
    if (!els.resultFilters) return;
    clearEl(els.resultFilters);

    const allBtn = el(
      "button",
      {
        type: "button",
        className: `filter-btn${state.resultFilter === "all" ? " active" : ""}`,
        dataset: { filter: "all" },
        "aria-pressed": String(state.resultFilter === "all"),
      },
      `Tất cả (${totalCount})`
    );
    els.resultFilters.appendChild(allBtn);

    if (unansweredCount > 0 && answeredCount > 0) {
      const answeredBtn = el(
        "button",
        {
          type: "button",
          className: `filter-btn${state.resultFilter === "answered" ? " active" : ""}`,
          dataset: { filter: "answered" },
          "aria-pressed": String(state.resultFilter === "answered"),
        },
        `Đã chọn (${answeredCount})`
      );
      els.resultFilters.appendChild(answeredBtn);
    }

    const wrongBtn = el(
      "button",
      {
        type: "button",
        className: `filter-btn${state.resultFilter === "wrong" ? " active" : ""}`,
        dataset: { filter: "wrong" },
        "aria-pressed": String(state.resultFilter === "wrong"),
      },
      `Chỉ câu sai (${wrongCount})`
    );

    els.resultFilters.appendChild(wrongBtn);
    setVisible(els.resultFilters, true);
  }

  async function submitQuiz() {
    const pack = state.currentPack;
    if (!pack || !state.currentPackId) return;

    pauseTimer();
    saveCurrentDraft();

    const scopedQuestions = getScopedQuestions();
    const scopedAnswers = {};
    const scopedTimings = {};
    let answeredCount = 0;

    for (const q of scopedQuestions) {
      if (state.answers[q.qid]) {
        scopedAnswers[q.qid] = state.answers[q.qid];
        answeredCount += 1;
        if (typeof state.timings[q.qid] === "number" && state.timings[q.qid] > 0) {
          scopedTimings[q.qid] = state.timings[q.qid];
        }
      }
    }

    if (!pack.has_answers) {
      if (els.resultBanner) {
        clearEl(els.resultBanner);
        els.resultBanner.appendChild(
          el(
            "div",
            null,
            el("strong", null, "Thông báo: "),
            `Bộ đề này chưa có file đáp án — bạn đã hoàn thành ${answeredCount}/${scopedQuestions.length} câu trong thời gian ${formatDuration(
              state.timerSeconds
            )}.`
          )
        );
        setVisible(els.resultBanner, true);
        els.resultBanner.scrollIntoView({ behavior: "smooth", block: "nearest" });
      }
      setVisible(els.resultFilters, false);
      setVisible(els.btnLogSr, false);
      if (els.srLogStatus) els.srLogStatus.textContent = "";
      return;
    }

    if (els.btnSubmitQuiz) {
      els.btnSubmitQuiz.disabled = true;
      els.btnSubmitQuiz.textContent = "Đang chấm điểm...";
    }

    const gradeReqSeq = state.packReqSeq;
    try {
      const result = state.isQuickDrill && state.quickDrillMeta
        ? await fetchJson("/api/quick-drill/grade", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
              items: scopedQuestions.map((q) => ({
                qid: q.qid,
                source_pack: q.source_pack,
              })),
              answers: scopedAnswers,
              timings: scopedTimings,
              title: state.quickDrillMeta.title,
              duration_minutes: state.quickDrillMeta.duration_minutes,
              mode: state.quickDrillMeta.mode,
              part: state.quickDrillMeta.part || null,
            }),
          })
        : await fetchJson(
            `/api/packs/${encodeURIComponent(state.currentPackId)}/grade`,
            {
              method: "POST",
              headers: { "Content-Type": "application/json" },
              body: JSON.stringify({
                answers: scopedAnswers,
                section_index: state.activeSectionIndex,
                timings: scopedTimings,
              }),
            }
          );

      if (gradeReqSeq !== state.packReqSeq) return;

      state.gradeResult = result;
      state.gradedSectionIndex = state.activeSectionIndex;
      state.resultFilter = "all";
      state.srLoggedForCurrentGrade = false;
      state.analyticsLoaded = false;
      state.doneLoaded = false;
      loadQuickDrillCatalog();

      const total = Number(result.total ?? scopedQuestions.length);
      const answered = Number(result.answered ?? answeredCount);
      const unanswered = Number(result.unanswered_count ?? Math.max(0, total - answered));
      const correct = Number(result.correct_count ?? 0);
      const wrong = Number(result.wrong_count ?? Math.max(0, answered - correct));
      const pct =
        answered > 0
          ? Number(result.accuracy_pct ?? (correct / answered) * 100)
          : null;
      const sessionRecorded = result.session ? result.session.recorded !== false : answered > 0;

      if (!state.isQuickDrill && state.currentPackId && result.pack_completion) {
        applyPackCompletionUpdate(state.currentPackId, result.pack_completion);
        renderPackHeader();
        renderPackCatalog();
        renderSidebar();
      }

      const elapsedSec =
        state.timerSeconds > 0
          ? state.timerSeconds
          : Number(result.total_seconds ?? 0);
      const avgSec =
        answered > 0
          ? typeof result.avg_seconds === "number" && result.avg_seconds > 0
            ? result.avg_seconds
            : elapsedSec > 0
            ? elapsedSec / answered
            : 0
          : 0;

      if (els.resultBanner) {
        clearEl(els.resultBanner);
        els.resultBanner.appendChild(
          el(
            "div",
            {
              className: "result-summary-line",
              style: { display: "flex", flexWrap: "wrap", alignItems: "center", gap: "8px" },
            },
            el(
              "strong",
              null,
              answered > 0
                ? `Kết quả: ${correct}/${answered} câu đã chọn đúng (${pct.toFixed(1)}%)`
                : `Chưa bấm chọn câu nào (0/${total} câu)`
            ),
            answered > 0
              ? el(
                  "span",
                  { className: `badge ${wrong === 0 ? "badge-ok" : "badge-warn"}` },
                  wrong === 0 ? "Hoàn hảo" : `${wrong} câu sai`
                )
              : el(
                  "span",
                  { className: "badge badge-muted" },
                  "Không ghi vào tiến độ"
                ),
            answered > 0 && unanswered > 0
              ? el(
                  "span",
                  { className: "badge badge-muted" },
                  `Bỏ qua: ${unanswered} câu (không tính tiến độ)`
                )
              : null,
            el(
              "span",
              { className: "badge badge-muted" },
              `Thời gian: ${formatDuration(elapsedSec)}`
            ),
            avgSec > 0
              ? el(
                  "span",
                  { className: "badge badge-muted" },
                  `Trung bình: ${avgSec.toFixed(1)} giây/câu`
                )
              : null,
            state.isQuickDrill && state.quickDrillMeta
              ? state.quickDrillMeta.mode === "done_review"
                ? el(
                    "button",
                    {
                      type: "button",
                      className: "btn btn-primary btn-sm",
                      style: { marginLeft: "auto" },
                      onClick: () => returnToPackCatalog("done"),
                    },
                    "← Về Danh sách đã làm"
                  )
                : el(
                    "button",
                    {
                      type: "button",
                      className: "btn btn-primary btn-sm",
                      style: { marginLeft: "auto" },
                      onClick: () => startNextQuickDrillSet("workspace"),
                    },
                    state.quickDrillMeta.part
                      ? `Làm bộ ${state.quickDrillMeta.part} mới →`
                      : "Làm bộ luyện nhanh mới →"
                  )
              : null
          )
        );
        setVisible(els.resultBanner, true);
      }

      renderResultFilters(total, answered, wrong, unanswered);
      renderQuizBody();
      renderResultRecommendations(result.next_recommendations);

      if (els.btnLogSr) {
        setVisible(els.btnLogSr, answered > 0);
        els.btnLogSr.disabled = false;
        els.btnLogSr.textContent = "Lưu kết quả vào SR";
      }
      if (els.srLogStatus) {
        els.srLogStatus.textContent = "";
      }

      if (els.resultBanner) {
        els.resultBanner.scrollIntoView({ behavior: "smooth", block: "nearest" });
      }
      if (sessionRecorded) {
        window.dispatchEvent(
          new CustomEvent("toeic:quizGraded", {
            detail: {
              packId: state.currentPackId,
              result,
              questions: scopedQuestions,
            },
          })
        );
      }
    } catch (err) {
      if (gradeReqSeq !== state.packReqSeq) return;
      console.error("Failed to grade quiz:", err);
      if (els.resultBanner) {
        clearEl(els.resultBanner);
        els.resultBanner.appendChild(
          createErrorBanner(
            `Không thể chấm điểm: ${err.message || "lỗi không xác định"}`,
            () => submitQuiz()
          )
        );
        setVisible(els.resultBanner, true);
      }
    } finally {
      syncSubmitButtonState();
    }
  }

  function resetQuiz() {
    if (!state.currentPackId) return;
    pauseTimer();
    stopInlineAudio();
    if (!state.isQuickDrill) {
      clearDraft(state.currentPackId);
    }

    state.answers = {};
    state.timings = {};
    state.gradeResult = null;
    state.gradedSectionIndex = null;
    state.resultFilter = "all";
    state.srLoggedForCurrentGrade = false;
    state.timerSeconds = 0;
    state.lastActivityMs = null;
    state.fullAudioPosMap.clear();

    setVisible(els.resultBanner, false);
    if (els.quizVocabBanner) {
      clearEl(els.quizVocabBanner);
      setVisible(els.quizVocabBanner, false);
    }
    setVisible(els.resultRecommendations, false);
    setVisible(els.resultFilters, false);
    setVisible(els.btnLogSr, false);
    if (els.srLogStatus) els.srLogStatus.textContent = "";

    renderTimer();
    renderQuizBody();
    updateAnsweredCount();
    syncSubmitButtonState();
    renderSidebar();
  }

  async function logGradedToSr() {
    if (!state.gradeResult || !Array.isArray(state.gradeResult.results)) {
      return;
    }

    // Only log items where the user actually selected an answer
    const gradedRows = state.gradeResult.results;
    const targetRows = gradedRows.filter((r) => Boolean(r && (r.is_answered ?? r.chosen)));

    if (targetRows.length === 0) {
      if (els.srLogStatus) {
        els.srLogStatus.textContent = "Bạn chưa bấm chọn câu nào để lưu vào SR.";
      }
      return;
    }

    const items = targetRows.map((r) => ({
      id: r.qid,
      result: r.is_correct ? "correct" : "wrong",
      part: r.part || "",
      chosen: r.chosen || "",
      answer: r.correct || "",
      dang_cau: r.dang_cau || "",
      de_bai: r.de_bai || "",
      cause: r.is_correct ? "" : "sai khi luyện đề",
      sister: false,
    }));

    if (els.btnLogSr) {
      els.btnLogSr.disabled = true;
      els.btnLogSr.textContent = "Đang lưu SR...";
    }
    if (els.srLogStatus) {
      els.srLogStatus.textContent = "";
    }

    try {
      const data = await fetchJson("/api/sr/log", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ items }),
      });

      const loggedCount = Number(data && data.logged !== undefined ? data.logged : items.length);
      state.srLoggedForCurrentGrade = true;
      if (els.btnLogSr) {
        els.btnLogSr.textContent = "Đã lưu vào SR";
      }
      if (els.srLogStatus) {
        els.srLogStatus.textContent = `✓ Đã ghi nhận ${loggedCount} câu vào error_log.json.`;
      }

      // Mark SR & Analytics dashboards stale so next visit reflects fresh counts
      state.srLoaded = false;
      state.analyticsLoaded = false;
      window.dispatchEvent(
        new CustomEvent("toeic:progressMutated", {
          detail: { action: "sr_log", count: loggedCount },
        })
      );
    } catch (err) {
      console.error("Failed to log quiz results to SR:", err);
      if (els.btnLogSr) {
        els.btnLogSr.disabled = false;
        els.btnLogSr.textContent = "Lưu kết quả vào SR";
      }
      if (els.srLogStatus) {
        els.srLogStatus.textContent = `Lỗi lưu SR: ${err.message || "không xác định"}`;
      }
    }
  }

  // ---------------------------------------------------------------------------
  // Adaptive Progress Analytics & Quick Drill (Tiến độ & Luyện nhanh)
  // ---------------------------------------------------------------------------

  function formatDateShort(isoStr) {
    if (!isoStr) return "—";
    const dt = new Date(isoStr);
    if (Number.isNaN(dt.getTime())) return String(isoStr).slice(0, 10);
    const dd = String(dt.getDate()).padStart(2, "0");
    const mm = String(dt.getMonth() + 1).padStart(2, "0");
    const hh = String(dt.getHours()).padStart(2, "0");
    const mi = String(dt.getMinutes()).padStart(2, "0");
    return `${dd}/${mm} ${hh}:${mi}`;
  }

  function renderAnalyticsSidebar(query) {
    const quickPresets = [
      { label: "Luyện nhanh 5p · Điểm yếu", duration: 5, mode: "weakness", badge: "5p" },
      { label: "Luyện nhanh 10p · Đủ 7 Part", duration: 10, mode: "balanced", badge: "10p" },
      { label: "Luyện nhanh 15p · Đọc P5–7", duration: 15, mode: "reading", badge: "15p" },
      { label: "Luyện nhanh 10p · Nghe P1–4", duration: 10, mode: "listening", badge: "10p" },
    ].filter((p) => matchesSearch([p.label, p.mode, p.badge], query));

    if (quickPresets.length > 0) {
      els.sidebarList.appendChild(
        el("div", { className: "sidebar-group-title" }, "Khởi tạo nhanh")
      );
      for (const preset of quickPresets) {
        els.sidebarList.appendChild(
          el(
            "button",
            {
              type: "button",
              className: "sidebar-item",
              onClick: () => {
                startQuickDrill(preset.duration, preset.mode, "analytics");
                closeSidebarOnMobile();
              },
            },
            el("span", { className: "sidebar-item-title" }, preset.label),
            el(
              "span",
              { className: "sidebar-item-meta" },
              el("span", { className: "badge badge-primary" }, preset.badge)
            )
          )
        );
      }
    }

    if (state.packs.length > 0) {
      const matchingPacks = state.packs.filter((pack) =>
        matchesSearch([pack.title, pack.category, pack.id], query)
      );
      if (matchingPacks.length > 0) {
        els.sidebarList.appendChild(
          el("div", { className: "sidebar-group-title" }, "Bộ đề mốc dài")
        );
        for (const pack of matchingPacks.slice(0, 12)) {
          els.sidebarList.appendChild(
            el(
              "button",
              {
                type: "button",
                className: "sidebar-item",
                onClick: () => {
                  switchTab("packs");
                  selectPack(pack.id);
                  closeSidebarOnMobile();
                },
              },
              el("span", { className: "sidebar-item-title" }, pack.title || pack.id),
              el(
                "span",
                { className: "sidebar-item-meta" },
                el(
                  "span",
                  { className: "badge badge-muted" },
                  `${pack.question_count ?? 0} câu`
                )
              )
            )
          );
        }
      }
    }
  }

  function handleRecommendationAction(rec, sourceContext) {
    if (!rec || !rec.action_type) return;
    closeSidebarOnMobile();
    if (rec.action_type === "quick_drill") {
      startQuickDrill(
        Number(rec.duration_minutes || 10),
        rec.mode || "balanced",
        sourceContext
      );
    } else if (rec.action_type === "pack" && rec.pack_id) {
      switchTab("packs");
      selectPack(rec.pack_id);
    } else if (rec.action_type === "sr") {
      switchTab("sr");
    }
  }

  function buildRecommendationCards(recs, sourceContext) {
    const list = Array.isArray(recs) ? recs : [];
    const cards = [];
    for (const rec of list) {
      let btnLabel = "Bắt đầu ngay";
      if (rec.action_type === "pack") btnLabel = "Mở bộ đề";
      else if (rec.action_type === "sr") btnLabel = "Mở Ôn tập SR";
      cards.push(
        el(
          "div",
          { className: "rec-card" },
          el(
            "div",
            { className: "rec-card-body" },
            rec.badge
              ? el("span", { className: "badge badge-primary" }, rec.badge)
              : null,
            el("h4", { className: "rec-card-title" }, rec.title || "Gợi ý học tập"),
            rec.reason
              ? el("p", { className: "rec-card-reason" }, rec.reason)
              : null
          ),
          el(
            "button",
            {
              type: "button",
              className: "btn btn-primary btn-sm",
              onClick: () => handleRecommendationAction(rec, sourceContext),
            },
            btnLabel
          )
        )
      );
    }
    return cards;
  }

  function renderResultRecommendations(recs) {
    if (!els.resultRecommendations) return;
    clearEl(els.resultRecommendations);
    if (!Array.isArray(recs) || recs.length === 0) {
      setVisible(els.resultRecommendations, false);
      return;
    }
    els.resultRecommendations.appendChild(
      el("h4", { className: "result-rec-heading" }, "Đề xuất bước tiếp theo")
    );
    els.resultRecommendations.appendChild(
      el("div", { className: "rec-grid" }, buildRecommendationCards(recs, "workspace"))
    );
    setVisible(els.resultRecommendations, true);
  }

  const FALLBACK_PART_SPECS = {
    "Part 2": {
      part: "Part 2",
      short_label: "P2 Hỏi-Đáp",
      name: "Hỏi – Đáp nhanh",
      is_listening: true,
      unit: "questions",
      unit_label: "câu",
      default_count: 10,
      supports_passage_type: false,
      total_questions: 375,
      total_groups: 375,
      ets_mp3_questions: 375,
      presets: [
        { count: 5, unit: "questions", label: "5 câu", estimated_minutes: 2 },
        { count: 10, unit: "questions", label: "10 câu", estimated_minutes: 4 },
        { count: 15, unit: "questions", label: "15 câu", estimated_minutes: 6 },
      ],
    },
    "Part 3": {
      part: "Part 3",
      short_label: "P3 Hội thoại",
      name: "Hội thoại ngắn",
      is_listening: true,
      unit: "groups",
      unit_label: "đoạn",
      default_count: 1,
      supports_passage_type: false,
      total_questions: 555,
      total_groups: 185,
      ets_mp3_questions: 555,
      presets: [
        { count: 1, unit: "groups", label: "1 đoạn (3 câu)", estimated_minutes: 1 },
        { count: 2, unit: "groups", label: "2 đoạn (6 câu)", estimated_minutes: 3 },
        { count: 3, unit: "groups", label: "3 đoạn (9 câu)", estimated_minutes: 4 },
      ],
    },
    "Part 4": {
      part: "Part 4",
      short_label: "P4 Bài nói",
      name: "Bài nói ngắn",
      is_listening: true,
      unit: "groups",
      unit_label: "bài",
      default_count: 1,
      supports_passage_type: false,
      total_questions: 381,
      total_groups: 127,
      ets_mp3_questions: 381,
      presets: [
        { count: 1, unit: "groups", label: "1 bài (3 câu)", estimated_minutes: 2 },
        { count: 2, unit: "groups", label: "2 bài (6 câu)", estimated_minutes: 3 },
        { count: 3, unit: "groups", label: "3 bài (9 câu)", estimated_minutes: 5 },
      ],
    },
    "Part 5": {
      part: "Part 5",
      short_label: "P5 Điền từ",
      name: "Hoàn thành câu",
      is_listening: false,
      unit: "questions",
      unit_label: "câu",
      default_count: 10,
      supports_passage_type: false,
      total_questions: 1518,
      total_groups: 1518,
      ets_mp3_questions: 0,
      presets: [
        { count: 5, unit: "questions", label: "5 câu", estimated_minutes: 2 },
        { count: 10, unit: "questions", label: "10 câu", estimated_minutes: 4 },
        { count: 15, unit: "questions", label: "15 câu", estimated_minutes: 6 },
        { count: 20, unit: "questions", label: "20 câu", estimated_minutes: 8 },
      ],
    },
    "Part 6": {
      part: "Part 6",
      short_label: "P6 Đoạn văn",
      name: "Hoàn thành đoạn văn",
      is_listening: false,
      unit: "groups",
      unit_label: "đoạn",
      default_count: 1,
      supports_passage_type: false,
      total_questions: 512,
      total_groups: 128,
      ets_mp3_questions: 0,
      presets: [
        { count: 1, unit: "groups", label: "1 đoạn (4 câu)", estimated_minutes: 2 },
        { count: 2, unit: "groups", label: "2 đoạn (8 câu)", estimated_minutes: 5 },
        { count: 3, unit: "groups", label: "3 đoạn (12 câu)", estimated_minutes: 7 },
      ],
    },
    "Part 7": {
      part: "Part 7",
      short_label: "P7 Đọc hiểu",
      name: "Đọc hiểu đoạn văn",
      is_listening: false,
      unit: "groups",
      unit_label: "bài",
      default_count: 1,
      supports_passage_type: true,
      total_questions: 897,
      total_groups: 247,
      single_groups: 197,
      multi_groups: 50,
      ets_mp3_questions: 0,
      presets: [
        { count: 1, unit: "groups", label: "1 bài", estimated_minutes: 4 },
        { count: 2, unit: "groups", label: "2 bài", estimated_minutes: 7 },
        { count: 3, unit: "groups", label: "3 bài", estimated_minutes: 11 },
      ],
    },
  };

  function getQuickDrillPartMap() {
    if (state.qdCatalog && state.qdCatalog.by_part) {
      return state.qdCatalog.by_part;
    }
    return FALLBACK_PART_SPECS;
  }

  function getDrillSeenKey(opts) {
    if (opts && opts.mode === "part" && opts.part) {
      const pt = opts.part === "Part 7" ? opts.passageType || "all" : "all";
      return `${opts.part}::${pt}`;
    }
    return `mix::${(opts && opts.mode) || "balanced"}`;
  }

  function selectPerPartChoice(partName) {
    const map = getQuickDrillPartMap();
    const spec = map[partName];
    if (!spec) return;
    state.qdPart = partName;
    state.qdPartUnit = spec.unit || "questions";
    state.qdPartCount = Number(spec.default_count || 10);
    if (!spec.supports_passage_type) {
      state.qdPassageType = "all";
    }
    renderPerPartLaunchers();
  }

  function setAnalyticsLauncherTab(tabMode) {
    state.qdLauncherTab = tabMode === "time" ? "time" : "part";
    const isPart = state.qdLauncherTab === "part";
    if (els.qdTabByPart) {
      els.qdTabByPart.classList.toggle("active", isPart);
      els.qdTabByPart.setAttribute("aria-selected", String(isPart));
    }
    if (els.qdTabByTime) {
      els.qdTabByTime.classList.toggle("active", !isPart);
      els.qdTabByTime.setAttribute("aria-selected", String(!isPart));
    }
    setVisible(els.qdPanelByPart, isPart);
    setVisible(els.qdPanelByTime, !isPart);
  }

  function updateDoneTabBadge(totalDone, currentWrong) {
    const doneNum = Math.max(0, Number(totalDone || 0));
    const wrongNum = Math.max(0, Number(currentWrong || 0));
    if (els.tabDoneBadge) {
      els.tabDoneBadge.textContent = String(doneNum);
      setVisible(els.tabDoneBadge, doneNum > 0);
      els.tabDoneBadge.classList.toggle("has-wrong", wrongNum > 0);
      els.tabDoneBadge.title =
        wrongNum > 0
          ? `${doneNum} câu đã làm (${wrongNum} câu đang sai)`
          : `${doneNum} câu đã làm`;
    }
    if (els.btnHomeOpenDone) {
      els.btnHomeOpenDone.textContent =
        doneNum > 0
          ? wrongNum > 0
            ? `Danh sách đã làm (${doneNum} · ${wrongNum} sai)`
            : `Danh sách đã làm (${doneNum})`
          : "Danh sách đã làm";
    }
  }

  function renderWeakTopicsStrip(containerEl) {
    if (!containerEl) return;
    clearEl(containerEl);
    const list =
      state.qdCatalog && Array.isArray(state.qdCatalog.prioritized_weak_topics)
        ? state.qdCatalog.prioritized_weak_topics
        : [];
    if (list.length === 0) {
      setVisible(containerEl, false);
      return;
    }

    containerEl.appendChild(
      el("span", { className: "weak-topics-strip-label" }, "Ưu tiên lượt tới (câu mới):")
    );
    const chipRow = el("div", { className: "weak-topics-chips" });
    for (const wt of list.slice(0, 5)) {
      const wrongTxt =
        Number(wt.current_wrong || 0) > 0
          ? `${wt.current_wrong} sai`
          : `${wt.total_wrong || 1} lần sai`;
      chipRow.appendChild(
        el(
          "button",
          {
            type: "button",
            className: "weak-topic-chip",
            title: `Chọn ${wt.part} — còn ${wt.unseen_available ?? 0} câu mới thuộc dạng "${wt.topic_label}"`,
            onClick: () => {
              selectPerPartChoice(wt.part);
            },
          },
          el("span", { className: "weak-topic-chip-part" }, wt.part),
          el("span", null, wt.topic_label),
          el("span", { className: "weak-topic-chip-meta" }, wrongTxt)
        )
      );
    }
    containerEl.appendChild(chipRow);
    setVisible(containerEl, true);
  }

  function renderOnePerPartLauncher(target) {
    if (!target.partsEl || !target.sizesEl || !target.ctaBtn) return;
    const partMap = getQuickDrillPartMap();
    const partsOrder = ["Part 2", "Part 3", "Part 4", "Part 5", "Part 6", "Part 7"];
    if (!partMap[state.qdPart] || Number(partMap[state.qdPart].total_questions || 0) <= 0) {
      state.qdPart = "Part 5";
    }
    const activeSpec = partMap[state.qdPart] || partMap["Part 5"];

    renderWeakTopicsStrip(target.weakStripEl);

    clearEl(target.partsEl);
    for (const partName of partsOrder) {
      const spec = partMap[partName];
      if (!spec || Number(spec.total_questions || 0) <= 0) continue;
      const isSelected = partName === state.qdPart;
      const doneQ = Number(spec.done_questions || 0);
      const unseenQ =
        typeof spec.unseen_questions === "number"
          ? spec.unseen_questions
          : Number(spec.total_questions || 0);
      const unseenG =
        typeof spec.unseen_groups === "number"
          ? spec.unseen_groups
          : Number(spec.total_groups || 0);
      let metaText;
      if (doneQ > 0) {
        metaText =
          spec.unit === "groups"
            ? `Còn ${unseenG}/${spec.total_groups} ${spec.unit_label} mới · ${doneQ} đã làm`
            : `Còn ${unseenQ}/${spec.total_questions} mới · ${doneQ} đã làm`;
      } else {
        metaText =
          spec.unit === "groups"
            ? `${spec.total_groups} ${spec.unit_label} · ${spec.total_questions} câu`
            : `${spec.total_questions} câu`;
      }
      const iconPrefix = spec.is_listening ? "🎧 " : "📖 ";

      target.partsEl.appendChild(
        el(
          "button",
          {
            type: "button",
            role: "radio",
            className: `qd-part-btn${isSelected ? " active" : ""}`,
            "aria-checked": String(isSelected),
            dataset: { part: partName },
            onClick: () => selectPerPartChoice(partName),
          },
          el("span", { className: "qd-part-btn-title" }, `${iconPrefix}${spec.short_label || partName}`),
          el("span", { className: "qd-part-btn-meta" }, metaText)
        )
      );
    }

    clearEl(target.sizesEl);
    const presets = Array.isArray(activeSpec.presets) ? activeSpec.presets : [];
    const activePreset =
      presets.find((p) => Number(p.count) === Number(state.qdPartCount)) ||
      presets[0] || {
        count: Number(activeSpec.default_count || 10),
        unit: activeSpec.unit || "questions",
        label: `${activeSpec.default_count || 10} ${activeSpec.unit_label || "câu"}`,
        estimated_minutes: 4,
      };
    state.qdPartCount = Number(activePreset.count);
    state.qdPartUnit = activePreset.unit || activeSpec.unit || "questions";

    for (const preset of presets) {
      const isCur = Number(preset.count) === Number(state.qdPartCount);
      target.sizesEl.appendChild(
        el(
          "button",
          {
            type: "button",
            className: `filter-btn${isCur ? " active" : ""}`,
            "aria-pressed": String(isCur),
            dataset: { count: String(preset.count) },
            onClick: () => {
              state.qdPartCount = Number(preset.count);
              state.qdPartUnit = preset.unit || activeSpec.unit || "questions";
              renderPerPartLaunchers();
            },
          },
          preset.label
        )
      );
    }

    if (target.ptypeWrap && target.ptypeEl) {
      const showPtype = Boolean(activeSpec.supports_passage_type);
      setVisible(target.ptypeWrap, showPtype);
      if (showPtype) {
        clearEl(target.ptypeEl);
        const ptypeChoices = [
          { key: "all", label: "Tất cả" },
          {
            key: "single",
            label: `Bài đơn (${activeSpec.single_groups || 31})`,
          },
          {
            key: "multi",
            label: `Bài đôi / ba (${activeSpec.multi_groups || 16})`,
          },
        ];
        for (const ch of ptypeChoices) {
          const isCur = state.qdPassageType === ch.key;
          target.ptypeEl.appendChild(
            el(
              "button",
              {
                type: "button",
                className: `filter-btn${isCur ? " active" : ""}`,
                "aria-pressed": String(isCur),
                onClick: () => {
                  state.qdPassageType = ch.key;
                  renderPerPartLaunchers();
                },
              },
              ch.label
            )
          );
        }
      }
    }

    const estMin = activePreset.estimated_minutes
      ? ` (~${activePreset.estimated_minutes} phút)`
      : "";
    if (!state.quickDrillInFlight) {
      target.ctaBtn.textContent = `Bắt đầu ${state.qdPart} · ${activePreset.label}${estMin}`;
    }

    if (target.noteEl) {
      clearEl(target.noteEl);
      const partWeakList = Array.isArray(activeSpec.weak_topics) ? activeSpec.weak_topics : [];
      const partDoneQ = Number(activeSpec.done_questions || 0);
      const partUnseenQ =
        typeof activeSpec.unseen_questions === "number"
          ? activeSpec.unseen_questions
          : Number(activeSpec.total_questions || 0);
      const weakSuffix =
        partWeakList.length > 0
          ? ` · Ưu tiên câu mới dạng: ${partWeakList
              .slice(0, 2)
              .map((w) => w.topic_label)
              .join(", ")}.`
          : "";
      const doneSuffix =
        partDoneQ > 0
          ? ` Đã ẩn ${partDoneQ} câu đã làm (còn ${partUnseenQ} câu mới).`
          : "";

      if (activeSpec.is_listening) {
        const etsCnt = Number(activeSpec.ets_mp3_questions || 0);
        const mp3Hint =
          etsCnt > 0
            ? ` (${etsCnt} câu giọng gốc ETS MP3 · tua ±3s/±5s, tốc độ 0.75×–1.25×, chế độ ẩn chữ).`
            : " (dùng file MP3 gốc ETS khi có sẵn trong toeic_plan/ets_audio — không dùng giọng đọc AI).";
        target.noteEl.appendChild(
          el("span", { className: "badge badge-ok" }, "🎧 Giọng gốc ETS")
        );
        target.noteEl.appendChild(
          el("span", null, `${state.qdPart} lấy 100% từ kho đề ETS${mp3Hint}${doneSuffix}${weakSuffix}`)
        );
      } else {
        target.noteEl.appendChild(
          el("span", { className: "badge badge-muted" }, `Kho ${state.qdPart}`)
        );
        target.noteEl.appendChild(
          el(
            "span",
            null,
            `${partUnseenQ}/${activeSpec.total_questions} câu mới chưa làm (${activeSpec.total_groups} nhóm nguyên vẹn).${doneSuffix}${weakSuffix || " Tự bỏ qua câu đã làm và ưu tiên câu mới thuộc dạng hay sai."}`
          )
        );
      }
    }
  }

  function renderPerPartLaunchers() {
    renderOnePerPartLauncher({
      weakStripEl: els.homeWeakTopicsStrip,
      partsEl: els.homePartDrillParts,
      sizesEl: els.homePartDrillSizes,
      ptypeWrap: els.homePartDrillPtypeWrap,
      ptypeEl: els.homePartDrillPtype,
      noteEl: els.homePartDrillNote,
      ctaBtn: els.btnHomeStartPartDrill,
    });
    renderOnePerPartLauncher({
      weakStripEl: els.analyticsWeakTopicsStrip,
      partsEl: els.analyticsPartDrillParts,
      sizesEl: els.analyticsPartDrillSizes,
      ptypeWrap: els.analyticsPartDrillPtypeWrap,
      ptypeEl: els.analyticsPartDrillPtype,
      noteEl: els.analyticsPartDrillNote,
      ctaBtn: els.btnAnalyticsStartPartDrill,
    });
  }

  async function loadQuickDrillCatalog() {
    try {
      const cat = await fetchJson("/api/quick-drill/catalog");
      if (cat && cat.by_part) {
        state.qdCatalog = cat;
        updateDoneTabBadge(
          typeof cat.history_done_questions === "number"
            ? cat.history_done_questions
            : cat.done_questions,
          typeof cat.history_wrong_questions === "number"
            ? cat.history_wrong_questions
            : cat.wrong_questions
        );
        renderPerPartLaunchers();
      }
    } catch (err) {
      console.warn("Failed to load quick-drill catalog, using defaults:", err);
    }
  }

  function startNextQuickDrillSet(sourceContext) {
    const meta = state.quickDrillMeta;
    const base = state.qdLastRequest || (meta
      ? {
          mode: meta.mode || "balanced",
          durationMinutes: meta.duration_minutes || 10,
          part: meta.part || null,
          count: meta.requested_count || null,
          unit: meta.unit || null,
          passageType: meta.passage_type || "all",
        }
      : { mode: "balanced", durationMinutes: 10 });
    startQuickDrill({ ...base, avoidRepeat: true }, null, sourceContext || "workspace");
  }

  function renderQuickDrillBanner() {
    if (!els.quickDrillBanner) return;
    clearEl(els.quickDrillBanner);
    if (!state.isQuickDrill || !state.quickDrillMeta) {
      setVisible(els.quickDrillBanner, false);
      return;
    }
    const meta = state.quickDrillMeta;
    const isDoneReview = meta.mode === "done_review";
    const regenLabel = meta.part
      ? `Làm bộ ${meta.part} mới (không lặp)`
      : "Tạo đề nhanh mới";
    const prioTopics = Array.isArray(meta.prioritized_weak_topics)
      ? meta.prioritized_weak_topics
      : [];

    const textBlock = el(
      "div",
      { className: "quick-drill-banner-text" },
      el("strong", null, isDoneReview ? "Chế độ làm lại: " : "Lý do chọn đề: "),
      meta.selection_reason || `Bài luyện nhanh ${meta.duration_minutes} phút.`
    );

    if (prioTopics.length > 0 || Number(meta.done_excluded_count || 0) > 0) {
      const badgeLine = el("div", { className: "qd-banner-tags" });
      if (Number(meta.done_excluded_count || 0) > 0 && !meta.pool_reset) {
        badgeLine.appendChild(
          el(
            "span",
            { className: "badge badge-muted" },
            `Đã ẩn ${meta.done_excluded_count} câu làm rồi`
          )
        );
      }
      for (const wt of prioTopics.slice(0, 4)) {
        badgeLine.appendChild(
          el(
            "span",
            { className: "badge badge-warn" },
            `Ưu tiên: ${wt.topic_label} (${wt.selected_count} câu mới)`
          )
        );
      }
      textBlock.appendChild(badgeLine);
    }

    els.quickDrillBanner.appendChild(textBlock);
    els.quickDrillBanner.appendChild(
      el(
        "div",
        { className: "quick-drill-banner-actions" },
        isDoneReview
          ? el(
              "button",
              {
                type: "button",
                className: "btn btn-primary btn-sm",
                onClick: () => returnToPackCatalog("done"),
              },
              "← Về Danh sách đã làm"
            )
          : el(
              "button",
              {
                type: "button",
                className: "btn btn-secondary btn-sm btn-quick-drill-regen",
                disabled: state.quickDrillInFlight,
                onClick: () => startNextQuickDrillSet("workspace"),
              },
              state.quickDrillInFlight ? "Đang tạo đề nhanh..." : regenLabel
            ),
        el(
          "button",
          {
            type: "button",
            className: "btn btn-secondary btn-sm",
            onClick: () => returnToPackCatalog("packs"),
          },
          "Quay lại danh sách bộ đề"
        )
      )
    );
    setVisible(els.quickDrillBanner, true);
  }

  async function startQuickDrill(optionsOrDuration, mode, sourceContext) {
    if (state.quickDrillInFlight) return;
    state.quickDrillInFlight = true;

    let opts;
    if (optionsOrDuration && typeof optionsOrDuration === "object") {
      opts = { ...optionsOrDuration };
    } else {
      opts = {
        durationMinutes: Number(optionsOrDuration),
        mode: mode || state.qdMode || "balanced",
      };
    }

    const isPartMode = opts.mode === "part" || Boolean(opts.part);
    const dur = isPartMode
      ? Math.max(1, Number(opts.durationMinutes) || 5)
      : [5, 10, 15].includes(Number(opts.durationMinutes))
      ? Number(opts.durationMinutes)
      : 10;
    const modeVal = isPartMode ? "part" : opts.mode || state.qdMode || "balanced";
    const ctx =
      sourceContext ||
      (state.activeTab === "analytics"
        ? "analytics"
        : state.currentPackId
        ? "workspace"
        : "home");

    const seenKey = getDrillSeenKey({
      mode: modeVal,
      part: opts.part,
      passageType: opts.passageType,
    });
    const prevSeenSet = state.qdSeenByKey.get(seenKey);
    const excludeQids =
      opts.avoidRepeat && prevSeenSet && prevSeenSet.size > 0
        ? Array.from(prevSeenSet).slice(-1500)
        : [];

    const requestBody = isPartMode
      ? {
          mode: "part",
          part: opts.part || state.qdPart || "Part 5",
          count: Number(opts.count || state.qdPartCount || 10),
          unit: opts.unit || state.qdPartUnit || "questions",
          passage_type: opts.passageType || state.qdPassageType || "all",
          exclude_qids: excludeQids.length > 0 ? excludeQids : undefined,
        }
      : {
          duration_minutes: dur,
          mode: modeVal,
          exclude_qids: excludeQids.length > 0 ? excludeQids : undefined,
        };

    state.qdLastRequest = isPartMode
      ? {
          mode: "part",
          part: requestBody.part,
          count: requestBody.count,
          unit: requestBody.unit,
          passageType: requestBody.passage_type,
        }
      : {
          mode: modeVal,
          durationMinutes: dur,
        };

    if (ctx === "analytics" && els.qdLauncherStatus) {
      els.qdLauncherStatus.textContent = "";
    }
    if (ctx === "home") {
      if (els.homeQuickStatus) els.homeQuickStatus.textContent = "";
      if (els.homePartDrillStatus) els.homePartDrillStatus.textContent = "";
    }
    if (els.btnHomeQuickDrill) {
      els.btnHomeQuickDrill.disabled = true;
      els.btnHomeQuickDrill.textContent = "Đang tạo đề nhanh...";
    }
    if (els.btnStartQuickDrill) {
      els.btnStartQuickDrill.disabled = true;
      els.btnStartQuickDrill.textContent = "Đang tạo đề nhanh...";
    }
    if (els.btnHomeStartPartDrill) {
      els.btnHomeStartPartDrill.disabled = true;
      els.btnHomeStartPartDrill.textContent = "Đang tạo đề nhanh...";
    }
    if (els.btnAnalyticsStartPartDrill) {
      els.btnAnalyticsStartPartDrill.disabled = true;
      els.btnAnalyticsStartPartDrill.textContent = "Đang tạo đề nhanh...";
    }
    if (els.quickDrillBanner) {
      const regenBtn = els.quickDrillBanner.querySelector(".btn-quick-drill-regen");
      if (regenBtn) {
        regenBtn.disabled = true;
        regenBtn.textContent = "Đang tạo đề nhanh...";
      }
    }

    pauseTimer();
    stopInlineAudio();
    saveCurrentDraft();
    const reqSeq = ++state.packReqSeq;

    try {
      const drill = await fetchJson("/api/quick-drill", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(requestBody),
      });

      if (reqSeq !== state.packReqSeq) return;

      const questions = Array.isArray(drill.questions) ? drill.questions : [];
      if (questions.length === 0) {
        throw new Error("Không tìm thấy câu hỏi phù hợp trong kho.");
      }

      // Record seen QIDs for no-repeat next sets (reset cleanly if backend cycled the pool)
      const nextSeen = drill.pool_reset
        ? new Set()
        : new Set(state.qdSeenByKey.get(seenKey) || []);
      for (const q of questions) {
        if (q.qid) nextSeen.add(q.qid);
      }
      state.qdSeenByKey.set(seenKey, nextSeen);

      const syntheticPack = {
        id: drill.drill_id,
        title: drill.title || `Luyện nhanh ${dur} phút`,
        has_answers: true,
        question_count: questions.length,
        intro_html: "",
        full_audio: drill.full_audio || null,
        sections: [
          {
            index: 0,
            title: drill.part ? `Luyện nhanh ${drill.part}` : "Bài luyện nhanh",
            question_count: questions.length,
            full_audio: drill.full_audio || null,
            questions,
          },
        ],
      };

      pauseTimer();
      stopInlineAudio();
      state.isQuickDrill = true;
      state.returnTabAfterWorkspace = "packs";
      state.quickDrillMeta = drill;
      state.countdownTotalSeconds = Number(drill.countdown_seconds || dur * 60);
      state.currentPackId = drill.drill_id;
      state.currentPack = syntheticPack;
      state.activeSectionIndex = null;
      state.answers = {};
      state.timings = {};
      state.gradeResult = null;
      state.gradedSectionIndex = null;
      state.resultFilter = "all";
      state.srLoggedForCurrentGrade = false;
      state.timerSeconds = 0;
      state.lastActivityMs = null;
      state.audioRevealMap.clear();
      state.fullAudioPosMap.clear();
      state.activeFullAudioCtrl = null;
      state.p2InlineStarters = [];

      switchTab("packs");
      closeSidebarOnMobile();
      window.scrollTo({ top: 0, behavior: "auto" });
      setVisible(els.packEmpty, false);
      setVisible(els.packWorkspace, true);
      setVisible(els.resultBanner, false);
      setVisible(els.resultRecommendations, false);
      setVisible(els.resultFilters, false);
      setVisible(els.btnLogSr, false);
      if (els.srLogStatus) els.srLogStatus.textContent = "";

      renderPackHeader();
      renderQuickDrillBanner();
      renderSectionPills();
      renderQuizBody();
      updateAnsweredCount();
      syncSubmitButtonState();
      renderTimer();
      startTimer();
    } catch (err) {
      if (reqSeq !== state.packReqSeq) return;
      console.error("Failed to generate quick drill:", err);
      const errMsg = `Không thể tạo đề nhanh: ${err.message || "lỗi không xác định"}`;
      if (ctx === "home") {
        if (isPartMode && els.homePartDrillStatus) {
          els.homePartDrillStatus.textContent = errMsg;
        } else if (els.homeQuickStatus) {
          els.homeQuickStatus.textContent = errMsg;
        }
      } else if (ctx === "analytics") {
        if (els.qdLauncherStatus) {
          els.qdLauncherStatus.textContent = errMsg;
        }
      } else if (els.resultBanner) {
        clearEl(els.resultBanner);
        els.resultBanner.appendChild(
          createErrorBanner(errMsg, () => startQuickDrill(state.qdLastRequest || opts, null, "workspace"))
        );
        setVisible(els.resultBanner, true);
      }
    } finally {
      state.quickDrillInFlight = false;
      if (els.btnHomeQuickDrill) {
        els.btnHomeQuickDrill.disabled = false;
        els.btnHomeQuickDrill.textContent = "Luyện nhanh 10 phút";
      }
      if (els.btnStartQuickDrill) {
        els.btnStartQuickDrill.disabled = false;
        els.btnStartQuickDrill.textContent = "Bắt đầu luyện nhanh";
      }
      if (els.btnHomeStartPartDrill) {
        els.btnHomeStartPartDrill.disabled = false;
      }
      if (els.btnAnalyticsStartPartDrill) {
        els.btnAnalyticsStartPartDrill.disabled = false;
      }
      renderPerPartLaunchers();
      if (els.quickDrillBanner) {
        const regenBtn = els.quickDrillBanner.querySelector(".btn-quick-drill-regen");
        if (regenBtn) {
          regenBtn.disabled = false;
          const curMeta = state.quickDrillMeta;
          regenBtn.textContent =
            curMeta && curMeta.part
              ? `Làm bộ ${curMeta.part} mới (không lặp)`
              : "Tạo đề nhanh mới";
        }
      }
    }
  }

  // ---------------------------------------------------------------------------
  // Done Questions List & Free-Time Retry Drills (Danh sách câu đã làm)
  // ---------------------------------------------------------------------------

  function syncDoneSelectionControls() {
    const items =
      state.doneData && Array.isArray(state.doneData.items) ? state.doneData.items : [];
    const availItems = items.filter((it) => it && it.available_in_bank !== false);
    const selCount = state.doneSelectedQids.size;

    if (els.btnDoneRetrySelected) {
      setVisible(els.btnDoneRetrySelected, selCount > 0);
      els.btnDoneRetrySelected.textContent = `Làm lại ${selCount} câu đã chọn`;
      els.btnDoneRetrySelected.disabled = state.doneDrillInFlight || selCount === 0;
    }
    if (els.btnDoneClearSelection) {
      setVisible(els.btnDoneClearSelection, selCount > 0);
      els.btnDoneClearSelection.disabled = state.doneDrillInFlight;
    }
    if (els.chkDoneSelectAll) {
      if (availItems.length === 0) {
        els.chkDoneSelectAll.checked = false;
        els.chkDoneSelectAll.indeterminate = false;
        els.chkDoneSelectAll.disabled = true;
      } else {
        els.chkDoneSelectAll.disabled = false;
        const selectedVisible = availItems.filter((it) =>
          state.doneSelectedQids.has(it.qid)
        ).length;
        els.chkDoneSelectAll.checked = selectedVisible === availItems.length;
        els.chkDoneSelectAll.indeterminate =
          selectedVisible > 0 && selectedVisible < availItems.length;
      }
    }
  }

  function getSelectedDoneRetryCount() {
    const raw = els.doneRetryCount ? Number(els.doneRetryCount.value) : 10;
    return Number.isFinite(raw) && raw >= 1 && raw <= 100 ? raw : 10;
  }

  async function loadDoneQuestions() {
    const reqSeq = ++state.doneReqSeq;
    state.doneLoading = true;
    state.doneError = null;
    if (els.doneRetryStatus) els.doneRetryStatus.textContent = "";

    if (!state.doneData && els.doneQuestionsList) {
      clearEl(els.doneQuestionsList);
      els.doneQuestionsList.appendChild(createLoadingBox("Đang tải danh sách câu đã làm..."));
    }

    const params = new URLSearchParams();
    params.set("status", state.doneStatus || "all");
    if (state.donePart) params.set("part", state.donePart);
    if (state.doneTopicKey) params.set("topic_key", state.doneTopicKey);
    if (state.doneSort) params.set("sort", state.doneSort);
    if (state.doneSearch && state.doneSearch.trim()) {
      params.set("q", state.doneSearch.trim());
    }
    params.set("limit", "500");

    try {
      const data = await fetchJson(`/api/done-questions?${params.toString()}`);
      if (reqSeq !== state.doneReqSeq) return;
      state.doneData = data;
      state.doneLoaded = true;
      const sum = (data && data.summary) || {};
      updateDoneTabBadge(sum.total_done, sum.current_wrong);

      // Keep only QIDs that still exist in the current visible items so bulk select is predictable
      const visibleAvail = new Set(
        ((data && data.items) || [])
          .filter((it) => it && it.available_in_bank !== false)
          .map((it) => it.qid)
      );
      for (const qid of Array.from(state.doneSelectedQids)) {
        if (!visibleAvail.has(qid)) {
          state.doneSelectedQids.delete(qid);
        }
      }
      renderDoneQuestionsView();
    } catch (err) {
      if (reqSeq !== state.doneReqSeq) return;
      console.error("Failed to load /api/done-questions:", err);
      state.doneError = err.message || "Không thể tải danh sách câu đã làm.";
      if (els.doneQuestionsList) {
        clearEl(els.doneQuestionsList);
        els.doneQuestionsList.appendChild(
          createErrorBanner(state.doneError, () => loadDoneQuestions())
        );
      }
    } finally {
      if (reqSeq === state.doneReqSeq) {
        state.doneLoading = false;
      }
    }
  }

  function renderDoneQuestionsView() {
    const data = state.doneData;
    if (!data) return;
    const sum = data.summary || {};
    const items = Array.isArray(data.items) ? data.items : [];
    const totalDone = Number(sum.total_done || 0);
    const curWrong = Number(sum.current_wrong || 0);
    const everWrong = Number(sum.ever_wrong || 0);
    const curCorrect = Number(sum.current_correct || 0);

    // 1. Summary KPI cards
    if (els.doneSummaryCards) {
      clearEl(els.doneSummaryCards);
      const cards = [
        {
          label: "Tổng câu đã làm",
          value: String(totalDone),
          sub: "Tự ẩn khỏi lượt luyện mới",
          badgeClass: "badge-primary",
        },
        {
          label: "Đang sai",
          value: String(curWrong),
          sub: curWrong > 0 ? "Ưu tiên làm lại để vá lỗi" : "Chưa có câu đang sai",
          badgeClass: curWrong > 0 ? "badge-danger" : "badge-ok",
        },
        {
          label: "Từng sai",
          value: String(everWrong),
          sub: "Gồm cả câu đã làm lại đúng",
          badgeClass: everWrong > 0 ? "badge-warn" : "badge-muted",
        },
        {
          label: "Đang đúng",
          value: String(curCorrect),
          sub: "Lúc rảnh vẫn mở làm lại được",
          badgeClass: "badge-ok",
        },
      ];
      for (const c of cards) {
        els.doneSummaryCards.appendChild(
          el(
            "div",
            { className: "sr-card" },
            el("div", { className: `badge ${c.badgeClass}` }, c.label),
            el(
              "div",
              {
                className: "sr-stat-value",
                style: { fontSize: "1.6rem", fontWeight: "700", marginTop: "0.4rem" },
              },
              c.value
            ),
            el(
              "div",
              { className: "sr-stat-sub", style: { marginTop: "0.25rem", opacity: "0.8" } },
              c.sub
            )
          )
        );
      }
    }

    // 2. Prioritized weak topics card
    const weakTopics = Array.isArray(sum.prioritized_weak_topics)
      ? sum.prioritized_weak_topics
      : [];
    if (els.doneWeakTopicsCard && els.doneWeakTopicsList) {
      clearEl(els.doneWeakTopicsList);
      if (weakTopics.length === 0) {
        setVisible(els.doneWeakTopicsCard, false);
      } else {
        for (const wt of weakTopics) {
          const wrongStat =
            Number(wt.current_wrong || 0) > 0
              ? `Đang sai ${wt.current_wrong} · Tổng sai ${wt.total_wrong}`
              : `Đã sai ${wt.total_wrong} lần (${Number(wt.accuracy_pct || 0).toFixed(0)}% đúng)`;
          els.doneWeakTopicsList.appendChild(
            el(
              "div",
              { className: "done-weak-topic-row" },
              el(
                "div",
                { className: "done-weak-topic-info" },
                el(
                  "div",
                  { className: "done-weak-topic-title-line" },
                  el("span", { className: "badge badge-muted" }, wt.part),
                  el("strong", { className: "done-weak-topic-name" }, wt.topic_label)
                ),
                el(
                  "div",
                  { className: "done-weak-topic-meta" },
                  `${wrongStat} · Còn ${wt.unseen_available ?? 0} câu mới trong kho`
                )
              ),
              el(
                "div",
                { className: "done-weak-topic-actions" },
                el(
                  "button",
                  {
                    type: "button",
                    className: "btn btn-primary btn-sm",
                    disabled: state.quickDrillInFlight,
                    onClick: () => {
                      const partMap = getQuickDrillPartMap();
                      const spec = partMap[wt.part] || {};
                      startQuickDrill(
                        {
                          mode: "part",
                          part: wt.part,
                          count: Number(spec.default_count || 10),
                          unit: spec.unit || "questions",
                          avoidRepeat: true,
                        },
                        null,
                        "done"
                      );
                    },
                  },
                  "Luyện câu mới"
                ),
                el(
                  "button",
                  {
                    type: "button",
                    className: "btn btn-secondary btn-sm",
                    onClick: () => {
                      state.doneStatus = "ever_wrong";
                      state.donePart = wt.part;
                      state.doneTopicKey = wt.topic_key;
                      if (els.donePartFilter) els.donePartFilter.value = wt.part;
                      loadDoneQuestions();
                      if (els.doneQuestionsList) {
                        els.doneQuestionsList.scrollIntoView({
                          behavior: "smooth",
                          block: "start",
                        });
                      }
                    },
                  },
                  "Xem câu đã làm"
                )
              )
            )
          );
        }
        setVisible(els.doneWeakTopicsCard, true);
      }
    }

    // 3. Status filter pills
    if (els.doneStatusTabs) {
      clearEl(els.doneStatusTabs);
      const tabs = [
        { key: "all", label: `Tất cả đã làm (${totalDone})` },
        { key: "wrong", label: `Đang sai (${curWrong})` },
        { key: "ever_wrong", label: `Từng sai (${everWrong})` },
        { key: "correct", label: `Đã đúng (${curCorrect})` },
      ];
      for (const tab of tabs) {
        const isActive = state.doneStatus === tab.key;
        els.doneStatusTabs.appendChild(
          el(
            "button",
            {
              type: "button",
              className: `filter-btn${isActive ? " active" : ""}`,
              "aria-pressed": String(isActive),
              dataset: { doneStatus: tab.key },
              onClick: () => {
                if (state.doneStatus === tab.key) return;
                state.doneStatus = tab.key;
                loadDoneQuestions();
              },
            },
            tab.label
          )
        );
      }
    }

    // 4. Populate dynamic topic filter select (matching selected Part)
    if (els.doneTopicFilter) {
      const topicsAll = Array.isArray(sum.topics) ? sum.topics : [];
      const matchingTopics = state.donePart
        ? topicsAll.filter((t) => t.part === state.donePart)
        : topicsAll;
      clearEl(els.doneTopicFilter);
      els.doneTopicFilter.appendChild(el("option", { value: "" }, "Tất cả dạng câu"));
      let foundSelected = false;
      for (const t of matchingTopics) {
        const val = t.topic_key;
        if (val === state.doneTopicKey) foundSelected = true;
        const prefix = state.donePart ? "" : `${t.part} · `;
        const lbl = `${prefix}${t.topic_label} (${t.done_count} câu · ${t.current_wrong} sai)`;
        els.doneTopicFilter.appendChild(el("option", { value: val }, lbl));
      }
      if (!foundSelected && state.doneTopicKey) {
        state.doneTopicKey = "";
      }
      els.doneTopicFilter.value = state.doneTopicKey || "";
    }

    if (els.donePartFilter) els.donePartFilter.value = state.donePart || "";
    if (els.doneSortSelect) els.doneSortSelect.value = state.doneSort || "recent";

    // 5. Update retry action buttons
    const availMatchedCount = items.filter((it) => it && it.available_in_bank !== false).length;
    if (els.btnDoneRetryWrong) {
      els.btnDoneRetryWrong.disabled = state.doneDrillInFlight || curWrong === 0;
      els.btnDoneRetryWrong.textContent =
        curWrong > 0 ? `Làm lại câu đang sai (${curWrong})` : "Chưa có câu đang sai";
    }
    if (els.btnDoneRetryFiltered) {
      els.btnDoneRetryFiltered.disabled = state.doneDrillInFlight || availMatchedCount === 0;
      const filterLbl =
        state.doneStatus === "correct"
          ? "Làm lại câu đã đúng"
          : state.doneStatus === "ever_wrong"
          ? "Làm lại câu từng sai"
          : state.doneStatus === "wrong"
          ? "Làm lại câu sai đang lọc"
          : "Làm lại theo bộ lọc";
      els.btnDoneRetryFiltered.textContent =
        availMatchedCount > 0 ? `${filterLbl} (${availMatchedCount})` : filterLbl;
    }
    syncDoneSelectionControls();

    // 6. List meta & question items
    if (els.doneListMeta) {
      const totalMatched = Number(data.total_matched ?? items.length);
      els.doneListMeta.textContent =
        totalDone === 0
          ? "Chưa có câu hỏi nào trong danh sách đã làm."
          : `Đang hiển thị ${items.length}/${totalMatched} câu khớp bộ lọc (${availMatchedCount} câu sẵn sàng làm lại).`;
    }

    if (!els.doneQuestionsList) return;
    clearEl(els.doneQuestionsList);

    if (totalDone === 0) {
      els.doneQuestionsList.appendChild(
        el(
          "div",
          { className: "catalog-empty" },
          el("strong", null, "Bạn chưa làm câu nào trên ứng dụng."),
          el(
            "span",
            null,
            "Hãy làm một bài Luyện nhanh hoặc Bộ đề — mọi câu bạn trả lời sẽ tự động gom vào đây."
          ),
          el(
            "div",
            { style: { marginTop: "0.75rem" } },
            el(
              "button",
              {
                type: "button",
                className: "btn btn-primary btn-sm",
                onClick: () => switchTab("packs"),
              },
              "Về màn hình Luyện đề"
            )
          )
        )
      );
      return;
    }

    if (items.length === 0) {
      els.doneQuestionsList.appendChild(
        el(
          "div",
          { className: "catalog-empty" },
          el("strong", null, "Không tìm thấy câu đã làm nào khớp bộ lọc."),
          el("span", null, "Thử đổi trạng thái, Part, dạng câu hoặc xóa ô tìm kiếm."),
          el(
            "div",
            { style: { marginTop: "0.75rem" } },
            el(
              "button",
              {
                type: "button",
                className: "btn btn-secondary btn-sm",
                onClick: () => {
                  state.doneStatus = "all";
                  state.donePart = "";
                  state.doneTopicKey = "";
                  state.doneSearch = "";
                  if (els.doneSearchInput) els.doneSearchInput.value = "";
                  loadDoneQuestions();
                },
              },
              "Xóa toàn bộ bộ lọc"
            )
          )
        )
      );
      return;
    }

    for (const item of items) {
      const canRetry = item.available_in_bank !== false;
      const isChecked = canRetry && state.doneSelectedQids.has(item.qid);
      const isCorrect = item.last_is_correct === true;
      const wasWrong = item.ever_wrong === true;

      let statusBadgeClass = "badge-ok";
      let statusBadgeText = "✓ Đã đúng";
      if (!isCorrect) {
        statusBadgeClass = "badge-danger";
        statusBadgeText = "✕ Đang sai";
      } else if (wasWrong) {
        statusBadgeClass = "badge-warn";
        statusBadgeText = "✓ Đã sửa đúng";
      }

      const checkboxEl = el("input", {
        type: "checkbox",
        className: "done-item-checkbox",
        checked: isChecked,
        disabled: !canRetry,
        "aria-label": `Chọn câu ${item.qid} để làm lại`,
        onChange: (evt) => {
          if (evt.target.checked) {
            state.doneSelectedQids.add(item.qid);
          } else {
            state.doneSelectedQids.delete(item.qid);
          }
          syncDoneSelectionControls();
        },
      });

      const answerInfo = item.last_chosen
        ? item.correct
          ? `Chọn gần nhất: ${item.last_chosen} (Đáp án: ${item.correct})`
          : `Chọn gần nhất: ${item.last_chosen}`
        : "";
      const timeInfo = item.last_done_at ? formatDateShort(item.last_done_at) : "";
      const metaPieces = [
        `Đã làm ${item.attempts} lần (Đúng ${item.correct_count} · Sai ${item.wrong_count})`,
        answerInfo,
        item.source_title || item.source_pack,
        timeInfo,
      ].filter(Boolean);

      const showRawDetail =
        item.dang_cau &&
        item.dang_cau.trim().toLowerCase() !== (item.topic_label || "").trim().toLowerCase();

      els.doneQuestionsList.appendChild(
        el(
          "article",
          {
            className: `done-item-card${!isCorrect ? " is-wrong" : ""}${
              !canRetry ? " is-unavailable" : ""
            }`,
            dataset: { qid: item.qid },
          },
          el("div", { className: "done-item-check-col" }, checkboxEl),
          el(
            "div",
            { className: "done-item-main" },
            el(
              "div",
              { className: "done-item-badges" },
              el("span", { className: `badge ${statusBadgeClass}` }, statusBadgeText),
              el("span", { className: "badge badge-muted" }, item.part),
              el("span", { className: "badge badge-primary" }, item.topic_label || "Tổng hợp"),
              el("code", { className: "done-item-qid" }, item.qid)
            ),
            item.stem_preview
              ? el("p", { className: "done-item-preview" }, item.stem_preview)
              : null,
            showRawDetail
              ? el("p", { className: "done-item-raw-topic" }, `Chi tiết dạng: ${item.dang_cau}`)
              : null,
            el("div", { className: "done-item-meta" }, metaPieces.join(" · "))
          ),
          el(
            "div",
            { className: "done-item-actions" },
            canRetry
              ? el(
                  "button",
                  {
                    type: "button",
                    className: "btn btn-secondary btn-sm",
                    disabled: state.doneDrillInFlight,
                    onClick: () => startDoneDrill({ qids: [item.qid] }),
                  },
                  "Làm lại"
                )
              : el(
                  "span",
                  {
                    className: "badge badge-muted",
                    title: "Câu hỏi cũ không còn trong kho đề hiện tại (vẫn dùng để ưu tiên dạng sai)",
                  },
                  "Đề cũ"
                )
          )
        )
      );
    }
  }

  async function startDoneDrill(requestBody) {
    if (state.doneDrillInFlight || state.quickDrillInFlight) return;
    state.doneDrillInFlight = true;
    if (els.doneRetryStatus) {
      els.doneRetryStatus.textContent = "Đang tạo bài làm lại từ danh sách đã làm...";
    }
    syncDoneSelectionControls();
    if (els.btnDoneRetryWrong) els.btnDoneRetryWrong.disabled = true;
    if (els.btnDoneRetryFiltered) els.btnDoneRetryFiltered.disabled = true;

    pauseTimer();
    stopInlineAudio();
    saveCurrentDraft();
    const reqSeq = ++state.packReqSeq;

    try {
      const drill = await fetchJson("/api/done-questions/drill", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(requestBody || { status: "wrong" }),
      });

      if (reqSeq !== state.packReqSeq) return;
      const questions = Array.isArray(drill.questions) ? drill.questions : [];
      if (questions.length === 0) {
        throw new Error("Không tìm thấy câu hỏi nào để làm lại.");
      }

      const syntheticPack = {
        id: drill.drill_id,
        title: drill.title || "Làm lại danh sách đã làm",
        has_answers: true,
        question_count: questions.length,
        intro_html: "",
        full_audio: drill.full_audio || null,
        sections: [
          {
            index: 0,
            title: "Làm lại câu đã làm",
            question_count: questions.length,
            full_audio: drill.full_audio || null,
            questions,
          },
        ],
      };

      pauseTimer();
      stopInlineAudio();
      state.isQuickDrill = true;
      state.returnTabAfterWorkspace = "done";
      state.quickDrillMeta = drill;
      state.countdownTotalSeconds = Number(drill.countdown_seconds || 0);
      state.currentPackId = drill.drill_id;
      state.currentPack = syntheticPack;
      state.activeSectionIndex = null;
      state.answers = {};
      state.timings = {};
      state.gradeResult = null;
      state.gradedSectionIndex = null;
      state.resultFilter = "all";
      state.srLoggedForCurrentGrade = false;
      state.timerSeconds = 0;
      state.lastActivityMs = null;
      state.audioRevealMap.clear();
      state.fullAudioPosMap.clear();
      state.activeFullAudioCtrl = null;
      state.p2InlineStarters = [];

      if (els.doneRetryStatus) els.doneRetryStatus.textContent = "";

      switchTab("packs");
      closeSidebarOnMobile();
      window.scrollTo({ top: 0, behavior: "auto" });
      setVisible(els.packEmpty, false);
      setVisible(els.packWorkspace, true);
      setVisible(els.resultBanner, false);
      setVisible(els.resultRecommendations, false);
      setVisible(els.resultFilters, false);
      setVisible(els.btnLogSr, false);
      if (els.srLogStatus) els.srLogStatus.textContent = "";

      renderPackHeader();
      renderQuickDrillBanner();
      renderSectionPills();
      renderQuizBody();
      updateAnsweredCount();
      syncSubmitButtonState();
      renderTimer();
      startTimer();
    } catch (err) {
      if (reqSeq !== state.packReqSeq) return;
      console.error("Failed to start done-questions retry drill:", err);
      if (els.doneRetryStatus) {
        els.doneRetryStatus.textContent = `Không thể tạo bài làm lại: ${
          err.message || "lỗi không xác định"
        }`;
      }
    } finally {
      state.doneDrillInFlight = false;
      renderDoneQuestionsView();
    }
  }

  async function loadAnalyticsDashboard() {
    const reqSeq = ++state.analyticsReqSeq;
    state.analyticsError = null;
    if (els.analyticsOverview) {
      clearEl(els.analyticsOverview);
      els.analyticsOverview.appendChild(createLoadingBox("Đang tải tiến độ..."));
    }

    try {
      const data = await fetchJson("/api/analytics");
      if (reqSeq !== state.analyticsReqSeq) return;
      state.analyticsData = data;
      state.analyticsLoaded = true;
      renderAnalyticsView();
      loadCloudSyncConfig();
      loadOtaUpdateStatus();
    } catch (err) {
      if (reqSeq !== state.analyticsReqSeq) return;
      console.error("Failed to load /api/analytics:", err);
      state.analyticsError = err.message || "Không thể tải dữ liệu tiến độ.";
      if (els.analyticsOverview) {
        clearEl(els.analyticsOverview);
        els.analyticsOverview.appendChild(
          createErrorBanner(state.analyticsError, () => loadAnalyticsDashboard())
        );
      }
    }
  }

  function renderAnalyticsView() {
    const data = state.analyticsData;
    if (!data) return;

    if (els.analyticsOverview) {
      clearEl(els.analyticsOverview);
      const ov = data.overview || {};
      const cards = [
        {
          label: "Phiên đã hoàn thành",
          value: String(ov.sessions_completed ?? 0),
          sub: `Tổng ${ov.total_questions_done ?? 0} câu đã làm`,
          badgeClass: "badge-muted",
        },
        {
          label: "Độ chính xác web",
          value:
            Number(ov.total_questions_done ?? 0) > 0
              ? `${Number(ov.overall_accuracy_pct ?? 0).toFixed(1)}%`
              : "—",
          sub:
            Number(ov.total_questions_done ?? 0) > 0
              ? `${ov.total_correct ?? 0}/${ov.total_questions_done ?? 0} câu đúng`
              : "Chưa có bài chấm trên web",
          badgeClass:
            Number(ov.overall_accuracy_pct ?? 0) >= 80 ? "badge-ok" : "badge-warn",
        },
        {
          label: "Tốc độ TB / câu",
          value:
            Number(ov.avg_seconds_per_q ?? 0) > 0
              ? `${Number(ov.avg_seconds_per_q).toFixed(1)}s`
              : "—",
          sub: "Trung bình các câu có bấm giờ",
          badgeClass: "badge-muted",
        },
        {
          label: "Ôn tập SR",
          value: String(ov.due_sr_count ?? 0),
          sub: `Đang theo dõi: ${ov.active_sr_count ?? 0} câu`,
          badgeClass: Number(ov.due_sr_count ?? 0) > 0 ? "badge-warn" : "badge-ok",
        },
      ];
      for (const c of cards) {
        els.analyticsOverview.appendChild(
          el(
            "div",
            { className: "sr-card" },
            el("div", { className: "badge " + c.badgeClass }, c.label),
            el(
              "div",
              {
                className: "sr-stat-value",
                style: { fontSize: "1.6rem", fontWeight: "700", marginTop: "0.4rem" },
              },
              c.value
            ),
            el(
              "div",
              { className: "sr-stat-sub", style: { marginTop: "0.25rem", opacity: "0.8" } },
              c.sub
            )
          )
        );
      }
    }

    if (els.analyticsRecommendations) {
      clearEl(els.analyticsRecommendations);
      const cards = buildRecommendationCards(data.recommendations, "analytics");
      if (cards.length === 0) {
        els.analyticsRecommendations.appendChild(
          el("div", { className: "topic-empty" }, "Chưa có đề xuất nào.")
        );
      } else {
        for (const card of cards) {
          els.analyticsRecommendations.appendChild(card);
        }
      }
    }

    if (els.analyticsPartTable) {
      clearEl(els.analyticsPartTable);
      const rows = Array.isArray(data.by_part) ? data.by_part : [];
      const tbody = el("tbody");
      for (const r of rows) {
        const statusBadge =
          r.status === "khá vững"
            ? "badge-ok"
            : r.status === "cần củng cố gấp"
            ? "badge-danger"
            : "badge-warn";
        const baseAcc =
          r.baseline_accuracy_pct !== null && r.baseline_accuracy_pct !== undefined
            ? `${Number(r.baseline_accuracy_pct).toFixed(1)}%`
            : "—";
        const baseSec =
          r.baseline_sec_per_q !== null && r.baseline_sec_per_q !== undefined
            ? `${Number(r.baseline_sec_per_q).toFixed(0)}s`
            : "—";
        const webAcc =
          r.web_accuracy_pct !== null && r.web_accuracy_pct !== undefined
            ? `${Number(r.web_accuracy_pct).toFixed(1)}% (${r.web_answered} câu)`
            : "—";
        const webSec =
          r.web_avg_sec !== null && r.web_avg_sec !== undefined
            ? `${Number(r.web_avg_sec).toFixed(1)}s`
            : "—";
        tbody.appendChild(
          el(
            "tr",
            null,
            el("td", null, el("strong", null, r.part)),
            el("td", null, `${baseAcc} · ${baseSec}`),
            el("td", null, `${webAcc} · ${webSec}`),
            el("td", null, `${r.ets_target_sec}s/câu`),
            el("td", null, `${Number(r.sr_weight_pct ?? 0).toFixed(1)}%`),
            el("td", null, el("span", { className: `badge ${statusBadge}` }, r.status)),
            el("td", null, el("span", { className: "badge badge-muted" }, r.pace_status))
          )
        );
      }
      els.analyticsPartTable.appendChild(
        el(
          "table",
          { className: "analytics-table" },
          el(
            "thead",
            null,
            el(
              "tr",
              null,
              el("th", null, "Part"),
              el("th", null, "Nền 2026"),
              el("th", null, "Web hiện tại"),
              el("th", null, "Chuẩn ETS"),
              el("th", null, "Trọng số SR"),
              el("th", null, "Đánh giá"),
              el("th", null, "Tốc độ")
            )
          ),
          tbody
        )
      );
    }

    if (els.analyticsWeakTopics) {
      clearEl(els.analyticsWeakTopics);
      const list = Array.isArray(data.weak_topics) ? data.weak_topics : [];
      if (list.length === 0) {
        els.analyticsWeakTopics.appendChild(
          el(
            "div",
            { className: "topic-empty" },
            "Chưa có lỗi ghi nhận trên web — hãy làm một bài luyện nhanh để hệ thống phân tích."
          )
        );
      } else {
        for (const t of list) {
          els.analyticsWeakTopics.appendChild(
            el(
              "div",
              { className: "topic-row" },
              el(
                "div",
                { className: "topic-info" },
                el("span", { className: "topic-name" }, t.topic),
                el("span", { className: "badge badge-muted" }, t.part)
              ),
              el(
                "span",
                { className: "badge badge-danger" },
                `Sai ${t.wrong}/${t.total} (${Number(t.error_rate_pct ?? 0).toFixed(0)}%)`
              )
            )
          );
        }
      }
    }

    if (els.analyticsStrongTopics) {
      clearEl(els.analyticsStrongTopics);
      const list = Array.isArray(data.strong_topics) ? data.strong_topics : [];
      if (list.length === 0) {
        els.analyticsStrongTopics.appendChild(
          el(
            "div",
            { className: "topic-empty" },
            "Hoàn thành tối thiểu 2 câu mỗi chủ điểm với ≥80% đúng để hiện tại đây."
          )
        );
      } else {
        for (const t of list) {
          els.analyticsStrongTopics.appendChild(
            el(
              "div",
              { className: "topic-row" },
              el(
                "div",
                { className: "topic-info" },
                el("span", { className: "topic-name" }, t.topic),
                el("span", { className: "badge badge-muted" }, t.part)
              ),
              el(
                "span",
                { className: "badge badge-ok" },
                `Đúng ${t.correct}/${t.total} (${Number(t.accuracy_pct ?? 0).toFixed(0)}%)`
              )
            )
          );
        }
      }
    }

    if (els.analyticsRecentSessions) {
      clearEl(els.analyticsRecentSessions);
      const sessions = Array.isArray(data.recent_sessions) ? data.recent_sessions : [];
      if (sessions.length === 0) {
        els.analyticsRecentSessions.appendChild(
          el(
            "div",
            { className: "topic-empty" },
            "Chưa có phiên làm bài nào được lưu."
          )
        );
      } else {
        const tbody = el("tbody");
        for (const s of sessions) {
          const sAnswered = Number(s.answered ?? s.total ?? 0);
          const sTotal = Number(s.total ?? sAnswered);
          const pct = Number(s.accuracy_pct ?? 0);
          const partialSub =
            sTotal > sAnswered
              ? el(
                  "span",
                  {
                    className: "session-partial-note",
                    style: { marginLeft: "6px", fontSize: "12px", opacity: "0.75" },
                  },
                  `(${sAnswered}/${sTotal} câu)`
                )
              : null;
          tbody.appendChild(
            el(
              "tr",
              null,
              el("td", null, formatDateShort(s.timestamp)),
              el("td", null, s.title || s.source_id),
              el(
                "td",
                null,
                el(
                  "span",
                  { className: "badge badge-muted" },
                  s.session_type === "quick_drill" ? "Luyện nhanh" : "Bộ đề"
                )
              ),
              el(
                "td",
                null,
                el(
                  "span",
                  { className: `badge ${pct >= 80 ? "badge-ok" : "badge-warn"}` },
                  `${s.correct_count}/${sAnswered} (${pct.toFixed(1)}%)`
                ),
                partialSub
              ),
              el(
                "td",
                null,
                Number(s.avg_seconds ?? 0) > 0
                  ? `${Number(s.avg_seconds).toFixed(1)}s/câu`
                  : "—"
              )
            )
          );
        }
        els.analyticsRecentSessions.appendChild(
          el(
            "table",
            { className: "analytics-table" },
            el(
              "thead",
              null,
              el(
                "tr",
                null,
                el("th", null, "Thời điểm"),
                el("th", null, "Bài làm"),
                el("th", null, "Loại"),
                el("th", null, "Kết quả"),
                el("th", null, "Tốc độ")
              )
            ),
            tbody
          )
        );
      }
    }
  }

  // ---------------------------------------------------------------------------
  // Spaced Repetition Review (Ôn tập SR)
  // ---------------------------------------------------------------------------

  async function loadSrDashboard() {
    const reqSeq = ++state.srReqSeq;
    state.srReviewed.clear();

    if (els.srSummaryCards) {
      clearEl(els.srSummaryCards);
      els.srSummaryCards.appendChild(createLoadingBox("Đang tải tổng quan SR..."));
    }
    if (els.srWeights) {
      clearEl(els.srWeights);
      els.srWeights.appendChild(createLoadingBox("Đang tải trọng số 7 Part..."));
    }
    if (els.srDueList) {
      clearEl(els.srDueList);
      els.srDueList.appendChild(createLoadingBox("Đang tải danh sách câu đến hạn..."));
    }

    const part = els.srPartFilter ? els.srPartFilter.value : "";
    const dueUrl = part
      ? `/api/sr/due?limit=20&part=${encodeURIComponent(part)}`
      : "/api/sr/due?limit=20";

    const [statusOutcome, dueOutcome] = await Promise.allSettled([
      fetchJson("/api/sr/status"),
      fetchJson(dueUrl),
    ]);

    if (reqSeq !== state.srReqSeq) return;

    state.srLoaded = true;

    if (statusOutcome.status === "fulfilled") {
      state.srStatus = statusOutcome.value;
      renderSrSummaryAndWeights();
    } else {
      console.error("Failed to load /api/sr/status:", statusOutcome.reason);
      const errMsg =
        (statusOutcome.reason && statusOutcome.reason.message) ||
        "Không thể tải thống kê SR.";
      if (els.srSummaryCards) {
        clearEl(els.srSummaryCards);
        els.srSummaryCards.appendChild(
          createErrorBanner(errMsg, () => loadSrDashboard())
        );
      }
      if (els.srWeights) clearEl(els.srWeights);
    }

    if (dueOutcome.status === "fulfilled") {
      state.srDue = dueOutcome.value;
      renderSrDueList();
    } else {
      console.error("Failed to load /api/sr/due:", dueOutcome.reason);
      const errMsg =
        (dueOutcome.reason && dueOutcome.reason.message) ||
        "Không thể tải danh sách câu đến hạn.";
      if (els.srDueList) {
        clearEl(els.srDueList);
        els.srDueList.appendChild(
          createErrorBanner(errMsg, () => loadSrDueOnly())
        );
      }
    }

    if (state.activeTab === "sr") {
      renderSidebar();
    }
  }

  async function refreshSrStatusOnly() {
    try {
      const data = await fetchJson("/api/sr/status");
      state.srStatus = data;
      renderSrSummaryAndWeights();
      if (state.activeTab === "sr") {
        renderSidebar();
      }
    } catch (err) {
      console.error("Failed to refresh /api/sr/status:", err);
    }
  }

  async function loadSrDueOnly() {
    const reqSeq = ++state.srReqSeq;
    state.srReviewed.clear();

    if (els.srDueList) {
      clearEl(els.srDueList);
      els.srDueList.appendChild(createLoadingBox("Đang tải câu đến hạn..."));
    }

    const part = els.srPartFilter ? els.srPartFilter.value : "";
    const dueUrl = part
      ? `/api/sr/due?limit=20&part=${encodeURIComponent(part)}`
      : "/api/sr/due?limit=20";

    try {
      const data = await fetchJson(dueUrl);
      if (reqSeq !== state.srReqSeq) return;
      state.srDue = data;
      renderSrDueList();
    } catch (err) {
      if (reqSeq !== state.srReqSeq) return;
      console.error("Failed to load /api/sr/due:", err);
      if (els.srDueList) {
        clearEl(els.srDueList);
        els.srDueList.appendChild(
          createErrorBanner(
            err.message || "Không thể tải danh sách câu đến hạn.",
            () => loadSrDueOnly()
          )
        );
      }
    }
  }

  function renderSrSummaryAndWeights() {
    const status = state.srStatus;
    if (!status) return;

    if (els.srSummaryCards) {
      clearEl(els.srSummaryCards);
      const s = status.summary || {};

      const cardsData = [
        {
          label: "Đến hạn hôm nay",
          value: String(s.due_as_of_date ?? 0),
          sub: s.as_of_date ? `Tính đến ${s.as_of_date}` : "",
          badgeClass: Number(s.due_as_of_date ?? 0) > 0 ? "badge-warn" : "badge-ok",
        },
        {
          label: "Đang theo dõi (Active)",
          value: String(s.active_open ?? 0),
          sub: "Lỗi chưa tốt nghiệp",
          badgeClass: "badge-muted",
        },
        {
          label: "Đã tốt nghiệp",
          value: String(s.graduated ?? 0),
          sub: s.archived ? `Lưu trữ: ${s.archived}` : "Đã nhớ vững",
          badgeClass: "badge-ok",
        },
        {
          label: "Cần câu biến thể",
          value: String(s.needs_sister_question_active_count ?? 0),
          sub: "Sai lặp lại cần câu tương tự",
          badgeClass:
            Number(s.needs_sister_question_active_count ?? 0) > 0
              ? "badge-warn"
              : "badge-muted",
        },
      ];

      for (const c of cardsData) {
        els.srSummaryCards.appendChild(
          el(
            "div",
            { className: "sr-card" },
            el("div", { className: "badge " + c.badgeClass }, c.label),
            el(
              "div",
              {
                className: "sr-stat-value",
                style: { fontSize: "1.6rem", fontWeight: "700", marginTop: "0.4rem" },
              },
              c.value
            ),
            c.sub
              ? el(
                  "div",
                  { className: "sr-stat-sub", style: { marginTop: "0.25rem", opacity: "0.8" } },
                  c.sub
                )
              : null
          )
        );
      }

      if (
        s.priority_tiers_active &&
        typeof s.priority_tiers_active === "object" &&
        Object.keys(s.priority_tiers_active).length > 0
      ) {
        const tierBadges = Object.entries(s.priority_tiers_active).map(
          ([tier, count]) =>
            el(
              "span",
              {
                className: `badge ${
                  String(tier).length >= 2 ? "badge-warn" : "badge-muted"
                }`,
              },
              `${tier}: ${count}`
            )
        );
        els.srSummaryCards.appendChild(
          el(
            "div",
            { className: "sr-card" },
            el("div", { className: "badge badge-muted" }, "Phân bố mức ưu tiên"),
            el(
              "div",
              {
                style: {
                  display: "flex",
                  flexWrap: "wrap",
                  gap: "0.4rem",
                  marginTop: "0.6rem",
                },
              },
              tierBadges
            )
          )
        );
      }
    }

    if (els.srWeights) {
      clearEl(els.srWeights);
      const weights = status.weights || {};
      const parts = Array.isArray(weights.parts) ? weights.parts : [];

      if (weights.weekly_minutes) {
        els.srWeights.appendChild(
          el(
            "div",
            { className: "badge badge-muted", style: { marginBottom: "0.65rem" } },
            `Quỹ thời gian tuần: ${weights.weekly_minutes} phút`
          )
        );
      }

      if (parts.length === 0) {
        els.srWeights.appendChild(
          el("div", { className: "badge badge-muted" }, "Chưa có dữ liệu trọng số 7 Part.")
        );
        return;
      }

      for (const p of parts) {
        const pct = Math.max(0, Math.min(100, Number(p.weight_pct ?? 0)));
        const mins = p.weekly_minutes_rounded ?? 0;

        const row = el(
          "div",
          { className: "weight-row" },
          el("span", { className: "weight-part" }, p.part || ""),
          el(
            "div",
            { className: "weight-bar-bg" },
            el("div", {
              className: "weight-bar-fill",
              style: { width: `${pct.toFixed(1)}%` },
            })
          ),
          el(
            "span",
            { className: "weight-stats" },
            `${pct.toFixed(1)}% · ${mins}p/tuần`
          )
        );
        els.srWeights.appendChild(row);
      }
    }
  }

  function formatSrDeBai(deBaiText) {
    const raw = String(deBaiText || "").trim();
    if (!raw) return el("p", null, "(Không có nội dung đề bài)");

    const parts = raw.split(/\s*\|\|\s*/);
    const wrap = el("div", { className: "question-stem" });
    wrap.appendChild(el("p", null, parts[0]));

    if (parts.length > 1) {
      const optTokens = parts.slice(1).join(" || ").split(/\s*\|\s*/);
      const list = el("div", { className: "option-list" });
      for (const tok of optTokens) {
        const cleaned = tok.trim();
        if (!cleaned) continue;
        list.appendChild(el("div", { className: "option-label" }, cleaned));
      }
      wrap.appendChild(list);
    }
    return wrap;
  }

  function renderSrDueList() {
    if (!els.srDueList) return;
    clearEl(els.srDueList);

    const due = state.srDue;
    if (!due) return;

    const items = Array.isArray(due.items) ? due.items : [];
    const totalDue = Number(due.total_due ?? items.length);

    els.srDueList.appendChild(
      el(
        "div",
        { className: "sidebar-group-title" },
        `Hàng đợi đến hạn${due.date ? ` (${due.date})` : ""}: hiển thị ${items.length}/${totalDue} câu`
      )
    );

    if (items.length === 0) {
      els.srDueList.appendChild(
        el(
          "div",
          { className: "sr-card is-correct" },
          el("strong", null, "Tuyệt vời! "),
          "Hiện không có câu nào đến hạn ôn tập cho bộ lọc này."
        )
      );
      return;
    }

    for (const item of items) {
      els.srDueList.appendChild(buildSrDueCard(item));
    }
  }

  function buildSrDueCard(item) {
    const tierStr = String(item.priority_tier || "");
    const tierBadgeClass =
      tierStr.length >= 2 ? "badge badge-warn" : "badge badge-muted";

    const headerBadges = [
      item.part ? el("span", { className: "badge badge-muted" }, item.part) : null,
      tierStr ? el("span", { className: tierBadgeClass }, tierStr) : null,
      el(
        "span",
        { className: "badge badge-warn" },
        `Sai ${item.mistake_count ?? 1} lần`
      ),
      item.needs_sister_question
        ? el("span", { className: "badge badge-warn" }, "Cần câu biến thể")
        : null,
      item.next_review_date
        ? el(
            "span",
            { className: "badge badge-muted" },
            `Hạn: ${item.next_review_date}`
          )
        : null,
    ];

    const answerBox = el(
      "div",
      { className: "sr-answer-box", hidden: true },
      el(
        "div",
        null,
        el("strong", null, "Đáp án đúng: "),
        el("span", { className: "badge badge-ok" }, item.dap_an_dung || "—")
      ),
      el(
        "div",
        { style: { marginTop: "0.35rem" } },
        el("strong", null, "Lần trước bạn chọn: "),
        el("span", null, item.toi_chon || "—")
      ),
      el(
        "div",
        { style: { marginTop: "0.35rem" } },
        el("strong", null, "Nguyên nhân sai: "),
        el("span", null, item.nguyen_nhan_sai || "Chưa ghi chú")
      )
    );

    const statusLine = el("span", {
      className: "sr-log-status",
      "aria-live": "polite",
    });

    const btnReveal = el(
      "button",
      {
        type: "button",
        className: "btn btn-secondary",
        onClick: () => {
          const willShow = answerBox.hidden;
          setVisible(answerBox, willShow);
          btnReveal.textContent = willShow ? "Ẩn đáp án" : "Hiện đáp án";
        },
      },
      "Hiện đáp án"
    );

    const btnCorrect = el(
      "button",
      {
        type: "button",
        className: "btn btn-success",
      },
      "Nhớ rồi (Đúng)"
    );

    const btnWrong = el(
      "button",
      {
        type: "button",
        className: "btn btn-danger",
      },
      "Vẫn sai (Ôn lại)"
    );

    const card = el(
      "article",
      { className: "sr-card", dataset: { itemId: item.id } },
      el(
        "div",
        { className: "question-header" },
        el("strong", null, item.id || "Câu SR"),
        el(
          "div",
          {
            className: "question-badges",
            style: { display: "flex", flexWrap: "wrap", alignItems: "center", gap: "6px" },
          },
          headerBadges
        )
      ),
      item.dang_cau
        ? el(
            "div",
            { style: { marginBottom: "0.5rem" } },
            el("span", { className: "badge badge-muted" }, item.dang_cau)
          )
        : null,
      formatSrDeBai(item.de_bai),
      answerBox,
      el(
        "div",
        {
          style: {
            display: "flex",
            flexWrap: "wrap",
            gap: "0.5rem",
            alignItems: "center",
            marginTop: "0.75rem",
          },
        },
        btnReveal,
        btnCorrect,
        btnWrong,
        statusLine
      )
    );

    const handleReview = async (outcome) => {
      btnCorrect.disabled = true;
      btnWrong.disabled = true;
      statusLine.textContent = "Đang cập nhật...";

      try {
        await fetchJson("/api/sr/log", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            items: [
              {
                id: item.id,
                result: outcome,
                part: item.part || "",
                chosen:
                  outcome === "correct"
                    ? item.dap_an_dung || ""
                    : item.toi_chon || "",
                answer: item.dap_an_dung || "",
                dang_cau: item.dang_cau || "",
                de_bai: item.de_bai || "",
                cause:
                  outcome === "correct"
                    ? ""
                    : item.nguyen_nhan_sai || "ôn lại vẫn sai",
                sister: false,
              },
            ],
          }),
        });

        state.srReviewed.set(item.id, outcome);
        setVisible(answerBox, true);
        btnReveal.textContent = "Ẩn đáp án";
        card.classList.remove("is-correct", "is-wrong");
        card.classList.add(outcome === "correct" ? "is-correct" : "is-wrong");
        statusLine.textContent =
          outcome === "correct"
            ? "✓ Đã ghi nhận: Nhớ rồi!"
            : "✗ Đã ghi nhận: Đưa lại vào lịch ôn tập.";

        refreshSrStatusOnly();
        window.dispatchEvent(
          new CustomEvent("toeic:progressMutated", {
            detail: { action: "sr_review", itemId: item.id, outcome },
          })
        );
      } catch (err) {
        console.error(`Failed to log SR review for ${item.id}:`, err);
        btnCorrect.disabled = false;
        btnWrong.disabled = false;
        statusLine.textContent = `Lỗi cập nhật: ${err.message || "không xác định"}`;
      }
    };

    btnCorrect.addEventListener("click", () => handleReview("correct"));
    btnWrong.addEventListener("click", () => handleReview("wrong"));

    return card;
  }

  // ---------------------------------------------------------------------------
  // Reference Docs & Cheat Sheet (Tài liệu & Sổ tay)
  // ---------------------------------------------------------------------------

  async function loadDocsList(autoSelect) {
    state.docsError = null;
    if (state.activeTab === "docs") {
      renderSidebar();
    }

    try {
      const data = await fetchJson("/api/docs");
      const docs = Array.isArray(data && data.docs) ? data.docs : [];
      state.docs = docs;
      state.docsLoaded = true;
      renderSidebar();

      if (docs.length === 0) {
        if (els.docTitle) els.docTitle.textContent = "Tài liệu & Sổ tay";
        clearEl(els.docToc);
        clearEl(els.docContent);
        els.docContent.appendChild(
          el("p", null, "Chưa có tài liệu nào trong thư mục học tập.")
        );
        return;
      }

      if (autoSelect && !state.currentDocId) {
        const preferred =
          docs.find((d) => d.id === "study_plan") ||
          docs.find(
            (d) =>
              String(d.id || "").toLowerCase().includes("study_plan") ||
              String(d.filename || "").toLowerCase().includes("study_plan")
          ) ||
          docs[0];
        if (preferred) {
          await selectDoc(preferred.id);
        }
      }
    } catch (err) {
      console.error("Failed to load /api/docs:", err);
      state.docsError = err.message || "Không thể tải danh sách tài liệu.";
      state.docsLoaded = true;
      renderSidebar();
      if (els.docContent) {
        clearEl(els.docContent);
        els.docContent.appendChild(
          createErrorBanner(state.docsError, () => loadDocsList(true))
        );
      }
    }
  }

  function findHeadingInContainer(container, headingId) {
    if (!container || !headingId) return null;
    if (window.CSS && typeof window.CSS.escape === "function") {
      const found = container.querySelector(`#${window.CSS.escape(headingId)}`);
      if (found) return found;
    }
    const candidates = container.querySelectorAll("[id]");
    for (const node of candidates) {
      if (node.id === headingId) return node;
    }
    return null;
  }

  function findHeadingInDoc(headingId) {
    return findHeadingInContainer(els.docContent, headingId);
  }

  async function selectDoc(docId) {
    if (!docId) return;
    const reqSeq = ++state.docReqSeq;
    state.currentDocId = docId;
    renderSidebar();

    if (!state.docCache.has(docId)) {
      if (els.docTitle) els.docTitle.textContent = "Đang tải tài liệu...";
      clearEl(els.docToc);
      clearEl(els.docContent);
      els.docContent.appendChild(createLoadingBox("Đang tải nội dung tài liệu..."));
    }

    try {
      let doc = state.docCache.get(docId);
      if (!doc) {
        doc = await fetchJson(`/api/docs/${encodeURIComponent(docId)}`);
        state.docCache.set(docId, doc);
      }

      if (reqSeq !== state.docReqSeq) return;

      if (els.docTitle) {
        els.docTitle.textContent = doc.title || doc.filename || doc.id;
      }

      if (els.docToc) {
        clearEl(els.docToc);
        const toc = Array.isArray(doc.toc) ? doc.toc : [];
        if (toc.length > 0) {
          setVisible(els.docToc, true);
          for (const entry of toc) {
            const level = Number(entry.level) || 2;
            const link = el(
              "a",
              {
                href: `#${encodeURIComponent(entry.id || "")}`,
                dataset: { level: String(level) },
                onClick: (evt) => {
                  evt.preventDefault();
                  const target = findHeadingInDoc(entry.id);
                  if (target) {
                    target.scrollIntoView({ behavior: "smooth", block: "start" });
                  }
                },
              },
              entry.text || entry.id || ""
            );
            els.docToc.appendChild(link);
          }
        } else {
          setVisible(els.docToc, false);
        }
      }

      if (els.docContent) {
        mountTrustedHtml(els.docContent, doc.html || "");
      }
    } catch (err) {
      if (reqSeq !== state.docReqSeq) return;
      console.error(`Failed to load doc ${docId}:`, err);
      if (els.docContent) {
        clearEl(els.docContent);
        els.docContent.appendChild(
          createErrorBanner(
            `Không thể tải tài liệu "${docId}": ${err.message || "lỗi không xác định"}`,
            () => selectDoc(docId)
          )
        );
      }
    }
  }

  // ---------------------------------------------------------------------------
  // ---------------------------------------------------------------------------
  // Reference Source Materials (Nguồn đề)
  // ---------------------------------------------------------------------------

  async function loadSourcesList() {
    const reqSeq = ++state.sourcesListReqSeq;
    state.sourcesError = null;
    state.sourcesLoaded = false;
    state.sourcesLoading = true;
    renderSourcesList();

    try {
      const data = await fetchJson("/api/sources");
      if (reqSeq !== state.sourcesListReqSeq) return;
      const sources = Array.isArray(data && data.sources) ? data.sources : [];
      state.sources = sources;
      state.sourcesLoaded = true;
      state.sourcesLoading = false;
      renderSourcesList();
    } catch (err) {
      if (reqSeq !== state.sourcesListReqSeq) return;
      console.error("Failed to load /api/sources:", err);
      state.sourcesError =
        err.message || "Không thể tải danh sách tài liệu nguồn.";
      state.sourcesLoaded = true;
      state.sourcesLoading = false;
      renderSourcesList();
    }
  }

  function syncActiveSourceCards() {
    if (!els.sourcesList) return;
    const cards = els.sourcesList.querySelectorAll(".source-card[data-source-id]");
    for (const card of cards) {
      const isActive = card.dataset.sourceId === state.currentSourceId;
      card.classList.toggle("active", isActive);
      const viewBtn = card.querySelector("button[aria-pressed]");
      if (viewBtn) {
        viewBtn.setAttribute("aria-pressed", String(isActive));
      }
    }
  }

  function formatSourceFullTitle(item) {
    const titleText =
      (item && (item.title || item.filename || item.id)) || "Tài liệu";
    const groupName = (item && item.group && String(item.group).trim()) || "";
    if ((item && item.primary) || !groupName || titleText.length > 20) {
      return titleText;
    }
    return `${groupName} · ${titleText}`;
  }

  function renderSourcesList() {
    if (!els.sourcesList) return;
    clearEl(els.sourcesList);

    if (!state.sourcesLoaded && !state.sourcesError) {
      els.sourcesList.appendChild(
        createLoadingBox("Đang tải danh sách tài liệu nguồn...")
      );
      return;
    }

    if (state.sourcesError) {
      els.sourcesList.appendChild(
        createErrorBanner(state.sourcesError, () => loadSourcesList())
      );
      return;
    }

    if (state.sources.length === 0) {
      els.sourcesList.appendChild(
        el(
          "div",
          { className: "catalog-empty" },
          el("strong", null, "Chưa có tài liệu nguồn nào."),
          el(
            "span",
            null,
            "Hãy thêm file PDF hoặc Markdown vào thư mục nguồn của ứng dụng rồi tải lại."
          )
        )
      );
      return;
    }

    const grouped = new Map();
    for (const item of state.sources) {
      const groupName =
        (item && item.group && String(item.group).trim()) || "Tài liệu khác";
      if (!grouped.has(groupName)) grouped.set(groupName, []);
      grouped.get(groupName).push(item);
    }

    for (const [groupName, items] of grouped.entries()) {
      const grid = el("div", { className: "source-grid" });

      for (const item of items) {
        const itemId = item.id || item.filename || item.url || "";
        const kind =
          item.kind === "md" ||
          String(item.filename || item.url || "").toLowerCase().endsWith(".md")
            ? "md"
            : "pdf";
        const titleText = item.title || item.filename || itemId || "Tài liệu";
        const isActive = itemId === state.currentSourceId;
        const sizeStr = formatBytes(item.size_bytes);
        const isAnswerKey =
          kind === "md" &&
          (/answer/i.test(String(item.filename || item.id || "")) ||
            /đáp án/i.test(String(item.title || item.group || "")));

        const fullTitle = formatSourceFullTitle(item);
        const viewLabel =
          kind === "pdf"
            ? item.primary
              ? "Xem trong ứng dụng"
              : "Xem PDF"
            : isAnswerKey
            ? "Xem đáp án"
            : "Xem Markdown";
        const viewAriaLabel = `${viewLabel}: ${fullTitle}`;
        const downloadLabel = kind === "pdf" ? "Tải PDF" : "Tải Markdown";
        const downloadAriaLabel = `${downloadLabel}: ${fullTitle}`;

        const cardClasses = ["source-card"];
        if (item.primary) cardClasses.push("source-card-primary");
        if (isActive) cardClasses.push("active");

        const headerRow = el(
          "div",
          {
            className: "source-card-head",
            style: {
              display: "flex",
              alignItems: "flex-start",
              justifyContent: "space-between",
              gap: "8px",
            },
          },
          el("h4", null, titleText),
          sizeStr
            ? el(
                "span",
                {
                  className: "badge badge-muted source-size-badge",
                  style: { flexShrink: "0" },
                },
                sizeStr
              )
            : null
        );

        const actions = [
          el(
            "button",
            {
              type: "button",
              className: `btn ${item.primary ? "btn-primary" : "btn-secondary"} btn-sm`,
              "aria-label": viewAriaLabel,
              "aria-pressed": String(isActive),
              onClick: () => selectSourceItem(item),
            },
            viewLabel
          ),
        ];

        if (isSafeUrl(item.url)) {
          actions.push(
            el(
              "a",
              {
                className: "btn btn-secondary btn-sm",
                href: item.url,
                download: true,
                "aria-label": downloadAriaLabel,
              },
              downloadLabel
            )
          );
        }

        const card = el(
          "article",
          {
            className: cardClasses.join(" "),
            dataset: { sourceId: itemId },
          },
          el("div", null, headerRow, item.description ? el("p", null, item.description) : null),
          el("div", { className: "source-card-actions" }, actions)
        );

        grid.appendChild(card);
      }

      els.sourcesList.appendChild(
        el(
          "div",
          { className: "source-group" },
          el("h3", { className: "source-group-title" }, groupName),
          grid
        )
      );
    }
  }

  function showSourcesInlineError(message) {
    if (!els.sourcesList) return;
    const prev = els.sourcesList.querySelector(".source-inline-error");
    if (prev) prev.remove();
    const banner = createErrorBanner(message);
    banner.classList.add("source-inline-error");
    els.sourcesList.prepend(banner);
  }

  async function selectSourceItem(item) {
    if (!item) return;

    const itemId = item.id || item.filename || item.url || "";
    const kind =
      item.kind === "md" ||
      String(item.filename || item.url || "").toLowerCase().endsWith(".md")
        ? "md"
        : "pdf";
    const displayTitle =
      item.viewer_title || formatSourceFullTitle(item) || "Tài liệu nguồn TOEIC";

    if (kind === "pdf") {
      if (!isSafeUrl(item.url)) {
        ++state.sourceReqSeq;
        showSourcesInlineError("Đường dẫn tài liệu PDF không hợp lệ.");
        return;
      }

      if (els.sourcesList) {
        const prevErr = els.sourcesList.querySelector(".source-inline-error");
        if (prevErr) prevErr.remove();
      }
      state.currentSourceId = itemId;
      syncActiveSourceCards();

      ++state.sourceReqSeq;
      setVisible(els.sourceMdWrap, false);
      setVisible(els.sourceFrameWrap, true);

      if (els.sourceFrameTitle) {
        els.sourceFrameTitle.textContent = displayTitle;
      }
      if (els.sourceOpenNew) {
        els.sourceOpenNew.href = item.url;
      }
      if (els.sourceFrame) {
        els.sourceFrame.title = displayTitle;
        if (els.sourceFrame.dataset.loadedUrl !== item.url) {
          els.sourceFrame.src = item.url;
          els.sourceFrame.dataset.loadedUrl = item.url;
        }
      }
      if (els.sourceFrameWrap) {
        els.sourceFrameWrap.scrollIntoView({ behavior: "smooth", block: "nearest" });
      }
      return;
    }

    const apiUrl =
      item.preview_api_url ||
      (item.filename ? `/api/sources/${encodeURIComponent(item.filename)}` : "");
    if (!isSafeUrl(apiUrl)) {
      ++state.sourceReqSeq;
      showSourcesInlineError("Đường dẫn xem trước Markdown không hợp lệ.");
      return;
    }

    if (els.sourcesList) {
      const prevErr = els.sourcesList.querySelector(".source-inline-error");
      if (prevErr) prevErr.remove();
    }
    state.currentSourceId = itemId;
    syncActiveSourceCards();

    const reqSeq = ++state.sourceReqSeq;
    setVisible(els.sourceFrameWrap, false);
    setVisible(els.sourceMdWrap, true);

    if (els.sourceMdTitle) {
      els.sourceMdTitle.textContent = displayTitle;
    }
    const safeRawUrl = isSafeUrl(item.url) ? item.url : "#";
    if (els.sourceMdRaw) {
      els.sourceMdRaw.href = safeRawUrl;
    }
    if (els.sourceMdDownload) {
      els.sourceMdDownload.href = safeRawUrl;
    }

    if (!state.sourceMdCache.has(apiUrl)) {
      if (els.sourceMdToc) {
        clearEl(els.sourceMdToc);
        setVisible(els.sourceMdToc, false);
      }
      if (els.sourceMdContent) {
        clearEl(els.sourceMdContent);
        els.sourceMdContent.appendChild(
          createLoadingBox("Đang tải nội dung Markdown...")
        );
      }
    }

    if (els.sourceMdWrap) {
      els.sourceMdWrap.scrollIntoView({ behavior: "smooth", block: "nearest" });
    }

    try {
      let doc = state.sourceMdCache.get(apiUrl);
      if (!doc) {
        doc = await fetchJson(apiUrl);
        state.sourceMdCache.set(apiUrl, doc);
      }

      if (reqSeq !== state.sourceReqSeq) return;

      if (els.sourceMdTitle) {
        els.sourceMdTitle.textContent = doc.title || displayTitle;
      }

      if (els.sourceMdToc) {
        clearEl(els.sourceMdToc);
        const toc = Array.isArray(doc.toc) ? doc.toc : [];
        if (toc.length > 0) {
          setVisible(els.sourceMdToc, true);
          for (const entry of toc) {
            const level = Number(entry.level) || 2;
            const link = el(
              "a",
              {
                href: `#${encodeURIComponent(entry.id || "")}`,
                dataset: { level: String(level) },
                onClick: (evt) => {
                  evt.preventDefault();
                  const target = findHeadingInContainer(
                    els.sourceMdContent,
                    entry.id
                  );
                  if (target && els.sourceMdContent) {
                    const containerRect = els.sourceMdContent.getBoundingClientRect();
                    const targetRect = target.getBoundingClientRect();
                    const nextTop = Math.max(
                      0,
                      targetRect.top - containerRect.top + els.sourceMdContent.scrollTop - 14
                    );
                    els.sourceMdContent.scrollTo({ top: nextTop, behavior: "smooth" });
                  } else if (target) {
                    target.scrollIntoView({ behavior: "smooth", block: "start" });
                  }
                },
              },
              entry.text || entry.id || ""
            );
            els.sourceMdToc.appendChild(link);
          }
        } else {
          setVisible(els.sourceMdToc, false);
        }
      }

      if (els.sourceMdContent) {
        mountTrustedHtml(els.sourceMdContent, doc.html || "");
        els.sourceMdContent.scrollTop = 0;
      }
    } catch (err) {
      if (reqSeq !== state.sourceReqSeq) return;
      console.error(`Failed to load markdown source ${apiUrl}:`, err);
      if (els.sourceMdToc) {
        clearEl(els.sourceMdToc);
        setVisible(els.sourceMdToc, false);
      }
      if (els.sourceMdContent) {
        clearEl(els.sourceMdContent);
        els.sourceMdContent.appendChild(
          createErrorBanner(
            `Không thể tải tài liệu "${displayTitle}": ${
              err.message || "lỗi không xác định"
            }`,
            () => selectSourceItem(item)
          )
        );
      }
    }
  }

  // ---------------------------------------------------------------------------
  // Event Binding & App Bootstrap
  // ---------------------------------------------------------------------------

  function bindEvents() {
    if (els.btnTheme) {
      els.btnTheme.addEventListener("click", toggleTheme);
    }
    if (els.btnToggleSidebar) {
      els.btnToggleSidebar.addEventListener("click", () => toggleSidebar());
    }
    if (els.btnCloseSidebar) {
      els.btnCloseSidebar.addEventListener("click", () => toggleSidebar(false));
    }
    if (els.sidebarBackdrop) {
      els.sidebarBackdrop.addEventListener("click", () => toggleSidebar(false));
    }
    document.addEventListener("keydown", (evt) => {
      if (
        evt.key === "Escape" &&
        els.sidebar &&
        !els.sidebar.hidden &&
        !els.sidebar.classList.contains("collapsed")
      ) {
        toggleSidebar(false);
      }
    });
    if (els.sidebarSearch) {
      els.sidebarSearch.addEventListener("input", (evt) => {
        state.searchQuery = evt.target.value || "";
        renderSidebar();
      });
    }
    if (els.packCatalogSearch) {
      els.packCatalogSearch.addEventListener("input", (evt) => {
        state.catalogSearch = evt.target.value || "";
        renderPackCatalog();
      });
    }
    if (els.packCategoryFilters) {
      els.packCategoryFilters.addEventListener("click", (evt) => {
        const button = evt.target.closest("button[data-category]");
        if (!button) return;
        state.catalogCategory = button.dataset.category || "all";
        renderPackCatalog();
      });
    }

    if (els.tabPacks) {
      els.tabPacks.addEventListener("click", () => switchTab("packs"));
    }
    if (els.tabDone) {
      els.tabDone.addEventListener("click", () => switchTab("done"));
    }
    if (els.tabVocab) {
      els.tabVocab.addEventListener("click", () => switchTab("vocab"));
    }
    if (els.tabAnalytics) {
      els.tabAnalytics.addEventListener("click", () => switchTab("analytics"));
    }
    if (els.tabSr) {
      els.tabSr.addEventListener("click", () => switchTab("sr"));
    }
    if (els.tabDocs) {
      els.tabDocs.addEventListener("click", () => switchTab("docs"));
    }
    if (els.tabSources) {
      els.tabSources.addEventListener("click", () => switchTab("sources"));
    }
    if (els.btnHomeOpenDone) {
      els.btnHomeOpenDone.addEventListener("click", () => {
        switchTab("done");
        closeSidebarOnMobile();
      });
    }
    if (els.btnDoneRefresh) {
      els.btnDoneRefresh.addEventListener("click", () => loadDoneQuestions());
    }
    if (els.donePartFilter) {
      els.donePartFilter.addEventListener("change", () => {
        state.donePart = els.donePartFilter.value || "";
        state.doneTopicKey = "";
        loadDoneQuestions();
      });
    }
    if (els.doneTopicFilter) {
      els.doneTopicFilter.addEventListener("change", () => {
        state.doneTopicKey = els.doneTopicFilter.value || "";
        loadDoneQuestions();
      });
    }
    if (els.doneSortSelect) {
      els.doneSortSelect.addEventListener("change", () => {
        state.doneSort = els.doneSortSelect.value || "recent";
        loadDoneQuestions();
      });
    }
    if (els.doneSearchInput) {
      els.doneSearchInput.addEventListener("input", () => {
        state.doneSearch = els.doneSearchInput.value || "";
        if (state.doneSearchTimerId !== null) {
          window.clearTimeout(state.doneSearchTimerId);
        }
        state.doneSearchTimerId = window.setTimeout(() => {
          state.doneSearchTimerId = null;
          loadDoneQuestions();
        }, 220);
      });
    }
    if (els.chkDoneSelectAll) {
      els.chkDoneSelectAll.addEventListener("change", () => {
        const items =
          state.doneData && Array.isArray(state.doneData.items) ? state.doneData.items : [];
        const checked = els.chkDoneSelectAll.checked;
        for (const it of items) {
          if (!it || it.available_in_bank === false) continue;
          if (checked) {
            state.doneSelectedQids.add(it.qid);
          } else {
            state.doneSelectedQids.delete(it.qid);
          }
        }
        renderDoneQuestionsView();
      });
    }
    if (els.btnDoneRetryWrong) {
      els.btnDoneRetryWrong.addEventListener("click", () => {
        startDoneDrill({
          status: "wrong",
          part: state.donePart || null,
          topic_key: state.doneTopicKey || null,
          count: getSelectedDoneRetryCount(),
          order: "wrong_first",
        });
      });
    }
    if (els.btnDoneRetryFiltered) {
      els.btnDoneRetryFiltered.addEventListener("click", () => {
        const items =
          state.doneData && Array.isArray(state.doneData.items) ? state.doneData.items : [];
        const limit = getSelectedDoneRetryCount();
        // If user typed a search query, pass the matched visible QIDs directly; otherwise use filter fields
        if (state.doneSearch && state.doneSearch.trim()) {
          const matchedQids = items
            .filter((it) => it && it.available_in_bank !== false)
            .slice(0, limit)
            .map((it) => it.qid);
          if (matchedQids.length === 0) {
            if (els.doneRetryStatus) {
              els.doneRetryStatus.textContent = "Không có câu khả dụng nào khớp từ khóa hiện tại.";
            }
            return;
          }
          startDoneDrill({ qids: matchedQids });
          return;
        }
        startDoneDrill({
          status: state.doneStatus || "all",
          part: state.donePart || null,
          topic_key: state.doneTopicKey || null,
          count: limit,
          order:
            state.doneSort === "oldest"
              ? "oldest"
              : state.doneSort === "recent"
              ? "recent"
              : "wrong_first",
        });
      });
    }
    if (els.btnDoneRetrySelected) {
      els.btnDoneRetrySelected.addEventListener("click", () => {
        const qids = Array.from(state.doneSelectedQids).slice(0, 100);
        if (qids.length === 0) return;
        startDoneDrill({ qids });
      });
    }
    if (els.btnDoneClearSelection) {
      els.btnDoneClearSelection.addEventListener("click", () => {
        state.doneSelectedQids.clear();
        renderDoneQuestionsView();
      });
    }
    if (els.btnEmptyOpenAnalytics) {
      els.btnEmptyOpenAnalytics.addEventListener("click", () => {
        switchTab("analytics");
        closeSidebarOnMobile();
      });
    }
    if (els.btnHomeQuickDrill) {
      els.btnHomeQuickDrill.addEventListener("click", () => {
        startQuickDrill(10, "balanced", "home");
      });
    }
    if (els.btnHomeStartPartDrill) {
      els.btnHomeStartPartDrill.addEventListener("click", () => {
        startQuickDrill(
          {
            mode: "part",
            part: state.qdPart,
            count: state.qdPartCount,
            unit: state.qdPartUnit,
            passageType: state.qdPassageType,
            avoidRepeat: true,
          },
          null,
          "home"
        );
      });
    }
    if (els.qdTabByPart) {
      els.qdTabByPart.addEventListener("click", () => setAnalyticsLauncherTab("part"));
    }
    if (els.qdTabByTime) {
      els.qdTabByTime.addEventListener("click", () => setAnalyticsLauncherTab("time"));
    }
    if (els.btnAnalyticsStartPartDrill) {
      els.btnAnalyticsStartPartDrill.addEventListener("click", () => {
        startQuickDrill(
          {
            mode: "part",
            part: state.qdPart,
            count: state.qdPartCount,
            unit: state.qdPartUnit,
            passageType: state.qdPassageType,
            avoidRepeat: true,
          },
          null,
          "analytics"
        );
      });
    }
    if (els.btnBackPackCatalog) {
      els.btnBackPackCatalog.addEventListener("click", returnToPackCatalog);
    }
    if (els.btnAnalyticsRefresh) {
      els.btnAnalyticsRefresh.addEventListener("click", () => loadAnalyticsDashboard());
    }
    if (els.qdDurationGroup) {
      els.qdDurationGroup.addEventListener("click", (evt) => {
        const btn = evt.target.closest("button[data-duration]");
        if (!btn) return;
        const dur = Number(btn.dataset.duration);
        if (![5, 10, 15].includes(dur)) return;
        state.qdDurationMinutes = dur;
        for (const b of els.qdDurationGroup.querySelectorAll("button[data-duration]")) {
          const isActive = Number(b.dataset.duration) === dur;
          b.classList.toggle("active", isActive);
          b.setAttribute("aria-pressed", String(isActive));
        }
      });
    }
    if (els.qdModeSelect) {
      els.qdModeSelect.addEventListener("change", () => {
        state.qdMode = els.qdModeSelect.value || "balanced";
      });
    }
    if (els.btnStartQuickDrill) {
      els.btnStartQuickDrill.addEventListener("click", () => {
        startQuickDrill(state.qdDurationMinutes, state.qdMode, "analytics");
      });
    }

    if (els.btnTimerToggle) {
      els.btnTimerToggle.addEventListener("click", toggleTimer);
    }
    if (els.btnTimerReset) {
      els.btnTimerReset.addEventListener("click", resetTimer);
    }
    if (els.btnSubmitQuiz) {
      els.btnSubmitQuiz.addEventListener("click", () => {
        if (isCurrentScopeGraded()) {
          returnToPackCatalog();
          return;
        }
        submitQuiz();
      });
    }
    if (els.btnResetQuiz) {
      els.btnResetQuiz.addEventListener("click", resetQuiz);
    }
    if (els.btnLogSr) {
      els.btnLogSr.addEventListener("click", logGradedToSr);
    }

    // Bind static fallback filter buttons present in initial HTML
    if (els.resultFilters) {
      els.resultFilters.addEventListener("click", (evt) => {
        const btn = evt.target.closest(".filter-btn");
        if (!btn || !btn.dataset.filter) return;
        applyResultFilter(btn.dataset.filter);
      });
    }

    if (els.srPartFilter) {
      els.srPartFilter.addEventListener("change", () => {
        if (state.activeTab === "sr") renderSidebar();
        loadSrDueOnly();
      });
    }
    if (els.btnSrRefresh) {
      els.btnSrRefresh.addEventListener("click", () => loadSrDashboard());
    }

    const setBackupStatus = (msg, kind) => {
      if (!els.backupStatus) return;
      els.backupStatus.textContent = msg || "";
      els.backupStatus.classList.toggle("is-error", kind === "error");
      els.backupStatus.classList.toggle("is-ok", kind === "ok");
    };

    const renderBackupPreview = (preview, filename) => {
      if (!els.backupPreviewBox) return;
      clearEl(els.backupPreviewBox);
      if (!preview) {
        setVisible(els.backupPreviewBox, false);
        return;
      }
      const inc = preview.incoming || {};
      const res = preview.resulting || {};
      els.backupPreviewBox.appendChild(
        el(
          "div",
          null,
          el("strong", null, `Xem trước file: ${filename || "backup.json"}`),
          preview.exported_at
            ? el("span", { className: "badge badge-muted", style: { marginLeft: "8px" } }, `Xuất lúc ${formatDateShort(preview.exported_at)}`)
            : null
        )
      );
      els.backupPreviewBox.appendChild(
        el(
          "div",
          { className: "backup-preview-grid" },
          el("span", { className: "badge badge-primary" }, `Trong file: ${inc.sessions ?? 0} phiên · ${inc.completed_packs ?? 0} đề xong · ${inc.sr_items ?? 0} lỗi SR · ${inc.vocab_words ?? 0} từ vựng`),
          el("span", { className: "badge badge-ok" }, `Sau khi gộp: ${res.sessions ?? 0} phiên · ${res.completed_packs ?? 0} đề xong · ${res.sr_items ?? 0} lỗi SR · ${res.vocab_words ?? 0} từ vựng`)
        )
      );
      els.backupPreviewBox.appendChild(
        el(
          "div",
          { className: "backup-preview-actions" },
          el(
            "button",
            {
              type: "button",
              className: "btn btn-primary btn-sm",
              disabled: state.backupInFlight,
              onClick: () => applyPendingBackup("merge"),
            },
            "Gộp vào dữ liệu hiện tại (Khuyên dùng)"
          ),
          el(
            "button",
            {
              type: "button",
              className: "btn btn-secondary btn-sm",
              disabled: state.backupInFlight,
              onClick: () => applyPendingBackup("replace"),
            },
            "Ghi đè toàn bộ bằng bản sao lưu"
          ),
          el(
            "button",
            {
              type: "button",
              className: "btn btn-secondary btn-sm",
              onClick: () => {
                state.pendingBackupBundle = null;
                renderBackupPreview(null);
                setBackupStatus("", "");
              },
            },
            "Hủy"
          )
        )
      );
      setVisible(els.backupPreviewBox, true);
    };

    const applyPendingBackup = async (modeVal) => {
      if (!state.pendingBackupBundle || state.backupInFlight) return;
      state.backupInFlight = true;
      setBackupStatus("Đang khôi phục dữ liệu...", "");
      try {
        const res = await fetchJson("/api/backup/import", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            backup: state.pendingBackupBundle,
            mode: modeVal,
            dry_run: false,
          }),
        });
        state.pendingBackupBundle = null;
        renderBackupPreview(null);
        const r = res.resulting || {};
        setBackupStatus(
          `Khôi phục thành công (${modeVal === "replace" ? "Ghi đè" : "Gộp"}): ${r.sessions ?? 0} phiên · ${r.completed_packs ?? 0} đề xong · ${r.sr_items ?? 0} lỗi SR · ${r.vocab_words ?? 0} từ vựng.`,
          "ok"
        );
        state.analyticsLoaded = false;
        state.srLoaded = false;
        loadPacksList();
        loadAnalyticsDashboard();
        if (window.TOEICVocab && typeof window.TOEICVocab.refreshOverview === "function") {
          window.TOEICVocab.refreshOverview(true);
        }
      } catch (err) {
        setBackupStatus(`Không thể khôi phục: ${err.message || "lỗi không xác định"}`, "error");
      } finally {
        state.backupInFlight = false;
      }
    };

    if (els.btnBackupExport) {
      els.btnBackupExport.addEventListener("click", async () => {
        setBackupStatus("Đang tạo và xuất file sao lưu JSON...", "");
        try {
          if (
            typeof window !== "undefined" &&
            window.TOEICBridge &&
            typeof window.TOEICBridge.exportUrlAsFile === "function"
          ) {
            const res = await window.TOEICBridge.exportUrlAsFile(
              "/api/backup/export",
              "toeic-study-backup.json",
              "application/json"
            );
            if (res && res.native) {
              setBackupStatus(
                `Đã xuất file ${res.filename}. Hãy lưu hoặc gửi sang máy khác rồi bấm 'Chọn file khôi phục'.`,
                "ok"
              );
              return;
            }
          } else {
            const link = document.createElement("a");
            link.href = "/api/backup/export";
            link.download = "";
            document.body.appendChild(link);
            link.click();
            link.remove();
          }
          setBackupStatus(
            "Đã bắt đầu tải file sao lưu JSON. Mang file này sang điện thoại hoặc máy tính khác rồi bấm 'Chọn file khôi phục'.",
            "ok"
          );
        } catch (err) {
          setBackupStatus(
            `Không thể xuất file sao lưu: ${err && err.message ? err.message : "lỗi không xác định"}`,
            "error"
          );
        }
      });
    }

    if (els.btnBackupChoose && els.inputBackupFile) {
      els.btnBackupChoose.addEventListener("click", () => {
        els.inputBackupFile.value = "";
        els.inputBackupFile.click();
      });
      els.inputBackupFile.addEventListener("change", async () => {
        const file = els.inputBackupFile.files && els.inputBackupFile.files[0];
        if (!file) return;
        setBackupStatus(`Đang kiểm tra file ${file.name}...`, "");
        try {
          const text = await file.text();
          const parsed = JSON.parse(text);
          const preview = await fetchJson("/api/backup/import", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ backup: parsed, mode: "merge", dry_run: true }),
          });
          state.pendingBackupBundle = parsed;
          renderBackupPreview(preview, file.name);
          setBackupStatus("File hợp lệ. Chọn 'Gộp' hoặc 'Ghi đè' bên trên để áp dụng.", "ok");
        } catch (err) {
          state.pendingBackupBundle = null;
          renderBackupPreview(null);
          setBackupStatus(`File sao lưu không hợp lệ: ${err.message || "lỗi đọc JSON"}`, "error");
        }
      });
    }

    const showSyncToast = (msg, kind = "ok") => {
      if (!els.appSyncToast || !msg) return;
      els.appSyncToast.textContent = msg;
      els.appSyncToast.className = `app-sync-toast ${
        kind === "error" ? "is-error" : kind === "info" ? "is-info" : "is-ok"
      }`;
      setVisible(els.appSyncToast, true);
      if (state.syncToastTimerId !== null) {
        window.clearTimeout(state.syncToastTimerId);
      }
      state.syncToastTimerId = window.setTimeout(() => {
        state.syncToastTimerId = null;
        if (els.appSyncToast) setVisible(els.appSyncToast, false);
      }, 3600);
    };

    const setSyncStatus = (msg, kind) => {
      if (!els.syncStatus) return;
      els.syncStatus.textContent = msg || "";
      els.syncStatus.classList.toggle("is-error", kind === "error");
      els.syncStatus.classList.toggle("is-ok", kind === "ok");
    };

    const isAutoSyncEnabled = () => storageGet(AUTO_SYNC_STORAGE_KEY) !== "0";

    const renderCloudSyncState = (cfg) => {
      state.syncConfig = cfg || null;
      const configured = Boolean(cfg && cfg.configured);
      const hasError = Boolean(configured && cfg.last_sync_status === "error" && cfg.last_error);
      if (els.btnTopbarSync) {
        els.btnTopbarSync.disabled = state.syncInFlight;
        els.btnTopbarSync.classList.toggle("is-connected", configured && !hasError);
        els.btnTopbarSync.classList.toggle("is-error", hasError && !state.syncInFlight);
        els.btnTopbarSync.classList.toggle("is-syncing", state.syncInFlight);
        els.btnTopbarSync.title = configured
          ? hasError
            ? `Đồng bộ lỗi: ${cfg.last_error} (bấm để thử lại)`
            : `Bấm để đồng bộ ngay (${cfg.device_name || "Thiết bị này"}${
                cfg.last_sync_at ? ` · lần cuối ${formatDateShort(cfg.last_sync_at)}` : ""
              })`
          : "Bấm để kết nối & đồng bộ dữ liệu giữa Linux, Windows và Android";
      }
      if (els.topbarSyncLabel) {
        els.topbarSyncLabel.textContent = state.syncInFlight
          ? "Đang đồng bộ..."
          : hasError
          ? "⚠ Đồng bộ lỗi"
          : "🔄 Đồng bộ";
      }
      if (els.chkSyncAuto) {
        els.chkSyncAuto.checked = isAutoSyncEnabled();
      }
      if (els.syncBadge) {
        if (!configured) {
          els.syncBadge.textContent = "Chưa kết nối";
          els.syncBadge.className = "badge badge-muted";
        } else if (hasError) {
          els.syncBadge.textContent = "Lỗi đồng bộ";
          els.syncBadge.className = "badge badge-warn";
        } else {
          els.syncBadge.textContent = "Đã kết nối";
          els.syncBadge.className = "badge badge-ok";
        }
      }
      if (hasError && els.syncStatus && !els.syncStatus.textContent) {
        setSyncStatus(`Lỗi đồng bộ gần nhất: ${cfg.last_error}`, "error");
      }
      if (els.btnSyncNow) {
        els.btnSyncNow.disabled = !configured || state.syncInFlight;
        els.btnSyncNow.textContent = state.syncInFlight ? "Đang đồng bộ..." : "🔄 Đồng bộ ngay";
      }
      if (els.btnSyncDisconnect) {
        els.btnSyncDisconnect.disabled = !configured || state.syncInFlight;
      }
      if (els.syncMetaLine) {
        if (!configured) {
          els.syncMetaLine.textContent =
            "3 máy chạy độc lập offline — có mạng chỉ cần bấm 1 nút để tự gộp 2 chiều lịch sử, lỗi SR & từ vựng.";
        } else {
          const parts = [];
          if (cfg.device_name) parts.push(`Thiết bị: ${cfg.device_name}`);
          if (cfg.token_masked) parts.push(`Token: ${cfg.token_masked}`);
          if (cfg.last_sync_at) parts.push(`Lần cuối: ${formatDateShort(cfg.last_sync_at)}`);
          else parts.push("Chưa đồng bộ lần nào");
          if (cfg.last_sync_summary) {
            const s = cfg.last_sync_summary;
            parts.push(`${s.sessions ?? 0} phiên · ${s.sr_items ?? 0} lỗi SR · ${s.vocab_words ?? 0} từ`);
          }
          els.syncMetaLine.textContent = parts.join(" · ");
        }
      }
      if (els.inputSyncDevice && cfg && typeof cfg.device_name === "string" && !els.inputSyncDevice.matches(":focus")) {
        els.inputSyncDevice.value = cfg.device_name;
      }
      if (els.inputSyncGistId && cfg && typeof cfg.gist_id === "string" && !els.inputSyncGistId.matches(":focus")) {
        els.inputSyncGistId.value = cfg.gist_id;
      }
    };

    const FOREGROUND_SYNC_COOLDOWN_MS = 30 * 1000;

    const runCloudSyncNow = async ({ silent = false } = {}) => {
      if (state.syncInFlight) return null;
      state.syncInFlight = true;
      state.lastSyncAttemptAtMs = Date.now();
      renderCloudSyncState(state.syncConfig);
      if (!silent) {
        setSyncStatus("Đang kết nối GitHub Gist riêng tư và gộp tiến độ 2 chiều...", "");
      }
      try {
        const res = await fetchJson("/api/sync/now", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({}),
        });
        state.lastSyncCompletedAtMs = Date.now();
        renderCloudSyncState(res.config);
        const s = res.summary || {};
        const hasRemoteChanges = Boolean(res.local_changed);
        const actionLabel =
          res.action === "created"
            ? "Đã tạo kho đồng bộ riêng tư & tải tiến độ lên"
            : res.action === "up_to_date"
            ? hasRemoteChanges
              ? "Đã kéo tiến độ mới nhất từ máy khác"
              : "Dữ liệu 3 thiết bị đã khớp mới nhất"
            : "Đã đồng bộ & gộp 2 chiều thành công";
        const detailLine = `${actionLabel}: ${s.sessions ?? 0} phiên · ${s.completed_packs ?? 0} đề xong · ${s.sr_items ?? 0} lỗi SR · ${s.vocab_words ?? 0} từ vựng.`;
        setSyncStatus(detailLine, "ok");
        if (!silent) {
          showSyncToast(`✓ ${actionLabel} (${s.sessions ?? 0} phiên · ${s.sr_items ?? 0} lỗi SR · ${s.vocab_words ?? 0} từ)`, "ok");
        } else if (hasRemoteChanges) {
          showSyncToast(`☁ Đã tự cập nhật dữ liệu mới (${s.sessions ?? 0} phiên · ${s.vocab_words ?? 0} từ)`, "ok");
        } else if (res.action === "merged") {
          showSyncToast(`☁ Đã tự đồng bộ lên Cloud (${s.sessions ?? 0} phiên · ${s.vocab_words ?? 0} từ)`, "ok");
        }

        const shouldRefreshViews = !silent || hasRemoteChanges;
        if (shouldRefreshViews) {
          state.analyticsLoaded = false;
          state.srLoaded = false;
          state.doneLoaded = false;
          loadPacksList();
          loadQuickDrillCatalog();
          if (state.activeTab === "done") {
            loadDoneQuestions();
          } else if (state.activeTab === "analytics") {
            loadAnalyticsDashboard();
          } else if (state.activeTab === "sr") {
            loadSrDashboard();
          }
          if (window.TOEICVocab && typeof window.TOEICVocab.refreshOverview === "function") {
            window.TOEICVocab.refreshOverview(true);
          }
        }
        return res;
      } catch (err) {
        if (!silent) {
          const msg = err && err.message ? err.message : "lỗi mạng";
          setSyncStatus(`Đồng bộ chưa thành công: ${msg}`, "error");
          showSyncToast(`✕ Đồng bộ lỗi: ${msg}`, "error");
        }
        loadCloudSyncConfig();
        return null;
      } finally {
        state.syncInFlight = false;
        renderCloudSyncState(state.syncConfig);
        if (state.autoSyncPendingWhileInFlight) {
          state.autoSyncPendingWhileInFlight = false;
          scheduleSilentAutoSync(800);
        }
      }
    };

    const scheduleSilentAutoSync = (delayMs = 1500) => {
      if (!isAutoSyncEnabled()) return;
      if (!(state.syncConfig && state.syncConfig.configured)) return;
      if (state.autoSyncTimerId !== null) {
        window.clearTimeout(state.autoSyncTimerId);
      }
      state.autoSyncTimerId = window.setTimeout(() => {
        state.autoSyncTimerId = null;
        if (!isAutoSyncEnabled() || !(state.syncConfig && state.syncConfig.configured)) {
          return;
        }
        if (state.syncInFlight) {
          state.autoSyncPendingWhileInFlight = true;
          return;
        }
        runCloudSyncNow({ silent: true });
      }, delayMs);
    };

    const scheduleForegroundAutoSync = (delayMs = 1000) => {
      if (!isAutoSyncEnabled()) return;
      if (!(state.syncConfig && state.syncConfig.configured)) return;
      if (state.syncInFlight) return;
      const nowMs = Date.now();
      const lastMarkMs = Math.max(state.lastSyncCompletedAtMs, state.lastSyncAttemptAtMs);
      if (lastMarkMs > 0 && nowMs - lastMarkMs < FOREGROUND_SYNC_COOLDOWN_MS) {
        return;
      }
      scheduleSilentAutoSync(delayMs);
    };

    const triggerTopbarSync = async () => {
      if (state.syncInFlight) return;
      if (!state.syncConfig) {
        await loadCloudSyncConfig();
      }
      if (!(state.syncConfig && state.syncConfig.configured)) {
        switchTab("analytics");
        closeSidebarOnMobile();
        if (els.syncConfigPanel) setVisible(els.syncConfigPanel, true);
        if (els.analyticsBackupCard) {
          els.analyticsBackupCard.scrollIntoView({ behavior: "smooth", block: "center" });
        }
        if (els.inputSyncToken) {
          window.setTimeout(() => els.inputSyncToken && els.inputSyncToken.focus(), 200);
        }
        showSyncToast("Dán GitHub Token 1 lần duy nhất rồi bấm 'Lưu & Đồng bộ ngay'", "info");
        return;
      }
      await runCloudSyncNow({ silent: false });
    };

    window._toeicRenderCloudSyncState = renderCloudSyncState;
    window._toeicRunCloudSyncNow = runCloudSyncNow;
    window._toeicTriggerTopbarSync = triggerTopbarSync;
    window._toeicScheduleSilentAutoSync = scheduleSilentAutoSync;
    window._toeicIsAutoSyncEnabled = isAutoSyncEnabled;

    if (els.btnTopbarSync) {
      els.btnTopbarSync.addEventListener("click", () => {
        triggerTopbarSync();
      });
    }

    if (els.chkSyncAuto) {
      els.chkSyncAuto.checked = isAutoSyncEnabled();
      els.chkSyncAuto.addEventListener("change", () => {
        storageSet(AUTO_SYNC_STORAGE_KEY, els.chkSyncAuto.checked ? "1" : "0");
        showSyncToast(
          els.chkSyncAuto.checked
            ? "Đã bật tự động đồng bộ ngầm khi có mạng"
            : "Đã tắt tự động đồng bộ ngầm (chỉ đồng bộ khi bấm nút)",
          "info"
        );
      });
    }

    if (els.btnSyncToggleConfig && els.syncConfigPanel) {
      els.btnSyncToggleConfig.addEventListener("click", () => {
        const nextOpen = els.syncConfigPanel.hidden;
        setVisible(els.syncConfigPanel, nextOpen);
        if (nextOpen) {
          loadCloudSyncConfig();
        }
      });
    }

    if (els.btnSyncSave) {
      els.btnSyncSave.addEventListener("click", async () => {
        if (state.syncInFlight) return;
        const tokenVal = els.inputSyncToken ? els.inputSyncToken.value.trim() : "";
        const devVal = els.inputSyncDevice ? els.inputSyncDevice.value.trim() : "";
        const gidVal = els.inputSyncGistId ? els.inputSyncGistId.value.trim() : "";

        if (!tokenVal && !(state.syncConfig && state.syncConfig.configured)) {
          setSyncStatus("Vui lòng dán GitHub Personal Access Token (quyền gist).", "error");
          return;
        }

        state.syncInFlight = true;
        renderCloudSyncState(state.syncConfig);
        setSyncStatus("Đang lưu cấu hình đồng bộ...", "");
        let savedOk = false;
        try {
          const payload = { device_name: devVal, gist_id: gidVal };
          if (tokenVal) payload.token = tokenVal;
          const updated = await fetchJson("/api/sync/config", {
            method: "PUT",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(payload),
          });
          if (els.inputSyncToken) els.inputSyncToken.value = "";
          renderCloudSyncState(updated);
          if (els.syncConfigPanel && updated.configured) {
            setVisible(els.syncConfigPanel, false);
          }
          savedOk = Boolean(updated && updated.configured);
          if (!savedOk) {
            setSyncStatus("Đã lưu cấu hình đồng bộ.", "ok");
          }
        } catch (err) {
          setSyncStatus(`Không thể lưu cấu hình: ${err.message || "lỗi không xác định"}`, "error");
        } finally {
          state.syncInFlight = false;
          renderCloudSyncState(state.syncConfig);
        }
        if (savedOk) {
          await runCloudSyncNow({ silent: false });
        }
      });
    }

    if (els.btnSyncDisconnect) {
      els.btnSyncDisconnect.addEventListener("click", async () => {
        if (state.syncInFlight) return;
        state.syncInFlight = true;
        renderCloudSyncState(state.syncConfig);
        setSyncStatus("Đang xóa token đồng bộ cục bộ...", "");
        try {
          const cleared = await fetchJson("/api/sync/config", { method: "DELETE" });
          if (els.inputSyncToken) els.inputSyncToken.value = "";
          if (els.inputSyncGistId) els.inputSyncGistId.value = "";
          renderCloudSyncState(cleared);
          setSyncStatus("Đã ngắt kết nối đồng bộ Cloud trên thiết bị này (dữ liệu học vẫn được giữ nguyên).", "ok");
        } catch (err) {
          setSyncStatus(`Không thể ngắt kết nối: ${err.message || "lỗi không xác định"}`, "error");
        } finally {
          state.syncInFlight = false;
          renderCloudSyncState(state.syncConfig);
        }
      });
    }

    if (els.btnSyncNow) {
      els.btnSyncNow.addEventListener("click", () => {
        runCloudSyncNow({ silent: false });
      });
    }

    window.addEventListener("toeic:quizGraded", () => scheduleSilentAutoSync(2000));
    window.addEventListener("toeic:vocabSubmitted", () => scheduleSilentAutoSync(2000));
    window.addEventListener("toeic:vocabMutated", () => scheduleSilentAutoSync(2000));
    window.addEventListener("toeic:progressMutated", () => scheduleSilentAutoSync(2000));
    document.addEventListener("visibilitychange", () => {
      if (document.visibilityState === "visible") {
        scheduleForegroundAutoSync(1000);
      }
    });
    window.addEventListener("focus", () => {
      if (document.visibilityState !== "hidden") {
        scheduleForegroundAutoSync(1000);
      }
    });
    window.addEventListener("online", () => {
      scheduleSilentAutoSync(1500);
    });

    const setOtaStatus = (msg, kind) => {
      if (!els.otaStatus) return;
      els.otaStatus.textContent = msg || "";
      els.otaStatus.classList.toggle("is-error", kind === "error");
      els.otaStatus.classList.toggle("is-ok", kind === "ok");
    };

    const hasNativeAndroidRestart = () =>
      Boolean(
        typeof window !== "undefined" &&
          window.AndroidBridge &&
          typeof window.AndroidBridge.restartApp === "function"
      );

    const renderOtaState = (st) => {
      state.otaStatusData = st || null;
      const supported = Boolean(st && st.supported);
      const hasOverride = Boolean(st && st.has_override);
      const pendingRestart = Boolean(st && st.pending_restart);
      const restartSupported = Boolean((st && st.restart_supported) || hasNativeAndroidRestart());
      const isFullMode = Boolean(st && st.mode === "full");
      if (els.otaBadge) {
        if (!supported) {
          els.otaBadge.textContent = "Chế độ mã nguồn";
          els.otaBadge.className = "badge badge-muted";
        } else if (pendingRestart) {
          els.otaBadge.textContent = `Chờ khởi động lại ${st.applied_short_sha || ""}`.trim();
          els.otaBadge.className = "badge badge-warn";
        } else if (hasOverride) {
          els.otaBadge.textContent = `Đã cập nhật ${st.applied_short_sha || ""}`.trim();
          els.otaBadge.className = "badge badge-ok";
        } else {
          els.otaBadge.textContent = "Bản gốc";
          els.otaBadge.className = "badge badge-muted";
        }
      }
      if (els.otaMetaLine && st) {
        if (!supported) {
          els.otaMetaLine.textContent = `Đang chạy trực tiếp từ thư mục mã nguồn Linux (${st.repo}). Trên Windows/Android, nút này sẽ tự tải mã Python, giao diện & bộ đề mới từ GitHub.`;
        } else if (pendingRestart) {
          const hint = restartSupported
            ? "Bấm 'Khởi động lại để áp dụng' để nạp bản mới."
            : "Hãy đóng hoàn toàn và mở lại app để kích hoạt toàn bộ tính năng mới.";
          els.otaMetaLine.textContent = `Đã tải sẵn bản ${st.applied_short_sha || ""} (${st.repo}@${st.branch}) · ${hint}`;
        } else if (hasOverride) {
          const parts = [`Nguồn: ${st.repo}@${st.branch}`];
          if (isFullMode && st.runtime_active) parts.push("Full-OTA đang chạy");
          if (st.updated_at) parts.push(`Cập nhật: ${formatDateShort(st.updated_at)}`);
          if (st.commit_message) parts.push(st.commit_message);
          els.otaMetaLine.textContent = parts.join(" · ");
        } else {
          els.otaMetaLine.textContent = `Nguồn: ${st.repo}@${st.branch} · Bấm 'Kiểm tra cập nhật' hoặc 'Cập nhật ngay' để nhận mã Python, giao diện & bộ đề mới mà không cần cài lại app.`;
        }
      }
      if (st && st.last_boot_error && els.otaStatus && !els.otaStatus.textContent) {
        setOtaStatus(
          `Bản OTA trước gặp lỗi khi khởi động nên app đã tự quay về bản gốc an toàn (${st.last_boot_error}).`,
          "error"
        );
      }
      if (els.btnOtaCheck) els.btnOtaCheck.disabled = state.otaInFlight;
      if (els.btnOtaApply) els.btnOtaApply.disabled = !supported || state.otaInFlight;
      if (els.btnOtaRestart) {
        setVisible(els.btnOtaRestart, supported && pendingRestart && restartSupported);
        els.btnOtaRestart.disabled = state.otaInFlight;
      }
      if (els.btnOtaRollback) {
        setVisible(els.btnOtaRollback, supported && (hasOverride || Boolean(st && st.runtime_active)));
        els.btnOtaRollback.disabled = state.otaInFlight;
      }
    };

    window._toeicRenderOtaState = renderOtaState;

    const formatOtaChangeBreakdown = (res) => {
      const pyCount = Array.isArray(res.changed_python_files) ? res.changed_python_files.length : 0;
      const uiCount = Array.isArray(res.changed_ui_files) ? res.changed_ui_files.length : 0;
      const contentCount = Array.isArray(res.changed_content_files) ? res.changed_content_files.length : 0;
      const removedCount = Array.isArray(res.removed_files) ? res.removed_files.length : 0;
      const parts = [];
      if (pyCount > 0) parts.push(`${pyCount} Python`);
      if (uiCount > 0) parts.push(`${uiCount} giao diện`);
      if (contentCount > 0) parts.push(`${contentCount} bộ đề/tài liệu`);
      if (removedCount > 0) parts.push(`-${removedCount} tệp cũ`);
      return parts.join(", ");
    };

    if (els.btnOtaCheck) {
      els.btnOtaCheck.addEventListener("click", async () => {
        if (state.otaInFlight) return;
        state.otaInFlight = true;
        renderOtaState(state.otaStatusData);
        setOtaStatus("Đang kiểm tra bản mới nhất trên GitHub...", "");
        try {
          const res = await fetchJson("/api/update/check", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({}),
          });
          renderOtaState(res.status);
          if (res.up_to_date) {
            const note = res.native_changed
              ? " (Lưu ý: có thay đổi ở vỏ native Android/Windows — tải bản cài mới từ GitHub Actions nếu cần)."
              : "";
            setOtaStatus(`Đang ở phiên bản mới nhất (${res.latest_short_sha}).${note}`, "ok");
          } else {
            const breakdown =
              formatOtaChangeBreakdown(res) ||
              (Array.isArray(res.changed_ui_files) ? res.changed_ui_files.join(", ") : "");
            const restartNote = res.requires_restart ? " (Cần mở lại app sau khi tải)." : "";
            const nativeNote = res.native_changed ? " Có thêm thay đổi ở vỏ native." : "";
            setOtaStatus(
              `Có bản mới ${res.latest_short_sha} (${res.latest_message || "cập nhật mới"}) · Đổi: ${breakdown}.${restartNote}${nativeNote}`,
              "ok"
            );
          }
        } catch (err) {
          setOtaStatus(`Không thể kiểm tra cập nhật: ${err.message || "lỗi mạng"}`, "error");
        } finally {
          state.otaInFlight = false;
          renderOtaState(state.otaStatusData);
        }
      });
    }

    if (els.btnOtaApply) {
      els.btnOtaApply.addEventListener("click", async () => {
        if (state.otaInFlight) return;
        state.otaInFlight = true;
        if (els.btnOtaApply) els.btnOtaApply.textContent = "Đang tải...";
        renderOtaState(state.otaStatusData);
        setOtaStatus("Đang tải tăng dần, kiểm tra SHA-1 & cú pháp Python...", "");
        try {
          const res = await fetchJson("/api/update/apply", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({}),
          });
          renderOtaState(res.status);
          const dlNote =
            typeof res.downloaded_count === "number"
              ? ` (tải ${res.downloaded_count} tệp, giữ lại ${res.reused_count || 0} tệp không đổi)`
              : "";
          if (res.requires_restart) {
            const canRestart = Boolean((res.status && res.status.restart_supported) || hasNativeAndroidRestart());
            const actionHint = canRestart
              ? " Bấm 'Khởi động lại để áp dụng' ngay bên trên để kích hoạt."
              : " Hãy đóng hoàn toàn và mở lại ứng dụng để kích hoạt toàn bộ tính năng mới.";
            setOtaStatus(
              `Đã cập nhật bản ${res.applied_short_sha}${dlNote}!${actionHint}`,
              "ok"
            );
          } else {
            setOtaStatus(
              `Cập nhật thành công bản ${res.applied_short_sha}${dlNote}! Đang tải lại giao diện...`,
              "ok"
            );
            window.setTimeout(() => window.location.reload(), 650);
          }
        } catch (err) {
          setOtaStatus(`Cập nhật chưa thành công: ${err.message || "lỗi mạng"}`, "error");
        } finally {
          state.otaInFlight = false;
          if (els.btnOtaApply) els.btnOtaApply.textContent = "⬇ Cập nhật ngay";
          renderOtaState(state.otaStatusData);
        }
      });
    }

    if (els.btnOtaRestart) {
      els.btnOtaRestart.addEventListener("click", async () => {
        if (state.otaInFlight) return;
        state.otaInFlight = true;
        renderOtaState(state.otaStatusData);
        setOtaStatus("Đang khởi động lại ứng dụng để kích hoạt phiên bản mới...", "ok");
        try {
          if (hasNativeAndroidRestart()) {
            window.AndroidBridge.restartApp();
            return;
          }
          await fetchJson("/api/update/restart", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({}),
          });
        } catch (err) {
          state.otaInFlight = false;
          setOtaStatus(`Không thể tự khởi động lại: ${err.message || "hãy tắt mở lại app"}`, "error");
          renderOtaState(state.otaStatusData);
        }
      });
    }

    if (els.btnOtaRollback) {
      els.btnOtaRollback.addEventListener("click", async () => {
        if (state.otaInFlight) return;
        state.otaInFlight = true;
        renderOtaState(state.otaStatusData);
        setOtaStatus("Đang khôi phục bản gốc đóng sẵn trong app...", "");
        try {
          const res = await fetchJson("/api/update/rollback", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({}),
          });
          renderOtaState(res.status);
          if (res.requires_restart) {
            const canRestart = Boolean((res.status && res.status.restart_supported) || hasNativeAndroidRestart());
            const hint = canRestart
              ? " Bấm 'Khởi động lại để áp dụng' để trở về bản mặc định."
              : " Hãy đóng hoàn toàn và mở lại ứng dụng để quay về bản mặc định.";
            setOtaStatus(`Đã xóa gói OTA!${hint}`, "ok");
          } else {
            setOtaStatus("Đã khôi phục bản mặc định! Đang tải lại giao diện...", "ok");
            window.setTimeout(() => window.location.reload(), 600);
          }
        } catch (err) {
          setOtaStatus(`Không thể khôi phục: ${err.message || "lỗi không xác định"}`, "error");
        } finally {
          state.otaInFlight = false;
          renderOtaState(state.otaStatusData);
        }
      });
    }

    window.addEventListener("resize", syncStickyTopOffset, { passive: true });

    window.addEventListener("beforeunload", () => {
      stopInlineAudio();
      if (state.currentPackId) {
        saveCurrentDraft();
      }
    });
  }

  async function loadCloudSyncConfig() {
    try {
      const cfg = await fetchJson("/api/sync/config");
      if (typeof window._toeicRenderCloudSyncState === "function") {
        window._toeicRenderCloudSyncState(cfg);
      }
      return cfg;
    } catch {
      return null;
    }
  }

  async function loadOtaUpdateStatus() {
    try {
      const st = await fetchJson("/api/update/status");
      if (typeof window._toeicRenderOtaState === "function") {
        window._toeicRenderOtaState(st);
      }
    } catch {
      // Ignore transient load error
    }
  }

  function handleBack() {
    if (
      typeof window !== "undefined" &&
      window.TOEICVocab &&
      typeof window.TOEICVocab.handleBack === "function" &&
      window.TOEICVocab.handleBack()
    ) {
      return true;
    }
    if (els.sidebar && !els.sidebar.classList.contains("collapsed")) {
      closeSidebarOnMobile();
      return true;
    }
    if (state.activeTab === "packs" && state.currentPackId) {
      returnToPackCatalog();
      return true;
    }
    if (state.activeTab !== "packs") {
      switchTab("packs");
      return true;
    }
    return false;
  }

  function init() {
    window.TOEICApp = {
      switchTab,
      handleBack,
      syncNow: () => {
        if (typeof window._toeicTriggerTopbarSync === "function") {
          return window._toeicTriggerTopbarSync();
        }
        return Promise.resolve();
      },
    };
    initTheme();
    bindEvents();
    closeSidebarOnMobile();
    renderTimer();
    setAnalyticsLauncherTab("part");
    renderPerPartLaunchers();
    switchTab("packs");
    loadPacksList();
    loadQuickDrillCatalog();
    loadCloudSyncConfig().then((cfg) => {
      if (
        cfg &&
        cfg.configured &&
        typeof window._toeicIsAutoSyncEnabled === "function" &&
        window._toeicIsAutoSyncEnabled() &&
        typeof window._toeicScheduleSilentAutoSync === "function"
      ) {
        window._toeicScheduleSilentAutoSync(1200);
      }
    });
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", init);
  } else {
    init();
  }
})();
