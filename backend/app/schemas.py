from __future__ import annotations

from datetime import datetime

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
