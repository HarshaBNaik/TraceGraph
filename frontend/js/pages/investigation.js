import { api } from "../api.js";
import { clearActiveCase, getActiveCase, setActiveCase } from "../case-state.js";
import { splitCitations } from "../citation-chips.js";

const maximumQuestionLength = 2000;
const minimumTopK = 1;
const maximumTopK = 100;
const lastCaseStorageKey = "tracegraph.ask.last-case";
const waitingMessage = "Searching the evidence and writing an answer. This can take up to 3 minutes on a laptop.";

function createElement(tag, className = "", text = "") {
  const element = document.createElement(tag);
  if (className) {
    element.className = className;
  }
  element.textContent = text;
  return element;
}

function clearElement(element) {
  if (typeof element.replaceChildren === "function") {
    element.replaceChildren();
  } else {
    element.textContent = "";
    element.children = [];
  }
}

function appendChildren(parent, ...children) {
  for (const child of children) {
    parent.append(child);
  }
}

function addManageLinks(parent, message) {
  const hint = createElement("p", "ask-hint", message);
  const casesLink = createElement("a", "button", "Cases");
  casesLink.href = "#cases";
  const evidenceLink = createElement("a", "button", "Evidence");
  evidenceLink.href = "#evidence";
  const links = createElement("div", "ask-manage-links");
  appendChildren(links, casesLink, evidenceLink);
  appendChildren(parent, hint, links);
}

function appendText(parent, text, className = "") {
  parent.append(createElement("span", className, text));
}

function isValidFinding(finding) {
  return Boolean(
    finding
    && typeof finding === "object"
    && typeof finding.evidence_id === "string"
    && typeof finding.source_filename === "string"
    && Number.isInteger(finding.row_number)
    && finding.record
    && typeof finding.record === "object"
    && !Array.isArray(finding.record),
  );
}

function renderEvidence(findings, parent, state) {
  const details = createElement("details", "ask-evidence");
  const summary = createElement("summary", "", `Evidence used (${findings.length})`);
  details.append(summary);
  const list = createElement("div", "ask-evidence-list");
  for (const finding of findings) {
    const article = createElement("article", "ask-evidence-record");
    article.id = `evidence-record-${finding.evidence_id}`;
    article.tabIndex = -1;
    state.recordElements.set(finding.evidence_id, article);

    const heading = createElement("h3", "", finding.source_filename);
    const reference = createElement(
      "p",
      "ask-evidence-reference",
      `${finding.evidence_id} · Row ${finding.row_number}`,
    );
    const content = createElement("pre", "ask-evidence-content");
    content.textContent = JSON.stringify(finding.record, null, 2);
    appendChildren(article, heading, reference, content);
    list.append(article);
  }
  details.append(list);
  parent.append(details);
}

function renderAnswer(answerResult, findings, responseLimitation, parent, state) {
  const card = createElement("section", "ask-answer-card");
  const header = createElement("div", "ask-answer-header");
  header.append(createElement("h2", "", "Answer"));

  const available = answerResult && answerResult.available === true;
  const badgeText = !available
    ? "Sources not checked"
    : answerResult.valid
      ? "Sources checked: every cited record exists"
      : "Warning: some cited sources could not be verified";
  const badge = createElement(
    "span",
    `ask-validation-badge ${!available ? "is-unavailable" : answerResult.valid ? "is-valid" : "is-invalid"}`,
    badgeText,
  );
  header.append(badge);
  card.append(header);

  if (!available) {
    card.append(createElement(
      "p",
      "ask-unavailable-message",
      "The local AI model is not running. Start Ollama and try again.",
    ));
  } else {
    const answerText = createElement("div", "ask-answer-text");
    const knownIds = findings.map((finding) => finding.evidence_id);
    for (const part of splitCitations(answerResult.answer || "", knownIds)) {
      if (part.kind === "text") {
        appendText(answerText, part.text);
        continue;
      }

      const citation = createElement(
        "button",
        `citation-chip${part.found ? "" : " citation-chip-missing"}`,
        part.found ? part.id : `${part.id} · not found`,
      );
      citation.type = "button";
      if (!part.found) {
        citation.disabled = true;
        citation.setAttribute("aria-label", `Citation ${part.id} not found in retrieved evidence`);
      } else {
        citation.addEventListener("click", () => {
          const record = state.recordElements.get(part.id);
          if (!record) {
            return;
          }
          const evidenceList = record.closest("details");
          if (evidenceList) {
            evidenceList.open = true;
          }
          record.scrollIntoView({ behavior: "smooth", block: "center" });
          record.classList.add("is-highlighted");
          window.setTimeout(() => record.classList.remove("is-highlighted"), 2200);
        });
      }
      answerText.append(citation);
    }
    card.append(answerText);

    if (!answerResult.valid && Array.isArray(answerResult.invalid_cited_ids)
      && answerResult.invalid_cited_ids.length) {
      const invalidIds = createElement("p", "ask-invalid-ids");
      invalidIds.textContent = `Unverified IDs: ${answerResult.invalid_cited_ids.join(", ")}`;
      card.append(invalidIds);
    }
  }

  const limitation = answerResult?.limitation || responseLimitation;
  if (limitation) {
    card.append(createElement("p", "ask-limitation", limitation));
  }
  parent.append(card);
}

function renderResults(response, parent, state) {
  clearElement(parent);
  state.recordElements.clear();
  const findings = Array.isArray(response.retrieved_evidence)
    ? response.retrieved_evidence.filter(isValidFinding)
    : [];
  renderAnswer(response.answer, findings, response.limitation, parent, state);
  if (findings.length) {
    renderEvidence(findings, parent, state);
  } else {
    parent.append(createElement("p", "ask-no-evidence", "No evidence records were retrieved."));
  }
  const invalidCount = response.retrieved_evidence.length - findings.length;
  if (invalidCount > 0) {
    parent.append(createElement(
      "p",
      "ask-hint",
      `${invalidCount} returned record(s) were omitted because required fields were missing or invalid.`,
    ));
  }
}

function renderForm(workspace, container, state) {
  clearElement(workspace);
  const form = createElement("form", "panel ask-form");
  form.id = "investigation-form";

  const questionLabel = createElement("label", "field-label", "Ask about this case");
  questionLabel.htmlFor = "investigation-question";
  const question = createElement("textarea", "text-area ask-question");
  question.id = "investigation-question";
  question.name = "question";
  question.required = true;
  question.maxLength = maximumQuestionLength;
  question.placeholder = "Ask a question about the case evidence";
  questionLabel.append(question);
  questionLabel.append(createElement("small", "", `Maximum ${maximumQuestionLength} characters`));
  form.append(questionLabel);

  const advanced = createElement("details", "ask-advanced-options");
  advanced.append(createElement("summary", "", "Advanced options"));
  const options = createElement("div", "ask-options-grid");

  const modeLabel = createElement("label", "field-label", "Retrieval mode");
  modeLabel.htmlFor = "retrieval-mode";
  const mode = createElement("select", "text-field");
  mode.id = "retrieval-mode";
  mode.name = "retrieval_mode";
  for (const [value, label] of [["hybrid", "Hybrid"], ["tfidf", "TF-IDF"]]) {
    const option = createElement("option", "", label);
    option.value = value;
    mode.append(option);
  }
  mode.value = "hybrid";
  modeLabel.append(mode);

  const topKLabel = createElement("label", "field-label", "Top-K results");
  topKLabel.htmlFor = "investigation-top-k";
  const topK = createElement("input", "text-field");
  topK.id = "investigation-top-k";
  topK.name = "top_k";
  topK.type = "number";
  topK.min = String(minimumTopK);
  topK.max = String(maximumTopK);
  topK.step = "1";
  topK.value = "5";
  topKLabel.append(topK);
  appendChildren(options, modeLabel, topKLabel);

  const graphLabel = createElement("label", "investigation-checkbox");
  const graph = createElement("input");
  graph.type = "checkbox";
  graph.id = "expand-graph";
  graph.name = "expand_graph";
  graph.checked = true;
  appendChildren(graphLabel, graph, createElement("span", "", "Include graph-expanded evidence"));
  options.append(graphLabel);
  advanced.append(options);
  form.append(advanced);

  const actions = createElement("div", "ask-submit-row");
  const submitButton = createElement("button", "button button-primary", "Ask");
  submitButton.type = "submit";
  submitButton.id = "investigation-submit";
  actions.append(submitButton);
  form.append(actions);
  workspace.append(form);

  const status = createElement("p", "ask-status");
  status.setAttribute("role", "status");
  status.setAttribute("aria-live", "polite");
  workspace.append(status);

  let results = container.querySelector("#investigation-results");
  if (!results) {
    results = createElement("div");
    results.id = "investigation-results";
    workspace.append(results);
  }
  state.status = status;
  state.results = results;
  state.form = form;
}

async function loadSelectedCase(caseRecord, workspace, container, state) {
  const requestId = ++state.requestSequence;
  state.selectedCaseId = caseRecord.case_id;
  state.selectedCase = caseRecord;
  setActiveCase(caseRecord);
  window.localStorage?.setItem(lastCaseStorageKey, caseRecord.case_id);
  workspace.textContent = "Checking this case for evidence…";

  try {
    const evidence = await api.listEvidence(caseRecord.case_id);
    if (!isCurrentRequest(container, state, requestId, caseRecord.case_id)) {
      return;
    }
    if (!Array.isArray(evidence)) {
      throw new Error("The API returned an invalid evidence list.");
    }
    if (evidence.length === 0) {
      clearElement(workspace);
      addManageLinks(workspace, "This case has no evidence yet. Add evidence before asking a question.");
      return;
    }
    renderForm(workspace, container, state);
  } catch (error) {
    if (!isCurrentRequest(container, state, requestId, caseRecord.case_id)) {
      return;
    }
    clearElement(workspace);
    addManageLinks(workspace, `Could not check case evidence: ${error.message}`);
  }
}

function isCurrentRequest(container, state, requestId, caseId) {
  return state.pageIsMounted
    && requestId === state.requestSequence
    && container.isConnected
    && state.selectedCaseId === caseId;
}

async function loadCases(container, state) {
  const workspace = container.querySelector("#investigation-workspace");
  const casePicker = container.querySelector("#ask-case-select");
  try {
    const cases = await api.listCases();
    if (!state.pageIsMounted || !container.isConnected) {
      return;
    }
    if (!Array.isArray(cases) || cases.some((item) => (
      !item || typeof item.case_id !== "string" || typeof item.name !== "string"
    ))) {
      throw new Error("The API returned an invalid case list.");
    }
    state.cases = cases;

    clearElement(casePicker);
    casePicker.disabled = cases.length === 0;
    for (const record of cases) {
      const option = createElement("option", "", record.name);
      option.value = record.case_id;
      casePicker.append(option);
    }
    if (!cases.length) {
      state.selectedCaseId = null;
      state.selectedCase = null;
      clearActiveCase();
      clearElement(workspace);
      addManageLinks(workspace, "Create a case and upload evidence before asking a question.");
      return;
    }

    const rememberedId = window.localStorage?.getItem(lastCaseStorageKey);
    const activeId = getActiveCase()?.case_id;
    const chosen = cases.find((record) => record.case_id === rememberedId)
      || cases.find((record) => record.case_id === activeId)
      || cases[0];
    casePicker.value = chosen.case_id;
    await loadSelectedCase(chosen, workspace, container, state);
  } catch (error) {
    if (!state.pageIsMounted || !container.isConnected) {
      return;
    }
    clearElement(workspace);
    addManageLinks(workspace, `Could not load cases: ${error.message}`);
  }
}

async function submitQuestion(event, container, state) {
  event.preventDefault();
  const form = event.target;
  if (form.getAttribute("aria-busy") === "true") {
    return;
  }
  const questionInput = form.elements.namedItem("question");
  const topKInput = form.elements.namedItem("top_k");
  const question = questionInput.value.trim();
  const topK = Number(topKInput.value);
  questionInput.setCustomValidity(question ? "" : "Enter a question.");
  topKInput.setCustomValidity(
    Number.isInteger(topK) && topK >= minimumTopK && topK <= maximumTopK
      ? ""
      : `Enter a whole number from ${minimumTopK} to ${maximumTopK}.`,
  );
  if (!form.reportValidity() || !state.selectedCase) {
    return;
  }

  const requestId = ++state.requestSequence;
  const caseId = state.selectedCase.case_id;
  const submitButton = form.querySelector("#investigation-submit");
  submitButton.disabled = true;
  submitButton.textContent = "Asking…";
  form.setAttribute("aria-busy", "true");
  state.status.textContent = waitingMessage;
  clearElement(state.results);

  try {
    const response = await api.investigateCase(caseId, {
      question,
      retrieval_mode: form.elements.namedItem("retrieval_mode").value,
      top_k: topK,
      expand_graph: form.elements.namedItem("expand_graph").checked,
      generate_answer: true,
    });
    if (!isCurrentRequest(container, state, requestId, caseId)) {
      return;
    }
    if (
      !response
      || typeof response !== "object"
      || response.case_id !== caseId
      || !Array.isArray(response.retrieved_evidence)
    ) {
      throw new Error("The API returned an invalid investigation response.");
    }
    renderResults(response, state.results, state);
    state.status.textContent = "";
  } catch (error) {
    if (!isCurrentRequest(container, state, requestId, caseId)) {
      return;
    }
    state.status.textContent = `The question could not be completed: ${error.message}`;
  } finally {
    if (isCurrentRequest(container, state, requestId, caseId)) {
      form.removeAttribute("aria-busy");
      submitButton.disabled = false;
      submitButton.textContent = "Ask";
    }
  }
}

export function renderInvestigation() {
  return `
    <header class="page-heading">
      <div>
        <p class="eyebrow">CASE EVIDENCE</p>
        <h1>Ask</h1>
        <p>Ask a question about case evidence and review its cited sources.</p>
      </div>
    </header>
    <div class="ask-case-picker">
      <label class="field-label" for="ask-case-select">Case</label>
      <select class="text-field" id="ask-case-select" disabled>
        <option>Loading cases…</option>
      </select>
    </div>
    <div id="investigation-workspace"></div>
  `;
}

export function mountInvestigationPage(container) {
  const pageTitle = document.getElementById("page-title");
  const previousPageTitle = pageTitle?.textContent;
  const investigationNavLabel = document.querySelector(
    '.nav-link[data-page="investigation"] span',
  );
  const previousNavigationLabel = investigationNavLabel?.textContent;
  const previousDocumentTitle = document.title;
  if (pageTitle) {
    pageTitle.textContent = "Ask";
  }
  if (investigationNavLabel) {
    investigationNavLabel.textContent = "Ask";
  }
  document.title = "Ask | TraceGraph";

  const state = {
    pageIsMounted: true,
    requestSequence: 0,
    selectedCaseId: null,
    selectedCase: null,
    recordElements: new Map(),
  };
  const casePicker = container.querySelector("#ask-case-select");
  const workspace = container.querySelector("#investigation-workspace");

  const handleCaseChange = () => {
    const selected = state.cases?.find((record) => record.case_id === casePicker.value);
    if (selected) {
      loadSelectedCase(selected, workspace, container, state);
    }
  };
  const handleActiveCaseChange = (event) => {
    const changedCase = state.cases?.find(
      (record) => record.case_id === event.detail?.case_id,
    );
    if (changedCase && changedCase.case_id !== state.selectedCaseId) {
      casePicker.value = changedCase.case_id;
      loadSelectedCase(changedCase, workspace, container, state);
    }
  };
  const handleSubmit = (event) => {
    if (event.target.id === "investigation-form") {
      submitQuestion(event, container, state);
    }
  };

  casePicker.addEventListener("change", handleCaseChange);
  window.addEventListener("tracegraph:active-case-changed", handleActiveCaseChange);
  container.addEventListener("submit", handleSubmit);
  loadCases(container, state);

  return () => {
    state.pageIsMounted = false;
    state.requestSequence += 1;
    if (pageTitle) {
      pageTitle.textContent = previousPageTitle;
    }
    if (investigationNavLabel) {
      investigationNavLabel.textContent = previousNavigationLabel;
    }
    document.title = previousDocumentTitle;
    casePicker.removeEventListener("change", handleCaseChange);
    window.removeEventListener("tracegraph:active-case-changed", handleActiveCaseChange);
    container.removeEventListener("submit", handleSubmit);
  };
}
