from __future__ import annotations

from pathlib import Path

from sqlalchemy import create_engine, event
from sqlalchemy.engine import Engine, URL, make_url
from sqlalchemy.orm import DeclarativeBase

from backend.app.config import get_database_url


class Base(DeclarativeBase):
    pass


def create_database_engine(database_url: str | URL | None = None) -> Engine:
    url = make_url(database_url) if isinstance(database_url, str) else database_url
    if url is None:
        url = make_url(get_database_url())
    if url.get_backend_name() != "sqlite":
        raise ValueError("TraceGraph case management supports SQLite only.")

    connect_args = {"check_same_thread": False}
    if url.database and url.database != ":memory:" and not url.database.startswith("file:"):
        Path(url.database).expanduser().resolve().parent.mkdir(parents=True, exist_ok=True)

    engine = create_engine(url, connect_args=connect_args)

    @event.listens_for(engine, "connect")
    def enable_sqlite_foreign_keys(connection, _record) -> None:
        cursor = connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    return engine
