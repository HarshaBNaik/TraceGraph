export function escapeHtml(value) {
  return String(value).replace(/[&<>"']/g, (character) => ({
    "&": "&amp;",
    "<": "&lt;",
    ">": "&gt;",
    '"': "&quot;",
    "'": "&#39;",
  })[character]);
}

export function renderLoadingState(message = "Please wait while this view loads.") {
  return `
    <div class="status-state" role="status" aria-live="polite">
      <span class="status-spinner" aria-hidden="true"></span>
      <div>
        <strong>Loading</strong>
        <p>${escapeHtml(message)}</p>
      </div>
    </div>
  `;
}

export function renderErrorState(
  title = "Unable to load this view",
  message = "Check the connection and try again later.",
) {
  return `
    <section class="status-state status-state-error" role="alert">
      <span class="status-error-icon" aria-hidden="true">!</span>
      <div>
        <strong>${escapeHtml(title)}</strong>
        <p>${escapeHtml(message)}</p>
      </div>
    </section>
  `;
}
