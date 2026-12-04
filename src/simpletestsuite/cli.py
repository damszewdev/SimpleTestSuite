"""Command line entry point: ``sts``."""

from __future__ import annotations

import argparse
import sys
import threading
import webbrowser
from pathlib import Path

from . import __version__
from .config import Settings, get_settings
from . import app_settings
from .db import open_database
from .services.backup import backup_database, restore_database
from .services.scans import scan_document
from .services.sessions import render_session
from .services.templates import ensure_builtin_templates


def _settings(args) -> Settings:
    if getattr(args, "data_dir", None):
        return Settings(data_dir=Path(args.data_dir).expanduser())
    return get_settings()


def _database(settings: Settings):
    settings.ensure_dirs()
    db = open_database(settings.db_path, create=True)
    with db.session() as session:
        ensure_builtin_templates(session)
    return db


def cmd_init(args) -> int:
    settings = _settings(args)
    db = _database(settings)
    print(f"Data directory: {settings.data_dir}")
    print(f"Database:       {settings.db_path}")
    print("Built-in templates installed.")
    db.dispose()
    return 0


def cmd_serve(args) -> int:
    import uvicorn

    from .web.app import create_app

    settings = _settings(args)
    if args.host:
        object.__setattr__(settings, "host", args.host)
    if args.port:
        object.__setattr__(settings, "port", args.port)
    app = create_app(settings)
    url = f"http://{settings.host}:{settings.port}/"
    print(f"SimpleTestSuite {__version__} running at {url}")
    if args.open:
        threading.Timer(0.8, lambda: webbrowser.open(url)).start()
    uvicorn.run(app, host=settings.host, port=settings.port, log_level="info")
    return 0


def cmd_qt(args) -> int:
    from .qt.app import main as qt_main

    argv = [sys.argv[0]]
    if getattr(args, "data_dir", None):
        argv += ["--data-dir", str(Path(args.data_dir).expanduser())]
    return qt_main(argv)


def cmd_demo(args) -> int:
    from .seed import create_demo

    settings = _settings(args)
    db = _database(settings)
    result = create_demo(db, force=args.force)
    print(
        f"Demo data: {result['questions']} questions, {result['students']} students, "
        f"{result['copies']} copies (exam {result['exam_id']}, session {result['session_id']})"
    )
    db.dispose()
    return 0


def cmd_build(args) -> int:
    settings = _settings(args)
    db = _database(settings)
    with db.session() as session:
        pdf = render_session(
            session,
            args.session_id,
            settings.builds_dir,
            instructor=app_settings.load(settings.data_dir).instructor,
            image_root=settings.uploads_dir,
        )
    print(pdf)
    db.dispose()
    return 0


def cmd_scan(args) -> int:
    settings = _settings(args)
    db = _database(settings)
    total = 0
    with db.session() as session:
        for path in args.files:
            outcomes = scan_document(
                session,
                args.session_id,
                path,
                Path(path).name,
                dpi=settings.omr_dpi,
                auto_grade=not args.no_grade,
                image_dir=settings.uploads_dir / "scans" / f"session-{args.session_id}",
            )
            for outcome in outcomes:
                total += 1
                print(
                    f"{path}: page {outcome['page']} {outcome['status']} "
                    f"{outcome.get('copy_code') or ''} {outcome.get('message') or ''}".strip()
                )
    print(f"{total} page(s) processed.")
    db.dispose()
    return 0


def cmd_backup(args) -> int:
    settings = _settings(args)
    destination = Path(args.destination).expanduser()
    backup_database(settings.db_path, destination)
    print(destination)
    return 0


def cmd_restore(args) -> int:
    settings = _settings(args)
    db = _database(settings)
    safety = restore_database(db, Path(args.source).expanduser())
    db.dispose()
    print(f"Restored. Previous database: {safety}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="sts", description="SimpleTestSuite CLI")
    parser.add_argument("--data-dir", help="override the data directory")
    parser.add_argument("--version", action="version", version=__version__)
    sub = parser.add_subparsers(dest="command", required=True)

    serve = sub.add_parser("serve", help="start the local web UI")
    serve.add_argument("--host", default=None)
    serve.add_argument("--port", type=int, default=None)
    serve.add_argument("--open", action="store_true", help="open the browser")
    serve.set_defaults(func=cmd_serve)

    qt = sub.add_parser("qt", help="start the native Qt/PySide6 desktop app")
    qt.set_defaults(func=cmd_qt)

    init = sub.add_parser("init", help="create the database and built-in templates")
    init.set_defaults(func=cmd_init)

    demo = sub.add_parser("demo", help="load deterministic demo data")
    demo.add_argument("--force", action="store_true")
    demo.set_defaults(func=cmd_demo)

    build = sub.add_parser("build", help="build the PDF for a session")
    build.add_argument("session_id", type=int)
    build.set_defaults(func=cmd_build)

    scan = sub.add_parser("scan", help="scan PDFs or images into a session")
    scan.add_argument("session_id", type=int)
    scan.add_argument("files", nargs="+")
    scan.add_argument("--no-grade", action="store_true")
    scan.set_defaults(func=cmd_scan)

    backup = sub.add_parser("backup", help="write a SQLite backup")
    backup.add_argument("destination")
    backup.set_defaults(func=cmd_backup)

    restore = sub.add_parser("restore", help="restore a SQLite backup")
    restore.add_argument("source")
    restore.set_defaults(func=cmd_restore)
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return int(args.func(args) or 0)


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
