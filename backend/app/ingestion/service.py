from __future__ import annotations

import hashlib
import shutil
import tempfile
from dataclasses import dataclass
from pathlib import Path
from uuid import uuid4

from fastapi import UploadFile
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.app.ingestion.adapters import parse_evidence_file
from backend.app.ingestion.types import EvidenceParsingError, ParseResult
from backend.app.models import Case, Evidence, EvidenceRecord, utc_now

MAX_FILES_PER_REQUEST = 10
UPLOAD_CHUNK_SIZE = 1024 * 1024
SUPPORTED_EXTENSIONS = {
    ".csv": "csv",
    ".tsv": "csv",
    ".txt": "txt",
    ".log": "txt",
    ".json": "json",
    ".jsonl": "jsonl",
    ".pdf": "pdf",
    ".eml": "eml",
    ".sqlite": "sqlite",
    ".sqlite3": "sqlite",
    ".db": "sqlite",
    ".evtx": "evtx",
    ".pcap": "pcap",
    ".pcapng": "pcapng",
}


class EvidenceUploadError(ValueError):
    pass


class UnsupportedEvidenceFormat(EvidenceUploadError):
    pass


class UnsafeEvidenceFilename(EvidenceUploadError):
    pass


class EvidenceFileTooLarge(EvidenceUploadError):
    pass


class DuplicateEvidence(EvidenceUploadError):
    pass


class MalformedEvidence(EvidenceUploadError):
    pass


@dataclass(frozen=True)
class PreparedUpload:
    original_filename: str
    file_format: str
    file_extension: str
    sha256_hash: str
    file_size: int
    staged_path: Path
    parse_result: ParseResult


def _validate_filename(filename: str | None) -> tuple[str, str, str]:
    if not filename or len(filename) > 255:
        raise UnsafeEvidenceFilename("Each upload must have a filename of at most 255 characters.")
    if (
        filename in {".", ".."}
        or "/" in filename
        or "\\" in filename
        or filename.endswith((".", " "))
        or any(ord(char) < 32 or char in '<>:"|?*' for char in filename)
    ):
        raise UnsafeEvidenceFilename("Path components and unsafe characters are not allowed in filenames.")

    stem = filename.split(".", 1)[0].upper()
    reserved_names = {"CON", "PRN", "AUX", "NUL"}
    reserved_names.update(f"COM{index}" for index in range(1, 10))
    reserved_names.update(f"LPT{index}" for index in range(1, 10))
    if stem in reserved_names:
        raise UnsafeEvidenceFilename("Windows-reserved filenames are not allowed.")

    extension = Path(filename).suffix.lower()
    file_format = SUPPORTED_EXTENSIONS.get(extension)
    if file_format is None:
        raise UnsupportedEvidenceFormat(f"Unsupported evidence format: {extension or '(no extension)'}")
    return filename, extension, file_format


def _write_staged_upload(upload: UploadFile, staged_path: Path, max_upload_bytes: int) -> tuple[int, str]:
    digest = hashlib.sha256()
    file_size = 0
    upload.file.seek(0)
    with staged_path.open("wb") as target:
        while chunk := upload.file.read(UPLOAD_CHUNK_SIZE):
            file_size += len(chunk)
            if file_size > max_upload_bytes:
                raise EvidenceFileTooLarge(
                    f"{upload.filename}: file exceeds the {max_upload_bytes}-byte upload limit."
                )
            target.write(chunk)
            digest.update(chunk)
    upload.file.seek(0)
    return file_size, digest.hexdigest()


def _prepare_uploads(
    uploads: list[UploadFile],
    staging_directory: Path,
    max_upload_bytes: int,
    db: Session,
    case_id: str,
) -> list[PreparedUpload]:
    if not uploads:
        raise MalformedEvidence("At least one evidence file is required.")
    if len(uploads) > MAX_FILES_PER_REQUEST:
        raise EvidenceFileTooLarge(f"A maximum of {MAX_FILES_PER_REQUEST} files may be uploaded at once.")

    validated = [_validate_filename(upload.filename) for upload in uploads]
    prepared: list[PreparedUpload] = []
    seen_hashes: set[str] = set()

    for index, (upload, (filename, extension, file_format)) in enumerate(zip(uploads, validated)):
        staged_path = staging_directory / f"upload-{index}.bin"
        file_size, sha256_hash = _write_staged_upload(upload, staged_path, max_upload_bytes)
        if sha256_hash in seen_hashes:
            raise DuplicateEvidence(f"{filename}: identical content is already included in this upload.")
        seen_hashes.add(sha256_hash)

        existing_id = db.scalar(
            select(Evidence.evidence_id).where(
                Evidence.case_id == case_id,
                Evidence.sha256_hash == sha256_hash,
            )
        )
        if existing_id is not None:
            raise DuplicateEvidence(f"{filename}: identical evidence already exists in this case.")

        try:
            parse_result = parse_evidence_file(staged_path, file_format)
        except EvidenceParsingError as exc:
            raise MalformedEvidence(f"{filename}: {exc}") from exc

        prepared.append(
            PreparedUpload(
                original_filename=filename,
                file_format=file_format,
                file_extension=extension,
                sha256_hash=sha256_hash,
                file_size=file_size,
                staged_path=staged_path,
                parse_result=parse_result,
            )
        )
    return prepared


def ingest_uploads(
    db: Session,
    case: Case,
    uploads: list[UploadFile],
    storage_root: Path,
    max_upload_bytes: int,
) -> list[Evidence]:
    case_id = case.case_id
    storage_root = storage_root.resolve()
    storage_root.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".tracegraph-upload-", dir=storage_root.parent) as temp_dir:
        prepared = _prepare_uploads(uploads, Path(temp_dir), max_upload_bytes, db, case_id)
        created_directories: list[Path] = []
        created_evidence: list[Evidence] = []
        committed = False
        try:
            for item in prepared:
                evidence_id = str(uuid4())
                relative_path = Path(case_id) / evidence_id / f"original{item.file_extension}"
                destination = storage_root / relative_path
                destination.parent.mkdir(parents=True, exist_ok=False)
                created_directories.append(destination.parent)
                shutil.copyfile(item.staged_path, destination)

                evidence = Evidence(
                    evidence_id=evidence_id,
                    case_id=case_id,
                    original_filename=item.original_filename,
                    stored_path=relative_path.as_posix(),
                    file_format=item.file_format,
                    sha256_hash=item.sha256_hash,
                    file_size=item.file_size,
                    processing_status="partial" if item.parse_result.errors else "processed",
                    parsing_error="\n".join(item.parse_result.errors) or None,
                    records=[
                        EvidenceRecord(
                            source_reference=record.source_reference,
                            record_type=record.record_type,
                            data=record.data,
                        )
                        for record in item.parse_result.records
                    ],
                )
                db.add(evidence)
                created_evidence.append(evidence)

            case.updated_at = utc_now()
            db.commit()
            committed = True
            return created_evidence
        except IntegrityError as exc:
            db.rollback()
            raise DuplicateEvidence(
                "Evidence could not be stored because identical content was added concurrently."
            ) from exc
        finally:
            if not committed:
                db.rollback()
                for directory in reversed(created_directories):
                    if directory.exists():
                        shutil.rmtree(directory)


def resolve_stored_file(storage_root: Path, stored_path: str) -> Path:
    root = storage_root.resolve()
    resolved = (root / stored_path).resolve()
    if not resolved.is_relative_to(root):
        raise UnsafeEvidenceFilename("Stored evidence path is outside the configured evidence directory.")
    return resolved


def remove_case_files(storage_root: Path, case_id: str) -> None:
    root = storage_root.resolve()
    case_directory = (root / case_id).resolve()
    if not case_directory.is_relative_to(root):
        raise UnsafeEvidenceFilename("Case storage path is outside the configured evidence directory.")
    if case_directory.exists():
        shutil.rmtree(case_directory)
