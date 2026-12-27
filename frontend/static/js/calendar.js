import { apiRequest, escapeHtml, formatTodayStr, showToast } from "./api.js";
import { getLunarInfo } from "./lunar.js";
import { createTaskItemElement, openTaskFormModal } from "./quadrants.js";

const WEEKDAYS = ["一", "二", "三", "四", "五", "六", "日"];

function pad(n) {
  return String(n).padStart(2, "0");
}

function getWeekdayLabel(dateStr) {
  const [y, m, d] = dateStr.split("-").map(Number);
  const idx = (new Date(y, m - 1, d).getDay() + 6) % 7;
  return `周${WEEKDAYS[idx]}`;
}

export function initCalendarView(container, { onDataChanged }) {
  const today = new Date();
  const todayStr = formatTodayStr();
  const state = {
    year: today.getFullYear(),
    month: today.getMonth() + 1,
    selectedDate: todayStr,
    daysMap: {},
    holidays: {},
  };

  function buildMonthCells(year, month) {
    const firstDay = new Date(year, month - 1, 1);
    const startWeekday = (firstDay.getDay() + 6) % 7;
    const daysInMonth = new Date(year, month, 0).getDate();
    const prevMonthDays = new Date(year, month - 1, 0).getDate();

    const cells = [];
    for (let i = startWeekday - 1; i >= 0; i--) {
      const d = prevMonthDays - i;
      const py = month === 1 ? year - 1 : year;
      const pm = month === 1 ? 12 : month - 1;
      cells.push({ dateStr: `${py}-${pad(pm)}-${pad(d)}`, day: d, currentMonth: false, col: cells.length % 7 });
    }
    for (let d = 1; d <= daysInMonth; d++) {
      cells.push({ dateStr: `${year}-${pad(month)}-${pad(d)}`, day: d, currentMonth: true, col: cells.length % 7 });
    }
    const remaining = (7 - (cells.length % 7)) % 7;
    for (let d = 1; d <= remaining; d++) {
      const ny = month === 12 ? year + 1 : year;
      const nm = month === 12 ? 1 : month + 1;
      cells.push({ dateStr: `${ny}-${pad(nm)}-${pad(d)}`, day: d, currentMonth: false, col: cells.length % 7 });
    }
    return cells;
  }

  function renderDetailPanel() {
    const detailEl = container.querySelector("#calendar-detail");
    if (!detailEl) return;
    const entry = state.daysMap[state.selectedDate] || { tasks: [], important_days: [] };
    const holiday = state.holidays[state.selectedDate];
    const lunar = getLunarInfo(state.selectedDate);
    const weekday = getWeekdayLabel(state.selectedDate);

    let dayStatusTag = "";
    if (holiday) {
      dayStatusTag = holiday.is_off_day
        ? `<span class="badge-holiday-off">休 · ${escapeHtml(holiday.name)}</span>`
        : `<span class="badge-holiday-work">班 · ${escapeHtml(holiday.name)}调休</span>`;
    }

    detailEl.innerHTML = `
      <div class="cal-detail-header">
        <div>
          <h3 style="margin:0;">${escapeHtml(state.selectedDate)} · ${weekday}</h3>
          <div class="hint" style="margin-top:2px;">
            ${escapeHtml(lunar.fullText)}${lunar.festival ? ` · ${escapeHtml(lunar.festival)}` : ""}
            ${dayStatusTag}
          </div>
        </div>
        <button type="button" class="btn btn-sm btn-primary" id="cal-add-task-btn">+ 在此日新增</button>
      </div>

      ${
        entry.important_days.length
          ? `
        <div class="cal-imp-banners">
          ${entry.important_days
            .map(
              (imp) => `
              <div class="cal-imp-banner ${imp.effective_mode}">
                <img src="${escapeHtml(imp.icon_url)}" alt="" class="cal-imp-sticker">
                <div>
                  <div style="font-weight:700;">${escapeHtml(imp.title)}</div>
                  <div class="hint">${escapeHtml(imp.display_text)}</div>
                </div>
              </div>
            `
            )
            .join("")}
        </div>
      `
          : ""
      }

      <div class="detail-section">
        <h4>当天待办与备忘（${entry.tasks.length}）</h4>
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

    const taskListEl = detailEl.querySelector("#cal-task-list");
    if (!entry.tasks.length) {
      taskListEl.innerHTML = `<div class="empty-state">当天暂无待办事项</div>`;
    } else {
      for (const task of entry.tasks) {
        taskListEl.appendChild(createTaskItemElement(task, { onChanged: onDataChanged, compact: true, draggable: false }));
      }
    }
  }

  async function render() {
    const data = await apiRequest(`/api/calendar?year=${state.year}&month=${state.month}`);
    state.daysMap = data.days || {};
    state.holidays = data.holidays || {};

    const cells = buildMonthCells(state.year, state.month);

    container.innerHTML = `
      <div class="calendar-layout">
        <div class="calendar-panel">
          <div class="calendar-header">
            <h2 style="margin:0;font-size:20px;">${state.year} 年 ${state.month} 月</h2>
            <div class="toolbar-group">
              <div class="cal-legend">
                <span class="legend-item"><i class="lg-dot lg-off"></i>休</span>
                <span class="legend-item"><i class="lg-dot lg-work"></i>班</span>
                <span class="legend-item"><i class="lg-dot lg-wk"></i>周末</span>
              </div>
              <button type="button" class="btn btn-sm" id="cal-prev-btn">‹</button>
              <button type="button" class="btn btn-sm" id="cal-today-btn">今天</button>
              <button type="button" class="btn btn-sm" id="cal-next-btn">›</button>
            </div>
          </div>

          <div class="calendar-weekdays">
            ${WEEKDAYS.map((w, idx) => `<div class="weekday-cell ${idx >= 5 ? "is-weekend" : ""}">${w}</div>`).join("")}
          </div>

          <div class="calendar-grid">
            ${cells
              .map((cell) => {
                const entry = state.daysMap[cell.dateStr] || { tasks: [], important_days: [] };
                const holiday = state.holidays[cell.dateStr];
                const lunar = getLunarInfo(cell.dateStr);
                const isWeekend = cell.col >= 5;
                const isOffDay = holiday && holiday.is_off_day;
                const isShiftedWork = holiday && !holiday.is_off_day;

                const classes = ["day-cell"];
                if (!cell.currentMonth) classes.push("other-month");
                if (isWeekend && !isShiftedWork) classes.push("weekend");
                if (isOffDay) classes.push("holiday-off");
                if (isShiftedWork) classes.push("holiday-work");
                if (cell.dateStr === todayStr) classes.push("today");
                if (cell.dateStr === state.selectedDate) classes.push("selected");

                const subLabel = holiday?.name || lunar.shortText;
                const subClass = holiday?.name ? "day-lunar is-holiday-name" : lunar.isFestival ? "day-lunar is-festival" : "day-lunar";

                return `
                  <div class="${classes.join(" ")}" data-date="${cell.dateStr}">
                    <div class="day-cell-top">
                      <span class="day-num">${cell.day}</span>
                      ${isOffDay ? `<span class="day-tag tag-off">休</span>` : ""}
                      ${isShiftedWork ? `<span class="day-tag tag-work">班</span>` : ""}
                    </div>
                    <div class="${subClass}">${escapeHtml(subLabel)}</div>
                    <div class="day-stickers-row">
                      ${entry.important_days
                        .slice(0, 2)
                        .map(
                          (imp) =>
                            `<img src="${escapeHtml(imp.icon_url)}" alt="${escapeHtml(imp.title)}" title="${escapeHtml(imp.title + " · " + imp.display_text)}" class="day-sticker">`
                        )
                        .join("")}
                      ${
                        entry.tasks.length > 0
                          ? `<span class="day-task-dots" title="${entry.tasks.length} 条待办">
                              ${entry.tasks
                                .slice(0, 3)
                                .map((t) => `<i class="t-dot q-${t.quadrant} ${t.status === "done" ? "done" : ""}"></i>`)
                                .join("")}
                              ${entry.tasks.length > 3 ? `<em>+${entry.tasks.length - 3}</em>` : ""}
                            </span>`
                          : ""
                      }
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
