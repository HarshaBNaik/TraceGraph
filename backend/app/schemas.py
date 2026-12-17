from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class CaseCreate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    name: str = Field(min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=2000)
    status: str = Field(default="open", min_length=1, max_length=32)


class CaseRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    case_id: str
    name: str
    description: str | None
    created_at: datetime
    updated_at: datetime
    status: str


class EvidenceRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    evidence_id: str
    case_id: str
    original_filename: str
    stored_path: str
    file_format: str
    sha256_hash: str
    file_size: int
    uploaded_at: datetime
    processing_status: str
    parsing_error: str | None


class InvestigationRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    question: str = Field(min_length=1, max_length=2000)
    retrieval_mode: Literal["tfidf", "hybrid"] = "hybrid"
    top_k: int = Field(default=5, ge=1, le=100)
    expand_graph: bool = True
    generate_answer: bool = False


class InvestigationSourceReference(BaseModel):
    uploaded_evidence_id: str
    record_id: str
    filename: str
    source_reference: str


class InvestigationFinding(BaseModel):
    evidence_id: str
    uploaded_evidence_ids: list[str]
    source_filename: str
    source_record_reference: str
    source_references: list[InvestigationSourceReference]
    row_number: int
    record: dict[str, Any]
    relevance_score: float
    retrieval_role: Literal["retrieved", "expanded"]
    expanded_from: str | None = None
    expanded_from_sources: list[InvestigationSourceReference] = Field(default_factory=list)
    relationship: str | None = None


class InvestigationResponse(BaseModel):
    question: str
    case_id: str
    requested_mode: Literal["tfidf", "hybrid"]
    retrieval_mode: str
    top_k: int
    expand_graph: bool
    processing_status: Literal["completed", "partial", "empty", "no_matches"]
    semantic_available: bool
    retrieved_evidence: list[InvestigationFinding]
    errors: list[str]
    warnings: list[str]
    validation: dict[str, Any]
    limitation: str
    answer: dict[str, Any] | None = None
