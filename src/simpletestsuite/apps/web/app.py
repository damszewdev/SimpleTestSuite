"""Factory for the local web frontend: JSON API plus server-rendered pages."""

from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from ...api.app import create_api_app
from ...core.config import Settings
from ...core.db import Database
from .routes import (
    dashboard,
    exams,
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
    app = create_api_app(
        settings,
        database,
        seed_builtin_templates=seed_builtin_templates,
    )
    app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")
    app.include_router(dashboard.router)
    app.include_router(questions.router)
    app.include_router(students.router)
    app.include_router(templates.router)
    app.include_router(exams.router)
    app.include_router(sessions.router)
    app.include_router(settings_routes.router)
    return app
