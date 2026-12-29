/* ============================================================================
 * ОТДЕЛЬНАЯ СТРАНИЦА АДМИН-ПАНЕЛИ И АНАЛИТИКИ (/admin)
 * Полный паритет с мини-админкой + аналитика, пагинация и security_events.
 * Безопасный рендер (DOM API / textContent / SVG NS), 7 тем, i18n (en/ru/ka).
 * ============================================================================ */
(function () {
  "use strict";

  const VALID_THEMES = new Set(["cream", "light", "dark", "midnight", "emerald", "nordic", "amethyst"]);
  const VALID_SECTIONS = new Set(["overview", "monitoring", "feedback", "users", "promos", "logs"]);
  const PAGE_SIZE = 25;
  const LIVE_POLL_MS = 5000;
  const MONITORING_POLL_MS = 4000;
  const SVG_NS = "http://www.w3.org/2000/svg";

  const MODEL_USAGE_ORDER = [
    ["ilkor-1.5-flash-lite", "1.5 Flash-Lite"],
    ["ilkor-flash", "1.5 Flash"],
    ["ilkor-pro", "1.0 Pro"],
    ["ilkor-flash-lite", "1.0 Flash-Lite"],
    ["ilkor-vision", "Ilkor Vision"],
  ];

  const state = {
    currentUser: null,
    section: "overview",
    days: 14,
    logsTab: "audit",
    usersOffset: 0,
    usersTotal: 0,
    fbOffset: 0,
    fbTotal: 0,
    auditOffset: 0,
    auditTotal: 0,
    secOffset: 0,
    secTotal: 0,
    overviewData: null,
    analyticsData: null,
    promosData: [],
    liveTimer: null,
    monitoringTimer: null,
    editingUser: null,
  };

  function tr(key, vars) {
    if (typeof window.t === "function") return window.t(key, vars);
    return key;
  }

  function currentLang() {
    if (typeof window.getLang === "function") {
      return window.getLang();
    }
    const docLang = document.documentElement ? document.documentElement.lang : "";
    return docLang === "ru" || docLang === "ka" ? docLang : "en";
  }

  function $(id) {
    return document.getElementById(id);
  }

  function clearNode(node) {
    if (!node) return;
    while (node.firstChild) {
      node.removeChild(node.firstChild);
    }
  }

  function showToast(message, isError = false) {
    const container = $("ap-toast-container");
    if (!container) return;
    const item = document.createElement("div");
    item.className = isError ? "admin-toast is-error" : "admin-toast";
    item.textContent = String(message || "");
    container.appendChild(item);
    window.setTimeout(() => {
      if (item.parentNode) item.parentNode.removeChild(item);
    }, 3600);
  }

  function formatDateTime(isoStr) {
    if (!isoStr) return "—";
    try {
      const d = new Date(isoStr);
      if (Number.isNaN(d.getTime())) return String(isoStr).slice(0, 16);
      const pad = (n) => String(n).padStart(2, "0");
      return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())} ${pad(d.getHours())}:${pad(d.getMinutes())}`;
    } catch {
      return String(isoStr).slice(0, 16);
    }
  }

  function toDatetimeLocalValue(isoStr) {
    if (!isoStr) return "";
    const d = new Date(isoStr);
    if (Number.isNaN(d.getTime())) return "";
    const pad = (n) => String(n).padStart(2, "0");
    return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`;
  }

  function fromDatetimeLocalValue(localVal) {
    if (!localVal || !localVal.trim()) return null;
    const d = new Date(localVal);
    if (Number.isNaN(d.getTime())) return null;
    return d.toISOString();
  }

  function formatSubscriptionLabel(userObj) {
    if (!userObj || userObj.plan !== "pro") return "Free";
    if (!userObj.subscription_expires_at) return tr("sub.pro_forever");
    return tr("sub.pro_until", { date: formatDateTime(userObj.subscription_expires_at) });
  }

  async function copyToClipboard(text) {
    try {
      if (navigator.clipboard && typeof navigator.clipboard.writeText === "function") {
        await navigator.clipboard.writeText(String(text || ""));
        return true;
      }
    } catch {
      // Fallback below
    }
    try {
      const ta = document.createElement("textarea");
      ta.value = String(text || "");
      ta.style.position = "fixed";
      ta.style.opacity = "0";
      document.body.appendChild(ta);
      ta.select();
      const ok = document.execCommand("copy");
      document.body.removeChild(ta);
      return Boolean(ok);
    } catch {
      return false;
    }
  }

  function createThumbSvg(direction) {
    const svg = document.createElementNS(SVG_NS, "svg");
    svg.setAttribute("viewBox", "0 0 24 24");
    svg.setAttribute("fill", "none");
    svg.setAttribute("stroke", "currentColor");
    svg.setAttribute("stroke-width", "2");
    svg.setAttribute("stroke-linecap", "round");
    svg.setAttribute("stroke-linejoin", "round");
    svg.setAttribute("aria-hidden", "true");
    svg.setAttribute("class", `admin-thumb-icon ${direction === "up" ? "is-up" : "is-down"}`);

    const path = document.createElementNS(SVG_NS, "path");
    if (direction === "up") {
      path.setAttribute(
        "d",
        "M7 10v12M15 5.88 14 10h5.83a2 2 0 0 1 1.92 2.56l-2.33 8A2 2 0 0 1 17.5 22H4a2 2 0 0 1-2-2v-8a2 2 0 0 1 2-2h2.76a2 2 0 0 0 1.79-1.11L12 2a3.13 3.13 0 0 1 3 3.88Z"
      );
    } else {
      path.setAttribute(
        "d",
        "M17 14V2M9 18.12 10 14H4.17a2 2 0 0 1-1.92-2.56l2.33-8A2 2 0 0 1 6.5 2H20a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2h-2.76a2 2 0 0 0-1.79 1.11L12 22a3.13 3.13 0 0 1-3-3.88Z"
      );
    }
    svg.appendChild(path);
    return svg;
  }

  function formatBytes(bytes) {
    const num = Number(bytes || 0);
    if (!Number.isFinite(num) || num <= 0) return "0 B";
    const units = ["B", "KB", "MB", "GB", "TB"];
    let val = num;
    let idx = 0;
    while (val >= 1024 && idx < units.length - 1) {
      val /= 1024;
      idx += 1;
    }
    return `${val >= 100 || idx === 0 ? val.toFixed(0) : val.toFixed(1)} ${units[idx]}`;
  }

  function formatDurationSeconds(sec) {
    if (sec === null || sec === undefined) return "—";
    const total = Math.max(0, Math.floor(Number(sec) || 0));
    const days = Math.floor(total / 86400);
    const hours = Math.floor((total % 86400) / 3600);
    const mins = Math.floor((total % 3600) / 60);
    const secs = total % 60;
    if (days > 0) return `${days}d ${hours}h ${mins}m`;
    if (hours > 0) return `${hours}h ${mins}m`;
    if (mins > 0) return `${mins}m ${secs}s`;
    return `${secs}s`;
  }

  function debounce(fn, delayMs) {
    let timer = null;
    return function debounced(...args) {
      if (timer) window.clearTimeout(timer);
      timer = window.setTimeout(() => fn.apply(this, args), delayMs);
    };
  }

  function resolveApiErrorMessage(errorCode, fallbackMessage = "") {
    const cleanCode = String(errorCode || "").trim();
    const dictMap = typeof window !== "undefined" ? window.TRANSLATIONS : null;
    if (cleanCode && dictMap) {
      const lang = currentLang();
      for (const prefix of ["api.errors.", "auth.errors."]) {
        const key = `${prefix}${cleanCode}`;
        if (
          (dictMap[lang] && Object.prototype.hasOwnProperty.call(dictMap[lang], key)) ||
          (dictMap.en && Object.prototype.hasOwnProperty.call(dictMap.en, key))
        ) {
          return tr(key);
        }
      }
    }
    return String(fallbackMessage || "").trim();
  }

  async function apiJson(url, options = {}) {
    const opts = {
      credentials: "same-origin",
      headers: {
        ...(options.body ? { "Content-Type": "application/json" } : {}),
        ...(options.headers || {}),
      },
      ...options,
    };
    const resp = await fetch(url, opts);
    if (resp.status === 401 || resp.status === 403) {
      window.location.href = "/";
      throw new Error("Unauthorized");
    }
    const text = await resp.text();
    let data = {};
    if (text) {
      try {
        data = JSON.parse(text);
      } catch {
        data = { detail: text };
      }
    }
    if (!resp.ok) {
      const errorCode = String(data.error_code || "").trim();
      const rawMsg = data.error || data.detail || `HTTP ${resp.status}`;
      const message = resolveApiErrorMessage(errorCode, rawMsg) || `HTTP ${resp.status}`;
      const err = new Error(message);
      err.status = resp.status;
      err.errorCode = errorCode;
      err.rawError = rawMsg;
      throw err;
    }
    return data;
  }

  /* ========================================================================
   * ТЕМА, ЯЗЫК И НАВИГАЦИЯ
   * ======================================================================== */
  function applyTheme(theme) {
    const next = VALID_THEMES.has(theme) ? theme : "cream";
    document.documentElement.setAttribute("data-theme", next);
  }

  function updateSectionHeading() {
    const heading = $("admin-page-heading");
    if (!heading) return;
    const keyMap = {
      overview: "admin_page.nav_overview",
      monitoring: "admin_page.nav_monitoring",
      feedback: "admin_page.nav_feedback",
      users: "admin_page.nav_users",
      promos: "admin_page.nav_promos",
      logs: "admin_page.nav_logs",
    };
    const key = keyMap[state.section] || "admin_page.nav_overview";
    heading.setAttribute("data-i18n", key);
    heading.textContent = tr(key);
  }

  function switchSection(sectionName, { updateHash = true } = {}) {
    const next = VALID_SECTIONS.has(sectionName) ? sectionName : "overview";
    state.section = next;

    document.querySelectorAll(".admin-nav-btn[data-admin-section]").forEach((btn) => {
      const active = btn.dataset.adminSection === next;
      btn.classList.toggle("active", active);
      btn.setAttribute("aria-selected", active ? "true" : "false");
    });

    document.querySelectorAll(".admin-section[data-section]").forEach((sec) => {
      sec.classList.toggle("hidden", sec.dataset.section !== next);
    });

    updateSectionHeading();
    if (updateHash && window.location.hash !== `#${next}`) {
      try {
        window.history.replaceState(null, "", `#${next}`);
      } catch {
        // Ignore history errors
      }
    }

    syncLiveMonitorState();
    loadSectionData(next);
  }

  function loadSectionData(sectionName) {
    if (sectionName === "overview") {
      loadOverviewAndAnalytics();
    } else if (sectionName === "monitoring") {
      loadMonitoring();
      loadMonitoringLogs();
    } else if (sectionName === "feedback") {
      loadFeedbackList();
    } else if (sectionName === "users") {
      loadUsers();
    } else if (sectionName === "promos") {
      loadLimitsAndPromos();
    } else if (sectionName === "logs") {
      if (state.logsTab === "security") {
        loadSecurityEvents();
      } else {
        loadAuditLogs();
      }
    }
  }

  /* ========================================================================
   * LIVE-МОНИТОРИНГ (/api/health — ТОЛЬКО НА OVERVIEW + VISIBLE)
   * ======================================================================== */
  function renderLiveHealth(data) {
    const genEl = $("ap-live-generations");
    const bgEl = $("ap-live-bg-tasks");
    const genDot = $("ap-live-gen-dot");
    const bgDot = $("ap-live-bg-dot");
    const activeGen = Math.max(0, Number((data && data.active_generations) || 0));
    const bgTasks = Math.max(0, Number((data && data.bg_tasks_count) || 0));
    if (genEl) genEl.textContent = String(activeGen);
    if (bgEl) bgEl.textContent = String(bgTasks);
    if (genDot) genDot.classList.toggle("is-active", activeGen > 0);
    if (bgDot) bgDot.classList.toggle("is-active", bgTasks > 0);
  }

  async function pollLiveHealth() {
    if (state.section !== "overview" || document.visibilityState !== "visible") return;
    try {
      const data = await apiJson("/api/health");
      renderLiveHealth(data);
    } catch {
      // Ignore transient poll errors
    }
  }

  function stopLiveMonitor() {
    if (state.liveTimer) {
      window.clearInterval(state.liveTimer);
      state.liveTimer = null;
    }
    if (state.monitoringTimer) {
      window.clearInterval(state.monitoringTimer);
      state.monitoringTimer = null;
    }
  }

  function syncLiveMonitorState() {
    const isVisible = document.visibilityState === "visible";
    const shouldPollOverview = state.section === "overview" && isVisible;
    const shouldPollMonitoring = state.section === "monitoring" && isVisible;

    if (!shouldPollOverview && state.liveTimer) {
      window.clearInterval(state.liveTimer);
      state.liveTimer = null;
    }
    if (shouldPollOverview && !state.liveTimer) {
      pollLiveHealth();
      state.liveTimer = window.setInterval(pollLiveHealth, LIVE_POLL_MS);
    }

    if (!shouldPollMonitoring && state.monitoringTimer) {
      window.clearInterval(state.monitoringTimer);
      state.monitoringTimer = null;
    }
    if (shouldPollMonitoring && !state.monitoringTimer) {
      state.monitoringTimer = window.setInterval(() => {
        if (state.section === "monitoring" && document.visibilityState === "visible") {
          loadMonitoring({ silent: true });
        }
      }, MONITORING_POLL_MS);
    }
  }

  /* ========================================================================
   * ВКЛАДКА 1B: МОНИТОРИНГ СЕРВЕРА И OLLAMA (/api/admin/monitoring)
   * ======================================================================== */
  function setProgressBar(barId, pct) {
    const bar = $(barId);
    if (!bar) return;
    const clamped = Math.max(0, Math.min(100, Number(pct) || 0));
    bar.style.width = `${clamped}%`;
    bar.classList.toggle("is-high", clamped >= 85);
    bar.classList.toggle("is-warn", clamped >= 65 && clamped < 85);
  }

  async function loadMonitoring({ silent = false } = {}) {
    try {
      const data = await apiJson("/api/admin/monitoring");
      renderMonitoring(data);
    } catch (err) {
      if (!silent) {
        showToast((err && err.message) || tr("admin_page.load_err"), true);
      }
    }
  }

  function renderMonitoring(data) {
    const host = (data && data.host) || {};
    const cpu = host.cpu || {};
    const ram = host.ram || {};
    const disk = host.disk || {};
    const uptime = host.uptime || {};
    const db = host.database || {};
    const gpu = (data && data.gpu) || {};
    const ollama = (data && data.ollama) || {};
    const portal = (data && data.portal) || {};

    // Update topbar live pills from monitoring snapshot too
    renderLiveHealth({
      active_generations: portal.active_generations,
      bg_tasks_count: portal.bg_tasks_count,
    });

    // CPU
    const cpuPct = cpu.percent !== null && cpu.percent !== undefined ? `${cpu.percent}%` : "—";
    if ($("ap-mon-cpu-pct")) $("ap-mon-cpu-pct").textContent = cpuPct;
    setProgressBar("ap-mon-cpu-bar", cpu.percent || 0);
    if ($("ap-mon-cpu-meta")) {
      const parts = [tr("admin_page.monitoring.cores_label", { n: cpu.cores || 1 })];
      if (Array.isArray(cpu.load_avg) && cpu.load_avg.length) {
        parts.push(tr("admin_page.monitoring.load_avg", { vals: cpu.load_avg.join(" / ") }));
      }
      $("ap-mon-cpu-meta").textContent = parts.join(" · ");
    }

    // RAM
    const ramPct = ram.percent !== null && ram.percent !== undefined ? `${ram.percent}%` : "—";
    if ($("ap-mon-ram-pct")) $("ap-mon-ram-pct").textContent = ramPct;
    setProgressBar("ap-mon-ram-bar", ram.percent || 0);
    if ($("ap-mon-ram-meta")) {
      $("ap-mon-ram-meta").textContent =
        ram.total_bytes > 0
          ? `${formatBytes(ram.used_bytes)} / ${formatBytes(ram.total_bytes)}`
          : "—";
    }

    // Disk
    const diskPct = disk.percent !== null && disk.percent !== undefined ? `${disk.percent}%` : "—";
    if ($("ap-mon-disk-pct")) $("ap-mon-disk-pct").textContent = diskPct;
    setProgressBar("ap-mon-disk-bar", disk.percent || 0);
    if ($("ap-mon-disk-meta")) {
      $("ap-mon-disk-meta").textContent =
        disk.total_bytes > 0
          ? `${formatBytes(disk.used_bytes)} / ${formatBytes(disk.total_bytes)}`
          : "—";
    }

    // GPU
    const gpuBody = $("ap-mon-gpu-body");
    const gpuPctEl = $("ap-mon-gpu-pct");
    if (gpuBody) {
      clearNode(gpuBody);
      const gpus = Array.isArray(gpu.gpus) ? gpu.gpus : [];
      if (!gpu.available || !gpus.length) {
        if (gpuPctEl) gpuPctEl.textContent = "—";
        const msg = document.createElement("span");
        msg.className = "admin-mon-meta";
        msg.textContent = tr("admin_page.monitoring.gpu_unavailable");
        gpuBody.appendChild(msg);
      } else {
        if (gpuPctEl) gpuPctEl.textContent = `${gpus[0].utilization_percent}%`;
        gpus.forEach((g) => {
          const nameLine = document.createElement("div");
          nameLine.className = "admin-mon-meta";
          const tempPart = g.temperature_c !== null && g.temperature_c !== undefined ? ` · ${g.temperature_c}°C` : "";
          nameLine.textContent = `${g.name}${tempPart}`;
          gpuBody.appendChild(nameLine);

          const prog = document.createElement("div");
          prog.className = "admin-mon-progress";
          const fill = document.createElement("div");
          fill.className = "admin-mon-progress-fill";
          const vp = Math.max(0, Math.min(100, Number(g.vram_percent) || 0));
          fill.style.width = `${vp}%`;
          if (vp >= 85) fill.classList.add("is-high");
          else if (vp >= 65) fill.classList.add("is-warn");
          prog.appendChild(fill);
          gpuBody.appendChild(prog);

          const vramLine = document.createElement("div");
          vramLine.className = "admin-mon-meta";
          vramLine.textContent = `VRAM: ${formatBytes(g.vram_used_bytes)} / ${formatBytes(g.vram_total_bytes)} (${vp}%)`;
          gpuBody.appendChild(vramLine);
        });
      }
    }

    // Ollama /api/ps table
    const ollamaBadge = $("ap-mon-ollama-badge");
    if (ollamaBadge) {
      const online = Boolean(ollama.online);
      ollamaBadge.className = `admin-badge-pill ${online ? "is-active" : "is-blocked"}`;
      ollamaBadge.textContent = online
        ? tr("admin_page.monitoring.ollama_online")
        : tr("admin_page.monitoring.ollama_offline");
    }

    const psTbody = $("ap-mon-ps-tbody");
    if (psTbody) {
      clearNode(psTbody);
      const running = Array.isArray(ollama.running_models) ? ollama.running_models : [];
      if (!running.length) {
        const trEl = document.createElement("tr");
        const td = document.createElement("td");
        td.colSpan = 5;
        td.textContent = tr("admin_page.monitoring.no_running_models");
        trEl.appendChild(td);
        psTbody.appendChild(trEl);
      } else {
        running.forEach((m) => {
          const trEl = document.createElement("tr");
          const modelName = String(m.name || "unknown");
          const cells = [
            modelName,
            formatBytes(m.size),
            formatBytes(m.size_vram),
            m.remaining_seconds !== null && m.remaining_seconds !== undefined
              ? formatDurationSeconds(m.remaining_seconds)
              : m.expires_at
              ? formatDateTime(m.expires_at)
              : "—",
          ];
          cells.forEach((val) => {
            const td = document.createElement("td");
            td.textContent = val;
            trEl.appendChild(td);
          });
          const tdAct = document.createElement("td");
          const unloadBtn = document.createElement("button");
          unloadBtn.type = "button";
          unloadBtn.className = "admin-btn admin-btn-danger admin-btn-sm";
          unloadBtn.textContent = tr("admin_page.monitoring.unload_btn");
          unloadBtn.addEventListener("click", () => unloadOllamaModelUI(modelName, unloadBtn));
          tdAct.appendChild(unloadBtn);
          trEl.appendChild(tdAct);
          psTbody.appendChild(trEl);
        });
      }
    }

    // Portal runtime KPIs
    const setText = (id, val) => {
      const node = $(id);
      if (node) node.textContent = String(val);
    };
    setText("ap-mon-gen-limit", `${portal.active_generations ?? 0} / ${portal.max_concurrent_ollama ?? 0}`);
    setText("ap-mon-bg-tasks", `${portal.bg_tasks_count ?? 0}`);
    setText("ap-mon-uptime-proc", formatDurationSeconds(uptime.process_seconds));
    setText("ap-mon-uptime-sys", formatDurationSeconds(uptime.system_seconds));
    const dbText = db.size_bytes !== null && db.size_bytes !== undefined
      ? `${String(db.engine || "sqlite").toUpperCase()} (${formatBytes(db.size_bytes)})`
      : String(db.engine || "postgresql").toUpperCase();
    setText("ap-mon-db", dbText);
    const fb = portal.feedback_dataset || {};
    setText("ap-mon-feedback", fb.entries ?? 0);

    const installedBox = $("ap-mon-installed-models");
    if (installedBox) {
      clearNode(installedBox);
      const installed = Array.isArray(ollama.installed_models) ? ollama.installed_models : [];
      if (!installed.length) {
        const empty = document.createElement("span");
        empty.className = "admin-mon-meta";
        empty.textContent = "—";
        installedBox.appendChild(empty);
      } else {
        installed.forEach((name) => {
          const pill = document.createElement("span");
          pill.className = "admin-engine-pill online";
          pill.textContent = String(name);
          installedBox.appendChild(pill);
        });
      }
    }
  }

  async function unloadOllamaModelUI(modelName, btnEl) {
    const ok = window.confirm(tr("admin_page.monitoring.unload_confirm", { model: modelName }));
    if (!ok) return;
    if (btnEl) btnEl.disabled = true;
    try {
      await apiJson("/api/admin/monitoring/unload-model", {
        method: "POST",
        body: JSON.stringify({ model: modelName }),
      });
      showToast(tr("admin_page.monitoring.unload_ok", { model: modelName }));
      loadMonitoring();
    } catch (err) {
      showToast((err && err.message) || tr("admin_page.monitoring.unload_err"), true);
    } finally {
      if (btnEl) btnEl.disabled = false;
    }
  }

  function renderRateLimitChips(container, items, labelKey) {
    if (!container) return;
    clearNode(container);
    if (!Array.isArray(items) || items.length === 0) {
      container.textContent = tr("admin_page.monitoring.rl_none");
      return;
    }
    items.forEach((it) => {
      const chip = document.createElement("span");
      chip.className = "admin-rl-chip";
      chip.textContent = `${it[labelKey]}: ${it.count}`;
      container.appendChild(chip);
    });
  }

  function renderMonitoringLogs(data) {
    const rl = (data && data.rate_limits) || {};
    if ($("ap-mon-rl-total")) $("ap-mon-rl-total").textContent = String(rl.total_429 ?? 0);
    if ($("ap-mon-rl-buckets")) $("ap-mon-rl-buckets").textContent = String(rl.active_buckets ?? 0);
    renderRateLimitChips($("ap-mon-rl-breakdown"), rl.by_bucket, "bucket");
    renderRateLimitChips($("ap-mon-rl-clients"), rl.top_clients, "client_hash");

    const tbody = $("ap-mon-logs-tbody");
    if (!tbody) return;
    clearNode(tbody);
    const logs = Array.isArray(data && data.logs) ? data.logs : [];
    if (logs.length === 0) {
      const trEl = document.createElement("tr");
      const td = document.createElement("td");
      td.colSpan = 4;
      td.className = "admin-empty-hint";
      td.textContent = tr("admin_page.monitoring.logs_empty");
      trEl.appendChild(td);
      tbody.appendChild(trEl);
      return;
    }

    logs.forEach((entry) => {
      const trEl = document.createElement("tr");

      const tdTime = document.createElement("td");
      tdTime.textContent = formatDateTime(entry.timestamp);

      const tdLevel = document.createElement("td");
      const badge = document.createElement("span");
      const lvl = String(entry.level || "WARNING").toUpperCase();
      badge.className = `admin-log-level-badge ${
        lvl === "ERROR" || lvl === "CRITICAL" ? "admin-log-level-error" : "admin-log-level-warning"
      }`;
      badge.textContent = lvl;
      tdLevel.appendChild(badge);

      const tdLogger = document.createElement("td");
      tdLogger.textContent = String(entry.logger || "—");

      const tdMsg = document.createElement("td");
      tdMsg.className = "admin-log-msg-cell";
      tdMsg.textContent = String(entry.message || "");

      trEl.appendChild(tdTime);
      trEl.appendChild(tdLevel);
      trEl.appendChild(tdLogger);
      trEl.appendChild(tdMsg);
      tbody.appendChild(trEl);
    });
  }

  async function loadMonitoringLogs({ silent = false } = {}) {
    try {
      const level = $("ap-mon-log-level") ? $("ap-mon-log-level").value : "ALL";
      const params = new URLSearchParams({ level, limit: "100" });
      const data = await apiJson(`/api/admin/monitoring/logs?${params.toString()}`);
      renderMonitoringLogs(data);
    } catch (err) {
      if (!silent) {
        showToast((err && err.message) || tr("admin_page.load_err"), true);
      }
    }
  }

  /* ========================================================================
   * ВКЛАДКА: АНОНИМНЫЕ ОТЗЫВЫ (/api/admin/feedback)
   * ======================================================================== */
  function syncFeedbackModelFilter(models) {
    const sel = $("ap-fb-model");
    if (!sel || !Array.isArray(models)) return;
    const prev = sel.value || "all";
    clearNode(sel);
    const allOpt = document.createElement("option");
    allOpt.value = "all";
    allOpt.textContent = tr("admin_page.feedback.model_all");
    sel.appendChild(allOpt);
    models.forEach((m) => {
      const opt = document.createElement("option");
      opt.value = m;
      opt.textContent = m;
      sel.appendChild(opt);
    });
    sel.value = models.includes(prev) ? prev : "all";
  }

  function renderFeedbackList(data) {
    const listEl = $("ap-fb-list");
    if (!listEl) return;
    clearNode(listEl);

    const items = Array.isArray(data && data.items) ? data.items : [];
    state.fbTotal = Number((data && data.total) || 0);
    if ($("ap-fb-total-badge")) $("ap-fb-total-badge").textContent = String(state.fbTotal);
    if ($("ap-fb-truncated-note")) {
      $("ap-fb-truncated-note").classList.toggle("hidden", !(data && data.truncated));
    }
    syncFeedbackModelFilter((data && data.models) || []);

    const page = Math.floor(state.fbOffset / PAGE_SIZE) + 1;
    const totalPages = Math.max(1, Math.ceil(state.fbTotal / PAGE_SIZE));
    if ($("ap-fb-page-info")) $("ap-fb-page-info").textContent = `${page} / ${totalPages}`;
    if ($("ap-fb-prev")) $("ap-fb-prev").disabled = state.fbOffset <= 0;
    if ($("ap-fb-next")) $("ap-fb-next").disabled = state.fbOffset + PAGE_SIZE >= state.fbTotal;

    if (items.length === 0) {
      const empty = document.createElement("div");
      empty.className = "admin-empty-hint";
      empty.textContent = tr("admin_page.feedback.empty");
      listEl.appendChild(empty);
      return;
    }

    items.forEach((item) => {
      const card = document.createElement("div");
      card.className = "admin-fb-card";

      const head = document.createElement("div");
      head.className = "admin-fb-head";

      const left = document.createElement("div");
      left.className = "admin-fb-meta";

      const rBadge = document.createElement("span");
      const isUp = item.rating === "up";
      rBadge.className = `admin-fb-rating ${isUp ? "is-up" : "is-down"}`;
      rBadge.appendChild(createThumbSvg(isUp ? "up" : "down"));
      const rTxt = document.createElement("span");
      rTxt.textContent = isUp
        ? tr("admin_page.feedback.rating_up")
        : tr("admin_page.feedback.rating_down");
      rBadge.appendChild(rTxt);
      left.appendChild(rBadge);

      const mChip = document.createElement("span");
      mChip.className = "admin-fb-chip";
      mChip.textContent = item.model || tr("admin_page.feedback.unknown");
      left.appendChild(mChip);

      const rmKey = `admin_page.feedback.reasoning_${item.reasoning_mode || "unknown"}`;
      const rmChip = document.createElement("span");
      rmChip.className = "admin-fb-chip admin-fb-reasoning-chip";
      rmChip.textContent = tr(rmKey);
      left.appendChild(rmChip);

      const devParts = [
        item.device_type || "unknown",
        item.os || "—",
        item.browser || "—",
      ];
      const dChip = document.createElement("span");
      dChip.className = "admin-fb-chip";
      dChip.textContent = devParts.join(" · ");
      left.appendChild(dChip);

      const langChip = document.createElement("span");
      langChip.className = "admin-fb-chip";
      langChip.textContent = item.lang ? String(item.lang).toUpperCase() : "—";
      left.appendChild(langChip);

      if (item.web_search_used === true) {
        const wChip = document.createElement("span");
        wChip.className = "admin-fb-chip";
        wChip.textContent = tr("admin_page.feedback.web_search");
        left.appendChild(wChip);
      }
      if (item.has_attachments === true) {
        const aChip = document.createElement("span");
        aChip.className = "admin-fb-chip";
        aChip.textContent = tr("admin_page.feedback.attachments");
        left.appendChild(aChip);
      }
      if (typeof item.response_time_ms === "number") {
        const tChip = document.createElement("span");
        tChip.className = "admin-fb-chip";
        tChip.textContent = `${item.response_time_ms} ms`;
        left.appendChild(tChip);
      }

      const right = document.createElement("span");
      right.className = "admin-muted-badge";
      right.textContent = formatDateTime(item.created_at);

      head.appendChild(left);
      head.appendChild(right);

      const preview = document.createElement("div");
      preview.className = "admin-fb-preview";
      const previewText = String(item.prompt || item.response || "").replace(/\s+/g, " ").trim();
      preview.textContent = previewText ? previewText.slice(0, 180) : "—";

      const details = document.createElement("div");
      details.className = "admin-fb-details hidden";

      const techGrid = document.createElement("div");
      techGrid.className = "admin-fb-tech-grid";
      const addTechItem = (labelKey, valueText) => {
        const box = document.createElement("div");
        box.className = "admin-fb-tech-item";
        const lbl = document.createElement("span");
        lbl.className = "admin-fb-tech-label";
        lbl.textContent = tr(labelKey);
        const val = document.createElement("span");
        val.className = "admin-fb-tech-value";
        val.textContent = valueText;
        box.appendChild(lbl);
        box.appendChild(val);
        techGrid.appendChild(box);
      };
      addTechItem(
        "admin_page.feedback.meta_thinking_level",
        item.thinking_level ? String(item.thinking_level) : "—"
      );
      addTechItem(
        "admin_page.feedback.meta_router",
        item.router_used === true
          ? tr("admin_page.feedback.router_auto")
          : item.router_used === false
            ? tr("admin_page.feedback.router_manual")
            : "—"
      );
      addTechItem(
        "admin_page.feedback.meta_memory",
        item.memory_used === true
          ? tr("admin_page.feedback.yes")
          : item.memory_used === false
            ? tr("admin_page.feedback.no")
            : "—"
      );
      addTechItem(
        "admin_page.feedback.meta_regenerated",
        item.is_regenerated === true
          ? tr("admin_page.feedback.yes")
          : item.is_regenerated === false
            ? tr("admin_page.feedback.no")
            : "—"
      );
      addTechItem(
        "admin_page.feedback.meta_response_chars",
        typeof item.response_chars === "number" ? String(item.response_chars) : "—"
      );
      addTechItem(
        "admin_page.feedback.meta_fallback",
        item.fallback_or_warning ? String(item.fallback_or_warning) : "—"
      );
      details.appendChild(techGrid);

      const pLabel = document.createElement("div");
      pLabel.className = "admin-fb-block-label";
      pLabel.textContent = tr("admin_page.feedback.prompt_label");
      const pPre = document.createElement("pre");
      pPre.className = "admin-fb-pre";
      pPre.textContent = String(item.prompt || "—");

      const rLabel = document.createElement("div");
      rLabel.className = "admin-fb-block-label";
      rLabel.textContent = tr("admin_page.feedback.response_label");
      const rPre = document.createElement("pre");
      rPre.className = "admin-fb-pre";
      rPre.textContent = String(item.response || "—");

      details.appendChild(pLabel);
      details.appendChild(pPre);
      details.appendChild(rLabel);
      details.appendChild(rPre);

      head.addEventListener("click", () => {
        details.classList.toggle("hidden");
      });

      card.appendChild(head);
      card.appendChild(preview);
      card.appendChild(details);
      listEl.appendChild(card);
    });
  }

  async function loadFeedbackList() {
    try {
      const params = new URLSearchParams({
        rating: $("ap-fb-rating") ? $("ap-fb-rating").value : "all",
        model: $("ap-fb-model") ? $("ap-fb-model").value : "all",
        device_type: $("ap-fb-device") ? $("ap-fb-device").value : "all",
        reasoning_mode: $("ap-fb-reasoning") ? $("ap-fb-reasoning").value : "all",
        limit: String(PAGE_SIZE),
        offset: String(state.fbOffset),
      });
      const q = $("ap-fb-search") ? $("ap-fb-search").value.trim() : "";
      if (q) params.set("q", q);
      const data = await apiJson(`/api/admin/feedback?${params.toString()}`);
      renderFeedbackList(data);
    } catch (err) {
      showToast((err && err.message) || tr("admin_page.load_err"), true);
    }
  }

  /* ========================================================================
   * ВКЛАДКА 1: ОБЗОР И АНАЛИТИКА (KPI + OLLAMA + SVG ГРАФИКИ + FEEDBACK)
   * ======================================================================== */
  async function loadOverviewAndAnalytics() {
    try {
      const [overview, analytics] = await Promise.all([
        apiJson("/api/admin/overview"),
        apiJson(`/api/admin/analytics?days=${encodeURIComponent(state.days)}`),
      ]);
      state.overviewData = overview;
      state.analyticsData = analytics;
      renderOverview(overview);
      renderAnalytics(analytics);
    } catch (err) {
      showToast((err && err.message) || tr("admin.err_load_overview"), true);
    }
  }

  function renderOverview(overview) {
    const summary = (overview && overview.summary) || {};
    const setText = (id, val) => {
      const node = $(id);
      if (node) node.textContent = String(val);
    };
    setText("ap-kpi-users", summary.total_users ?? 0);
    setText("ap-kpi-pro", summary.active_subscriptions ?? 0);
    setText("ap-kpi-blocked", summary.blocked_users ?? 0);
    setText("ap-kpi-today", summary.messages_today ?? 0);
    setText("ap-kpi-promos", summary.active_promos ?? 0);

    const fbMeta = (overview && overview.feedback_dataset) || null;
    const fbMetaEl = $("ap-feedback-meta");
    if (fbMetaEl) {
      if (fbMeta && fbMeta.exists && Number(fbMeta.entries || 0) > 0) {
        fbMetaEl.textContent = tr("admin.feedback_entries", {
          count: Number(fbMeta.entries || 0),
        });
        fbMetaEl.classList.remove("hidden");
      } else {
        fbMetaEl.textContent = "";
        fbMetaEl.classList.add("hidden");
      }
    }

    const modelsBox = $("ap-ollama-models");
    if (modelsBox) {
      clearNode(modelsBox);
      const models = (overview && overview.ollama && overview.ollama.models) || {};
      Object.values(models).forEach((m) => {
        const ok = Boolean(m && m.online);
        const pill = document.createElement("span");
        pill.className = `admin-engine-pill ${ok ? "online" : "offline"}`;
        const dot = document.createElement("span");
        dot.className = `admin-status-dot ${ok ? "online" : "offline"}`;
        const label = document.createElement("span");
        label.textContent = `${m.name || m.id}: ${ok ? "online" : "offline"}`;
        pill.appendChild(dot);
        pill.appendChild(label);
        modelsBox.appendChild(pill);
      });
    }

    if (overview && overview.global_limits) {
      populateLimitsForm(overview.global_limits);
    }
  }

  function renderAnalytics(data) {
    const studios = (data && data.studios_summary) || {};
    const studiosKpi = $("ap-kpi-studios");
    if (studiosKpi) {
      const totalProj = Number(studios.total_projects || 0);
      const slidesN = Number(studios.slides_projects || 0);
      const chartsN = Number(studios.charts_projects || 0);
      studiosKpi.textContent = `${totalProj}`;
      studiosKpi.title = `Slides: ${slidesN} · Charts: ${chartsN}`;
    }

    const totalPeriodBadge = $("ap-total-period-requests");
    if (totalPeriodBadge) {
      totalPeriodBadge.textContent = String(data.total_requests ?? 0);
    }

    renderDailySvgChart(data.daily_requests || []);
    renderModelsBreakdown(data.models_breakdown || []);
    renderFeedbackSummary(data.feedback_summary || {});
    renderTopUsers(data.top_users || []);
  }

  function renderDailySvgChart(dailyList) {
    const box = $("ap-chart-daily");
    if (!box) return;
    clearNode(box);

    if (!dailyList.length) {
      const empty = document.createElement("p");
      empty.className = "admin-page-info";
      empty.textContent = tr("admin_page.no_data");
      box.appendChild(empty);
      return;
    }

    const width = 760;
    const height = 210;
    const padLeft = 36;
    const padRight = 14;
    const padTop = 16;
    const padBottom = 30;
    const plotW = width - padLeft - padRight;
    const plotH = height - padTop - padBottom;
    const maxVal = Math.max(1, ...dailyList.map((d) => Number(d.total || 0)));

    const svg = document.createElementNS(SVG_NS, "svg");
    svg.setAttribute("viewBox", `0 0 ${width} ${height}`);
    svg.setAttribute("class", "admin-svg-chart");
    svg.setAttribute("role", "img");

    [0, 0.5, 1].forEach((ratio) => {
      const y = padTop + plotH - ratio * plotH;
      const line = document.createElementNS(SVG_NS, "line");
      line.setAttribute("x1", String(padLeft));
      line.setAttribute("x2", String(width - padRight));
      line.setAttribute("y1", y.toFixed(1));
      line.setAttribute("y2", y.toFixed(1));
      line.setAttribute("stroke", "var(--border-color)");
      line.setAttribute("stroke-width", "1");
      svg.appendChild(line);

      const lbl = document.createElementNS(SVG_NS, "text");
      lbl.setAttribute("x", String(padLeft - 6));
      lbl.setAttribute("y", (y + 4).toFixed(1));
      lbl.setAttribute("text-anchor", "end");
      lbl.setAttribute("fill", "var(--text-muted)");
      lbl.setAttribute("font-size", "10");
      lbl.textContent = String(Math.round(maxVal * ratio));
      svg.appendChild(lbl);
    });

    const step = plotW / dailyList.length;
    const barW = Math.max(6, Math.min(34, step * 0.65));
    const labelEvery = dailyList.length > 15 ? 4 : dailyList.length > 8 ? 2 : 1;

    dailyList.forEach((item, idx) => {
      const val = Number(item.total || 0);
      const barH = (val / maxVal) * plotH;
      const x = padLeft + idx * step + (step - barW) / 2;
      const y = padTop + plotH - barH;

      const rect = document.createElementNS(SVG_NS, "rect");
      rect.setAttribute("x", x.toFixed(1));
      rect.setAttribute("y", Math.min(padTop + plotH - 2, y).toFixed(1));
      rect.setAttribute("width", barW.toFixed(1));
      rect.setAttribute("height", Math.max(2, barH).toFixed(1));
      rect.setAttribute("rx", "4");
      rect.setAttribute("fill", val > 0 ? "var(--accent-primary)" : "var(--bg-hover)");

      const title = document.createElementNS(SVG_NS, "title");
      title.textContent = `${item.date}: ${val}`;
      rect.appendChild(title);
      svg.appendChild(rect);

      if (idx % labelEvery === 0 || idx === dailyList.length - 1) {
        const xl = document.createElementNS(SVG_NS, "text");
        xl.setAttribute("x", (x + barW / 2).toFixed(1));
        xl.setAttribute("y", String(height - 8));
        xl.setAttribute("text-anchor", "middle");
        xl.setAttribute("fill", "var(--text-secondary)");
        xl.setAttribute("font-size", "10");
        xl.textContent = String(item.date || "").slice(5);
        svg.appendChild(xl);
      }
    });

    box.appendChild(svg);
  }

  function renderModelsBreakdown(models) {
    const box = $("ap-chart-models");
    if (!box) return;
    clearNode(box);

    if (!models.length) {
      const empty = document.createElement("p");
      empty.className = "admin-page-info";
      empty.textContent = tr("admin_page.no_data");
      box.appendChild(empty);
      return;
    }

    models.forEach((item) => {
      const row = document.createElement("div");
      row.className = "admin-bar-row";

      const nameEl = document.createElement("span");
      nameEl.textContent = String(item.name || item.model_id || "unknown");
      nameEl.title = String(item.model_id || "");

      const track = document.createElement("div");
      track.className = "admin-bar-track";
      const fill = document.createElement("div");
      fill.className = "admin-bar-fill";
      const reqCount = Number(item.requests || 0);
      const pct = reqCount > 0 ? Math.max(2, Math.min(100, Number(item.share_pct || 0))) : 0;
      fill.style.width = `${pct}%`;
      track.appendChild(fill);

      const valEl = document.createElement("span");
      valEl.textContent = `${reqCount} (${item.share_pct}%)`;

      row.appendChild(nameEl);
      row.appendChild(track);
      row.appendChild(valEl);
      box.appendChild(row);
    });
  }

  function renderFeedbackSummary(fb) {
    const box = $("ap-feedback-summary");
    const rateBadge = $("ap-feedback-rate");
    if (!box) return;
    clearNode(box);

    const total = Number(fb.total || 0);
    const up = Number(fb.up || 0);
    const down = Number(fb.down || 0);
    const rate = Number(fb.up_rate || 0);

    if (rateBadge) {
      clearNode(rateBadge);
      if (total > 0) {
        const wrap = document.createElement("span");
        wrap.className = "admin-inline-metric";
        const txt = document.createElement("span");
        txt.textContent = `${rate}%`;
        wrap.appendChild(txt);
        wrap.appendChild(createThumbSvg("up"));
        rateBadge.appendChild(wrap);
      } else {
        rateBadge.textContent = "—";
      }
    }

    if (total <= 0) {
      const empty = document.createElement("p");
      empty.className = "admin-page-info";
      empty.textContent = tr("admin_page.no_data");
      box.appendChild(empty);
      return;
    }

    const summaryLine = document.createElement("div");
    summaryLine.className = "admin-page-info admin-inline-metric";
    const totalTxt = document.createElement("span");
    totalTxt.textContent = `${tr("admin_page.feedback_total")}: ${total} ·`;
    summaryLine.appendChild(totalTxt);
    summaryLine.appendChild(createThumbSvg("up"));
    const upNum = document.createElement("span");
    upNum.textContent = String(up);
    summaryLine.appendChild(upNum);
    const sepTxt = document.createElement("span");
    sepTxt.textContent = "/";
    summaryLine.appendChild(sepTxt);
    summaryLine.appendChild(createThumbSvg("down"));
    const downNum = document.createElement("span");
    downNum.textContent = String(down);
    summaryLine.appendChild(downNum);
    box.appendChild(summaryLine);

    if (fb.truncated) {
      const warn = document.createElement("div");
      warn.className = "admin-muted-badge";
      warn.textContent = tr("admin_page.feedback_truncated");
      box.appendChild(warn);
    }

    const byModel = fb.by_model || {};
    Object.entries(byModel).forEach(([modelId, stats]) => {
      const mTotal = Number(stats.total || 0);
      const mUp = Number(stats.up || 0);
      const mDown = Number(stats.down || 0);
      const pct = mTotal > 0 ? Math.round((mUp / mTotal) * 100) : 0;

      const row = document.createElement("div");
      row.className = "admin-bar-row";

      const label = document.createElement("span");
      label.textContent = modelId;

      const track = document.createElement("div");
      track.className = "admin-bar-track";
      const fill = document.createElement("div");
      fill.className = `admin-bar-fill ${pct >= 50 ? "is-up" : "is-down"}`;
      fill.style.width = `${Math.max(4, pct)}%`;
      track.appendChild(fill);

      const val = document.createElement("span");
      val.className = "admin-inline-metric";
      val.appendChild(createThumbSvg("up"));
      const uTxt = document.createElement("span");
      uTxt.textContent = String(mUp);
      val.appendChild(uTxt);
      val.appendChild(createThumbSvg("down"));
      const dTxt = document.createElement("span");
      dTxt.textContent = String(mDown);
      val.appendChild(dTxt);

      row.appendChild(label);
      row.appendChild(track);
      row.appendChild(val);
      box.appendChild(row);
    });
  }

  function renderTopUsers(topUsers) {
    const box = $("ap-top-users");
    if (!box) return;
    clearNode(box);

    if (!topUsers.length) {
      const empty = document.createElement("p");
      empty.className = "admin-page-info";
      empty.textContent = tr("admin_page.no_data");
      box.appendChild(empty);
      return;
    }

    const maxReq = Math.max(1, ...topUsers.map((u) => Number(u.requests || 0)));
    topUsers.forEach((u) => {
      const row = document.createElement("div");
      row.className = "admin-bar-row";

      const nameEl = document.createElement("span");
      nameEl.textContent = `${u.username} (${String(u.plan || "free").toUpperCase()})`;

      const track = document.createElement("div");
      track.className = "admin-bar-track";
      const fill = document.createElement("div");
      fill.className = "admin-bar-fill";
      fill.style.width = `${Math.max(4, Math.round((Number(u.requests || 0) / maxReq) * 100))}%`;
      track.appendChild(fill);

      const valEl = document.createElement("span");
      valEl.textContent = String(u.requests || 0);

      row.appendChild(nameEl);
      row.appendChild(track);
      row.appendChild(valEl);
      box.appendChild(row);
    });
  }

  async function exportFeedbackDataset() {
    const btn = $("ap-export-feedback-btn");
    if (btn) btn.disabled = true;
    try {
      const resp = await fetch("/api/admin/feedback/export", { credentials: "same-origin" });
      if (resp.status === 401 || resp.status === 403) {
        window.location.href = "/";
        return;
      }
      if (!resp.ok) {
        let errorCode = "";
        let rawMsg = "";
        try {
          const errData = await resp.json();
          errorCode = String((errData && errData.error_code) || "").trim();
          rawMsg = String((errData && (errData.error || errData.detail)) || "");
        } catch {
          // ignore non-JSON error body
        }
        const fallback =
          resp.status === 404 ? tr("admin.export_feedback_empty") : tr("admin.export_feedback_err");
        const localized = resolveApiErrorMessage(errorCode, rawMsg || fallback) || fallback;
        showToast(localized, true);
        return;
      }
      const blob = await resp.blob();
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = "feedback.jsonl";
      document.body.appendChild(a);
      a.click();
      document.body.removeChild(a);
      window.setTimeout(() => URL.revokeObjectURL(url), 1000);
      showToast(tr("admin.export_feedback_done"));
    } catch {
      showToast(tr("admin.export_feedback_err"), true);
    } finally {
      if (btn) btn.disabled = false;
    }
  }

  /* ========================================================================
   * ВКЛАДКА 2: ПОЛЬЗОВАТЕЛИ (ФИЛЬТРЫ, ПАГИНАЦИЯ, БЫСТРЫЕ ДЕЙСТВИЯ, МОДАЛКА)
   * ======================================================================== */
  async function loadUsers() {
    const params = new URLSearchParams();
    const search = ($("ap-users-search") && $("ap-users-search").value || "").trim();
    const plan = ($("ap-users-plan") && $("ap-users-plan").value) || "all";
    const status = ($("ap-users-status") && $("ap-users-status").value) || "all";
    const role = ($("ap-users-role") && $("ap-users-role").value) || "all";
    const sort = ($("ap-users-sort") && $("ap-users-sort").value) || "created_desc";

    if (search) params.set("search", search);
    params.set("plan", plan);
    params.set("status", status);
    params.set("role", role);
    params.set("sort", sort);
    params.set("limit", String(PAGE_SIZE));
    params.set("offset", String(state.usersOffset));

    try {
      const data = await apiJson(`/api/admin/users?${params.toString()}`);
      state.usersTotal = Number(data.total || 0);
      renderUsersTable(data.users || []);
      updatePaginationUI("ap-users-page-info", "ap-users-prev", "ap-users-next", state.usersOffset, (data.users || []).length, state.usersTotal);
    } catch (err) {
      showToast((err && err.message) || tr("admin.err_load_users"), true);
    }
  }

  function renderUsersTable(users) {
    const tbody = $("ap-users-tbody");
    if (!tbody) return;
    clearNode(tbody);

    if (!users.length) {
      const trEl = document.createElement("tr");
      const td = document.createElement("td");
      td.colSpan = 7;
      td.textContent = tr("admin.users_empty");
      trEl.appendChild(td);
      tbody.appendChild(trEl);
      return;
    }

    const myId = state.currentUser ? state.currentUser.id : null;

    users.forEach((u) => {
      const trEl = document.createElement("tr");
      const stats = u.stats || {};
      const q = u.quota || {};

      // User + email + device
      const tdUser = document.createElement("td");
      const nameStrong = document.createElement("strong");
      nameStrong.textContent = `${u.username}${u.id === myId ? tr("admin.you_tag") : ""}`;
      tdUser.appendChild(nameStrong);
      const subSpan = document.createElement("span");
      subSpan.className = "admin-cell-sub";
      const emailPart = u.email ? `${u.email} · ` : "";
      subSpan.textContent = `${emailPart}${u.last_device || tr("admin.device_unknown")}`;
      tdUser.appendChild(subSpan);

      // Role inline select
      const tdRole = document.createElement("td");
      const roleSelect = document.createElement("select");
      roleSelect.className = "admin-select admin-select-compact";
      roleSelect.setAttribute("aria-label", tr("admin.role_aria", { username: u.username }));
      [
        { value: "user", label: tr("admin.role_user_opt") },
        { value: "admin", label: tr("admin.role_admin_opt") },
      ].forEach((opt) => {
        const o = document.createElement("option");
        o.value = opt.value;
        o.textContent = opt.label;
        if (opt.value === u.role) o.selected = true;
        roleSelect.appendChild(o);
      });
      roleSelect.addEventListener("change", async () => {
        const nextRole = roleSelect.value;
        try {
          await apiJson(`/api/admin/users/${encodeURIComponent(u.id)}/role`, {
            method: "PATCH",
            body: JSON.stringify({ role: nextRole }),
          });
          showToast(tr("admin.toast_role_changed", { username: u.username, role: nextRole }));
          loadUsers();
        } catch (err) {
          showToast((err && err.message) || tr("admin.err_change_role"), true);
          roleSelect.value = u.role;
        }
      });
      tdRole.appendChild(roleSelect);

      // Plan + expiry
      const tdPlan = document.createElement("td");
      const planBadge = document.createElement("span");
      planBadge.className = `admin-badge-pill ${u.plan === "pro" ? "is-pro" : ""}`;
      planBadge.textContent = formatSubscriptionLabel(u);
      tdPlan.appendChild(planBadge);

      // Usage today / total + chats count
      const tdUsage = document.createElement("td");
      const todayUsed = stats.messages_today ?? q.used ?? 0;
      const totalMsgs = stats.total_messages ?? todayUsed;
      tdUsage.textContent = `${todayUsed} / ${totalMsgs}`;
      const chatsSub = document.createElement("span");
      chatsSub.className = "admin-cell-sub";
      chatsSub.textContent = `${tr("admin.detail_chats")}: ${stats.chats_count || 0}`;
      tdUsage.appendChild(chatsSub);

      // Last Active
      const tdActive = document.createElement("td");
      tdActive.textContent = formatDateTime(stats.last_active_at || u.last_active_at || u.created_at);

      // Status
      const tdStatus = document.createElement("td");
      const statusPill = document.createElement("span");
      statusPill.className = `admin-badge-pill ${u.is_blocked ? "is-blocked" : "is-active"}`;
      statusPill.textContent = u.is_blocked ? tr("admin.blocked_badge") : tr("admin_page.status_active");
      tdStatus.appendChild(statusPill);

      // Quick Actions: +30d, Reset, Manage
      const tdActions = document.createElement("td");
      const actionsWrap = document.createElement("div");
      actionsWrap.className = "admin-row-actions-inline";

      const btn30 = document.createElement("button");
      btn30.type = "button";
      btn30.className = "admin-btn admin-btn-secondary admin-btn-sm";
      btn30.textContent = tr("admin.btn_plus30");
      btn30.title = tr("admin.btn_plus30_title");
      btn30.addEventListener("click", async () => {
        try {
          await apiJson(`/api/admin/users/${encodeURIComponent(u.id)}`, {
            method: "PATCH",
            body: JSON.stringify({ extend_days: 30 }),
          });
          showToast(tr("admin.toast_plus30", { username: u.username }));
          loadUsers();
        } catch (err) {
          showToast((err && err.message) || tr("admin.err_update_user"), true);
        }
      });

      const btnReset = document.createElement("button");
      btnReset.type = "button";
      btnReset.className = "admin-btn admin-btn-secondary admin-btn-sm";
      btnReset.textContent = tr("admin.btn_reset_row");
      btnReset.title = tr("admin.btn_reset_row_title");
      btnReset.addEventListener("click", async () => {
        try {
          await apiJson(`/api/admin/users/${encodeURIComponent(u.id)}/reset-quota`, { method: "POST" });
          showToast(tr("admin.toast_reset_row", { username: u.username }));
          loadUsers();
        } catch (err) {
          showToast((err && err.message) || tr("admin.err_reset_quota"), true);
        }
      });

      const btnManage = document.createElement("button");
      btnManage.type = "button";
      btnManage.className = "admin-btn admin-btn-secondary admin-btn-sm";
      btnManage.textContent = tr("admin.btn_manage");
      btnManage.addEventListener("click", () => openUserEditModal(u.id));

      actionsWrap.appendChild(btn30);
      actionsWrap.appendChild(btnReset);
      actionsWrap.appendChild(btnManage);
      tdActions.appendChild(actionsWrap);

      trEl.appendChild(tdUser);
      trEl.appendChild(tdRole);
      trEl.appendChild(tdPlan);
      trEl.appendChild(tdUsage);
      trEl.appendChild(tdActive);
      trEl.appendChild(tdStatus);
      trEl.appendChild(tdActions);
      tbody.appendChild(trEl);
    });
  }

  function populateUserEditModal(u) {
    if (!u) return;
    state.editingUser = u;
    const myId = state.currentUser ? state.currentUser.id : null;

    $("ap-edit-user-id").value = String(u.id);
    $("ap-user-modal-title").textContent = `${u.username}${u.id === myId ? tr("admin.you_tag") : ""}`;

    const badgesBox = $("ap-user-modal-badges");
    if (badgesBox) {
      clearNode(badgesBox);
      const roleB = document.createElement("span");
      roleB.className = `admin-badge-pill ${u.role === "admin" ? "is-admin" : ""}`;
      roleB.textContent = u.role;
      badgesBox.appendChild(roleB);

      const planB = document.createElement("span");
      planB.className = `admin-badge-pill ${u.plan === "pro" ? "is-pro" : ""}`;
      planB.textContent = formatSubscriptionLabel(u);
      badgesBox.appendChild(planB);

      if (u.is_blocked) {
        const blkB = document.createElement("span");
        blkB.className = "admin-badge-pill is-blocked";
        blkB.textContent = tr("admin.blocked_badge");
        badgesBox.appendChild(blkB);
      }
    }

    const stats = u.stats || {};
    const q = u.quota || {};
    const setText = (id, val) => {
      const node = $(id);
      if (node) node.textContent = String(val);
    };
    setText("ap-detail-created", formatDateTime(u.created_at));
    setText("ap-detail-active", formatDateTime(stats.last_active_at || u.last_active_at || u.created_at));
    const todayUsed = stats.messages_today ?? q.used ?? 0;
    const totalMsgs = stats.total_messages ?? todayUsed;
    setText("ap-detail-msgs", `${todayUsed} / ${totalMsgs}`);
    setText("ap-detail-chats", stats.chats_count || 0);
    setText("ap-detail-sub", formatSubscriptionLabel(u));
    setText("ap-detail-device", u.last_device || tr("admin.device_unknown"));

    const usageBox = $("ap-detail-model-usage");
    if (usageBox) {
      clearNode(usageBox);
      const qModels = q.models || {};
      MODEL_USAGE_ORDER.forEach(([mid, label]) => {
        const mq = qModels[mid] || { used: 0, limit: null, unlimited: false };
        const chip = document.createElement("div");
        chip.className = "admin-model-usage-chip";
        const nameEl = document.createElement("span");
        nameEl.textContent = label;
        const valEl = document.createElement("strong");
        valEl.textContent = mq.unlimited
          ? `${mq.used || 0} / ${tr("model.unlimited")}`
          : `${mq.used || 0} / ${mq.limit ?? 0}`;
        chip.appendChild(nameEl);
        chip.appendChild(valEl);
        usageBox.appendChild(chip);
      });
    }

    $("ap-edit-plan").value = u.plan === "pro" ? "pro" : "free";
    $("ap-edit-expires").value = toDatetimeLocalValue(u.subscription_expires_at);
    $("ap-edit-role").value = u.role === "admin" ? "admin" : "user";
    $("ap-edit-email").value = u.email || "";

    const customModels = u.custom_model_limits || {};
    const customInputs = [
      ["ap-edit-custom-lite", "ilkor-1.5-flash-lite"],
      ["ap-edit-custom-flash", "ilkor-flash"],
      ["ap-edit-custom-pro", "ilkor-pro"],
      ["ap-edit-custom-lite-10", "ilkor-flash-lite"],
      ["ap-edit-custom-vision", "ilkor-vision"],
    ];
    customInputs.forEach(([inputId, mid]) => {
      const inputEl = $(inputId);
      if (!inputEl) return;
      if (customModels[mid] !== undefined && customModels[mid] !== null) {
        inputEl.value = String(customModels[mid]);
      } else if (u.custom_daily_limit !== null && u.custom_daily_limit !== undefined) {
        inputEl.value = String(u.custom_daily_limit);
      } else {
        inputEl.value = "";
      }
    });

    const proQuotaInfo = (q.models && q.models["ilkor-pro"]) || null;
    const hasEffectiveProQuota = Boolean(
      proQuotaInfo && (proQuotaInfo.unlimited || Number(proQuotaInfo.limit || 0) > 0)
    );
    const proAccessChecked =
      u.allow_pro === false
        ? false
        : u.allow_pro === true
        ? true
        : Boolean(u.has_pro_access || hasEffectiveProQuota);
    $("ap-edit-allow-pro").checked = proAccessChecked;
    $("ap-edit-allow-pro").dataset.initialChecked = proAccessChecked ? "1" : "0";
    $("ap-edit-allow-search").checked = u.allow_web_search !== false;
    $("ap-edit-allow-files").checked = u.allow_file_upload !== false;

    const blockBtn = $("ap-edit-toggle-block");
    if (blockBtn) {
      blockBtn.textContent = u.is_blocked ? tr("admin.unblock_account") : tr("admin.block_account");
    }
    const resetPwBtn = $("ap-edit-reset-password");
    if (resetPwBtn) {
      resetPwBtn.disabled = Boolean(myId !== null && u.id === myId);
    }
    hideTempPasswordBox();
  }

  function hideTempPasswordBox() {
    const box = $("ap-temp-password-box");
    const valEl = $("ap-temp-password-value");
    if (valEl) valEl.textContent = "";
    if (box) box.classList.add("hidden");
  }

  async function openUserEditModal(userId) {
    try {
      const data = await apiJson(`/api/admin/users/${encodeURIComponent(userId)}`);
      if (!data.user) return;
      populateUserEditModal(data.user);
      $("ap-user-modal").classList.remove("hidden");
    } catch (err) {
      showToast((err && err.message) || tr("admin.err_load_user"), true);
    }
  }

  function closeUserEditModal() {
    hideTempPasswordBox();
    state.editingUser = null;
    const modal = $("ap-user-modal");
    if (modal) modal.classList.add("hidden");
  }

  async function revokeEditingUserSessions() {
    const target = state.editingUser;
    if (!target) return;
    const ok = window.confirm(
      tr("admin_page.user_sec.revoke_confirm", { username: target.username })
    );
    if (!ok) return;
    try {
      const data = await apiJson(
        `/api/admin/users/${encodeURIComponent(target.id)}/revoke-sessions`,
        { method: "POST" }
      );
      showToast(
        tr("admin_page.user_sec.revoke_ok", {
          username: target.username,
          count: Number(data.revoked_count || 0),
        })
      );
    } catch (err) {
      showToast((err && err.message) || tr("admin_page.load_err"), true);
    }
  }

  async function resetEditingUserPassword() {
    const target = state.editingUser;
    if (!target) return;
    const ok = window.confirm(
      tr("admin_page.user_sec.reset_pw_confirm", { username: target.username })
    );
    if (!ok) return;
    try {
      const data = await apiJson(
        `/api/admin/users/${encodeURIComponent(target.id)}/reset-password`,
        { method: "POST" }
      );
      const box = $("ap-temp-password-box");
      const valEl = $("ap-temp-password-value");
      if (valEl) valEl.textContent = String(data.temporary_password || "");
      if (box) box.classList.remove("hidden");
      showToast(tr("admin_page.user_sec.reset_pw_ok", { username: target.username }));
    } catch (err) {
      showToast((err && err.message) || tr("admin_page.load_err"), true);
    }
  }

  async function applyQuickSubscription(action) {
    const target = state.editingUser;
    if (!target) return;
    let body = {};
    let msg = tr("admin.toast_sub_updated");
    if (action === "plus7") {
      body = { extend_days: 7 };
      msg = tr("admin.toast_sub_plus7", { username: target.username });
    } else if (action === "plus30") {
      body = { extend_days: 30 };
      msg = tr("admin.toast_sub_plus30", { username: target.username });
    } else if (action === "plus365") {
      body = { extend_days: 365 };
      msg = tr("admin.toast_sub_plus365", { username: target.username });
    } else if (action === "permanent") {
      body = { permanent: true };
      msg = tr("admin.toast_sub_permanent", { username: target.username });
    } else if (action === "free") {
      body = { reset_to_free: true };
      msg = tr("admin.toast_sub_free", { username: target.username });
    }

    try {
      const data = await apiJson(`/api/admin/users/${encodeURIComponent(target.id)}`, {
        method: "PATCH",
        body: JSON.stringify(body),
      });
      if (data.user) populateUserEditModal(data.user);
      showToast(msg);
      loadUsers();
    } catch (err) {
      showToast((err && err.message) || tr("admin.err_update_sub"), true);
    }
  }

  async function submitUserEditForm(event) {
    event.preventDefault();
    const target = state.editingUser;
    if (!target) return;

    const parseOptionalLimit = (inputId) => {
      const inputEl = $(inputId);
      if (!inputEl) return undefined;
      const raw = inputEl.value.trim();
      if (raw === "") return null;
      const val = Number.parseInt(raw, 10);
      if (!Number.isFinite(val) || val < -1 || val > 100000) {
        throw new Error("invalid_custom_limit");
      }
      return val;
    };

    const customModelLimitsPayload = {};
    try {
      const mapping = [
        ["ap-edit-custom-lite", "ilkor-1.5-flash-lite"],
        ["ap-edit-custom-flash", "ilkor-flash"],
        ["ap-edit-custom-pro", "ilkor-pro"],
        ["ap-edit-custom-lite-10", "ilkor-flash-lite"],
        ["ap-edit-custom-vision", "ilkor-vision"],
      ];
      mapping.forEach(([inputId, mid]) => {
        const val = parseOptionalLimit(inputId);
        if (val !== undefined && val !== null) customModelLimitsPayload[mid] = val;
      });
    } catch {
      showToast(tr("admin.err_custom_limits_int"), true);
      return;
    }

    const chosenPlan = $("ap-edit-plan").value;
    const chosenExpires =
      chosenPlan === "pro" ? fromDatetimeLocalValue($("ap-edit-expires").value) : null;

    const allowProEl = $("ap-edit-allow-pro");
    const allowProChecked = Boolean(allowProEl && allowProEl.checked);
    const initialProChecked = allowProEl && allowProEl.dataset.initialChecked === "1";
    let allowProPayload;
    if (!allowProChecked) {
      allowProPayload = false;
    } else if (target.allow_pro === null && initialProChecked) {
      allowProPayload = null;
    } else if (target.allow_pro === false && chosenPlan === "free") {
      allowProPayload = null;
    } else {
      allowProPayload = true;
    }

    const payload = {
      plan: chosenPlan,
      subscription_expires_at: chosenExpires,
      role: $("ap-edit-role").value,
      email: ($("ap-edit-email").value || "").trim() || null,
      custom_daily_limit: null,
      custom_model_limits: customModelLimitsPayload,
      allow_pro: allowProPayload,
      allow_web_search: $("ap-edit-allow-search").checked,
      allow_file_upload: $("ap-edit-allow-files").checked,
    };

    try {
      const data = await apiJson(`/api/admin/users/${encodeURIComponent(target.id)}`, {
        method: "PATCH",
        body: JSON.stringify(payload),
      });
      if (data.user) populateUserEditModal(data.user);
      showToast(tr("admin.toast_user_saved", { username: target.username }));
      loadUsers();
    } catch (err) {
      showToast((err && err.message) || tr("admin.err_save_user"), true);
    }
  }

  async function resetEditingUserQuota() {
    const target = state.editingUser;
    if (!target) return;
    try {
      const data = await apiJson(`/api/admin/users/${encodeURIComponent(target.id)}/reset-quota`, {
        method: "POST",
      });
      if (data.user) populateUserEditModal(data.user);
      showToast(tr("admin.toast_user_reset", { username: target.username }));
      loadUsers();
    } catch (err) {
      showToast((err && err.message) || tr("admin.err_reset_user"), true);
    }
  }

  async function toggleEditingUserBlock() {
    const target = state.editingUser;
    if (!target) return;
    const nextBlocked = !target.is_blocked;
    try {
      const data = await apiJson(`/api/admin/users/${encodeURIComponent(target.id)}`, {
        method: "PATCH",
        body: JSON.stringify({ is_blocked: nextBlocked }),
      });
      if (data.user) populateUserEditModal(data.user);
      showToast(
        nextBlocked
          ? tr("admin.toast_user_blocked", { username: target.username })
          : tr("admin.toast_user_unblocked", { username: target.username })
      );
      loadUsers();
    } catch (err) {
      showToast((err && err.message) || tr("admin.err_toggle_block"), true);
    }
  }

  /* ========================================================================
   * ВКЛАДКА 3: ПРОМОКОДЫ И ГЛОБАЛЬНЫЕ ЛИМИТЫ (10 ПОМОДЕЛЬНЫХ ПОЛЕЙ)
   * ======================================================================== */
  function populateLimitsForm(limits) {
    if (!limits) return;
    const glModels = limits.models || limits.model_limits || {};
    const freeM = glModels.free || {};
    const proM = glModels.pro || {};
    const setVal = (id, v) => {
      const node = $(id);
      if (node && v !== undefined && v !== null) node.value = String(v);
    };
    setVal("ap-limit-free-lite", freeM["ilkor-1.5-flash-lite"] ?? 100);
    setVal("ap-limit-free-flash", freeM["ilkor-flash"] ?? limits.free ?? 20);
    setVal("ap-limit-free-pro", freeM["ilkor-pro"] ?? 2);
    setVal("ap-limit-free-lite-10", freeM["ilkor-flash-lite"] ?? 60);
    setVal("ap-limit-free-vision", freeM["ilkor-vision"] ?? 20);

    setVal("ap-limit-pro-lite", proM["ilkor-1.5-flash-lite"] ?? -1);
    setVal("ap-limit-pro-flash", proM["ilkor-flash"] ?? limits.pro ?? 120);
    setVal("ap-limit-pro-pro", proM["ilkor-pro"] ?? 40);
    setVal("ap-limit-pro-lite-10", proM["ilkor-flash-lite"] ?? 300);
    setVal("ap-limit-pro-vision", proM["ilkor-vision"] ?? 120);
  }

  async function loadLimitsAndPromos() {
    try {
      const [overview, promosRes, portalRes] = await Promise.all([
        apiJson("/api/admin/overview"),
        apiJson("/api/admin/promos"),
        apiJson("/api/admin/settings/portal"),
      ]);
      state.overviewData = overview;
      if (overview && overview.global_limits) populateLimitsForm(overview.global_limits);
      state.promosData = promosRes.promos || [];
      renderPromosTable();
      if (portalRes && portalRes.settings) populatePortalSettingsForm(portalRes.settings);
    } catch (err) {
      showToast((err && err.message) || tr("admin.err_load_promos"), true);
    }
  }

  function populatePortalSettingsForm(settings) {
    if (!settings) return;
    const regEl = $("ap-portal-reg-enabled");
    const banEl = $("ap-portal-banner");
    if (regEl) regEl.checked = settings.registration_enabled !== false;
    if (banEl) banEl.value = String(settings.announcement_banner || "");
  }

  async function submitPortalSettingsForm(event) {
    event.preventDefault();
    const regEl = $("ap-portal-reg-enabled");
    const banEl = $("ap-portal-banner");
    const payload = {
      registration_enabled: regEl ? Boolean(regEl.checked) : true,
      announcement_banner: banEl ? banEl.value.trim() : "",
    };
    try {
      const data = await apiJson("/api/admin/settings/portal", {
        method: "PATCH",
        body: JSON.stringify(payload),
      });
      if (data && data.settings) populatePortalSettingsForm(data.settings);
      showToast(tr("admin_page.portal.saved_ok"));
    } catch (err) {
      showToast((err && err.message) || tr("admin_page.load_err"), true);
    }
  }

  async function submitLimitsForm(event) {
    event.preventDefault();
    const fields = [
      ["ap-limit-free-lite", "free", "ilkor-1.5-flash-lite"],
      ["ap-limit-free-flash", "free", "ilkor-flash"],
      ["ap-limit-free-pro", "free", "ilkor-pro"],
      ["ap-limit-free-lite-10", "free", "ilkor-flash-lite"],
      ["ap-limit-free-vision", "free", "ilkor-vision"],
      ["ap-limit-pro-lite", "pro", "ilkor-1.5-flash-lite"],
      ["ap-limit-pro-flash", "pro", "ilkor-flash"],
      ["ap-limit-pro-pro", "pro", "ilkor-pro"],
      ["ap-limit-pro-lite-10", "pro", "ilkor-flash-lite"],
      ["ap-limit-pro-vision", "pro", "ilkor-vision"],
    ];
    const modelLimits = { free: {}, pro: {} };
    for (const [id, tier, mid] of fields) {
      const node = $(id);
      if (!node) continue;
      const val = Number.parseInt(node.value.trim(), 10);
      if (!Number.isFinite(val) || val < -1 || val > 100000) {
        showToast(tr("admin.err_limits_int"), true);
        return;
      }
      modelLimits[tier][mid] = val;
    }
    try {
      await apiJson("/api/admin/settings/limits", {
        method: "PATCH",
        body: JSON.stringify({ model_limits: modelLimits }),
      });
      showToast(tr("admin.toast_limits_updated"));
      loadLimitsAndPromos();
    } catch (err) {
      showToast((err && err.message) || tr("admin.err_save_limits"), true);
    }
  }

  function generateRandomPromoCode() {
    const alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789";
    const chunk = (len) => {
      let out = "";
      for (let i = 0; i < len; i += 1) {
        out += alphabet[Math.floor(Math.random() * alphabet.length)];
      }
      return out;
    };
    const input = $("ap-promo-code");
    if (input) input.value = `ILKOR-${chunk(4)}-${chunk(4)}`;
  }

  function classifyPromo(p) {
    if (p.is_active === true) return "active";
    if (p.is_expired === true) return "expired";
    if (p.is_active === false) return "exhausted";
    const now = Date.now();
    const isExpired = Boolean(p.expires_at && Date.parse(p.expires_at) <= now);
    const isExhausted = Number(p.used_count || 0) >= Number(p.max_uses || 1);
    if (isExpired) return "expired";
    if (isExhausted) return "exhausted";
    return "active";
  }

  function renderPromosTable() {
    const tbody = $("ap-promos-tbody");
    if (!tbody) return;
    clearNode(tbody);

    const filterVal = ($("ap-promos-filter") && $("ap-promos-filter").value) || "all";
    const filtered = state.promosData.filter((p) => {
      if (filterVal === "all") return true;
      return classifyPromo(p) === filterVal;
    });

    if (!filtered.length) {
      const trEl = document.createElement("tr");
      const td = document.createElement("td");
      td.colSpan = 7;
      td.textContent = tr("admin.promos_empty");
      trEl.appendChild(td);
      tbody.appendChild(trEl);
      return;
    }

    filtered.forEach((p) => {
      const trEl = document.createElement("tr");
      const pStatus = classifyPromo(p);

      const tdCode = document.createElement("td");
      const codeStrong = document.createElement("strong");
      codeStrong.textContent = String(p.code || "");
      tdCode.appendChild(codeStrong);

      const tdPlan = document.createElement("td");
      const planBadge = document.createElement("span");
      planBadge.className = `admin-badge-pill ${p.plan === "pro" ? "is-pro" : ""}`;
      planBadge.textContent = String(p.plan || "pro").toUpperCase();
      tdPlan.appendChild(planBadge);

      const tdStatus = document.createElement("td");
      const stBadge = document.createElement("span");
      stBadge.className = `admin-badge-pill ${pStatus === "active" ? "is-active" : "is-blocked"}`;
      stBadge.textContent =
        pStatus === "active"
          ? tr("admin.promo_status_active")
          : pStatus === "expired"
          ? tr("admin.promo_status_expired")
          : tr("admin.promo_status_exhausted");
      tdStatus.appendChild(stBadge);

      const tdDur = document.createElement("td");
      tdDur.textContent = p.duration_days
        ? tr("admin_page.days_unit", { n: p.duration_days })
        : tr("admin_page.forever");

      const tdUses = document.createElement("td");
      tdUses.textContent = `${p.used_count ?? 0} / ${p.max_uses ?? 1}`;

      const tdExp = document.createElement("td");
      tdExp.textContent = p.expires_at ? formatDateTime(p.expires_at) : "—";

      const tdAct = document.createElement("td");
      const actWrap = document.createElement("div");
      actWrap.className = "admin-row-actions-inline";

      const copyBtn = document.createElement("button");
      copyBtn.type = "button";
      copyBtn.className = "admin-btn admin-btn-secondary admin-btn-sm";
      copyBtn.textContent = tr("admin.copy");
      copyBtn.addEventListener("click", async () => {
        const ok = await copyToClipboard(p.code);
        showToast(
          ok
            ? tr("admin.toast_promo_copied", { code: p.code })
            : tr("admin.toast_promo_copy_err"),
          !ok
        );
      });

      const delBtn = document.createElement("button");
      delBtn.type = "button";
      delBtn.className = "admin-btn admin-btn-danger admin-btn-sm";
      delBtn.textContent = tr("admin.delete");
      delBtn.addEventListener("click", () => deletePromo(p));

      actWrap.appendChild(copyBtn);
      actWrap.appendChild(delBtn);
      tdAct.appendChild(actWrap);

      trEl.appendChild(tdCode);
      trEl.appendChild(tdPlan);
      trEl.appendChild(tdStatus);
      trEl.appendChild(tdDur);
      trEl.appendChild(tdUses);
      trEl.appendChild(tdExp);
      trEl.appendChild(tdAct);
      tbody.appendChild(trEl);
    });
  }

  async function submitCreatePromo(event) {
    event.preventDefault();
    const codeRaw = ($("ap-promo-code").value || "").trim();
    const daysRaw = ($("ap-promo-days").value || "").trim();
    const maxUses = Number.parseInt(($("ap-promo-uses").value || "1").trim(), 10);
    const expiresIso = fromDatetimeLocalValue($("ap-promo-expires").value);

    const payload = {
      code: codeRaw || null,
      plan: $("ap-promo-plan").value || "pro",
      duration_days: daysRaw === "" ? null : Number.parseInt(daysRaw, 10),
      max_uses: Number.isFinite(maxUses) ? maxUses : 1,
      expires_at: expiresIso,
    };
    try {
      const data = await apiJson("/api/admin/promos", {
        method: "POST",
        body: JSON.stringify(payload),
      });
      $("ap-promo-code").value = "";
      $("ap-promo-expires").value = "";
      showToast(tr("admin.toast_promo_created", { code: data.promo.code }));
      loadLimitsAndPromos();
    } catch (err) {
      showToast((err && err.message) || tr("admin.err_create_promo"), true);
    }
  }

  async function deletePromo(p) {
    const ok = window.confirm(tr("admin_page.promo_delete_confirm", { code: p.code || "" }));
    if (!ok) return;
    try {
      await apiJson(`/api/admin/promos/${encodeURIComponent(p.id)}`, { method: "DELETE" });
      showToast(tr("admin.toast_promo_deleted", { code: p.code }));
      loadLimitsAndPromos();
    } catch (err) {
      showToast((err && err.message) || tr("admin.err_del_promo"), true);
    }
  }

  /* ========================================================================
   * ВКЛАДКА 4: ЛОГИ АДМИНОВ И СОБЫТИЯ БЕЗОПАСНОСТИ
   * ======================================================================== */
  function formatAdminLogActionLabel(action) {
    const code = String(action || "").trim();
    const key = `admin.logs_action_${code}`;
    const translated = tr(key);
    return translated !== key ? translated : code || "—";
  }

  function formatAdminLogDetails(details) {
    if (details === null || details === undefined || details === "") return "—";
    if (typeof details === "string") return details;
    if (typeof details === "object") {
      const parts = [];
      if (details.username) parts.push(`@${details.username}`);
      if (details.code) parts.push(String(details.code));
      if (details.changes && typeof details.changes === "object") {
        Object.entries(details.changes).forEach(([field, val]) => {
          if (val && typeof val === "object" && ("from" in val || "to" in val)) {
            parts.push(`${field}: ${JSON.stringify(val.from)} -> ${JSON.stringify(val.to)}`);
          } else {
            parts.push(`${field}: ${JSON.stringify(val)}`);
          }
        });
      } else if ("from" in details && "to" in details) {
        parts.push(`${JSON.stringify(details.from)} -> ${JSON.stringify(details.to)}`);
      } else {
        Object.entries(details).forEach(([k, v]) => {
          if (k === "username" || k === "code" || v === null || v === undefined) return;
          parts.push(`${k}: ${typeof v === "object" ? JSON.stringify(v) : String(v)}`);
        });
      }
      return parts.length > 0 ? parts.join(" · ") : JSON.stringify(details);
    }
    return String(details);
  }

  function switchLogsSubtab(tab) {
    state.logsTab = tab === "security" ? "security" : "audit";
    document.querySelectorAll(".admin-subtab-btn[data-logs-tab]").forEach((btn) => {
      btn.classList.toggle("active", btn.dataset.logsTab === state.logsTab);
    });
    const auditPanel = $("ap-logs-audit-panel");
    const secPanel = $("ap-logs-security-panel");
    if (auditPanel) auditPanel.classList.toggle("hidden", state.logsTab !== "audit");
    if (secPanel) secPanel.classList.toggle("hidden", state.logsTab !== "security");

    if (state.logsTab === "security") {
      loadSecurityEvents();
    } else {
      loadAuditLogs();
    }
  }

  async function loadAuditLogs() {
    const params = new URLSearchParams();
    const q = ($("ap-audit-search") && $("ap-audit-search").value || "").trim();
    const action = ($("ap-audit-action") && $("ap-audit-action").value) || "";
    if (q) params.set("q", q);
    if (action) params.set("action", action);
    params.set("limit", String(PAGE_SIZE));
    params.set("offset", String(state.auditOffset));

    try {
      const data = await apiJson(`/api/admin/logs?${params.toString()}`);
      state.auditTotal = Number(data.total || 0);
      renderAuditLogsTable(data.logs || []);
      updatePaginationUI("ap-audit-page-info", "ap-audit-prev", "ap-audit-next", state.auditOffset, (data.logs || []).length, state.auditTotal);
    } catch (err) {
      showToast((err && err.message) || tr("admin.logs_err_load"), true);
    }
  }

  function renderAuditLogsTable(logs) {
    const tbody = $("ap-audit-tbody");
    if (!tbody) return;
    clearNode(tbody);

    if (!logs.length) {
      const trEl = document.createElement("tr");
      const td = document.createElement("td");
      td.colSpan = 6;
      td.textContent = tr("admin.logs_empty");
      trEl.appendChild(td);
      tbody.appendChild(trEl);
      return;
    }

    logs.forEach((log) => {
      const trEl = document.createElement("tr");

      const tdTime = document.createElement("td");
      tdTime.textContent = formatDateTime(log.created_at);

      const tdAdmin = document.createElement("td");
      tdAdmin.textContent = String(log.admin_username || "system");

      const tdAction = document.createElement("td");
      const badge = document.createElement("span");
      badge.className = "admin-badge-pill";
      badge.textContent = formatAdminLogActionLabel(log.action);
      tdAction.appendChild(badge);

      const tdTarget = document.createElement("td");
      const tType = String(log.target_type || "").trim();
      const tId = log.target_id !== null && log.target_id !== undefined ? String(log.target_id) : "";
      tdTarget.textContent = tType && tId ? `${tType}:${tId}` : tType || tId || "—";

      const tdDetails = document.createElement("td");
      tdDetails.className = "admin-details-cell";
      const detailsStr = formatAdminLogDetails(log.details);
      tdDetails.textContent = detailsStr;
      tdDetails.title = detailsStr;

      const tdIp = document.createElement("td");
      tdIp.textContent = String(log.ip || "—");

      trEl.appendChild(tdTime);
      trEl.appendChild(tdAdmin);
      trEl.appendChild(tdAction);
      trEl.appendChild(tdTarget);
      trEl.appendChild(tdDetails);
      trEl.appendChild(tdIp);
      tbody.appendChild(trEl);
    });
  }

  async function loadSecurityEvents() {
    const params = new URLSearchParams();
    const q = ($("ap-sec-search") && $("ap-sec-search").value || "").trim();
    const eventType = ($("ap-sec-type") && $("ap-sec-type").value) || "all";
    if (q) params.set("q", q);
    if (eventType && eventType !== "all") params.set("event_type", eventType);
    params.set("limit", String(PAGE_SIZE));
    params.set("offset", String(state.secOffset));

    try {
      const data = await apiJson(`/api/admin/security-events?${params.toString()}`);
      state.secTotal = Number(data.total || 0);
      renderSecurityEventsTable(data.events || []);
      updatePaginationUI("ap-sec-page-info", "ap-sec-prev", "ap-sec-next", state.secOffset, (data.events || []).length, state.secTotal);
    } catch (err) {
      showToast((err && err.message) || tr("admin_page.load_err"), true);
    }
  }

  function renderSecurityEventsTable(events) {
    const tbody = $("ap-sec-tbody");
    if (!tbody) return;
    clearNode(tbody);

    if (!events.length) {
      const trEl = document.createElement("tr");
      const td = document.createElement("td");
      td.colSpan = 5;
      td.textContent = tr("admin_page.no_data");
      trEl.appendChild(td);
      tbody.appendChild(trEl);
      return;
    }

    events.forEach((ev) => {
      const trEl = document.createElement("tr");
      const cells = [
        formatDateTime(ev.created_at),
        String(ev.username || `#${ev.user_id}`),
        String(ev.event_type || ""),
        String(ev.device_label || tr("admin.device_unknown")),
        String(ev.ip_address || "—"),
      ];
      cells.forEach((val) => {
        const td = document.createElement("td");
        td.textContent = val;
        trEl.appendChild(td);
      });
      tbody.appendChild(trEl);
    });
  }

  function updatePaginationUI(infoId, prevId, nextId, offset, count, total) {
    const info = $(infoId);
    const prev = $(prevId);
    const next = $(nextId);
    if (info) {
      const from = total === 0 ? 0 : offset + 1;
      const to = Math.min(total, offset + count);
      info.textContent = tr("admin_page.page_showing", { from, to, total });
    }
    if (prev) prev.disabled = offset <= 0;
    if (next) next.disabled = offset + count >= total;
  }

  /* ========================================================================
   * СОБЫТИЯ И СТАРТ ПРИЛОЖЕНИЯ
   * ======================================================================== */
  function bindEvents() {
    document.querySelectorAll(".admin-nav-btn[data-admin-section]").forEach((btn) => {
      btn.addEventListener("click", () => switchSection(btn.dataset.adminSection));
    });

    document.querySelectorAll(".admin-period-btn[data-days]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const days = Number.parseInt(btn.dataset.days, 10) || 14;
        state.days = days;
        document.querySelectorAll(".admin-period-btn[data-days]").forEach((b) => {
          b.classList.toggle("active", b === btn);
        });
        loadOverviewAndAnalytics();
      });
    });

    if ($("ap-export-feedback-btn")) {
      $("ap-export-feedback-btn").addEventListener("click", exportFeedbackDataset);
    }
    if ($("ap-refresh-btn")) {
      $("ap-refresh-btn").addEventListener("click", () => {
        loadSectionData(state.section);
        pollLiveHealth();
      });
    }
    if ($("ap-mon-refresh-btn")) {
      $("ap-mon-refresh-btn").addEventListener("click", () => {
        loadMonitoring();
        loadMonitoringLogs();
      });
    }
    if ($("ap-mon-log-level")) {
      $("ap-mon-log-level").addEventListener("change", () => loadMonitoringLogs());
    }
    if ($("ap-mon-logs-refresh-btn")) {
      $("ap-mon-logs-refresh-btn").addEventListener("click", () => loadMonitoringLogs());
    }

    // Feedback filters & pagination
    const reloadFeedbackFromStart = () => {
      state.fbOffset = 0;
      loadFeedbackList();
    };
    const debouncedFeedback = debounce(reloadFeedbackFromStart, 250);
    if ($("ap-fb-rating")) $("ap-fb-rating").addEventListener("change", reloadFeedbackFromStart);
    if ($("ap-fb-model")) $("ap-fb-model").addEventListener("change", reloadFeedbackFromStart);
    if ($("ap-fb-device")) $("ap-fb-device").addEventListener("change", reloadFeedbackFromStart);
    if ($("ap-fb-reasoning")) $("ap-fb-reasoning").addEventListener("change", reloadFeedbackFromStart);
    if ($("ap-fb-search")) $("ap-fb-search").addEventListener("input", debouncedFeedback);
    if ($("ap-fb-refresh-btn")) $("ap-fb-refresh-btn").addEventListener("click", () => loadFeedbackList());
    if ($("ap-fb-prev")) {
      $("ap-fb-prev").addEventListener("click", () => {
        state.fbOffset = Math.max(0, state.fbOffset - PAGE_SIZE);
        loadFeedbackList();
      });
    }
    if ($("ap-fb-next")) {
      $("ap-fb-next").addEventListener("click", () => {
        if (state.fbOffset + PAGE_SIZE < state.fbTotal) {
          state.fbOffset += PAGE_SIZE;
          loadFeedbackList();
        }
      });
    }

    // Users filters & pagination
    const reloadUsersFromStart = () => {
      state.usersOffset = 0;
      loadUsers();
    };
    const debouncedUsers = debounce(reloadUsersFromStart, 250);
    if ($("ap-users-search")) $("ap-users-search").addEventListener("input", debouncedUsers);
    ["ap-users-plan", "ap-users-status", "ap-users-role", "ap-users-sort"].forEach((id) => {
      if ($(id)) $(id).addEventListener("change", reloadUsersFromStart);
    });
    if ($("ap-users-prev")) {
      $("ap-users-prev").addEventListener("click", () => {
        state.usersOffset = Math.max(0, state.usersOffset - PAGE_SIZE);
        loadUsers();
      });
    }
    if ($("ap-users-next")) {
      $("ap-users-next").addEventListener("click", () => {
        if (state.usersOffset + PAGE_SIZE < state.usersTotal) {
          state.usersOffset += PAGE_SIZE;
          loadUsers();
        }
      });
    }

    // User Edit Modal
    if ($("ap-user-modal-close")) $("ap-user-modal-close").addEventListener("click", closeUserEditModal);
    if ($("ap-user-modal-cancel")) $("ap-user-modal-cancel").addEventListener("click", closeUserEditModal);
    if ($("ap-user-modal-form")) $("ap-user-modal-form").addEventListener("submit", submitUserEditForm);
    if ($("ap-edit-reset-quota")) $("ap-edit-reset-quota").addEventListener("click", resetEditingUserQuota);
    if ($("ap-edit-toggle-block")) $("ap-edit-toggle-block").addEventListener("click", toggleEditingUserBlock);
    if ($("ap-edit-revoke-sessions")) $("ap-edit-revoke-sessions").addEventListener("click", revokeEditingUserSessions);
    if ($("ap-edit-reset-password")) $("ap-edit-reset-password").addEventListener("click", resetEditingUserPassword);
    if ($("ap-temp-password-copy")) {
      $("ap-temp-password-copy").addEventListener("click", async () => {
        const val = ($("ap-temp-password-value") && $("ap-temp-password-value").textContent) || "";
        if (!val) return;
        const ok = await copyToClipboard(val);
        showToast(ok ? tr("admin_page.user_sec.temp_pw_copied") : tr("admin.toast_promo_copy_err"), !ok);
      });
    }
    document.querySelectorAll("[data-ap-quick-sub]").forEach((btn) => {
      btn.addEventListener("click", () => applyQuickSubscription(btn.dataset.apQuickSub));
    });
    if ($("ap-user-modal")) {
      $("ap-user-modal").addEventListener("click", (e) => {
        if (e.target === $("ap-user-modal")) closeUserEditModal();
      });
    }

    // Promos, Limits & Portal Settings
    if ($("ap-portal-settings-form")) $("ap-portal-settings-form").addEventListener("submit", submitPortalSettingsForm);
    if ($("ap-limits-form")) $("ap-limits-form").addEventListener("submit", submitLimitsForm);
    if ($("ap-promo-gen-btn")) $("ap-promo-gen-btn").addEventListener("click", generateRandomPromoCode);
    if ($("ap-promo-create-form")) $("ap-promo-create-form").addEventListener("submit", submitCreatePromo);
    if ($("ap-promos-filter")) $("ap-promos-filter").addEventListener("change", renderPromosTable);

    // Logs & Security Events
    document.querySelectorAll(".admin-subtab-btn[data-logs-tab]").forEach((btn) => {
      btn.addEventListener("click", () => switchLogsSubtab(btn.dataset.logsTab));
    });
    const debouncedAudit = debounce(() => {
      state.auditOffset = 0;
      loadAuditLogs();
    }, 250);
    if ($("ap-audit-search")) $("ap-audit-search").addEventListener("input", debouncedAudit);
    if ($("ap-audit-action")) {
      $("ap-audit-action").addEventListener("change", () => {
        state.auditOffset = 0;
        loadAuditLogs();
      });
    }
    if ($("ap-audit-refresh-btn")) {
      $("ap-audit-refresh-btn").addEventListener("click", () => loadAuditLogs());
    }
    if ($("ap-audit-prev")) {
      $("ap-audit-prev").addEventListener("click", () => {
        state.auditOffset = Math.max(0, state.auditOffset - PAGE_SIZE);
        loadAuditLogs();
      });
    }
    if ($("ap-audit-next")) {
      $("ap-audit-next").addEventListener("click", () => {
        if (state.auditOffset + PAGE_SIZE < state.auditTotal) {
          state.auditOffset += PAGE_SIZE;
          loadAuditLogs();
        }
      });
    }

    const debouncedSec = debounce(() => {
      state.secOffset = 0;
      loadSecurityEvents();
    }, 250);
    if ($("ap-sec-search")) $("ap-sec-search").addEventListener("input", debouncedSec);
    if ($("ap-sec-type")) {
      $("ap-sec-type").addEventListener("change", () => {
        state.secOffset = 0;
        loadSecurityEvents();
      });
    }
    if ($("ap-sec-prev")) {
      $("ap-sec-prev").addEventListener("click", () => {
        state.secOffset = Math.max(0, state.secOffset - PAGE_SIZE);
        loadSecurityEvents();
      });
    }
    if ($("ap-sec-next")) {
      $("ap-sec-next").addEventListener("click", () => {
        if (state.secOffset + PAGE_SIZE < state.secTotal) {
          state.secOffset += PAGE_SIZE;
          loadSecurityEvents();
        }
      });
    }

    // Pause/resume live polling based on tab visibility & cleanup on unload
    document.addEventListener("visibilitychange", syncLiveMonitorState);
    window.addEventListener("beforeunload", stopLiveMonitor);
    window.addEventListener("hashchange", () => {
      const hashSection = (window.location.hash || "").replace(/^#/, "");
      if (VALID_SECTIONS.has(hashSection) && hashSection !== state.section) {
        switchSection(hashSection, { updateHash: false });
      }
    });
  }

  async function bootstrap() {
    const savedTheme = document.documentElement.getAttribute("data-theme") || "cream";
    applyTheme(savedTheme);
    if (typeof window.applyTranslations === "function") {
      window.applyTranslations(document);
    }

    bindEvents();

    try {
      const me = await apiJson("/api/auth/me");
      const user = me && me.user;
      if (!user || user.role !== "admin") {
        window.location.href = "/";
        return;
      }
      state.currentUser = user;
      const badgeName = $("ap-admin-username");
      if (badgeName) badgeName.textContent = String(user.username || "admin");
    } catch {
      return;
    }

    const initialHash = (window.location.hash || "").replace(/^#/, "");
    switchSection(VALID_SECTIONS.has(initialHash) ? initialHash : "overview", { updateHash: false });
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", bootstrap);
  } else {
    bootstrap();
  }
})();
