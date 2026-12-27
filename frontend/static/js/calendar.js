import { apiRequest, escapeHtml, formatTodayStr, showToast } from "./api.js";
import { createTaskItemElement, openTaskFormModal } from "./quadrants.js";

const WEEKDAYS = ["一", "二", "三", "四", "五", "六", "日"];

function pad(n) {
  return String(n).padStart(2, "0");
}

export function initCalendarView(container, { onDataChanged }) {
  const today = new Date();
  const todayStr = formatTodayStr();
  const state = {
    year: today.getFullYear(),
    month: today.getMonth() + 1,
    selectedDate: todayStr,
    daysMap: {},
  };

  function buildMonthCells(year, month) {
    const firstDay = new Date(year, month - 1, 1);
    const startWeekday = (firstDay.getDay() + 6) % 7; // 周一 = 0
    const daysInMonth = new Date(year, month, 0).getDate();
    const prevMonthDays = new Date(year, month - 1, 0).getDate();

    const cells = [];
    for (let i = startWeekday - 1; i >= 0; i--) {
      const d = prevMonthDays - i;
      const py = month === 1 ? year - 1 : year;
      const pm = month === 1 ? 12 : month - 1;
      cells.push({ dateStr: `${py}-${pad(pm)}-${pad(d)}`, day: d, currentMonth: false });
    }
    for (let d = 1; d <= daysInMonth; d++) {
      cells.push({ dateStr: `${year}-${pad(month)}-${pad(d)}`, day: d, currentMonth: true });
    }
    const remaining = (7 - (cells.length % 7)) % 7;
    for (let d = 1; d <= remaining; d++) {
      const ny = month === 12 ? year + 1 : year;
      const nm = month === 12 ? 1 : month + 1;
      cells.push({ dateStr: `${ny}-${pad(nm)}-${pad(d)}`, day: d, currentMonth: false });
    }
    return cells;
  }

  function renderDetailPanel() {
    const detailEl = container.querySelector("#calendar-detail");
    if (!detailEl) return;
    const entry = state.daysMap[state.selectedDate] || { tasks: [], important_days: [] };

    detailEl.innerHTML = `
      <div class="calendar-header">
        <h3 style="margin:0;">${escapeHtml(state.selectedDate)}</h3>
        <button type="button" class="btn btn-sm btn-primary" id="cal-add-task-btn">+ 在此日新增</button>
      </div>
      <div class="detail-section">
        <h4>重要日（${entry.important_days.length}）</h4>
        <div id="cal-important-list"></div>
      </div>
      <div class="detail-section">
        <h4>待办与备忘（${entry.tasks.length}）</h4>
        <div class="task-list" id="cal-task-list"></div>
      </div>
    `;

    detailEl.querySelector("#cal-add-task-btn").addEventListener("click", () => {
      openTaskFormModal({
        presetDate: state.selectedDate,
        presetQuadrant: "urgent_important",
        onSaved: onDataChanged,
      });
    });

    const impListEl = detailEl.querySelector("#cal-important-list");
    if (!entry.important_days.length) {
      impListEl.innerHTML = `<div class="hint">当天无重要日</div>`;
    } else {
      for (const imp of entry.important_days) {
        const div = document.createElement("div");
        div.className = "day-chip important";
        div.style.marginBottom = "4px";
        div.style.padding = "4px 8px";
        div.textContent = `${imp.title} · ${imp.display_text}`;
        impListEl.appendChild(div);
      }
    }

    const taskListEl = detailEl.querySelector("#cal-task-list");
    if (!entry.tasks.length) {
      taskListEl.innerHTML = `<div class="empty-state">当天暂无待办事项</div>`;
    } else {
      for (const task of entry.tasks) {
        taskListEl.appendChild(createTaskItemElement(task, { onChanged: onDataChanged }));
      }
    }
  }

  async function render() {
    const data = await apiRequest(`/api/calendar?year=${state.year}&month=${state.month}`);
    state.daysMap = data.days || {};

    const cells = buildMonthCells(state.year, state.month);

    container.innerHTML = `
      <div class="calendar-layout">
        <div class="calendar-panel">
          <div class="calendar-header">
            <div class="toolbar-group">
              <button type="button" class="btn btn-sm" id="cal-prev-btn">← 上月</button>
              <button type="button" class="btn btn-sm" id="cal-today-btn">今天</button>
              <button type="button" class="btn btn-sm" id="cal-next-btn">下月 →</button>
            </div>
            <h3 style="margin:0;">${state.year} 年 ${state.month} 月</h3>
          </div>
          <div class="calendar-weekdays">
            ${WEEKDAYS.map((w) => `<div class="weekday-cell">周${w}</div>`).join("")}
          </div>
          <div class="calendar-grid">
            ${cells
              .map((cell) => {
                const entry = state.daysMap[cell.dateStr] || { tasks: [], important_days: [] };
                const classes = ["day-cell"];
                if (!cell.currentMonth) classes.push("other-month");
                if (cell.dateStr === todayStr) classes.push("today");
                if (cell.dateStr === state.selectedDate) classes.push("selected");
                return `
                  <div class="${classes.join(" ")}" data-date="${cell.dateStr}">
                    <div class="day-num">${cell.day}</div>
                    <div class="day-badges">
                      ${entry.important_days
                        .slice(0, 2)
                        .map((imp) => `<div class="day-chip important" title="${escapeHtml(imp.title)}">★ ${escapeHtml(imp.title)}</div>`)
                        .join("")}
                      ${entry.tasks.length > 0 ? `<div class="day-chip task">${entry.tasks.length} 条待办</div>` : ""}
                    </div>
                  </div>
                `;
              })
              .join("")}
          </div>
        </div>
        <aside class="calendar-detail" id="calendar-detail"></aside>
      </div>
    `;

    container.querySelector("#cal-prev-btn").addEventListener("click", () => {
      if (state.month === 1) {
        state.year -= 1;
        state.month = 12;
      } else {
        state.month -= 1;
      }
      render().catch((err) => showToast(err.message, "error"));
    });

    container.querySelector("#cal-next-btn").addEventListener("click", () => {
      if (state.month === 12) {
        state.year += 1;
        state.month = 1;
      } else {
        state.month += 1;
      }
      render().catch((err) => showToast(err.message, "error"));
    });

    container.querySelector("#cal-today-btn").addEventListener("click", () => {
      const now = new Date();
      state.year = now.getFullYear();
      state.month = now.getMonth() + 1;
      state.selectedDate = formatTodayStr();
      render().catch((err) => showToast(err.message, "error"));
    });

    container.querySelectorAll(".day-cell").forEach((cellEl) => {
      cellEl.addEventListener("click", () => {
        state.selectedDate = cellEl.dataset.date;
        container.querySelectorAll(".day-cell.selected").forEach((c) => c.classList.remove("selected"));
        cellEl.classList.add("selected");
        renderDetailPanel();
      });
    });

    renderDetailPanel();
  }

  return { refresh: render };
}
