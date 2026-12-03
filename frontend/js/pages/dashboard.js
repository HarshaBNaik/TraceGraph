const recentCases = [
  { name: "Sample case placeholder 01", detail: "Illustrative case entry", status: "Placeholder" },
  { name: "Sample case placeholder 02", detail: "Illustrative case entry", status: "Placeholder" },
  { name: "Sample case placeholder 03", detail: "Illustrative case entry", status: "Placeholder" },
];

const recentActivity = [
  { title: "Example case activity", detail: "Illustrative entry · no live event" },
  { title: "Example evidence activity", detail: "Illustrative entry · no live event" },
  { title: "Example investigation activity", detail: "Illustrative entry · no live event" },
];

function renderMetric(label, value) {
  return `
    <article class="metric-card">
      <div class="metric-label-row">
        <span>${label}</span>
        <span class="placeholder-tag">Placeholder</span>
      </div>
      <strong class="metric-value">${value}</strong>
      <span class="metric-note">Illustrative value · not connected to the backend</span>
    </article>
  `;
}

export function renderDashboard() {
  return `
    <header class="page-heading">
      <div>
        <p class="eyebrow">OVERVIEW</p>
        <h1>Investigation overview</h1>
        <p>A focused workspace for case records, evidence, and forensic review.</p>
      </div>
    </header>

    <div class="placeholder-banner" role="note" aria-label="Placeholder data notice">
      <svg viewBox="0 0 24 24" aria-hidden="true">
        <path d="M12 3 2.8 20h18.4L12 3z"/>
        <path d="M12 9v5M12 17.5h.01"/>
      </svg>
      <span><strong>Dashboard preview only.</strong> Figures, case entries, and activity below are illustrative placeholders and are not live backend data. Use the Cases and Evidence pages for API-backed case and evidence records.</span>
    </div>

    <section class="metrics-grid" aria-label="Placeholder dashboard statistics">
      ${renderMetric("Total cases", "08")}
      ${renderMetric("Total evidence files", "34")}
    </section>

    <div class="dashboard-grid">
      <section class="panel" aria-labelledby="recent-cases-heading">
        <div class="panel-heading">
          <div>
            <h2 id="recent-cases-heading">Recent cases</h2>
            <p>Illustrative entries only</p>
          </div>
          <span class="quiet-label">PLACEHOLDER</span>
        </div>
        <div class="case-list">
          ${recentCases.map((item) => `
            <div class="case-row">
              <div>
                <span class="case-name">${item.name}</span>
                <span class="case-meta">${item.detail}</span>
              </div>
              <span class="placeholder-tag">${item.status}</span>
            </div>
          `).join("")}
        </div>
      </section>

      <section class="panel" aria-labelledby="recent-activity-heading">
        <div class="panel-heading">
          <div>
            <h2 id="recent-activity-heading">Recent activity</h2>
            <p>No live activity is available</p>
          </div>
          <span class="quiet-label">PLACEHOLDER</span>
        </div>
        <div class="activity-list">
          ${recentActivity.map((item) => `
            <div class="activity-row">
              <span class="activity-marker" aria-hidden="true"></span>
              <div class="activity-copy">
                <strong>${item.title}</strong>
                <span>${item.detail}</span>
              </div>
            </div>
          `).join("")}
        </div>
      </section>
    </div>

    <section aria-labelledby="quick-actions-heading">
      <div class="panel-heading quick-actions-heading">
        <div>
          <h2 id="quick-actions-heading">Quick actions</h2>
          <p>Open the case and evidence management workspaces.</p>
        </div>
      </div>
      <div class="quick-actions">
        <a class="quick-action" href="#cases">
          <span class="quick-action-icon" aria-hidden="true">01</span>
          <strong>Open case workspace</strong>
          <span>Manage cases and select the active case</span>
        </a>
        <a class="quick-action" href="#evidence">
          <span class="quick-action-icon" aria-hidden="true">02</span>
          <strong>Review evidence area</strong>
          <span>Upload and review evidence for the active case</span>
        </a>
        <a class="quick-action" href="#investigation">
          <span class="quick-action-icon" aria-hidden="true">03</span>
          <strong>Open investigation</strong>
          <span>Preview only · no investigation will run</span>
        </a>
      </div>
    </section>

    <footer class="page-footer">TraceGraph frontend foundation · Phase 5.1 preview</footer>
  `;
}
