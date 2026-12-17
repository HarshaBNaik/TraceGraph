from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


class EvidenceParsingError(ValueError):
    pass


@dataclass(frozen=True)
class NormalizedRecord:
    source_reference: str
    record_type: str
    data: dict[str, Any]


@dataclass
class ParseResult:
    records: list[NormalizedRecord] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
