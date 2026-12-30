// 小白引导式设置弹窗（右上角 ⚙️ 入口）：
// 分区 1：邮箱与提醒（技术参数折叠至高级设置）
// 分区 2：外观、透明度与本地自定义背景（仅存本机，不上传 GitHub）
// 分区 3：数据一键备份与恢复

import { QUADRANT_LIST, apiRequest, escapeHtml, openModal, showToast } from "./api.js";

function notificationPermissionText() {
  if (!("Notification" in window)) return "当前浏览器不支持桌面通知";
  if (Notification.permission === "granted") return "已开启";
  if (Notification.permission === "denied") return "已被浏览器拦截";
  return "未开启";
}

export async function openSettingsModal({ themeManager, onCheckNow, onDataChanged, initialSection = "email" }) {
  const [settingsResp, themesResp, versionResp] = await Promise.all([
    apiRequest("/api/settings"),
    apiRequest("/api/themes"),
    apiRequest("/api/version"),
  ]);
  const settings = settingsResp.settings || {};
  const presets = settingsResp.presets || {};
  const themes = themesResp.themes || [];
  let customUrls = themesResp.custom_urls || {};
  let activeSection = initialSection;
  let useSeparateRecipient = Boolean(settings.recipient_email && settings.recipient_email !== settings.smtp_user);
  let lastUpdateInfo = null;

  const root = document.createElement("div");
  root.className = "settings-modal-layout";

  function render() {
    root.innerHTML = `
      <div class="settings-tabs">
        <button type="button" class="settings-tab-btn ${activeSection === "email" ? "active" : ""}" data-sec="email">📧 邮箱与提醒</button>
        <button type="button" class="settings-tab-btn ${activeSection === "appearance" ? "active" : ""}" data-sec="appearance">🎨 外观与背景</button>
        <button type="button" class="settings-tab-btn ${activeSection === "backup" ? "active" : ""}" data-sec="backup">💾 数据备份</button>
        <button type="button" class="settings-tab-btn ${activeSection === "about" ? "active" : ""}" data-sec="about">ℹ️ 关于与更新</button>
      </div>
      <div class="settings-content" id="settings-sec-body"></div>
    `;

    root.querySelectorAll(".settings-tab-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        activeSection = btn.dataset.sec;
        render();
      });
    });

    const body = root.querySelector("#settings-sec-body");
    if (activeSection === "email") renderEmailSection(body);
    else if (activeSection === "appearance") renderAppearanceSection(body);
    else if (activeSection === "backup") renderBackupSection(body);
    else renderAboutSection(body);
  }

  function renderEmailSection(body) {
    body.innerHTML = `
      <form id="guided-email-form" class="form-grid">
        <div class="setting-banner">
          <strong>提醒时机：</strong>仅设日期的任务在<strong>前一天</strong>提醒 1 次；含具体时间点的任务在<strong>前一天 + 前一小时</strong>各提醒 1 次。
        </div>

        <label class="checkbox-label switch-row">
          <input id="set-email-enabled" type="checkbox" ${settings.email_enabled ? "checked" : ""}>
          <span>开启到期邮件提醒</span>
        </label>

        <div class="form-row">
          <label>第 1 步：选择你的邮箱</label>
          <div class="provider-cards">
            <button type="button" class="provider-card ${settings.smtp_provider === "qq" ? "active" : ""}" data-provider="qq">
              <strong>QQ 邮箱</strong>
              <small>@qq.com</small>
            </button>
            <button type="button" class="provider-card ${settings.smtp_provider === "163" ? "active" : ""}" data-provider="163">
              <strong>163 邮箱</strong>
              <small>@163.com</small>
            </button>
            <button type="button" class="provider-card ${settings.smtp_provider === "custom" ? "active" : ""}" data-provider="custom">
              <strong>其他邮箱</strong>
              <small>手动设置</small>
            </button>
          </div>
        </div>

        <div class="form-row-inline">
          <div class="form-row">
            <label for="set-smtp-user">第 2 步：你的邮箱地址</label>
            <input id="set-smtp-user" type="email" value="${escapeHtml(settings.smtp_user || "")}" placeholder="例如：123456@qq.com">
          </div>
          <div class="form-row">
            <label for="set-smtp-password">邮箱授权码（不是登录密码）</label>
            <input id="set-smtp-password" type="password" placeholder="${settings.smtp_password_set ? "已安全保存（留空不改）" : "粘贴刚生成的授权码"}">
          </div>
        </div>

        <details class="guide-details">
          <summary>30 秒获取授权码指引（点我展开）</summary>
          <p><strong>QQ 邮箱</strong>：网页版 → 设置 → 账号 → 下滑找到「POP3/IMAP/SMTP」→ 开启「POP3/SMTP 服务」→ 发短信验证后复制 16 位授权码。</p>
          <p><strong>163 邮箱</strong>：网页版 → 设置 → POP3/SMTP/IMAP → 开启「POP3/SMTP 服务」→ 新增授权密码并复制填入。</p>
        </details>

        <label class="checkbox-label">
          <input id="toggle-diff-recipient" type="checkbox" ${useSeparateRecipient ? "checked" : ""}>
          把提醒发到另一个邮箱（不勾选则默认发回你自己）
        </label>
        <div class="form-row ${useSeparateRecipient ? "" : "hidden"}" id="recipient-wrap">
          <label for="set-recipient">接收提醒的邮箱</label>
          <input id="set-recipient" type="email" value="${escapeHtml(settings.recipient_email || "")}" placeholder="填写要接收提醒的邮箱">
        </div>

        <details class="guide-details advanced-box">
          <summary>高级网络设置（QQ / 163 邮箱已自动配好，一般不用点开）</summary>
          <div class="form-row-inline" style="margin-top:10px;">
            <div class="form-row">
              <label for="set-smtp-host">SMTP 服务器</label>
              <input id="set-smtp-host" type="text" value="${escapeHtml(settings.smtp_host || "smtp.qq.com")}">
            </div>
            <div class="form-row">
              <label for="set-smtp-port">端口</label>
              <input id="set-smtp-port" type="number" min="1" max="65535" value="${escapeHtml(settings.smtp_port || 465)}">
            </div>
          </div>
          <div class="form-row-inline" style="margin-top:8px;">
            <div class="form-row">
              <label for="set-date-hour">纯日期任务提醒时刻</label>
              <input id="set-date-hour" type="time" value="${escapeHtml(settings.date_only_reminder_hour || "09:00")}">
            </div>
            <div class="form-row" style="justify-content:flex-end;">
              <label class="checkbox-label">
                <input id="set-smtp-ssl" type="checkbox" ${settings.smtp_use_ssl ? "checked" : ""}>
                使用 SSL 加密（推荐）
              </label>
            </div>
          </div>
        </details>

        <div class="form-actions" style="justify-content:space-between;align-items:center;">
          <span class="hint">授权码仅存在你本机，绝不会上传 GitHub</span>
          <div class="toolbar-group">
            <button type="button" class="btn" id="btn-test-email">发封测试邮件试试</button>
            <button type="submit" class="btn btn-primary">保存邮箱设置</button>
          </div>
        </div>
        <div id="settings-feedback" class="hint"></div>
      </form>

      <div class="settings-divider"></div>

      <div class="toolbar-group" style="justify-content:space-between;">
        <div>
          <strong>浏览器桌面通知</strong>
          <div class="hint">当前状态：<span id="notif-perm-status">${escapeHtml(notificationPermissionText())}</span></div>
        </div>
        <div class="toolbar-group">
          <button type="button" class="btn btn-sm" id="btn-enable-browser-notif">开启桌面通知</button>
          <button type="button" class="btn btn-sm" id="btn-check-now">立即检查到期任务</button>
        </div>
      </div>
    `;

    let selectedProvider = settings.smtp_provider || "qq";
    const hostInput = body.querySelector("#set-smtp-host");
    const portInput = body.querySelector("#set-smtp-port");
    const sslInput = body.querySelector("#set-smtp-ssl");
    const userInput = body.querySelector("#set-smtp-user");
    const feedback = body.querySelector("#settings-feedback");

    function applyProvider(pKey) {
      selectedProvider = pKey;
      body.querySelectorAll(".provider-card").forEach((c) => c.classList.toggle("active", c.dataset.provider === pKey));
      const preset = presets[pKey];
      if (preset && pKey !== "custom") {
        hostInput.value = preset.host || "";
        portInput.value = preset.port || 465;
        sslInput.checked = Boolean(preset.use_ssl);
      }
    }

    body.querySelectorAll(".provider-card").forEach((card) => {
      card.addEventListener("click", () => applyProvider(card.dataset.provider));
    });

    // 根据输入邮箱后缀自动识别 QQ / 163
    userInput.addEventListener("blur", () => {
      const val = userInput.value.trim().toLowerCase();
      if (val.endsWith("@qq.com") || val.endsWith("@foxmail.com")) applyProvider("qq");
      else if (val.endsWith("@163.com")) applyProvider("163");
    });

    body.querySelector("#toggle-diff-recipient").addEventListener("change", (e) => {
      useSeparateRecipient = e.target.checked;
      body.querySelector("#recipient-wrap").classList.toggle("hidden", !useSeparateRecipient);
    });

    function collectPayload() {
      const user = userInput.value.trim();
      const recipientVal = useSeparateRecipient ? body.querySelector("#set-recipient").value.trim() : user;
      return {
        email_enabled: body.querySelector("#set-email-enabled").checked,
        smtp_provider: selectedProvider,
        smtp_host: hostInput.value.trim(),
        smtp_port: Number(portInput.value || 465),
        smtp_use_ssl: sslInput.checked,
        smtp_user: user,
        smtp_password: body.querySelector("#set-smtp-password").value.trim(),
        recipient_email: recipientVal,
        date_only_reminder_hour: body.querySelector("#set-date-hour").value || "09:00",
      };
    }

    body.querySelector("#guided-email-form").addEventListener("submit", async (e) => {
      e.preventDefault();
      feedback.textContent = "正在保存…";
      try {
        const res = await apiRequest("/api/settings", { method: "PUT", body: collectPayload() });
        Object.assign(settings, res.settings || {});
        feedback.style.color = "var(--success)";
        feedback.textContent = "已保存！到期未完成时将按设置提醒你。";
        showToast("邮箱设置已保存", "success");
      } catch (err) {
        feedback.style.color = "var(--danger)";
        feedback.textContent = err.message;
        showToast(err.message, "error");
      }
    });

    body.querySelector("#btn-test-email").addEventListener("click", async () => {
      feedback.style.color = "var(--text-muted)";
      feedback.textContent = "正在发送测试邮件…";
      try {
        const res = await apiRequest("/api/settings/test-email", { method: "POST", body: collectPayload() });
        feedback.style.color = "var(--success)";
        feedback.textContent = res.message || "测试邮件发送成功！";
        showToast(res.message || "测试邮件发送成功", "success");
      } catch (err) {
        feedback.style.color = "var(--danger)";
        feedback.textContent = err.message;
        showToast(err.message, "error");
      }
    });

    body.querySelector("#btn-enable-browser-notif").addEventListener("click", async () => {
      if (!("Notification" in window)) {
        showToast("当前浏览器不支持桌面通知", "warning");
        return;
      }
      const perm = await Notification.requestPermission();
      body.querySelector("#notif-perm-status").textContent = notificationPermissionText();
      if (perm === "granted") {
        showToast("已开启桌面通知", "success");
        new Notification("todo日程表", { body: "桌面通知已就绪！" });
      }
    });

    body.querySelector("#btn-check-now").addEventListener("click", async () => {
      try {
        const res = await apiRequest("/api/reminders/check-now", { method: "POST" });
        showToast(`检查完成，新触发 ${res.triggered_count || 0} 条提醒`, "success");
        if (onCheckNow) await onCheckNow();
      } catch (err) {
        showToast(err.message, "error");
      }
    });
  }

  function renderAppearanceSection(body) {
    const snap = themeManager.getSnapshot();
    body.innerHTML = `
      <div class="form-grid">
        <div class="form-row">
          <label>内置主题风格（${themes.length} 套）</label>
          <div class="theme-grid wide">
            ${themes
              .map(
                (t) => `
                <button type="button" class="theme-card-btn ${t.id === snap.activeTheme ? "active" : ""}" data-theme-id="${escapeHtml(t.id)}">
                  <div class="theme-card-swatches">
                    ${(t.swatches || []).map((c) => `<span style="background:${escapeHtml(c)}"></span>`).join("")}
                  </div>
                  <div class="theme-card-name">${escapeHtml(t.name)}</div>
                  <div class="theme-card-tag">${escapeHtml(t.tagline)}</div>
                  ${t.is_placeholder ? `<span class="badge-mini">占位矢量·生图后可一键替换</span>` : ""}
                </button>
              `
              )
              .join("")}
          </div>
        </div>

        <div class="form-row">
          <div style="display:flex;justify-content:space-between;">
            <label for="modal-opacity-slider">背景插画透明度</label>
            <strong id="modal-opacity-val">${snap.bgOpacity}%</strong>
          </div>
          <input type="range" id="modal-opacity-slider" min="0" max="85" value="${snap.bgOpacity}">
          <span class="hint">觉得背景抢字时调低，想多看插画时调高（建议 35%–60%）。</span>
        </div>

        <label class="checkbox-label">
          <input type="checkbox" id="modal-show-today-bar" ${snap.showTodayBar ? "checked" : ""}>
          在四象限顶部显示「今日一览」小横幅
        </label>

        <div class="settings-divider"></div>

        <div class="form-row">
          <label>本地自定义背景图（仅存本机，绝不上传 GitHub）</label>
          <span class="hint">你可以把任何自己喜欢的壁纸或插画设成对应象限的背景，文件只保存在 <code>data/custom_themes/</code> 目录中。</span>
          <div class="custom-bg-grid">
            ${QUADRANT_LIST.map((q) => {
              const hasCustom = Boolean(customUrls[q.key]);
              return `
                <div class="custom-bg-item">
                  <div style="font-weight:600;font-size:13px;">${q.label}</div>
                  <div class="hint">${hasCustom ? "已使用自定义图片" : "跟随当前主题插画"}</div>
                  <div class="toolbar-group" style="margin-top:6px;">
                    <label class="btn btn-sm" style="cursor:pointer;">
                      导入图片
                      <input type="file" accept=".jpg,.jpeg,.png,.webp" data-upload-q="${q.key}" style="display:none;">
                    </label>
                    ${hasCustom ? `<button type="button" class="btn btn-sm btn-danger" data-clear-q="${q.key}">恢复默认</button>` : ""}
                  </div>
                </div>
              `;
            }).join("")}
          </div>
        </div>
      </div>
    `;

    body.querySelectorAll("[data-theme-id]").forEach((btn) => {
      btn.addEventListener("click", async () => {
        await themeManager.setTheme(btn.dataset.themeId);
        renderAppearanceSection(body);
      });
    });

    body.querySelector("#modal-opacity-slider").addEventListener("input", (e) => {
      body.querySelector("#modal-opacity-val").textContent = `${e.target.value}%`;
      themeManager.setOpacity(e.target.value);
    });

    body.querySelector("#modal-show-today-bar").addEventListener("change", async (e) => {
      await themeManager.setShowTodayBar(e.target.checked);
      showToast("外观偏好已更新", "success");
    });

    body.querySelectorAll("[data-upload-q]").forEach((input) => {
      input.addEventListener("change", async () => {
        const file = input.files?.[0];
        if (!file) return;
        const fd = new FormData();
        fd.append("file", file);
        try {
          const res = await apiRequest(`/api/themes/custom-bg/${input.dataset.uploadQ}`, { method: "POST", body: fd });
          customUrls[input.dataset.uploadQ] = res.url;
          await themeManager.reloadThemesOnly();
          showToast("自定义背景已导入（仅保存在本机）", "success");
          renderAppearanceSection(body);
        } catch (err) {
          showToast(err.message, "error");
        }
      });
    });

    body.querySelectorAll("[data-clear-q]").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const q = btn.dataset.clearQ;
        try {
          await apiRequest(`/api/themes/custom-bg/${q}`, { method: "DELETE" });
          delete customUrls[q];
          await themeManager.reloadThemesOnly();
          showToast("已恢复主题默认背景", "success");
          renderAppearanceSection(body);
        } catch (err) {
          showToast(err.message, "error");
        }
      });
    });
  }

  function renderBackupSection(body) {
    body.innerHTML = `
      <div class="form-grid">
        <div class="setting-banner">
          定期导出备份文件，换电脑或重装系统时 3 秒即可恢复全部待办、重要日与主题偏好（<strong>不会</strong>导出你的邮箱授权码，更加安全）。
        </div>
        <div class="custom-bg-item">
          <div style="font-weight:700;">导出全部数据</div>
          <div class="hint" style="margin:4px 0 10px;">生成一个 JSON 备份文件保存到你的电脑。</div>
          <button type="button" class="btn btn-primary btn-sm" id="btn-export-json">下载 JSON 备份文件</button>
        </div>

        <div class="custom-bg-item">
          <div style="font-weight:700;">从备份文件恢复</div>
          <div class="hint" style="margin:4px 0 8px;">选择之前导出的 JSON 备份文件：</div>
          <div class="form-row-inline" style="margin-bottom:10px;">
            <label class="checkbox-label">
              <input type="radio" name="import-mode" value="merge" checked> 追加合并（保留现有数据）
            </label>
            <label class="checkbox-label">
              <input type="radio" name="import-mode" value="replace"> 覆盖恢复（先清空旧数据）
            </label>
          </div>
          <label class="btn btn-sm" style="cursor:pointer;display:inline-block;">
            选择备份文件并导入
            <input type="file" id="input-import-json" accept=".json" style="display:none;">
          </label>
        </div>
      </div>
    `;

    body.querySelector("#btn-export-json").addEventListener("click", async () => {
      try {
        const data = await apiRequest("/api/backup/export");
        const blob = new Blob([JSON.stringify(data, null, 2)], { type: "application/json;charset=utf-8" });
        const url = URL.createObjectURL(blob);
        const a = document.createElement("a");
        a.href = url;
        a.download = `todo日程表-备份-${new Date().toISOString().slice(0, 10)}.json`;
        a.click();
        URL.revokeObjectURL(url);
        showToast("已下载备份文件", "success");
      } catch (err) {
        showToast(err.message, "error");
      }
    });

    body.querySelector("#input-import-json").addEventListener("change", async (e) => {
      const file = e.target.files?.[0];
      if (!file) return;
      const mode = body.querySelector('input[name="import-mode"]:checked')?.value || "merge";
      if (mode === "replace" && !window.confirm("覆盖恢复将先清空当前的待办与重要日，确定继续吗？")) {
        e.target.value = "";
        return;
      }
      try {
        const text = await file.text();
        const parsed = JSON.parse(text);
        const res = await apiRequest("/api/backup/import", {
          method: "POST",
          body: { mode, data: parsed },
        });
        await themeManager.refresh();
        if (onDataChanged) await onDataChanged();
        showToast(`恢复成功：导入 ${res.imported_tasks} 条待办、${res.imported_important_days} 个重要日`, "success");
      } catch (err) {
        showToast(`导入失败：${err.message}`, "error");
      } finally {
        e.target.value = "";
      }
    });
  }

  function renderAboutSection(body) {
    const version = versionResp.version || "0.5.0";
    const repoUrl = versionResp.repo_url || "";
    const releasesUrl = versionResp.releases_url || repoUrl;
    const changelogText = versionResp.changelog || "暂无维护记录";

    function buildStatusHtml(info) {
      if (!info) {
        return `<div class="hint">点击右侧按钮即可向 GitHub Releases 检查是否有新版本。</div>`;
      }
      if (info.has_update) {
        const dlUrl = info.asset_download_url || info.release_url || releasesUrl;
        return `
          <div class="update-result is-new">
            <div style="font-weight:700;">✨ 发现新版本 v${escapeHtml(info.latest_version)}${info.published_at ? `（${escapeHtml(info.published_at)}）` : ""}</div>
            ${info.release_notes ? `<pre class="release-notes-pre">${escapeHtml(info.release_notes)}</pre>` : ""}
            <div class="toolbar-group" style="margin-top:8px;">
              <a href="${escapeHtml(dlUrl)}" target="_blank" rel="noopener noreferrer" class="btn btn-primary btn-sm">下载最新版</a>
              <a href="${escapeHtml(info.release_url || releasesUrl)}" target="_blank" rel="noopener noreferrer" class="btn btn-sm">打开发布页</a>
            </div>
          </div>
        `;
      }
      if (info.status === "error") {
        return `<div class="hint" style="color:var(--warning);">${escapeHtml(info.message || "暂时无法连接 GitHub")}</div>`;
      }
      return `<div class="hint" style="color:var(--success);font-weight:600;">✓ ${escapeHtml(info.message || `当前已是最新版本（v${version}）`)}</div>`;
    }

    body.innerHTML = `
      <div class="form-grid">
        <div class="version-card">
          <div class="toolbar-group" style="justify-content:space-between;align-items:center;">
            <div>
              <div style="font-size:17px;font-weight:700;">todo日程表 <span class="version-tag">v${escapeHtml(version)}</span></div>
              <div class="hint" style="margin-top:2px;">
                开源仓库：<a href="${escapeHtml(repoUrl)}" target="_blank" rel="noopener noreferrer" class="link-accent">${escapeHtml(repoUrl)}</a>
              </div>
            </div>
            <button type="button" class="btn btn-primary btn-sm" id="btn-check-update">立即检查更新</button>
          </div>
          <div id="update-check-status" style="margin-top:12px;">${buildStatusHtml(lastUpdateInfo)}</div>
        </div>

        <div class="setting-banner">
          <strong>无损升级提示：</strong>下载新版 <code>todo日程表.exe</code> 后直接覆盖旧版即可，<strong>保留同级 <code>data/</code> 目录</strong>，待办、重要日与邮箱配置都会 100% 保留。
        </div>

        <div class="form-row">
          <label>升级维护记录（CHANGELOG）</label>
          <pre class="changelog-box">${escapeHtml(changelogText)}</pre>
        </div>
      </div>
    `;

    body.querySelector("#btn-check-update").addEventListener("click", async () => {
      const btn = body.querySelector("#btn-check-update");
      const statusBox = body.querySelector("#update-check-status");
      btn.disabled = true;
      btn.textContent = "检查中…";
      statusBox.innerHTML = `<div class="hint">正在连接 GitHub Releases 检查最新版本…</div>`;
      try {
        lastUpdateInfo = await apiRequest("/api/updates/check?force=1");
        statusBox.innerHTML = buildStatusHtml(lastUpdateInfo);
        if (lastUpdateInfo.has_update) {
          document.getElementById("settings-update-dot")?.classList.remove("hidden");
          showToast(`发现新版本 v${lastUpdateInfo.latest_version}`, "success");
        } else if (lastUpdateInfo.status === "error") {
          showToast(lastUpdateInfo.message, "warning");
        } else {
          showToast("当前已是最新版本", "success");
        }
      } catch (err) {
        statusBox.innerHTML = `<div class="hint" style="color:var(--danger);">检查失败：${escapeHtml(err.message)}</div>`;
      } finally {
        btn.disabled = false;
        btn.textContent = "立即检查更新";
      }
    });
  }

  render();
  openModal("设置", root, { wide: true });
}
