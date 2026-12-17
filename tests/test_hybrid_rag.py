from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.common import build_evidence_index
from scripts.forensic_rag import retrieve
from scripts.rag_eval import evaluate_retrieval, recall_at_k, validate_benchmark
from scripts.rag_hybrid import expand_with_graph, reciprocal_rank_fusion, validate_results
from scripts.rag_semantic import semantic_retrieve
from scripts.rag_verbalizer import verbalize_evidence_index, verbalize_record

SAMPLE_CASE = ROOT / "data" / "case_alpha"


def _make_keyword_mock_embedder():
    """Deterministic mock embedder mapping forensic concepts into 4D vectors."""

    def embed(texts: list[str]) -> list[list[float]]:
        vectors: list[list[float]] = []
        for text in texts:
            low = text.lower()
            v_browser = 1.0 if any(w in low for w in ("browser", "web page", "visit", "login", "banksecure verification", "open")) else 0.0
            v_download = 1.0 if any(w in low for w in ("download", "executable", "accountdetails.exe", "saved", "sha-256")) else 0.0
            v_network = 1.0 if any(w in low for w in ("network", "tls", "port", "ip", "connection")) else 0.0
            v_claim = 1.0 if any(w in low for w in ("claim", "deny", "denied", "negative_event", "monitored")) else 0.0
            if v_browser == v_download == v_network == v_claim == 0.0:
                v_browser = 0.05
            vectors.append([v_browser, v_download, v_network, v_claim])
        return vectors

    return embed


# 1 & 2. Natural-language verbalization + preservation of original values and provenance
def test_verbalizer_supports_all_sources_and_preserves_values():
    items = [
        {
            "evidence_id": "E-BROWSER-001",
            "source_file": "browser_history.csv",
            "row_number": 2,
            "record": {
                "timestamp": "2026-07-01 10:14:59",
                "title": "BankSecure Verification",
                "url": "http://banksecure-verification.com/login",
            },
        },
        {
            "evidence_id": "E-DOWNLOAD-001",
            "source_file": "downloads.csv",
            "row_number": 2,
            "record": {
                "timestamp": "2026-07-01 10:20:00",
                "filename": "AccountDetails.exe",
                "sha256": "abcd1234",
                "source_url": "http://banksecure-verification.com/download/AccountDetails.exe",
                "size_bytes": "384512",
            },
        },
        {
            "evidence_id": "E-NETWORK-001",
            "source_file": "network_logs.csv",
            "row_number": 2,
            "record": {
                "timestamp": "2026-07-01 10:20:22",
                "src_ip": "10.10.4.23",
                "dst_ip": "192.168.10.45",
                "dst_port": "443",
                "protocol": "TLS",
                "domain": "banksecure-verification.com",
                "bytes_out": "982",
                "bytes_in": "5481",
            },
        },
        {
            "evidence_id": "E-CLAIM-001",
            "source_file": "claims.csv",
            "row_number": 2,
            "record": {
                "claim_id": "CLM-001",
                "speaker": "Witness A",
                "claim_text": "No file was downloaded.",
                "claim_type": "negative_event",
                "event_type": "download",
                "entity": "banksecure-verification.com",
                "window_start": "2026-07-01 10:00:00",
                "window_end": "2026-07-01 10:25:00",
            },
        },
        {
            "evidence_id": "E-NARRATIVE-001",
            "source_file": "conversation.txt",
            "row_number": 1,
            "record": {"text": "Alice received an email from support@banksecure.com."},
        },
        {
            "evidence_id": "E-USB_EVENTS-001",
            "source_file": "usb_events.csv",
            "row_number": 2,
            "record": {"device": "SanDisk", "serial": "SN-991"},
        },
    ]

    enriched = verbalize_evidence_index(items)
    assert len(enriched) == 6
    assert "Browser history visit" in enriched[0]["verbalized_text"]
    assert "http://banksecure-verification.com/login" in enriched[0]["verbalized_text"]
    assert "2026-07-01 10:14:59" in enriched[0]["verbalized_text"]

    assert "File download event" in enriched[1]["verbalized_text"]
    assert "AccountDetails.exe" in enriched[1]["verbalized_text"]
    assert "abcd1234" in enriched[1]["verbalized_text"]

    assert "Network connection log" in enriched[2]["verbalized_text"]
    assert "10.10.4.23" in enriched[2]["verbalized_text"]
    assert "192.168.10.45" in enriched[2]["verbalized_text"]

    assert "Recorded claim CLM-001" in enriched[3]["verbalized_text"]
    assert "No file was downloaded." in enriched[3]["verbalized_text"]

    assert "Narrative statement" in enriched[4]["verbalized_text"]
    assert "support@banksecure.com" in enriched[4]["verbalized_text"]

    assert "usb_events.csv" in enriched[5]["verbalized_text"]
    assert "SanDisk" in enriched[5]["verbalized_text"]

    # Deterministic and preserves original record dict
    assert verbalize_record(items[0]) == verbalize_record(items[0])
    assert enriched[0]["record"] == items[0]["record"]
    assert enriched[0]["evidence_id"] == "E-BROWSER-001"
    assert enriched[0]["row_number"] == 2


# 3. Empty and malformed evidence handling
def test_empty_and_malformed_evidence_handling(tmp_path):
    assert verbalize_record("not-a-dict") == ""  # type: ignore[arg-type]
    malformed_item = {"evidence_id": "E-BAD-001", "source_file": "browser_history.csv", "row_number": 2, "record": None}
    text = verbalize_record(malformed_item)
    assert "Browser history visit" in text

    empty_case = tmp_path / "empty_case"
    empty_case.mkdir()
    res = retrieve(empty_case, "anything", embedder=_make_keyword_mock_embedder())
    assert res["top_evidence"] == []
    assert res["retrieval_mode"] == "empty"
    assert res["validation"]["valid"] is True

    sem_empty = semantic_retrieve([], "query", embedder=_make_keyword_mock_embedder())
    assert sem_empty["results"] == []


# 4 & 5. Semantic retrieval using mock backend + deterministic tie-breaking
def test_semantic_retrieval_mock_backend_and_deterministic_ties():
    evidence = build_evidence_index(SAMPLE_CASE)
    res = semantic_retrieve(
        evidence,
        "Which web pages did the user visit?",
        embedder=_make_keyword_mock_embedder(),
    )
    assert res["available"] is True
    top_ids = [item["evidence_id"] for item in res["results"][:3]]
    # E-BROWSER-001 and E-BROWSER-002 tie on mock browser vector and must sort by evidence_id.
    assert top_ids[0] == "E-BROWSER-001"
    assert top_ids[1] == "E-BROWSER-002"
    assert all(item["source_file"] and item["row_number"] for item in res["results"])


# 6, 7 & 8. RRF calculation, missing docs in one ranking, duplicate prevention
def test_reciprocal_rank_fusion_math_missing_docs_and_dedup():
    tfidf = [
        {"evidence_id": "E-A", "source_file": "a.csv", "row_number": 2, "record": {"x": "1"}, "score": 0.9},
        {"evidence_id": "E-A", "source_file": "a.csv", "row_number": 2, "record": {"x": "1"}, "score": 0.8},  # duplicate
        {"evidence_id": "E-B", "source_file": "b.csv", "row_number": 2, "record": {"x": "2"}, "score": 0.4},
    ]
    semantic = [
        {"evidence_id": "E-B", "source_file": "b.csv", "row_number": 2, "record": {"x": "2"}, "score": 0.95},
        {"evidence_id": "E-C", "source_file": "c.csv", "row_number": 2, "record": {"x": "3"}, "score": 0.70},
    ]
    fused = reciprocal_rank_fusion({"tfidf": tfidf, "semantic": semantic}, k=60)
    ids = [row["evidence_id"] for row in fused]
    assert len(ids) == len(set(ids)) == 3

    by_id = {row["evidence_id"]: row for row in fused}
    # E-B is rank 2 in tfidf (1/62) + rank 1 in semantic (1/61)
    expected_b = round(1.0 / 62.0 + 1.0 / 61.0, 6)
    expected_a = round(1.0 / 61.0, 6)  # missing from semantic
    expected_c = round(1.0 / 62.0, 6)  # missing from tfidf
    assert by_id["E-B"]["rrf_score"] == pytest.approx(expected_b, abs=1e-6)
    assert by_id["E-A"]["rrf_score"] == pytest.approx(expected_a, abs=1e-6)
    assert by_id["E-C"]["rrf_score"] == pytest.approx(expected_c, abs=1e-6)
    assert ids == ["E-B", "E-A", "E-C"]
    assert by_id["E-B"]["component_ranks"] == {"tfidf": 2, "semantic": 1}
    assert by_id["E-A"]["component_ranks"] == {"tfidf": 1}


# 9, 10, 11, 12, 13. Graph expansion (outgoing/incoming, shared entity, case exclusion, 1-hop limit, labels)
def test_graph_expansion_bidirectional_shared_entity_and_one_hop_boundaries():
    evidence = [
        {"evidence_id": "E-BROWSER-001", "source_file": "browser_history.csv", "row_number": 2, "record": {"url": "http://evil.test/login"}},
        {"evidence_id": "E-DOWNLOAD-001", "source_file": "downloads.csv", "row_number": 2, "record": {"filename": "drop.exe", "source_url": "http://evil.test/drop.exe"}},
        {"evidence_id": "E-NETWORK-001", "source_file": "network_logs.csv", "row_number": 2, "record": {"domain": "evil.test", "dst_ip": "1.2.3.4"}},
        {"evidence_id": "E-NETWORK-002", "source_file": "network_logs.csv", "row_number": 3, "record": {"domain": "secondhop.test", "dst_ip": "1.2.3.4"}},
        {"evidence_id": "E-UNRELATED-001", "source_file": "browser_history.csv", "row_number": 3, "record": {"url": "https://safe.test"}},
        {"evidence_id": "E-NARRATIVE-001", "source_file": "conversation.txt", "row_number": 1, "record": {"text": "Witness statement"}},
    ]
    graph_data = {
        "nodes": [
            {"id": "case::tracegraph", "type": "case", "label": "Case"},
            {"id": "evidence::E-BROWSER-001", "type": "evidence", "evidence_id": "E-BROWSER-001"},
            {"id": "evidence::E-DOWNLOAD-001", "type": "evidence", "evidence_id": "E-DOWNLOAD-001"},
            {"id": "evidence::E-NETWORK-001", "type": "evidence", "evidence_id": "E-NETWORK-001"},
            {"id": "evidence::E-NETWORK-002", "type": "evidence", "evidence_id": "E-NETWORK-002"},
            {"id": "evidence::E-UNRELATED-001", "type": "evidence", "evidence_id": "E-UNRELATED-001"},
            {"id": "evidence::E-NARRATIVE-001", "type": "evidence", "evidence_id": "E-NARRATIVE-001"},
            {"id": "event::E-BROWSER-001", "type": "event", "evidence_id": "E-BROWSER-001"},
            {"id": "event::E-DOWNLOAD-001", "type": "event", "evidence_id": "E-DOWNLOAD-001"},
            {"id": "event::E-NETWORK-001", "type": "event", "evidence_id": "E-NETWORK-001"},
            {"id": "event::E-NETWORK-002", "type": "event", "evidence_id": "E-NETWORK-002"},
            {"id": "event::E-UNRELATED-001", "type": "event", "evidence_id": "E-UNRELATED-001"},
            {"id": "ip::1.2.3.4", "type": "ip_address", "label": "1.2.3.4"},
        ],
        "edges": [
            # Hub edges that MUST be ignored
            {"from": "case::tracegraph", "to": "evidence::E-BROWSER-001", "relationship": "contains_evidence"},
            {"from": "case::tracegraph", "to": "evidence::E-UNRELATED-001", "relationship": "contains_evidence"},
            {"from": "case::tracegraph", "to": "evidence::E-NARRATIVE-001", "relationship": "contains_evidence"},
            # Directed correlation edges: E-BROWSER-001 -> E-DOWNLOAD-001 -> E-NETWORK-001
            {"from": "event::E-BROWSER-001", "to": "event::E-DOWNLOAD-001", "relationship": "correlated_by_domain", "shared_domain": "evil.test"},
            {"from": "event::E-DOWNLOAD-001", "to": "event::E-NETWORK-001", "relationship": "correlated_by_domain", "shared_domain": "evil.test"},
            # Shared IP edge connecting E-NETWORK-001 and E-NETWORK-002 (2 hops away from E-DOWNLOAD-001)
            {"from": "event::E-NETWORK-001", "to": "ip::1.2.3.4", "relationship": "dst_ip"},
            {"from": "event::E-NETWORK-002", "to": "ip::1.2.3.4", "relationship": "dst_ip"},
        ],
    }

    # Test 1: Seed = E-DOWNLOAD-001 expands BOTH incoming (E-BROWSER-001) and outgoing (E-NETWORK-001),
    # does NOT expand 2-hop E-NETWORK-002 or E-UNRELATED-001 via case::tracegraph.
    seed = [{"score": 0.5, **evidence[1]}]
    expanded, warnings = expand_with_graph(seed, evidence, graph_data=graph_data, max_expanded=5)
    assert not warnings
    ids = [row["evidence_id"] for row in expanded]
    assert ids[0] == "E-DOWNLOAD-001"
    assert expanded[0]["retrieval_role"] == "retrieved"
    assert "expanded_from" not in expanded[0]
    assert set(ids[1:]) == {"E-BROWSER-001", "E-NETWORK-001"}
    assert "E-NETWORK-002" not in ids
    assert "E-UNRELATED-001" not in ids
    for row in expanded[1:]:
        assert row["retrieval_role"] == "expanded"
        assert row["expanded_from"] == "E-DOWNLOAD-001"
        assert "correlated_by_domain" in row["relationship"]

    # Test 2: Seed = E-NETWORK-001 expands incoming correlation E-DOWNLOAD-001 AND shared IP E-NETWORK-002
    seed_net = [{"score": 0.5, **evidence[2]}]
    expanded_net, _ = expand_with_graph(seed_net, evidence, graph_data=graph_data, max_expanded=5)
    net_ids = [row["evidence_id"] for row in expanded_net]
    assert net_ids[0] == "E-NETWORK-001"
    assert set(net_ids[1:]) == {"E-DOWNLOAD-001", "E-NETWORK-002"}
    net2_row = next(r for r in expanded_net if r["evidence_id"] == "E-NETWORK-002")
    assert "shared_ip_address:1.2.3.4" in net2_row["relationship"]

    # Test 3: Narrative seed expands safely to 0 neighbors
    seed_narr = [{"score": 0.3, **evidence[5]}]
    expanded_narr, _ = expand_with_graph(seed_narr, evidence, graph_data=graph_data, max_expanded=5)
    assert [r["evidence_id"] for r in expanded_narr] == ["E-NARRATIVE-001"]


# 14. Citation and provenance validation
def test_citation_and_consistency_validation(tmp_path):
    evidence = build_evidence_index(SAMPLE_CASE)
    out = tmp_path / "out"
    out.mkdir()
    (out / "entities.json").write_text(json.dumps({
        "domains": ["banksecure-verification.com"],
        "filenames": ["AccountDetails.exe"],
        "ip_addresses": ["10.10.4.23", "192.168.10.45"],
        "urls": ["http://banksecure-verification.com/download/AccountDetails.exe"],
        "emails": [],
        "hashes": ["b6f4d1a2f00d2b5f71d1d5d61badcafe00112233445566778899aabbccddeeff"],
    }), encoding="utf-8")

    valid_results = [
        {**evidence[3], "retrieval_role": "retrieved"},  # E-DOWNLOAD-001
        {
            **evidence[4],
            "retrieval_role": "expanded",
            "expanded_from": "E-DOWNLOAD-001",
            "relationship": "correlated_by_domain (banksecure-verification.com)",
        },
    ]
    report = validate_results(
        valid_results,
        evidence,
        question="Check AccountDetails.exe and unknown.exe",
        out_dir=out,
    )
    assert report["valid"] is True
    assert report["retrieved_count"] == 1
    assert report["expanded_count"] == 1
    assert "AccountDetails.exe" in report["entity_consistency"]["matched_query_entities"]
    assert "unknown.exe" in report["entity_consistency"]["unmatched_query_entities"]
    assert any("unknown.exe" in w for w in report["warnings"])

    bad_results = [
        {"evidence_id": "E-FAKE-999", "source_file": "fake.csv", "row_number": 2, "record": {}, "retrieval_role": "retrieved"},
        {**evidence[0], "row_number": 999, "retrieval_role": "retrieved"},
    ]
    bad_report = validate_results(bad_results, evidence)
    assert bad_report["valid"] is False
    assert len(bad_report["invalid_citations"]) == 2


# 15. Recall@k calculations
def test_recall_at_k_and_evaluation_harness():
    assert recall_at_k(["E-1", "E-2", "E-3"], ["E-2", "E-4"], k=1) == 0.0
    assert recall_at_k(["E-1", "E-2", "E-3"], ["E-2", "E-4"], k=3) == 0.5
    assert recall_at_k(["E-1", "E-2", "E-3"], ["E-2", "E-1"], k=5) == 1.0

    graph_data = json.loads((ROOT / "outputs" / "case_alpha" / "graph_data.json").read_text(encoding="utf-8"))
    eval_report = evaluate_retrieval(
        SAMPLE_CASE,
        embedder=_make_keyword_mock_embedder(),
        graph_data=graph_data,
    )
    assert eval_report["semantic_available"] is True
    assert set(eval_report["summary"]) == {
        "tfidf_raw",
        "tfidf_verbalized",
        "semantic",
        "hybrid_rrf",
        "hybrid_plus_graph",
    }
    for metrics in eval_report["summary"].values():
        assert 0.0 <= metrics["recall@1"] <= metrics["recall@3"] <= metrics["recall@5"] <= 1.0


# 16. Graceful operation when embedding model is unavailable
def test_graceful_fallback_when_semantic_model_unavailable(monkeypatch):
    import scripts.forensic_rag as fr
    import scripts.rag_semantic as rs

    monkeypatch.setattr(
        rs,
        "get_embedder",
        lambda *args, **kwargs: (None, "Simulated offline missing model"),
    )
    res = fr.retrieve(SAMPLE_CASE, "Which records support a suspicious browsing and download sequence?", mode="auto")
    assert res["semantic_available"] is False
    assert "tfidf_fallback" in res["retrieval_mode"]
    assert "TF-IDF lexical retrieval fallback" in res["method"]
    assert "semantic" not in res["method"].lower().split("fallback")[0]
    assert len(res["top_evidence"]) > 0
    assert res["validation"]["valid"] is True


# 17. Hardening: record integrity checks (altered content and missing record dict)
def test_validate_results_detects_altered_and_missing_records():
    evidence = build_evidence_index(SAMPLE_CASE)
    altered = {
        **evidence[0],
        "record": {**evidence[0]["record"], "title": "Tampered Title"},
        "retrieval_role": "retrieved",
    }
    missing_rec = {
        "evidence_id": evidence[1]["evidence_id"],
        "source_file": evidence[1]["source_file"],
        "row_number": evidence[1]["row_number"],
        "retrieval_role": "retrieved",
    }
    none_rec = {
        "evidence_id": evidence[2]["evidence_id"],
        "source_file": evidence[2]["source_file"],
        "row_number": evidence[2]["row_number"],
        "record": None,
        "retrieval_role": "retrieved",
    }

    report = validate_results([altered, missing_rec, none_rec], evidence)
    assert report["valid"] is False
    assert len(report["invalid_citations"]) == 3
    reasons = {entry["evidence_id"]: entry["reason"] for entry in report["invalid_citations"]}
    assert "does not match original indexed record" in reasons[evidence[0]["evidence_id"]]
    assert "Missing or invalid record dictionary" in reasons[evidence[1]["evidence_id"]]
    assert "Missing or invalid record dictionary" in reasons[evidence[2]["evidence_id"]]


# 18. Hardening: graph expansion provenance validation (invalid origin, wrong relationship, shared entity, no graph)
def test_validate_results_checks_graph_expansion_provenance():
    evidence = [
        {"evidence_id": "E-BROWSER-001", "source_file": "browser_history.csv", "row_number": 2, "record": {"url": "http://evil.test/login"}},
        {"evidence_id": "E-DOWNLOAD-001", "source_file": "downloads.csv", "row_number": 2, "record": {"filename": "drop.exe"}},
        {"evidence_id": "E-NETWORK-001", "source_file": "network_logs.csv", "row_number": 2, "record": {"dst_ip": "1.2.3.4"}},
        {"evidence_id": "E-NETWORK-002", "source_file": "network_logs.csv", "row_number": 3, "record": {"dst_ip": "1.2.3.4"}},
    ]
    graph_data = {
        "nodes": [
            {"id": "event::E-BROWSER-001", "type": "event", "evidence_id": "E-BROWSER-001"},
            {"id": "event::E-DOWNLOAD-001", "type": "event", "evidence_id": "E-DOWNLOAD-001"},
            {"id": "event::E-NETWORK-001", "type": "event", "evidence_id": "E-NETWORK-001"},
            {"id": "event::E-NETWORK-002", "type": "event", "evidence_id": "E-NETWORK-002"},
            {"id": "ip::1.2.3.4", "type": "ip_address", "label": "1.2.3.4"},
        ],
        "edges": [
            {"from": "event::E-BROWSER-001", "to": "event::E-DOWNLOAD-001", "relationship": "correlated_by_domain", "shared_domain": "evil.test"},
            {"from": "event::E-NETWORK-001", "to": "ip::1.2.3.4", "relationship": "dst_ip"},
            {"from": "event::E-NETWORK-002", "to": "ip::1.2.3.4", "relationship": "dst_ip"},
        ],
    }

    # Valid shared-entity expansion
    valid_shared = [
        {**evidence[2], "retrieval_role": "retrieved"},
        {
            **evidence[3],
            "retrieval_role": "expanded",
            "expanded_from": "E-NETWORK-001",
            "relationship": "shared_ip_address:1.2.3.4 (dst_ip <-> dst_ip)",
        },
    ]
    ok_report = validate_results(valid_shared, evidence, graph_data=graph_data)
    assert ok_report["valid"] is True
    assert ok_report["graph_provenance_checked"] is True

    # Incorrect relationship label (wrong domain / wrong relationship type)
    bad_rel = [
        {**evidence[0], "retrieval_role": "retrieved"},
        {
            **evidence[1],
            "retrieval_role": "expanded",
            "expanded_from": "E-BROWSER-001",
            "relationship": "correlated_by_domain (other.test)",
        },
    ]
    bad_rel_report = validate_results(bad_rel, evidence, graph_data=graph_data)
    assert bad_rel_report["valid"] is False
    assert any("inconsistent with actual graph" in c["reason"] for c in bad_rel_report["invalid_citations"])

    # Invalid origin: E-NETWORK-002 has no 1-hop edge from E-BROWSER-001, plus non-retrieved origin
    bad_origin = [
        {**evidence[0], "retrieval_role": "retrieved"},
        {
            **evidence[3],
            "retrieval_role": "expanded",
            "expanded_from": "E-BROWSER-001",
            "relationship": "correlated_by_domain (evil.test)",
        },
        {
            **evidence[1],
            "retrieval_role": "expanded",
            "expanded_from": "E-MISSING-999",
            "relationship": "correlated_by_domain (evil.test)",
        },
    ]
    bad_origin_report = validate_results(bad_origin, evidence, graph_data=graph_data)
    assert bad_origin_report["valid"] is False
    assert len(bad_origin_report["invalid_citations"]) >= 2

    # Missing graph emits graceful warning without failing structurally valid provenance
    no_graph_report = validate_results(valid_shared, evidence, out_dir=None, graph_data=None)
    assert no_graph_report["valid"] is True
    assert no_graph_report["graph_provenance_checked"] is False
    assert any("could not be independently checked" in w for w in no_graph_report["warnings"])


# 19. Hardening: benchmark validation (unknown IDs, empty questions, duplicate expected IDs)
def test_benchmark_validation_and_duplicate_handling():
    evidence = build_evidence_index(SAMPLE_CASE)

    with pytest.raises(ValueError, match="unknown evidence ID 'E-DOES-NOT-EXIST'"):
        validate_benchmark(
            [{"id": "BAD1", "question": "Valid question?", "expected_ids": ["E-DOES-NOT-EXIST"]}],
            evidence,
        )

    with pytest.raises(ValueError, match="empty or invalid question"):
        validate_benchmark(
            [{"id": "BAD2", "question": "   ", "expected_ids": ["E-BROWSER-001"]}],
            evidence,
        )

    with pytest.raises(ValueError, match="at least one expected evidence ID"):
        validate_benchmark(
            [{"id": "BAD3", "question": "Valid question?", "expected_ids": []}],
            evidence,
        )

    normalized, warnings = validate_benchmark(
        [{"id": "DUP1", "question": "Check download", "expected_ids": ["E-DOWNLOAD-001", "E-DOWNLOAD-001"]}],
        evidence,
    )
    assert normalized[0]["expected_ids"] == ["E-DOWNLOAD-001"]
    assert any("duplicate expected_ids" in w for w in warnings)

    eval_dup = evaluate_retrieval(
        SAMPLE_CASE,
        benchmark=[{"id": "DUP1", "question": "Check AccountDetails.exe download", "expected_ids": ["E-DOWNLOAD-001", "E-DOWNLOAD-001"]}],
        embedder=_make_keyword_mock_embedder(),
    )
    assert eval_dup["summary"]["tfidf_raw"]["recall@1"] == 1.0
    assert eval_dup["benchmark_warnings"]


# 20. Hardening: raw vs verbalized TF-IDF baseline distinction
def test_raw_vs_verbalized_tfidf_evaluation():
    eval_report = evaluate_retrieval(
        SAMPLE_CASE,
        embedder=_make_keyword_mock_embedder(),
    )
    assert "tfidf_raw" in eval_report["summary"]
    assert "tfidf_verbalized" in eval_report["summary"]
    assert "raw-value" in eval_report["mode_descriptions"]["tfidf_raw"].lower()
    assert "verbalized" in eval_report["mode_descriptions"]["tfidf_verbalized"].lower()

    # On a schema-descriptive query ("Which network connection log was recorded?"),
    # raw-value TF-IDF has zero lexical overlap with network_logs.csv values (so E-NETWORK-001 ranks last alphabetically),
    # whereas verbalized TF-IDF matches "Network connection log" directly at rank 1.
    focused = evaluate_retrieval(
        SAMPLE_CASE,
        benchmark=[{
            "id": "NET1",
            "question": "Which network connection log was recorded?",
            "expected_ids": ["E-NETWORK-001"],
        }],
        embedder=_make_keyword_mock_embedder(),
    )
    assert focused["summary"]["tfidf_raw"]["recall@5"] == 0.0
    assert focused["summary"]["tfidf_verbalized"]["recall@1"] == 1.0


def test_tfidf_evaluation_excludes_zero_score_results():
    benchmark = [{
        "id": "Q2",
        "question": "Which web pages did the user open before the executable was saved?",
        "expected_ids": ["E-BROWSER-001", "E-BROWSER-002"],
    }]
    report = evaluate_retrieval(
        SAMPLE_CASE,
        benchmark=benchmark,
        embedder=_make_keyword_mock_embedder(),
    )

    for use_verbalized, mode_name in (
        (False, "tfidf_raw"),
        (True, "tfidf_verbalized"),
    ):
        normal_retrieval = retrieve(
            SAMPLE_CASE,
            benchmark[0]["question"],
            mode="tfidf",
            top_k=5,
            expand_graph=False,
            use_verbalized_tfidf=use_verbalized,
        )
        normal_by_id = {item["evidence_id"]: item for item in normal_retrieval["top_evidence"]}
        assert all(normal_by_id[evidence_id]["score"] == 0.0 for evidence_id in benchmark[0]["expected_ids"])

        query_result = report["per_query"][mode_name][0]
        assert not set(benchmark[0]["expected_ids"]).intersection(query_result["retrieved_ids"])
        assert query_result["recall@5"] == 0.0
