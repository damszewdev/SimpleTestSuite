"""FastAPI application factory for the canonical JSON API."""

from __future__ import annotations

import os
import threading
from contextlib import asynccontextmanager

from fastapi import FastAPI

from .. import __version__
from ..core.config import Settings, get_settings
from ..core.db import Database, open_database
from ..core.services.templates import ensure_builtin_templates
from ..core.services.supabase import auto_sync_worker, final_supabase_sync
from .routes import exams, questions, sessions, students, supabase, sync, system, templates


def create_api_app(
    settings: Settings | None = None,
    database: Database | None = None,
    *,
    seed_builtin_templates: bool = True,
) -> FastAPI:
    settings = settings or get_settings()
    settings.ensure_dirs()
    db = database or open_database(settings.db_path, create=True)

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        auto_enabled = os.environ.get("STS_DISABLE_AUTO_SYNC", "0") != "1"
        wake = threading.Event()
        stop = threading.Event()
        worker = None
        if auto_enabled:
            db.change_event = wake
            worker = threading.Thread(
                target=auto_sync_worker,
                args=(settings, db, wake, stop),
                daemon=True,
                name="sts-supabase-auto",
            )
            worker.start()
        try:
            yield
        finally:
            stop.set()
            wake.set()
            if worker is not None:
                worker.join(timeout=10)
            if auto_enabled:
                final_supabase_sync(settings, db)
            db.change_event = None

    app = FastAPI(
        title="SimpleTestSuite",
        version=__version__,
        docs_url="/api/docs",
        redoc_url=None,
        lifespan=lifespan,
    )
    app.state.settings = settings
    app.state.db = db
    for module in (system, questions, students, exams, sessions, templates, sync, supabase):
        app.include_router(module.router)

    if seed_builtin_templates:
        with db.session() as session:
            ensure_builtin_templates(session)
    return app
