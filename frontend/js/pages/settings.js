export function renderSettings() {
  return `
    <header class="page-heading">
      <div>
        <p class="eyebrow">PREFERENCES</p>
        <h1>Settings</h1>
        <p>Application configuration will be introduced when required by later workflows.</p>
      </div>
    </header>
    <section class="empty-state" aria-labelledby="settings-empty-title">
      <div class="empty-state-icon" aria-hidden="true">
        <svg viewBox="0 0 24 24">
          <circle cx="12" cy="12" r="3"/>
          <path d="m19 13.5 1.2.9-1.2 2.1-1.5-.6a7.8 7.8 0 0 1-1.4.8l-.3 1.6h-2.5l-.3-1.6a7.8 7.8 0 0 1-1.4-.8l-1.5.6-1.2-2.1 1.2-.9a7 7 0 0 1 0-1.6l-1.2-.9 1.2-2.1 1.5.6a7.8 7.8 0 0 1 1.4-.8l.3-1.6h2.5l.3 1.6a7.8 7.8 0 0 1 1.4.8l1.5-.6 1.2 2.1-1.2.9a7 7 0 0 1 0 1.6z" transform="translate(-2 -1)"/>
        </svg>
      </div>
      <p class="eyebrow">NOT CONFIGURED</p>
      <h2 id="settings-empty-title">Settings are not available yet</h2>
      <p>This Phase 5.1 foundation does not save preferences or change application behavior.</p>
      <span class="state-chip">No settings stored</span>
    </section>
  `;
}
