from __future__ import annotations

import os
from pathlib import Path

from sqlalchemy.engine import URL

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DATABASE_PATH = PROJECT_ROOT / "data" / "tracegraph_cases.db"
DEFAULT_EVIDENCE_ROOT = PROJECT_ROOT / "data" / "evidence"


def get_evidence_root() -> Path:
    configured_path = os.getenv("TRACEGRAPH_EVIDENCE_ROOT")
    return Path(configured_path).expanduser() if configured_path else DEFAULT_EVIDENCE_ROOT


def get_max_upload_bytes() -> int:
    configured_limit = os.getenv("TRACEGRAPH_MAX_UPLOAD_BYTES", str(25 * 1024 * 1024))
    try:
        max_upload_bytes = int(configured_limit)
    except ValueError as exc:
        raise ValueError("TRACEGRAPH_MAX_UPLOAD_BYTES must be a positive integer.") from exc
    if max_upload_bytes <= 0:
        raise ValueError("TRACEGRAPH_MAX_UPLOAD_BYTES must be a positive integer.")
    return max_upload_bytes


def get_database_url() -> str:
    configured_path = os.getenv("TRACEGRAPH_DATABASE_PATH")
    database_path = Path(configured_path).expanduser() if configured_path else DEFAULT_DATABASE_PATH
    return URL.create("sqlite", database=str(database_path)).render_as_string(hide_password=False)
