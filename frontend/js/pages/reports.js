export function renderReports() {
  return `
    <header class="page-heading">
      <div>
        <p class="eyebrow">GENERATED OUTPUTS</p>
        <h1>Reports</h1>
        <p>Review reports produced by the existing offline analysis pipeline.</p>
      </div>
    </header>
    <section class="empty-state" aria-labelledby="reports-empty-title">
      <div class="empty-state-icon" aria-hidden="true">
        <svg viewBox="0 0 24 24">
          <path d="M5 3h10l4 4v14H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2z"/>
          <path d="M14 3v5h5M7 12h8M7 16h8"/>
        </svg>
      </div>
      <p class="eyebrow">REPORT VIEWER NOT CONNECTED</p>
      <h2 id="reports-empty-title">Generated reports remain separate</h2>
      <p>The existing offline report dashboard is preserved at <code>outputs\case_alpha\dashboard.html</code>. This preview does not load or alter generated reports.</p>
      <span class="state-chip">Offline report pipeline unchanged</span>
    </section>
  `;
}
