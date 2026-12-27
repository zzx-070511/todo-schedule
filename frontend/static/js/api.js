// 统一 REST API 请求封装与基础工具函数

export const QUADRANT_LIST = [
  { key: "urgent_important", label: "重要且紧急", hint: "立即处理" },
  { key: "not_urgent_important", label: "重要但不紧急", hint: "计划推进" },
  { key: "urgent_not_important", label: "紧急但不重要", hint: "尽快处理/委托" },
  { key: "not_urgent_not_important", label: "不重要不紧急", hint: "有空再做" },
];

export const QUADRANT_MAP = Object.fromEntries(QUADRANT_LIST.map((q) => [q.key, q]));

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
  if (!task || task.status === "done" || !task.due_date) {
    return false;
  }
  const now = new Date();
  if (task.due_time) {
    const due = new Date(`${task.due_date}T${task.due_time}:00`);
    return due.getTime() < now.getTime();
  }
  const todayStr = formatTodayStr();
  return task.due_date < todayStr;
}

export function formatReminderRule(task) {
  if (!task.due_date || !task.reminder_enabled) {
    return "";
  }
  return task.due_time ? "提醒：前1天 + 前1小时" : "提醒：前1天";
}

export async function apiRequest(path, options = {}) {
  const config = {
    headers: { "Content-Type": "application/json", ...(options.headers || {}) },
    ...options,
  };
  if (config.body && typeof config.body !== "string") {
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
  setTimeout(() => {
    el.remove();
  }, 3600);
}

export function openModal(title, contentEl) {
  const backdrop = document.getElementById("modal-root");
  const titleEl = document.getElementById("modal-title");
  const bodyEl = document.getElementById("modal-body");
  titleEl.textContent = title;
  bodyEl.innerHTML = "";
  bodyEl.appendChild(contentEl);
  backdrop.classList.remove("hidden");
}

export function closeModal() {
  const backdrop = document.getElementById("modal-root");
  backdrop.classList.add("hidden");
}
