"""SQLite engine/session factory."""

from __future__ import annotations

import threading
from pathlib import Path

from sqlalchemy import event
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from .models import Base


def _sqlite_pragmas(dbapi_connection, _connection_record) -> None:
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA busy_timeout=5000")
    cursor.execute("PRAGMA foreign_keys=ON")
    try:
        cursor.execute("PRAGMA journal_mode=WAL")
    except Exception:  # in-memory databases do not support WAL
        pass
    cursor.execute("PRAGMA synchronous=NORMAL")
    cursor.close()


class Database:
    """Owns the engine and hands out short-lived sessions."""

    def __init__(self, path: str | Path) -> None:
        from sqlalchemy import create_engine

        self.path = Path(path) if str(path) != ":memory:" else Path(":memory:")
        if str(path) == ":memory:":
            url = "sqlite://"
            kwargs = {"connect_args": {"check_same_thread": False}, "poolclass": StaticPool}
        else:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            url = f"sqlite:///{self.path}"
            kwargs = {"connect_args": {"check_same_thread": False}}
        self.engine: Engine = create_engine(url, **kwargs)
        event.listen(self.engine, "connect", _sqlite_pragmas)
        self.session_factory = sessionmaker(bind=self.engine, expire_on_commit=False)
        self.change_event: threading.Event | None = None

    def create_all(self) -> None:
        Base.metadata.create_all(self.engine)
        _ensure_columns(self.engine)

    def session(self) -> Session:
        session = self.session_factory()
        event.listen(session, "after_commit", self._notify_change)
        return session

    def _notify_change(self, _session: Session) -> None:
        if self.change_event is not None:
            self.change_event.set()

    def dispose(self) -> None:
        self.engine.dispose()


def _ensure_columns(engine: Engine) -> None:
    """Add columns introduced after the first alpha to existing databases."""

    additions = {
        "exams": {
            "variant_mode": "VARCHAR(16) NOT NULL DEFAULT 'student'",
            "group_variants": "JSON",
            "separate_answer_sheet": "BOOLEAN NOT NULL DEFAULT 0",
            "force_unit_points": "BOOLEAN NOT NULL DEFAULT 0",
            "is_retake": "BOOLEAN NOT NULL DEFAULT 0",
        },
        "scans": {
            "student_id": "VARCHAR(64)",
            "group_name": "VARCHAR(128)",
        },
        "sessions": {
            "template_id": "INTEGER",
        },
    }
    with engine.begin() as connection:
        for table, columns_to_add in additions.items():
            rows = connection.exec_driver_sql(f"PRAGMA table_info({table})").fetchall()
            columns = {row[1] for row in rows}
            for name, ddl in columns_to_add.items():
                if name not in columns:
                    connection.exec_driver_sql(
                        f"ALTER TABLE {table} ADD COLUMN {name} {ddl}"
                    )


def open_database(path: str | Path, create: bool = True) -> Database:
    db = Database(path)
    if create:
        db.create_all()
    return db
