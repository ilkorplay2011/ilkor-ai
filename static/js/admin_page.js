/* ============================================================================
 * ОТДЕЛЬНАЯ СТРАНИЦА АДМИН-ПАНЕЛИ И АНАЛИТИКИ (/admin)
 * Безопасный рендер (textContent / DOM API / SVG NS), 7 тем, i18n (en/ru/ka)
 * ============================================================================ */
(function () {
  "use strict";

  const VALID_THEMES = new Set(["cream", "light", "dark", "midnight", "emerald", "nordic", "amethyst"]);
  const VALID_SECTIONS = new Set(["overview", "users", "promos", "logs"]);
  const PAGE_SIZE = 25;
  const LIVE_POLL_MS = 5000;
  const SVG_NS = "http://www.w3.org/2000/svg";

  const state = {
    section: "overview",
    days: 14,
    logsTab: "audit",
    usersOffset: 0,
    usersTotal: 0,
    auditOffset: 0,
    auditTotal: 0,
    secOffset: 0,
    secTotal: 0,
    overviewData: null,
    analyticsData: null,
    promosData: [],
    liveTimer: null,
    loadedSections: new Set(),
    editingUser: null,
  };

  function tr(key, vars) {
    if (typeof window.t === "function") return window.t(key, vars);
    return key;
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

  function debounce(fn, delayMs) {
    let timer = null;
    return function debounced(...args) {
      if (timer) window.clearTimeout(timer);
      timer = window.setTimeout(() => fn.apply(this, args), delayMs);
    };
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
      const err = new Error(data.detail || `HTTP ${resp.status}`);
      err.status = resp.status;
      err.errorCode = data.error_code || "";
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
    try {
      localStorage.setItem("ilkor_theme", next);
      localStorage.setItem("ilkor_ai_theme_v1", next);
    } catch {
      // Ignore storage errors
    }
    const sel = $("ap-theme-select");
    if (sel && sel.value !== next) sel.value = next;
  }

  function applyLanguage(lang) {
    if (typeof window.setLang === "function") {
      window.setLang(lang);
    }
    if (typeof window.applyTranslations === "function") {
      window.applyTranslations(document);
    }
    const sel = $("ap-lang-select");
    const activeLang = typeof window.getLang === "function" ? window.getLang() : "en";
    if (sel && sel.value !== activeLang) sel.value = activeLang;
    updateSectionHeading();
    if (state.analyticsData) renderAnalytics(state.analyticsData);
    if (state.overviewData) renderOverview(state.overviewData);
    if (state.promosData.length) renderPromosTable();
  }

  function updateSectionHeading() {
    const heading = $("admin-page-heading");
    if (!heading) return;
    const keyMap = {
      overview: "admin_page.nav_overview",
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
    state.loadedSections.add(sectionName);
  }

  /* ========================================================================
   * LIVE-МОНИТОРИНГ (/api/health — ТОЛЬКО НА OVERVIEW + VISIBLE)
   * ======================================================================== */
  function renderLiveHealth(data) {
    const genEl = $("ap-live-generations");
    const bgEl = $("ap-live-bg-tasks");
    const genDot = $("ap-live-gen-dot");
    const bgDot = $("ap-live-bg-dot");
    const activeGen = Number(data && data.active_generations) || 0;
    const bgTasks = Number(data && data.bg_tasks_count) || 0;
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
  }

  function syncLiveMonitorState() {
    const shouldRun = state.section === "overview" && document.visibilityState === "visible";
    if (!shouldRun) {
      stopLiveMonitor();
      return;
    }
    if (!state.liveTimer) {
      pollLiveHealth();
      state.liveTimer = window.setInterval(pollLiveHealth, LIVE_POLL_MS);
    }
  }

  /* ========================================================================
   * ВКЛАДКА 1: ОБЗОР И АНАЛИТИКА (KPI + INLINE SVG ГРАФИКИ + FEEDBACK)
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
      showToast((err && err.message) || tr("admin_page.load_err"), true);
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

    const modelsBox = $("ap-ollama-models");
    if (modelsBox) {
      clearNode(modelsBox);
      const models = (overview && overview.ollama && overview.ollama.models) || {};
      Object.values(models).forEach((m) => {
        const pill = document.createElement("span");
        pill.className = `admin-engine-pill ${m.online ? "online" : "offline"}`;
        const dot = document.createElement("span");
        dot.className = `admin-status-dot ${m.online ? "online" : "offline"}`;
        const label = document.createElement("span");
        label.textContent = `${m.name || m.id}`;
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

    // Horizontal grid lines (0, 50%, 100%)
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
      nameEl.textContent = String(item.model_id || "unknown");

      const track = document.createElement("div");
      track.className = "admin-bar-track";
      const fill = document.createElement("div");
      fill.className = "admin-bar-fill";
      fill.style.width = `${Math.max(2, Math.min(100, Number(item.share_pct || 0)))}%`;
      track.appendChild(fill);

      const valEl = document.createElement("span");
      valEl.textContent = `${item.requests} (${item.share_pct}%)`;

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
      rateBadge.textContent = total > 0 ? `${rate}% 👍` : "—";
    }

    if (total <= 0) {
      const empty = document.createElement("p");
      empty.className = "admin-page-info";
      empty.textContent = tr("admin_page.no_data");
      box.appendChild(empty);
      return;
    }

    const summaryLine = document.createElement("div");
    summaryLine.className = "admin-page-info";
    summaryLine.textContent = `${tr("admin_page.feedback_total")}: ${total} (👍 ${up} / 👎 ${down})`;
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
      val.textContent = `👍${mUp} 👎${mDown}`;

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
      if (resp.status === 404) {
        showToast(tr("admin.export_feedback_empty"), true);
        return;
      }
      if (!resp.ok) {
        showToast(tr("admin.export_feedback_err"), true);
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
   * ВКЛАДКА 2: ПОЛЬЗОВАТЕЛИ (ФИЛЬТРЫ, ПАГИНАЦИЯ, МОДАЛКА РЕДАКТИРОВАНИЯ)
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
      showToast((err && err.message) || tr("admin_page.load_err"), true);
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
      td.textContent = tr("admin_page.no_data");
      trEl.appendChild(td);
      tbody.appendChild(trEl);
      return;
    }

    users.forEach((u) => {
      const trEl = document.createElement("tr");
      const stats = u.stats || {};

      const tdUser = document.createElement("td");
      tdUser.textContent = u.email ? `${u.username} (${u.email})` : String(u.username || "");

      const tdRole = document.createElement("td");
      tdRole.textContent = String(u.role || "user").toUpperCase();

      const tdPlan = document.createElement("td");
      tdPlan.textContent = String(u.plan || "free").toUpperCase();

      const tdUsage = document.createElement("td");
      tdUsage.textContent = `${stats.messages_today ?? 0} / ${stats.total_messages ?? 0}`;

      const tdActive = document.createElement("td");
      tdActive.textContent = formatDateTime(stats.last_active_at || u.last_active_at || u.created_at);

      const tdStatus = document.createElement("td");
      tdStatus.textContent = u.is_blocked ? tr("admin_page.status_blocked") : tr("admin_page.status_active");

      const tdActions = document.createElement("td");
      const editBtn = document.createElement("button");
      editBtn.type = "button";
      editBtn.className = "admin-btn admin-btn-secondary admin-btn-sm";
      editBtn.textContent = tr("admin_page.edit_btn");
      editBtn.addEventListener("click", () => openUserEditModal(u.id));
      tdActions.appendChild(editBtn);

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

  async function openUserEditModal(userId) {
    try {
      const data = await apiJson(`/api/admin/users/${encodeURIComponent(userId)}`);
      const u = data.user;
      if (!u) return;
      state.editingUser = u;

      $("ap-edit-user-id").value = String(u.id);
      $("ap-user-modal-title").textContent = `${tr("admin_page.edit_user_title")}: ${u.username}`;
      $("ap-edit-role").value = u.role === "admin" ? "admin" : "user";
      $("ap-edit-plan").value = u.plan === "pro" ? "pro" : "free";
      $("ap-edit-extend-days").value = "";
      $("ap-edit-custom-limit").value = u.custom_daily_limit != null ? String(u.custom_daily_limit) : "";
      $("ap-edit-allow-pro").checked = Boolean(u.allow_pro);
      $("ap-edit-allow-search").checked = Boolean(u.allow_web_search);
      $("ap-edit-allow-files").checked = Boolean(u.allow_file_upload);
      $("ap-edit-blocked").checked = Boolean(u.is_blocked);

      $("ap-user-modal").classList.remove("hidden");
    } catch (err) {
      showToast((err && err.message) || tr("admin_page.load_err"), true);
    }
  }

  function closeUserEditModal() {
    state.editingUser = null;
    const modal = $("ap-user-modal");
    if (modal) modal.classList.add("hidden");
  }

  async function submitUserEditForm(event) {
    event.preventDefault();
    const userId = $("ap-edit-user-id").value;
    if (!userId) return;

    const payload = {
      plan: $("ap-edit-plan").value,
      allow_pro: $("ap-edit-allow-pro").checked,
      allow_web_search: $("ap-edit-allow-search").checked,
      allow_file_upload: $("ap-edit-allow-files").checked,
      is_blocked: $("ap-edit-blocked").checked,
    };
    const extendRaw = ($("ap-edit-extend-days").value || "").trim();
    if (extendRaw) {
      const daysNum = Number.parseInt(extendRaw, 10);
      if (Number.isFinite(daysNum) && daysNum > 0) payload.extend_days = daysNum;
    }
    const customLimitRaw = ($("ap-edit-custom-limit").value || "").trim();
    payload.custom_daily_limit = customLimitRaw === "" ? null : Number.parseInt(customLimitRaw, 10);

    const nextRole = $("ap-edit-role").value;
    try {
      await apiJson(`/api/admin/users/${encodeURIComponent(userId)}`, {
        method: "PATCH",
        body: JSON.stringify(payload),
      });
      if (state.editingUser && state.editingUser.role !== nextRole) {
        await apiJson(`/api/admin/users/${encodeURIComponent(userId)}/role`, {
          method: "PATCH",
          body: JSON.stringify({ role: nextRole }),
        });
      }
      showToast(tr("admin_page.saved_ok"));
      closeUserEditModal();
      loadUsers();
    } catch (err) {
      showToast((err && err.message) || tr("admin_page.load_err"), true);
    }
  }

  async function resetEditingUserQuota() {
    const userId = $("ap-edit-user-id").value;
    if (!userId) return;
    try {
      await apiJson(`/api/admin/users/${encodeURIComponent(userId)}/reset-quota`, { method: "POST" });
      showToast(tr("admin_page.quota_reset_ok"));
      loadUsers();
    } catch (err) {
      showToast((err && err.message) || tr("admin_page.load_err"), true);
    }
  }

  /* ========================================================================
   * ВКЛАДКА 3: ПРОМОКОДЫ И ГЛОБАЛЬНЫЕ ЛИМИТЫ
   * ======================================================================== */
  function populateLimitsForm(limits) {
    if (!limits) return;
    const ml = limits.model_limits || {};
    const freeM = ml.free || {};
    const proM = ml.pro || {};
    const setVal = (id, v) => {
      const node = $(id);
      if (node && v !== undefined && v !== null) node.value = String(v);
    };
    setVal("ap-limit-free-lite", freeM["ilkor-1.5-flash-lite"] ?? limits.free_daily_limit ?? 30);
    setVal("ap-limit-free-flash", freeM["ilkor-flash"] ?? limits.free_daily_limit ?? 20);
    setVal("ap-limit-free-pro", freeM["ilkor-pro"] ?? 0);
    setVal("ap-limit-pro-lite", proM["ilkor-1.5-flash-lite"] ?? limits.pro_daily_limit ?? -1);
    setVal("ap-limit-pro-flash", proM["ilkor-flash"] ?? limits.pro_daily_limit ?? -1);
    setVal("ap-limit-pro-pro", proM["ilkor-pro"] ?? limits.pro_daily_limit ?? -1);
  }

  async function loadLimitsAndPromos() {
    try {
      const [overview, promosRes] = await Promise.all([
        apiJson("/api/admin/overview"),
        apiJson("/api/admin/promos"),
      ]);
      state.overviewData = overview;
      if (overview && overview.global_limits) populateLimitsForm(overview.global_limits);
      state.promosData = promosRes.promos || [];
      renderPromosTable();
    } catch (err) {
      showToast((err && err.message) || tr("admin_page.load_err"), true);
    }
  }

  async function submitLimitsForm(event) {
    event.preventDefault();
    const num = (id) => Number.parseInt($(id).value, 10);
    const payload = {
      model_limits: {
        free: {
          "ilkor-1.5-flash-lite": num("ap-limit-free-lite"),
          "ilkor-flash": num("ap-limit-free-flash"),
          "ilkor-pro": num("ap-limit-free-pro"),
        },
        pro: {
          "ilkor-1.5-flash-lite": num("ap-limit-pro-lite"),
          "ilkor-flash": num("ap-limit-pro-flash"),
          "ilkor-pro": num("ap-limit-pro-pro"),
        },
      },
    };
    try {
      await apiJson("/api/admin/settings/limits", {
        method: "PATCH",
        body: JSON.stringify(payload),
      });
      showToast(tr("admin_page.saved_ok"));
    } catch (err) {
      showToast((err && err.message) || tr("admin_page.load_err"), true);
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
      td.colSpan = 6;
      td.textContent = tr("admin_page.no_data");
      trEl.appendChild(td);
      tbody.appendChild(trEl);
      return;
    }

    filtered.forEach((p) => {
      const trEl = document.createElement("tr");

      const tdCode = document.createElement("td");
      tdCode.textContent = String(p.code || "");

      const tdPlan = document.createElement("td");
      tdPlan.textContent = String(p.plan || "pro").toUpperCase();

      const tdDur = document.createElement("td");
      tdDur.textContent = p.duration_days
        ? tr("admin_page.days_unit", { n: p.duration_days })
        : tr("admin_page.forever");

      const tdUses = document.createElement("td");
      tdUses.textContent = `${p.used_count ?? 0} / ${p.max_uses ?? 1}`;

      const tdExp = document.createElement("td");
      tdExp.textContent = p.expires_at ? formatDateTime(p.expires_at) : "—";

      const tdAct = document.createElement("td");
      const delBtn = document.createElement("button");
      delBtn.type = "button";
      delBtn.className = "admin-btn admin-btn-danger admin-btn-sm";
      delBtn.textContent = tr("admin_page.delete_btn");
      delBtn.addEventListener("click", () => deletePromo(p));
      tdAct.appendChild(delBtn);

      trEl.appendChild(tdCode);
      trEl.appendChild(tdPlan);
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
    const payload = {
      code: codeRaw || null,
      plan: $("ap-promo-plan").value || "pro",
      duration_days: Number.parseInt($("ap-promo-days").value, 10) || 30,
      max_uses: Number.parseInt($("ap-promo-uses").value, 10) || 1,
    };
    try {
      await apiJson("/api/admin/promos", {
        method: "POST",
        body: JSON.stringify(payload),
      });
      $("ap-promo-code").value = "";
      showToast(tr("admin_page.promo_created"));
      loadLimitsAndPromos();
    } catch (err) {
      showToast((err && err.message) || tr("admin_page.load_err"), true);
    }
  }

  async function deletePromo(p) {
    const ok = window.confirm(tr("admin_page.promo_delete_confirm", { code: p.code || "" }));
    if (!ok) return;
    try {
      await apiJson(`/api/admin/promos/${encodeURIComponent(p.id)}`, { method: "DELETE" });
      showToast(tr("admin_page.promo_deleted"));
      loadLimitsAndPromos();
    } catch (err) {
      showToast((err && err.message) || tr("admin_page.load_err"), true);
    }
  }

  /* ========================================================================
   * ВКЛАДКА 4: ЛОГИ АДМИНОВ И СОБЫТИЯ БЕЗОПАСНОСТИ
   * ======================================================================== */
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
      showToast((err && err.message) || tr("admin_page.load_err"), true);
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
      td.textContent = tr("admin_page.no_data");
      trEl.appendChild(td);
      tbody.appendChild(trEl);
      return;
    }

    logs.forEach((log) => {
      const trEl = document.createElement("tr");
      const cells = [
        formatDateTime(log.created_at),
        String(log.admin_username || "—"),
        String(log.action || ""),
        log.target_type ? `${log.target_type}:${log.target_id ?? ""}` : "—",
        log.details ? (typeof log.details === "string" ? log.details : JSON.stringify(log.details)) : "—",
        String(log.ip || "—"),
      ];
      cells.forEach((val) => {
        const td = document.createElement("td");
        td.textContent = val;
        trEl.appendChild(td);
      });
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
        String(ev.device_label || "—"),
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

    const themeSel = $("ap-theme-select");
    if (themeSel) {
      themeSel.addEventListener("change", () => applyTheme(themeSel.value));
    }
    const langSel = $("ap-lang-select");
    if (langSel) {
      langSel.addEventListener("change", () => applyLanguage(langSel.value));
    }

    const exportBtn = $("ap-export-feedback-btn");
    if (exportBtn) exportBtn.addEventListener("click", exportFeedbackDataset);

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
    if ($("ap-user-modal")) {
      $("ap-user-modal").addEventListener("click", (e) => {
        if (e.target === $("ap-user-modal")) closeUserEditModal();
      });
    }

    // Promos & Limits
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
    const savedLang = typeof window.getLang === "function" ? window.getLang() : "en";
    const langSel = $("ap-lang-select");
    if (langSel) langSel.value = savedLang;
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
