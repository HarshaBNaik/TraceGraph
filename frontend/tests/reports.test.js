import test from "node:test";
import assert from "node:assert/strict";

import {
  checkReportAvailability,
  renderReportAvailability,
} from "../js/pages/reports.js";

test("report check uses only the fixed local report URL", async () => {
  let request;
  const result = await checkReportAvailability(async (url, options) => {
    request = { url, options };
    return { status: 200, ok: true };
  });
  assert.deepEqual(result, { state: "available" });
  assert.equal(request.url, "http://127.0.0.1:8001/dashboard.html");
  assert.deepEqual(request.options, { method: "HEAD", mode: "cors" });
});

test("report check distinguishes missing report and unavailable server", async () => {
  assert.deepEqual(
    await checkReportAvailability(async () => ({ status: 404, ok: false })),
    { state: "missing" },
  );
  assert.deepEqual(
    await checkReportAvailability(async () => {
      throw new TypeError("fetch failed");
    }),
    { state: "offline" },
  );
  assert.deepEqual(
    await checkReportAvailability(async () => ({ status: 503, ok: false })),
    { state: "error", status: 503 },
  );
});

test("report availability rendering distinguishes static output and failure states", () => {
  const available = renderReportAvailability({ state: "available" });
  assert.match(available, /STATIC GENERATED REPORT/);
  assert.match(available, /separate from live case investigations/);
  assert.match(available, /rel="noopener noreferrer"/);
  assert.match(available, /outputs\\case_alpha\\dashboard\.html/);

  assert.match(
    renderReportAvailability({ state: "missing" }),
    /REPORT NOT FOUND/,
  );
  assert.match(
    renderReportAvailability({ state: "offline" }),
    /REPORT SERVER OFFLINE/,
  );
  assert.match(
    renderReportAvailability({ state: "error", status: 503 }),
    /HTTP 503/,
  );
});
