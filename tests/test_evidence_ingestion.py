from __future__ import annotations

from collections.abc import Iterator
import hashlib
import io
import sqlite3
import socket

import dpkt
import pytest
from fastapi.testclient import TestClient
from pypdf import PdfWriter
from sqlalchemy.orm import Session
from sqlalchemy.engine import URL

from backend.app.database import create_database_engine
from backend.app.ingestion.adapters import parse_evidence_file
from backend.app.ingestion.forensic import to_forensic_evidence_index
from backend.app.ingestion.types import EvidenceParsingError
from backend.app.main import create_app
from backend.app.models import Evidence, EvidenceRecord


@pytest.fixture
def client(tmp_path) -> Iterator[TestClient]:
    database_url = URL.create("sqlite", database=str(tmp_path / "ingestion_test.db"))
    app = create_app(
        database_url,
        evidence_root=tmp_path / "stored_evidence",
        max_upload_bytes=2048,
    )
    with TestClient(app) as test_client:
        yield test_client


def create_case(client: TestClient) -> str:
    response = client.post("/api/cases", json={"name": "Ingestion test"})
    assert response.status_code == 201
    return response.json()["case_id"]


def test_upload_multiple_files_preserves_hash_and_supports_case_endpoints(
    client: TestClient,
    tmp_path,
):
    case_id = create_case(client)
    csv_content = b"timestamp,domain\n2026-01-01T10:00:00Z,example.test\n"
    json_content = b'{"event":"dns_query","domain":"example.test"}\n'
    dns_log_content = b"#fields\tquery\tqtype_name\nexample.test\tA\n"
    response = client.post(
        f"/api/cases/{case_id}/evidence",
        files=[
            ("files", ("dns.csv", csv_content, "text/csv")),
            ("files", ("dns.json", json_content, "application/json")),
            ("files", ("dns.log", dns_log_content, "text/plain")),
        ],
    )

    assert response.status_code == 201
    uploaded = response.json()
    assert len(uploaded) == 3
    csv_item = next(item for item in uploaded if item["original_filename"] == "dns.csv")
    assert csv_item["sha256_hash"] == hashlib.sha256(csv_content).hexdigest()
    assert csv_item["file_size"] == len(csv_content)
    assert csv_item["file_format"] == "csv"
    assert csv_item["processing_status"] == "processed"

    original_path = tmp_path / "stored_evidence" / csv_item["stored_path"]
    assert original_path.read_bytes() == csv_content

    listed = client.get(f"/api/cases/{case_id}/evidence")
    assert listed.status_code == 200
    assert {item["evidence_id"] for item in listed.json()} == {
        item["evidence_id"] for item in uploaded
    }

    metadata = client.get(f"/api/evidence/{csv_item['evidence_id']}")
    assert metadata.status_code == 200
    metadata_item = metadata.json()
    for field in ("evidence_id", "case_id", "original_filename", "sha256_hash", "file_size"):
        assert metadata_item[field] == csv_item[field]

    engine = create_database_engine(
        URL.create("sqlite", database=str(tmp_path / "ingestion_test.db"))
    )
    try:
        with Session(engine) as session:
            stored_evidence = session.get(Evidence, csv_item["evidence_id"])
            assert stored_evidence is not None
            indexed = to_forensic_evidence_index(stored_evidence)
            assert indexed[0]["source_file"] == "dns.csv"
            assert indexed[0]["source_reference"] == "line:2"
            assert indexed[0]["record"] == {
                "timestamp": "2026-01-01T10:00:00Z",
                "domain": "example.test",
            }
    finally:
        engine.dispose()

    download = client.get(f"/api/evidence/{csv_item['evidence_id']}/download")
    assert download.status_code == 200
    assert download.content == csv_content
    assert "dns.csv" in download.headers["content-disposition"]


def test_upload_rejects_missing_case_unsupported_and_unsafe_filename(client: TestClient):
    missing_case = client.post(
        "/api/cases/not-a-case/evidence",
        files=[("files", ("events.csv", b"a,b\n1,2\n", "text/csv"))],
    )
    assert missing_case.status_code == 404

    case_id = create_case(client)
    unsupported = client.post(
        f"/api/cases/{case_id}/evidence",
        files=[("files", ("payload.exe", b"not supported", "application/octet-stream"))],
    )
    assert unsupported.status_code == 415

    unsafe_name = client.post(
        f"/api/cases/{case_id}/evidence",
        files=[("files", ("..\\escape.csv", b"a,b\n1,2\n", "text/csv"))],
    )
    assert unsafe_name.status_code == 400
    assert client.get(f"/api/cases/{case_id}/evidence").json() == []


def test_duplicate_content_is_rejected_without_overwriting(client: TestClient, tmp_path):
    case_id = create_case(client)
    content = b"key,value\nalpha,one\n"
    upload = [("files", ("first.csv", content, "text/csv"))]

    first = client.post(f"/api/cases/{case_id}/evidence", files=upload)
    assert first.status_code == 201
    stored_path = tmp_path / "stored_evidence" / first.json()[0]["stored_path"]
    assert stored_path.read_bytes() == content

    duplicate = client.post(
        f"/api/cases/{case_id}/evidence",
        files=[("files", ("renamed.csv", content, "text/csv"))],
    )
    assert duplicate.status_code == 409
    assert stored_path.read_bytes() == content
    assert len(client.get(f"/api/cases/{case_id}/evidence").json()) == 1


def test_parser_failure_and_partial_parse_errors_are_reported(client: TestClient):
    case_id = create_case(client)
    malformed = client.post(
        f"/api/cases/{case_id}/evidence",
        files=[("files", ("broken.json", b"{broken", "application/json"))],
    )
    assert malformed.status_code == 422
    assert "Invalid JSON" in malformed.json()["detail"]
    assert client.get(f"/api/cases/{case_id}/evidence").json() == []

    partial = client.post(
        f"/api/cases/{case_id}/evidence",
        files=[("files", ("partial.csv", b"event,value\nok,1\nmalformed\n", "text/csv"))],
    )
    assert partial.status_code == 201
    assert partial.json()[0]["processing_status"] == "partial"
    assert "Line 3" in partial.json()[0]["parsing_error"]


def test_file_size_limit_and_missing_evidence(client: TestClient):
    case_id = create_case(client)
    oversized = client.post(
        f"/api/cases/{case_id}/evidence",
        files=[("files", ("large.txt", b"x" * 2049, "text/plain"))],
    )
    assert oversized.status_code == 413

    assert client.get("/api/evidence/unknown").status_code == 404
    assert client.get("/api/evidence/unknown/download").status_code == 404


def test_case_deletion_removes_case_evidence_storage(client: TestClient, tmp_path):
    case_id = create_case(client)
    uploaded = client.post(
        f"/api/cases/{case_id}/evidence",
        files=[("files", ("event.txt", b"event observed\n", "text/plain"))],
    )
    assert uploaded.status_code == 201
    evidence_id = uploaded.json()[0]["evidence_id"]
    case_directory = tmp_path / "stored_evidence" / case_id
    assert case_directory.exists()

    deleted = client.delete(f"/api/cases/{case_id}")
    assert deleted.status_code == 204
    assert not case_directory.exists()
    assert client.get(f"/api/evidence/{evidence_id}").status_code == 404


def test_standard_and_specialist_adapters_parse_records(tmp_path):
    sources: dict[str, bytes] = {
        "notes.txt": b"first line\nsecond line\n",
        "events.jsonl": b'{"type":"query"}\n{"type":"response"}\n',
        "message.eml": (
            b"From: analyst@example.test\r\nSubject: DNS observation\r\n"
            b"Content-Type: text/plain; charset=utf-8\r\n\r\nResolved example.test\r\n"
        ),
    }
    for filename, content in sources.items():
        path = tmp_path / filename
        path.write_bytes(content)
        parsed = parse_evidence_file(path, path.suffix[1:])
        assert parsed.records

    csv_path = tmp_path / "dns.csv"
    csv_path.write_text("query;qtype;answer\nexample.test;A;192.0.2.1\n", encoding="utf-8")
    assert parse_evidence_file(csv_path, "csv").records[0].data["answer"] == "192.0.2.1"

    zeek_path = tmp_path / "zeek_dns.txt"
    zeek_path.write_text(
        "#separator \\x09\n#fields\tquery\tqtype_name\nexample.test\tA\n",
        encoding="utf-8",
    )
    zeek_records = parse_evidence_file(zeek_path, "txt").records
    assert any(
        record.record_type == "dns_log_record" and record.data["query"] == "example.test"
        for record in zeek_records
    )

    pdf_path = tmp_path / "blank.pdf"
    writer = PdfWriter()
    writer.add_blank_page(width=72, height=72)
    with pdf_path.open("wb") as handle:
        writer.write(handle)
    assert parse_evidence_file(pdf_path, "pdf").records[0].source_reference == "page:1"

    sqlite_path = tmp_path / "events.sqlite"
    with sqlite3.connect(sqlite_path) as connection:
        connection.execute("CREATE TABLE dns_queries (name TEXT, answer TEXT)")
        connection.execute("INSERT INTO dns_queries VALUES ('example.test', '192.0.2.1')")
    sqlite_hash = hashlib.sha256(sqlite_path.read_bytes()).hexdigest()
    sqlite_records = parse_evidence_file(sqlite_path, "sqlite").records
    assert sqlite_records[0].data["name"] == "example.test"
    assert hashlib.sha256(sqlite_path.read_bytes()).hexdigest() == sqlite_hash

    dns_query = dpkt.dns.DNS(
        id=1,
        qd=[
            dpkt.dns.DNS.Q(
                name="example.test",
                type=dpkt.dns.DNS_A,
                cls=dpkt.dns.DNS_IN,
            )
        ],
    )
    udp = dpkt.udp.UDP(sport=12345, dport=53, data=bytes(dns_query))
    udp.ulen = len(udp)
    ip = dpkt.ip.IP(
        src=socket.inet_aton("192.0.2.10"),
        dst=socket.inet_aton("192.0.2.53"),
        p=dpkt.ip.IP_PROTO_UDP,
        data=udp,
    )
    ip.len = len(ip)
    ethernet = dpkt.ethernet.Ethernet(
        src=b"\x00\x01\x02\x03\x04\x05",
        dst=b"\x06\x07\x08\x09\x0a\x0b",
        type=dpkt.ethernet.ETH_TYPE_IP,
        data=ip,
    )
    pcap_buffer = io.BytesIO()
    writer = dpkt.pcap.Writer(pcap_buffer)
    writer.writepkt(bytes(ethernet), ts=1.0)
    pcap_path = tmp_path / "dns.pcap"
    pcap_path.write_bytes(pcap_buffer.getvalue())
    pcap_records = parse_evidence_file(pcap_path, "pcap").records
    assert pcap_records[0].data["dst_port"] == 53
    assert pcap_records[0].data["src_ip"] == "192.0.2.10"
    assert pcap_records[0].data["dns_query"] == ["example.test"]

    evtx_path = tmp_path / "invalid.evtx"
    evtx_path.write_bytes(b"not an EVTX file")
    with pytest.raises(EvidenceParsingError, match="EVTX file header is invalid"):
        parse_evidence_file(evtx_path, "evtx")


def test_invalid_sqlite_is_rejected_read_only(tmp_path):
    invalid_path = tmp_path / "invalid.sqlite"
    invalid_path.write_bytes(b"not a database")

    with pytest.raises(EvidenceParsingError, match="Invalid or unreadable SQLite database"):
        parse_evidence_file(invalid_path, "sqlite")

    nonstandard_json = tmp_path / "nonstandard.json"
    nonstandard_json.write_text('{"value": NaN}', encoding="utf-8")
    with pytest.raises(EvidenceParsingError, match="Non-standard JSON constant"):
        parse_evidence_file(nonstandard_json, "json")


def test_forensic_adapter_preserves_record_provenance():
    evidence = Evidence(
        evidence_id="01234567-89ab-cdef-0123-456789abcdef",
        original_filename="events.jsonl",
        records=[
            EvidenceRecord(
                source_reference="line:7",
                record_type="jsonl_record",
                data={"domain": "example.test"},
            )
        ],
    )

    indexed = to_forensic_evidence_index(evidence)

    assert indexed == [{
        "evidence_id": "E-UPLOAD-0123456789abcdef0123456789abcdef-000001",
        "source_file": "events.jsonl",
        "row_number": 1,
        "record": {"domain": "example.test"},
        "source_reference": "line:7",
        "record_type": "jsonl_record",
        "uploaded_evidence_id": evidence.evidence_id,
    }]
