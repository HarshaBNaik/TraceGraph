const navigationItems = [
  {
    id: "ask",
    label: "Ask",
    icon: '<rect x="3" y="3" width="7" height="7" rx="1.5"/><rect x="14" y="3" width="7" height="7" rx="1.5"/><rect x="3" y="14" width="7" height="7" rx="1.5"/><rect x="14" y="14" width="7" height="7" rx="1.5"/>',
  },
  {
    id: "manage",
    label: "Manage",
    icon: '<path d="M3 8.5h18v10a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/><path d="M8 8.5V6a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2.5"/><path d="M3 13h18"/>',
  },
];

export function renderNavigation(container) {
  container.innerHTML = `
    <ul>
      ${navigationItems.map(({ id, label, icon }) => `
        <li>
          <a class="nav-link" href="#${id}" data-page="${id}">
            <svg class="nav-icon" viewBox="0 0 24 24" aria-hidden="true">${icon}</svg>
            <span>${label}</span>
          </a>
        </li>
      `).join("")}
    </ul>
  `;
}

export function renderManageTabs(activeTab) {
  return `
    <nav class="manage-tabs" aria-label="Manage">
      <a href="#cases"${activeTab === "cases" ? ' aria-current="page"' : ""}>Cases</a>
      <a href="#evidence"${activeTab === "evidence" ? ' aria-current="page"' : ""}>Files in this case</a>
      <a class="manage-report-link" href="#reports">Case Alpha report (advanced)</a>
    </nav>
  `;
}

export function setActiveNavigation(pageId) {
  document.querySelectorAll(".nav-link").forEach((link) => {
    if (link.dataset.page === pageId) {
      link.setAttribute("aria-current", "page");
    } else {
      link.removeAttribute("aria-current");
    }
  });
}

export function setupSidebar() {
  const sidebar = document.getElementById("sidebar");
  const menuToggle = document.getElementById("menu-toggle");
  const closeButton = document.getElementById("sidebar-dismiss");

  function setOpen(isOpen) {
    sidebar.classList.toggle("is-open", isOpen);
    menuToggle.setAttribute("aria-expanded", String(isOpen));
    menuToggle.setAttribute("aria-label", isOpen ? "Close navigation" : "Open navigation");
  }

  menuToggle.addEventListener("click", () => {
    setOpen(menuToggle.getAttribute("aria-expanded") !== "true");
  });
  closeButton.addEventListener("click", () => setOpen(false));
  document.getElementById("primary-navigation").addEventListener("click", (event) => {
    if (event.target.closest("a[data-page]")) {
      setOpen(false);
    }
  });
  window.addEventListener("keydown", (event) => {
    if (event.key === "Escape") {
      setOpen(false);
    }
  });
}
