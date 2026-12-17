# TraceGraph

## An Intelligent Evidence Correlation and Explainable Digital Forensic Investigation System

TraceGraph is a Python-based digital forensic investigation prototype. It combines multi-source evidence indexing, entity extraction, a provenance-aware knowledge graph, chronological event reconstruction, cross-source correlation, rule-based contradiction checks, explainable findings, SHA-256 integrity verification, hybrid evidence retrieval and optional cited answer generation with a local LLM.

**Feature details and post-prototype ideas:** see [`docs/FEATURES_AND_ROADMAP.md`](docs/FEATURES_AND_ROADMAP.md).

**Important:** The included Case Alpha dataset is synthetic and intended only for demonstration. TraceGraph is an investigative aid, not a substitute for forensic acquisition procedures, examiner judgment or legal conclusions.

---

## 1. What is new in TraceGraph?

The starting code supplied reusable modules for entity extraction, graph building, timeline fusion, browser-history categorization, STIX-style IOC export and TF-IDF retrieval. TraceGraph improves those modules and adds the features below.

### 1.1 SHA-256 evidence integrity manifest

Before analysis, TraceGraph calculates a SHA-256 digest and file size for every source file in the case directory and records them in `evidence_manifest.csv`. On later runs, it verifies the files against that baseline. It reports `UNCHANGED`, `MODIFIED`, `MISSING` or `NEW_FILE`.

**Why it matters:** A reviewer can detect whether a source file changed after the baseline was created. This is an integrity check, not a complete legal chain-of-custody system; acquisition details, handlers, transfers and storage controls still need to be documented separately.

### 1.2 Row-level evidence provenance

Every CSV record receives a stable evidence reference such as `E-BROWSER-001` or `E-DOWNLOAD-001`. Each reference stores the original filename, CSV row number and record content in `evidence_index.json`.

**Why it matters:** A timeline entry, correlation or generated finding can point back to the exact source record instead of producing a conclusion without a traceable origin.

### 1.3 Cross-source event correlation

TraceGraph normalizes hostnames and compares browser-history, download and network records. When the same domain appears in different source types within a configurable time window, the system creates a correlation record containing both evidence IDs, source types, timestamps and time gap.

**Why it matters:** It helps an investigator notice that a website visit, file download and network connection may belong to the same event sequence. A shared domain and nearby timestamps do not prove causation, maliciousness or who performed the action.

### 1.4 Rule-based contradiction detection

An investigator can add claims to `claims.csv`. A claim can be marked as a `negative_event` (for example, "no file was downloaded") or `positive_event`, and scoped to an event type, entity and optional time window. TraceGraph compares that claim against supported event records.

Supported `event_type` values:

- `download` — checked against `downloads.csv`.
- `browser_visit` — checked against `browser_history.csv`.
- `network_connection` — checked against `network_logs.csv`.

A negative claim with a matching event record is flagged as `CONTRADICTION`. A missing record is not treated as proof that the event did not occur. Positive claims that lack a matching record are marked `NOT_CORROBORATED`, not automatically false.

**Why it matters:** Investigators can identify statements that appear inconsistent with recorded activity while keeping the scope and matching records visible. A flagged conflict is a review prompt, not proof of deception.

### 1.5 Explainable, evidence-linked findings

Every generated finding includes its rule identifier, a plain-language explanation, assessment type, supporting evidence IDs, source filenames, row numbers, record content and limitations. The report and dashboard use the same finding records.

**Why it matters:** The reviewer can inspect why a finding exists and verify the source records behind it. These findings remain deterministic; optional local LLM answers are a separate step and must cite retrieved evidence IDs.

### 1.6 Investigation dashboard

A self-contained HTML dashboard presents a case summary, timeline, knowledge graph, cross-source correlations, contradiction review, explainable findings, source evidence records, integrity manifest and searchable evidence. It runs locally in a browser and requires no cloud service or separate web framework.

**Why it matters:** It gives the investigator one place to review outputs instead of opening many generated files separately.

---

## 2. Reused and improved features

| Feature | Implementation in TraceGraph |
|---|---|
| Entity extraction | Regex-based extraction of emails, URLs, validated IPv4 addresses, hashes, filenames, times and domains from case text/CSV evidence |
| Knowledge graph | NetworkX graph with evidence, event, entity and claim nodes; provenance-aware relationships |
| Timeline reconstruction | Browser, download and network records sorted chronologically, retaining invalid timestamps for examiner review |
| Browser-history categorization | Transparent keyword-based labels with caution against treating categories as proof of intent |
| IOC export | Simplified STIX 2.1 indicator bundle for extracted IPs, URLs and recognized hash lengths |
| Evidence retrieval and generation | Hybrid TF-IDF + local embedding retrieval, Reciprocal Rank Fusion (RRF), 1-hop graph expansion and optional Ollama local LLM answers with automatic citation validation |
| Investigation report | Markdown report with counts, correlations, contradictions, findings and examiner checklist |

---

## 3. Technology stack

- **Language:** Python 3.10 or newer (the full test suite is validated here with Python 3.14)
- **API and case storage:** FastAPI, Pydantic, SQLAlchemy and local SQLite
- **Knowledge graph:** NetworkX
- **Evidence retrieval:** TF-IDF + optional local FastEmbed/ONNX CPU embeddings, fused with RRF and supplemented by 1-hop graph expansion
- **Answer generation:** Optional local Ollama model; generated citations are checked against retrieved evidence IDs
- **Frontend:** HTML, CSS and vanilla JavaScript ES modules
- **Offline report dashboard:** Self-contained HTML, CSS and JavaScript; Python standard-library local web server
- **Integrity:** Python SHA-256 hashing
- **Testing:** Pytest and Node.js built-in `node:test`

No cloud API key or paid AI service is required. Answer generation requires a locally installed Ollama runtime and model; without it, retrieval continues to work and generation reports a warning.

---

## 4. Project structure

```text
TraceGraph/
├── README.md
├── requirements.txt
├── setup_windows.bat
├── run_tracegraph.bat
├── setup_linux.sh
├── docs/
│   └── FEATURES_AND_ROADMAP.md
├── backend/
│   └── app/
│       ├── config.py
│       ├── database.py
│       ├── ingestion/
│       │   ├── adapters.py
│       │   ├── forensic.py
│       │   └── service.py
│       ├── investigation/
│       │   └── service.py
│       ├── main.py
│       ├── models.py
│       └── schemas.py
├── frontend/
│   ├── index.html
│   ├── css/
│   └── js/
├── data/
│   └── case_alpha/
│       ├── browser_history.csv
│       ├── claims.csv
│       ├── conversation.txt
│       ├── downloads.csv
│       └── network_logs.csv
├── scripts/
│   ├── chain_of_custody.py
│   ├── evidence_index.py
│   ├── extract_entities.py
│   ├── timeline_fusion.py
│   ├── correlate_evidence.py
│   ├── detect_contradictions.py
│   ├── build_graph.py
│   ├── build_stix_bundle.py
│   ├── browser_profile_ai.py
│   ├── forensic_rag.py
│   ├── rag_hybrid.py
│   ├── rag_semantic.py
│   ├── rag_verbalizer.py
│   ├── rag_eval.py
│   ├── rag_generate.py
│   ├── explainable_findings.py
│   ├── generate_report.py
│   ├── build_dashboard.py
│   ├── serve_dashboard.py
│   └── run_workbench.py
├── tests/
└── outputs/
    └── case_alpha/  # Generated by the pipeline, including dashboard.html
```

---

## 5. Setup on Windows

Open Command Prompt in the extracted `TraceGraph` project folder.

```bat
py -3 -m venv .venv
.venv\Scripts\activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

Install Ollama from [ollama.com/download](https://ollama.com/download), start the local Ollama application, then download the default model:

```bat
ollama pull gemma3:4b
```

Generate a cited answer for Case Alpha (retrieval and generation are both local):

```bat
python -m scripts.rag_generate --case data\case_alpha --out outputs\case_alpha --question "Which file was downloaded from the suspicious domain?"
```

The command saves the unchanged retrieval result plus a `generation` block to
`outputs\case_alpha\rag_answer.json`. It validates citations against only the IDs in
the retrieved records. If Ollama is unavailable or the model is missing, it reports a
warning and suggests `ollama pull gemma3:4b`.

Run the complete analysis:

```bat
python -m scripts.run_workbench --case data\case_alpha
```

Open the generated dashboard by double-clicking `outputs\case_alpha\dashboard.html`.

Alternatively, start a local server:

```bat
python -m scripts.serve_dashboard --case case_alpha
```

Then open `http://127.0.0.1:8000/dashboard.html` in your browser. The dashboard uses embedded case data and does not need an internet connection.

Run `setup_windows.bat` for environment setup and the initial analysis. Use `run_tracegraph.bat` to rerun the analysis and start the local dashboard server.

### Frontend case and evidence workspace (Phases 5.1-5.4)

The separate `frontend` directory contains a responsive HTML/CSS/vanilla JavaScript application. Cases and Evidence use the local API, and Investigation submits case-scoped TF-IDF or Hybrid retrieval requests to the existing forensic engine. Investigation results show backend-reported status, warnings, scores, direct and graph-expanded records, and available provenance; the frontend does not request generated answers. The API can optionally generate a cited answer when `generate_answer` is true in an investigation request. The Dashboard derives case counts, evidence counts, processing status, and recent cases from the existing APIs; a recent activity feed is unavailable and is not fabricated. Reports links to the existing static `case_alpha` report and distinguishes it from live investigations. Settings remains informational. The selected case is held while navigating the application. The generated report at `outputs\case_alpha\dashboard.html` is preserved.

Start the backend, frontend and static report server in separate Command Prompt windows from the project root. The backend uses the configured local SQLite database and evidence directory:

Activate the virtual environment in each window before running the commands:

```bat
.venv\Scripts\activate
```

In the first window, start the backend:

```bat
python -m uvicorn backend.app.main:app --reload
```

In the second window, start the frontend:

```bat
python -m http.server 5173 --bind 127.0.0.1 --directory frontend
```

In a third window, serve the existing generated report on port 8001:

```bat
python -m scripts.serve_dashboard --case case_alpha --port 8001
```

Open `http://127.0.0.1:5173` in a browser. Use this exact local origin because the API and report server allow the development frontend origin `http://127.0.0.1:5173` for cross-origin requests. Keep all three servers running; press `Ctrl+C` in each window to stop them. Serve the page over HTTP rather than opening `index.html` directly, so browser ES modules load correctly. Reports checks the fixed report URL and handles an offline server or missing report without exposing arbitrary filesystem paths.

On the Cases page, create/select a case to make it active. The Evidence page only lists or uploads files for that active case. Deleting a case also deletes its evidence metadata and stored originals, as described in the confirmation dialog.

### Local case-management, evidence and investigation API (Phases 2-4)

Install the project dependencies from the project root:

```bat
python -m pip install -r requirements.txt
```

Start the API from the project root:

```bat
python -m uvicorn backend.app.main:app --reload
```

The API listens at `http://127.0.0.1:8000`. Case metadata is stored locally in
`data\tracegraph_cases.db`; set `TRACEGRAPH_DATABASE_PATH` to use another SQLite file.

Evidence uploads are stored unchanged beneath `data\evidence\<case_id>\<evidence_id>\`.
The default per-file limit is 25 MiB and can be changed with `TRACEGRAPH_MAX_UPLOAD_BYTES`;
`TRACEGRAPH_EVIDENCE_ROOT` changes the local evidence storage directory.
Upload at `POST /api/cases/{case_id}/evidence`; list with
`GET /api/cases/{case_id}/evidence`, retrieve metadata with
`GET /api/evidence/{evidence_id}`, and download the original with
`GET /api/evidence/{evidence_id}/download`.

Supported extensions are CSV, TSV, TXT, LOG, JSON, JSONL, PDF, EML, SQLite (`.sqlite`,
`.sqlite3`, `.db`), EVTX, PCAP and PCAPNG. DNS text, CSV and JSON logs use their matching
adapters; UDP DNS packets are also extracted from supported PCAP captures. The upload
endpoint accepts at most 10 files per request and defaults to 25 MiB per file. Partial
parser errors are recorded in evidence metadata. Fully malformed files are rejected.
Image-only PDFs are retained, but OCR is not performed; EML attachments are listed but
not extracted as separate evidence. Deleting a case also removes its associated evidence
metadata and stored files.

Investigate uploaded evidence with `POST /api/cases/{case_id}/investigate`:

```json
{
  "question": "Which records mention example.test?",
  "retrieval_mode": "hybrid",
  "top_k": 5,
  "expand_graph": true,
  "generate_answer": false
}
```

The response contains retrieved records, relevance scores, retrieval roles, source filenames,
record references and uploaded evidence IDs. Graph-expanded records include their seed and
shared-entity relationship. Set `generate_answer` to `true` to additionally invoke the local
Ollama model and return an `answer` object with the cited answer and citation-validation
status. It defaults to `false`, so the API does not require Ollama for retrieval-only use.
The investigation index and graph are built from that case's
database records only; exact duplicate records are returned once with all source references.
Hybrid investigations use a locally cached CPU embedding model only. If it is unavailable,
the existing retrieval pipeline falls back to TF-IDF and reports that mode and warning.
API graph expansion is a one-hop shared-entity projection; it does not run the file-based
temporal correlation workbench. Generated answers are a convenience, not forensic conclusions.

### End-to-end demonstration

1. Start the backend, frontend and static report server using the commands above, then open `http://127.0.0.1:5173`.
2. In **Cases**, create and select a case.
3. In **Evidence**, upload at least two supported files, such as a CSV and a JSON file. Review their processing status, SHA-256 hashes and metadata, then download an original file.
4. In **Investigation**, ask a question that matches one record, first using **TF-IDF** and then **Hybrid**. If the local embedding model is unavailable, confirm the response identifies the TF-IDF fallback.
5. Inspect result provenance. When another record shares a recognized entity with a direct match, graph-expanded results are labeled separately and show the seed evidence and source references.
6. In **Reports**, open the generated Case Alpha static dashboard. This offline workbench output is separate from API-managed cases and live investigations.

Run the ingestion tests or full suite from the project root:

```bat
python -m pytest tests\test_evidence_ingestion.py tests\test_backend_api.py
python -m pytest tests\test_investigation_api.py
python -m pytest
```

Run the dependency-free frontend unit tests from `frontend` (Node.js required):

```bat
cd frontend
npm test
```

## 6. Setup on Linux

```bash
bash setup_linux.sh
source .venv/bin/activate
python -m scripts.serve_dashboard --case case_alpha
```

Open `http://127.0.0.1:8000/dashboard.html` in your browser, or open `outputs/case_alpha/dashboard.html` directly.

---

## 7. Run tests

From the project root with the virtual environment active:

```bash
pytest -q
```

The tests cover entity extraction, cross-source correlation, contradiction detection, timeline provenance and integrity-manifest verification.

---

## 8. Working with a new case

Create a new folder below `data/`, for example `data/case_beta/`. Add any supported evidence files using the schemas below. Then run:

```bash
python -m scripts.run_workbench --case data/case_beta
```

### `browser_history.csv`

Required columns: `timestamp,title,url`

### `downloads.csv`

Recommended columns: `timestamp,filename,sha256,source_url,size_bytes`

### `network_logs.csv`

Recommended columns: `timestamp,src_ip,dst_ip,dst_port,protocol,domain,bytes_out,bytes_in`

### `claims.csv`

Required columns: `claim_id,speaker,claim_text,claim_type,event_type,entity,window_start,window_end`

Use `negative_event` or `positive_event` for `claim_type`. Use `download`, `browser_visit` or `network_connection` for `event_type`. The entity field can be a hostname or a specific value such as a filename. Time-window values should use a consistent date/time format such as `YYYY-MM-DD HH:MM:SS`.

### Text evidence

`conversation.txt` can contain investigator notes or interview text. Each non-empty line is indexed as a narrative evidence item. The entity extractor also scans supported text/CSV content for common indicators.

---

## 9. Evidence integrity workflow

On the first run, the pipeline creates `outputs/<case_name>/evidence_manifest.csv`. Subsequent runs verify source files against it and stop if any source file has changed, disappeared or been added.

Verify manually:

```bash
python -m scripts.chain_of_custody --case data/case_alpha --out outputs/case_alpha --mode verify
```

If you intentionally replace or add source evidence, preserve the previous manifest as part of your records, document the change, then deliberately create a new baseline:

```bash
python -m scripts.chain_of_custody --case data/case_alpha --out outputs/case_alpha --mode create
```

Do not regenerate the baseline merely to make an integrity warning disappear. Investigators should retain the earlier hash manifest and document why a new baseline was created.

---

## 10. Output files

| Output | Purpose |
|---|---|
| `evidence_manifest.csv` | SHA-256 integrity baseline |
| `evidence_index.json` | Stable row-level evidence IDs and source references |
| `entities.json` | Extracted entities and indicators |
| `timeline.json` / `timeline.md` | Chronological events with evidence IDs |
| `correlations.json` | Cross-source matches by normalized domain and time window |
| `contradictions.json` | Claim-versus-record comparison results |
| `explainable_findings.json` / `.md` | Findings, rules, limitations and supporting records |
| `evidence_graph.graphml` / `.dot` | Provenance-aware graph exports |
| `graph_summary.json` | Node and edge counts |
| `stix_bundle.json` | Simplified STIX indicator bundle |
| `browser_profile.json` / `.md` | Keyword-based browser categorization |
| `rag_answer.json` | Hybrid retrieval result plus optional local generated answer and citation validation |
| `tracegraph_investigation_report.md` | Consolidated report |

---

## 11. Demonstration scenario and expected behavior

Case Alpha contains synthetic browser visits to `banksecure-verification.com`, a download from that domain and a network record referencing the same domain. The correlation module should find related cross-source records within the default 10-minute time window.

`claims.csv` intentionally includes a **simulated investigator test claim** denying that a file was downloaded during the monitoring window. Since a matching download record exists, the contradiction module should flag a potential conflict and show the claim and download evidence references. This claim is deliberately included to demonstrate the feature; it is not a real witness statement.

---

## 12. Known limitations and future enhancements

- Case API ingestion accepts CSV, TSV, TXT, LOG, JSON, JSONL, PDF, EML, SQLite, EVTX, PCAP and PCAPNG. TXT/LOG support line-oriented text and Zeek-style tab-separated logs. SQLite files are read-only and ingested as generic table records; browser-specific schema normalization is not included. PDF text is extracted without OCR, and EML attachment metadata is listed without extracting attachments as separate evidence. PCAP parsing supports selected link types and extracts UDP DNS details; this is not full packet or protocol analysis. Disk images and additional source-specific adapters are not supported.
- Correlation currently uses shared domains and time proximity. Future versions can add URL paths, file hashes, IPs, DNS records, identity resolution and configurable correlation rules.
- Contradiction detection currently evaluates structured investigator claims. Natural-language claim extraction and semantic contradiction analysis are future work and should include examiner approval.
- Hybrid retrieval uses TF-IDF, optional local embeddings, RRF and 1-hop graph expansion; retrieval relevance is not proof. Optional Ollama generation uses only the retrieved records, and automatic citation validation rejects IDs not present in those records. Small local models can still produce wrong or incomplete answers, so verify every statement against its cited source records.
- Timezone conversion and clock-drift estimation are not automatic. The investigator must verify source clock settings.
- The SHA-256 manifest is an integrity baseline, not a complete chain-of-custody ledger.
- The STIX export is a simplified indicator-only subset and should not be described as a complete STIX implementation.

---

## 13. Ethical use

Use only evidence that you are authorized to examine. Preserve originals, document acquisition and handling, validate timestamps and hashes, and review every automated flag before reporting it. TraceGraph does not identify a person behind an IP address, determine intent, establish guilt or replace a qualified forensic examiner.
