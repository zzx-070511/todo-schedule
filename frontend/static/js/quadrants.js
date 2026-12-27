import {
  QUADRANT_LIST,
  apiRequest,
  closeModal,
  escapeHtml,
  formatReminderRule,
  isTaskOverdue,
  openModal,
  showToast,
} from "./api.js";

function isImportantQuadrant(q) {
  return q === "urgent_important" || q === "not_urgent_important";
}

export function openTaskFormModal({ task = null, presetQuadrant = "urgent_important", presetDate = "", onSaved }) {
  const isEdit = Boolean(task);
  const initialQuadrant = task ? task.quadrant : presetQuadrant;
  const initialDate = task ? task.due_date || "" : presetDate;
  const initialTime = task ? task.due_time || "" : "";
  const initialReminder = task
    ? Boolean(task.reminder_enabled)
    : isImportantQuadrant(initialQuadrant) && Boolean(initialDate);

  const form = document.createElement("form");
  form.className = "form-grid";
  form.innerHTML = `
    <div class="form-row">
      <label for="task-title">事项标题 *</label>
      <input id="task-title" name="title" type="text" required maxlength="200" placeholder="例如：提交课程报告 / 交水电费" value="${escapeHtml(task?.title || "")}">
    </div>
    <div class="form-row">
      <label for="task-notes">详细备忘</label>
      <textarea id="task-notes" name="notes" placeholder="补充说明、待办细节或链接…">${escapeHtml(task?.notes || "")}</textarea>
    </div>
    <div class="form-row">
      <label for="task-quadrant">所属象限</label>
      <select id="task-quadrant" name="quadrant">
        ${QUADRANT_LIST.map(
          (q) => `<option value="${q.key}" ${q.key === initialQuadrant ? "selected" : ""}>${q.label}（${q.hint}）</option>`
        ).join("")}
      </select>
    </div>
    <div class="form-row-inline">
      <div class="form-row">
        <label for="task-due-date">截止日期</label>
        <input id="task-due-date" name="due_date" type="date" value="${escapeHtml(initialDate)}">
      </div>
      <div class="form-row">
        <label for="task-due-time">具体时间点（可选）</label>
        <input id="task-due-time" name="due_time" type="time" value="${escapeHtml(initialTime)}">
      </div>
    </div>
    <div class="form-row">
      <label class="checkbox-label">
        <input id="task-reminder" name="reminder_enabled" type="checkbox" ${initialReminder ? "checked" : ""}>
        到期前未完成时发送提醒（仅日期：前1天；含时间点：前1天 + 前1小时）
      </label>
      <span class="hint">重要象限设置截止日期后会默认勾选，也可以按需关闭或开启。</span>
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

export function createTaskItemElement(task, { onChanged, showQuadrantSelect = true }) {
  const el = document.createElement("div");
  const overdue = isTaskOverdue(task);
  el.className = `task-item ${task.status === "done" ? "done" : ""} ${overdue ? "overdue" : ""}`;

  const dueText = task.due_date ? `${task.due_date}${task.due_time ? " " + task.due_time : ""}` : "无截止日期";
  const reminderText = formatReminderRule(task);

  el.innerHTML = `
    <div class="task-main">
      <input type="checkbox" class="task-check" ${task.status === "done" ? "checked" : ""} title="标记完成/未完成">
      <div class="task-content">
        <div class="task-title">${escapeHtml(task.title)}</div>
        <div class="task-meta">
          <span>${escapeHtml(dueText)}</span>
          ${overdue ? `<span class="badge badge-danger">已逾期</span>` : ""}
          ${task.status === "done" ? `<span class="badge badge-success">已完成</span>` : ""}
          ${reminderText ? `<span class="badge badge-primary">${escapeHtml(reminderText)}</span>` : ""}
        </div>
        ${task.notes ? `<div class="task-notes hidden">${escapeHtml(task.notes)}</div>` : ""}
        <div class="task-actions">
          ${task.notes ? `<button type="button" class="btn btn-sm btn-toggle-notes">查看备忘</button>` : ""}
          <button type="button" class="btn btn-sm btn-edit">编辑</button>
          ${
            showQuadrantSelect
              ? `<select class="btn-sm select-move-quadrant" title="调整象限">
                  ${QUADRANT_LIST.map(
                    (q) => `<option value="${q.key}" ${q.key === task.quadrant ? "selected" : ""}>${q.label}</option>`
                  ).join("")}
                </select>`
              : ""
          }
          <button type="button" class="btn btn-sm btn-danger btn-delete">删除</button>
        </div>
      </div>
    </div>
  `;

  el.querySelector(".task-check").addEventListener("change", async (e) => {
    try {
      await apiRequest(`/api/tasks/${task.id}`, {
        method: "PATCH",
        body: { status: e.target.checked ? "done" : "todo" },
      });
      await onChanged();
    } catch (err) {
      showToast(err.message, "error");
    }
  });

  const notesBtn = el.querySelector(".btn-toggle-notes");
  if (notesBtn) {
    const notesBox = el.querySelector(".task-notes");
    notesBtn.addEventListener("click", () => {
      const isHidden = notesBox.classList.toggle("hidden");
      notesBtn.textContent = isHidden ? "查看备忘" : "收起备忘";
    });
  }

  el.querySelector(".btn-edit").addEventListener("click", () => {
    openTaskFormModal({ task, onSaved: onChanged });
  });

  const moveSelect = el.querySelector(".select-move-quadrant");
  if (moveSelect) {
    moveSelect.addEventListener("change", async (e) => {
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
  }

  el.querySelector(".btn-delete").addEventListener("click", async () => {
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

export function initQuadrantsView(container, { onDataChanged }) {
  const state = {
    q: "",
    status: "all",
  };

  async function render() {
    const params = new URLSearchParams();
    if (state.q.trim()) params.set("q", state.q.trim());
    if (state.status !== "all") params.set("status", state.status);
    const queryStr = params.toString();
    const data = await apiRequest(`/api/tasks${queryStr ? "?" + queryStr : ""}`);
    const tasks = data.tasks || [];

    const grouped = Object.fromEntries(QUADRANT_LIST.map((q) => [q.key, []]));
    for (const task of tasks) {
      if (grouped[task.quadrant]) {
        grouped[task.quadrant].push(task);
      }
    }

    container.innerHTML = `
      <div class="toolbar">
        <div class="toolbar-group">
          <input type="text" id="quadrant-search" placeholder="搜索标题或备忘…" value="${escapeHtml(state.q)}">
          <select id="quadrant-status-filter">
            <option value="all" ${state.status === "all" ? "selected" : ""}>全部状态</option>
            <option value="todo" ${state.status === "todo" ? "selected" : ""}>仅未完成</option>
            <option value="done" ${state.status === "done" ? "selected" : ""}>仅已完成</option>
          </select>
          <button type="button" class="btn" id="quadrant-search-btn">筛选</button>
        </div>
        <div class="toolbar-group">
          <button type="button" class="btn btn-primary" id="quadrant-add-btn">+ 新增待办 / 备忘</button>
        </div>
      </div>
      <div class="quadrant-grid">
        ${QUADRANT_LIST.map(
          (q) => `
            <div class="quadrant-card" data-quadrant="${q.key}">
              <div class="quadrant-header">
                <h3 class="quadrant-title">
                  ${q.label}
                  <span class="badge">${grouped[q.key].length}</span>
                </h3>
                <button type="button" class="btn btn-sm btn-quick-add" data-quadrant="${q.key}">+ 新增</button>
              </div>
              <div class="hint">${q.hint}</div>
              <div class="task-list" data-list="${q.key}"></div>
            </div>
          `
        ).join("")}
      </div>
    `;

    const searchInput = container.querySelector("#quadrant-search");
    const statusSelect = container.querySelector("#quadrant-status-filter");
    const triggerFilter = () => {
      state.q = searchInput.value;
      state.status = statusSelect.value;
      render().catch((err) => showToast(err.message, "error"));
    };

    container.querySelector("#quadrant-search-btn").addEventListener("click", triggerFilter);
    statusSelect.addEventListener("change", triggerFilter);
    searchInput.addEventListener("keydown", (e) => {
      if (e.key === "Enter") {
        e.preventDefault();
        triggerFilter();
      }
    });

    container.querySelector("#quadrant-add-btn").addEventListener("click", () => {
      openTaskFormModal({ presetQuadrant: "urgent_important", onSaved: onDataChanged });
    });

    container.querySelectorAll(".btn-quick-add").forEach((btn) => {
      btn.addEventListener("click", () => {
        openTaskFormModal({ presetQuadrant: btn.dataset.quadrant, onSaved: onDataChanged });
      });
    });

    for (const q of QUADRANT_LIST) {
      const listEl = container.querySelector(`[data-list="${q.key}"]`);
      const qTasks = grouped[q.key];
      if (!qTasks.length) {
        listEl.innerHTML = `<div class="empty-state">暂无事项</div>`;
      } else {
        for (const task of qTasks) {
          listEl.appendChild(createTaskItemElement(task, { onChanged: onDataChanged }));
        }
      }
    }
  }

  return { refresh: render };
}
