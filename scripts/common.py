"""Shared helpers for TraceGraph's deterministic forensic pipeline."""
from __future__ import annotations

import csv
import hashlib
import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

SUPPORTED_EVIDENCE_FILES = (
    "browser_history.csv",
    "downloads.csv",
    "network_logs.csv",
    "claims.csv",
)


def read_csv_records(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    with path.open("r", newline="", encoding="utf-8-sig") as handle:
        return [dict(row) for row in csv.DictReader(handle)]


def parse_timestamp(value: Any) -> datetime | None:
    """Parse common ISO and forensic-export timestamp formats; return None if invalid."""
    if value is None:
        return None
    raw = str(value).strip()
    if not raw:
        return None
    normalized = raw.replace("Z", "+00:00") if raw.endswith("Z") else raw
    parsed = None
    try:
        parsed = datetime.fromisoformat(normalized)
    except ValueError:
        for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%m/%d/%Y %H:%M:%S", "%d-%m-%Y %H:%M:%S"):
            try:
                parsed = datetime.strptime(raw, fmt)
                break
            except ValueError:
                continue
    if parsed and parsed.tzinfo:
        return parsed.astimezone(timezone.utc).replace(tzinfo=None)
    return parsed


def normalize_domain(value: Any) -> str:
    """Extract a lowercase hostname from a URL, email-like string or hostname."""
    raw = str(value or "").strip().strip(".,;:()[]{}<>\"'")
    if not raw:
        return ""
    if "@" in raw and "://" not in raw:
        raw = raw.rsplit("@", 1)[1]
    parsed = urlparse(raw if "://" in raw else "//" + raw)
    host = (parsed.hostname or "").lower().rstrip(".")
    return host


def stable_evidence_id(source_name: str, row_number: int) -> str:
    prefix = {
        "browser_history.csv": "BROWSER",
        "downloads.csv": "DOWNLOAD",
        "network_logs.csv": "NETWORK",
        "claims.csv": "CLAIM",
        "conversation.txt": "NARRATIVE",
    }.get(source_name, re.sub(r"[^A-Za-z0-9]+", "_", Path(source_name).stem).upper())
    return f"E-{prefix}-{row_number:03d}"


def build_evidence_index(case_dir: Path) -> list[dict[str, Any]]:
    """Create stable, row-level provenance records for supported source artifacts."""
    indexed: list[dict[str, Any]] = []
    for filename in SUPPORTED_EVIDENCE_FILES:
        path = case_dir / filename
        for row_number, record in enumerate(read_csv_records(path), start=2):  # CSV header is row 1
            indexed.append({
                "evidence_id": stable_evidence_id(filename, row_number - 1),
                "source_file": filename,
                "row_number": row_number,
                "record": record,
            })
    narrative = case_dir / "conversation.txt"
    if narrative.exists():
        for row_number, line in enumerate(narrative.read_text(encoding="utf-8", errors="replace").splitlines(), start=1):
            if line.strip():
                indexed.append({
                    "evidence_id": stable_evidence_id(narrative.name, row_number),
                    "source_file": narrative.name,
                    "row_number": row_number,
                    "record": {"text": line.strip()},
                })
    return indexed


def write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False, default=str) + "\n", encoding="utf-8")


def load_json(path: Path, default: Any = None) -> Any:
    if not path.exists():
        return {} if default is None else default
    return json.loads(path.read_text(encoding="utf-8"))


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()
