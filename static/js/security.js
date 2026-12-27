// Вкладка «Безопасность»: смена пароля, активные сессии и журнал событий

function openSecurityPasswordForm() {
  if (!el.securityPwPanel) return;
  el.securityPwPanel.classList.remove("hidden");
  if (el.securityPwToggleBtn) {
    el.securityPwToggleBtn.setAttribute("aria-expanded", "true");
    el.securityPwToggleBtn.classList.add("hidden");
  }
  if (el.securityPwMsg) {
    el.securityPwMsg.classList.add("hidden");
    el.securityPwMsg.classList.remove("is-error");
  }
  if (el.securityCurrentPw) {
    el.securityCurrentPw.focus();
  }
}

function closeSecurityPasswordForm() {
  if (el.securityPwPanel) {
    el.securityPwPanel.classList.add("hidden");
  }
  if (el.securityPwToggleBtn) {
    el.securityPwToggleBtn.setAttribute("aria-expanded", "false");
    el.securityPwToggleBtn.classList.remove("hidden");
  }
  if (el.securityCurrentPw) el.securityCurrentPw.value = "";
  if (el.securityNewPw) el.securityNewPw.value = "";
  if (el.securityConfirmPw) el.securityConfirmPw.value = "";
  if (el.securityPwMsg) {
    el.securityPwMsg.textContent = "";
    el.securityPwMsg.classList.add("hidden");
    el.securityPwMsg.classList.remove("is-error");
  }
  updateSecurityPasswordStrengthUI();
  resetPasswordVisibility(el.securityPasswordForm);
}


function updateSecurityPasswordStrengthUI() {
  if (!el.securityNewPw || !el.securityPwStrength || !el.securityPwStrengthLabel) return;
  const val = el.securityNewPw.value || "";
  if (!val) {
    el.securityPwStrength.classList.add("hidden");
    el.securityPwStrength.classList.remove("is-weak", "is-medium", "is-strong");
    return;
  }
  const hasLetter = /\p{L}/u.test(val);
  const hasDigit = /\d/.test(val);
  let score = 0;
  if (val.length >= 8) score += 1;
  if (val.length >= 12) score += 1;
  if (/[A-Z\u0410-\u042F\u0401]/.test(val) && /[a-z\u0430-\u044F\u0451]/.test(val)) score += 1;
  if (hasDigit) score += 1;
  if (/[^\p{L}\d]/u.test(val)) score += 1;

  el.securityPwStrength.classList.remove("hidden", "is-weak", "is-medium", "is-strong");
  if (val.length < 8 || !hasLetter || !hasDigit || score <= 2) {
    el.securityPwStrength.classList.add("is-weak");
    el.securityPwStrengthLabel.textContent =
      val.length >= 8 && (!hasLetter || !hasDigit)
        ? tr("security.pw_needs_letters_and_digits_short")
        : tr("security.pw_strength_weak");
  } else if (score <= 3) {
    el.securityPwStrength.classList.add("is-medium");
    el.securityPwStrengthLabel.textContent = tr("security.pw_strength_medium");
  } else {
    el.securityPwStrength.classList.add("is-strong");
    el.securityPwStrengthLabel.textContent = tr("security.pw_strength_strong");
  }
}

async function submitSecurityPasswordChange(event) {
  event.preventDefault();
  if (!el.securityCurrentPw || !el.securityNewPw || !el.securityConfirmPw || !el.securityPwMsg) {
    return;
  }
  const currentPassword = el.securityCurrentPw.value || "";
  const newPassword = el.securityNewPw.value || "";
  const confirmPassword = el.securityConfirmPw.value || "";
  const logoutOthers = el.securityLogoutOthers ? Boolean(el.securityLogoutOthers.checked) : true;

  el.securityPwMsg.classList.add("hidden");
  el.securityPwMsg.classList.remove("is-error");

  if (newPassword !== confirmPassword) {
    el.securityPwMsg.textContent = tr("security.pw_mismatch");
    el.securityPwMsg.classList.add("is-error");
    el.securityPwMsg.classList.remove("hidden");
    return;
  }
  if (!(/\p{L}/u.test(newPassword) && /\d/.test(newPassword))) {
    el.securityPwMsg.textContent = tr("auth.errors.password_needs_letters_and_digits");
    el.securityPwMsg.classList.add("is-error");
    el.securityPwMsg.classList.remove("hidden");
    return;
  }

  if (el.securityPwSubmitBtn) el.securityPwSubmitBtn.disabled = true;
  try {
    await apiJson("/api/auth/password", {
      method: "POST",
      body: JSON.stringify({
        current_password: currentPassword,
        new_password: newPassword,
        logout_others: logoutOthers,
      }),
    });
    closeSecurityPasswordForm();
    showToast(tr("security.pw_changed_toast"));
    loadSecurityTab();
  } catch (err) {
    const localized = resolveApiErrorMessage(err && err.errorCode, (err && err.message) || "");
    el.securityPwMsg.textContent = localized || tr("auth.errors.unknown");
    el.securityPwMsg.classList.add("is-error");
    el.securityPwMsg.classList.remove("hidden");
  } finally {
    if (el.securityPwSubmitBtn) el.securityPwSubmitBtn.disabled = false;
  }
}

function renderSecuritySessions(sessions) {
  if (!el.securitySessionsList) return;
  el.securitySessionsList.innerHTML = "";
  const list = Array.isArray(sessions) ? sessions : [];
  if (!list.length) {
    el.securitySessionsList.innerHTML = `<p class="empty-hint">${escapeHtml(tr("security.sessions_empty"))}</p>`;
    return;
  }
  list.forEach((s) => {
    const row = document.createElement("div");
    row.className = "security-row";

    const main = document.createElement("div");
    main.className = "security-row-main";

    const title = document.createElement("div");
    title.className = "security-row-title";
    const devText = document.createElement("span");
    devText.textContent = s.device_label || tr("security.unknown_device");
    title.appendChild(devText);

    if (s.is_current) {
      const badge = document.createElement("span");
      badge.className = "security-current-badge";
      badge.textContent = tr("security.current_device_badge");
      title.appendChild(badge);
    }

    const meta = document.createElement("div");
    meta.className = "security-row-meta";
    const metaParts = [];
    if (s.ip_address) metaParts.push(s.ip_address);
    const seenStr = formatShortDateTime(s.last_seen_at || s.created_at);
    metaParts.push(tr("security.last_seen", { time: seenStr }));
    meta.textContent = metaParts.join(" · ");

    main.appendChild(title);
    main.appendChild(meta);
    row.appendChild(main);

    if (!s.is_current) {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "danger-outline-btn";
      btn.textContent = tr("security.revoke_btn");
      btn.addEventListener("click", async () => {
        btn.disabled = true;
        try {
          await apiJson(`/api/auth/sessions/${encodeURIComponent(s.id)}`, {
            method: "DELETE",
          });
          showToast(tr("security.session_revoked_toast"));
          loadSecurityTab();
        } catch (err) {
          showToast((err && err.message) || tr("auth.errors.unknown"));
          btn.disabled = false;
        }
      });
      row.appendChild(btn);
    }
    el.securitySessionsList.appendChild(row);
  });
}

function renderSecurityEvents(events) {
  if (!el.securityEventsList) return;
  el.securityEventsList.innerHTML = "";
  const list = Array.isArray(events) ? events : [];
  if (!list.length) {
    el.securityEventsList.innerHTML = `<p class="empty-hint">${escapeHtml(tr("security.events_empty"))}</p>`;
    return;
  }
  list.forEach((ev) => {
    const row = document.createElement("div");
    row.className = "security-row";

    const main = document.createElement("div");
    main.className = "security-row-main";

    const title = document.createElement("div");
    title.className = "security-row-title";
    const evKey = `security.event_${ev.event_type}`;
    const label = tr(evKey);
    title.textContent = label !== evKey ? label : ev.event_type;

    const meta = document.createElement("div");
    meta.className = "security-row-meta";
    const parts = [
      ev.device_label || tr("security.unknown_device"),
      ev.ip_address || "—",
      formatShortDateTime(ev.created_at),
    ];
    meta.textContent = parts.join(" · ");

    main.appendChild(title);
    main.appendChild(meta);
    row.appendChild(main);
    el.securityEventsList.appendChild(row);
  });
}

async function revokeAllOtherSessionsUI() {
  if (!window.confirm(tr("security.revoke_all_confirm"))) return;
  if (el.securityRevokeAllBtn) el.securityRevokeAllBtn.disabled = true;
  try {
    const data = await apiJson("/api/auth/sessions/revoke-all", {
      method: "POST",
      body: JSON.stringify({ keep_current: true }),
    });
    showToast(tr("security.revoke_all_toast", { count: Number(data.revoked_count || 0) }));
    loadSecurityTab();
  } catch (err) {
    showToast((err && err.message) || tr("auth.errors.unknown"));
  } finally {
    if (el.securityRevokeAllBtn) el.securityRevokeAllBtn.disabled = false;
  }
}

async function loadSecurityTab() {
  if (!state.user) return;
  try {
    const [sessData, evData] = await Promise.all([
      apiJson("/api/auth/sessions"),
      apiJson("/api/auth/security-events"),
    ]);
    renderSecuritySessions(sessData && sessData.sessions);
    renderSecurityEvents(evData && evData.events);
  } catch {
    // Ignore transient load errors
  }
}

