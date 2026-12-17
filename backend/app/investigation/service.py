from __future__ import annotations

import json
import re
from collections.abc import Iterator
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.ingestion.forensic import to_forensic_evidence_index
from backend.app.models import Evidence, EvidenceRecord
from scripts.common import normalize_domain
from scripts.extract_entities import extract
from scripts.forensic_rag import retrieve
from scripts.rag_generate import generate_answer as generate_rag_answer

DOMAIN_PATTERN = re.compile(
    r"(?<![A-Za-z0-9_-])(?:[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?\.)"
    r"+[A-Za-z]{2,63}(?![A-Za-z0-9_-])"
)
DOMAIN_FIELDS = {"domain", "host", "hostname", "qname", "query", "query_name", "dns_name"}
FILE_FIELDS = {"file", "filename", "file_name", "downloaded_file"}
HASH_FIELDS = {"hash", "sha256", "file_hash"}
NON_DOMAIN_SUFFIXES = {
    "bat", "csv", "db", "dll", "docx", "eml", "evtx", "exe", "js", "json", "jsonl",
    "log", "pdf", "pcap", "pcapng", "ps1", "rar", "sqlite", "sqlite3", "tsv", "txt", "zip",
}


def _record_fields(value: Any, field: str = "") -> Iterator[tuple[str, str]]:
    if isinstance(value, dict):
        for key, child in value.items():
            yield from _record_fields(child, str(key).lower())
    elif isinstance(value, list):
        for child in value:
            yield from _record_fields(child, field)
    elif isinstance(value, str) and value.strip():
        yield field, value.strip()


def _canonical_record_key(record: dict[str, Any]) -> str:
    return json.dumps(
        record,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        allow_nan=False,
    )


def load_case_evidence_index(
    db: Session,
    case_id: str,
) -> tuple[list[dict[str, Any]], dict[str, dict[str, Any]], list[str]]:
    rows = db.execute(
        select(Evidence, EvidenceRecord)
        .outerjoin(EvidenceRecord, EvidenceRecord.evidence_id == Evidence.evidence_id)
        .where(Evidence.case_id == case_id)
        .order_by(
            Evidence.uploaded_at,
            Evidence.evidence_id,
            EvidenceRecord.record_id,
        )
    ).all()

    evidence_records: dict[str, tuple[Evidence, list[EvidenceRecord]]] = {}
    for evidence, record in rows:
        if evidence.evidence_id not in evidence_records:
            evidence_records[evidence.evidence_id] = (evidence, [])
        if record is not None:
            evidence_records[evidence.evidence_id][1].append(record)

    evidence_index: list[dict[str, Any]] = []
    provenance_by_id: dict[str, dict[str, Any]] = {}
    errors: list[str] = []
    seen_records: dict[str, dict[str, Any]] = {}

    for evidence, records in evidence_records.values():
        if evidence.processing_status not in {"processed", "partial"}:
            errors.append(
                f"{evidence.original_filename}: unsupported processing status "
                f"{evidence.processing_status!r}; its records were skipped."
            )
            continue
        if evidence.parsing_error:
            errors.append(f"{evidence.original_filename}: {evidence.parsing_error}")
        if not records:
            errors.append(f"{evidence.original_filename}: no extracted records are available.")
            continue

        valid_records: list[EvidenceRecord] = []
        for record in records:
            if not isinstance(record.data, dict):
                errors.append(
                    f"{evidence.original_filename} ({record.source_reference}): "
                    "record data is not an object and was skipped."
                )
                continue
            if not isinstance(record.source_reference, str) or not record.source_reference.strip():
                errors.append(
                    f"{evidence.original_filename}: a record has no valid source reference and was skipped."
                )
                continue
            valid_records.append(record)

        for item, source_record in zip(
            to_forensic_evidence_index(evidence, valid_records),
            valid_records,
        ):
            item["source_references"] = [{
                "uploaded_evidence_id": evidence.evidence_id,
                "record_id": source_record.record_id,
                "filename": evidence.original_filename,
                "source_reference": source_record.source_reference,
            }]
            item["uploaded_evidence_ids"] = [evidence.evidence_id]
            try:
                dedupe_key = _canonical_record_key(item["record"])
            except (TypeError, ValueError) as exc:
                errors.append(
                    f"{evidence.original_filename} ({source_record.source_reference}): "
                    f"record could not be normalized ({exc}) and was skipped."
                )
                continue

            existing = seen_records.get(dedupe_key)
            if existing is not None:
                existing["source_references"].extend(item["source_references"])
                if evidence.evidence_id not in existing["uploaded_evidence_ids"]:
                    existing["uploaded_evidence_ids"].append(evidence.evidence_id)
                continue

            seen_records[dedupe_key] = item
            evidence_index.append(item)
            provenance_by_id[item["evidence_id"]] = item

    return evidence_index, provenance_by_id, errors


def _case_graph_data(evidence_index: list[dict[str, Any]]) -> dict[str, Any]:
    nodes: dict[str, dict[str, Any]] = {}
    edges: list[dict[str, str]] = []

    for item in evidence_index:
        evidence_id = str(item["evidence_id"])
        event_id = f"event::{evidence_id}"
        nodes[event_id] = {
            "id": event_id,
            "type": "event",
            "evidence_id": evidence_id,
        }

        fields = list(_record_fields(item["record"]))
        searchable_text = " ".join(value for _, value in fields)
        extracted = extract(searchable_text)
        entities: dict[str, set[str]] = {
            "domain": set(extracted.get("domains", [])),
            "url": set(extracted.get("urls", [])),
            "ip_address": set(extracted.get("ip_addresses", [])),
            "file": set(extracted.get("filenames", [])),
            "sha256": {
                value for value in extracted.get("hashes", []) if len(value) == 64
            },
        }
        entities["domain"].update(
            candidate
            for match in DOMAIN_PATTERN.finditer(searchable_text)
            for candidate in [match.group(0).lower().rstrip(".")]
            if candidate.rsplit(".", 1)[-1] not in NON_DOMAIN_SUFFIXES
        )

        for field, value in fields:
            if field in DOMAIN_FIELDS:
                domain = normalize_domain(value)
                if domain and DOMAIN_PATTERN.fullmatch(domain):
                    entities["domain"].add(domain)
            if field in FILE_FIELDS:
                entities["file"].add(value)
            if field in HASH_FIELDS and len(value) == 64 and all(
                char in "0123456789abcdefABCDEF" for char in value
            ):
                entities["sha256"].add(value)

        for entity_type, labels in entities.items():
            for label in sorted(labels, key=str.lower):
                normalized = label.lower().rstrip(".")
                if not normalized:
                    continue
                entity_id = f"{entity_type}::{normalized}"
                nodes.setdefault(entity_id, {
                    "id": entity_id,
                    "type": entity_type,
                    "label": label,
                })
                edges.append({
                    "from": event_id,
                    "to": entity_id,
                    "relationship": f"shared_{entity_type}",
                })

    return {"nodes": list(nodes.values()), "edges": edges}


def run_investigation(
    db: Session,
    case_id: str,
    question: str,
    retrieval_mode: str = "hybrid",
    top_k: int = 5,
    expand_graph: bool = True,
    embedder: Any = None,
    generate_answer: bool = False,
) -> dict[str, Any]:
    evidence_index, provenance_by_id, errors = load_case_evidence_index(db, case_id)
    graph_data = _case_graph_data(evidence_index) if expand_graph else None
    result = retrieve(
        None,
        question,
        top_k=top_k,
        mode=retrieval_mode,
        expand_graph=expand_graph,
        max_expanded=top_k,
        local_files_only=True,
        embedder=embedder,
        graph_data=graph_data,
        positive_only=True,
        evidence_index=evidence_index,
    )

    retrieved_evidence: list[dict[str, Any]] = []
    for finding in result["top_evidence"]:
        evidence_id = finding["evidence_id"]
        provenance = provenance_by_id.get(evidence_id)
        if provenance is None:
            errors.append(f"Retrieved evidence {evidence_id!r} has no case provenance and was omitted.")
            continue

        origin_id = finding.get("expanded_from")
        origin = provenance_by_id.get(origin_id) if origin_id else None
        retrieved_evidence.append({
            "evidence_id": evidence_id,
            "uploaded_evidence_ids": list(provenance["uploaded_evidence_ids"]),
            "source_filename": provenance["source_file"],
            "source_record_reference": provenance["source_reference"],
            "source_references": list(provenance["source_references"]),
            "row_number": provenance["row_number"],
            "record": provenance["record"],
            "relevance_score": float(finding.get("score", 0.0)),
            "retrieval_role": finding.get("retrieval_role", "retrieved"),
            "expanded_from": origin_id,
            "expanded_from_sources": list(origin["source_references"]) if origin else [],
            "relationship": finding.get("relationship"),
        })

    warnings = list(dict.fromkeys([*result.get("warnings", []), *errors]))
    if not evidence_index:
        processing_status = "partial" if errors else "empty"
        warnings.append("No extracted evidence records are available for this case.")
    elif errors or (retrieval_mode == "hybrid" and not result["semantic_available"]):
        processing_status = "partial"
    elif not retrieved_evidence:
        processing_status = "no_matches"
    else:
        processing_status = "completed"

    answer = None
    if generate_answer:
        answer_evidence = [
            {
                "evidence_id": item["evidence_id"],
                "source_file": item["source_filename"],
                "row_number": item["row_number"],
                "record": item["record"],
            }
            for item in retrieved_evidence
        ]
        answer = generate_rag_answer(question, answer_evidence)

    return {
        "question": question,
        "case_id": case_id,
        "requested_mode": retrieval_mode,
        "retrieval_mode": result["retrieval_mode"],
        "top_k": top_k,
        "expand_graph": expand_graph,
        "processing_status": processing_status,
        "semantic_available": result["semantic_available"],
        "retrieved_evidence": retrieved_evidence,
        "errors": errors,
        "warnings": list(dict.fromkeys(warnings)),
        "validation": result["validation"],
        "limitation": result["limitation"],
        "answer": answer,
    }
