from __future__ import annotations

import os
from pathlib import Path

from sqlalchemy.engine import URL

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DATABASE_PATH = PROJECT_ROOT / "data" / "tracegraph_cases.db"


def get_database_url() -> str:
    configured_path = os.getenv("TRACEGRAPH_DATABASE_PATH")
    database_path = Path(configured_path).expanduser() if configured_path else DEFAULT_DATABASE_PATH
    return URL.create("sqlite", database=str(database_path)).render_as_string(hide_password=False)
