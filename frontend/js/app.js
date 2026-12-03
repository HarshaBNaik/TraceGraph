import { renderNavigation, setActiveNavigation, setupSidebar } from "./navigation.js";
import { renderDashboard } from "./pages/dashboard.js";
import { mountCasesPage, renderCases } from "./pages/cases.js";
import { mountEvidencePage, renderEvidence } from "./pages/evidence.js";
import { renderInvestigation } from "./pages/investigation.js";
import { renderReports } from "./pages/reports.js";
import { renderSettings } from "./pages/settings.js";
import { initializeActiveCaseIndicator } from "./case-state.js";

const pages = {
  dashboard: { title: "Dashboard", render: renderDashboard },
  cases: { title: "Cases", render: renderCases, mount: mountCasesPage },
  evidence: { title: "Evidence", render: renderEvidence, mount: mountEvidencePage },
  investigation: { title: "Investigation", render: renderInvestigation },
  reports: { title: "Reports", render: renderReports },
  settings: { title: "Settings", render: renderSettings },
};

const navigation = document.getElementById("primary-navigation");
const pageContent = document.getElementById("page-content");
const pageTitle = document.getElementById("page-title");
let pageCleanup = null;

renderNavigation(navigation);
setupSidebar();
initializeActiveCaseIndicator();

function renderCurrentPage() {
  pageCleanup?.();
  pageCleanup = null;

  const requestedPage = window.location.hash.slice(1).toLowerCase() || "dashboard";
  const pageId = Object.hasOwn(pages, requestedPage) ? requestedPage : "dashboard";
  const page = pages[pageId];

  pageTitle.textContent = page.title;
  document.title = `${page.title} | TraceGraph`;
  pageContent.innerHTML = page.render();
  setActiveNavigation(pageId);

  if (page.mount) {
    pageCleanup = page.mount(pageContent);
  }
}

window.addEventListener("hashchange", renderCurrentPage);
renderCurrentPage();
