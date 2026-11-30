from __future__ import annotations
import argparse
from pathlib import Path
try:
    from scripts.common import load_json
except ModuleNotFoundError:
    from common import load_json


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate an evidence-backed Markdown investigation report.")
    parser.add_argument("--case", required=True)
    parser.add_argument("--out", required=True)
    args = parser.parse_args()
    case_dir, out = Path(args.case), Path(args.out)
    evidence = load_json(out / "evidence_index.json", [])
    timeline = load_json(out / "timeline.json", [])
    correlations = load_json(out / "correlations.json", [])
    contradictions = load_json(out / "contradictions.json", [])
    findings = load_json(out / "explainable_findings.json", [])
    graph = load_json(out / "graph_summary.json", {})
    manifest_lines = []
    manifest_path = out / "evidence_manifest.csv"
    if manifest_path.exists():
        import csv
        with manifest_path.open("r", newline="", encoding="utf-8") as handle:
            manifest_lines = list(csv.DictReader(handle))
    conflicts = [c for c in contradictions if c.get("status") == "CONTRADICTION"]
    lines = [
        "# TraceGraph Digital Forensic Investigation Report", "",
        "## 1. Scope and method", "",
        f"Case folder: `{case_dir.name}`. This report summarizes source records processed by the TraceGraph prototype.",
        "The pipeline uses deterministic parsing, timestamp normalization, domain matching, SHA-256 integrity checks, TF-IDF retrieval and explicit rule-based contradiction checks.",
        "No generative AI model is used to make findings in this prototype.", "",
        "## 2. Processing summary", "",
        f"- Evidence records indexed: {len(evidence)}",
        f"- Timeline events: {len(timeline)}",
        f"- Cross-source correlations: {len(correlations)}",
        f"- Claims evaluated: {len(contradictions)}",
        f"- Potential contradictions flagged: {len(conflicts)}",
        f"- Explainable findings: {len(findings)}",
        f"- Knowledge graph: {graph.get('nodes', 0)} nodes, {graph.get('edges', 0)} edges",
        f"- Source files in integrity manifest: {len(manifest_lines)}", "",
        "## 3. Cross-source correlations", "",
    ]
    if correlations:
        for c in correlations:
            lines.append(f"- **{c['correlation_id']}**: `{c['shared_domain']}` links `{c['source_a']}` ({c['evidence_a']}) and `{c['source_b']}` ({c['evidence_b']}); gap {c['time_gap_seconds']} seconds.")
    else:
        lines.append("No cross-source correlations met the configured rules.")
    lines += ["", "## 4. Contradiction review", ""]
    if contradictions:
        for c in contradictions:
            lines += [f"### {c['contradiction_id']} — {c['status']}", "", f"Claim: {c.get('claim_text', '')}",
                      c.get("reason", ""), ""]
            for item in c.get("matching_evidence", []):
                lines.append(f"- Matching record: `{item['evidence_id']}` in `{item['source_file']}` row {item['row_number']}")
            lines.append("")
    else:
        lines.append("No investigator-entered claims were available for checking.")
    lines += ["## 5. Explainable findings", ""]
    for finding in findings:
        lines += [f"### {finding['finding_id']} — {finding['type']}", "", finding["summary"],
                  f"Rule: {finding['why_generated']}", "Supporting evidence:"]
        for item in finding["supporting_evidence"]:
            lines.append(f"- `{item['evidence_id']}` — `{item['source_file']}` row {item['row_number']}")
        lines += [f"Limitations: {finding['limitations']}", ""]
    if not findings:
        lines.append("No findings were produced by the current deterministic rules.")
    lines += [
        "## 6. Integrity and validation", "",
        "The SHA-256 manifest is an integrity baseline for the source files at the time it was created. Verification detects later changes, missing files and added files. It is not, by itself, a complete legal chain-of-custody record.",
        "", "## 7. Examiner checklist", "",
        "- Confirm source provenance, acquisition method and authorization.",
        "- Confirm timezone, clock drift and timestamp reliability before ordering events.",
        "- Verify every referenced evidence ID against the original source file and row.",
        "- Review false positives, missing logs and alternative explanations.",
        "- Treat contradictions as review flags, not proof of deception.",
        "- Preserve the original evidence and record every handling action separately.",
        "", "## 8. Limitations", "",
        "This is a training prototype using synthetic case data and deterministic rules. Domain similarity does not establish causation or maliciousness. Absence of a record does not prove an event did not occur. The simplified STIX export is an indicator subset, not a complete threat-intelligence package.",
    ]
    (out / "tracegraph_investigation_report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("TraceGraph investigation report generated.")

if __name__ == "__main__":
    main()
