/* Ilkor AI — Точка входа: базовые UI-хелперы, привязка обработчиков событий и запуск приложения. */
"use strict";


// ==========================================================================
// 10. ОБРАБОТЧИКИ СОБЫТИЙ И СТАРТ ПРИЛОЖЕНИЯ
// ==========================================================================
function autoResizeTextarea() {
  el.chatInput.style.height = "auto";
  const maxHeight = 200;
  const nextHeight = Math.min(el.chatInput.scrollHeight, maxHeight);
  el.chatInput.style.height = `${nextHeight}px`;
  el.chatInput.style.overflowY = el.chatInput.scrollHeight > maxHeight ? "auto" : "hidden";
}

function openMobileSidebar() {
  el.sidebar.classList.add("open");
  el.sidebarBackdrop.classList.add("visible");
}

function closeMobileSidebar() {
  el.sidebar.classList.remove("open");
  el.sidebarBackdrop.classList.remove("visible");
}


function bindEvents() {
  el.newChatBtn.addEventListener("click", () => createNewChat(true));
  if (el.shareChatBtn) {
    el.shareChatBtn.addEventListener("click", shareActiveConversation);
  }
  if (el.unshareChatBtn) {
    el.unshareChatBtn.addEventListener("click", unshareActiveConversation);
  }
  if (el.exportMenuTrigger) {
    el.exportMenuTrigger.addEventListener("click", toggleExportMenu);
  }
  if (Array.isArray(el.exportMenuItems)) {
    el.exportMenuItems.forEach((item) => {
      item.addEventListener("click", () => {
        const format = item.dataset.exportFormat;
        closeExportMenu();
        if (format) handleExportFormat(format);
      });
    });
  }
  if (el.incognitoChatBtn) {
    el.incognitoChatBtn.addEventListener("click", enterIncognitoMode);
  }
  if (el.newFolderBtn) {
    el.newFolderBtn.addEventListener("click", () => openFolderModal(null));
  }
  if (el.chatSortSelect) {
    el.chatSortSelect.value = state.chatSort;
    el.chatSortSelect.addEventListener("change", () => {
      const nextSort = el.chatSortSelect.value;
      state.chatSort =
        nextSort === "created" || nextSort === "alpha" ? nextSort : "updated";
      saveSidebarPrefs();
      sortChatsInState();
      closeChatContextMenu();
      renderSidebar();
    });
  }
  if (Array.isArray(el.folderColorButtons)) {
    el.folderColorButtons.forEach((btn) => {
      btn.addEventListener("click", () => {
        setSelectedFolderColor(btn.dataset.folderColor);
      });
    });
  }
  if (el.closeFolderModalBtn) {
    el.closeFolderModalBtn.addEventListener("click", closeFolderModal);
  }
  if (el.folderCancelBtn) {
    el.folderCancelBtn.addEventListener("click", closeFolderModal);
  }
  if (el.folderModal) {
    el.folderModal.addEventListener("click", (event) => {
      if (event.target === el.folderModal) closeFolderModal();
    });
  }
  if (el.folderModalForm) {
    el.folderModalForm.addEventListener("submit", handleFolderModalSubmit);
  }
  if (el.folderDeleteBtn) {
    el.folderDeleteBtn.addEventListener("click", handleFolderDelete);
  }
  if (el.chatList) {
    el.chatList.addEventListener("scroll", () => {
      if (state.openChatMenuId) closeChatContextMenu();
    });
  }
  window.addEventListener("resize", () => {
    if (state.openChatMenuId) closeChatContextMenu();
  });
  if (el.chatSearchInput) {
    el.chatSearchInput.addEventListener("input", handleChatSearchInput);
    el.chatSearchInput.addEventListener("keydown", (event) => {
      if (event.key === "Escape" && el.chatSearchInput.value) {
        event.preventDefault();
        event.stopPropagation();
        clearChatSearch({ focus: true });
      }
    });
  }
  if (el.chatSearchClear) {
    el.chatSearchClear.addEventListener("click", () => clearChatSearch({ focus: true }));
  }
  if (el.exitIncognitoBtn) {
    el.exitIncognitoBtn.addEventListener("click", exitIncognitoMode);
  }
  if (el.refreshStatusBtn) {
    el.refreshStatusBtn.addEventListener("click", checkOllamaStatus);
  }
  el.mobileMenuBtn.addEventListener("click", openMobileSidebar);
  el.closeSidebarBtn.addEventListener("click", closeMobileSidebar);
  el.sidebarBackdrop.addEventListener("click", closeMobileSidebar);
  el.stopBtn.addEventListener("click", stopGeneration);

  if (el.interfaceLangSelect) {
    el.interfaceLangSelect.value = currentLang();
    el.interfaceLangSelect.addEventListener("change", () => {
      if (typeof window.setLang === "function") {
        window.setLang(el.interfaceLangSelect.value);
      }
    });
  }
  if (el.authLangSelect) {
    el.authLangSelect.value = currentLang();
    el.authLangSelect.addEventListener("change", () => {
      if (typeof window.setLang === "function") {
        window.setLang(el.authLangSelect.value);
      }
    });
  }

  if (Array.isArray(el.themeCards)) {
    el.themeCards.forEach((card) => {
      card.addEventListener("click", () => {
        applyTheme(card.dataset.themeOption, true);
      });
    });
  }

  if (el.modelPickerTrigger) {
    el.modelPickerTrigger.addEventListener("click", toggleModelPicker);
  }

  document.addEventListener("click", (event) => {
    if (state.openChatMenuId && el.chatContextMenu && !el.chatContextMenu.contains(event.target)) {
      const clickedMore =
        event.target && event.target.closest && event.target.closest(".chat-more-btn");
      if (!clickedMore) {
        closeChatContextMenu();
      }
    }
    if (state.exportMenuOpen && el.exportMenu && !el.exportMenu.contains(event.target)) {
      closeExportMenu();
    }
    if (
      state.settingsNavOpen &&
      el.settingsNavDropdown &&
      !el.settingsNavDropdown.contains(event.target)
    ) {
      closeSettingsNavMenu();
    }
    if (
      state.thinkingDepthPopoverOpen &&
      el.thinkingDepthPicker &&
      !el.thinkingDepthPicker.contains(event.target)
    ) {
      closeThinkingDepthPopover();
    }
    if (!state.modelPickerOpen || !el.modelPicker) return;
    if (!el.modelPicker.contains(event.target)) {
      closeModelPicker();
    } else if (el.modelPickerSecondary && !el.modelPickerSecondary.contains(event.target)) {
      closeSecondarySubmenu();
    }
  });

  if (el.micBtn) {
    el.micBtn.addEventListener("click", toggleVoiceDictation);
  }

  el.webSearchBtn.addEventListener("click", () => {
    if (!userCanUseWebSearch()) {
      showToast(tr("chat.web_disabled"));
      return;
    }
    state.searchMode = state.searchMode === "web" ? "off" : "web";
    saveSettings();
    renderSearchControls();
  });

  el.targetedSearchBtn.addEventListener("click", () => {
    if (!userCanUseWebSearch()) {
      showToast(tr("chat.web_disabled"));
      return;
    }
    state.searchMode = state.searchMode === "targeted" ? "off" : "targeted";
    saveSettings();
    renderSearchControls();
  });

  if (el.thinkingToggleBtn) {
    el.thinkingToggleBtn.addEventListener("click", () => {
      const info = getThinkingStateForCurrentMode();
      if (!info.supported) {
        showToast(info.title);
        return;
      }
      const depthActive = normalizeThinkingLevel(state.thinkingLevel) !== "auto";
      if (depthActive) {
        if (info.enabled) {
          state.thinkingManualOffForDepth = true;
          state.thinkingPrefs[info.modeKey] = false;
        } else {
          state.thinkingManualOffForDepth = false;
          state.thinkingPrefs[info.modeKey] = true;
        }
      } else if (info.modeKey === "auto") {
        const cur = state.thinkingPrefs.auto;
        state.thinkingPrefs.auto = cur === null ? true : cur === true ? false : null;
      } else {
        state.thinkingPrefs[info.modeKey] = !info.enabled;
      }
      saveSettings();
      renderThinkingToggle();
    });
  }

  if (el.thinkingDepthBtn) {
    el.thinkingDepthBtn.addEventListener("click", (event) => {
      const info = getThinkingStateForCurrentMode();
      if (!info.supported) {
        if (event) event.stopPropagation();
        showToast(info.title);
        return;
      }
      toggleThinkingDepthPopover(event);
    });
  }

  el.presetChips.forEach((chip) => {
    chip.addEventListener("click", () => {
      const presetId = chip.dataset.preset;
      if (!presetId) return;
      if (state.selectedPresets.includes(presetId)) {
        state.selectedPresets = state.selectedPresets.filter((p) => p !== presetId);
      } else {
        state.selectedPresets = [...state.selectedPresets, presetId];
      }
      saveSettings();
      renderSearchControls();
    });
  });

  el.customDomainsInput.addEventListener("input", () => {
    state.customDomains = el.customDomainsInput.value;
    saveSettings();
  });

  el.attachFileBtn.addEventListener("click", () => {
    if (!userCanUploadFiles()) {
      showToast(tr("chat.files_disabled"));
      return;
    }
    el.fileUploadInput.click();
  });
  el.fileUploadInput.addEventListener("change", () => {
    handleFilesSelected(el.fileUploadInput.files);
  });

  el.starterCards.forEach((card) => {
    card.addEventListener("click", () => {
      const prompt = card.dataset.prompt || "";
      if (prompt) sendMessage(prompt);
    });
  });

  el.toolStubButtons.forEach((btn) => {
    btn.addEventListener("click", () => {
      const key = btn.dataset.stub;
      showToast(getStubMessage(key));
    });
  });

  el.chatInput.addEventListener("input", autoResizeTextarea);

  el.chatInput.addEventListener("paste", (event) => {
    const clipboardData = event.clipboardData;
    if (!clipboardData || !clipboardData.items) return;
    const pastedImages = [];
    for (let i = 0; i < clipboardData.items.length; i += 1) {
      const item = clipboardData.items[i];
      if (item.kind === "file" && item.type && item.type.startsWith("image/")) {
        const blob = item.getAsFile();
        if (blob) {
          const ext = item.type === "image/png" ? "png" : item.type === "image/webp" ? "webp" : "jpg";
          const namedFile =
            blob.name && blob.name !== "image.png"
              ? blob
              : new File([blob], `pasted-image-${Date.now()}-${i + 1}.${ext}`, {
                  type: item.type,
                });
          pastedImages.push(namedFile);
        }
      }
    }
    if (pastedImages.length > 0) {
      event.preventDefault();
      if (!userCanUploadFiles()) {
        showToast(tr("chat.files_disabled"));
        return;
      }
      handleFilesSelected(pastedImages);
    }
  });

  el.chatInput.addEventListener("input", () => {
    state.pendingVoiceInput = false;
    autoResizeTextarea();
  });

  el.chatInput.addEventListener("keydown", (event) => {
    if (event.key === "Enter" && !event.shiftKey && !event.isComposing) {
      event.preventDefault();
      sendMessage(el.chatInput.value);
    }
  });

  el.chatForm.addEventListener("submit", (event) => {
    event.preventDefault();
    sendMessage(el.chatInput.value);
  });

  // Авторизация
  el.authTabButtons.forEach((btn) => {
    btn.addEventListener("click", () => openAuthModal(btn.dataset.authTab));
  });
  el.authForm.addEventListener("submit", submitAuthForm);
  el.logoutBtn.addEventListener("click", logout);

  // Кнопки показа/скрытия пароля
  if (Array.isArray(el.passwordToggleButtons)) {
    el.passwordToggleButtons.forEach((btn) => {
      btn.addEventListener("click", () => togglePasswordVisibility(btn));
    });
  }

  // Настройки
  el.openSettingsBtn.addEventListener("click", () => openSettingsModal("interface"));
  el.closeSettingsBtn.addEventListener("click", closeSettingsModal);
  el.settingsModal.addEventListener("click", (e) => {
    if (e.target === el.settingsModal) closeSettingsModal();
  });
  if (el.settingsNavTrigger) {
    el.settingsNavTrigger.addEventListener("click", toggleSettingsNavMenu);
  }
  if (Array.isArray(el.settingsNavItems)) {
    el.settingsNavItems.forEach((btn) => {
      btn.addEventListener("click", () => switchSettingsTab(btn.dataset.settingsTab));
    });
  }
  el.memoryAddForm.addEventListener("submit", addMemoryFactManually);
  el.memoryClearBtn.addEventListener("click", clearAllMemory);
  if (el.promoRedeemForm) {
    el.promoRedeemForm.addEventListener("submit", redeemPromoCode);
  }
  if (el.securityPwToggleBtn) {
    el.securityPwToggleBtn.addEventListener("click", openSecurityPasswordForm);
  }
  if (el.securityPwCancelBtn) {
    el.securityPwCancelBtn.addEventListener("click", closeSecurityPasswordForm);
  }
  if (el.securityPasswordForm) {
    el.securityPasswordForm.addEventListener("submit", submitSecurityPasswordChange);
  }
  if (el.securityNewPw) {
    el.securityNewPw.addEventListener("input", updateSecurityPasswordStrengthUI);
  }
  if (el.securityRefreshBtn) {
    el.securityRefreshBtn.addEventListener("click", loadSecurityTab);
  }
  if (el.securityRevokeAllBtn) {
    el.securityRevokeAllBtn.addEventListener("click", revokeAllOtherSessionsUI);
  }
  el.adminRefreshBtn.addEventListener("click", loadAdminDashboard);
  if (el.adminExportFeedbackBtn) {
    el.adminExportFeedbackBtn.addEventListener("click", exportAdminFeedbackDataset);
  }
  if (el.adminLimitsForm) {
    el.adminLimitsForm.addEventListener("submit", saveGlobalLimits);
  }
  el.adminSubtabButtons.forEach((btn) => {
    btn.addEventListener("click", () => switchAdminSubtab(btn.dataset.adminSubtab));
  });
  if (el.adminUserSearch) {
    el.adminUserSearch.addEventListener("input", () => {
      clearTimeout(state.adminSearchTimer);
      state.adminSearchTimer = setTimeout(loadAdminUsers, 220);
    });
  }
  if (el.adminFilterPlan) {
    el.adminFilterPlan.addEventListener("change", loadAdminUsers);
  }
  if (el.adminFilterStatus) {
    el.adminFilterStatus.addEventListener("change", loadAdminUsers);
  }
  if (el.adminPromoGenBtn) {
    el.adminPromoGenBtn.addEventListener("click", generateRandomPromoIntoInput);
  }
  if (el.adminPromoForm) {
    el.adminPromoForm.addEventListener("submit", submitCreatePromo);
  }
  if (el.adminLogsActionFilter) {
    el.adminLogsActionFilter.addEventListener("change", () => loadAdminLogs({ reset: true }));
  }
  if (el.adminLogsSearch) {
    el.adminLogsSearch.addEventListener("input", () => {
      clearTimeout(state.adminLogsSearchTimer);
      state.adminLogsSearchTimer = setTimeout(() => loadAdminLogs({ reset: true }), 220);
    });
  }
  if (el.adminLogsRefreshBtn) {
    el.adminLogsRefreshBtn.addEventListener("click", () => loadAdminLogs({ reset: true }));
  }
  if (el.adminLogsLoadMoreBtn) {
    el.adminLogsLoadMoreBtn.addEventListener("click", () => loadAdminLogs({ reset: false }));
  }
  if (el.adminUserModalClose) {
    el.adminUserModalClose.addEventListener("click", closeAdminUserModal);
  }
  if (el.adminUserModal) {
    el.adminUserModal.addEventListener("click", (e) => {
      if (e.target === el.adminUserModal) closeAdminUserModal();
    });
  }
  el.adminQuickSubButtons.forEach((btn) => {
    btn.addEventListener("click", () => applyQuickSubscription(btn.dataset.quickSub));
  });
  if (el.adminSaveUserBtn) {
    el.adminSaveUserBtn.addEventListener("click", saveAdminUserDetails);
  }
  if (el.adminResetQuotaBtn) {
    el.adminResetQuotaBtn.addEventListener("click", resetSelectedUserQuota);
  }
  if (el.adminToggleBlockBtn) {
    el.adminToggleBlockBtn.addEventListener("click", toggleSelectedUserBlock);
  }

  // Озвучка (edge-tts)
  populateVoices();
  if (el.ttsQuickVoice) {
    el.ttsQuickVoice.addEventListener("change", () => {
      state.ttsVoice = el.ttsQuickVoice.value || "auto";
      saveSettings();
      restartActiveSpeechIfRunning();
    });
  }
  if (el.ttsPauseBtn) {
    el.ttsPauseBtn.addEventListener("click", togglePauseSpeech);
  }
  if (el.ttsStopBtn) {
    el.ttsStopBtn.addEventListener("click", stopSpeech);
  }

  // Живой предпросмотр (Canvas Drawer)
  if (el.canvasCloseBtn) {
    el.canvasCloseBtn.addEventListener("click", closeCanvasDrawer);
  }
  el.canvasTabButtons.forEach((btn) => {
    btn.addEventListener("click", () => setCanvasTab(btn.dataset.canvasTab));
  });
  el.canvasViewportButtons.forEach((btn) => {
    btn.addEventListener("click", () => setCanvasViewport(btn.dataset.canvasViewport));
  });
  if (el.canvasReloadBtn) {
    el.canvasReloadBtn.addEventListener("click", reloadCanvasPreview);
  }
  if (el.canvasDownloadBtn) {
    el.canvasDownloadBtn.addEventListener("click", downloadCanvasHtml);
  }
  if (el.canvasCopyCodeBtn) {
    el.canvasCopyCodeBtn.addEventListener("click", async () => {
      if (!state.canvasHtml) return;
      const copied = await copyToClipboard(state.canvasHtml);
      if (copied) {
        setButtonIconText(el.canvasCopyCodeBtn, "check", tr("canvas.copied"), "ui-icon-xs");
        el.canvasCopyCodeBtn.classList.add("copied");
        setTimeout(() => {
          el.canvasCopyCodeBtn.textContent = tr("canvas.copy_code");
          el.canvasCopyCodeBtn.classList.remove("copied");
        }, 1600);
      } else {
        showToast(tr("chat.copy_code_err"));
      }
    });
  }

  // Палитра быстрых команд (Ctrl+K / Cmd+K)
  if (typeof initCommandPalette === "function") {
    initCommandPalette();
  }

  document.addEventListener("keydown", (event) => {
    if (
      (event.ctrlKey || event.metaKey) &&
      !event.altKey &&
      (event.code === "KeyK" || String(event.key || "").toLowerCase() === "k")
    ) {
      if (!state.user) return;
      const authOpen = el.authOverlay && !el.authOverlay.classList.contains("hidden");
      if (authOpen) return;
      event.preventDefault();
      if (typeof toggleCommandPalette === "function") {
        toggleCommandPalette();
      }
      return;
    }
    if (event.key !== "Escape") return;
    if (typeof isCommandPaletteOpen === "function" && isCommandPaletteOpen()) {
      closeCommandPalette();
      return;
    }
    if (el.folderModal && !el.folderModal.classList.contains("hidden")) {
      closeFolderModal();
      return;
    }
    if (el.adminUserModal && !el.adminUserModal.classList.contains("hidden")) {
      closeAdminUserModal();
      return;
    }
    if (state.openChatMenuId) {
      closeChatContextMenu();
      return;
    }
    if (state.exportMenuOpen) {
      closeExportMenu();
      return;
    }
    if (state.modelPickerOpen) {
      closeModelPicker();
      return;
    }
    if (state.settingsNavOpen) {
      closeSettingsNavMenu();
      return;
    }
    if (state.thinkingDepthPopoverOpen) {
      closeThinkingDepthPopover();
      return;
    }
    const modalOpen =
      (el.settingsModal && !el.settingsModal.classList.contains("hidden")) ||
      (el.authOverlay && !el.authOverlay.classList.contains("hidden"));
    if (!modalOpen && state.canvasOpen) {
      closeCanvasDrawer();
    }
  });

  document.addEventListener("visibilitychange", () => {
    if (!document.hidden && state.user) {
      pollWorkspaceUpdates();
    }
  });

  window.addEventListener("ilkor:langchange", refreshLocalizedUI);
}

function refreshLocalizedUI() {
  if (typeof window.applyTranslations === "function") {
    window.applyTranslations(document);
  }
  if (el.chatInput) {
    el.chatInput.placeholder = tr("composer.placeholder");
  }
  if (el.interfaceLangSelect) {
    el.interfaceLangSelect.value = currentLang();
  }
  if (el.authLangSelect) {
    el.authLangSelect.value = currentLang();
  }
  refreshPasswordToggleLabels();
  updateSettingsNavTrigger(state.activeSettingsTab);
  if (typeof refreshCommandPaletteUI === "function") {
    refreshCommandPaletteUI();
  }
  applyTheme(state.theme, false);
  renderWelcomeGreeting();
  renderIncognitoUI();
  state.lastBgStatusKey = "";
  renderOllamaStatus();
  populateVoices();
  syncSpeechButtonsUI();
  syncMicButtonUI();
  renderAttachmentsBar();
  renderSearchControls();
  renderSidebar();

  if (state.user) {
    renderAccountCard();
    renderMemoryList();
    if (state.adminOverview) renderAdminOverview(state.adminOverview);
    if (Array.isArray(state.adminUsers) && state.adminUsers.length > 0) {
      renderAdminUsers(state.adminUsers);
    } else if (el.adminUsersList && state.user.role === "admin") {
      renderAdminUsers(state.adminUsers || []);
    }
    if (Array.isArray(state.adminPromos) && state.user.role === "admin") {
      renderAdminPromos(state.adminPromos);
    }
    if (Array.isArray(state.adminLogs) && state.user.role === "admin") {
      renderAdminLogs();
    }
    if (state.adminSelectedUser && el.adminUserModal && !el.adminUserModal.classList.contains("hidden")) {
      populateAdminUserModal(state.adminSelectedUser);
    }
  }

  if (el.authOverlay && !el.authOverlay.classList.contains("hidden")) {
    el.authSubmitBtn.textContent =
      state.authMode === "register" ? tr("auth.submit_register") : tr("auth.submit_login");
    refreshAuthErrorText();
  }

  if (!state.isStreaming) {
    renderActiveChat();
  }
}

async function bootstrap() {
  initTheme();
  if (typeof window.applyTranslations === "function") {
    window.applyTranslations(document);
  }
  if (el.chatInput) {
    el.chatInput.placeholder = tr("composer.placeholder");
  }
  loadSettings();
  bindEvents();
  renderIncognitoUI();
  renderOllamaStatus();
  renderSearchControls();
  renderWelcomeGreeting();
  autoResizeTextarea();
  checkOllamaStatus();
  startBackgroundPolling();

  try {
    const auth = await apiJson("/api/auth/status");
    state.hasUsers = Boolean(auth.has_users);
    state.registrationEnabled = auth.registration_enabled !== false;
    const bannerEl = document.getElementById("portal-announcement-banner");
    if (bannerEl) {
      const bannerText = String(auth.announcement_banner || "").trim();
      bannerEl.textContent = bannerText;
      bannerEl.classList.toggle("hidden", !bannerText);
    }
    if (auth.authenticated && auth.user) {
      state.user = auth.user;
      renderAccountCard();
      await Promise.all([initializeChats(), loadMemoryFacts()]);
    } else {
      const initialTab = !state.hasUsers ? "register" : "login";
      openAuthModal(initialTab);
      if (auth.blocked) {
        showAuthError("account_blocked");
      }
    }
  } catch (err) {
    openAuthModal("login");
    if (err && err.status === 404) {
      showAuthError("", "", "auth.err_old_server");
      showToast(tr("auth.err_old_server"));
    } else {
      const msg = (err && err.message) || tr("auth.err_status_check");
      showAuthError(
        (err && err.errorCode) || "",
        err && err.message ? err.message : "",
        err && err.message ? "" : "auth.err_status_check"
      );
      showToast(msg);
    }
  }
}

bootstrap();
