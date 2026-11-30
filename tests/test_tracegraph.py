from __future__ import annotations
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.extract_entities import extract
from scripts.correlate_evidence import correlate
from scripts.detect_contradictions import detect
from scripts.timeline_fusion import build_timeline
from scripts.chain_of_custody import create_manifest, verify_manifest
from scripts.common import normalize_domain
from scripts.explainable_findings import generate_findings
from scripts.build_dashboard import build_dashboard

SAMPLE_CASE = ROOT / "data" / "case_alpha"


def test_entity_extractor_removes_url_trailing_punctuation_and_invalid_ip():
    result = extract("Visit https://example.test/login. Contact a@b.test. IP 999.1.1.1 and 192.168.1.2")
    assert result["urls"] == ["https://example.test/login"]
    assert result["ip_addresses"] == ["192.168.1.2"]
    assert "example.test" in result["domains"]
    assert "b.test" in result["domains"]


def test_domain_normalization_handles_urls_and_ports():
    assert normalize_domain("https://Example.COM:443/path?q=1") == "example.com"
    assert normalize_domain("Example.COM") == "example.com"


def test_sample_case_has_cross_source_domain_correlations():
    results = correlate(SAMPLE_CASE, max_gap_minutes=10)
    assert len(results) >= 4
    assert all(item["shared_domain"] == "banksecure-verification.com" for item in results)
    assert all(item["evidence_a"].startswith("E-") and item["evidence_b"].startswith("E-") for item in results)


def test_sample_case_flags_claim_vs_download_conflict():
    results = detect(SAMPLE_CASE)
    assert len(results) == 1
    assert results[0]["status"] == "CONTRADICTION"
    assert results[0]["matching_evidence"][0]["source_file"] == "downloads.csv"
    assert results[0]["matching_evidence"][0]["evidence_id"] == "E-DOWNLOAD-001"


def test_timeline_retains_row_level_provenance_and_is_ordered():
    timeline = build_timeline(SAMPLE_CASE)
    assert len(timeline) == 5
    assert all(item["evidence_id"] and item["source_file"] and item["row_number"] for item in timeline)
    timestamps = [item["parsed_timestamp"] for item in timeline]
    assert timestamps == sorted(timestamps)


def test_integrity_manifest_detects_changes_and_new_files(tmp_path):
    case = tmp_path / "case"
    out = tmp_path / "out"
    case.mkdir()
    target = case / "evidence.txt"
    target.write_text("original", encoding="utf-8")
    create_manifest(case, out)
    assert verify_manifest(case, out)[0]["status"] == "UNCHANGED"
    target.write_text("modified", encoding="utf-8")
    (case / "new.txt").write_text("new", encoding="utf-8")
    statuses = {row["relative_path"]: row["status"] for row in verify_manifest(case, out)}
    assert statuses["evidence.txt"] == "MODIFIED"
    assert statuses["new.txt"] == "NEW_FILE"


def test_generated_findings_retain_source_evidence(tmp_path):
    out = tmp_path / "out"
    out.mkdir()
    (out / "evidence_index.json").write_text(json.dumps([
        {"evidence_id": "E-BROWSER-001", "source_file": "browser_history.csv", "row_number": 2, "record": {"url": "https://x.test"}},
        {"evidence_id": "E-DOWNLOAD-001", "source_file": "downloads.csv", "row_number": 2, "record": {"source_url": "https://x.test"}},
    ]), encoding="utf-8")
    (out / "correlations.json").write_text(json.dumps([{
        "correlation_id": "COR-001", "shared_domain": "x.test", "source_a": "browser", "evidence_a": "E-BROWSER-001",
        "source_b": "download", "evidence_b": "E-DOWNLOAD-001", "time_gap_seconds": 30
    }]), encoding="utf-8")
    (out / "contradictions.json").write_text("[]", encoding="utf-8")
    findings = generate_findings(out)
    assert findings
    assert len(findings[0]["supporting_evidence"]) == 2
    assert all(item["source_file"] and item["row_number"] for item in findings[0]["supporting_evidence"])


def test_dashboard_is_generated_as_self_contained_html(tmp_path):
    out = tmp_path / "case_alpha"
    out.mkdir()
    (out / "timeline.json").write_text("[]", encoding="utf-8")
    (out / "correlations.json").write_text("[]", encoding="utf-8")
    (out / "contradictions.json").write_text("[]", encoding="utf-8")
    (out / "explainable_findings.json").write_text("[]", encoding="utf-8")
    (out / "evidence_index.json").write_text("[]", encoding="utf-8")
    (out / "graph_summary.json").write_text("{}", encoding="utf-8")
    (out / "graph_data.json").write_text('{"nodes":[],"edges":[]}', encoding="utf-8")
    (out / "evidence_manifest.csv").write_text("relative_path,size_bytes,sha256,captured_at_utc\n", encoding="utf-8")
    page = build_dashboard(out)
    html = page.read_text(encoding="utf-8")
    assert "TraceGraph Investigation Workspace" in html
    assert "tracegraph-data" in html
    assert "https://" not in html  # no external JS/CSS CDN dependency
