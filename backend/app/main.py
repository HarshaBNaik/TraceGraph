from __future__ import annotations

from collections.abc import Generator
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, HTTPException, Response, status
from sqlalchemy import select
from sqlalchemy.engine import URL
from sqlalchemy.orm import Session, sessionmaker

from backend.app.database import Base, create_database_engine
from backend.app.models import Case
from backend.app.schemas import CaseCreate, CaseRead


def create_app(database_url: str | URL | None = None) -> FastAPI:
    engine = create_database_engine(database_url)
    session_factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        Base.metadata.create_all(bind=engine)
        yield
        engine.dispose()

    app = FastAPI(title="TraceGraph Case Management API", lifespan=lifespan)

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
        return Response(status_code=status.HTTP_204_NO_CONTENT)

    return app


app = create_app()
