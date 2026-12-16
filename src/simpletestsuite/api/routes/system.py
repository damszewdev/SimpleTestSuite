"""Bootstrap, settings, demo and maintenance endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ... import __version__
from ...core import app_settings
from ...core.errors import friendly_error
from ...core.models import Exam, Session as ExamSession, Student
from ...core.seed import create_demo
from ...core.services.backup import backup_database
from ...core.services.exams import list_exams
from ...core.services.open import open_path
from ...core.services.questions import list_questions
from ...core.services.sessions import list_sessions
from ...core.services.students import group_options
from ...core.services.templates import list_templates
from ..deps import get_db
from .common import _fail
from .serializers import _exam, _session_summary, _template

router = APIRouter(tags=["system"])


@router.get("/api/health")
def health():
    return {"status": "ok", "version": __version__}


@router.get("/api/v1/health")
def health_v1():
    return {"status": "ok", "version": __version__}


@router.get("/api/v1/bootstrap")
def bootstrap(request: Request, db: Session = Depends(get_db)):
    settings = request.app.state.settings
    questions = list_questions(db)
    return {
        "version": __version__,
        "settings": {
            "data_dir": str(settings.data_dir),
            "db_path": str(settings.db_path),
            "uploads_dir": str(settings.uploads_dir),
            "builds_dir": str(settings.builds_dir),
        },
        "counts": {
            "questions": len(questions),
            "students": db.scalar(select(func.count()).select_from(Student)) or 0,
            "exams": db.scalar(select(func.count()).select_from(Exam)) or 0,
            "sessions": db.scalar(select(func.count()).select_from(ExamSession)) or 0,
        },
        "sessions": [_session_summary(item) for item in list_sessions(db)[:12]],
        "groups": group_options(db),
        "categories": sorted({q.category for q in questions if q.category}),
        "topics": sorted({tag for q in questions for tag in (q.tags or [])}),
        "exams": [_exam(item) for item in list_exams(db)],
        "templates": [_template(item) for item in list_templates(db)],
    }


@router.get("/api/v1/app-settings")
def get_app_settings(request: Request):
    return app_settings.load(request.app.state.settings.data_dir).as_dict()


@router.put("/api/v1/app-settings")
async def put_app_settings(request: Request):
    payload = await request.json()
    current = app_settings.load(request.app.state.settings.data_dir)
    values = app_settings.AppSettings.from_dict({**current.as_dict(), **payload})
    app_settings.save(request.app.state.settings.data_dir, values)
    return values.as_dict()


@router.post("/api/v1/demo")
async def demo(request: Request, db: Session = Depends(get_db)):
    try:
        result = create_demo(request.app.state.db, force=True)
    except Exception as exc:
        db.rollback()
        return _fail(friendly_error(exc))
    return {"ok": True, **result}


@router.post("/api/v1/backup")
def backup(request: Request):
    settings = request.app.state.settings
    destination = settings.builds_dir / "simpletestsuite-backup.sqlite3"
    backup_database(settings.db_path, destination)
    open_path(destination)
    return {"ok": True, "path": str(destination)}


@router.post("/api/v1/open-data")
def open_data(request: Request):
    open_path(request.app.state.settings.data_dir)
    return {"ok": True}
