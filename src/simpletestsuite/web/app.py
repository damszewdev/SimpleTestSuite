"""Application factory."""

from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from .. import __version__
from ..config import Settings, get_settings
from ..db import Database, open_database
from ..services.templates import ensure_builtin_templates
from .routes import (
    api,
    dashboard,
    exams,
    mobile,
    questions,
    sessions,
    settings as settings_routes,
    students,
    templates,
)

STATIC_DIR = Path(__file__).resolve().parent / "static"


def create_app(
    settings: Settings | None = None,
    database: Database | None = None,
    *,
    seed_builtin_templates: bool = True,
) -> FastAPI:
    settings = settings or get_settings()
    settings.ensure_dirs()
    db = database or open_database(settings.db_path, create=True)

    app = FastAPI(
        title="SimpleTestSuite",
        version=__version__,
        docs_url="/api/docs",
        redoc_url=None,
    )
    app.state.settings = settings
    app.state.db = db
    app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

    app.include_router(dashboard.router)
    app.include_router(questions.router)
    app.include_router(students.router)
    app.include_router(templates.router)
    app.include_router(exams.router)
    app.include_router(sessions.router)
    app.include_router(settings_routes.router)
    app.include_router(mobile.router)
    app.include_router(api.router)

    if seed_builtin_templates:
        with db.session() as session:
            ensure_builtin_templates(session)
    return app
