import { apiRequest, closeModal, escapeHtml, formatTodayStr, openModal, showToast } from "./api.js";

let cachedIcons = null;

async function getIconsCatalog() {
  if (cachedIcons) return cachedIcons;
  const data = await apiRequest("/api/important-days/icons");
  cachedIcons = data.icons || [];
  return cachedIcons;
}

function guessIconKey(title, icons) {
  const text = (title || "").trim().toLowerCase();
  for (const item of icons) {
    for (const kw of item.keywords || []) {
      if (text.includes(kw)) return item.key;
    }
  }
  return "star";
}

async function openImportantDayModal({ item = null, onSaved }) {
  const icons = await getIconsCatalog();
  const isEdit = Boolean(item);
  let selectedIcon = item?.icon || "auto";

  const form = document.createElement("form");
  form.className = "form-grid";
  form.innerHTML = `
    <div class="form-row">
      <label for="imp-title">重要日名称 *</label>
      <input id="imp-title" type="text" required maxlength="120" placeholder="例如：恋爱纪念日 / 妈妈生日 / 考研初试" value="${escapeHtml(item?.title || "")}">
    </div>
    <div class="form-row-inline">
      <div class="form-row">
        <label for="imp-date">目标日期 *</label>
        <input id="imp-date" type="date" required value="${escapeHtml(item?.target_date || formatTodayStr())}">
      </div>
      <div class="form-row">
        <label for="imp-mode">计时方式</label>
        <select id="imp-mode">
          <option value="auto" ${(item?.mode || "auto") === "auto" ? "selected" : ""}>自动判断（未来倒计时 / 过去正计时）</option>
          <option value="countdown" ${item?.mode === "countdown" ? "selected" : ""}>倒计时</option>
          <option value="countup" ${item?.mode === "countup" ? "selected" : ""}>正计时</option>
        </select>
      </div>
    </div>
    <div class="form-row">
      <label>匹配日历贴纸图标 <span class="hint" id="imp-icon-preview-hint"></span></label>
      <div class="sticker-picker" id="sticker-picker">
        <button type="button" class="sticker-opt ${selectedIcon === "auto" ? "active" : ""}" data-icon="auto">
          <span>✨</span>
          <small>自动</small>
        </button>
        ${icons
          .map(
            (ic) => `
            <button type="button" class="sticker-opt ${selectedIcon === ic.key ? "active" : ""}" data-icon="${ic.key}" title="${escapeHtml(ic.label)}">
              <img src="${escapeHtml(ic.url)}" alt="${escapeHtml(ic.label)}">
              <small>${escapeHtml(ic.label.slice(0, 2))}</small>
            </button>
          `
          )
          .join("")}
      </div>
    </div>
    <div class="form-row">
      <label class="checkbox-label">
        <input id="imp-repeat" type="checkbox" ${item?.repeat_yearly ? "checked" : ""}>
        每年重复（生日、周年纪念日等）
      </label>
    </div>
    <div class="form-row">
      <label for="imp-notes">备注</label>
      <textarea id="imp-notes" placeholder="记录这个日子的意义…">${escapeHtml(item?.notes || "")}</textarea>
    </div>
    <div class="form-actions">
      <button type="button" class="btn" id="imp-cancel-btn">取消</button>
      <button type="submit" class="btn btn-primary">${isEdit ? "保存修改" : "添加重要日"}</button>
    </div>
  `;

  const titleInput = form.querySelector("#imp-title");
  const hintEl = form.querySelector("#imp-icon-preview-hint");
  function syncPreviewHint() {
    if (selectedIcon === "auto") {
      const guessed = guessIconKey(titleInput.value, icons);
      const found = icons.find((i) => i.key === guessed);
      hintEl.textContent = found ? `（将自动匹配：${found.label}）` : "";
    } else {
      const found = icons.find((i) => i.key === selectedIcon);
      hintEl.textContent = found ? `（已选：${found.label}）` : "";
    }
  }
  syncPreviewHint();
  titleInput.addEventListener("input", syncPreviewHint);

  form.querySelectorAll(".sticker-opt").forEach((btn) => {
    btn.addEventListener("click", () => {
      selectedIcon = btn.dataset.icon;
      form.querySelectorAll(".sticker-opt.active").forEach((b) => b.classList.remove("active"));
      btn.classList.add("active");
      syncPreviewHint();
    });
  });

  form.querySelector("#imp-cancel-btn").addEventListener("click", closeModal);
  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    const payload = {
      title: titleInput.value.trim(),
      target_date: form.querySelector("#imp-date").value,
      mode: form.querySelector("#imp-mode").value,
      icon: selectedIcon,
      repeat_yearly: form.querySelector("#imp-repeat").checked,
      notes: form.querySelector("#imp-notes").value.trim(),
    };
    try {
      if (isEdit) {
        await apiRequest(`/api/important-days/${item.id}`, { method: "PATCH", body: payload });
        showToast("已更新重要日", "success");
      } else {
        await apiRequest("/api/important-days", { method: "POST", body: payload });
        showToast("已添加重要日", "success");
      }
      closeModal();
      if (onSaved) await onSaved();
    } catch (err) {
      showToast(err.message, "error");
    }
  });

  openModal(isEdit ? "编辑重要日" : "新增重要日", form);
}

export function initImportantDaysView(container, { onDataChanged }) {
  const state = { filter: "all" };

  async function render() {
    const data = await apiRequest("/api/important-days");
    const items = data.important_days || [];
    const filtered = items.filter((item) => {
      if (state.filter === "all") return true;
      return item.effective_mode === state.filter;
    });

    container.innerHTML = `
      <div class="compact-toolbar">
        <div class="toolbar-group">
          <button type="button" class="btn btn-sm ${state.filter === "all" ? "btn-primary" : ""}" data-filter="all">全部（${items.length}）</button>
          <button type="button" class="btn btn-sm ${state.filter === "countdown" ? "btn-primary" : ""}" data-filter="countdown">倒计时</button>
          <button type="button" class="btn btn-sm ${state.filter === "countup" ? "btn-primary" : ""}" data-filter="countup">正计时</button>
        </div>
        <button type="button" class="btn btn-primary btn-sm" id="imp-add-btn">+ 新增重要日</button>
      </div>
      <div class="important-day-grid" id="imp-grid"></div>
    `;

    container.querySelectorAll("[data-filter]").forEach((btn) => {
      btn.addEventListener("click", () => {
        state.filter = btn.dataset.filter;
        render().catch((err) => showToast(err.message, "error"));
      });
    });

    container.querySelector("#imp-add-btn").addEventListener("click", () => {
      openImportantDayModal({ onSaved: onDataChanged });
    });

    const grid = container.querySelector("#imp-grid");
    if (!filtered.length) {
      grid.innerHTML = `<div class="empty-state" style="grid-column:1/-1;padding:42px;">还没有重要日记录，添加一个生日或纪念日试试，日历里会自动出现可爱贴纸哦～</div>`;
      return;
    }

    for (const item of filtered) {
      const card = document.createElement("div");
      const modeClass = item.days_diff === 0 ? "today" : item.effective_mode;
      card.className = `important-day-card ${modeClass}`;
      card.innerHTML = `
        <div class="imp-card-head">
          <img src="${escapeHtml(item.icon_url)}" alt="" class="imp-card-sticker">
          <div style="flex:1;min-width:0;">
            <div class="imp-card-title">${escapeHtml(item.title)}</div>
            <div class="hint">
              ${escapeHtml(item.target_date)}
              ${item.effective_target_date !== item.target_date ? `（下次 ${escapeHtml(item.effective_target_date)}）` : ""}
            </div>
          </div>
          <span class="badge-soft">${item.effective_mode === "countup" ? "正计时" : "倒计时"}${item.repeat_yearly ? " · 每年" : ""}</span>
        </div>
        <div class="important-day-metric">${escapeHtml(item.display_text)}</div>
        ${item.notes ? `<div class="task-notes">${escapeHtml(item.notes)}</div>` : ""}
        <div class="task-actions">
          <button type="button" class="btn btn-sm btn-edit">编辑</button>
          <button type="button" class="btn btn-sm btn-danger btn-delete">删除</button>
        </div>
      `;

      card.querySelector(".btn-edit").addEventListener("click", () => {
        openImportantDayModal({ item, onSaved: onDataChanged });
      });

      card.querySelector(".btn-delete").addEventListener("click", async () => {
        if (!window.confirm(`确定删除重要日「${item.title}」吗？`)) return;
        try {
          await apiRequest(`/api/important-days/${item.id}`, { method: "DELETE" });
          showToast("已删除重要日", "success");
          await onDataChanged();
        } catch (err) {
          showToast(err.message, "error");
        }
      });

      grid.appendChild(card);
    }
  }

  return { refresh: render };
}
