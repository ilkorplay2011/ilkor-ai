/* Ilkor AI — Авторизация, аккаунт, подписки, промокоды, админ-панель, настройки и память. */
"use strict";


// ==========================================================================
// 2. АВТОРИЗАЦИЯ, АККАУНТ, ПОДПИСКА И АДМИН-ПАНЕЛЬ
// ==========================================================================
function handleSessionExpired() {
  if (state.abortController) stopGeneration();
  state.loadChatToken += 1;
  state.pendingAttachments = [];
  renderAttachmentsBar();
  if (el.chatInput) {
    el.chatInput.value = "";
    autoResizeTextarea();
  }
  state.memoryFacts = [];
  if (el.memoryList) renderMemoryList();
  stopSpeech();
  clearTtsAudioCache();
  closeCanvasDrawer();
  closeModelPicker();
  closeExportMenu();
  closeChatContextMenu();
  closeFolderModal();
  stopAdminLiveMonitor();
  closeSettingsModal();
  if (typeof closeCommandPalette === "function") {
    closeCommandPalette({ restoreFocus: false });
  }
  stopActivePythonRun(false);
  state.isIncognito = false;
  state.incognitoMessages = [];
  renderIncognitoUI();
  state.user = null;
  state.chats = [];
  state.folders = [];
  clearChatSearch();
  state.activeChat = null;
  state.activeChatId = null;
  saveSettings();
  renderAccountCard();
  renderSidebar();
  renderActiveChat();
  openAuthModal(state.hasUsers ? "login" : "register");
}

const AUTH_USERNAME_RE = /^[A-Za-z0-9_.\-\u0430-\u044F\u0410-\u042F\u0451\u0401]{3,32}$/;

function hasTranslationKey(key) {
  const dictMap = typeof window !== "undefined" ? window.TRANSLATIONS : null;
  if (!dictMap || !key) return false;
  const lang = currentLang();
  return Boolean(
    (dictMap[lang] && Object.prototype.hasOwnProperty.call(dictMap[lang], key)) ||
      (dictMap.en && Object.prototype.hasOwnProperty.call(dictMap.en, key))
  );
}

function resolveAuthErrorMessage(errorCode, fallbackMessage = "", i18nErrorKey = "") {
  if (i18nErrorKey && hasTranslationKey(i18nErrorKey)) {
    return tr(i18nErrorKey);
  }
  const cleanCode = String(errorCode || "").trim();
  if (cleanCode) {
    const i18nKey = `auth.errors.${cleanCode}`;
    if (hasTranslationKey(i18nKey)) {
      return tr(i18nKey);
    }
  }
  const fallback = String(fallbackMessage || "").trim();
  return fallback || tr("auth.errors.unknown");
}

function showAuthError(errorCode, fallbackMessage = "", i18nErrorKey = "") {
  if (!el.authError) return;
  const cleanCode = String(errorCode || "").trim();
  const cleanFallback = String(fallbackMessage || "").trim();
  const cleanI18nKey = String(i18nErrorKey || "").trim();

  if (cleanCode) {
    el.authError.dataset.errorCode = cleanCode;
  } else {
    delete el.authError.dataset.errorCode;
  }
  if (cleanFallback) {
    el.authError.dataset.errorFallback = cleanFallback;
  } else {
    delete el.authError.dataset.errorFallback;
  }
  if (cleanI18nKey) {
    el.authError.dataset.i18nErrorKey = cleanI18nKey;
  } else {
    delete el.authError.dataset.i18nErrorKey;
  }

  el.authError.textContent = resolveAuthErrorMessage(cleanCode, cleanFallback, cleanI18nKey);
  el.authError.classList.remove("hidden");
}

function clearAuthError() {
  if (!el.authError) return;
  delete el.authError.dataset.errorCode;
  delete el.authError.dataset.errorFallback;
  delete el.authError.dataset.i18nErrorKey;
  el.authError.textContent = "";
  el.authError.classList.add("hidden");
}

function refreshAuthErrorText() {
  if (!el.authError || el.authError.classList.contains("hidden")) return;
  el.authError.textContent = resolveAuthErrorMessage(
    el.authError.dataset.errorCode || "",
    el.authError.dataset.errorFallback || "",
    el.authError.dataset.i18nErrorKey || ""
  );
}

function setPasswordToggleState(btn, visible) {
  if (!btn) return;
  const inputId = btn.dataset.passwordToggle;
  const input = inputId ? document.getElementById(inputId) : null;
  const isVisible = Boolean(visible);
  if (input) {
    input.type = isVisible ? "text" : "password";
  }
  btn.classList.toggle("is-visible", isVisible);
  btn.setAttribute("aria-pressed", isVisible ? "true" : "false");
  const labelKey = isVisible ? "password.hide" : "password.show";
  btn.setAttribute("data-i18n-aria-label", labelKey);
  btn.setAttribute("aria-label", tr(labelKey));
}

function togglePasswordVisibility(btn) {
  if (!btn) return;
  const isCurrentlyVisible = btn.classList.contains("is-visible");
  setPasswordToggleState(btn, !isCurrentlyVisible);
}

function resetPasswordVisibility(rootEl = document) {
  if (!rootEl || typeof rootEl.querySelectorAll !== "function") return;
  rootEl.querySelectorAll(".password-toggle-btn[data-password-toggle]").forEach((btn) => {
    setPasswordToggleState(btn, false);
  });
}

function refreshPasswordToggleLabels() {
  if (!Array.isArray(el.passwordToggleButtons)) return;
  el.passwordToggleButtons.forEach((btn) => {
    const isVisible = btn.classList.contains("is-visible");
    const labelKey = isVisible ? "password.hide" : "password.show";
    btn.setAttribute("data-i18n-aria-label", labelKey);
    btn.setAttribute("aria-label", tr(labelKey));
  });
}

function openAuthModal(tab) {
  const regBlocked = Boolean(state.hasUsers && state.registrationEnabled === false);
  state.authMode = tab === "register" && !regBlocked ? "register" : "login";
  el.authTabButtons.forEach((btn) => {
    const isRegBtn = btn.dataset.authTab === "register";
    btn.classList.toggle("hidden", isRegBtn && regBlocked);
    btn.classList.toggle("active", btn.dataset.authTab === state.authMode);
  });
  el.authSubmitBtn.textContent =
    state.authMode === "register" ? tr("auth.submit_register") : tr("auth.submit_login");
  el.authPassword.setAttribute(
    "autocomplete",
    state.authMode === "register" ? "new-password" : "current-password"
  );
  if (state.authMode === "register") {
    el.authPassword.setAttribute("minlength", "8");
  } else {
    el.authPassword.removeAttribute("minlength");
  }
  if (el.authLangSelect) {
    el.authLangSelect.value = currentLang();
  }
  el.firstAdminNotice.classList.toggle(
    "hidden",
    !(state.authMode === "register" && !state.hasUsers)
  );
  resetPasswordVisibility(el.authForm);
  clearAuthError();
  el.authOverlay.classList.remove("hidden");
  el.authUsername.focus();
}

function closeAuthModal() {
  el.authOverlay.classList.add("hidden");
  el.authPassword.value = "";
  resetPasswordVisibility(el.authForm);
  clearAuthError();
}

function renderAccountCard() {
  if (!state.user) {
    el.accountCard.classList.add("hidden");
    el.adminTabBtn.classList.add("hidden");
    renderWelcomeGreeting();
    renderModelPicker();
    renderThinkingToggle();
    return;
  }

  const u = state.user;
  el.accountCard.classList.remove("hidden");
  el.accountUsername.textContent = u.username;
  renderWelcomeGreeting();

  el.accountProBadge.classList.toggle("hidden", u.plan !== "pro");
  el.adminTabBtn.classList.toggle("hidden", u.role !== "admin");

  updateSidebarQuotaBadge();

  enforceAllowedModeForCurrentUser();
  renderSubscriptionPanel();
  renderSearchControls();
  renderModelPicker();
  renderThinkingToggle();
}

function formatShortDateTime(isoStr) {
  if (!isoStr) return "—";
  const d = new Date(isoStr);
  if (Number.isNaN(d.getTime())) return String(isoStr);
  const lang = currentLang();
  const locale = lang === "ru" ? "ru-RU" : lang === "ka" ? "ka-GE" : "en-US";
  return d.toLocaleString(locale, {
    day: "2-digit",
    month: "2-digit",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

function toDatetimeLocalValue(isoStr) {
  if (!isoStr) return "";
  const d = new Date(isoStr);
  if (Number.isNaN(d.getTime())) return "";
  const pad = (n) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`;
}

function fromDatetimeLocalValue(localVal) {
  const clean = String(localVal || "").trim();
  if (!clean) return null;
  const d = new Date(clean);
  if (Number.isNaN(d.getTime())) return null;
  return d.toISOString();
}

function formatSubscriptionLabel(userObj) {
  if (!userObj || userObj.plan !== "pro") return "Free";
  if (!userObj.subscription_expires_at) return tr("sub.label_pro_forever");
  return tr("sub.label_pro_until", { date: formatShortDateTime(userObj.subscription_expires_at) });
}

function renderSubscriptionPanel() {
  if (!state.user) return;
  const u = state.user;
  const isPro = u.plan === "pro";
  el.planCardFree.classList.toggle("is-current", !isPro);
  el.planCardPro.classList.toggle("is-current", isPro);
  el.freePlanStatus.textContent = isPro ? tr("sub.free_base") : tr("sub.free_current");

  if (el.proPlanStatus) {
    if (isPro) {
      el.proPlanStatus.textContent = u.subscription_expires_at
        ? tr("sub.pro_active_until", { date: formatShortDateTime(u.subscription_expires_at) })
        : tr("sub.pro_active_forever");
    } else {
      el.proPlanStatus.textContent = tr("sub.pro_by_promo");
    }
  }

  if (el.proPromoNotice) {
    el.proPromoNotice.classList.toggle("hidden", isPro);
    el.proPromoNotice.textContent = tr("sub.pro_notice");
  }

  if (el.promoRedeemTitle) {
    el.promoRedeemTitle.textContent = isPro
      ? tr("sub.promo_extend_title")
      : tr("sub.promo_activate_title");
  }
  if (el.promoRedeemSubtitle) {
    el.promoRedeemSubtitle.textContent = isPro
      ? u.subscription_expires_at
        ? tr("sub.promo_extend_sub")
        : tr("sub.promo_forever_sub")
      : tr("sub.promo_activate_sub");
  }

  if (el.subscriptionStatusBanner) {
    const q = u.quota || {};
    const m = q.models || {};
    const quotaDesc = q.unlimited
      ? tr("sub.status_unlimited_all")
      : [
          (m["ilkor-1.5-flash-lite"] || m["ilkor-flash-lite"])
            ? `1.5 Lite: ${formatModelQuotaText(m["ilkor-1.5-flash-lite"] || m["ilkor-flash-lite"])}`
            : "",
          m["ilkor-flash"] ? `1.5 Flash: ${formatModelQuotaText(m["ilkor-flash"])}` : "",
          m["ilkor-pro"] ? `1.0 Pro: ${formatModelQuotaText(m["ilkor-pro"])}` : "",
        ]
          .filter(Boolean)
          .join(" \u2022 ") || `${q.used || 0}/${q.limit || 20}`;
    el.subscriptionStatusBanner.textContent = tr("sub.status_banner", {
      plan: formatSubscriptionLabel(u),
      quota: quotaDesc,
    });
  }
}

async function submitAuthForm(event) {
  event.preventDefault();
  const username = el.authUsername.value.trim();
  const password = el.authPassword.value;
  clearAuthError();

  if (!username || !password) {
    showAuthError("missing_fields");
    return;
  }
  if (state.authMode === "register") {
    if (!AUTH_USERNAME_RE.test(username)) {
      showAuthError("invalid_username");
      return;
    }
    if (password.length < 8) {
      showAuthError("password_too_short");
      return;
    }
    if (!(/\p{L}/u.test(password) && /\d/.test(password))) {
      showAuthError("password_needs_letters_and_digits");
      return;
    }
  }

  const endpoint =
    state.authMode === "register" ? "/api/auth/register" : "/api/auth/login";
  try {
    const data = await apiJson(endpoint, {
      method: "POST",
      body: JSON.stringify({ username, password }),
    });
    state.user = data.user;
    state.hasUsers = true;
    closeAuthModal();
    renderAccountCard();
    await Promise.all([initializeChats(), loadMemoryFacts()]);
    showToast(tr("auth.welcome_toast", { username: state.user.username }));
  } catch (err) {
    let code = (err && err.errorCode) || "";
    if (!code && err && err.status === 429) code = "rate_limited";
    if (!code && err && err.status >= 500) code = "server_error";
    showAuthError(code, (err && (err.rawError || err.message)) || "");
  }
}

async function logout() {
  stopSpeech();
  if (state.isStreaming) stopGeneration();
  try {
    await apiJson("/api/auth/logout", { method: "POST" });
  } catch {
    // Игнорируем ошибку при выходе
  }
  handleSessionExpired();
}

async function redeemPromoCode(event) {
  event.preventDefault();
  if (!el.promoCodeInput || !el.promoRedeemMsg) return;
  const code = el.promoCodeInput.value.trim();
  if (!code) return;

  el.promoRedeemMsg.classList.add("hidden");
  el.promoRedeemMsg.classList.remove("is-error");
  if (el.promoRedeemBtn) el.promoRedeemBtn.disabled = true;

  try {
    const data = await apiJson("/api/subscription/promo", {
      method: "POST",
      body: JSON.stringify({ code }),
    });
    state.user = data.user;
    el.promoCodeInput.value = "";
    renderAccountCard();
    const successText =
      data.message && !(currentLang() !== "ru" && /[\u0400-\u04FF]/.test(data.message))
        ? data.message
        : tr("sub.promo_success");
    el.promoRedeemMsg.textContent = successText;
    el.promoRedeemMsg.classList.remove("hidden");
    showToast(successText);
  } catch (err) {
    const localizedErr = resolveApiErrorMessage(
      err && err.errorCode,
      (err && err.message) || tr("sub.promo_err")
    );
    el.promoRedeemMsg.textContent = localizedErr || tr("sub.promo_err");
    el.promoRedeemMsg.classList.add("is-error");
    el.promoRedeemMsg.classList.remove("hidden");
  } finally {
    if (el.promoRedeemBtn) el.promoRedeemBtn.disabled = false;
  }
}

// ==========================================================================
// 3. МОДАЛЬНОЕ ОКНО НАСТРОЕК И ГЛОБАЛЬНАЯ ПАМЯТЬ
// ==========================================================================
function openSettingsNavMenu() {
  if (!el.settingsNavMenu || !el.settingsNavTrigger) return;
  state.settingsNavOpen = true;
  el.settingsNavMenu.classList.remove("hidden");
  el.settingsNavTrigger.setAttribute("aria-expanded", "true");
  if (el.settingsNavDropdown) el.settingsNavDropdown.classList.add("open");
}

function closeSettingsNavMenu() {
  state.settingsNavOpen = false;
  if (el.settingsNavMenu) el.settingsNavMenu.classList.add("hidden");
  if (el.settingsNavTrigger) el.settingsNavTrigger.setAttribute("aria-expanded", "false");
  if (el.settingsNavDropdown) el.settingsNavDropdown.classList.remove("open");
}

function toggleSettingsNavMenu(event) {
  if (event) event.stopPropagation();
  if (state.settingsNavOpen) {
    closeSettingsNavMenu();
  } else {
    openSettingsNavMenu();
  }
}

function updateSettingsNavTrigger(tabName) {
  const items = Array.isArray(el.settingsNavItems) ? el.settingsNavItems : [];
  const activeItem =
    items.find((btn) => btn.dataset.settingsTab === tabName) || items[0];
  if (!activeItem) return;

  if (el.settingsNavTriggerIcon) {
    const srcIcon = activeItem.querySelector(".settings-nav-item-icon svg");
    el.settingsNavTriggerIcon.innerHTML = "";
    if (srcIcon) {
      el.settingsNavTriggerIcon.appendChild(srcIcon.cloneNode(true));
    }
  }
  if (el.settingsNavTriggerLabel) {
    const srcLabel = activeItem.querySelector(".settings-nav-item-label");
    const i18nKey = srcLabel ? srcLabel.getAttribute("data-i18n") : "";
    if (i18nKey) {
      el.settingsNavTriggerLabel.setAttribute("data-i18n", i18nKey);
      el.settingsNavTriggerLabel.textContent = tr(i18nKey);
    } else if (srcLabel) {
      el.settingsNavTriggerLabel.textContent = srcLabel.textContent;
    }
  }
}


function openSettingsModal(tabName = "interface") {
  el.settingsModal.classList.remove("hidden");
  closeSettingsNavMenu();
  switchSettingsTab(tabName);
}

function closeSettingsModal() {
  stopAdminLiveMonitor();
  closeSettingsNavMenu();
  closeSecurityPasswordForm();
  closeAdminUserModal();
  el.settingsModal.classList.add("hidden");
}

function switchSettingsTab(tabName) {
  const validTabs = ["interface", "memory", "subscription", "security", "admin"];
  let targetTab = validTabs.includes(tabName) ? tabName : "interface";
  if (targetTab === "admin" && (!state.user || state.user.role !== "admin")) {
    targetTab = "interface";
  }
  state.activeSettingsTab = targetTab;
  closeSettingsNavMenu();

  if (Array.isArray(el.settingsNavItems)) {
    el.settingsNavItems.forEach((btn) => {
      const isActive = btn.dataset.settingsTab === targetTab;
      btn.classList.toggle("active", isActive);
      btn.setAttribute("aria-checked", isActive ? "true" : "false");
    });
  }
  updateSettingsNavTrigger(targetTab);

  if (el.settingsModalCard) {
    el.settingsModalCard.classList.toggle("modal-card-wide", targetTab === "admin");
  }
  if (el.tabInterface) el.tabInterface.classList.toggle("hidden", targetTab !== "interface");
  if (el.tabMemory) el.tabMemory.classList.toggle("hidden", targetTab !== "memory");
  if (el.tabSubscription) el.tabSubscription.classList.toggle("hidden", targetTab !== "subscription");
  if (el.tabSecurity) el.tabSecurity.classList.toggle("hidden", targetTab !== "security");
  if (el.tabAdmin) el.tabAdmin.classList.toggle("hidden", targetTab !== "admin");

  if (targetTab !== "security") {
    closeSecurityPasswordForm();
  }
  if (targetTab !== "admin") {
    stopAdminLiveMonitor();
  }
  if (targetTab === "interface") {
    if (el.interfaceLangSelect) el.interfaceLangSelect.value = currentLang();
    applyTheme(state.theme, false);
  }
  if (targetTab === "memory") loadMemoryFacts();
  if (targetTab === "subscription") renderSubscriptionPanel();
  if (targetTab === "security") loadSecurityTab();
  if (targetTab === "admin") {
    loadAdminDashboard();
    startAdminLiveMonitor();
  }
}


async function loadMemoryFacts() {
  if (!state.user) return;
  try {
    const data = await apiJson("/api/memory");
    state.memoryFacts = Array.isArray(data.facts) ? data.facts : [];
    renderMemoryList();
  } catch {
    // Ignore background memory load errors
  }
}

function renderMemoryList() {
  el.memoryList.innerHTML = "";
  if (!state.memoryFacts.length) {
    el.memoryList.innerHTML = `<p class="empty-hint">${escapeHtml(tr("memory.empty"))}</p>`;
    return;
  }

  state.memoryFacts.forEach((item) => {
    const row = document.createElement("div");
    row.className = "memory-item";

    const body = document.createElement("div");
    body.className = "memory-item-body";

    const catTag = document.createElement("span");
    catTag.className = "memory-cat-tag";
    catTag.textContent = getCategoryLabel(item.category);

    const textSpan = document.createElement("span");
    textSpan.className = "memory-fact-text";
    textSpan.textContent = item.fact;

    const delBtn = document.createElement("button");
    delBtn.type = "button";
    delBtn.className = "icon-btn";
    delBtn.title = tr("memory.delete_title");
    delBtn.setAttribute("aria-label", tr("memory.delete_title"));
    delBtn.appendChild(createSvgIcon("x", "ui-icon-xs"));
    delBtn.addEventListener("click", () => deleteMemoryFact(item.id));

    body.appendChild(catTag);
    body.appendChild(textSpan);
    row.appendChild(body);
    row.appendChild(delBtn);
    el.memoryList.appendChild(row);
  });
}

async function addMemoryFactManually(event) {
  event.preventDefault();
  const fact = el.memoryFactInput.value.trim();
  if (!fact) return;
  try {
    const res = await apiJson("/api/memory", {
      method: "POST",
      body: JSON.stringify({ fact, category: "general" }),
    });
    el.memoryFactInput.value = "";
    if (res.duplicate) {
      showToast(tr("memory.toast_duplicate"));
    } else {
      showToast(tr("memory.toast_saved"));
    }
    await loadMemoryFacts();
  } catch (err) {
    showToast(err.message || tr("memory.toast_add_err"));
  }
}

async function deleteMemoryFact(factId) {
  try {
    await apiJson(`/api/memory/${factId}`, { method: "DELETE" });
    state.memoryFacts = state.memoryFacts.filter((f) => f.id !== factId);
    renderMemoryList();
  } catch (err) {
    showToast(err.message || tr("memory.toast_del_err"));
  }
}

async function clearAllMemory() {
  try {
    const res = await apiJson("/api/memory", { method: "DELETE" });
    state.memoryFacts = [];
    renderMemoryList();
    showToast(tr("memory.toast_cleared", { count: res.cleared || 0 }));
  } catch (err) {
    showToast(err.message || tr("memory.toast_clear_err"));
  }
}

async function rememberMessage(msg, btnEl) {
  if (state.isIncognito) {
    showToast(tr("memory.toast_incognito"));
    return;
  }
  try {
    btnEl.disabled = true;
    const res = await apiJson("/api/memory/extract", {
      method: "POST",
      body: JSON.stringify({
        chat_id: state.activeChatId,
        message_id: msg.id || null,
        assistant_text: msg.content || "",
      }),
    });
    state.memoryFacts = Array.isArray(res.facts) ? res.facts : state.memoryFacts;
    const addedCount = (res.added || []).length;
    if (addedCount > 0) {
      showToast(tr("memory.toast_extracted", { count: addedCount, fact: res.added[0].fact }));
    } else {
      showToast(tr("memory.toast_no_new"));
    }
  } catch (err) {
    showToast(err.message || tr("memory.toast_extract_err"));
  } finally {
    btnEl.disabled = false;
  }
}
