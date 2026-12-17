import { api } from "../api.js";
import { clearActiveCase, getActiveCase, setActiveCase } from "../case-state.js";
import { renderManageTabs } from "../navigation.js";
import { notify } from "../notifications.js";
import { escapeHtml, renderErrorState, renderLoadingState } from "../ui.js";

let caseRecords = [];
let selectedCase = null;
let pendingDeleteCase = null;
let refreshSequence = 0;
let pageIsMounted = false;

function displayDate(value) {
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? String(value ?? "—") : date.toLocaleString();
}

function renderCaseList() {
  if (caseRecords.length === 0) {
    return `
      <div class="empty-state compact-empty" role="status">
        <p class="eyebrow">NO CASES</p>
        <h2>No cases have been created</h2>
        <p>Create a case to begin organizing files.</p>
        <button class="button button-primary" type="button" data-action="open-create">Create case</button>
      </div>
    `;
  }

  const activeCaseId = getActiveCase()?.case_id;
  return `
    <div class="case-record-list">
      ${caseRecords.map((record) => {
        const isActive = record.case_id === activeCaseId;
        return `
          <article class="case-record${isActive ? " is-active" : ""}">
            <div>
              <span class="case-record-name">${escapeHtml(record.name)}</span>
              <span class="case-record-meta">${escapeHtml(record.case_id)}</span>
              <span class="case-record-meta">${escapeHtml(record.status)} · Updated ${escapeHtml(displayDate(record.updated_at))}</span>
            </div>
            <div class="case-record-actions">
              ${isActive ? '<span class="state-chip active-case-tag">Active case</span>' : ""}
              <button
                class="button${isActive ? "" : " button-primary"}"
                type="button"
                data-action="select-case"
                data-case-id="${escapeHtml(record.case_id)}"
              >${isActive ? "Open details" : "Select case"}</button>
            </div>
          </article>
        `;
      }).join("")}
    </div>
  `;
}

function renderCaseDetails(record) {
  if (!record) {
    return `
      <div class="empty-state compact-empty" role="status">
        <p class="eyebrow">CASE DETAILS</p>
        <h2>Select a case to open it</h2>
        <p>Choose a case from the list to view its details.</p>
      </div>
    `;
  }

  return `
    <div class="panel-heading">
      <div>
        <h2 id="case-details-heading">${escapeHtml(record.name)}</h2>
        <p>Case metadata from the local API</p>
      </div>
      <span class="state-chip active-case-tag">Active case</span>
    </div>
    <dl class="case-detail-grid">
      <div class="detail-wide">
        <dt>Description</dt>
        <dd>${escapeHtml(record.description || "No description provided.")}</dd>
      </div>
      <div>
        <dt>Status</dt>
        <dd>${escapeHtml(record.status)}</dd>
      </div>
      <div>
        <dt>Case ID</dt>
        <dd>${escapeHtml(record.case_id)}</dd>
      </div>
      <div>
        <dt>Created</dt>
        <dd>${escapeHtml(displayDate(record.created_at))}</dd>
      </div>
      <div>
        <dt>Last updated</dt>
        <dd>${escapeHtml(displayDate(record.updated_at))}</dd>
      </div>
    </dl>
    <div class="case-detail-actions">
      <a class="button button-primary" href="#evidence">Open files</a>
      <button class="button button-danger" type="button" data-action="open-delete">Delete case</button>
    </div>
  `;
}

export function renderCases() {
  return `
    ${renderManageTabs("cases")}
    <header class="page-heading">
      <div>
        <p class="eyebrow">CASE MANAGEMENT</p>
        <h1>Manage cases</h1>
        <p>Create, select, and review local investigation cases.</p>
      </div>
      <div class="page-actions">
        <button class="button" type="button" data-action="refresh-cases">Refresh</button>
        <button class="button button-primary" type="button" data-action="open-create">New case</button>
      </div>
    </header>

    <div class="cases-layout">
      <section class="panel" aria-labelledby="case-list-heading">
        <div class="panel-heading">
          <div>
            <h2 id="case-list-heading">All cases</h2>
            <p id="case-list-count">Loading cases</p>
          </div>
        </div>
        <div id="case-list-region">${renderLoadingState("Loading cases from the local API.")}</div>
      </section>

      <section class="panel" id="case-details-region" aria-labelledby="case-details-heading">
        ${renderCaseDetails(null)}
      </section>
    </div>

    <dialog class="modal-dialog" id="create-case-dialog" aria-labelledby="create-case-title">
      <div class="modal-content">
        <div class="modal-heading">
          <div>
            <h2 id="create-case-title">Create a case</h2>
            <p>Case information is stored in the local TraceGraph database.</p>
          </div>
          <button class="modal-close" type="button" data-action="close-create" aria-label="Close dialog">&times;</button>
        </div>
        <form id="create-case-form">
          <div class="field-grid">
            <label class="field-label" for="case-name">
              Case name
              <input class="text-field" id="case-name" name="name" type="text" required maxlength="200" autocomplete="off">
            </label>
            <label class="field-label" for="case-description">
              Description <small>Optional · maximum 2,000 characters</small>
              <textarea class="text-area" id="case-description" name="description" maxlength="2000"></textarea>
            </label>
            <p class="form-feedback" id="create-case-feedback" aria-live="polite"></p>
          </div>
          <div class="modal-footer">
            <button class="button" type="button" data-action="close-create">Cancel</button>
            <button class="button button-primary" id="create-case-submit" type="submit">Create case</button>
          </div>
        </form>
      </div>
    </dialog>

    <dialog class="modal-dialog" id="delete-case-dialog" aria-labelledby="delete-case-title">
      <div class="modal-content">
        <div class="modal-heading">
          <div>
            <h2 id="delete-case-title">Delete case?</h2>
            <p id="delete-case-name"></p>
          </div>
          <button class="modal-close" type="button" data-action="close-delete" aria-label="Close dialog">&times;</button>
        </div>
        <div class="destructive-notice">
          This permanently deletes the case, its file details, and every saved file belonging to it.
        </div>
        <p class="form-feedback" id="delete-case-feedback" aria-live="polite"></p>
        <div class="modal-footer">
          <button class="button" type="button" data-action="close-delete">Cancel</button>
          <button class="button button-danger" id="confirm-delete-case" type="button">Delete case and evidence</button>
        </div>
      </div>
    </dialog>
  `;
}

function showCaseDetails(caseId) {
  selectedCase = caseRecords.find((record) => record.case_id === caseId) || null;
  document.getElementById("case-details-region").innerHTML = renderCaseDetails(selectedCase);
}

async function refreshCases(selectCaseId = null) {
  const requestId = ++refreshSequence;
  const listRegion = document.getElementById("case-list-region");
  const count = document.getElementById("case-list-count");
  listRegion.innerHTML = renderLoadingState("Loading cases from the local API.");
  count.textContent = "Loading cases";

  try {
    const records = await api.listCases();
    if (!pageIsMounted || requestId !== refreshSequence) {
      return;
    }
    if (!Array.isArray(records)) {
      throw new Error("The API returned an invalid case list.");
    }

    caseRecords = records;
    const activeCase = getActiveCase();
    if (activeCase && !caseRecords.some((record) => record.case_id === activeCase.case_id)) {
      clearActiveCase();
      notify("The previously active case no longer exists. Active case selection was cleared.", "warning");
    }

    const requested = selectCaseId
      ? caseRecords.find((record) => record.case_id === selectCaseId)
      : null;
    if (requested) {
      setActiveCase(requested);
    }
    const currentActive = getActiveCase();
    selectedCase = caseRecords.find((record) => record.case_id === currentActive?.case_id) || null;

    count.textContent = `${caseRecords.length} ${caseRecords.length === 1 ? "case" : "cases"}`;
    listRegion.innerHTML = renderCaseList();
    document.getElementById("case-details-region").innerHTML = renderCaseDetails(selectedCase);
  } catch (error) {
    if (!pageIsMounted || requestId !== refreshSequence) {
      return;
    }
    count.textContent = "Cases could not be loaded";
    listRegion.innerHTML = `
      ${renderErrorState("Could not load cases", `${error.message} Check the connection and try again.`)}
      <button class="button retry-button" type="button" data-action="refresh-cases">Try again</button>
    `;
  }
}

function openCreateDialog() {
  const dialog = document.getElementById("create-case-dialog");
  const feedback = document.getElementById("create-case-feedback");
  feedback.textContent = "";
  feedback.classList.remove("feedback-error");
  dialog.showModal();
  document.getElementById("case-name").focus();
}

function openDeleteDialog() {
  if (!selectedCase) {
    notify("Select a case before deleting it.", "error");
    return;
  }
  pendingDeleteCase = selectedCase;
  document.getElementById("delete-case-name").textContent = selectedCase.name;
  document.getElementById("delete-case-feedback").textContent = "";
  document.getElementById("delete-case-dialog").showModal();
}

async function submitCreateCase(event) {
  event.preventDefault();
  const form = event.target;
  const nameInput = form.elements.namedItem("name");
  const descriptionInput = form.elements.namedItem("description");
  const submitButton = document.getElementById("create-case-submit");
  const feedback = document.getElementById("create-case-feedback");

  nameInput.setCustomValidity(nameInput.value.trim() ? "" : "Enter a case name.");
  if (!form.reportValidity()) {
    return;
  }

  submitButton.disabled = true;
  submitButton.textContent = "Creating…";
  feedback.textContent = "";
  feedback.classList.remove("feedback-error");
  try {
    const created = await api.createCase({
      name: nameInput.value.trim(),
      description: descriptionInput.value.trim() || null,
    });
    document.getElementById("create-case-dialog").close();
    form.reset();
    setActiveCase(created);
    notify(`Case "${created.name}" created and selected.`);
    await refreshCases(created.case_id);
  } catch (error) {
    feedback.textContent = `${error.message} Check the case details and try again.`;
    feedback.classList.add("feedback-error");
    notify(error.message, "error");
  } finally {
    submitButton.disabled = false;
    submitButton.textContent = "Create case";
  }
}

async function confirmDeleteCase() {
  if (!pendingDeleteCase) {
    return;
  }

  const target = pendingDeleteCase;
  const button = document.getElementById("confirm-delete-case");
  const feedback = document.getElementById("delete-case-feedback");
  button.disabled = true;
  button.textContent = "Deleting…";
  feedback.textContent = "";
  feedback.classList.remove("feedback-error");

  try {
    await api.deleteCase(target.case_id);
    if (getActiveCase()?.case_id === target.case_id) {
      clearActiveCase();
    }
    document.getElementById("delete-case-dialog").close();
    pendingDeleteCase = null;
    notify(`Case "${target.name}" and its stored evidence were deleted.`);
    await refreshCases();
  } catch (error) {
    feedback.textContent = `${error.message} Check the connection and try again.`;
    feedback.classList.add("feedback-error");
    notify(error.message, "error");
  } finally {
    button.disabled = false;
    button.textContent = "Delete case and evidence";
  }
}

export function mountCasesPage(container) {
  pageIsMounted = true;
  refreshSequence += 1;
  const handleClick = (event) => {
    const button = event.target.closest("[data-action]");
    if (!button) {
      return;
    }

    switch (button.dataset.action) {
      case "open-create":
        openCreateDialog();
        break;
      case "close-create":
        document.getElementById("create-case-dialog").close();
        break;
      case "refresh-cases":
        refreshCases();
        break;
      case "select-case": {
        const record = caseRecords.find((item) => item.case_id === button.dataset.caseId);
        if (!record) {
          notify("That case is no longer available. Refresh the case list and choose a case.", "error");
          return;
        }
        setActiveCase(record);
        showCaseDetails(record.case_id);
        const listRegion = document.getElementById("case-list-region");
        listRegion.innerHTML = renderCaseList();
        notify(`Active case set to "${record.name}".`);
        break;
      }
      case "open-delete":
        openDeleteDialog();
        break;
      case "close-delete":
        document.getElementById("delete-case-dialog").close();
        pendingDeleteCase = null;
        break;
      default:
        break;
    }
  };
  const handleSubmit = (event) => {
    if (event.target.id === "create-case-form") {
      submitCreateCase(event);
    }
  };

  container.addEventListener("click", handleClick);
  container.addEventListener("submit", handleSubmit);
  document.getElementById("confirm-delete-case").addEventListener("click", confirmDeleteCase);
  refreshCases();

  return () => {
    pageIsMounted = false;
    refreshSequence += 1;
    container.removeEventListener("click", handleClick);
    container.removeEventListener("submit", handleSubmit);
    document.getElementById("confirm-delete-case")?.removeEventListener("click", confirmDeleteCase);
  };
}
