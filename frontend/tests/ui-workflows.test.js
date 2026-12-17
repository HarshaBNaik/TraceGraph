import test from "node:test";
import assert from "node:assert/strict";

import {
  FakeContainer,
  FakeCustomEvent,
  FakeDocument,
  FakeElement,
  FakeWindow,
  waitFor,
} from "./support/fake-dom.js";

globalThis.document = new FakeDocument();
globalThis.window = new FakeWindow();
globalThis.CustomEvent = FakeCustomEvent;

const [{ api }, caseState, casesPage, evidencePage, investigationPage, navigation] = await Promise.all([
  import("../js/api.js"),
  import("../js/case-state.js"),
  import("../js/pages/cases.js"),
  import("../js/pages/evidence.js"),
  import("../js/pages/investigation.js"),
  import("../js/navigation.js"),
]);

const { clearActiveCase, getActiveCase, setActiveCase } = caseState;
const { mountCasesPage, renderCases } = casesPage;
const { mountEvidencePage, renderEvidence } = evidencePage;
const { mountInvestigationPage, renderInvestigation } = investigationPage;
const { renderManageTabs, renderNavigation } = navigation;

test("primary navigation is Ask and Manage with Cases and Files tabs", () => {
  const primaryNavigation = new FakeElement("primary-navigation");
  renderNavigation(primaryNavigation);
  assert.match(primaryNavigation.innerHTML, /href="#ask"[^>]*data-page="ask"/);
  assert.match(primaryNavigation.innerHTML, /href="#manage"[^>]*data-page="manage"/);
  assert.doesNotMatch(primaryNavigation.innerHTML, /Dashboard|Settings|Reports/);

  const manageTabs = renderManageTabs("evidence");
  assert.match(manageTabs, />Cases<\/a>/);
  assert.match(manageTabs, />Files in this case<\/a>/);
  assert.match(manageTabs, />Case Alpha report \(advanced\)<\/a>/);
});

function createCase(caseId, name) {
  return {
    case_id: caseId,
    name,
    description: `${name} description`,
    status: "open",
    created_at: "2026-01-01T12:00:00Z",
    updated_at: "2026-01-02T12:00:00Z",
  };
}

function installCaseStateDocument() {
  const activeCaseIndicator = new FakeElement("active-case-indicator");
  const activeCaseName = new FakeElement("active-case-name");
  const notifications = new FakeElement("notifications");
  document.setElements({
    "active-case-indicator": activeCaseIndicator,
    "active-case-name": activeCaseName,
    notifications,
  });
  return { activeCaseIndicator, activeCaseName, notifications };
}

function createForm(id, fields) {
  const form = new FakeElement(id);
  form.elements = {
    namedItem(name) {
      return fields[name];
    },
  };
  return form;
}

function actionTarget(action, dataset = {}) {
  const target = new FakeElement();
  target.dataset = { action, ...dataset };
  return target;
}

async function flushPromises() {
  await new Promise((resolve) => setImmediate(resolve));
  await new Promise((resolve) => setImmediate(resolve));
}

test("Cases lists records, creates a case, and selects it as active", async (t) => {
  clearActiveCase({ notify: false });
  installCaseStateDocument();
  const listRegion = new FakeElement("case-list-region");
  const caseCount = new FakeElement("case-list-count");
  const detailsRegion = new FakeElement("case-details-region");
  const createDialog = new FakeElement("create-case-dialog");
  const deleteDialog = new FakeElement("delete-case-dialog");
  const confirmDelete = new FakeElement("confirm-delete-case");
  const nameInput = new FakeElement("case-name");
  const descriptionInput = new FakeElement("case-description");
  const createButton = new FakeElement("create-case-submit");
  const createFeedback = new FakeElement("create-case-feedback");
  document.setElements({
    ...Object.fromEntries(document.elements),
    "case-list-region": listRegion,
    "case-list-count": caseCount,
    "case-details-region": detailsRegion,
    "create-case-dialog": createDialog,
    "delete-case-dialog": deleteDialog,
    "confirm-delete-case": confirmDelete,
    "case-name": nameInput,
    "case-description": descriptionInput,
    "create-case-submit": createButton,
    "create-case-feedback": createFeedback,
    "delete-case-name": new FakeElement("delete-case-name"),
    "delete-case-feedback": new FakeElement("delete-case-feedback"),
  });

  const initialCases = [createCase("case-a", "Case A"), createCase("case-b", "Case B")];
  let caseRecords = [...initialCases];
  let createdPayload;
  const originalListCases = api.listCases;
  const originalCreateCase = api.createCase;
  api.listCases = async () => caseRecords;
  api.createCase = async (payload) => {
    createdPayload = payload;
    const created = createCase("case-c", payload.name);
    created.description = payload.description;
    caseRecords = [...caseRecords, created];
    return created;
  };

  const container = new FakeContainer();
  const cleanup = mountCasesPage(container);
  t.after(() => {
    cleanup();
    api.listCases = originalListCases;
    api.createCase = originalCreateCase;
  });

  await waitFor(() => caseCount.textContent === "2 cases");
  assert.match(renderCases(), /Create a case/);
  assert.match(listRegion.innerHTML, /Case A/);
  assert.match(listRegion.innerHTML, /Case B/);

  await container.emit("click", actionTarget("select-case", { caseId: "case-b" }));
  assert.equal(getActiveCase()?.case_id, "case-b");
  assert.match(detailsRegion.innerHTML, /Case B/);

  await container.emit("click", actionTarget("open-create"));
  assert.equal(createDialog.open, true);
  nameInput.value = "Case C";
  descriptionInput.value = "Created by the workflow test";
  const createForm = createFormElement(nameInput, descriptionInput);
  await container.emit("submit", createForm);
  await waitFor(() => caseCount.textContent === "3 cases");

  assert.deepEqual(createdPayload, {
    name: "Case C",
    description: "Created by the workflow test",
  });
  assert.equal(getActiveCase()?.case_id, "case-c");
  assert.match(listRegion.innerHTML, /Case C/);
  assert.equal(createDialog.open, false);
});

function createFormElement(nameInput, descriptionInput) {
  return createForm("create-case-form", { name: nameInput, description: descriptionInput });
}

function createEvidenceRecord(caseId, evidenceId, filename) {
  return {
    case_id: caseId,
    evidence_id: evidenceId,
    original_filename: filename,
    stored_path: `${caseId}/${evidenceId}/original.csv`,
    file_format: "CSV",
    sha256_hash: "a".repeat(64),
    file_size: 38,
    uploaded_at: "2026-01-03T12:00:00Z",
    processing_status: "processed",
    parsing_error: null,
  };
}

test("Evidence uploads to the active case and refreshes its evidence listing", async (t) => {
  clearActiveCase({ notify: false });
  installCaseStateDocument();
  const feedback = new FakeElement("upload-feedback");
  const uploadButton = new FakeElement("upload-evidence-submit");
  const selectedFiles = new FakeElement("selected-files");
  document.setElements({
    ...Object.fromEntries(document.elements),
    "upload-feedback": feedback,
    "upload-evidence-submit": uploadButton,
    "selected-files": selectedFiles,
  });

  const activeCase = createCase("case-evidence", "Evidence Case");
  setActiveCase(activeCase);
  const listedRecords = [createEvidenceRecord(activeCase.case_id, "evidence-1", "first.csv")];
  const originalGetCase = api.getCase;
  const originalListEvidence = api.listEvidence;
  const originalUploadEvidence = api.uploadEvidence;
  const uploadRequests = [];
  let listCalls = 0;
  api.getCase = async () => activeCase;
  api.listEvidence = async () => {
    listCalls += 1;
    return listedRecords;
  };
  api.uploadEvidence = async (caseId, files) => {
    uploadRequests.push({ caseId, files });
    const uploaded = files.map((file, index) => (
      createEvidenceRecord(caseId, `evidence-${index + 2}`, file.name)
    ));
    listedRecords.push(...uploaded);
    return uploaded;
  };

  const workspace = new FakeElement("evidence-workspace");
  const container = new FakeContainer(new Map([["#evidence-workspace", workspace]]));
  const cleanup = mountEvidencePage(container);
  t.after(() => {
    cleanup();
    api.getCase = originalGetCase;
    api.listEvidence = originalListEvidence;
    api.uploadEvidence = originalUploadEvidence;
  });

  await waitFor(() => workspace.innerHTML.includes("first.csv"));
  assert.match(workspace.innerHTML, /1 file belonging to this case/);

  const files = [
    { name: "second.csv", size: 50 },
    { name: "third.csv", size: 70 },
  ];
  const uploadForm = createForm("evidence-upload-form", {
    files: { files },
  });
  uploadForm.dataset.caseId = activeCase.case_id;
  await container.emit("submit", uploadForm);
  await waitFor(() => listCalls >= 2 && workspace.innerHTML.includes("third.csv"));

  assert.equal(uploadRequests.length, 1);
  assert.equal(uploadRequests[0].caseId, activeCase.case_id);
  assert.deepEqual(uploadRequests[0].files, files);
  assert.match(workspace.innerHTML, /3 files belonging to this case/);
});

function createFinding(evidenceId, record) {
  return {
    evidence_id: evidenceId,
    uploaded_evidence_ids: ["uploaded-evidence"],
    source_filename: "evidence.csv",
    source_record_reference: "line:2",
    source_references: [{
      uploaded_evidence_id: "uploaded-evidence",
      record_id: "record-1",
      filename: "evidence.csv",
      source_reference: "line:2",
    }],
    row_number: 2,
    record,
    relevance_score: 0.75,
    retrieval_role: "retrieved",
    expanded_from: null,
    expanded_from_sources: [],
    relationship: null,
  };
}

function createInvestigationResponse(caseId, evidenceId, record) {
  return {
    question: "Find the record",
    case_id: caseId,
    requested_mode: "tfidf",
    retrieval_mode: "tfidf",
    top_k: 5,
    expand_graph: true,
    processing_status: "completed",
    semantic_available: false,
    retrieved_evidence: [createFinding(evidenceId, record)],
    errors: [],
    warnings: [],
    validation: { valid: true },
    limitation: "Scores are not probabilities.",
    answer: {
      answer: `The record was found [${evidenceId}].`,
      valid: true,
      cited_ids: [evidenceId],
      invalid_cited_ids: [],
      available: true,
      warning: null,
      limitation: "Verify the cited record.",
      model: "fake-model",
    },
  };
}

function createInvestigationForm(caseId) {
  const question = new FakeElement("investigation-question");
  question.value = "Find the record";
  const topK = new FakeElement("investigation-top-k");
  topK.value = "5";
  const retrievalMode = new FakeElement("retrieval-mode");
  retrievalMode.value = "hybrid";
  const expandGraph = new FakeElement("expand-graph");
  expandGraph.checked = true;
  const submitButton = new FakeElement("investigation-submit");
  const form = createForm("investigation-form", {
    question,
    top_k: topK,
    retrieval_mode: retrievalMode,
    expand_graph: expandGraph,
  });
  form.dataset.caseId = caseId;
  form.querySelector = (selector) => (
    selector === "#investigation-submit" ? submitButton : null
  );
  return { form, question, topK, retrievalMode, expandGraph, submitButton };
}

function textContentTree(element) {
  return [
    element.textContent,
    ...(element.children || []).map(textContentTree),
  ].join("");
}

test("Ask submits generated-answer inputs and renders untrusted evidence as text", async (t) => {
  clearActiveCase({ notify: false });
  installCaseStateDocument();
  const activeCase = createCase("case-investigation", "Investigation Case");
  setActiveCase(activeCase);
  const workspace = new FakeElement("investigation-workspace");
  workspace.children = [];
  const results = new FakeElement("investigation-results");
  const casePicker = new FakeElement("ask-case-select");
  const container = new FakeContainer(new Map([
    ["#investigation-workspace", workspace],
    ["#investigation-results", results],
    ["#ask-case-select", casePicker],
  ]));
  const record = { details: "<img src=x onerror=alert(1)>" };
  let request;
  const originalInvestigate = api.investigateCase;
  const originalListCases = api.listCases;
  const originalListEvidence = api.listEvidence;
  api.listCases = async () => [activeCase];
  api.listEvidence = async () => [{ evidence_id: "uploaded-evidence" }];
  api.investigateCase = async (caseId, payload) => {
    request = { caseId, payload };
    return createInvestigationResponse(caseId, "E-FIND-001", record);
  };

  const cleanup = mountInvestigationPage(container);
  t.after(() => {
    cleanup();
    api.investigateCase = originalInvestigate;
    api.listCases = originalListCases;
    api.listEvidence = originalListEvidence;
  });
  await waitFor(() => workspace.children.some((element) => element.id === "investigation-form"));
  const { form } = createInvestigationForm(activeCase.case_id);
  await container.emit("submit", form);
  await waitFor(() => textContentTree(results).includes("The record was found"));

  assert.deepEqual(request, {
    caseId: activeCase.case_id,
    payload: {
      question: "Find the record",
      retrieval_mode: "hybrid",
      top_k: 5,
      expand_graph: true,
      generate_answer: true,
    },
  });
  assert.match(textContentTree(results), /evidence\.csv/);
  assert.match(textContentTree(results), /Row 2/);
  assert.match(textContentTree(results), /<img src=x onerror=alert\(1\)>/);
  assert.doesNotMatch(results.innerHTML, /<img src=x onerror=alert\(1\)>/);
  assert.match(textContentTree(results), /Citations found in the evidence/);
});

test("Investigation discards a response after the active case changes", async (t) => {
  clearActiveCase({ notify: false });
  installCaseStateDocument();
  const firstCase = createCase("case-first", "First Case");
  const nextCase = createCase("case-next", "Next Case");
  setActiveCase(firstCase);
  const workspace = new FakeElement("investigation-workspace");
  workspace.children = [];
  const results = new FakeElement("investigation-results");
  const casePicker = new FakeElement("ask-case-select");
  const container = new FakeContainer(new Map([
    ["#investigation-workspace", workspace],
    ["#investigation-results", results],
    ["#ask-case-select", casePicker],
  ]));

  let resolveInvestigation;
  let requestedCaseId;
  const originalInvestigate = api.investigateCase;
  const originalListCases = api.listCases;
  const originalListEvidence = api.listEvidence;
  api.listCases = async () => [firstCase, nextCase];
  api.listEvidence = async () => [{ evidence_id: "uploaded-evidence" }];
  api.investigateCase = (caseId) => {
    requestedCaseId = caseId;
    return new Promise((resolve) => {
      resolveInvestigation = resolve;
    });
  };
  const cleanup = mountInvestigationPage(container);
  t.after(() => {
    cleanup();
    api.investigateCase = originalInvestigate;
    api.listCases = originalListCases;
    api.listEvidence = originalListEvidence;
  });

  await waitFor(() => workspace.children.some((element) => element.id === "investigation-form"));
  const { form } = createInvestigationForm(firstCase.case_id);
  await container.emit("submit", form);
  await waitFor(() => typeof resolveInvestigation === "function");
  assert.equal(requestedCaseId, firstCase.case_id);

  setActiveCase(nextCase);
  results.innerHTML = "READY FOR NEXT CASE";
  resolveInvestigation(createInvestigationResponse(
    firstCase.case_id,
    "stale-finding",
    { details: "stale case evidence" },
  ));
  await flushPromises();

  assert.equal(getActiveCase()?.case_id, nextCase.case_id);
  assert.equal(results.innerHTML, "READY FOR NEXT CASE");
  assert.doesNotMatch(results.innerHTML, /stale-finding|stale case evidence/);
});
