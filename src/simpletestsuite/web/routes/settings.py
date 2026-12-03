"""Local data settings: backup, restore, demo data."""

from __future__ import annotations

from pathlib import Path
from uuid import uuid4

from fastapi import APIRouter, Depends, File, Request, UploadFile
from fastapi.responses import FileResponse, Response
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ...db import Database
from ...models import Exam, Question, Session as ExamSession, Student
from ...seed import create_demo
from ...services.backup import backup_database, restore_database
from ...services.mobile import mobile_urls, qr_png
from ...services.open import open_path
from ..deps import get_db
from ..errors import friendly_error
from ..templating import flash_redirect, render

router = APIRouter(prefix="/settings", tags=["settings"])


@router.get("")
def settings_page(request: Request, db: Session = Depends(get_db)):
    settings = request.app.state.settings
    counts = {
        "questions": db.scalar(select(func.count()).select_from(Question)) or 0,
        "students": db.scalar(select(func.count()).select_from(Student)) or 0,
        "exams": db.scalar(select(func.count()).select_from(Exam)) or 0,
        "sessions": db.scalar(select(func.count()).select_from(ExamSession)) or 0,
    }
    return render(
        request,
        "settings.html",
        settings=settings,
        counts=counts,
        mobile_urls=mobile_urls(settings),
    )


@router.get("/mobile-qr.png")
def mobile_qr(request: Request):
    urls = mobile_urls(request.app.state.settings)
    if not urls:
        return Response("LAN sharing is disabled", status_code=404)
    return Response(qr_png(urls[0]), media_type="image/png")


@router.get("/open-data")
def open_data(request: Request):
    settings = request.app.state.settings
    try:
        open_path(settings.data_dir)
    except (OSError, RuntimeError) as exc:
        return flash_redirect("/settings", f"Nie udało się otworzyć folderu: {exc}", "bad")
    return flash_redirect("/settings", "Folder danych otwarty.")


def _backup_path(request: Request) -> Path:
    return request.app.state.settings.builds_dir / "simpletestsuite-backup.sqlite3"


@router.get("/backup")
def backup(request: Request):
    destination = _backup_path(request)
    backup_database(request.app.state.settings.db_path, destination)
    return FileResponse(
        destination,
        media_type="application/vnd.sqlite3",
        filename="simpletestsuite-backup.sqlite3",
    )


@router.get("/open-backup")
def open_backup(request: Request):
    destination = _backup_path(request)
    backup_database(request.app.state.settings.db_path, destination)
    try:
        open_path(destination)
    except (OSError, RuntimeError) as exc:
        return flash_redirect("/settings", f"Nie udało się otworzyć kopii: {exc}", "bad")
    return flash_redirect("/settings", "Kopia bazy otwarta.")


@router.post("/restore")
async def restore(
    request: Request,
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
):
    settings = request.app.state.settings
    db.close()
    destination = settings.uploads_dir / f"restore-{uuid4().hex}.sqlite3"
    destination.write_bytes(await file.read())
    try:
        database: Database = request.app.state.db
        safety = restore_database(database, destination)
    except Exception as exc:
        return flash_redirect("/settings", f"Nie udało się wczytać kopii: {friendly_error(exc)}", "bad")
    return flash_redirect(
        "/settings",
        f"Baza wczytana. Poprzednia kopia: {safety.name}",
    )


@router.post("/demo")
async def demo(request: Request, db: Session = Depends(get_db)):
    form = await request.form()
    force = str(form.get("force", "")).lower() in {"on", "true", "1"}
    try:
        result = create_demo(request.app.state.db, force=force)
    except Exception as exc:
        db.rollback()
        return flash_redirect(
            "/settings",
            f"Nie udało się wczytać przykładu: {friendly_error(exc)}",
            "bad",
        )
    db.expire_all()
    return flash_redirect(
        "/settings",
        f"Przykład gotowy: pytania: {result['questions']}, uczniowie: {result['students']}, arkusze: {result['copies']}.",
    )
