let activeCase = null;

function updateIndicator() {
  const indicator = document.getElementById("active-case-indicator");
  const name = document.getElementById("active-case-name");
  if (!indicator || !name) {
    return;
  }

  name.textContent = activeCase?.name || "No case selected";
  indicator.setAttribute(
    "aria-label",
    activeCase ? `Active case: ${activeCase.name}` : "No active case. Open case management.",
  );
  indicator.classList.toggle("has-active-case", Boolean(activeCase));
}

export function initializeActiveCaseIndicator() {
  updateIndicator();
}

export function getActiveCase() {
  return activeCase ? { ...activeCase } : null;
}

export function setActiveCase(caseRecord) {
  if (!caseRecord?.case_id || !caseRecord?.name) {
    throw new TypeError("An active case requires a case ID and name.");
  }

  const changed = activeCase?.case_id !== caseRecord.case_id;
  activeCase = {
    case_id: String(caseRecord.case_id),
    name: String(caseRecord.name),
  };
  updateIndicator();

  if (changed) {
    window.dispatchEvent(new CustomEvent("tracegraph:active-case-changed", {
      detail: getActiveCase(),
    }));
  }
}

export function clearActiveCase({ notify = true } = {}) {
  const hadActiveCase = Boolean(activeCase);
  activeCase = null;
  updateIndicator();

  if (notify && hadActiveCase) {
    window.dispatchEvent(new CustomEvent("tracegraph:active-case-changed", {
      detail: null,
    }));
  }
}
