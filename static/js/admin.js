// Компактная админ-панель: обзор, live-монитор, экспорт feedback.jsonl, пользователи, промокоды и логи

function switchAdminSubtab(subtab) {
  state.adminSubtab = subtab === "promos" ? "promos" : subtab === "logs" ? "logs" : "users";
  el.adminSubtabButtons.forEach((btn) => {
    btn.classList.toggle("active", btn.dataset.adminSubtab === state.adminSubtab);
  });
  if (el.adminSubtabUsers) {
    el.adminSubtabUsers.classList.toggle("hidden", state.adminSubtab !== "users");
  }
  if (el.adminSubtabPromos) {
    el.adminSubtabPromos.classList.toggle("hidden", state.adminSubtab !== "promos");
  }
  if (el.adminSubtabLogs) {
    el.adminSubtabLogs.classList.toggle("hidden", state.adminSubtab !== "logs");
  }
  if (state.adminSubtab === "promos") {
    loadAdminPromos();
  } else if (state.adminSubtab === "logs") {
    loadAdminLogs({ reset: true });
  }
}

function renderAdminOverview(overview) {
  if (!overview) return;
  state.adminOverview = overview;
  const models = (overview.ollama && overview.ollama.models) || {};
  const flashLite15Info = models["ilkor-1.5-flash-lite"];
  const flashLiteInfo = models["ilkor-ai-flash-lite"];
  const flashInfo = models["ilkor-ai-flash"];
  const proInfo = models["ilkor-ai-pro"];
  const visionInfo = models["ilkor-vision"];

  const pillUpdates = [
    [el.adminOllamaFlashLite15, flashLite15Info, "ilkor-1.5-flash-lite"],
    [el.adminOllamaFlashLite, flashLiteInfo, "ilkor-ai-flash-lite"],
    [el.adminOllamaFlash, flashInfo, "ilkor-ai-flash"],
    [el.adminOllamaPro, proInfo, "ilkor-ai-pro"],
    [el.adminOllamaVision, visionInfo, "ilkor-vision"],
  ];
  pillUpdates.forEach(([pillEl, info, label]) => {
    if (!pillEl) return;
    const ok = Boolean(info && info.online);
    pillEl.className = `engine-pill ${ok ? "online" : "offline"}`;
    const span = pillEl.querySelector("span:last-child");
    if (span) span.textContent = `${label}: ${ok ? "online" : "offline"}`;
  });

  const summary = overview.summary || {};
  if (el.adminStatUsers) el.adminStatUsers.textContent = String(summary.total_users ?? "—");
  if (el.adminStatSubs) el.adminStatSubs.textContent = String(summary.active_subscriptions ?? "—");
  if (el.adminStatMsgs) el.adminStatMsgs.textContent = String(summary.messages_today ?? "—");

  const fbMeta = overview.feedback_dataset || null;
  if (el.adminFeedbackMeta) {
    if (fbMeta && fbMeta.exists && Number(fbMeta.entries || 0) > 0) {
      el.adminFeedbackMeta.textContent = tr("admin.feedback_entries", {
        count: Number(fbMeta.entries || 0),
      });
      el.adminFeedbackMeta.classList.remove("hidden");
    } else {
      el.adminFeedbackMeta.textContent = "";
      el.adminFeedbackMeta.classList.add("hidden");
    }
  }

  const gl = overview.global_limits || {};
  const glModels = gl.models || {};
  const freeModels = glModels.free || {};
  const proModels = glModels.pro || {};
  if (el.adminLimitFreeLite) {
    el.adminLimitFreeLite.value = String(freeModels["ilkor-1.5-flash-lite"] ?? 100);
  }
  if (el.adminLimitFreeFlash) {
    el.adminLimitFreeFlash.value = String(freeModels["ilkor-flash"] ?? gl.free ?? 20);
  }
  if (el.adminLimitFreePro) {
    el.adminLimitFreePro.value = String(freeModels["ilkor-pro"] ?? 2);
  }
  if (el.adminLimitFreeLite10) {
    el.adminLimitFreeLite10.value = String(freeModels["ilkor-flash-lite"] ?? 60);
  }
  if (el.adminLimitFreeVision) {
    el.adminLimitFreeVision.value = String(freeModels["ilkor-vision"] ?? 20);
  }
  if (el.adminLimitProLite) {
    el.adminLimitProLite.value = String(proModels["ilkor-1.5-flash-lite"] ?? -1);
  }
  if (el.adminLimitProFlash) {
    el.adminLimitProFlash.value = String(proModels["ilkor-flash"] ?? 120);
  }
  if (el.adminLimitProPro) {
    el.adminLimitProPro.value = String(proModels["ilkor-pro"] ?? 40);
  }
  if (el.adminLimitProLite10) {
    el.adminLimitProLite10.value = String(proModels["ilkor-flash-lite"] ?? 300);
  }
  if (el.adminLimitProVision) {
    el.adminLimitProVision.value = String(proModels["ilkor-vision"] ?? 120);
  }
}

async function loadAdminOverview() {
  if (!state.user || state.user.role !== "admin") return;
  try {
    const overview = await apiJson("/api/admin/overview");
    renderAdminOverview(overview);
  } catch (err) {
    showToast(err.message || tr("admin.err_load_overview"));
  }
}

function renderAdminLiveHealth(data) {
  const activeGen = Math.max(0, Number((data && data.active_generations) || 0));
  const bgTasks = Math.max(0, Number((data && data.bg_tasks_count) || 0));
  if (el.adminLiveGenerations) {
    el.adminLiveGenerations.textContent = String(activeGen);
  }
  if (el.adminLiveBgTasks) {
    el.adminLiveBgTasks.textContent = String(bgTasks);
  }
  if (el.adminLiveGenDot) {
    el.adminLiveGenDot.classList.toggle("is-active", activeGen > 0);
  }
  if (el.adminLiveBgDot) {
    el.adminLiveBgDot.classList.toggle("is-active", bgTasks > 0);
  }
}

async function pollAdminLiveHealth() {
  if (!state.user || state.user.role !== "admin") {
    stopAdminLiveMonitor();
    return;
  }
  const modalOpen = Boolean(el.settingsModal && !el.settingsModal.classList.contains("hidden"));
  if (!modalOpen || state.activeSettingsTab !== "admin") {
    stopAdminLiveMonitor();
    return;
  }
  if (document.hidden) return;
  try {
    const data = await apiJson("/api/health");
    renderAdminLiveHealth(data);
  } catch {
    // Игнорируем временный сетевой сбой поллинга
  }
}

function startAdminLiveMonitor() {
  stopAdminLiveMonitor();
  if (!state.user || state.user.role !== "admin") return;
  pollAdminLiveHealth();
  state.adminHealthTimer = setInterval(pollAdminLiveHealth, 4000);
}

function stopAdminLiveMonitor() {
  if (state.adminHealthTimer) {
    clearInterval(state.adminHealthTimer);
    state.adminHealthTimer = null;
  }
}

async function exportAdminFeedbackDataset() {
  if (!state.user || state.user.role !== "admin") return;
  if (el.adminExportFeedbackBtn) el.adminExportFeedbackBtn.disabled = true;
  try {
    const response = await fetch("/api/admin/feedback/export", {
      method: "GET",
      credentials: "same-origin",
    });
    if (response.status === 404) {
      showToast(tr("admin.export_feedback_empty"));
      return;
    }
    if (!response.ok) {
      showToast(tr("admin.export_feedback_err"));
      return;
    }
    const blob = await response.blob();
    if (typeof triggerBlobDownload === "function") {
      triggerBlobDownload(blob, "feedback.jsonl");
    } else {
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = "feedback.jsonl";
      document.body.appendChild(a);
      a.click();
      a.remove();
      URL.revokeObjectURL(url);
    }
    showToast(tr("admin.export_feedback_done"));
  } catch {
    showToast(tr("admin.export_feedback_err"));
  } finally {
    if (el.adminExportFeedbackBtn) el.adminExportFeedbackBtn.disabled = false;
  }
}

async function loadAdminDashboard() {
  if (!state.user || state.user.role !== "admin") return;
  const tasks = [loadAdminOverview(), loadAdminUsers(), loadAdminPromos(), pollAdminLiveHealth()];
  if (state.adminSubtab === "logs") {
    tasks.push(loadAdminLogs({ reset: true }));
  }
  await Promise.all(tasks);
}

async function loadAdminUsers() {
  if (!state.user || state.user.role !== "admin") return;
  try {
    const params = new URLSearchParams();
    const q = el.adminUserSearch ? el.adminUserSearch.value.trim() : "";
    const plan = el.adminFilterPlan ? el.adminFilterPlan.value : "all";
    const status = el.adminFilterStatus ? el.adminFilterStatus.value : "all";
    if (q) params.set("search", q);
    if (plan && plan !== "all") params.set("plan", plan);
    if (status && status !== "all") params.set("status", status);
    const qs = params.toString();
    const data = await apiJson(`/api/admin/users${qs ? `?${qs}` : ""}`);
    state.adminUsers = data.users || [];
    if (data.summary || data.global_limits) {
      renderAdminOverview({
        ...(state.adminOverview || {}),
        summary: data.summary || (state.adminOverview && state.adminOverview.summary),
        global_limits:
          data.global_limits || (state.adminOverview && state.adminOverview.global_limits),
      });
    }
    renderAdminUsers(state.adminUsers);
  } catch (err) {
    showToast(err.message || tr("admin.err_load_users"));
  }
}

async function quickUpdateUserFromRow(u, bodyPayload, successMsg) {
  try {
    const data = await apiJson(`/api/admin/users/${u.id}`, {
      method: "PATCH",
      body: JSON.stringify(bodyPayload),
    });
    if (data.user && data.user.id === state.user.id) {
      state.user = data.user;
      renderAccountCard();
    }
    showToast(successMsg);
    loadAdminDashboard();
  } catch (err) {
    showToast(err.message || tr("admin.err_update_user"));
  }
}

function renderAdminUsers(users) {
  el.adminUsersList.innerHTML = "";
  if (!users.length) {
    el.adminUsersList.innerHTML = `<p class="empty-hint">${escapeHtml(tr("admin.users_empty"))}</p>`;
    return;
  }

  users.forEach((u) => {
    const row = document.createElement("div");
    row.className = "admin-user-row admin-user-row-clickable";

    const meta = document.createElement("div");
    meta.className = "admin-user-meta";

    const titleLine = document.createElement("div");
    titleLine.className = "admin-user-title-line";

    const nameEl = document.createElement("strong");
    nameEl.textContent = `${u.username}${u.id === state.user.id ? tr("admin.you_tag") : ""}`;
    titleLine.appendChild(nameEl);

    const rolePill = document.createElement("span");
    rolePill.className = "admin-badge-pill";
    rolePill.textContent = u.role;
    titleLine.appendChild(rolePill);

    const planPill = document.createElement("span");
    planPill.className = `admin-badge-pill ${u.plan === "pro" ? "admin-badge-pro" : ""}`;
    planPill.textContent = formatSubscriptionLabel(u);
    titleLine.appendChild(planPill);

    if (u.is_blocked) {
      const blkPill = document.createElement("span");
      blkPill.className = "admin-badge-pill admin-badge-blocked";
      blkPill.textContent = tr("admin.blocked_badge");
      titleLine.appendChild(blkPill);
    }

    const subLine = document.createElement("span");
    subLine.className = "admin-user-sub";
    const q = u.quota || {};
    const m = q.models || {};
    const fmtUsage = (item, shortName) => {
      if (!item) return "";
      const limTxt = item.unlimited ? "\u221e" : String(item.limit ?? 0);
      return `${shortName}: ${item.used || 0}/${limTxt}`;
    };
    const quotaText = q.unlimited
      ? tr("admin.unlimited_lower")
      : [
          fmtUsage(m["ilkor-1.5-flash-lite"] || m["ilkor-flash-lite"], "Lite"),
          fmtUsage(m["ilkor-flash"], "Flash"),
          fmtUsage(m["ilkor-pro"], "Pro"),
        ]
          .filter(Boolean)
          .join(", ") + (q.is_custom_limit ? tr("admin.custom_suffix") : "");
    const stats = u.stats || {};
    const emailPart = u.email ? `${u.email} \u2022 ` : "";
    const deviceText = u.last_device || tr("admin.device_unknown");
    subLine.textContent = tr("admin.user_row_subline", {
      email: emailPart,
      quota: quotaText,
      chats: stats.chats_count || 0,
      device: deviceText,
    });

    meta.appendChild(titleLine);
    meta.appendChild(subLine);

    const actions = document.createElement("div");
    actions.className = "admin-row-actions";

    const btn30 = document.createElement("button");
    btn30.className = "admin-mini-btn";
    btn30.type = "button";
    btn30.textContent = tr("admin.btn_plus30");
    btn30.title = tr("admin.btn_plus30_title");
    btn30.addEventListener("click", (e) => {
      e.stopPropagation();
      quickUpdateUserFromRow(
        u,
        { extend_days: 30 },
        tr("admin.toast_plus30", { username: u.username })
      );
    });

    const btnResetRow = document.createElement("button");
    btnResetRow.className = "admin-mini-btn";
    btnResetRow.type = "button";
    btnResetRow.textContent = tr("admin.btn_reset_row");
    btnResetRow.title = tr("admin.btn_reset_row_title");
    btnResetRow.addEventListener("click", async (e) => {
      e.stopPropagation();
      try {
        const res = await apiJson(`/api/admin/users/${u.id}/reset-quota`, { method: "POST" });
        if (res.user && res.user.id === state.user.id) {
          state.user = res.user;
          renderAccountCard();
        }
        showToast(tr("admin.toast_reset_row", { username: u.username }));
        loadAdminDashboard();
      } catch (err) {
        showToast(err.message || tr("admin.err_reset_quota"));
      }
    });

    const btnDetails = document.createElement("button");
    btnDetails.className = "admin-mini-btn";
    btnDetails.type = "button";
    btnDetails.textContent = tr("admin.btn_manage");
    btnDetails.addEventListener("click", (e) => {
      e.stopPropagation();
      openAdminUserModal(u.id);
    });

    const select = document.createElement("select");
    select.className = "admin-role-select";
    select.setAttribute("aria-label", tr("admin.role_aria", { username: u.username }));
    [
      { value: "user", label: tr("admin.role_user_opt") },
      { value: "admin", label: tr("admin.role_admin_opt") },
    ].forEach((opt) => {
      const o = document.createElement("option");
      o.value = opt.value;
      o.textContent = opt.label;
      if (opt.value === u.role) o.selected = true;
      select.appendChild(o);
    });

    select.addEventListener("click", (e) => e.stopPropagation());
    select.addEventListener("change", async (e) => {
      e.stopPropagation();
      const nextRole = select.value;
      try {
        const updated = await apiJson(`/api/admin/users/${u.id}/role`, {
          method: "PATCH",
          body: JSON.stringify({ role: nextRole }),
        });
        if (u.id === state.user.id) {
          state.user = updated.user;
          renderAccountCard();
        }
        showToast(tr("admin.toast_role_changed", { username: u.username, role: nextRole }));
        loadAdminDashboard();
      } catch (err) {
        showToast(err.message || tr("admin.err_change_role"));
        select.value = u.role;
      }
    });

    actions.appendChild(btn30);
    actions.appendChild(select);
    actions.appendChild(btnResetRow);
    actions.appendChild(btnDetails);

    row.addEventListener("click", () => openAdminUserModal(u.id));
    row.appendChild(meta);
    row.appendChild(actions);
    el.adminUsersList.appendChild(row);
  });
}

function populateAdminUserModal(u) {
  if (!u) return;
  state.adminSelectedUser = u;
  if (el.adminModalUsername) {
    el.adminModalUsername.textContent = `${u.username}${u.id === state.user.id ? tr("admin.you_tag") : ""}`;
  }
  if (el.adminModalBadges) {
    el.adminModalBadges.innerHTML = "";
    const roleB = document.createElement("span");
    roleB.className = "admin-badge-pill";
    roleB.textContent = u.role;
    const planB = document.createElement("span");
    planB.className = `admin-badge-pill ${u.plan === "pro" ? "admin-badge-pro" : ""}`;
    planB.textContent = formatSubscriptionLabel(u);
    el.adminModalBadges.appendChild(roleB);
    el.adminModalBadges.appendChild(planB);
    if (u.is_blocked) {
      const blkB = document.createElement("span");
      blkB.className = "admin-badge-pill admin-badge-blocked";
      blkB.textContent = tr("admin.blocked_badge");
      el.adminModalBadges.appendChild(blkB);
    }
  }

  const stats = u.stats || {};
  const q = u.quota || {};
  if (el.adminDetailCreated) el.adminDetailCreated.textContent = formatShortDateTime(u.created_at);
  if (el.adminDetailActive) {
    el.adminDetailActive.textContent = formatShortDateTime(
      stats.last_active_at || u.last_active_at || u.created_at
    );
  }
  if (el.adminDetailMsgs) {
    const todayUsed = stats.messages_today ?? q.used ?? 0;
    const totalMsgs = stats.total_messages ?? todayUsed;
    el.adminDetailMsgs.textContent = `${todayUsed} / ${totalMsgs}`;
  }
  if (el.adminDetailChats) el.adminDetailChats.textContent = String(stats.chats_count || 0);
  if (el.adminDetailSub) el.adminDetailSub.textContent = formatSubscriptionLabel(u);
  if (el.adminDetailDevice) {
    el.adminDetailDevice.textContent = u.last_device || tr("admin.device_unknown");
  }
  if (el.adminDetailModelUsage) {
    el.adminDetailModelUsage.innerHTML = "";
    const qModels = q.models || {};
    const order = [
      ["ilkor-1.5-flash-lite", "1.5 Flash-Lite"],
      ["ilkor-flash", "1.5 Flash"],
      ["ilkor-pro", "1.0 Pro"],
      ["ilkor-flash-lite", "1.0 Flash-Lite"],
      ["ilkor-vision", "Ilkor Vision"],
    ];
    order.forEach(([mid, label]) => {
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
      el.adminDetailModelUsage.appendChild(chip);
    });
  }

  if (el.adminEditPlan) el.adminEditPlan.value = u.plan || "free";
  if (el.adminEditExpires) el.adminEditExpires.value = toDatetimeLocalValue(u.subscription_expires_at);
  if (el.adminEditRole) el.adminEditRole.value = u.role || "user";
  if (el.adminEditEmail) el.adminEditEmail.value = u.email || "";
  const customModels = u.custom_model_limits || {};
  const customInputs = [
    [el.adminEditCustomLite, "ilkor-1.5-flash-lite"],
    [el.adminEditCustomFlash, "ilkor-flash"],
    [el.adminEditCustomPro, "ilkor-pro"],
    [el.adminEditCustomLite10, "ilkor-flash-lite"],
    [el.adminEditCustomVision, "ilkor-vision"],
  ];
  customInputs.forEach(([inputEl, mid]) => {
    if (!inputEl) return;
    if (customModels[mid] !== undefined && customModels[mid] !== null) {
      inputEl.value = String(customModels[mid]);
    } else if (u.custom_daily_limit !== null && u.custom_daily_limit !== undefined) {
      inputEl.value = String(u.custom_daily_limit);
    } else {
      inputEl.value = "";
    }
  });
  if (el.adminEditAllowPro) {
    const proQ = (q.models && q.models["ilkor-pro"]) || null;
    const hasEffectiveProQuota = Boolean(
      proQ && (proQ.unlimited || Number(proQ.limit || 0) > 0)
    );
    const proAccessChecked =
      u.allow_pro === false
        ? false
        : u.allow_pro === true
        ? true
        : Boolean(u.has_pro_access || hasEffectiveProQuota);
    el.adminEditAllowPro.checked = proAccessChecked;
    el.adminEditAllowPro.dataset.initialChecked = proAccessChecked ? "1" : "0";
  }
  if (el.adminEditAllowWeb) el.adminEditAllowWeb.checked = u.allow_web_search !== false;
  if (el.adminEditAllowFiles) el.adminEditAllowFiles.checked = u.allow_file_upload !== false;
  if (el.adminToggleBlockBtn) {
    el.adminToggleBlockBtn.textContent = u.is_blocked
      ? tr("admin.unblock_account")
      : tr("admin.block_account");
  }
}

async function openAdminUserModal(userId) {
  if (!el.adminUserModal) return;
  try {
    const data = await apiJson(`/api/admin/users/${userId}`);
    if (!data.user) return;
    populateAdminUserModal(data.user);
    el.adminUserModal.classList.remove("hidden");
  } catch (err) {
    showToast(err.message || tr("admin.err_load_user"));
  }
}

function closeAdminUserModal() {
  if (!el.adminUserModal) return;
  el.adminUserModal.classList.add("hidden");
  state.adminSelectedUser = null;
}

async function applyQuickSubscription(action) {
  const target = state.adminSelectedUser;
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
    const data = await apiJson(`/api/admin/users/${target.id}`, {
      method: "PATCH",
      body: JSON.stringify(body),
    });
    populateAdminUserModal(data.user);
    if (data.user.id === state.user.id) {
      state.user = data.user;
      renderAccountCard();
    }
    showToast(msg);
    loadAdminDashboard();
  } catch (err) {
    showToast(err.message || tr("admin.err_update_sub"));
  }
}

async function saveAdminUserDetails() {
  const target = state.adminSelectedUser;
  if (!target) return;

  const parseOptionalLimit = (inputEl) => {
    if (!inputEl) return undefined;
    const raw = inputEl.value.trim();
    if (raw === "") return null;
    const val = parseInt(raw, 10);
    if (!Number.isFinite(val) || val < -1 || val > 100000) {
      throw new Error("invalid_custom_limit");
    }
    return val;
  };

  let customModelLimitsPayload = {};
  try {
    const liteVal = parseOptionalLimit(el.adminEditCustomLite);
    const flashVal = parseOptionalLimit(el.adminEditCustomFlash);
    const proVal = parseOptionalLimit(el.adminEditCustomPro);
    const lite10Val = parseOptionalLimit(el.adminEditCustomLite10);
    const visionVal = parseOptionalLimit(el.adminEditCustomVision);
    if (liteVal !== undefined && liteVal !== null) customModelLimitsPayload["ilkor-1.5-flash-lite"] = liteVal;
    if (flashVal !== undefined && flashVal !== null) customModelLimitsPayload["ilkor-flash"] = flashVal;
    if (proVal !== undefined && proVal !== null) customModelLimitsPayload["ilkor-pro"] = proVal;
    if (lite10Val !== undefined && lite10Val !== null) customModelLimitsPayload["ilkor-flash-lite"] = lite10Val;
    if (visionVal !== undefined && visionVal !== null) customModelLimitsPayload["ilkor-vision"] = visionVal;
  } catch {
    showToast(tr("admin.err_custom_limits_int"));
    return;
  }

  const chosenPlan = el.adminEditPlan ? el.adminEditPlan.value : target.plan;
  const chosenExpires =
    chosenPlan === "pro" && el.adminEditExpires
      ? fromDatetimeLocalValue(el.adminEditExpires.value)
      : null;

  const allowProChecked = el.adminEditAllowPro ? el.adminEditAllowPro.checked : true;
  const initialProChecked = Boolean(
    el.adminEditAllowPro && el.adminEditAllowPro.dataset.initialChecked === "1"
  );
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
    role: el.adminEditRole ? el.adminEditRole.value : target.role,
    email: el.adminEditEmail ? el.adminEditEmail.value.trim() || null : target.email,
    custom_daily_limit: null,
    custom_model_limits: customModelLimitsPayload,
    allow_pro: allowProPayload,
    allow_web_search: el.adminEditAllowWeb ? el.adminEditAllowWeb.checked : true,
    allow_file_upload: el.adminEditAllowFiles ? el.adminEditAllowFiles.checked : true,
  };

  try {
    const data = await apiJson(`/api/admin/users/${target.id}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    });
    populateAdminUserModal(data.user);
    if (data.user.id === state.user.id) {
      state.user = data.user;
      renderAccountCard();
    }
    showToast(tr("admin.toast_user_saved", { username: data.user.username }));
    loadAdminDashboard();
  } catch (err) {
    showToast(err.message || tr("admin.err_save_user"));
  }
}

async function resetSelectedUserQuota() {
  const target = state.adminSelectedUser;
  if (!target) return;
  try {
    const data = await apiJson(`/api/admin/users/${target.id}/reset-quota`, {
      method: "POST",
    });
    populateAdminUserModal(data.user);
    if (data.user.id === state.user.id) {
      state.user = data.user;
      renderAccountCard();
    }
    showToast(tr("admin.toast_user_reset", { username: data.user.username }));
    loadAdminDashboard();
  } catch (err) {
    showToast(err.message || tr("admin.err_reset_user"));
  }
}

async function toggleSelectedUserBlock() {
  const target = state.adminSelectedUser;
  if (!target) return;
  const nextBlocked = !target.is_blocked;
  try {
    const data = await apiJson(`/api/admin/users/${target.id}`, {
      method: "PATCH",
      body: JSON.stringify({ is_blocked: nextBlocked }),
    });
    populateAdminUserModal(data.user);
    showToast(
      nextBlocked
        ? tr("admin.toast_user_blocked", { username: data.user.username })
        : tr("admin.toast_user_unblocked", { username: data.user.username })
    );
    loadAdminDashboard();
  } catch (err) {
    showToast(err.message || tr("admin.err_toggle_block"));
  }
}

async function saveGlobalLimits(event) {
  event.preventDefault();
  const fields = [
    [el.adminLimitFreeLite, "free", "ilkor-1.5-flash-lite"],
    [el.adminLimitFreeFlash, "free", "ilkor-flash"],
    [el.adminLimitFreePro, "free", "ilkor-pro"],
    [el.adminLimitFreeLite10, "free", "ilkor-flash-lite"],
    [el.adminLimitFreeVision, "free", "ilkor-vision"],
    [el.adminLimitProLite, "pro", "ilkor-1.5-flash-lite"],
    [el.adminLimitProFlash, "pro", "ilkor-flash"],
    [el.adminLimitProPro, "pro", "ilkor-pro"],
    [el.adminLimitProLite10, "pro", "ilkor-flash-lite"],
    [el.adminLimitProVision, "pro", "ilkor-vision"],
  ];
  const modelLimits = { free: {}, pro: {} };
  for (const [inputEl, tier, mid] of fields) {
    if (!inputEl) continue;
    const val = parseInt(inputEl.value.trim(), 10);
    if (!Number.isFinite(val) || val < -1 || val > 100000) {
      showToast(tr("admin.err_limits_int"));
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
    const me = await apiJson("/api/auth/me");
    if (me && me.user) {
      state.user = me.user;
      renderAccountCard();
    }
    loadAdminDashboard();
  } catch (err) {
    showToast(err.message || tr("admin.err_save_limits"));
  }
}

async function loadAdminPromos() {
  if (!state.user || state.user.role !== "admin") return;
  try {
    const data = await apiJson("/api/admin/promos");
    state.adminPromos = data.promos || [];
    renderAdminPromos(state.adminPromos);
  } catch (err) {
    showToast(err.message || tr("admin.err_load_promos"));
  }
}

function renderAdminPromos(promos) {
  if (!el.adminPromosList) return;
  el.adminPromosList.innerHTML = "";
  if (!promos.length) {
    el.adminPromosList.innerHTML = `<p class="empty-hint">${escapeHtml(tr("admin.promos_empty"))}</p>`;
    return;
  }

  promos.forEach((p) => {
    const row = document.createElement("div");
    row.className = "admin-promo-row";

    const meta = document.createElement("div");
    meta.className = "admin-user-meta";

    const top = document.createElement("div");
    top.className = "admin-user-title-line";

    const codeSpan = document.createElement("span");
    codeSpan.className = "promo-code-chip";
    codeSpan.textContent = p.code;
    top.appendChild(codeSpan);

    const planBadge = document.createElement("span");
    planBadge.className = `admin-badge-pill ${p.plan === "pro" ? "admin-badge-pro" : ""}`;
    planBadge.textContent =
      p.plan === "pro"
        ? p.duration_days
          ? tr("admin.promo_badge_days", { days: p.duration_days })
          : tr("admin.promo_badge_forever")
        : "FREE";
    top.appendChild(planBadge);

    const statusBadge = document.createElement("span");
    statusBadge.className = `admin-badge-pill ${p.is_active ? "" : "admin-badge-blocked"}`;
    statusBadge.textContent = p.is_active
      ? tr("admin.promo_status_active")
      : p.is_expired
      ? tr("admin.promo_status_expired")
      : tr("admin.promo_status_exhausted");
    top.appendChild(statusBadge);

    const sub = document.createElement("span");
    sub.className = "admin-user-sub";
    const expText = p.expires_at
      ? tr("admin.promo_exp_part", { date: formatShortDateTime(p.expires_at) })
      : "";
    sub.textContent = tr("admin.promo_uses", {
      used: p.used_count,
      max: p.max_uses,
      exp: expText,
    });

    meta.appendChild(top);
    meta.appendChild(sub);

    const actions = document.createElement("div");
    actions.className = "admin-row-actions";

    const copyBtn = document.createElement("button");
    copyBtn.className = "admin-mini-btn";
    copyBtn.type = "button";
    copyBtn.textContent = tr("admin.copy");
    copyBtn.addEventListener("click", async () => {
      const ok = await copyToClipboard(p.code);
      showToast(ok ? tr("admin.toast_promo_copied", { code: p.code }) : tr("admin.toast_promo_copy_err"));
    });

    const delBtn = document.createElement("button");
    delBtn.className = "danger-outline-btn";
    delBtn.type = "button";
    delBtn.textContent = tr("admin.delete");
    delBtn.addEventListener("click", async () => {
      try {
        await apiJson(`/api/admin/promos/${p.id}`, { method: "DELETE" });
        showToast(tr("admin.toast_promo_deleted", { code: p.code }));
        loadAdminPromos();
        loadAdminOverview();
      } catch (err) {
        showToast(err.message || tr("admin.err_del_promo"));
      }
    });

    actions.appendChild(copyBtn);
    actions.appendChild(delBtn);

    row.appendChild(meta);
    row.appendChild(actions);
    el.adminPromosList.appendChild(row);
  });
}

function generateRandomPromoIntoInput() {
  if (!el.adminPromoCode) return;
  const chars = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789";
  const seg = () =>
    Array.from({ length: 4 }, () => chars[Math.floor(Math.random() * chars.length)]).join("");
  el.adminPromoCode.value = `ILKOR-${seg()}-${seg()}`;
}

async function submitCreatePromo(event) {
  event.preventDefault();
  if (!el.adminPromoForm) return;
  const code = el.adminPromoCode ? el.adminPromoCode.value.trim() : "";
  const plan = el.adminPromoPlan ? el.adminPromoPlan.value : "pro";
  const daysRaw = el.adminPromoDays ? el.adminPromoDays.value.trim() : "";
  const maxUses = parseInt((el.adminPromoMaxUses && el.adminPromoMaxUses.value) || "1", 10);
  const expiresIso = el.adminPromoExpires ? fromDatetimeLocalValue(el.adminPromoExpires.value) : null;

  const payload = {
    code: code || null,
    plan,
    duration_days: daysRaw === "" ? null : parseInt(daysRaw, 10),
    max_uses: Number.isFinite(maxUses) ? maxUses : 1,
    expires_at: expiresIso,
  };

  try {
    const data = await apiJson("/api/admin/promos", {
      method: "POST",
      body: JSON.stringify(payload),
    });
    if (el.adminPromoCode) el.adminPromoCode.value = "";
    if (el.adminPromoExpires) el.adminPromoExpires.value = "";
    showToast(tr("admin.toast_promo_created", { code: data.promo.code }));
    loadAdminPromos();
    loadAdminOverview();
  } catch (err) {
    showToast(err.message || tr("admin.err_create_promo"));
  }
}

const ADMIN_LOGS_PAGE_SIZE = 30;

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

function renderAdminLogs() {
  if (!el.adminLogsList) return;
  const logs = Array.isArray(state.adminLogs) ? state.adminLogs : [];
  el.adminLogsList.textContent = "";

  if (el.adminLogsEmpty) {
    el.adminLogsEmpty.classList.toggle("hidden", logs.length > 0);
  }

  logs.forEach((entry) => {
    const trEl = document.createElement("tr");

    const timeTd = document.createElement("td");
    timeTd.className = "admin-log-time";
    timeTd.textContent = entry.created_at ? formatShortDateTime(entry.created_at) : "—";

    const adminTd = document.createElement("td");
    adminTd.className = "admin-log-admin";
    adminTd.textContent = entry.admin_username || "system";

    const actionTd = document.createElement("td");
    const badge = document.createElement("span");
    badge.className = "admin-log-action-badge";
    badge.dataset.action = String(entry.action || "");
    badge.textContent = formatAdminLogActionLabel(entry.action);
    actionTd.appendChild(badge);

    const targetTd = document.createElement("td");
    targetTd.className = "admin-log-target";
    const tType = String(entry.target_type || "").trim();
    const tId = entry.target_id !== null && entry.target_id !== undefined ? String(entry.target_id) : "";
    targetTd.textContent = tType && tId ? `${tType}:${tId}` : tType || tId || "—";

    const detailsTd = document.createElement("td");
    detailsTd.className = "admin-log-details";
    const detailsStr = formatAdminLogDetails(entry.details);
    detailsTd.textContent = detailsStr;
    detailsTd.title = detailsStr;

    const ipTd = document.createElement("td");
    ipTd.className = "admin-log-ip";
    ipTd.textContent = entry.ip || "—";

    trEl.appendChild(timeTd);
    trEl.appendChild(adminTd);
    trEl.appendChild(actionTd);
    trEl.appendChild(targetTd);
    trEl.appendChild(detailsTd);
    trEl.appendChild(ipTd);
    el.adminLogsList.appendChild(trEl);
  });

  if (el.adminLogsCount) {
    el.adminLogsCount.textContent = tr("admin.logs_count", {
      shown: logs.length,
      total: Number(state.adminLogsTotal || 0),
    });
  }
  if (el.adminLogsLoadMoreBtn) {
    const hasMore = logs.length < Number(state.adminLogsTotal || 0);
    el.adminLogsLoadMoreBtn.classList.toggle("hidden", !hasMore);
    el.adminLogsLoadMoreBtn.disabled = Boolean(state.adminLogsLoading);
  }
}

async function loadAdminLogs({ reset = false } = {}) {
  if (!state.user || state.user.role !== "admin") return;
  if (state.adminLogsLoading) return;
  state.adminLogsLoading = true;
  if (el.adminLogsLoadMoreBtn) el.adminLogsLoadMoreBtn.disabled = true;

  const offset = reset ? 0 : (Array.isArray(state.adminLogs) ? state.adminLogs.length : 0);
  const params = new URLSearchParams();
  params.set("limit", String(ADMIN_LOGS_PAGE_SIZE));
  params.set("offset", String(offset));
  const actionVal = el.adminLogsActionFilter ? el.adminLogsActionFilter.value : "all";
  if (actionVal && actionVal !== "all") params.set("action", actionVal);
  const qVal = el.adminLogsSearch ? el.adminLogsSearch.value.trim() : "";
  if (qVal) params.set("q", qVal);

  try {
    const data = await apiJson(`/api/admin/logs?${params.toString()}`);
    const pageLogs = Array.isArray(data.logs) ? data.logs : [];
    state.adminLogs = reset ? pageLogs : [...(state.adminLogs || []), ...pageLogs];
    state.adminLogsTotal = Number(data.total || 0);
    renderAdminLogs();
  } catch (err) {
    showToast(err.message || tr("admin.logs_err_load"));
  } finally {
    state.adminLogsLoading = false;
    if (el.adminLogsLoadMoreBtn) el.adminLogsLoadMoreBtn.disabled = false;
  }
}
