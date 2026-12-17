from __future__ import annotations

import hashlib
from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.engine import URL
from sqlalchemy.orm import Session

from backend.app.database import create_database_engine
from backend.app.main import create_app
from backend.app.models import Evidence


@pytest.fixture
def client(tmp_path) -> Iterator[TestClient]:
    database_url = URL.create("sqlite", database=str(tmp_path / "investigation_test.db"))
    with TestClient(
        create_app(
            database_url,
            evidence_root=tmp_path / "evidence",
            max_upload_bytes=4096,
        )
    ) as test_client:
        yield test_client


def create_case(client: TestClient, name: str = "Investigation case") -> str:
    response = client.post("/api/cases", json={"name": name})
    assert response.status_code == 201
    return response.json()["case_id"]


def upload(client: TestClient, case_id: str, filename: str, content: bytes) -> dict:
    response = client.post(
        f"/api/cases/{case_id}/evidence",
        files=[("files", (filename, content, "application/octet-stream"))],
    )
    assert response.status_code == 201
    return response.json()[0]


def investigate(
    client: TestClient,
    case_id: str,
    question: str,
    *,
    retrieval_mode: str = "tfidf",
    top_k: int = 5,
    expand_graph: bool = False,
):
    return client.post(
        f"/api/cases/{case_id}/investigate",
        json={
            "question": question,
            "retrieval_mode": retrieval_mode,
            "top_k": top_k,
            "expand_graph": expand_graph,
        },
    )


def test_investigation_retrieves_csv_with_file_and_record_provenance(client: TestClient):
    case_id = create_case(client)
    evidence = upload(
        client,
        case_id,
        "dns_events.csv",
        b"event,domain\nDNS query,example.test\n",
    )

    response = investigate(client, case_id, "DNS query example.test")

    assert response.status_code == 200
    result = response.json()
    assert result["processing_status"] == "completed"
    assert result["retrieval_mode"] == "tfidf"
    assert result["answer"] is None
    assert len(result["retrieved_evidence"]) == 1
    finding = result["retrieved_evidence"][0]
    assert finding["source_filename"] == "dns_events.csv"
    assert finding["source_record_reference"] == "line:2"
    assert finding["uploaded_evidence_ids"] == [evidence["evidence_id"]]
    assert finding["source_references"] == [{
        "uploaded_evidence_id": evidence["evidence_id"],
        "record_id": finding["source_references"][0]["record_id"],
        "filename": "dns_events.csv",
        "source_reference": "line:2",
    }]
    assert finding["retrieval_role"] == "retrieved"
    assert finding["relevance_score"] > 0


def test_investigation_can_generate_answer_when_requested(client: TestClient, monkeypatch):
    import backend.app.investigation.service as investigation_service

    case_id = create_case(client)
    upload(client, case_id, "dns_events.csv", b"event,domain\nDNS query,example.test\n")
    generated = {}

    def fake_generate_answer(question, evidence_items):
        generated["question"] = question
        generated["evidence_items"] = evidence_items
        return {
            "available": True,
            "model": "test-model",
            "answer": "A DNS query referenced example.test [E-CSV-001].",
            "cited_ids": ["E-CSV-001"],
            "invalid_cited_ids": [],
            "uncited": False,
            "valid": True,
            "warning": None,
            "limitation": "Test answer.",
        }

    monkeypatch.setattr(investigation_service, "generate_rag_answer", fake_generate_answer)
    response = client.post(
        f"/api/cases/{case_id}/investigate",
        json={
            "question": "DNS query example.test",
            "retrieval_mode": "tfidf",
            "expand_graph": False,
            "generate_answer": True,
        },
    )

    assert response.status_code == 200
    result = response.json()
    assert result["answer"]["valid"] is True
    assert generated["question"] == "DNS query example.test"
    assert generated["evidence_items"][0]["evidence_id"] == result["retrieved_evidence"][0]["evidence_id"]


def test_investigation_retrieves_txt_records(client: TestClient):
    case_id = create_case(client)
    upload(
        client,
        case_id,
        "network_notes.txt",
        b"Observed outbound connection to 203.0.113.44 at noon\n",
    )

    response = investigate(client, case_id, "outbound connection 203.0.113.44")

    assert response.status_code == 200
    finding = response.json()["retrieved_evidence"][0]
    assert finding["source_filename"] == "network_notes.txt"
    assert finding["source_record_reference"] == "line:1"
    assert finding["record"] == {"text": "Observed outbound connection to 203.0.113.44 at noon"}


def test_hybrid_investigation_uses_existing_rrf_retrieval(client: TestClient, monkeypatch):
    import scripts.rag_semantic as rag_semantic

    case_id = create_case(client)
    upload(client, case_id, "events.csv", b"event\ncredential reset completed\n")
    monkeypatch.setattr(
        rag_semantic,
        "get_embedder",
        lambda *args, **kwargs: (
            lambda texts: [[1.0, 0.0] for _ in texts],
            None,
        ),
    )

    response = investigate(
        client,
        case_id,
        "credential reset",
        retrieval_mode="hybrid",
        top_k=1,
    )

    assert response.status_code == 200
    result = response.json()
    assert result["semantic_available"] is True
    assert result["retrieval_mode"] == "hybrid"
    assert result["retrieved_evidence"][0]["relevance_score"] > 0


def test_graph_expansion_adds_traceable_shared_domain_evidence(client: TestClient):
    case_id = create_case(client)
    upload(
        client,
        case_id,
        "browser.csv",
        b"event,domain\ntrigger phrase,shared.example\n",
    )
    upload(
        client,
        case_id,
        "dns.txt",
        b"Observed lookup of shared.example\n",
    )

    response = investigate(
        client,
        case_id,
        "trigger phrase",
        top_k=1,
        expand_graph=True,
    )

    assert response.status_code == 200
    findings = response.json()["retrieved_evidence"]
    assert [item["retrieval_role"] for item in findings] == ["retrieved", "expanded"]
    expanded = findings[1]
    assert expanded["source_filename"] == "dns.txt"
    assert expanded["source_record_reference"] == "line:1"
    assert expanded["expanded_from"] == findings[0]["evidence_id"]
    assert expanded["expanded_from_sources"] == findings[0]["source_references"]
    assert "shared_domain:shared.example" in expanded["relationship"]
    assert response.json()["validation"]["graph_provenance_checked"] is True


def test_graph_does_not_treat_evidence_filenames_as_domains(client: TestClient):
    case_id = create_case(client)
    upload(
        client,
        case_id,
        "first.csv",
        b"event,details\ntrigger phrase,backup.csv\n",
    )
    upload(client, case_id, "second.txt", b"Observed backup.csv\n")

    response = investigate(
        client,
        case_id,
        "trigger phrase",
        top_k=1,
        expand_graph=True,
    )

    assert response.status_code == 200
    findings = response.json()["retrieved_evidence"]
    assert len(findings) == 1
    assert findings[0]["retrieval_role"] == "retrieved"


def test_empty_and_invalid_case_investigations(client: TestClient):
    case_id = create_case(client)

    empty = investigate(client, case_id, "anything")
    assert empty.status_code == 200
    assert empty.json()["processing_status"] == "empty"
    assert empty.json()["retrieved_evidence"] == []

    missing = investigate(client, "unknown-case", "anything")
    assert missing.status_code == 404


def test_case_isolation_and_exact_duplicate_record_provenance(client: TestClient):
    first_case = create_case(client, "First case")
    second_case = create_case(client, "Second case")
    first = upload(
        client,
        first_case,
        "first.csv",
        b"event,domain\nuniquequasar marker,shared.example\n",
    )
    second = upload(
        client,
        first_case,
        "second.csv",
        b"domain,event\nshared.example,uniquequasar marker\n",
    )
    upload(
        client,
        second_case,
        "other.csv",
        b"event,domain\nunrelatedxylophone,other.example\n",
    )

    deduped = investigate(client, first_case, "uniquequasar marker")
    assert deduped.status_code == 200
    findings = deduped.json()["retrieved_evidence"]
    assert len(findings) == 1
    assert set(findings[0]["uploaded_evidence_ids"]) == {
        first["evidence_id"],
        second["evidence_id"],
    }
    assert len(findings[0]["source_references"]) == 2

    isolated = investigate(client, first_case, "unrelatedxylophone")
    assert isolated.status_code == 200
    assert isolated.json()["retrieved_evidence"] == []
    assert isolated.json()["processing_status"] == "no_matches"


def test_identical_csv_and_json_records_keep_both_source_references(client: TestClient):
    case_id = create_case(client)
    csv_evidence = upload(
        client,
        case_id,
        "dns.csv",
        b"event,domain\nDNS query,shared.example\n",
    )
    json_evidence = upload(
        client,
        case_id,
        "dns.json",
        b'{"domain":"shared.example","event":"DNS query"}',
    )

    response = investigate(client, case_id, "DNS query shared.example")

    assert response.status_code == 200
    findings = response.json()["retrieved_evidence"]
    assert len(findings) == 1
    assert set(findings[0]["uploaded_evidence_ids"]) == {
        csv_evidence["evidence_id"],
        json_evidence["evidence_id"],
    }
    assert {
        (source["filename"], source["source_reference"])
        for source in findings[0]["source_references"]
    } == {("dns.csv", "line:2"), ("dns.json", "record:1")}


def test_missing_and_partial_records_are_reported(client: TestClient, tmp_path):
    case_id = create_case(client)
    partial_upload = client.post(
        f"/api/cases/{case_id}/evidence",
        files=[("files", ("partial.csv", b"event,value\nvalid,1\nmalformed\n", "text/csv"))],
    )
    assert partial_upload.status_code == 201

    engine = create_database_engine(
        URL.create("sqlite", database=str(tmp_path / "investigation_test.db"))
    )
    missing_record_id = "00000000-0000-0000-0000-000000000001"
    source_content = b"missing extracted record"
    try:
        with Session(engine) as db:
            db.add(
                Evidence(
                    evidence_id=missing_record_id,
                    case_id=case_id,
                    original_filename="missing.json",
                    stored_path=f"{case_id}/{missing_record_id}/original.json",
                    file_format="json",
                    sha256_hash=hashlib.sha256(source_content).hexdigest(),
                    file_size=len(source_content),
                    processing_status="partial",
                    parsing_error="One malformed record was skipped.",
                )
            )
            db.commit()
    finally:
        engine.dispose()

    response = investigate(client, case_id, "valid value")

    assert response.status_code == 200
    result = response.json()
    assert result["processing_status"] == "partial"
    assert any("malformed" in error for error in result["errors"])
    assert any("no extracted records" in error for error in result["errors"])
    assert result["retrieved_evidence"][0]["source_filename"] == "partial.csv"
