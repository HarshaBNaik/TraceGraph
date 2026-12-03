import { api } from "../api.js";
import { getActiveCase } from "../case-state.js";
import { escapeHtml, renderErrorState, renderLoadingState } from "../ui.js";

function isCaseRecord(record) {
  return record
    && typeof record === "object"
    && typeof record.case_id === "string"
    && typeof record.name === "string"
    && typeof record.status === "string"
    && typeof record.created_at === "string"
    && typeof record.updated_at === "string";
}

function dateValue(value) {
  const timestamp = Date.parse(value);
  return Number.isNaN(timestamp) ? 0 : timestamp;
}

function displayDate(value) {
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? String(value ?? "—") : date.toLocaleString();
}

export async function loadDashboardData(apiClient = api) {
  const cases = await apiClient.listCases();
  if (!Array.isArray(cases) || cases.some((record) => !isCaseRecord(record))) {
    throw new Error("The API returned an invalid case list.");
  }

  const evidenceLists = await Promise.all(cases.map(async (caseRecord) => {
    const records = await apiClient.listEvidence(caseRecord.case_id);
    if (
      !Array.isArray(records)
      || records.some((record) => (
        !record
        || typeof record !== "object"
        || record.case_id !== caseRecord.case_id
        || typeof record.evidence_id !== "string"
        || typeof record.processing_status !== "string"
      ))
    ) {
      throw new Error(`The API returned invalid or cross-case evidence for "${caseRecord.name}".`);
    }
    return records;
  }));
  const evidence = evidenceLists.flat();
  const processingCounts = new Map();
  for (const record of evidence) {
    processingCounts.set(
      record.processing_status,
      (processingCounts.get(record.processing_status) || 0) + 1,
    );
  }

  const recentCases = [...cases]
    .sort((left, right) => dateValue(right.updated_at) - dateValue(left.updated_at))
    .slice(0, 5);

  return {
    totalCases: cases.length,
    totalEvidence: evidence.length,
    recentCases,
    processingCounts: [...processingCounts.entries()]
      .sort(([left], [right]) => left.localeCompare(right))
      .map(([status, count]) => ({ status, count })),
  };
}

export function renderDashboardData(data, activeCaseId = null) {
  const recentCases = data.recentCases.length
    ? `
      <div class="case-list">
        ${data.recentCases.map((record) => `
          <div class="case-row dashboard-case-row">
            <div>
              <span class="case-name">${escapeHtml(record.name)}</span>
              <span class="case-meta">${escapeHtml(record.status)} · Updated ${escapeHtml(displayDate(record.updated_at))}</span>
            </div>
            ${record.case_id === activeCaseId
              ? '<span class="state-chip active-case-tag">Active case</span>'
              : ""}
          </div>
        `).join("")}
      </div>
    `
    : `
      <div class="empty-state compact-empty" role="status">
        <p class="eyebrow">NO CASES</p>
        <h3>No cases have been created</h3>
        <p>Create a case to begin organizing evidence.</p>
        <a class="button button-primary" href="#cases">Open case management</a>
      </div>
    `;

  const processingStatus = data.processingCounts.length
    ? `
      <ul class="processing-summary">
        ${data.processingCounts.map(({ status, count }) => `
          <li><span>${escapeHtml(status)}</span><strong>${count}</strong></li>
        `).join("")}
      </ul>
    `
    : `
      <div class="empty-state compact-empty" role="status">
        <p class="eyebrow">NO EVIDENCE</p>
        <h3>No uploaded evidence files</h3>
        <p>Processing status will appear after files are uploaded to a case.</p>
      </div>
    `;

  return `
    <section class="metrics-grid" aria-label="Live dashboard statistics">
      <article class="metric-card">
        <div class="metric-label-row"><span>Total cases</span><span class="live-tag">LIVE</span></div>
        <strong class="metric-value">${data.totalCases}</strong>
        <span class="metric-note">Local case records</span>
      </article>
      <article class="metric-card">
        <div class="metric-label-row"><span>Total evidence files</span><span class="live-tag">LIVE</span></div>
        <strong class="metric-value">${data.totalEvidence}</strong>
        <span class="metric-note">Across all local cases</span>
      </article>
    </section>

    <div class="dashboard-grid">
      <section class="panel" aria-labelledby="recent-cases-heading">
        <div class="panel-heading">
          <div>
            <h2 id="recent-cases-heading">Recent cases</h2>
            <p>Ordered by last updated time</p>
          </div>
          <a class="quiet-label dashboard-view-link" href="#cases">View all</a>
        </div>
        ${recentCases}
      </section>
      <section class="panel" aria-labelledby="processing-status-heading">
        <div class="panel-heading">
          <div>
            <h2 id="processing-status-heading">Evidence processing</h2>
            <p>Status reported by evidence ingestion</p>
          </div>
        </div>
        ${processingStatus}
      </section>
    </div>

    <p class="dashboard-limitation">A recent activity feed is not available through the current API; no activity is inferred.</p>

    <section aria-labelledby="quick-actions-heading">
      <div class="panel-heading quick-actions-heading">
        <div>
          <h2 id="quick-actions-heading">Quick actions</h2>
          <p>Continue with case management, evidence review, or investigation.</p>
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
          <strong>Review evidence</strong>
          <span>Upload and review evidence for the active case</span>
        </a>
        <a class="quick-action" href="#investigation">
          <span class="quick-action-icon" aria-hidden="true">03</span>
          <strong>Run investigation</strong>
          <span>Retrieve case-scoped evidence with source provenance</span>
        </a>
      </div>
    </section>
    <footer class="page-footer">TraceGraph local forensic workspace</footer>
  `;
}

export function renderDashboard() {
  return `
    <header class="page-heading">
      <div>
        <p class="eyebrow">OVERVIEW</p>
        <h1>Investigation overview</h1>
        <p>Live case and evidence information from the local TraceGraph API.</p>
      </div>
      <div class="page-actions">
        <button class="button" type="button" data-action="refresh-dashboard">Refresh</button>
      </div>
    </header>
    <div id="dashboard-data">${renderLoadingState("Loading cases and evidence from the local API.")}</div>
  `;
}

export function mountDashboardPage(container) {
  const state = { mounted: true, requestSequence: 0 };

  async function refresh() {
    const requestId = ++state.requestSequence;
    const region = container.querySelector("#dashboard-data");
    region.innerHTML = renderLoadingState("Loading cases and evidence from the local API.");

    try {
      const data = await loadDashboardData();
      if (!state.mounted || requestId !== state.requestSequence || !container.isConnected) {
        return;
      }
      region.innerHTML = renderDashboardData(data, getActiveCase()?.case_id);
    } catch (error) {
      if (!state.mounted || requestId !== state.requestSequence || !container.isConnected) {
        return;
      }
      region.innerHTML = `
        ${renderErrorState("Could not load dashboard data", error.message)}
        <button class="button retry-button" type="button" data-action="refresh-dashboard">Try again</button>
      `;
    }
  }

  const handleClick = (event) => {
    if (event.target.closest('[data-action="refresh-dashboard"]')) {
      refresh();
    }
  };
  const handleCaseChange = () => refresh();

  container.addEventListener("click", handleClick);
  window.addEventListener("tracegraph:active-case-changed", handleCaseChange);
  refresh();

  return () => {
    state.mounted = false;
    state.requestSequence += 1;
    container.removeEventListener("click", handleClick);
    window.removeEventListener("tracegraph:active-case-changed", handleCaseChange);
  };
}
