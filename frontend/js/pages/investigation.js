import { api, ApiError } from "../api.js";
import { clearActiveCase, getActiveCase } from "../case-state.js";
import { escapeHtml, renderErrorState, renderLoadingState } from "../ui.js";

const maximumQuestionLength = 2000;
const minimumTopK = 1;
const maximumTopK = 100;

function renderNoCase(message = "Select or create a case before starting an investigation.") {
  return `
    <section class="empty-state" aria-labelledby="investigation-no-case-title">
      <p class="eyebrow">CASE REQUIRED</p>
      <h2 id="investigation-no-case-title">No active case selected</h2>
      <p>${escapeHtml(message)}</p>
      <a class="button button-primary" href="#cases">Open case management</a>
    </section>
  `;
}

function renderWorkspace(caseRecord) {
  if (!caseRecord?.case_id) {
    return renderNoCase();
  }

  return `
    <div class="selected-case-summary">
      <div>
        <span class="eyebrow">ACTIVE CASE</span>
        <strong>${escapeHtml(caseRecord.name)}</strong>
        <code>${escapeHtml(caseRecord.case_id)}</code>
      </div>
      <a class="button" href="#cases">Switch case</a>
    </div>
    <div class="investigation-layout">
      <section class="panel" aria-labelledby="investigation-form-heading">
        <div class="panel-heading">
          <div>
            <h2 id="investigation-form-heading">Investigation query</h2>
            <p>Retrieve evidence records from this case. Results are not AI-generated conclusions.</p>
          </div>
        </div>
        <form id="investigation-form" data-case-id="${escapeHtml(caseRecord.case_id)}">
          <div class="investigation-form-fields">
            <label class="field-label" for="investigation-question">
              Investigative question
              <textarea
                class="text-area"
                id="investigation-question"
                name="question"
                required
                maxlength="${maximumQuestionLength}"
                placeholder="Ask a question to retrieve relevant case evidence"
              ></textarea>
              <small>Required · maximum ${maximumQuestionLength} characters</small>
            </label>
            <div class="investigation-options">
              <label class="field-label" for="retrieval-mode">
                Retrieval mode
                <select class="text-field" id="retrieval-mode" name="retrieval_mode">
                  <option value="tfidf">TF-IDF</option>
                  <option value="hybrid" selected>Hybrid</option>
                </select>
              </label>
              <label class="field-label" for="investigation-top-k">
                Top-K results
                <input
                  class="text-field"
                  id="investigation-top-k"
                  name="top_k"
                  type="number"
                  min="${minimumTopK}"
                  max="${maximumTopK}"
                  step="1"
                  value="5"
                  required
                >
                <small>Choose ${minimumTopK}–${maximumTopK}</small>
              </label>
            </div>
            <label class="investigation-checkbox" for="expand-graph">
              <input id="expand-graph" name="expand_graph" type="checkbox" checked>
              <span>
                <strong>Include graph-expanded evidence</strong>
                <small>Related records are identified separately from direct retrieval matches.</small>
              </span>
            </label>
            <div class="investigation-submit-row">
              <button class="button button-primary" id="investigation-submit" type="submit">Investigate</button>
              <span class="quiet-label">Case-scoped · local retrieval</span>
            </div>
          </div>
        </form>
      </section>
      <section class="panel investigation-results-panel" aria-labelledby="investigation-results-heading">
        <div class="panel-heading">
          <div>
            <h2 id="investigation-results-heading">Investigation results</h2>
            <p>Evidence, scores and source provenance returned by the backend.</p>
          </div>
        </div>
        <div id="investigation-results" aria-live="polite">
          <div class="empty-state compact-empty" role="status">
            <p class="eyebrow">READY</p>
            <h3>No investigation run</h3>
            <p>Submit a question to retrieve evidence from this case.</p>
          </div>
        </div>
      </section>
    </div>
  `;
}

function displayScore(value) {
  return Number.isFinite(value) ? String(value) : null;
}

function renderSourceReferences(title, references) {
  const validReferences = Array.isArray(references)
    ? references.filter((source) => source && typeof source === "object" && !Array.isArray(source))
    : [];
  if (validReferences.length === 0) {
    return "";
  }

  return `
    <div class="result-source-list">
      <h4>${escapeHtml(title)}</h4>
      <ul>
        ${validReferences.map((source) => `
          <li>
            ${source.filename ? `<span>${escapeHtml(source.filename)}</span>` : ""}
            ${source.source_reference ? `<span>${escapeHtml(source.source_reference)}</span>` : ""}
            ${source.uploaded_evidence_id ? `<span>Evidence ${escapeHtml(source.uploaded_evidence_id)}</span>` : ""}
            ${source.record_id ? `<span>Record ${escapeHtml(source.record_id)}</span>` : ""}
          </li>
        `).join("")}
      </ul>
    </div>
  `;
}

function renderFinding(finding) {
  const isExpanded = finding.retrieval_role === "expanded";
  const score = displayScore(finding.relevance_score);
  const recordJson = JSON.stringify(finding.record, null, 2);
  return `
    <article class="investigation-result-card${isExpanded ? " is-expanded" : ""}">
      <div class="investigation-result-header">
        <span class="retrieval-role ${isExpanded ? "retrieval-role-expanded" : "retrieval-role-direct"}">
          ${isExpanded ? "Graph-expanded · related evidence" : "Direct retrieval"}
        </span>
        ${score !== null ? `<span class="result-score">Score <strong>${escapeHtml(score)}</strong></span>` : ""}
      </div>
      <h3>${escapeHtml(finding.source_filename)}</h3>
      <p class="result-record-reference">
        ${escapeHtml(finding.evidence_id)}
        ${finding.source_record_reference ? ` · ${escapeHtml(finding.source_record_reference)}` : ""}
      </p>
      <details class="result-details">
        <summary>Inspect evidence and provenance</summary>
        <dl class="result-provenance-grid">
          <div>
            <dt>Evidence ID</dt>
            <dd>${escapeHtml(finding.evidence_id)}</dd>
          </div>
          ${finding.source_filename ? `<div><dt>Source filename</dt><dd>${escapeHtml(finding.source_filename)}</dd></div>` : ""}
          ${finding.source_record_reference ? `<div><dt>Record reference</dt><dd>${escapeHtml(finding.source_record_reference)}</dd></div>` : ""}
          ${score !== null ? `<div><dt>Relevance score</dt><dd>${escapeHtml(score)}</dd></div>` : ""}
          ${Array.isArray(finding.uploaded_evidence_ids) && finding.uploaded_evidence_ids.length
            ? `<div class="provenance-wide"><dt>Uploaded evidence IDs</dt><dd>${finding.uploaded_evidence_ids.map(escapeHtml).join("<br>")}</dd></div>`
            : ""}
          ${finding.relationship ? `<div class="provenance-wide"><dt>Graph relationship</dt><dd>${escapeHtml(finding.relationship)}</dd></div>` : ""}
        </dl>
        ${renderSourceReferences("Source references", finding.source_references)}
        ${isExpanded ? `
          <div class="expansion-provenance">
            <h4>Graph expansion provenance</h4>
            ${finding.expanded_from
              ? `<p>Expanded from seed evidence <code>${escapeHtml(finding.expanded_from)}</code>.</p>`
              : "<p>The backend did not provide an expansion seed.</p>"}
            ${renderSourceReferences("Expansion seed sources", finding.expanded_from_sources)}
          </div>
        ` : ""}
        <div class="result-record-data">
          <h4>Extracted record</h4>
          <pre><code>${escapeHtml(recordJson)}</code></pre>
        </div>
      </details>
    </article>
  `;
}

function renderMessageList(title, messages, kind) {
  if (!Array.isArray(messages) || messages.length === 0) {
    return "";
  }
  const items = messages.filter((message) => typeof message === "string" && message.trim());
  if (items.length === 0) {
    return "";
  }

  return `
    <section class="investigation-notice investigation-notice-${kind}" aria-label="${escapeHtml(title)}">
      <h3>${escapeHtml(title)}</h3>
      <ul>${items.map((message) => `<li>${escapeHtml(message)}</li>`).join("")}</ul>
    </section>
  `;
}

function renderValidation(validation) {
  if (!validation || typeof validation !== "object" || Array.isArray(validation)) {
    return "";
  }
  return `
    <details class="backend-validation">
      <summary>Backend validation details</summary>
      <pre><code>${escapeHtml(JSON.stringify(validation, null, 2))}</code></pre>
    </details>
  `;
}

function renderResults(response, invalidFindingCount) {
  const findings = response.retrieved_evidence.filter((finding) => (
    isValidFinding(finding)
  ));
  const direct = findings.filter((finding) => finding.retrieval_role === "retrieved");
  const expanded = findings.filter((finding) => finding.retrieval_role === "expanded");
  const fallback = response.requested_mode === "hybrid"
    && response.semantic_available === false
    && response.retrieval_mode.includes("tfidf_fallback");
  const statusLabel = typeof response.processing_status === "string"
    ? response.processing_status.replaceAll("_", " ")
    : "unknown";
  const modeLabel = typeof response.retrieval_mode === "string"
    ? response.retrieval_mode
    : "not provided";
  const fallbackNotice = fallback
    ? `<section class="investigation-notice investigation-notice-warning" role="status">
        <h3>Hybrid retrieval fallback</h3>
        <p>Semantic retrieval was unavailable. The backend reports the effective retrieval mode as <strong>${escapeHtml(modeLabel)}</strong>.</p>
      </section>`
    : "";
  const noResults = findings.length === 0
    ? `<div class="empty-state compact-empty" role="status">
        <p class="eyebrow">${escapeHtml(statusLabel)}</p>
        <h3>${response.processing_status === "empty" ? "No extracted evidence is available" : "No evidence records returned"}</h3>
        <p>${response.processing_status === "no_matches"
          ? "The backend found no matching records for this question."
          : "The backend returned no evidence records for this investigation."}</p>
      </div>`
    : "";

  return `
    <div class="investigation-result-summary">
      <span class="state-chip result-status result-status-${escapeHtml(response.processing_status)}">${escapeHtml(statusLabel)}</span>
      <dl>
        <div><dt>Requested mode</dt><dd>${escapeHtml(response.requested_mode)}</dd></div>
        <div><dt>Effective mode</dt><dd>${escapeHtml(modeLabel)}</dd></div>
        <div><dt>Top-K</dt><dd>${escapeHtml(response.top_k)}</dd></div>
        <div><dt>Graph expansion</dt><dd>${response.expand_graph ? "Enabled" : "Disabled"}</dd></div>
      </dl>
      <div class="result-question"><strong>Question</strong><p>${escapeHtml(response.question)}</p></div>
    </div>
    ${fallbackNotice}
    ${invalidFindingCount > 0
      ? `<p class="investigation-notice investigation-notice-warning" role="status">${invalidFindingCount} result record(s) were omitted because required evidence or retrieval-role fields were missing or invalid.</p>`
      : ""}
    ${renderMessageList("Warnings", response.warnings, "warning")}
    ${renderMessageList("Processing issues", response.errors, "error")}
    ${noResults}
    ${direct.length ? `
      <section class="result-group" aria-labelledby="direct-results-heading">
        <div class="result-group-heading">
          <h3 id="direct-results-heading">Directly retrieved evidence</h3>
          <span>${direct.length}</span>
        </div>
        <div class="investigation-result-list">${direct.map(renderFinding).join("")}</div>
      </section>
    ` : ""}
    ${expanded.length ? `
      <section class="result-group" aria-labelledby="expanded-results-heading">
        <div class="result-group-heading">
          <h3 id="expanded-results-heading">Graph-expanded evidence</h3>
          <span>${expanded.length}</span>
        </div>
        <p class="expanded-group-note">These records were introduced through graph expansion, not as direct question matches.</p>
        <div class="investigation-result-list">${expanded.map(renderFinding).join("")}</div>
      </section>
    ` : ""}
    ${response.limitation ? `<p class="investigation-limitation">${escapeHtml(response.limitation)}</p>` : ""}
    ${renderValidation(response.validation)}
  `;
}

function isCurrentRequest(container, state, requestId, caseId) {
  return state.pageIsMounted
    && requestId === state.requestSequence
    && container.isConnected
    && getActiveCase()?.case_id === caseId;
}

function isValidSourceReference(source) {
  return source
    && typeof source === "object"
    && !Array.isArray(source)
    && typeof source.uploaded_evidence_id === "string"
    && typeof source.record_id === "string"
    && typeof source.filename === "string"
    && typeof source.source_reference === "string";
}

function isValidFinding(finding) {
  return Boolean(
    finding
    && typeof finding === "object"
    && typeof finding.evidence_id === "string"
    && typeof finding.source_filename === "string"
    && typeof finding.source_record_reference === "string"
    && Number.isInteger(finding.row_number)
    && Number.isFinite(finding.relevance_score)
    && Array.isArray(finding.uploaded_evidence_ids)
    && finding.uploaded_evidence_ids.every((id) => typeof id === "string")
    && Array.isArray(finding.source_references)
    && finding.source_references.every(isValidSourceReference)
    && Array.isArray(finding.expanded_from_sources)
    && finding.expanded_from_sources.every(isValidSourceReference)
    && (finding.expanded_from === null || typeof finding.expanded_from === "string")
    && (finding.relationship === null || typeof finding.relationship === "string")
    && finding.record
    && typeof finding.record === "object"
    && !Array.isArray(finding.record)
    && ["retrieved", "expanded"].includes(finding.retrieval_role),
  );
}

async function submitInvestigation(event, container, state) {
  event.preventDefault();
  const form = event.target;
  if (form.getAttribute("aria-busy") === "true") {
    return;
  }
  const caseRecord = getActiveCase();
  const questionInput = form.elements.namedItem("question");
  const topKInput = form.elements.namedItem("top_k");
  const question = questionInput.value.trim();
  const topK = Number(topKInput.value);

  questionInput.setCustomValidity(question ? "" : "Enter an investigative question.");
  topKInput.setCustomValidity(
    Number.isInteger(topK) && topK >= minimumTopK && topK <= maximumTopK
      ? ""
      : `Enter a whole number from ${minimumTopK} to ${maximumTopK}.`,
  );
  if (!form.reportValidity()) {
    return;
  }
  if (!caseRecord?.case_id || form.dataset.caseId !== caseRecord.case_id) {
    return;
  }

  const requestId = ++state.requestSequence;
  const caseId = caseRecord.case_id;
  const resultRegion = container.querySelector("#investigation-results");
  const submitButton = form.querySelector("#investigation-submit");
  submitButton.disabled = true;
  submitButton.textContent = "Investigating…";
  form.setAttribute("aria-busy", "true");
  resultRegion.innerHTML = renderLoadingState(`Investigating active case "${caseRecord.name}".`);

  try {
    const response = await api.investigateCase(caseId, {
      question,
      retrieval_mode: form.elements.namedItem("retrieval_mode").value,
      top_k: topK,
      expand_graph: form.elements.namedItem("expand_graph").checked,
    });
    if (!isCurrentRequest(container, state, requestId, caseId)) {
      return;
    }
    if (
      !response
      || typeof response !== "object"
      || response.case_id !== caseId
      || typeof response.question !== "string"
      || !["tfidf", "hybrid"].includes(response.requested_mode)
      || typeof response.retrieval_mode !== "string"
      || !Number.isInteger(response.top_k)
      || typeof response.expand_graph !== "boolean"
      || !["completed", "partial", "empty", "no_matches"].includes(response.processing_status)
      || typeof response.semantic_available !== "boolean"
      || !Array.isArray(response.retrieved_evidence)
      || !Array.isArray(response.errors)
      || !Array.isArray(response.warnings)
      || !response.validation
      || typeof response.validation !== "object"
      || Array.isArray(response.validation)
      || typeof response.limitation !== "string"
    ) {
      throw new Error("The API returned an invalid investigation response. No results were displayed.");
    }

    const invalidFindingCount = response.retrieved_evidence.filter((finding) => !isValidFinding(finding)).length;
    resultRegion.innerHTML = renderResults(response, invalidFindingCount);
  } catch (error) {
    if (!isCurrentRequest(container, state, requestId, caseId)) {
      return;
    }
    if (error instanceof ApiError && error.status === 404) {
      state.caseNotice = "This case is no longer available. Select or create another case before investigating.";
      clearActiveCase();
      return;
    }
    resultRegion.innerHTML = renderErrorState("Investigation failed", error.message);
  } finally {
    if (isCurrentRequest(container, state, requestId, caseId)) {
      form.removeAttribute("aria-busy");
      submitButton.disabled = false;
      submitButton.textContent = "Investigate";
    }
  }
}

export function renderInvestigation() {
  return `
    <header class="page-heading">
      <div>
        <p class="eyebrow">FORENSIC REVIEW</p>
        <h1>Investigation</h1>
        <p>Case-scoped evidence retrieval with source-level provenance.</p>
      </div>
    </header>
    <div id="investigation-workspace"></div>
  `;
}

export function mountInvestigationPage(container) {
  const state = {
    pageIsMounted: true,
    requestSequence: 0,
    caseNotice: null,
  };
  const renderActiveCase = () => {
    state.requestSequence += 1;
    const caseRecord = getActiveCase();
    if (caseRecord) {
      state.caseNotice = null;
    }
    container.querySelector("#investigation-workspace").innerHTML = caseRecord
      ? renderWorkspace(caseRecord)
      : renderNoCase(state.caseNotice || undefined);
  };
  const handleCaseChange = () => renderActiveCase();
  const handleSubmit = (event) => {
    if (event.target.id === "investigation-form") {
      submitInvestigation(event, container, state);
    }
  };

  container.addEventListener("submit", handleSubmit);
  window.addEventListener("tracegraph:active-case-changed", handleCaseChange);
  renderActiveCase();

  return () => {
    state.pageIsMounted = false;
    state.requestSequence += 1;
    container.removeEventListener("submit", handleSubmit);
    window.removeEventListener("tracegraph:active-case-changed", handleCaseChange);
  };
}
