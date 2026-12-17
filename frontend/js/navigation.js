const navigationItems = [
  {
    id: "dashboard",
    label: "Dashboard",
    icon: '<rect x="3" y="3" width="7" height="7" rx="1.5"/><rect x="14" y="3" width="7" height="7" rx="1.5"/><rect x="3" y="14" width="7" height="7" rx="1.5"/><rect x="14" y="14" width="7" height="7" rx="1.5"/>',
  },
  {
    id: "cases",
    label: "Cases",
    icon: '<path d="M3 8.5h18v10a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/><path d="M8 8.5V6a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2.5"/><path d="M3 13h18"/>',
  },
  {
    id: "evidence",
    label: "Evidence",
    icon: '<path d="M13.5 3H6a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V9.5z"/><path d="M13 3v7h7M8 14h8M8 17.5h8"/>',
  },
  {
    id: "investigation",
    label: "Investigation",
    icon: '<circle cx="10.5" cy="10.5" r="6.5"/><path d="m15.5 15.5 5 5M8 10.5h5M10.5 8v5"/>',
  },
  {
    id: "reports",
    label: "Reports",
    icon: '<path d="M5 3h10l4 4v14H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2z"/><path d="M14 3v5h5M7 12h8M7 16h8"/>',
  },
  {
    id: "settings",
    label: "Settings",
    icon: '<path d="M12 8.5a3.5 3.5 0 1 0 0 7 3.5 3.5 0 0 0 0-7z"/><path d="m19.4 15 .1.1 1.2.9-1.2 2.1-1.5-.6a7.8 7.8 0 0 1-1.4.8l-.3 1.6h-2.5l-.3-1.6a7.8 7.8 0 0 1-1.4-.8l-1.5.6-1.2-2.1 1.2-.9a7 7 0 0 1 0-1.6l-1.2-.9 1.2-2.1 1.5.6a7.8 7.8 0 0 1 1.4-.8l.3-1.6h2.5l.3 1.6a7.8 7.8 0 0 1 1.4.8l1.5-.6 1.2 2.1-1.2.9a7 7 0 0 1 0 1.6z" transform="translate(-2 -1) scale(.95)"/>',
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
