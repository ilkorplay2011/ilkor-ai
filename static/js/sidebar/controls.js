/* Ilkor AI — Выбор модели, настройки размышлений/поиска, шаринг и рендер активного чата. */
"use strict";

function parseModelPresentation(modelObj) {
  const id = normalizeModelId((modelObj && modelObj.id) || modelObj || "ilkor-flash");
  const isPro = id === "ilkor-pro";
  const isLite15 = id === "ilkor-1.5-flash-lite";
  const isLite10 = id === "ilkor-flash-lite";
  const isVision = id === "ilkor-vision";
  const fallbackName = isPro
    ? "Ilkor AI 1.0 Pro"
    : isLite15
      ? "Ilkor AI 1.5 Flash-Lite"
      : isLite10
        ? "Ilkor AI 1.0 Flash-Lite"
        : isVision
          ? "Ilkor Vision"
          : "Ilkor AI 1.5 Flash";
  const name = stripLeadingEmojis((modelObj && modelObj.name) || fallbackName) || fallbackName;
  const shortName = isLite10
    ? tr("model.secondary_lite_name")
    : isVision
      ? tr("model.secondary_vision_name")
      : stripLeadingEmojis((modelObj && modelObj.short_name) || name) || name;
  const requiresPro = Boolean((modelObj && modelObj.requires_pro) || isPro);
  const locked = Boolean((modelObj && modelObj.locked) || (requiresPro && !userHasProAccess()));

  const badges = isPro
    ? [{ label: "1.0 Pro", tone: "pro" }]
    : isLite15
      ? [{ label: "1.5 Lite", tone: "flash-lite" }]
      : isLite10
        ? [{ label: tr("model.secondary_lite_badge"), tone: "flash-lite-legacy" }]
        : isVision
          ? [{ label: tr("model.secondary_vision_badge"), tone: "vision" }]
          : [{ label: "1.5 Flash", tone: "flash" }];

  const iconName = isPro ? "brain" : isVision ? "eye" : isLite15 || isLite10 ? "feather" : "zap";
  const iconClass = isPro
    ? "role-pro"
    : isLite15
      ? "role-flash-lite"
      : isLite10
        ? "role-flash-lite-legacy"
        : isVision
          ? "role-vision"
          : "role-flash";
  const subtitle = getModelDescription(id);

  return {
    id,
    name,
    shortName,
    iconName,
    iconClass,
    badges,
    subtitle,
    requiresPro,
    locked,
  };
}

function closeSecondarySubmenu() {
  if (!el.modelPickerSecondary) return;
  el.modelPickerSecondary.classList.remove("open");
  const trigger = el.modelPickerSecondary.querySelector(".model-secondary-trigger");
  if (trigger) {
    trigger.setAttribute("aria-expanded", "false");
  }
}

function positionSecondarySubmenu(wrapper, flyout) {
  if (!wrapper || !flyout) return;
  flyout.classList.remove("side-left", "side-right", "is-inline");
  if (window.innerWidth <= 640) {
    flyout.classList.add("is-inline");
    return;
  }
  const anchorRect = (el.modelPickerPopover || wrapper).getBoundingClientRect();
  const neededWidth = Math.max(flyout.offsetWidth || 0, 224) + 12;
  if (anchorRect.left >= neededWidth) {
    flyout.classList.add("side-left");
  } else if (window.innerWidth - anchorRect.right >= neededWidth) {
    flyout.classList.add("side-right");
  } else {
    flyout.classList.add("is-inline");
  }
}

function openModelPicker() {
  closeExportMenu();
  closeThinkingDepthPopover();
  if (!el.modelPicker) return;
  state.modelPickerOpen = true;
  el.modelPicker.classList.add("open");
  if (el.modelPickerTrigger) {
    el.modelPickerTrigger.setAttribute("aria-expanded", "true");
  }
  if (el.modelPickerPopover) {
    el.modelPickerPopover.setAttribute("aria-hidden", "false");
  }
}

function closeModelPicker() {
  closeSecondarySubmenu();
  if (!el.modelPicker) return;
  state.modelPickerOpen = false;
  el.modelPicker.classList.remove("open");
  if (el.modelPickerTrigger) {
    el.modelPickerTrigger.setAttribute("aria-expanded", "false");
  }
  if (el.modelPickerPopover) {
    el.modelPickerPopover.setAttribute("aria-hidden", "true");
  }
}

function toggleModelPicker(event) {
  if (event) event.stopPropagation();
  if (state.modelPickerOpen) {
    closeModelPicker();
  } else {
    openModelPicker();
  }
}

function selectModelOption(mode, modelId = null) {
  if (mode === "manual") {
    const targetId = normalizeModelId(modelId);
    if (targetId === "ilkor-pro" && isProAccessBlockedForUser(state.user)) {
      closeModelPicker();
      showToast(tr("model.pro_restricted_toast"));
      openSettingsModal("subscription");
      return;
    }
    state.mode = "manual";
    state.manualModel = targetId;
    if (isFlashLiteModel(targetId)) {
      state.thinkingPrefs[targetId] = false;
      state.thinkingPrefs["ilkor-1.5-flash-lite"] = false;
    }
  } else {
    state.mode = "auto";
  }
  saveSettings();
  updateSidebarQuotaBadge();
  renderThinkingToggle();
  renderThinkingDepthControls();
  renderModelPicker();
  closeModelPicker();
}

function buildModelOptionCard(opts) {
  const btn = document.createElement("button");
  btn.type = "button";
  btn.className = `model-option-card${opts.active ? " active" : ""}${
    opts.locked ? " is-locked" : ""
  }${opts.comingSoon ? " is-coming-soon" : ""}`;
  btn.setAttribute("role", "option");
  btn.setAttribute("aria-selected", String(Boolean(opts.active)));
  if (opts.comingSoon) {
    btn.setAttribute("aria-disabled", "true");
  }

  if (opts.cardTitle) {
    btn.title = opts.cardTitle;
  }

  const iconBox = document.createElement("span");
  iconBox.className = `model-option-icon ${opts.iconClass}`;
  iconBox.setAttribute("aria-hidden", "true");
  iconBox.appendChild(createSvgIcon(opts.iconName || "brain", "ui-icon-sm"));

  const body = document.createElement("div");
  body.className = "model-option-body";

  const top = document.createElement("div");
  top.className = "model-option-top";

  const nameSpan = document.createElement("span");
  nameSpan.className = "model-option-name";
  nameSpan.textContent = opts.name;
  top.appendChild(nameSpan);

  (opts.badges || []).forEach((b) => {
    const badge = document.createElement("span");
    badge.className = `model-size-badge badge-tone-${b.tone}`;
    badge.textContent = b.label;
    top.appendChild(badge);
  });

  const sub = document.createElement("span");
  sub.className = "model-option-subtitle";
  sub.textContent = opts.subtitle;

  body.appendChild(top);
  body.appendChild(sub);

  const right = document.createElement("div");
  right.className = "model-option-right";

  if (opts.quotaText) {
    const quotaPill = document.createElement("span");
    quotaPill.className = `model-option-quota${opts.quotaEmpty ? " is-empty" : ""}`;
    quotaPill.textContent = opts.quotaText;
    quotaPill.title = opts.quotaEmpty
      ? tr("model.quota_exhausted_title")
      : opts.quotaTitle || tr("model.quota_remaining_title", { quota: opts.quotaText });
    right.appendChild(quotaPill);
  }

  if (opts.locked && !opts.comingSoon) {
    const lockIcon = document.createElement("span");
    lockIcon.className = "model-lock-icon";
    lockIcon.title = tr("model.lock_title");
    lockIcon.appendChild(createSvgIcon("lock", "ui-icon-xs"));
    right.appendChild(lockIcon);
  } else if (opts.showAvail) {
    const dot = document.createElement("span");
    dot.className = `model-avail-dot${opts.available ? " online" : ""}`;
    dot.title = opts.available ? tr("model.ollama_ready") : tr("model.ollama_missing");
    right.appendChild(dot);
  }

  const check = document.createElement("span");
  check.className = "model-option-check";
  if (opts.active) {
    check.appendChild(createSvgIcon("check", "ui-icon-sm"));
  }
  right.appendChild(check);

  btn.appendChild(iconBox);
  btn.appendChild(body);
  btn.appendChild(right);
  btn.addEventListener("click", opts.onSelect);
  return btn;
}

function renderModelPicker() {
  const models =
    Array.isArray(state.availableModels) && state.availableModels.length > 0
      ? state.availableModels
      : DEFAULT_MODELS;

  if (el.modelPickerTriggerIcon && el.modelPickerTriggerName && el.modelPickerTriggerBadge) {
    el.modelPickerTriggerIcon.textContent = "";
    if (state.mode === "auto") {
      el.modelPickerTriggerIcon.appendChild(createSvgIcon("sparkles", "ui-icon-sm"));
      el.modelPickerTriggerName.textContent = tr("model.auto_name");
      el.modelPickerTriggerBadge.textContent = "Auto";
      el.modelPickerTriggerBadge.className = "model-size-badge badge-tone-auto";
    } else {
      const chosenId = normalizeModelId(state.manualModel);
      const foundModel = models.find((m) => normalizeModelId(m.id) === chosenId) || {
        id: chosenId,
        description: tr("model.local_fallback"),
        available: true,
      };
      const pres = parseModelPresentation(foundModel);
      const primaryBadge = pres.badges[0] || { label: "1.5 Flash", tone: "flash" };
      el.modelPickerTriggerIcon.appendChild(createSvgIcon(pres.iconName, "ui-icon-sm"));
      el.modelPickerTriggerName.textContent = pres.name;
      el.modelPickerTriggerBadge.textContent = primaryBadge.label;
      el.modelPickerTriggerBadge.className = `model-size-badge badge-tone-${primaryBadge.tone}`;
    }
  }

  if (el.modelPickerTriggerQuota) {
    const activeKey = state.mode === "manual" ? normalizeModelId(state.manualModel) : "auto";
    const tDisp = state.user ? getEffectiveQuotaDisplay(activeKey, state.user.quota || {}) : null;
    if (el.modelPickerTrigger && tDisp && tDisp.tooltip) {
      el.modelPickerTrigger.title = tDisp.tooltip;
    }
    if (tDisp && tDisp.showTriggerBadge && tDisp.label) {
      el.modelPickerTriggerQuota.textContent = tDisp.label;
      el.modelPickerTriggerQuota.title = tDisp.tooltip || "";
      el.modelPickerTriggerQuota.classList.toggle(
        "is-empty",
        !tDisp.unlimited && Number(tDisp.remaining ?? 0) <= 0
      );
      el.modelPickerTriggerQuota.classList.remove("hidden");
    } else {
      el.modelPickerTriggerQuota.textContent = "";
      el.modelPickerTriggerQuota.title = "";
      el.modelPickerTriggerQuota.classList.add("hidden");
    }
  }

  const hasPro = userHasProAccess();
  const proBlocked = isProAccessBlockedForUser(state.user);
  const mainModels = models.filter(
    (m) => (m && m.category ? m.category !== "secondary" : !isSecondaryModelId(m && m.id))
  );
  const secondaryModels = models.filter(
    (m) => (m && m.category ? m.category === "secondary" : isSecondaryModelId(m && m.id))
  );

  if (el.modelPickerList) {
    el.modelPickerList.innerHTML = "";
    const autoPoolDisp = state.user ? getEffectiveQuotaDisplay("auto", state.user.quota || {}) : null;
    el.modelPickerList.appendChild(
      buildModelOptionCard({
        name: tr("model.auto_name"),
        iconName: "sparkles",
        iconClass: "role-auto",
        badges: [{ label: "Auto", tone: "auto" }],
        subtitle: hasPro ? tr("model.auto_desc_pro") : tr("model.auto_desc_free"),
        cardTitle: autoPoolDisp ? autoPoolDisp.tooltip : "",
        quotaText: autoPoolDisp && autoPoolDisp.showTriggerBadge ? autoPoolDisp.label : "",
        quotaEmpty: false,
        showAvail: false,
        locked: false,
        active: state.mode === "auto",
        onSelect: () => selectModelOption("auto"),
      })
    );

    mainModels.forEach((model) => {
      const pres = parseModelPresentation(model);
      const mQuota = state.user ? getModelQuota(pres.id) : model.quota || null;
      const quotaText = formatModelQuotaText(mQuota);
      const quotaEmpty = Boolean(
        mQuota && !mQuota.unlimited && Number(mQuota.remaining ?? 0) <= 0
      );
      const isLocked = pres.id === "ilkor-pro" && state.user ? proBlocked : pres.locked;
      el.modelPickerList.appendChild(
        buildModelOptionCard({
          name: pres.name,
          iconName: pres.iconName,
          iconClass: pres.iconClass,
          badges: pres.badges,
          subtitle: isLocked
            ? `${pres.subtitle}${tr("model.restricted_suffix")}`
            : pres.subtitle,
          quotaText,
          quotaEmpty,
          showAvail: true,
          locked: isLocked,
          available: Boolean(state.ollamaOnline && model.available),
          active: state.mode === "manual" && normalizeModelId(state.manualModel) === pres.id,
          onSelect: () => selectModelOption("manual", pres.id),
        })
      );
    });

    const ultraTeaser = (state.teaserModels || [])[0] || {
      name: "Ilkor AI 1.0 Ultra",
    };
    el.modelPickerList.appendChild(
      buildModelOptionCard({
        name: stripLeadingEmojis(ultraTeaser.name || "Ilkor AI 1.0 Ultra"),
        iconName: "cpu",
        iconClass: "role-ultra",
        badges: [{ label: tr("model.ultra_badge"), tone: "ultra" }],
        subtitle: tr("model.ultra_desc"),
        showAvail: false,
        locked: true,
        comingSoon: true,
        active: false,
        onSelect: () => {
          showToast(tr("model.ultra_toast"));
        },
      })
    );
  }

  if (el.modelPickerSecondary) {
    el.modelPickerSecondary.innerHTML = "";
    el.modelPickerSecondary.classList.remove("open");
    if (secondaryModels.length === 0) {
      el.modelPickerSecondary.classList.add("hidden");
    } else {
      el.modelPickerSecondary.classList.remove("hidden");
      const activeManualId = state.mode === "manual" ? normalizeModelId(state.manualModel) : "";
      const secondaryActive = secondaryModels.some((m) => normalizeModelId(m.id) === activeManualId);

      const secTrigger = document.createElement("button");
      secTrigger.type = "button";
      secTrigger.className = `model-secondary-trigger${secondaryActive ? " has-active" : ""}`;
      secTrigger.setAttribute("aria-haspopup", "menu");
      secTrigger.setAttribute("aria-expanded", "false");

      const labelSpan = document.createElement("span");
      labelSpan.className = "model-secondary-trigger-label";
      labelSpan.textContent = tr("model.secondary_trigger");

      const arrowSpan = document.createElement("span");
      arrowSpan.className = "model-secondary-arrow";
      arrowSpan.setAttribute("aria-hidden", "true");
      arrowSpan.textContent = "\u25b8";

      secTrigger.appendChild(labelSpan);
      secTrigger.appendChild(arrowSpan);

      const flyout = document.createElement("div");
      flyout.className = "model-secondary-flyout side-left";
      flyout.setAttribute("role", "menu");
      flyout.setAttribute("aria-label", tr("model.secondary_aria"));

      secondaryModels.forEach((model) => {
        const pres = parseModelPresentation(model);
        const isActive = state.mode === "manual" && activeManualId === pres.id;
        const itemBtn = document.createElement("button");
        itemBtn.type = "button";
        itemBtn.className = `model-secondary-item${isActive ? " active" : ""}`;
        itemBtn.setAttribute("role", "menuitemradio");
        itemBtn.setAttribute("aria-checked", String(isActive));

        const nameSpan = document.createElement("span");
        nameSpan.className = "model-secondary-item-name";
        nameSpan.textContent = pres.shortName;

        const primaryBadge = pres.badges[0] || { label: pres.id, tone: "flash-lite-legacy" };
        const badgeSpan = document.createElement("span");
        badgeSpan.className = `model-size-badge model-secondary-badge badge-tone-${primaryBadge.tone}`;
        badgeSpan.textContent = primaryBadge.label;

        itemBtn.appendChild(nameSpan);
        itemBtn.appendChild(badgeSpan);
        itemBtn.addEventListener("click", (ev) => {
          ev.stopPropagation();
          selectModelOption("manual", pres.id);
        });
        flyout.appendChild(itemBtn);
      });

      el.modelPickerSecondary.onmouseenter = () => {
        positionSecondarySubmenu(el.modelPickerSecondary, flyout);
      };
      secTrigger.addEventListener("click", (ev) => {
        ev.stopPropagation();
        const willOpen = !el.modelPickerSecondary.classList.contains("open");
        el.modelPickerSecondary.classList.toggle("open", willOpen);
        secTrigger.setAttribute("aria-expanded", String(willOpen));
        if (willOpen) {
          positionSecondarySubmenu(el.modelPickerSecondary, flyout);
        }
      });

      el.modelPickerSecondary.appendChild(secTrigger);
      el.modelPickerSecondary.appendChild(flyout);
    }
  }

  const hintKey = state.mode === "auto" ? "auto" : normalizeModelId(state.manualModel);
  const baseHint =
    hintKey === "auto" && !hasPro
      ? tr("model.hint_auto_free")
      : getModelHint(hintKey);
  let searchSuffix = "";
  if (state.searchMode === "web") {
    searchSuffix = tr("model.hint_search_web");
  } else if (state.searchMode === "targeted") {
    searchSuffix = tr("model.hint_search_targeted");
  }
  if (el.modeHint) {
    el.modeHint.textContent = `${baseHint}${searchSuffix}`;
  }
}

function renderThinkingToggle() {
  if (!el.thinkingToggleBtn) return;
  const info = getThinkingStateForCurrentMode();
  el.thinkingToggleBtn.disabled = !info.supported;
  el.thinkingToggleBtn.classList.toggle("active", info.enabled);
  el.thinkingToggleBtn.classList.toggle("is-unavailable", !info.supported);
  el.thinkingToggleBtn.classList.toggle("is-disabled", !info.supported);
  el.thinkingToggleBtn.setAttribute("aria-pressed", String(info.enabled));
  el.thinkingToggleBtn.title = info.title;
}

function openThinkingDepthPopover() {
  closeModelPicker();
  closeExportMenu();
  if (!el.thinkingDepthPopover || !el.thinkingDepthBtn) return;
  renderThinkingDepthControls();
  state.thinkingDepthPopoverOpen = true;
  el.thinkingDepthPopover.classList.remove("hidden");
  el.thinkingDepthBtn.setAttribute("aria-expanded", "true");
}

function closeThinkingDepthPopover() {
  state.thinkingDepthPopoverOpen = false;
  if (el.thinkingDepthPopover) {
    el.thinkingDepthPopover.classList.add("hidden");
  }
  if (el.thinkingDepthBtn) {
    el.thinkingDepthBtn.setAttribute("aria-expanded", "false");
  }
}

function toggleThinkingDepthPopover(event) {
  if (event) event.stopPropagation();
  if (state.thinkingDepthPopoverOpen) {
    closeThinkingDepthPopover();
  } else {
    openThinkingDepthPopover();
  }
}

function selectThinkingLevel(level) {
  const nextLevel = normalizeThinkingLevel(level);
  state.thinkingLevel = nextLevel;
  state.thinkingManualOffForDepth = false;
  if (nextLevel === "low" || nextLevel === "medium" || nextLevel === "high") {
    const info = getThinkingStateForCurrentMode();
    if (info.supported) {
      if (info.modeKey === "auto" && state.thinkingPrefs.auto === false) {
        state.thinkingPrefs.auto = null;
      }
    }
  }
  saveSettings();
  renderThinkingToggle();
  renderThinkingDepthControls();
  closeThinkingDepthPopover();
}

function renderThinkingDepthControls() {
  const level = normalizeThinkingLevel(state.thinkingLevel);
  state.thinkingLevel = level;
  const info = getThinkingStateForCurrentMode();
  const locked = !info.supported;
  const isDepthActive = !locked && level !== "auto";
  const labelText = tr(`thinking_depth.label_${level}`);
  if (el.thinkingDepthBtnLabel) {
    el.thinkingDepthBtnLabel.textContent = labelText;
  }
  if (el.thinkingDepthBtn) {
    el.thinkingDepthBtn.disabled = locked;
    el.thinkingDepthBtn.classList.toggle("is-disabled", locked);
    el.thinkingDepthBtn.classList.toggle("active", isDepthActive);
    el.thinkingDepthBtn.setAttribute("aria-pressed", String(isDepthActive));
    el.thinkingDepthBtn.title = locked
      ? info.title
      : isDepthActive
        ? labelText
        : tr("thinking_depth.btn_title_auto");
  }
  if (locked && state.thinkingDepthPopoverOpen) {
    closeThinkingDepthPopover();
  }
  if (el.thinkingDepthPopover) {
    el.thinkingDepthPopover.innerHTML = "";
    const header = document.createElement("div");
    header.className = "thinking-depth-popover-header";
    header.textContent = tr("thinking_depth.popover_header");
    el.thinkingDepthPopover.appendChild(header);

    THINKING_DEPTH_OPTIONS.forEach((opt) => {
      const isSelected = opt === level;
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = `thinking-depth-option${isSelected ? " active" : ""}`;
      btn.dataset.thinkingLevel = opt;
      btn.setAttribute("role", "option");
      btn.setAttribute("aria-selected", String(isSelected));

      const body = document.createElement("div");
      body.className = "thinking-depth-option-body";

      const title = document.createElement("span");
      title.className = "thinking-depth-option-title";
      title.textContent = tr(`thinking_depth.level_${opt}`);
      body.appendChild(title);

      const desc = document.createElement("span");
      desc.className = "thinking-depth-option-desc";
      desc.textContent = tr(`thinking_depth.desc_${opt}`);
      body.appendChild(desc);

      btn.appendChild(body);
      if (isSelected) {
        btn.appendChild(createSvgIcon("check", "ui-icon-xs thinking-depth-option-check"));
      }
      btn.addEventListener("click", (ev) => {
        ev.stopPropagation();
        selectThinkingLevel(opt);
      });
      el.thinkingDepthPopover.appendChild(btn);
    });
  }
}

function renderSearchControls() {
  const webAllowed = userCanUseWebSearch();
  const filesAllowed = userCanUploadFiles();
  const isWeb = webAllowed && state.searchMode === "web";
  const isTargeted = webAllowed && state.searchMode === "targeted";

  el.webSearchBtn.classList.toggle("active", isWeb);
  el.webSearchBtn.classList.toggle("is-disabled", !webAllowed);
  el.webSearchBtn.setAttribute("aria-pressed", String(isWeb));
  el.webSearchBtn.title = webAllowed
    ? tr("composer.web_search_title")
    : tr("chat.web_disabled");

  el.targetedSearchBtn.classList.toggle("active", isTargeted);
  el.targetedSearchBtn.classList.toggle("is-disabled", !webAllowed);
  el.targetedSearchBtn.setAttribute("aria-pressed", String(isTargeted));
  el.targetedSearchBtn.title = webAllowed
    ? tr("composer.targeted_search_title")
    : tr("chat.web_disabled");

  if (el.attachFileBtn) {
    el.attachFileBtn.classList.toggle("is-disabled", !filesAllowed);
    el.attachFileBtn.title = filesAllowed
      ? tr("composer.attach_title_short")
      : tr("chat.files_disabled");
  }

  el.targetedPanel.classList.toggle("hidden", !isTargeted);

  el.presetChips.forEach((chip) => {
    const presetId = chip.dataset.preset;
    chip.classList.toggle("active", state.selectedPresets.includes(presetId));
  });

  if (el.customDomainsInput.value !== state.customDomains) {
    el.customDomainsInput.value = state.customDomains;
  }

  renderThinkingToggle();
  renderThinkingDepthControls();
  renderModelPicker();
}


function syncShareButtonsUI() {
  if (!el.shareChatBtn) return;
  const canShare = Boolean(!state.isIncognito && state.activeChat && state.activeChatId);
  const isShared = Boolean(canShare && state.activeChat.is_shared && state.activeChat.share_id);
  el.shareChatBtn.classList.toggle("is-shared", isShared);
  el.shareChatBtn.disabled = !canShare;
  if (el.unshareChatBtn) {
    el.unshareChatBtn.classList.toggle("hidden", !isShared);
  }
}

async function shareActiveConversation() {
  if (!state.user) {
    openAuthModal(state.hasUsers ? "login" : "register");
    return;
  }
  if (state.isIncognito) {
    showToast(tr("share.incognito_unsupported"));
    return;
  }
  if (!state.activeChatId || !state.activeChat) {
    showToast(tr("share.no_chat"));
    return;
  }
  try {
    const data = await apiJson(
      `/api/conversations/${encodeURIComponent(state.activeChatId)}/share`,
      { method: "POST" }
    );
    state.activeChat.share_id = data.share_id;
    state.activeChat.is_shared = true;
    state.activeChat.shared_at = data.shared_at || null;
    const listItem = state.chats.find((c) => c.id === state.activeChatId);
    if (listItem) {
      listItem.share_id = data.share_id;
      listItem.is_shared = true;
      listItem.shared_at = data.shared_at || null;
    }
    syncShareButtonsUI();
    const fullUrl = `${window.location.origin}${data.url}`;
    try {
      await navigator.clipboard.writeText(fullUrl);
      showToast(tr("share.link_copied"));
    } catch {
      showToast(tr("share.link_copy_failed"));
    }
  } catch (err) {
    showToast((err && err.message) || tr("share.err_failed"));
  }
}

async function unshareActiveConversation() {
  if (!state.user || state.isIncognito || !state.activeChatId || !state.activeChat) {
    return;
  }
  try {
    await apiJson(
      `/api/conversations/${encodeURIComponent(state.activeChatId)}/share`,
      { method: "DELETE" }
    );
    state.activeChat.share_id = null;
    state.activeChat.is_shared = false;
    state.activeChat.shared_at = null;
    const listItem = state.chats.find((c) => c.id === state.activeChatId);
    if (listItem) {
      listItem.share_id = null;
      listItem.is_shared = false;
      listItem.shared_at = null;
    }
    syncShareButtonsUI();
    showToast(tr("share.link_revoked"));
  } catch (err) {
    showToast((err && err.message) || tr("share.err_failed"));
  }
}

function renderActiveChat() {
  renderIncognitoUI();
  syncShareButtonsUI();

  if (state.isIncognito) {
    el.activeChatTitle.textContent = tr("incognito.title");
    el.messagesList.innerHTML = "";
    const hasIncognitoMsgs = state.incognitoMessages.length > 0;
    el.welcomeScreen.classList.toggle("hidden", hasIncognitoMsgs);
    state.incognitoMessages.forEach((msg, idx) => {
      el.messagesList.appendChild(buildMessageRow(msg, false, idx));
    });
    scrollToBottom(true);
    return;
  }

  const chat = state.activeChat;
  if (!chat) {
    el.activeChatTitle.textContent = tr("chat.new");
    el.messagesList.innerHTML = "";
    el.welcomeScreen.classList.remove("hidden");
    return;
  }

  el.activeChatTitle.textContent = formatChatTitle(chat.title);
  el.messagesList.innerHTML = "";

  const messages = Array.isArray(chat.messages) ? chat.messages : [];
  const hasMessages = messages.length > 0;
  el.welcomeScreen.classList.toggle("hidden", hasMessages);

  messages.forEach((msg, idx) => {
    el.messagesList.appendChild(buildMessageRow(msg, false, idx));
  });

  scrollToBottom(true);
}

function isNearBottom() {
  const c = el.messagesContainer;
  return c.scrollHeight - c.scrollTop - c.clientHeight <= 120;
}

function scrollToBottom(force = false) {
  if (force || isNearBottom()) {
    el.messagesContainer.scrollTop = el.messagesContainer.scrollHeight;
  }
}


