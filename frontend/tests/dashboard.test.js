import test from "node:test";
import assert from "node:assert/strict";

globalThis.document = { querySelector: () => null };
const { loadDashboardData, renderDashboardData } = await import("../js/pages/dashboard.js");

const caseRecords = [
  {
    case_id: "case-old",
    name: "Older case",
    description: null,
    status: "open",
    created_at: "2025-01-01T10:00:00Z",
    updated_at: "2025-01-02T10:00:00Z",
  },
  {
    case_id: "case-new",
    name: "Recent case",
    description: null,
    status: "closed",
    created_at: "2025-01-03T10:00:00Z",
    updated_at: "2025-01-04T10:00:00Z",
  },
];

test("dashboard aggregates API case and evidence data, ordered by latest update", async () => {
  const apiClient = {
    async listCases() {
      return caseRecords;
    },
    async listEvidence(caseId) {
      return caseId === "case-old"
        ? [{ evidence_id: "e-1", case_id: caseId, processing_status: "processed" }]
        : [
          { evidence_id: "e-2", case_id: caseId, processing_status: "partial" },
          { evidence_id: "e-3", case_id: caseId, processing_status: "processed" },
        ];
    },
  };

  assert.deepEqual(await loadDashboardData(apiClient), {
    totalCases: 2,
    totalEvidence: 3,
    recentCases: [caseRecords[1], caseRecords[0]],
    processingCounts: [
      { status: "partial", count: 1 },
      { status: "processed", count: 2 },
    ],
  });
});

test("dashboard rejects evidence attributed to a different case", async () => {
  const apiClient = {
    async listCases() {
      return caseRecords.slice(0, 1);
    },
    async listEvidence() {
      return [{ evidence_id: "wrong", case_id: "other-case", processing_status: "processed" }];
    },
  };
  await assert.rejects(loadDashboardData(apiClient), /cross-case evidence/);
});

test("dashboard renders an honest empty state and escapes case-provided values", () => {
  const empty = renderDashboardData({
    totalCases: 0,
    totalEvidence: 0,
    recentCases: [],
    processingCounts: [],
  });
  assert.match(empty, /No cases have been created/);
  assert.match(empty, /No uploaded evidence files/);
  assert.match(empty, /activity feed is not available/);

  const escaped = renderDashboardData({
    totalCases: 1,
    totalEvidence: 0,
    recentCases: [{ ...caseRecords[0], name: "<img src=x onerror=alert(1)>" }],
    processingCounts: [],
  });
  assert.doesNotMatch(escaped, /<img src=x/);
  assert.match(escaped, /&lt;img src=x onerror=alert\(1\)&gt;/);
});

test("dashboard rejects malformed API case responses", async () => {
  await assert.rejects(
    loadDashboardData({ async listCases() { return [{ case_id: "missing-fields" }]; } }),
    /invalid case list/,
  );
});

test("dashboard surfaces API failures instead of returning empty metrics", async () => {
  await assert.rejects(
    loadDashboardData({
      async listCases() {
        throw new Error("backend unavailable");
      },
    }),
    /backend unavailable/,
  );
});
