# TraceGraph — Feature Specification and Roadmap

**Project title:** TraceGraph — An Intelligent Evidence Correlation and Explainable Digital Forensic Investigation System

## A. Core features in the current build

### 1. Multi-source evidence indexing
Reads structured records from browser history, downloads, network logs and investigator claims, plus line-level narrative text. Each record receives a stable evidence ID and retains its source file and row number.

### 2. SHA-256 evidence integrity baseline
Hashes every source file before analysis. Later runs compare the current files with the baseline to identify modifications, missing evidence or newly added files. An intentional evidence update must be documented and given a new baseline; the old manifest should be retained.

### 3. Entity extraction
Extracts common indicators such as email addresses, URLs, IPv4 addresses, hashes, filenames, times and domains. This stage is deterministic pattern matching; it does not identify an individual or decide whether an indicator is malicious.

### 4. Provenance-aware knowledge graph
Represents the case, source evidence, observed events, claims and extracted entities as graph nodes. Edges describe recorded relationships such as visited URL, downloaded file, file hash and cross-source correlation. GraphML and DOT are exported for external inspection.

### 5. Chronological event reconstruction
Combines browser, download and network records into one sorted timeline. It preserves each original timestamp and source reference. Invalid timestamps are retained and flagged, not silently removed. Source timezone and clock drift still require examiner review.

### 6. Cross-source event correlation
Normalizes hostnames and matches records from different sources when they share a domain and fall within a configurable time window. Each correlation stores both evidence IDs, source types, timestamps and the time gap. This is a lead for review, not proof of causality or maliciousness.

### 7. Claim-based contradiction detection
Compares investigator-entered structured claims with records in the supported evidence sources. A negative-event claim can be flagged when a matching record is present in its scope. The engine never treats a missing record as proof that the event did not happen.

### 8. Explainable findings
Converts supported correlation and contradiction outputs into findings with a rule identifier, explanation, supporting evidence IDs, source filenames, row numbers and limitations. Reviewers can follow a finding to the specific data record that triggered it.

### 9. Evidence retrieval
Hybrid retrieval combines TF-IDF lexical ranking and local CPU embeddings using Reciprocal Rank Fusion (RRF), then can append deterministic 1-hop graph-expanded records. Ranked records retain evidence IDs and provenance; relevance scores are not probabilities or proof. An optional local Ollama LLM receives only the retrieved records and generates a cited answer. Citation validation checks every cited ID against the IDs actually retrieved, and flags uncited or invented-ID answers as invalid.

### 10. Offline investigation dashboard
Generates a single self-contained HTML dashboard with overview metrics, timeline, SVG graph, correlations, contradiction review, explainable findings, evidence search and SHA-256 manifest. It can be opened directly in a browser or served from localhost; it has no external CDN or cloud dependency.

### 11. Consolidated investigation report
Produces a Markdown report containing processing counts, correlations, contradiction flags, findings, integrity notes, examiner checklist and limitations.

## B. Optional enhancements after the two-day prototype

| Enhancement | What it would add | Priority / complexity |
|---|---|---|
| Additional evidence adapters | Extend the case API's existing CSV, JSON, EML, generic SQLite, EVTX and PCAP ingestion with browser-specific database schemas, disk images and additional source-specific normalization | High value; medium-to-high effort |
| Advanced entity resolution | Recognize the same domain, file or account across alternate formats and partial identifiers | High value; medium effort |
| Timezone and clock-drift analysis | Convert source times to a chosen reference zone and flag inconsistent device clocks | High value; medium effort |
| Behavioral anomaly detection | Flag unusual event frequency, rare domains, downloads outside a baseline or unexpected sequences | Demonstration value; medium effort; requires careful false-positive handling |
| Threat-intelligence enrichment | Compare hashes/domains/IPs against an authorized offline IOC list or approved threat-intel source | High value; depends on data source and access policy |
| Investigator audit ledger | Record examiner, action, timestamp, note and related evidence ID for every review action | High value for traceability; medium effort |
| Semantic contradiction analysis | Extract claims from natural language and suggest potential conflicts, with examiner confirmation and citations | High potential but high risk of false positives; should remain human-reviewed |
| PDF report export | Generate a formatted, signed-off report from reviewed findings and source references | Presentation value; medium effort |

## C. Recommended build order

1. Complete and validate the current modules before adding more algorithms.
2. Add timezone normalization and one or two additional source adapters.
3. Add an investigator audit ledger and reviewed/accepted/rejected finding states.
4. Consider anomaly detection or more advanced semantic analysis only after the evidence and provenance layers are dependable.

### Local answer generation

Install and start Ollama locally, then download the default model with
`ollama pull gemma3:4b`. Generate a Case Alpha response with:

```bat
python -m scripts.rag_generate --case data\case_alpha --out outputs\case_alpha --question "Which file was downloaded from the suspicious domain?"
```

The `rag_generate` step consumes the existing hybrid retrieval output; it does not change
retrieval ranking or records. It saves the generated answer and citation-validation
results alongside that retrieval result in `outputs\case_alpha\rag_answer.json`. Small
local models can be wrong or incomplete, which is why citations are automatically
validated and must still be checked against the source records.

## D. Demonstration dataset note

The included `case_alpha` sample contains a deliberately simulated negative claim that conflicts with a synthetic download record. This is included solely to demonstrate how the contradiction module behaves. It is not a real witness statement or real forensic case.
