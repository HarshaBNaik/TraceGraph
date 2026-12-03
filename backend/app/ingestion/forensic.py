from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from backend.app.models import Evidence, EvidenceRecord


def to_forensic_evidence_index(
    evidence: Evidence,
    records: Sequence[EvidenceRecord] | None = None,
) -> list[dict[str, Any]]:
    """Adapt stored normalized records to the existing row-level forensic evidence shape."""
    selected_records = list(records if records is not None else evidence.records)
    return [
        {
            "evidence_id": (
                f"E-UPLOAD-{evidence.evidence_id.replace('-', '')}-{index:06d}"
            ),
            "source_file": evidence.original_filename,
            "row_number": index,
            "record": record.data,
            "source_reference": record.source_reference,
            "record_type": record.record_type,
            "uploaded_evidence_id": evidence.evidence_id,
        }
        for index, record in enumerate(selected_records, start=1)
    ]
