"""SQLite backup and restore.

Both operations use SQLite's own backup API instead of copying bytes while a
write may be in flight.  Restore keeps the running engine valid by replacing the
database through a connection, then disposing pooled connections.
"""

from __future__ import annotations

import sqlite3
from pathlib import Path

REQUIRED_TABLES = {
    "questions",
    "answers",
    "students",
    "templates",
    "exams",
    "exam_questions",
    "sessions",
    "copies",
    "scans",
    "results",
}


class BackupError(RuntimeError):
    pass


def backup_database(db_path: str | Path, destination: str | Path) -> Path:
    source = Path(db_path)
    destination = Path(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    if not source.exists():
        raise BackupError(f"database not found: {source}")
    with sqlite3.connect(source) as src, sqlite3.connect(destination) as dst:
        try:
            src.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        except sqlite3.DatabaseError:
            pass
        src.backup(dst)
    return destination


def inspect_database(path: str | Path) -> set[str]:
    source = Path(path)
    if not source.exists():
        raise BackupError(f"file not found: {source}")
    try:
        with sqlite3.connect(source) as conn:
            rows = conn.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table'"
            ).fetchall()
    except sqlite3.DatabaseError as exc:
        raise BackupError(f"not a SQLite database: {exc}") from exc
    return {row[0] for row in rows}


def restore_database(database, source: str | Path) -> Path:
    """Replace the live database with ``source`` and return a safety backup path."""

    source = Path(source)
    tables = inspect_database(source)
    missing = REQUIRED_TABLES - tables
    if missing:
        raise BackupError(
            "database is missing tables: " + ", ".join(sorted(missing))
        )
    db_path = Path(database.path)
    safety = db_path.with_suffix(db_path.suffix + ".before-restore")
    if db_path.exists():
        backup_database(db_path, safety)
    database.engine.dispose()
    for suffix in ("-wal", "-shm"):
        Path(str(db_path) + suffix).unlink(missing_ok=True)
    with sqlite3.connect(source) as src, sqlite3.connect(db_path) as dst:
        src.backup(dst)
    database.engine.dispose()
    return safety
