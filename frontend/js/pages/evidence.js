import { api, ApiError } from "../api.js";
import { clearActiveCase, getActiveCase, setActiveCase } from "../case-state.js";
import { notify } from "../notifications.js";
import { escapeHtml, renderErrorState, renderLoadingState } from "../ui.js";

const supportedExtensions = new Set([
  ".csv", ".tsv", ".txt", ".log", ".json", ".jsonl", ".pdf", ".eml",
  ".sqlite", ".sqlite3", ".db", ".evtx", ".pcap", ".pcapng",
]);
const maximumFilesPerUpload = 10;

function displayDate(value) {
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? String(value ?? "—") : date.toLocaleString();
}

function formatFileSize(value) {
  const bytes = Number(value);
  if (!Number.isFinite(bytes) || bytes < 0) {
    return "Unknown size";
  }
  if (bytes < 1024) {
    return `${bytes} B`;
  }
  if (bytes < 1024 * 1024) {
    return `${(bytes / 1024).toFixed(1)} KB`;
  }
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}

function displayFormat(record) {
  const fileName = String(record.original_filename || "");
  const extensionIndex = fileName.lastIndexOf(".");
  const extension = extensionIndex > 0 ? fileName.slice(extensionIndex).toUpperCase() : "";
  const parserFormat = String(record.file_format || "Unknown").toUpperCase();
  return extension && extension !== `.${parserFormat}` ? `${parserFormat} (${extension})` : parserFormat;
}

function renderNoCaseState(message = "Select a case to view its evidence.") {
  return `
    <section class="empty-state" aria-labelledby="evidence-no-case-title">
      <p class="eyebrow">CASE REQUIRED</p>
      <h2 id="evidence-no-case-title">No active case selected</h2>
      <p>${escapeHtml(message)}</p>
      <a class="button button-primary" href="#cases">Open case management</a>
    </section>
  `;
}

function renderEvidenceRows(records) {
  if (records.length === 0) {
    return `
      <div class="empty-state compact-empty" role="status">
        <p class="eyebrow">NO EVIDENCE FILES</p>
        <h2>This case has no uploaded evidence</h2>
        <p>Choose one or more files above to add evidence to this case.</p>
      </div>
    `;
  }

  return `
    <div class="evidence-table-wrap">
      <table class="evidence-table">
        <thead>
          <tr>
            <th scope="col">Evidence file</th>
            <th scope="col">Format</th>
            <th scope="col">Size</th>
            <th scope="col">SHA-256</th>
            <th scope="col">Uploaded</th>
            <th scope="col">Processing</th>
            <th scope="col">Actions</th>
          </tr>
        </thead>
        <tbody>
          ${records.map((record) => {
            const statusClass = record.processing_status === "processed"
              ? "status-processed"
              : record.processing_status === "partial"
                ? "status-partial"
                : "";
            return `
              <tr>
                <td>
                  <span class="evidence-filename">${escapeHtml(record.original_filename)}</span>
                  <span class="evidence-id">${escapeHtml(record.evidence_id)}</span>
                </td>
                <td>${escapeHtml(displayFormat(record))}</td>
                <td>${escapeHtml(formatFileSize(record.file_size))}</td>
                <td><code class="hash-value">${escapeHtml(record.sha256_hash)}</code></td>
                <td><time datetime="${escapeHtml(record.uploaded_at)}">${escapeHtml(displayDate(record.uploaded_at))}</time></td>
                <td>
                  <span class="processing-status ${statusClass}">${escapeHtml(record.processing_status)}</span>
                  ${record.parsing_error ? `<div class="parsing-error">${escapeHtml(record.parsing_error)}</div>` : ""}
                </td>
                <td>
                  <div class="evidence-actions">
                    <button class="button" type="button" data-action="evidence-details" data-evidence-id="${escapeHtml(record.evidence_id)}">Details</button>
                    <button class="button" type="button" data-action="download-evidence" data-evidence-id="${escapeHtml(record.evidence_id)}">Download</button>
                  </div>
                </td>
              </tr>
            `;
          }).join("")}
        </tbody>
      </table>
    </div>
  `;
}

function renderEvidenceWorkspace(caseRecord, records) {
  return `
    <div class="selected-case-summary">
      <div>
        <span class="eyebrow">ACTIVE CASE</span>
        <strong>${escapeHtml(caseRecord.name)}</strong>
        <code>${escapeHtml(caseRecord.case_id)}</code>
      </div>
      <a class="button" href="#cases">Switch case</a>
    </div>

    <section class="panel upload-panel" aria-labelledby="upload-evidence-heading">
      <div class="panel-heading">
        <div>
          <h2 id="upload-evidence-heading">Upload evidence</h2>
          <p>Up to ${maximumFilesPerUpload} files per request. The server enforces the configured size limit.</p>
          <p>CSV, TSV, TXT, LOG, JSON, JSONL, PDF, EML, SQLite, EVTX, PCAP, and PCAPNG.</p>
        </div>
      </div>
      <form id="evidence-upload-form" data-case-id="${escapeHtml(caseRecord.case_id)}">
        <div class="upload-controls">
          <label class="field-label upload-file-field" for="evidence-files">
            Select evidence files
            <input
              id="evidence-files"
              name="files"
              type="file"
              multiple
              accept=".csv,.tsv,.txt,.log,.json,.jsonl,.pdf,.eml,.sqlite,.sqlite3,.db,.evtx,.pcap,.pcapng"
            >
            <span class="selected-files" id="selected-files" aria-live="polite">No files selected</span>
          </label>
          <button class="button button-primary" id="upload-evidence-submit" type="submit" disabled>Upload files</button>
        </div>
        <p class="form-feedback" id="upload-feedback" role="status" aria-live="polite"></p>
      </form>
    </section>

    <section class="panel" aria-labelledby="evidence-list-heading">
      <div class="panel-heading">
        <div>
          <h2 id="evidence-list-heading">Evidence files</h2>
          <p>${records.length} ${records.length === 1 ? "file" : "files"} belonging to this case</p>
        </div>
        <button class="button" type="button" data-action="refresh-evidence">Refresh</button>
      </div>
      ${renderEvidenceRows(records)}
    </section>
  `;
}

function renderMetadata(metadata) {
  const fields = [
    ["Evidence ID", metadata.evidence_id],
    ["Case ID", metadata.case_id],
    ["Original filename", metadata.original_filename],
    ["Stored path", metadata.stored_path],
    ["Format", metadata.file_format],
    ["File size (bytes)", metadata.file_size],
    ["SHA-256", metadata.sha256_hash],
    ["Uploaded at", metadata.uploaded_at],
    ["Processing status", metadata.processing_status],
    ["Parsing error", metadata.parsing_error || "None recorded"],
  ];

  return `
    <dl class="evidence-metadata-grid">
      ${fields.map(([label, value]) => `
        <div${label === "Parsing error" || label === "SHA-256" || label === "Stored path" ? ' class="metadata-wide"' : ""}>
          <dt>${escapeHtml(label)}</dt>
          <dd>${escapeHtml(value)}</dd>
        </div>
      `).join("")}
    </dl>
  `;
}

function renderEvidencePage() {
  return `
    <header class="page-heading">
      <div>
        <p class="eyebrow">EVIDENCE MANAGEMENT</p>
        <h1>Evidence</h1>
        <p>Upload and review original evidence files within the active case.</p>
      </div>
    </header>
    <div id="evidence-workspace">${renderLoadingState("Loading evidence for the active case.")}</div>
    <dialog class="modal-dialog metadata-dialog" id="evidence-metadata-dialog" aria-labelledby="evidence-metadata-title">
      <div class="modal-content">
        <div class="modal-heading">
          <div>
            <h2 id="evidence-metadata-title">Evidence metadata</h2>
            <p>Metadata returned by the local evidence API.</p>
          </div>
          <button class="modal-close" type="button" data-action="close-metadata" aria-label="Close dialog">&times;</button>
        </div>
        <div id="evidence-metadata-content"></div>
      </div>
    </dialog>
  `;
}

async function loadEvidence(container, state) {
  const requestId = ++state.requestSequence;
  const workspace = container.querySelector("#evidence-workspace");
  const selectedCase = getActiveCase();

  if (!selectedCase) {
    workspace.innerHTML = renderNoCaseState();
    return;
  }

  workspace.innerHTML = renderLoadingState(`Loading evidence for ${selectedCase.name}.`);
  try {
    const caseRecord = await api.getCase(selectedCase.case_id);
    if (!isCurrentRequest(container, state, requestId, selectedCase.case_id)) {
      return;
    }
    if (caseRecord.case_id !== selectedCase.case_id) {
      throw new Error("The API returned a different case than the active selection.");
    }
    setActiveCase(caseRecord);

    const records = await api.listEvidence(selectedCase.case_id);
    if (!isCurrentRequest(container, state, requestId, selectedCase.case_id)) {
      return;
    }
    if (!Array.isArray(records) || records.some((record) => record.case_id !== selectedCase.case_id)) {
      throw new Error("The API returned evidence outside the selected case. No records were displayed.");
    }

    state.caseRecord = caseRecord;
    state.records = records;
    workspace.innerHTML = renderEvidenceWorkspace(caseRecord, records);
  } catch (error) {
    if (!isCurrentRequest(container, state, requestId, selectedCase.case_id)) {
      return;
    }
    if (error instanceof ApiError && error.status === 404) {
      clearActiveCase({ notify: false });
      workspace.innerHTML = renderNoCaseState("The selected case no longer exists. Choose another case before viewing evidence.");
      return;
    }
    workspace.innerHTML = `
      ${renderErrorState("Could not load evidence", error.message)}
      <button class="button retry-button" type="button" data-action="refresh-evidence">Try again</button>
    `;
  }
}

function isCurrentRequest(container, state, requestId, caseId) {
  return state.pageIsMounted
    && requestId === state.requestSequence
    && container.isConnected
    && getActiveCase()?.case_id === caseId;
}

function setUploadFeedback(message, isError = false) {
  const feedback = document.getElementById("upload-feedback");
  if (feedback) {
    feedback.textContent = message;
    feedback.classList.toggle("feedback-error", isError);
  }
}

async function submitEvidenceUpload(event, container, state) {
  event.preventDefault();
  const form = event.target;
  const caseId = form.dataset.caseId;
  const activeCase = getActiveCase();
  const input = form.elements.namedItem("files");
  const files = Array.from(input.files || []);

  if (!activeCase || activeCase.case_id !== caseId) {
    setUploadFeedback("The active case changed. Refresh the evidence view before uploading.", true);
    return;
  }
  if (files.length === 0) {
    setUploadFeedback("Choose at least one evidence file.", true);
    return;
  }
  if (files.length > maximumFilesPerUpload) {
    setUploadFeedback(`Choose no more than ${maximumFilesPerUpload} files per upload.`, true);
    return;
  }

  const unsupported = files.find((file) => {
    const extensionIndex = file.name.lastIndexOf(".");
    const extension = extensionIndex > 0 ? file.name.slice(extensionIndex).toLowerCase() : "";
    return !supportedExtensions.has(extension);
  });
  if (unsupported) {
    setUploadFeedback(
      `${unsupported.name} is not a supported format. Supported formats: ${[...supportedExtensions].join(", ")}.`,
      true,
    );
    return;
  }

  const submitButton = document.getElementById("upload-evidence-submit");
  submitButton.disabled = true;
  submitButton.textContent = "Uploading…";
  setUploadFeedback(`Uploading ${files.length} ${files.length === 1 ? "file" : "files"} to ${activeCase.name}…`);
  try {
    const uploaded = await api.uploadEvidence(caseId, files);
    if (!Array.isArray(uploaded) || uploaded.some((record) => record.case_id !== caseId)) {
      throw new Error("The API response did not match the selected case. Verify the evidence list before continuing.");
    }

    const partialCount = uploaded.filter((record) => record.processing_status === "partial").length;
    notify(
      `Uploaded ${uploaded.length} ${uploaded.length === 1 ? "file" : "files"} to "${activeCase.name}".${partialCount ? ` ${partialCount} file(s) have parsing errors; review their status.` : ""}`,
      partialCount ? "warning" : "success",
    );

    if (getActiveCase()?.case_id === caseId && state.pageIsMounted) {
      form.reset();
      await loadEvidence(container, state);
    }
  } catch (error) {
    setUploadFeedback(error.message, true);
    notify(error.message, "error");
  } finally {
    if (submitButton.isConnected) {
      submitButton.disabled = false;
      submitButton.textContent = "Upload files";
    }
  }
}

async function showEvidenceMetadata(evidenceId) {
  const selectedCase = getActiveCase();
  if (!selectedCase) {
    notify("Select a case before viewing evidence metadata.", "error");
    return;
  }

  try {
    const metadata = await api.getEvidence(evidenceId);
    if (getActiveCase()?.case_id !== selectedCase.case_id) {
      return;
    }
    if (metadata.case_id !== selectedCase.case_id) {
      throw new Error("This evidence does not belong to the active case. Its metadata was not displayed.");
    }

    document.getElementById("evidence-metadata-title").textContent = metadata.original_filename;
    document.getElementById("evidence-metadata-content").innerHTML = renderMetadata(metadata);
    document.getElementById("evidence-metadata-dialog").showModal();
  } catch (error) {
    notify(error.message, "error");
  }
}

async function downloadEvidence(evidenceId, state) {
  const selectedCase = getActiveCase();
  if (!selectedCase) {
    notify("Select a case before downloading evidence.", "error");
    return;
  }

  const record = state.records.find((item) => item.evidence_id === evidenceId);
  if (!record || record.case_id !== selectedCase.case_id || state.caseRecord?.case_id !== selectedCase.case_id) {
    notify("This evidence is not part of the active case. Refresh the evidence list before downloading.", "error");
    return;
  }

  try {
    const blob = await api.downloadEvidence(evidenceId);
    if (getActiveCase()?.case_id !== selectedCase.case_id) {
      return;
    }
    const objectUrl = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = objectUrl;
    link.download = record.original_filename;
    document.body.append(link);
    link.click();
    link.remove();
    window.setTimeout(() => URL.revokeObjectURL(objectUrl), 1000);
    notify(`Download started for "${record.original_filename}".`);
  } catch (error) {
    notify(error.message, "error");
  }
}

export function renderEvidence() {
  return renderEvidencePage();
}

export function mountEvidencePage(container) {
  const state = {
    pageIsMounted: true,
    requestSequence: 0,
    caseRecord: null,
    records: [],
  };
  const handleCaseChange = () => loadEvidence(container, state);
  const handleClick = (event) => {
    const button = event.target.closest("[data-action]");
    if (!button) {
      return;
    }

    switch (button.dataset.action) {
      case "refresh-evidence":
        loadEvidence(container, state);
        break;
      case "evidence-details":
        showEvidenceMetadata(button.dataset.evidenceId);
        break;
      case "download-evidence":
        downloadEvidence(button.dataset.evidenceId, state);
        break;
      case "close-metadata":
        document.getElementById("evidence-metadata-dialog").close();
        break;
      default:
        break;
    }
  };
  const handleSubmit = (event) => {
    if (event.target.id === "evidence-upload-form") {
      submitEvidenceUpload(event, container, state);
    }
  };
  const handleChange = (event) => {
    if (event.target.id !== "evidence-files") {
      return;
    }
    const files = Array.from(event.target.files || []);
    const submitButton = document.getElementById("upload-evidence-submit");
    const selectedFiles = document.getElementById("selected-files");
    submitButton.disabled = files.length === 0;
    selectedFiles.textContent = files.length
      ? files.map((file) => `${file.name} (${formatFileSize(file.size)})`).join(", ")
      : "No files selected";
    setUploadFeedback("");
  };

  container.addEventListener("click", handleClick);
  container.addEventListener("submit", handleSubmit);
  container.addEventListener("change", handleChange);
  window.addEventListener("tracegraph:active-case-changed", handleCaseChange);
  loadEvidence(container, state);

  return () => {
    state.pageIsMounted = false;
    state.requestSequence += 1;
    container.removeEventListener("click", handleClick);
    container.removeEventListener("submit", handleSubmit);
    container.removeEventListener("change", handleChange);
    window.removeEventListener("tracegraph:active-case-changed", handleCaseChange);
  };
}
