import { apiRequest, closeModal, escapeHtml, showToast } from "./api.js";
import { initCalendarView } from "./calendar.js";
import { initImportantDaysView } from "./important_days.js";
import { initQuadrantsView } from "./quadrants.js";
import { initSettingsView } from "./settings.js";

const navButtons = Array.from(document.querySelectorAll("#main-nav .nav-btn"));
const views = {
  quadrants: document.getElementById("view-quadrants"),
  calendar: document.getElementById("view-calendar"),
  "important-days": document.getElementById("view-important-days"),
  settings: document.getElementById("view-settings"),
};

document.getElementById("modal-close").addEventListener("click", closeModal);
document.getElementById("modal-root").addEventListener("click", (e) => {
  if (e.target.id === "modal-root") closeModal();
});

let currentTab = "quadrants";
const controllers = {};
const seenNotificationIds = new Set();
let notifBootstrapped = false;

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

const bellBtn = document.getElementById("notif-bell-btn");
const notifBadge = document.getElementById("notif-badge");
const notifDropdown = document.getElementById("notif-dropdown");
const notifList = document.getElementById("notif-list");
const notifReadAllBtn = document.getElementById("notif-read-all-btn");

function emailStatusBadge(item) {
  if (item.email_status === "sent") return `<span class="badge badge-success">邮件已发</span>`;
  if (item.email_status === "failed") {
    return `<span class="badge badge-danger" title="${escapeHtml(item.email_error || "")}">邮件失败</span>`;
  }
  return `<span class="badge">仅应用内</span>`;
}

async function refreshNotifications() {
  try {
    const data = await apiRequest("/api/notifications");
    const items = data.notifications || [];
    const unreadCount = Number(data.unread_count || 0);

    if (unreadCount > 0) {
      notifBadge.textContent = String(unreadCount);
      notifBadge.classList.remove("hidden");
      notifBadge.classList.add("badge-danger");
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
        <div style="margin-top:2px;">${escapeHtml(item.message)}</div>
        ${item.email_error ? `<div class="hint" style="color:var(--danger);">${escapeHtml(item.email_error)}</div>` : ""}
        <div class="notif-item-meta">
          <span>${escapeHtml(item.created_at)} · ${emailStatusBadge(item)}</span>
          ${item.is_read ? "" : `<button type="button" class="btn btn-sm btn-mark-read">标为已读</button>`}
        </div>
      `;
      const markBtn = el.querySelector(".btn-mark-read");
      if (markBtn) {
        markBtn.addEventListener("click", async () => {
          try {
            await apiRequest(`/api/notifications/${item.id}/read`, { method: "POST" });
            await refreshNotifications();
          } catch (err) {
            showToast(err.message, "error");
          }
        });
      }
      notifList.appendChild(el);
    }
  } catch {
    // 静默忽略短暂轮询异常
  }
}

bellBtn.addEventListener("click", (e) => {
  e.stopPropagation();
  const isHidden = notifDropdown.classList.toggle("hidden");
  if (!isHidden) {
    refreshNotifications();
  }
});

document.addEventListener("click", (e) => {
  if (!notifDropdown.contains(e.target) && e.target !== bellBtn) {
    notifDropdown.classList.add("hidden");
  }
});

notifReadAllBtn.addEventListener("click", async () => {
  try {
    await apiRequest("/api/notifications/read-all", { method: "POST" });
    await refreshNotifications();
  } catch (err) {
    showToast(err.message, "error");
  }
});

controllers.quadrants = initQuadrantsView(views.quadrants, { onDataChanged: refreshAllViews });
controllers.calendar = initCalendarView(views.calendar, { onDataChanged: refreshAllViews });
controllers["important-days"] = initImportantDaysView(views["important-days"], { onDataChanged: refreshAllViews });
controllers.settings = initSettingsView(views.settings, { onCheckNow: refreshNotifications });

async function switchTab(tabName) {
  currentTab = tabName;
  navButtons.forEach((btn) => btn.classList.toggle("active", btn.dataset.tab === tabName));
  Object.entries(views).forEach(([name, el]) => {
    el.classList.toggle("active", name === tabName);
  });
  await refreshAllViews();
}

navButtons.forEach((btn) => {
  btn.addEventListener("click", () => {
    switchTab(btn.dataset.tab);
  });
});

switchTab("quadrants");
refreshNotifications();
setInterval(refreshNotifications, 15000);
