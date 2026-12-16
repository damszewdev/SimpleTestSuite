"""Local data settings: backup, restore, demo data."""

from __future__ import annotations

from pathlib import Path
from uuid import uuid4

from fastapi import APIRouter, Depends, File, Request, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ....core.db import Database
from ....core.models import Exam, Question, Session as ExamSession, Student
from ....core.seed import create_demo
from ....core.services.backup import backup_database, restore_database
from ....core.services.open import open_path
from ....core.services.supabase import (
    SupabaseError,
    auto_sync_once,
    configure_auto_sync,
    forget_supabase_passphrase,
    login_supabase,
    logout_supabase,
    pull_supabase_snapshot,
    push_supabase_snapshot,
    save_config,
    supabase_status,
    test_supabase_connection,
)
from ....api.deps import get_db
from ....core.errors import friendly_error
from ..templating import flash_redirect, render

router = APIRouter(prefix="/settings", tags=["settings"])


def _wake_auto(request: Request) -> None:
    wake = getattr(request.app.state.db, "change_event", None)
    if wake is not None:
        wake.set()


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
        supabase=supabase_status(settings),
    )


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


@router.post("/supabase/config")
async def supabase_config(request: Request):
    form = await request.form()
    try:
        save_config(
            request.app.state.settings,
            str(form.get("url", "")),
            str(form.get("anon_key", "")),
        )
    except SupabaseError as exc:
        return flash_redirect("/settings", str(exc), "bad")
    _wake_auto(request)
    return flash_redirect("/settings", "Konfiguracja Supabase zapisana.")


@router.post("/supabase/login")
async def supabase_login(request: Request):
    form = await request.form()
    try:
        login_supabase(
            request.app.state.settings,
            str(form.get("email", "")),
            str(form.get("password", "")),
        )
    except SupabaseError as exc:
        return flash_redirect("/settings", str(exc), "bad")
    _wake_auto(request)
    return flash_redirect("/settings", "Zalogowano do Supabase.")


@router.post("/supabase/logout")
def supabase_logout(request: Request):
    logout_supabase(request.app.state.settings)
    return flash_redirect("/settings", "Wylogowano z Supabase.")


@router.post("/supabase/test")
def supabase_test(request: Request):
    try:
        result = test_supabase_connection(request.app.state.settings)
    except SupabaseError as exc:
        return flash_redirect("/settings", str(exc), "bad")
    message = f"Połączono z Supabase jako {result.get('email') or '—'}."
    if not result.get("table_ready"):
        message += " " + str(result.get("warning") or "Brak tabel synchronizacji.")
    return flash_redirect("/settings", message, "ok" if result.get("table_ready") else "bad")


@router.post("/supabase/auto")
async def supabase_auto(request: Request):
    form = await request.form()
    try:
        configure_auto_sync(
            request.app.state.settings,
            enabled=form.get("enabled") == "on",
        )
    except SupabaseError as exc:
        return flash_redirect("/settings", f"Nie udało się zapisać automatu: {exc}", "bad")
    _wake_auto(request)
    return flash_redirect("/settings", "Ustawienia automatycznej synchronizacji zapisane.")


@router.post("/supabase/sync")
async def supabase_sync(request: Request):
    form = await request.form()
    mode = str(form.get("mode", "auto") or "auto").strip().lower()
    if mode not in {"auto", "push", "pull"}:
        return flash_redirect("/settings", "Niepoprawny kierunek synchronizacji.", "bad")
    settings = request.app.state.settings
    passphrase = str(form.get("passphrase", ""))
    remember = form.get("remember") == "on"
    try:
        if mode == "push":
            result = push_supabase_snapshot(settings, passphrase, remember=remember)
            action = "pushed"
            message = "Wymuszono wysłanie lokalnej bazy do Supabase."
        elif mode == "pull":
            result = pull_supabase_snapshot(
                settings, passphrase, request.app.state.db, remember=remember
            )
            action = "pulled"
            message = "Wymuszono pobranie bazy z Supabase (lokalna kopia bezpieczeństwa zachowana)."
        else:
            result = auto_sync_once(
                settings,
                request.app.state.db,
                force=True,
                passphrase=passphrase,
                remember=remember,
            )
            action = result.get("action")
            message = result.get("message") or ""
    except SupabaseError as exc:
        return flash_redirect("/settings", f"Nie udało się zsynchronizować: {exc}", "bad")
    if action == "pushed":
        message = message or "Zsynchronizowano: wysłano lokalne zmiany."
    elif action == "pulled":
        message = message or "Zsynchronizowano: pobrano zmiany z chmury."
    elif action == "noop":
        message = message or "Baza jest aktualna."
    return flash_redirect("/settings", message or "Synchronizacja zakończona.", "ok")


@router.post("/supabase/passphrase/forget")
def supabase_forget_passphrase(request: Request):
    forget_supabase_passphrase(request.app.state.settings)
    return flash_redirect("/settings", "Zapamiętane hasło szyfrowania usunięte.")
