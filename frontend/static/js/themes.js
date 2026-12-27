// 6 套主题切换、半透明水彩背景叠加与透明度滑块管理模块

import { apiRequest, escapeHtml, showToast } from "./api.js";

const QUADRANT_CSS_VARS = {
  urgent_important: "--q1-art",
  not_urgent_important: "--q2-art",
  urgent_not_important: "--q3-art",
  not_urgent_not_important: "--q4-art",
};

export function createThemeManager({ onAppearanceChanged }) {
  const state = {
    themes: [],
    customUrls: {},
    activeTheme: "puppy",
    bgOpacity: 32,
    showTodayBar: true,
    saveTimer: null,
  };

  function getActiveThemeMeta() {
    return state.themes.find((t) => t.id === state.activeTheme) || state.themes[0] || null;
  }

  function applyToDom() {
    const root = document.documentElement;
    root.setAttribute("data-theme", state.activeTheme);
    root.style.setProperty("--bg-art-opacity", String(state.bgOpacity / 100));

    const meta = getActiveThemeMeta();
    const useArt = state.activeTheme !== "minimal" && state.activeTheme !== "starry";
    for (const [quadrant, cssVar] of Object.entries(QUADRANT_CSS_VARS)) {
      const customUrl = state.customUrls[quadrant];
      const themeUrl = meta?.art_urls?.[quadrant];
      const chosen = customUrl || (useArt ? themeUrl : "");
      if (chosen) {
        root.style.setProperty(cssVar, `url("${chosen}")`);
      } else {
        root.style.setProperty(cssVar, "none");
      }
    }

    const nameEl = document.getElementById("header-theme-name");
    const dotsEl = document.getElementById("header-theme-dots");
    if (nameEl && meta) nameEl.textContent = meta.name;
    if (dotsEl && meta) {
      dotsEl.innerHTML = (meta.swatches || [])
        .slice(0, 3)
        .map((c) => `<span class="swatch-dot" style="background:${escapeHtml(c)}"></span>`)
        .join("");
    }
  }

  function scheduleSave(patch) {
    if (state.saveTimer) clearTimeout(state.saveTimer);
    state.saveTimer = setTimeout(async () => {
      try {
        await apiRequest("/api/settings", { method: "PUT", body: patch });
      } catch (err) {
        showToast(`保存外观设置失败：${err.message}`, "error");
      }
    }, 220);
  }

  async function setTheme(themeId, { persist = true } = {}) {
    state.activeTheme = themeId;
    applyToDom();
    renderPopover();
    if (persist) {
      try {
        await apiRequest("/api/settings", { method: "PUT", body: { theme: themeId } });
      } catch (err) {
        showToast(err.message, "error");
      }
    }
    if (onAppearanceChanged) onAppearanceChanged(getSnapshot());
  }

  function setOpacity(val, { persist = true } = {}) {
    state.bgOpacity = Math.max(0, Math.min(60, Number(val) || 0));
    applyToDom();
    const label = document.getElementById("theme-popover-opacity-val");
    if (label) label.textContent = `${state.bgOpacity}%`;
    if (persist) scheduleSave({ bg_opacity: state.bgOpacity });
  }

  async function setShowTodayBar(val) {
    state.showTodayBar = Boolean(val);
    await apiRequest("/api/settings", { method: "PUT", body: { show_today_bar: state.showTodayBar } });
    if (onAppearanceChanged) onAppearanceChanged(getSnapshot());
  }

  function getSnapshot() {
    return {
      themes: state.themes,
      customUrls: state.customUrls,
      activeTheme: state.activeTheme,
      bgOpacity: state.bgOpacity,
      showTodayBar: state.showTodayBar,
    };
  }

  function renderPopover() {
    const popover = document.getElementById("theme-popover");
    if (!popover) return;
    popover.innerHTML = `
      <div class="popover-header">
        <strong>选择主题风格</strong>
        <span class="hint">${state.themes.length} 套</span>
      </div>
      <div class="theme-grid">
        ${state.themes
          .map(
            (t) => `
            <button type="button" class="theme-card-btn ${t.id === state.activeTheme ? "active" : ""}" data-theme-id="${escapeHtml(t.id)}">
              <div class="theme-card-swatches">
                ${(t.swatches || []).map((c) => `<span style="background:${escapeHtml(c)}"></span>`).join("")}
              </div>
              <div class="theme-card-name">${escapeHtml(t.name)}</div>
              <div class="theme-card-tag">${escapeHtml(t.tagline)}</div>
              ${t.is_placeholder ? `<span class="badge-mini">占位矢量·可换图</span>` : ""}
            </button>
          `
          )
          .join("")}
      </div>
      <div class="theme-opacity-row">
        <div style="display:flex;justify-content:space-between;font-size:12px;">
          <span>背景插画透明度</span>
          <strong id="theme-popover-opacity-val">${state.bgOpacity}%</strong>
        </div>
        <input type="range" id="theme-popover-opacity" min="0" max="60" value="${state.bgOpacity}">
      </div>
    `;

    popover.querySelectorAll("[data-theme-id]").forEach((btn) => {
      btn.addEventListener("click", () => {
        setTheme(btn.dataset.themeId);
      });
    });
    const slider = popover.querySelector("#theme-popover-opacity");
    if (slider) {
      slider.addEventListener("input", (e) => setOpacity(e.target.value));
    }
  }

  async function refresh() {
    const [themesResp, settingsResp] = await Promise.all([
      apiRequest("/api/themes"),
      apiRequest("/api/settings"),
    ]);
    state.themes = themesResp.themes || [];
    state.customUrls = themesResp.custom_urls || {};
    const s = settingsResp.settings || {};
    state.activeTheme = s.theme || "puppy";
    state.bgOpacity = typeof s.bg_opacity === "number" ? s.bg_opacity : 32;
    state.showTodayBar = s.show_today_bar !== false;
    applyToDom();
    renderPopover();
    return getSnapshot();
  }

  async function reloadThemesOnly() {
    const themesResp = await apiRequest("/api/themes");
    state.themes = themesResp.themes || [];
    state.customUrls = themesResp.custom_urls || {};
    applyToDom();
    renderPopover();
  }

  return {
    refresh,
    reloadThemesOnly,
    setTheme,
    setOpacity,
    setShowTodayBar,
    getSnapshot,
    renderPopover,
  };
}
