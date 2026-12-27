import { closeModal, showToast } from "./api.js";
import { initCalendarView } from "./calendar.js";
import { initImportantDaysView } from "./important_days.js";
import { initQuadrantsView } from "./quadrants.js";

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

controllers.quadrants = initQuadrantsView(views.quadrants, { onDataChanged: refreshAllViews });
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
  btn.addEventListener("click", () => {
    switchTab(btn.dataset.tab);
  });
});

switchTab("quadrants");
