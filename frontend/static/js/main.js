import { apiRequest, closeModal, escapeHtml, showToast } from "./api.js";
import { initCalendarView } from "./calendar.js";
import { initImportantDaysView } from "./important_days.js";
import { initQuadrantsView } from "./quadrants.js";
import { openSettingsModal } from "./settings.js";
import { createThemeManager } from "./themes.js";

const navButtons = Array.from(document.querySelectorAll("#main-nav .nav-btn"));
const views = {
  quadrants: document.getElementById("view-quadrants"),
  calendar: document.getElementById("view-calendar"),
  "important-days": document.getElementById("view-important-days"),
};

document.getElementById("modal-close").addEventListener("click", closeModal);
document.getElementById("modal-root").addEventListener("click", (e) => {
  if (e.target.id === "modal-root") closeModal();
});

let currentTab = "quadrants";
const controllers = {};
const seenNotificationIds = new Set();
let notifBootstrapped = false;

const themeManager = createThemeManager({
  onAppearanceChanged: () => refreshAllViews(),
});

async function refreshAllViews() {
  const activeCtrl = controllers[currentTab];
  if (activeCtrl) {
    try {
      await activeCtrl.refresh();
    } catch (err) {
      showToast(err.message, "error");
    }
  }
}

// 顶栏 Popover（主题 / 提醒）互斥开关
const themeBtn = document.getElementById("theme-toggle-btn");
const themePopover = document.getElementById("theme-popover");
const bellBtn = document.getElementById("notif-bell-btn");
const notifBadge = document.getElementById("notif-badge");
const notifDropdown = document.getElementById("notif-dropdown");
const notifList = document.getElementById("notif-list");
const notifReadAllBtn = document.getElementById("notif-read-all-btn");

themeBtn.addEventListener("click", (e) => {
  e.stopPropagation();
  notifDropdown.classList.add("hidden");
  themePopover.classList.toggle("hidden");
});

bellBtn.addEventListener("click", (e) => {
  e.stopPropagation();
  themePopover.classList.add("hidden");
  const isHidden = notifDropdown.classList.toggle("hidden");
  if (!isHidden) refreshNotifications();
});

document.addEventListener("click", (e) => {
  if (!themePopover.contains(e.target) && !themeBtn.contains(e.target)) {
    themePopover.classList.add("hidden");
  }
  if (!notifDropdown.contains(e.target) && !bellBtn.contains(e.target)) {
    notifDropdown.classList.add("hidden");
  }
});

document.getElementById("settings-open-btn").addEventListener("click", () => {
  themePopover.classList.add("hidden");
  notifDropdown.classList.add("hidden");
  openSettingsModal({
    themeManager,
    onCheckNow: refreshNotifications,
    onDataChanged: refreshAllViews,
  });
});

const updateBanner = document.getElementById("update-banner");
const settingsUpdateDot = document.getElementById("settings-update-dot");
const DISMISSED_VER_KEY = "todo_dismissed_update_version";

async function checkUpdateOnStartup() {
  try {
    const info = await apiRequest("/api/updates/check");
    if (!info || !info.has_update) return;

    settingsUpdateDot?.classList.remove("hidden");

    const dismissed = localStorage.getItem(DISMISSED_VER_KEY);
    if (dismissed === info.latest_version || !updateBanner) return;

    const downloadUrl = info.asset_download_url || info.release_url;
    const summaryText = info.release_name ? `（${info.release_name}）` : "";
    updateBanner.innerHTML = `
      <div class="update-banner-main">
        <span class="update-pill">新版本</span>
        <span>发现新版本 <strong>v${escapeHtml(info.latest_version)}</strong>${escapeHtml(summaryText)}，覆盖旧版 exe 即可无损升级（保留 data/ 目录）。</span>
      </div>
      <div class="update-banner-actions">
        <a href="${escapeHtml(downloadUrl)}" target="_blank" rel="noopener noreferrer" class="btn btn-primary btn-sm">前往下载</a>
        <button type="button" class="btn btn-sm" id="update-banner-detail">查看详情</button>
        <button type="button" class="btn-icon-sm" id="update-banner-dismiss" title="暂不提醒此版本">×</button>
      </div>
    `;
    updateBanner.classList.remove("hidden");

    updateBanner.querySelector("#update-banner-detail")?.addEventListener("click", () => {
      openSettingsModal({
        themeManager,
        onCheckNow: refreshNotifications,
        onDataChanged: refreshAllViews,
        initialSection: "about",
      });
    });

    updateBanner.querySelector("#update-banner-dismiss")?.addEventListener("click", () => {
      localStorage.setItem(DISMISSED_VER_KEY, info.latest_version);
      updateBanner.classList.add("hidden");
    });
  } catch {
    // 离线或接口暂不可用时静默忽略，不打扰正常使用
  }
}

function emailStatusBadge(item) {
  if (item.email_status === "sent") return `<span class="badge-soft ok">邮件已发</span>`;
  if (item.email_status === "failed") {
    return `<span class="badge-soft err" title="${escapeHtml(item.email_error || "")}">邮件失败</span>`;
  }
  return `<span class="badge-soft">仅应用内</span>`;
}

async function refreshNotifications() {
  try {
    const data = await apiRequest("/api/notifications");
    const items = data.notifications || [];
    const unreadCount = Number(data.unread_count || 0);

    if (unreadCount > 0) {
      notifBadge.textContent = unreadCount > 99 ? "99+" : String(unreadCount);
      notifBadge.classList.remove("hidden");
    } else {
      notifBadge.classList.add("hidden");
    }

    for (const item of items) {
      if (!seenNotificationIds.has(item.id)) {
        seenNotificationIds.add(item.id);
        if (notifBootstrapped && !item.is_read) {
          showToast(item.title, "warning");
          if ("Notification" in window && Notification.permission === "granted") {
            new Notification("todo日程表 提醒", { body: `${item.title}\n${item.message}` });
          }
        }
      }
    }
    notifBootstrapped = true;

    if (!items.length) {
      notifList.innerHTML = `<div class="empty-state">暂无提醒记录</div>`;
      return;
    }

    notifList.innerHTML = "";
    for (const item of items) {
      const el = document.createElement("div");
      el.className = `notif-item ${item.is_read ? "" : "unread"}`;
      el.innerHTML = `
        <div style="font-weight:600;">${escapeHtml(item.title)}</div>
        <div style="margin-top:2px;font-size:12.5px;">${escapeHtml(item.message)}</div>
        ${item.email_error ? `<div class="hint" style="color:var(--danger);">${escapeHtml(item.email_error)}</div>` : ""}
        <div class="notif-item-meta">
          <span>${escapeHtml(item.created_at)} · ${emailStatusBadge(item)}</span>
          ${item.is_read ? "" : `<button type="button" class="btn btn-sm btn-mark-read">已读</button>`}
        </div>
      `;
      el.querySelector(".btn-mark-read")?.addEventListener("click", async () => {
        try {
          await apiRequest(`/api/notifications/${item.id}/read`, { method: "POST" });
          await refreshNotifications();
        } catch (err) {
          showToast(err.message, "error");
        }
      });
      notifList.appendChild(el);
    }
  } catch {
    // 忽略短暂轮询异常
  }
}

notifReadAllBtn.addEventListener("click", async () => {
  try {
    await apiRequest("/api/notifications/read-all", { method: "POST" });
    await refreshNotifications();
  } catch (err) {
    showToast(err.message, "error");
  }
});

controllers.quadrants = initQuadrantsView(views.quadrants, {
  onDataChanged: refreshAllViews,
  getAppearance: () => themeManager.getSnapshot(),
});
controllers.calendar = initCalendarView(views.calendar, { onDataChanged: refreshAllViews });
controllers["important-days"] = initImportantDaysView(views["important-days"], { onDataChanged: refreshAllViews });

async function switchTab(tabName) {
  currentTab = tabName;
  navButtons.forEach((btn) => btn.classList.toggle("active", btn.dataset.tab === tabName));
  Object.entries(views).forEach(([name, el]) => {
    el.classList.toggle("active", name === tabName);
  });
  await refreshAllViews();
}

navButtons.forEach((btn) => {
  btn.addEventListener("click", () => switchTab(btn.dataset.tab));
});

(async () => {
  try {
    await themeManager.refresh();
  } catch {
    // 回退默认主题
  }
  await switchTab("quadrants");
  await refreshNotifications();
  setInterval(refreshNotifications, 15000);
  checkUpdateOnStartup();
})();
