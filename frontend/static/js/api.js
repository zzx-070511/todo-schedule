// 统一 REST API 请求封装、紧迫度倒计时与公共工具函数

export const QUADRANT_LIST = [
  { key: "urgent_important", label: "重要且紧急", short: "优先攻坚", hint: "立即处理" },
  { key: "not_urgent_important", label: "重要但不紧急", short: "稳步规划", hint: "计划推进" },
  { key: "urgent_not_important", label: "紧急但不重要", short: "快速清掉", hint: "速办/委托" },
  { key: "not_urgent_not_important", label: "不重要不紧急", short: "放松摸鱼", hint: "有空再做" },
];

export const QUADRANT_MAP = Object.fromEntries(QUADRANT_LIST.map((q) => [q.key, q]));

export const REPEAT_LABELS = {
  none: "",
  daily: "每天",
  weekly: "每周",
  monthly: "每月",
};

export function escapeHtml(str) {
  return String(str ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#39;");
}

export function formatTodayStr() {
  const now = new Date();
  const y = now.getFullYear();
  const m = String(now.getMonth() + 1).padStart(2, "0");
  const d = String(now.getDate()).padStart(2, "0");
  return `${y}-${m}-${d}`;
}

export function isTaskOverdue(task) {
  if (!task || task.status === "done" || !task.due_date) return false;
  const now = new Date();
  if (task.due_time) {
    const due = new Date(`${task.due_date}T${task.due_time}:00`);
    return due.getTime() < now.getTime();
  }
  return task.due_date < formatTodayStr();
}

export function getUrgencyBadge(task) {
  if (!task || !task.due_date) return null;
  if (task.status === "done") {
    return {
      text: task.due_time ? `${task.due_date.slice(5)} ${task.due_time}` : task.due_date.slice(5),
      level: "done",
    };
  }

  const now = new Date();
  const todayStr = formatTodayStr();
  const tomorrow = new Date(now.getFullYear(), now.getMonth(), now.getDate() + 1);
  const tomorrowStr = `${tomorrow.getFullYear()}-${String(tomorrow.getMonth() + 1).padStart(2, "0")}-${String(tomorrow.getDate()).padStart(2, "0")}`;

  if (task.due_time) {
    const due = new Date(`${task.due_date}T${task.due_time}:00`);
    const diffMs = due.getTime() - now.getTime();
    const diffMin = Math.round(diffMs / 60000);
    if (diffMin < 0) {
      const overMin = Math.abs(diffMin);
      if (overMin < 60) return { text: `已逾期 ${overMin} 分钟`, level: "overdue" };
      const overHr = Math.round(overMin / 60);
      if (overHr < 24) return { text: `已逾期 ${overHr} 小时`, level: "overdue" };
      const overDay = Math.floor(overHr / 24);
      return { text: `已逾期 ${overDay} 天`, level: "overdue" };
    }
    if (diffMin <= 180) {
      if (diffMin < 60) return { text: `⚡ 仅剩 ${Math.max(1, diffMin)} 分钟`, level: "critical" };
      const hrs = Math.floor(diffMin / 60);
      const mins = diffMin % 60;
      return { text: `⚡ 仅剩 ${hrs}小时${mins ? mins + "分" : ""}`, level: "critical" };
    }
    if (task.due_date === todayStr) return { text: `今天 ${task.due_time}`, level: "today" };
    if (task.due_date === tomorrowStr) return { text: `明天 ${task.due_time}`, level: "soon" };
    return { text: `${task.due_date.slice(5)} ${task.due_time}`, level: "normal" };
  }

  if (task.due_date < todayStr) {
    const d1 = new Date(`${task.due_date}T00:00:00`);
    const d2 = new Date(`${todayStr}T00:00:00`);
    const overDays = Math.max(1, Math.round((d2 - d1) / 86400000));
    return { text: `已逾期 ${overDays} 天`, level: "overdue" };
  }
  if (task.due_date === todayStr) return { text: "今天截止", level: "today" };
  if (task.due_date === tomorrowStr) return { text: "明天截止", level: "soon" };
  return { text: task.due_date.slice(5), level: "normal" };
}

export function formatReminderRule(task) {
  if (!task.due_date || !task.reminder_enabled) return "";
  return task.due_time ? "前1天+前1小时" : "前1天";
}

export async function apiRequest(path, options = {}) {
  const isFormData = options.body instanceof FormData;
  const headers = isFormData ? { ...(options.headers || {}) } : { "Content-Type": "application/json", ...(options.headers || {}) };
  const config = { ...options, headers };
  if (!isFormData && config.body && typeof config.body !== "string") {
    config.body = JSON.stringify(config.body);
  }
  const resp = await fetch(path, config);
  let data = {};
  try {
    data = await resp.json();
  } catch {
    data = {};
  }
  if (!resp.ok) {
    throw new Error(data.error || `请求失败（状态码 ${resp.status}）`);
  }
  return data;
}

export function showToast(message, type = "info") {
  const container = document.getElementById("toast-container");
  if (!container) return;
  const el = document.createElement("div");
  el.className = `toast ${type}`;
  el.textContent = message;
  container.appendChild(el);
  setTimeout(() => el.remove(), 3400);
}

export function openModal(title, contentEl, { wide = false } = {}) {
  const backdrop = document.getElementById("modal-root");
  const card = document.getElementById("modal-card");
  const titleEl = document.getElementById("modal-title");
  const bodyEl = document.getElementById("modal-body");
  card.classList.toggle("modal-wide", Boolean(wide));
  titleEl.textContent = title;
  bodyEl.innerHTML = "";
  bodyEl.appendChild(contentEl);
  backdrop.classList.remove("hidden");
}

export function closeModal() {
  const backdrop = document.getElementById("modal-root");
  backdrop.classList.add("hidden");
}
