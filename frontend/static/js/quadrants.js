import {
  QUADRANT_LIST,
  REPEAT_LABELS,
  apiRequest,
  closeModal,
  escapeHtml,
  formatReminderRule,
  formatTodayStr,
  getUrgencyBadge,
  isTaskOverdue,
  openModal,
  showToast,
} from "./api.js";
import { getLunarInfo } from "./lunar.js";

function isImportantQuadrant(q) {
  return q === "urgent_important" || q === "not_urgent_important";
}

function urgencySortWeight(task) {
  const badge = getUrgencyBadge(task);
  if (!badge) return 5;
  const map = { overdue: 0, critical: 1, today: 2, soon: 3, normal: 4, done: 6 };
  return map[badge.level] ?? 5;
}

function sortTasksForDisplay(tasks) {
  return [...tasks].sort((a, b) => {
    if (a.status !== b.status) return a.status === "todo" ? -1 : 1;
    const wa = urgencySortWeight(a);
    const wb = urgencySortWeight(b);
    if (wa !== wb) return wa - wb;
    const da = a.due_date ? `${a.due_date} ${a.due_time || "99:99"}` : "9999-99-99 99:99";
    const db = b.due_date ? `${b.due_date} ${b.due_time || "99:99"}` : "9999-99-99 99:99";
    if (da !== db) return da.localeCompare(db);
    return b.id - a.id;
  });
}

export function openTaskFormModal({ task = null, presetQuadrant = "urgent_important", presetDate = "", onSaved }) {
  const isEdit = Boolean(task);
  const initialQuadrant = task ? task.quadrant : presetQuadrant;
  const initialDate = task ? task.due_date || "" : presetDate;
  const initialTime = task ? task.due_time || "" : "";
  const initialRepeat = task ? task.repeat_rule || "none" : "none";
  const initialReminder = task
    ? Boolean(task.reminder_enabled)
    : isImportantQuadrant(initialQuadrant) && Boolean(initialDate);

  const form = document.createElement("form");
  form.className = "form-grid";
  form.innerHTML = `
    <div class="form-row">
      <label for="task-title">事项标题 *</label>
      <input id="task-title" type="text" required maxlength="200" placeholder="例如：完成季度方案 / 交水电费" value="${escapeHtml(task?.title || "")}">
    </div>
    <div class="form-row">
      <label for="task-notes">详细备忘</label>
      <textarea id="task-notes" placeholder="补充细节、链接或灵感备注…">${escapeHtml(task?.notes || "")}</textarea>
    </div>
    <div class="form-row-inline">
      <div class="form-row">
        <label for="task-quadrant">所属象限</label>
        <select id="task-quadrant">
          ${QUADRANT_LIST.map(
            (q) => `<option value="${q.key}" ${q.key === initialQuadrant ? "selected" : ""}>${q.label}</option>`
          ).join("")}
        </select>
      </div>
      <div class="form-row">
        <label for="task-repeat">循环重复</label>
        <select id="task-repeat">
          <option value="none" ${initialRepeat === "none" ? "selected" : ""}>不重复（一次性）</option>
          <option value="daily" ${initialRepeat === "daily" ? "selected" : ""}>每天重复</option>
          <option value="weekly" ${initialRepeat === "weekly" ? "selected" : ""}>每周重复</option>
          <option value="monthly" ${initialRepeat === "monthly" ? "selected" : ""}>每月重复</option>
        </select>
      </div>
    </div>
    <div class="form-row-inline">
      <div class="form-row">
        <label for="task-due-date">截止日期</label>
        <input id="task-due-date" type="date" value="${escapeHtml(initialDate)}">
      </div>
      <div class="form-row">
        <label for="task-due-time">具体时间点（可选）</label>
        <input id="task-due-time" type="time" value="${escapeHtml(initialTime)}">
      </div>
    </div>
    <div class="form-row">
      <label class="checkbox-label">
        <input id="task-reminder" type="checkbox" ${initialReminder ? "checked" : ""}>
        到期前未完成时提醒我（仅日期：前1天；含时间点：前1天 + 前1小时）
      </label>
    </div>
    <div class="form-actions">
      <button type="button" class="btn" id="task-cancel-btn">取消</button>
      <button type="submit" class="btn btn-primary">${isEdit ? "保存修改" : "添加事项"}</button>
    </div>
  `;

  const quadrantInput = form.querySelector("#task-quadrant");
  const dateInput = form.querySelector("#task-due-date");
  const timeInput = form.querySelector("#task-due-time");
  const reminderInput = form.querySelector("#task-reminder");

  if (!isEdit) {
    const syncDefaultReminder = () => {
      if (isImportantQuadrant(quadrantInput.value) && dateInput.value) {
        reminderInput.checked = true;
      } else if (!dateInput.value) {
        reminderInput.checked = false;
      }
    };
    quadrantInput.addEventListener("change", syncDefaultReminder);
    dateInput.addEventListener("change", syncDefaultReminder);
  }

  form.querySelector("#task-cancel-btn").addEventListener("click", closeModal);
  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    const payload = {
      title: form.querySelector("#task-title").value.trim(),
      notes: form.querySelector("#task-notes").value.trim(),
      quadrant: quadrantInput.value,
      repeat_rule: form.querySelector("#task-repeat").value,
      due_date: dateInput.value || null,
      due_time: timeInput.value || null,
      reminder_enabled: reminderInput.checked,
    };
    if (payload.due_time && !payload.due_date) {
      showToast("设置具体时间点前请先选择截止日期", "error");
      return;
    }
    try {
      if (isEdit) {
        await apiRequest(`/api/tasks/${task.id}`, { method: "PATCH", body: payload });
        showToast("已更新待办事项", "success");
      } else {
        await apiRequest("/api/tasks", { method: "POST", body: payload });
        showToast("已添加待办事项", "success");
      }
      closeModal();
      if (onSaved) await onSaved();
    } catch (err) {
      showToast(err.message, "error");
    }
  });

  openModal(isEdit ? "编辑待办 / 备忘" : "新增待办 / 备忘", form);
}

export function createTaskItemElement(task, { onChanged, compact = true, draggable = false }) {
  const el = document.createElement("div");
  const overdue = isTaskOverdue(task);
  const badge = getUrgencyBadge(task);
  const repeatText = REPEAT_LABELS[task.repeat_rule] || "";
  const reminderText = formatReminderRule(task);

  el.className = [
    "task-card",
    task.status === "done" ? "done" : "",
    overdue ? "overdue" : "",
    badge?.level === "critical" ? "critical" : "",
  ]
    .filter(Boolean)
    .join(" ");
  el.dataset.taskId = String(task.id);

  if (draggable) {
    el.draggable = true;
    el.addEventListener("dragstart", (e) => {
      e.dataTransfer.setData("text/plain", String(task.id));
      e.dataTransfer.effectAllowed = "move";
      el.classList.add("dragging");
    });
    el.addEventListener("dragend", () => {
      el.classList.remove("dragging");
      document.querySelectorAll(".quadrant-card.drag-over").forEach((c) => c.classList.remove("drag-over"));
    });
  }

  el.innerHTML = `
    <div class="task-row">
      ${draggable ? `<span class="drag-handle" title="拖拽可移动象限" aria-hidden="true">⋮⋮</span>` : ""}
      <label class="custom-check-wrap" title="标记完成/未完成">
        <input type="checkbox" class="task-check" ${task.status === "done" ? "checked" : ""}>
        <span class="custom-check"></span>
      </label>
      <div class="task-title-area" role="button" tabindex="0" title="点击展开详情">
        <span class="task-title">${escapeHtml(task.title)}</span>
        ${repeatText ? `<span class="mini-repeat" title="循环任务">↻${repeatText}</span>` : ""}
      </div>
      <div class="task-right-meta">
        ${badge ? `<span class="due-pill level-${badge.level}">${escapeHtml(badge.text)}</span>` : ""}
        ${task.status === "done" ? `<span class="seal-stamp" aria-label="已毕">已毕</span>` : ""}
      </div>
    </div>
    <div class="task-drawer ${compact ? "hidden" : ""}">
      ${task.notes ? `<div class="task-notes">${escapeHtml(task.notes)}</div>` : ""}
      <div class="task-drawer-meta">
        ${reminderText ? `<span class="badge-soft">提醒：${escapeHtml(reminderText)}</span>` : ""}
        ${task.due_date ? `<span class="badge-soft">截止：${escapeHtml(task.due_date + (task.due_time ? " " + task.due_time : ""))}</span>` : ""}
      </div>
      <div class="task-actions">
        <button type="button" class="btn btn-sm btn-edit">编辑</button>
        <select class="btn-sm select-move-quadrant" title="调整象限">
          ${QUADRANT_LIST.map(
            (q) => `<option value="${q.key}" ${q.key === task.quadrant ? "selected" : ""}>${q.label}</option>`
          ).join("")}
        </select>
        <button type="button" class="btn btn-sm btn-danger btn-delete">删除</button>
      </div>
    </div>
  `;

  const drawer = el.querySelector(".task-drawer");
  const titleArea = el.querySelector(".task-title-area");
  const toggleDrawer = () => {
    drawer.classList.toggle("hidden");
  };
  titleArea.addEventListener("click", toggleDrawer);
  titleArea.addEventListener("keydown", (e) => {
    if (e.key === "Enter" || e.key === " ") {
      e.preventDefault();
      toggleDrawer();
    }
  });

  el.querySelector(".task-check").addEventListener("change", async (e) => {
    const newStatus = e.target.checked ? "done" : "todo";
    if (newStatus === "done") {
      el.classList.add("just-done");
    }
    try {
      const res = await apiRequest(`/api/tasks/${task.id}`, {
        method: "PATCH",
        body: { status: newStatus },
      });
      if (res.next_task) {
        showToast(`已完成！已自动生成下一期「${res.next_task.title}」（${res.next_task.due_date}）`, "success");
      }
      setTimeout(() => {
        onChanged();
      }, newStatus === "done" ? 260 : 0);
    } catch (err) {
      showToast(err.message, "error");
    }
  });

  el.querySelector(".btn-edit").addEventListener("click", (e) => {
    e.stopPropagation();
    openTaskFormModal({ task, onSaved: onChanged });
  });

  el.querySelector(".select-move-quadrant").addEventListener("change", async (e) => {
    try {
      await apiRequest(`/api/tasks/${task.id}`, {
        method: "PATCH",
        body: { quadrant: e.target.value },
      });
      showToast("已移动到新象限", "success");
      await onChanged();
    } catch (err) {
      showToast(err.message, "error");
    }
  });

  el.querySelector(".btn-delete").addEventListener("click", async (e) => {
    e.stopPropagation();
    if (!window.confirm(`确定删除「${task.title}」吗？`)) return;
    try {
      await apiRequest(`/api/tasks/${task.id}`, { method: "DELETE" });
      showToast("已删除事项", "success");
      await onChanged();
    } catch (err) {
      showToast(err.message, "error");
    }
  });

  return el;
}

export function initQuadrantsView(container, { onDataChanged, getAppearance }) {
  const state = {
    q: "",
    focusedQuadrant: null,
    expandedDone: {},
    todayBarDismissed: false,
  };

  function getUrgencyTagline(q1Todo, q1Urgent) {
    if (q1Todo === 0) return "已清零！松一口气 ✨";
    if (q1Urgent > 0) return "警报拉响，先攻克第一条！";
    return "优先拿下这几件事";
  }

  async function render() {
    const params = new URLSearchParams();
    if (state.q.trim()) params.set("q", state.q.trim());
    const [taskData, impData] = await Promise.all([
      apiRequest(`/api/tasks${params.toString() ? "?" + params.toString() : ""}`),
      apiRequest("/api/important-days"),
    ]);

    const tasks = taskData.tasks || [];
    const impDays = impData.important_days || [];
    const todayStr = formatTodayStr();
    const lunar = getLunarInfo(todayStr);

    const grouped = Object.fromEntries(QUADRANT_LIST.map((q) => [q.key, { todo: [], done: [] }]));
    let todayDueCount = 0;
    for (const task of tasks) {
      const bucket = grouped[task.quadrant];
      if (!bucket) continue;
      if (task.status === "done") {
        bucket.done.push(task);
      } else {
        bucket.todo.push(task);
        if (task.due_date === todayStr) todayDueCount += 1;
      }
    }
    for (const q of QUADRANT_LIST) {
      grouped[q.key].todo = sortTasksForDisplay(grouped[q.key].todo);
      grouped[q.key].done = sortTasksForDisplay(grouped[q.key].done);
    }

    const q1TodoList = grouped.urgent_important.todo;
    const q1UrgentCount = q1TodoList.filter((t) => {
      const b = getUrgencyBadge(t);
      return b && (b.level === "overdue" || b.level === "critical" || b.level === "today");
    }).length;

    const nextImp = impDays.find((d) => d.days_diff >= 0) || impDays[0] || null;
    const showTodayBar = (getAppearance?.().showTodayBar !== false) && !state.todayBarDismissed;

    const matrixClasses = ["matrix-shell"];
    if (state.focusedQuadrant) matrixClasses.push("is-focused");

    container.innerHTML = `
      ${
        showTodayBar
          ? `
        <div class="today-bar">
          <div class="today-bar-main">
            <span class="today-date-chip">${escapeHtml(todayStr)} · ${escapeHtml(lunar.fullText)}</span>
            <span class="today-stat">今日待攻坚 <strong>${q1TodoList.length}</strong> 项${todayDueCount ? `（今日截止 <strong>${todayDueCount}</strong>）` : ""}</span>
            ${
              nextImp
                ? `<span class="today-next-imp">
                    <img src="${escapeHtml(nextImp.icon_url)}" alt="" class="inline-sticker">
                    ${escapeHtml(nextImp.title)} · <strong>${escapeHtml(nextImp.short_label)}</strong>
                  </span>`
                : ""
            }
          </div>
          <div class="today-bar-actions">
            <input type="text" id="quadrant-search" class="search-pill" placeholder="搜索待办或备忘…" value="${escapeHtml(state.q)}">
            <button type="button" class="btn btn-primary btn-sm" id="quadrant-add-btn">+ 新建</button>
            <button type="button" class="btn-icon-sm" id="today-bar-close" title="暂时收起">×</button>
          </div>
        </div>
      `
          : `
        <div class="compact-toolbar">
          <input type="text" id="quadrant-search" class="search-pill" placeholder="搜索待办或备忘…" value="${escapeHtml(state.q)}">
          <div class="toolbar-group">
            <button type="button" class="btn btn-sm" id="today-bar-restore">显示今日一览</button>
            <button type="button" class="btn btn-primary btn-sm" id="quadrant-add-btn">+ 新建</button>
          </div>
        </div>
      `
      }

      <div class="${matrixClasses.join(" ")}">
        <div class="axis-top" aria-hidden="true">
          <div class="axis-hseg axis-urgent">
            <span class="axis-harrow-left"></span>
            <span class="axis-hlabel">紧 急</span>
            <span class="axis-hstem"></span>
          </div>
          <span class="axis-diamond">◆</span>
          <div class="axis-hseg axis-not-urgent">
            <span class="axis-hstem"></span>
            <span class="axis-hlabel">不 紧 急</span>
            <span class="axis-harrow-right"></span>
          </div>
        </div>
        <div class="axis-left" aria-hidden="true">
          <div class="axis-vseg axis-important">
            <span class="axis-varrow-up"></span>
            <span class="axis-vlabel">重<br>要</span>
            <span class="axis-vstem"></span>
          </div>
          <span class="axis-diamond">◆</span>
          <div class="axis-vseg axis-not-important">
            <span class="axis-vstem"></span>
            <span class="axis-vlabel">不<br>重<br>要</span>
            <span class="axis-varrow-down"></span>
          </div>
        </div>

        <div class="quadrant-grid">
          ${QUADRANT_LIST.map((q) => {
            const qTodo = grouped[q.key].todo;
            const qDone = grouped[q.key].done;
            const isQ1 = q.key === "urgent_important";
            const isFocused = state.focusedQuadrant === q.key;
            const hiddenByFocus = state.focusedQuadrant && !isFocused;
            const hasAlert = isQ1 && qUrgentAlert(qTodo);
            const showDone = Boolean(state.expandedDone[q.key]);

            return `
              <section class="quadrant-card ${isQ1 ? "is-q1" : ""} ${hasAlert ? "has-alert" : ""} ${isFocused ? "focused" : ""} ${hiddenByFocus ? "hidden" : ""}" data-quadrant="${q.key}">
                <div class="quadrant-bg-layer" aria-hidden="true"></div>
                <div class="quadrant-inner">
                  <header class="quadrant-header">
                    <div class="quadrant-title-group">
                      <span class="quadrant-pill">${q.label}</span>
                      ${hasAlert ? `<span class="alert-pulse-dot" title="存在紧急或逾期事项"></span>` : ""}
                      <span class="quadrant-count">${qTodo.length}</span>
                      ${
                        isQ1
                          ? `<span class="quadrant-tagline ${q1TodoList.length === 0 ? "is-clear" : ""}">${escapeHtml(getUrgencyTagline(q1TodoList.length, q1UrgentCount))}</span>`
                          : `<span class="quadrant-tagline">${escapeHtml(q.short)}</span>`
                      }
                    </div>
                    <div class="quadrant-header-actions">
                      <button type="button" class="btn-chip btn-focus-toggle" data-quadrant="${q.key}" title="${isFocused ? "返回四象限总览" : "放大聚焦此象限"}">
                        ${isFocused ? "⤡ 返回" : "⤢ 展开"}
                      </button>
                      <button type="button" class="btn-chip btn-quick-modal" data-quadrant="${q.key}" title="详细新增">+</button>
                    </div>
                  </header>

                  <form class="quick-add-form" data-quadrant="${q.key}">
                    <input type="text" class="quick-add-input" placeholder="记一件事到「${q.label}」，按 Enter 立刻添加…" maxlength="200">
                  </form>

                  <div class="task-scroll-area">
                    <div class="task-list" data-list="${q.key}"></div>
                    ${
                      qDone.length
                        ? `
                      <div class="done-fold">
                        <button type="button" class="done-fold-toggle" data-quadrant="${q.key}">
                          ${showDone ? "▾" : "▸"} 已完成（${qDone.length}）
                        </button>
                        <div class="done-fold-list ${showDone ? "" : "hidden"}" data-done-list="${q.key}"></div>
                      </div>
                    `
                        : ""
                    }
                  </div>
                </div>
              </section>
            `;
          }).join("")}
        </div>
      </div>
    `;

    function qUrgentAlert(todoList) {
      return todoList.some((t) => {
        const b = getUrgencyBadge(t);
        return b && (b.level === "overdue" || b.level === "critical" || b.level === "today");
      });
    }

    const searchInput = container.querySelector("#quadrant-search");
    if (searchInput) {
      searchInput.addEventListener("keydown", (e) => {
        if (e.key === "Enter") {
          e.preventDefault();
          state.q = searchInput.value;
          render().catch((err) => showToast(err.message, "error"));
        }
      });
    }

    container.querySelector("#quadrant-add-btn")?.addEventListener("click", () => {
      openTaskFormModal({ presetQuadrant: state.focusedQuadrant || "urgent_important", onSaved: onDataChanged });
    });

    container.querySelector("#today-bar-close")?.addEventListener("click", () => {
      state.todayBarDismissed = true;
      render();
    });

    container.querySelector("#today-bar-restore")?.addEventListener("click", () => {
      state.todayBarDismissed = false;
      render();
    });

    container.querySelectorAll(".btn-focus-toggle").forEach((btn) => {
      btn.addEventListener("click", () => {
        const q = btn.dataset.quadrant;
        state.focusedQuadrant = state.focusedQuadrant === q ? null : q;
        render();
      });
    });

    container.querySelectorAll(".btn-quick-modal").forEach((btn) => {
      btn.addEventListener("click", () => {
        openTaskFormModal({ presetQuadrant: btn.dataset.quadrant, onSaved: onDataChanged });
      });
    });

    container.querySelectorAll(".quick-add-form").forEach((form) => {
      form.addEventListener("submit", async (e) => {
        e.preventDefault();
        const input = form.querySelector(".quick-add-input");
        const title = input.value.trim();
        if (!title) return;
        const quadrant = form.dataset.quadrant;
        try {
          await apiRequest("/api/tasks", {
            method: "POST",
            body: { title, quadrant },
          });
          input.value = "";
          showToast("已快速添加", "success");
          await onDataChanged();
        } catch (err) {
          showToast(err.message, "error");
        }
      });
    });

    container.querySelectorAll(".done-fold-toggle").forEach((btn) => {
      btn.addEventListener("click", () => {
        const q = btn.dataset.quadrant;
        state.expandedDone[q] = !state.expandedDone[q];
        render();
      });
    });

    // 绑定拖拽换象限
    container.querySelectorAll(".quadrant-card").forEach((card) => {
      const targetQuadrant = card.dataset.quadrant;
      card.addEventListener("dragover", (e) => {
        e.preventDefault();
        e.dataTransfer.dropEffect = "move";
        card.classList.add("drag-over");
      });
      card.addEventListener("dragleave", (e) => {
        if (!card.contains(e.relatedTarget)) {
          card.classList.remove("drag-over");
        }
      });
      card.addEventListener("drop", async (e) => {
        e.preventDefault();
        card.classList.remove("drag-over");
        const taskId = Number(e.dataTransfer.getData("text/plain"));
        if (!taskId) return;
        const task = tasks.find((t) => t.id === taskId);
        if (!task || task.quadrant === targetQuadrant) return;
        try {
          await apiRequest(`/api/tasks/${taskId}`, {
            method: "PATCH",
            body: { quadrant: targetQuadrant },
          });
          showToast("已拖拽移动到新象限", "success");
          await onDataChanged();
        } catch (err) {
          showToast(err.message, "error");
        }
      });
    });

    for (const q of QUADRANT_LIST) {
      const listEl = container.querySelector(`[data-list="${q.key}"]`);
      const qTodo = grouped[q.key].todo;
      if (listEl) {
        if (!qTodo.length) {
          listEl.innerHTML = `<div class="empty-state">${q.key === "urgent_important" ? "暂无需救火事项 ✨" : "暂无待办，在上方输入回车即可记事"}</div>`;
        } else {
          for (const task of qTodo) {
            listEl.appendChild(createTaskItemElement(task, { onChanged: onDataChanged, compact: true, draggable: true }));
          }
        }
      }

      const doneListEl = container.querySelector(`[data-done-list="${q.key}"]`);
      if (doneListEl) {
        for (const task of grouped[q.key].done) {
          doneListEl.appendChild(createTaskItemElement(task, { onChanged: onDataChanged, compact: true, draggable: false }));
        }
      }
    }
  }

  return { refresh: render };
}
