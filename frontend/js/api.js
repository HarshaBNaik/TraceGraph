const configuredApiBase = document.querySelector('meta[name="tracegraph-api-base"]')?.content.trim();
const apiBase = (configuredApiBase || "http://127.0.0.1:8000").replace(/\/+$/, "");

export class ApiError extends Error {
  constructor(message, status = null) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}

function describeDetail(detail) {
  if (typeof detail === "string") {
    return detail;
  }
  if (Array.isArray(detail)) {
    return detail.map((item) => {
      const location = Array.isArray(item.loc) ? item.loc.join(".") : "";
      return location ? `${location}: ${item.msg}` : item.msg;
    }).join("; ");
  }
  return "The server rejected the request.";
}

async function request(path, { method = "GET", json, body, responseType = "json" } = {}) {
  const headers = new Headers();
  let requestBody = body;

  if (json !== undefined) {
    headers.set("Content-Type", "application/json");
    requestBody = JSON.stringify(json);
  }

  let response;
  try {
    response = await fetch(`${apiBase}${path}`, {
      method,
      headers,
      body: requestBody,
    });
  } catch (error) {
    if (error instanceof TypeError) {
      throw new ApiError(`Cannot reach the TraceGraph API at ${apiBase}. Start the backend and try again.`);
    }
    throw error;
  }

  if (!response.ok) {
    const responseText = await response.text();
    let detail = response.statusText || "Request failed.";
    if (responseText) {
      try {
        const payload = JSON.parse(responseText);
        detail = describeDetail(payload.detail);
      } catch (error) {
        if (!(error instanceof SyntaxError)) {
          throw error;
        }
        detail = responseText.slice(0, 500);
      }
    }
    throw new ApiError(`Request failed (${response.status}): ${detail}`, response.status);
  }

  if (response.status === 204) {
    return null;
  }
  if (responseType === "blob") {
    return response.blob();
  }
  return response.json();
}

export const api = {
  listCases() {
    return request("/api/cases");
  },

  createCase(caseData) {
    return request("/api/cases", { method: "POST", json: caseData });
  },

  getCase(caseId) {
    return request(`/api/cases/${encodeURIComponent(caseId)}`);
  },

  deleteCase(caseId) {
    return request(`/api/cases/${encodeURIComponent(caseId)}`, { method: "DELETE" });
  },

  listEvidence(caseId) {
    return request(`/api/cases/${encodeURIComponent(caseId)}/evidence`);
  },

  uploadEvidence(caseId, files) {
    const formData = new FormData();
    for (const file of files) {
      formData.append("files", file, file.name);
    }
    return request(`/api/cases/${encodeURIComponent(caseId)}/evidence`, {
      method: "POST",
      body: formData,
    });
  },

  getEvidence(evidenceId) {
    return request(`/api/evidence/${encodeURIComponent(evidenceId)}`);
  },

  downloadEvidence(evidenceId) {
    return request(`/api/evidence/${encodeURIComponent(evidenceId)}/download`, {
      responseType: "blob",
    });
  },

  investigateCase(caseId, investigation) {
    return request(`/api/cases/${encodeURIComponent(caseId)}/investigate`, {
      method: "POST",
      json: investigation,
    });
  },
};
