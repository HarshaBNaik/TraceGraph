from __future__ import annotations

from collections.abc import Generator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import Depends, FastAPI, File, HTTPException, Response, UploadFile, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.engine import URL
from sqlalchemy.orm import Session, sessionmaker

from backend.app.config import get_evidence_root, get_max_upload_bytes
from backend.app.database import Base, create_database_engine
from backend.app.ingestion.service import (
    DuplicateEvidence,
    EvidenceFileTooLarge,
    MalformedEvidence,
    UnsupportedEvidenceFormat,
    UnsafeEvidenceFilename,
    ingest_uploads,
    remove_case_files,
    resolve_stored_file,
)
from backend.app.investigation.service import run_investigation
from backend.app.models import Case, Evidence
from backend.app.schemas import (
    CaseCreate,
    CaseRead,
    EvidenceRead,
    InvestigationRequest,
    InvestigationResponse,
)


def create_app(
    database_url: str | URL | None = None,
    evidence_root: Path | None = None,
    max_upload_bytes: int | None = None,
) -> FastAPI:
    engine = create_database_engine(database_url)
    session_factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    active_evidence_root = evidence_root or get_evidence_root()
    active_max_upload_bytes = (
        max_upload_bytes if max_upload_bytes is not None else get_max_upload_bytes()
    )
    if active_max_upload_bytes <= 0:
        raise ValueError("max_upload_bytes must be a positive integer.")

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        Base.metadata.create_all(bind=engine)
        yield
        engine.dispose()

    app = FastAPI(title="TraceGraph Case Management API", lifespan=lifespan)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["http://127.0.0.1:5173"],
        allow_methods=["GET", "POST", "DELETE"],
        allow_headers=["Content-Type"],
    )

    def get_db() -> Generator[Session, None, None]:
        with session_factory() as session:
            yield session

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.post(
        "/api/cases",
        response_model=CaseRead,
        status_code=status.HTTP_201_CREATED,
    )
    def create_case(payload: CaseCreate, db: Session = Depends(get_db)) -> Case:
        case = Case(
            name=payload.name,
            description=payload.description,
            status=payload.status,
        )
        db.add(case)
        db.commit()
        db.refresh(case)
        return case

    @app.get("/api/cases", response_model=list[CaseRead])
    def list_cases(db: Session = Depends(get_db)) -> list[Case]:
        return list(db.scalars(select(Case).order_by(Case.created_at.desc(), Case.case_id)))

    @app.get("/api/cases/{case_id}", response_model=CaseRead)
    def get_case(case_id: str, db: Session = Depends(get_db)) -> Case:
        case = db.get(Case, case_id)
        if case is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Case not found.")
        return case

    @app.delete("/api/cases/{case_id}", status_code=status.HTTP_204_NO_CONTENT)
    def delete_case(case_id: str, db: Session = Depends(get_db)) -> Response:
        case = db.get(Case, case_id)
        if case is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Case not found.")
        db.delete(case)
        db.commit()
        remove_case_files(active_evidence_root, case_id)
        return Response(status_code=status.HTTP_204_NO_CONTENT)

    @app.post(
        "/api/cases/{case_id}/evidence",
        response_model=list[EvidenceRead],
        status_code=status.HTTP_201_CREATED,
    )
    def upload_case_evidence(
        case_id: str,
        files: list[UploadFile] = File(...),
        db: Session = Depends(get_db),
    ) -> list[Evidence]:
        case = db.get(Case, case_id)
        if case is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Case not found.")
        try:
            return ingest_uploads(
                db,
                case,
                files,
                active_evidence_root,
                active_max_upload_bytes,
            )
        except UnsupportedEvidenceFormat as exc:
            raise HTTPException(status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, detail=str(exc)) from exc
        except UnsafeEvidenceFilename as exc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
        except EvidenceFileTooLarge as exc:
            raise HTTPException(status_code=status.HTTP_413_CONTENT_TOO_LARGE, detail=str(exc)) from exc
        except DuplicateEvidence as exc:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
        except MalformedEvidence as exc:
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc)) from exc

    @app.get("/api/cases/{case_id}/evidence", response_model=list[EvidenceRead])
    def list_case_evidence(case_id: str, db: Session = Depends(get_db)) -> list[Evidence]:
        if db.get(Case, case_id) is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Case not found.")
        return list(
            db.scalars(
                select(Evidence)
                .where(Evidence.case_id == case_id)
                .order_by(Evidence.uploaded_at.desc(), Evidence.evidence_id)
            )
        )

    @app.get("/api/evidence/{evidence_id}", response_model=EvidenceRead)
    def get_evidence(evidence_id: str, db: Session = Depends(get_db)) -> Evidence:
        evidence = db.get(Evidence, evidence_id)
        if evidence is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Evidence not found.")
        return evidence

    @app.get("/api/evidence/{evidence_id}/download")
    def download_evidence(evidence_id: str, db: Session = Depends(get_db)) -> FileResponse:
        evidence = db.get(Evidence, evidence_id)
        if evidence is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Evidence not found.")
        try:
            stored_file = resolve_stored_file(active_evidence_root, evidence.stored_path)
        except UnsafeEvidenceFilename as exc:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Stored evidence path is invalid.",
            ) from exc
        if not stored_file.is_file():
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="The preserved evidence file is missing from storage.",
            )
        return FileResponse(
            stored_file,
            media_type="application/octet-stream",
            filename=evidence.original_filename,
        )

    @app.post(
        "/api/cases/{case_id}/investigate",
        response_model=InvestigationResponse,
    )
    def investigate_case(
        case_id: str,
        payload: InvestigationRequest,
        db: Session = Depends(get_db),
    ) -> dict[str, object]:
        if db.get(Case, case_id) is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Case not found.")
        return run_investigation(
            db,
            case_id,
            question=payload.question,
            retrieval_mode=payload.retrieval_mode,
            top_k=payload.top_k,
            expand_graph=payload.expand_graph,
            generate_answer=payload.generate_answer,
        )

    return app


app = create_app()
