export function renderInvestigation() {
  return `
    <header class="page-heading">
      <div>
        <p class="eyebrow">FORENSIC REVIEW</p>
        <h1>Investigation</h1>
        <p>Case-scoped retrieval and evidence-backed review workspace.</p>
      </div>
    </header>
    <section class="empty-state" aria-labelledby="investigation-empty-title">
      <div class="empty-state-icon" aria-hidden="true">
        <svg viewBox="0 0 24 24">
          <circle cx="10.5" cy="10.5" r="6.5"/>
          <path d="m15.5 15.5 5 5M8 10.5h5M10.5 8v5"/>
        </svg>
      </div>
      <p class="eyebrow">INVESTIGATION NOT RUN</p>
      <h2 id="investigation-empty-title">No results are being shown</h2>
      <p>This screen does not submit questions or generate investigation results. API integration will be added in a later phase; no results are simulated.</p>
      <span class="state-chip">Waiting for API integration</span>
    </section>
  `;
}
