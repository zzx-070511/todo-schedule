import { apiRequest, escapeHtml, showToast } from "./api.js";

function notificationPermissionText() {
  if (!("Notification" in window)) {
    return "当前浏览器不支持桌面通知 API（仍可使用页面内提示与邮件提醒）";
  }
  if (Notification.permission === "granted") return "已授权（到期时将弹出桌面通知）";
  if (Notification.permission === "denied") return "已被浏览器拦截，请在地址栏权限设置中重新允许";
  return "尚未授权";
}

export function initSettingsView(container, { onCheckNow }) {
  async function render() {
    const data = await apiRequest("/api/settings");
    const settings = data.settings || {};
    const presets = data.presets || {};

    container.innerHTML = `
      <div class="settings-card">
        <h3>提醒规则说明</h3>
        <div class="hint" style="font-size:13px;color:var(--text);">
          • <strong>仅设置了截止日期</strong>：在截止前一天（按下方设置的时刻，默认 09:00）提醒 1 次。<br>
          • <strong>同时设置了具体时间点</strong>：在截止前 1 天和截止前 1 小时各提醒 1 次。<br>
          • 已完成的事项不会再提醒；修改截止日期或时间后会自动重新计算提醒。
        </div>
      </div>

      <div class="settings-card">
        <h3>邮箱提醒配置（QQ 邮箱 / 163 邮箱）</h3>
        <form id="settings-form" class="form-grid">
          <div class="form-row">
            <label class="checkbox-label">
              <input id="set-email-enabled" type="checkbox" ${settings.email_enabled ? "checked" : ""}>
              启用到期邮件提醒
            </label>
          </div>
          <div class="form-row-inline">
            <div class="form-row">
              <label for="set-provider">邮箱类型预设</label>
              <select id="set-provider">
                <option value="qq" ${settings.smtp_provider === "qq" ? "selected" : ""}>QQ 邮箱（smtp.qq.com:465）</option>
                <option value="163" ${settings.smtp_provider === "163" ? "selected" : ""}>163 邮箱（smtp.163.com:465）</option>
                <option value="custom" ${settings.smtp_provider === "custom" ? "selected" : ""}>自定义 SMTP</option>
              </select>
            </div>
            <div class="form-row">
              <label for="set-date-hour">纯日期任务提醒时刻</label>
              <input id="set-date-hour" type="time" value="${escapeHtml(settings.date_only_reminder_hour || "09:00")}">
            </div>
          </div>
          <div class="form-row-inline">
            <div class="form-row">
              <label for="set-smtp-host">SMTP 服务器</label>
              <input id="set-smtp-host" type="text" value="${escapeHtml(settings.smtp_host || "")}" placeholder="smtp.qq.com">
            </div>
            <div class="form-row">
              <label for="set-smtp-port">端口</label>
              <input id="set-smtp-port" type="number" min="1" max="65535" value="${escapeHtml(settings.smtp_port || 465)}">
            </div>
          </div>
          <div class="form-row">
            <label class="checkbox-label">
              <input id="set-smtp-ssl" type="checkbox" ${settings.smtp_use_ssl ? "checked" : ""}>
              使用 SSL 加密（465 端口勾选；587 端口取消勾选使用 STARTTLS）
            </label>
          </div>
          <div class="form-row-inline">
            <div class="form-row">
              <label for="set-smtp-user">发件邮箱账号</label>
              <input id="set-smtp-user" type="email" value="${escapeHtml(settings.smtp_user || "")}" placeholder="example@qq.com 或 example@163.com">
            </div>
            <div class="form-row">
              <label for="set-smtp-password">SMTP 授权码（不是登录密码）</label>
              <input id="set-smtp-password" type="password" placeholder="${settings.smtp_password_set ? "已保存（留空表示不修改）" : "请输入 16 位或对应授权码"}">
            </div>
          </div>
          <div class="form-row">
            <label for="set-recipient">收件邮箱（可填自己同一邮箱）</label>
            <input id="set-recipient" type="email" value="${escapeHtml(settings.recipient_email || "")}" placeholder="留空测试时默认发给发件邮箱">
          </div>
          <div class="form-actions" style="justify-content:space-between;align-items:center;">
            <span class="hint">授权码仅保存在你本机 SQLite 数据库中，不会上传到 GitHub。</span>
            <div class="toolbar-group">
              <button type="button" class="btn" id="btn-test-email">发送测试邮件</button>
              <button type="submit" class="btn btn-primary">保存设置</button>
            </div>
          </div>
        </form>
        <div id="settings-feedback" class="hint" style="margin-top:8px;"></div>

        <details class="guide-details">
          <summary>如何获取 QQ 邮箱 / 163 邮箱的 SMTP 授权码？</summary>
          <p><strong>QQ 邮箱</strong>：网页版登录 QQ 邮箱 → 设置 → 账号 → 下滑找到「POP3/IMAP/SMTP/Exchange/CardDAV/CalDAV 服务」→ 开启「POP3/SMTP 服务」→ 按提示发短信验证后生成 16 位授权码，粘贴到上方授权码输入框。</p>
          <p><strong>163 邮箱</strong>：网页版登录 163 邮箱 → 设置 → POP3/SMTP/IMAP → 开启「POP3/SMTP 服务」→ 新增授权密码并复制填入上方授权码输入框。</p>
        </details>
      </div>

      <div class="settings-card">
        <h3>浏览器桌面通知与手动检查</h3>
        <div class="toolbar-group" style="justify-content:space-between;">
          <div>
            <div>当前状态：<strong id="notif-perm-status">${escapeHtml(notificationPermissionText())}</strong></div>
            <div class="hint">浏览器打开本页面期间，后台每 15 秒同步一次提醒记录。</div>
          </div>
          <div class="toolbar-group">
            <button type="button" class="btn" id="btn-enable-browser-notif">开启浏览器桌面通知</button>
            <button type="button" class="btn" id="btn-check-now">立即检查提醒</button>
          </div>
        </div>
      </div>
    `;

    const providerSelect = container.querySelector("#set-provider");
    const hostInput = container.querySelector("#set-smtp-host");
    const portInput = container.querySelector("#set-smtp-port");
    const sslInput = container.querySelector("#set-smtp-ssl");
    const feedback = container.querySelector("#settings-feedback");

    providerSelect.addEventListener("change", () => {
      const p = presets[providerSelect.value];
      if (p && providerSelect.value !== "custom") {
        hostInput.value = p.host || "";
        portInput.value = p.port || 465;
        sslInput.checked = Boolean(p.use_ssl);
      }
    });

    function collectPayload() {
      return {
        email_enabled: container.querySelector("#set-email-enabled").checked,
        smtp_provider: providerSelect.value,
        smtp_host: hostInput.value.trim(),
        smtp_port: Number(portInput.value || 465),
        smtp_use_ssl: sslInput.checked,
        smtp_user: container.querySelector("#set-smtp-user").value.trim(),
        smtp_password: container.querySelector("#set-smtp-password").value.trim(),
        recipient_email: container.querySelector("#set-recipient").value.trim(),
        date_only_reminder_hour: container.querySelector("#set-date-hour").value || "09:00",
      };
    }

    container.querySelector("#settings-form").addEventListener("submit", async (e) => {
      e.preventDefault();
      feedback.textContent = "正在保存…";
      try {
        await apiRequest("/api/settings", { method: "PUT", body: collectPayload() });
        feedback.style.color = "var(--success)";
        feedback.textContent = "设置已保存。";
        showToast("提醒设置已保存", "success");
        await render();
      } catch (err) {
        feedback.style.color = "var(--danger)";
        feedback.textContent = err.message;
        showToast(err.message, "error");
      }
    });

    container.querySelector("#btn-test-email").addEventListener("click", async () => {
      feedback.style.color = "var(--text-muted)";
      feedback.textContent = "正在发送测试邮件，请稍候…";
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

    container.querySelector("#btn-enable-browser-notif").addEventListener("click", async () => {
      if (!("Notification" in window)) {
        showToast("当前浏览器不支持桌面通知", "warning");
        return;
      }
      const perm = await Notification.requestPermission();
      container.querySelector("#notif-perm-status").textContent = notificationPermissionText();
      if (perm === "granted") {
        showToast("已开启浏览器桌面通知", "success");
        new Notification("todo日程表", { body: "浏览器桌面通知已就绪！" });
      } else {
        showToast("未获得通知权限", "warning");
      }
    });

    container.querySelector("#btn-check-now").addEventListener("click", async () => {
      try {
        const res = await apiRequest("/api/reminders/check-now", { method: "POST" });
        showToast(`检查完成，新触发 ${res.triggered_count || 0} 条提醒`, "success");
        if (onCheckNow) await onCheckNow();
      } catch (err) {
        showToast(err.message, "error");
      }
    });
  }

  return { refresh: render };
}
