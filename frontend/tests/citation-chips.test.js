import test from "node:test";
import assert from "node:assert/strict";

import { splitCitations } from "../js/citation-chips.js";

test("splits multi-id citation brackets and marks known ids", () => {
  const parts = splitCitations(
    "Sources [E-A-001, E-B-002].",
    ["E-A-001", "E-B-002"],
  );
  assert.deepEqual(
    parts.filter((part) => part.kind === "citation"),
    [
      { kind: "citation", id: "E-A-001", found: true },
      { kind: "citation", id: "E-B-002", found: true },
    ],
  );
  assert.equal(
    parts.filter((part) => part.kind === "text").map((part) => part.text).join(""),
    "Sources , .",
  );
});

test("marks evidence-shaped unknown citation ids as missing", () => {
  const parts = splitCitations("See [E-FAKE-999].", ["E-A-001"]);
  assert.deepEqual(
    parts.filter((part) => part.kind === "citation"),
    [{ kind: "citation", id: "E-FAKE-999", found: false }],
  );
});

test("leaves ordinary bracket text and answers without citations unchanged", () => {
  const plain = splitCitations("No citations here.");
  assert.deepEqual(plain, [{ kind: "text", text: "No citations here." }]);

  const refusal = splitCitations("The records do not identify a person.");
  assert.deepEqual(refusal, [{ kind: "text", text: "The records do not identify a person." }]);
  assert.deepEqual(splitCitations("See [note]."), [{ kind: "text", text: "See [note]." }]);
});
