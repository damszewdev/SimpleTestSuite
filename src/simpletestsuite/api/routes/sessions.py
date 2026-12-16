"""/api/v1 sessions endpoints."""

from __future__ import annotations

from datetime import date
from pathlib import Path
from uuid import uuid4

from fastapi import APIRouter, Depends, File, Request, UploadFile
from fastapi.responses import FileResponse, Response
from sqlalchemy.orm import Session

from ...core import app_settings
from ...core.services.exams import list_exams
from ...core.services.imports import (
    export_results_csv,
)
from ...core.services.open import open_path, write_generated
from ...core.services.scans import scan_document
from ...core.services.retake import retake_failed
from ...core.services.review import review_questions, save_manual_answers
from ...core.services.sessions import (
    create_session,
    delete_session,
    get_session,
    grade_session,
    list_sessions,
    render_session,
    session_answers_pdf as answers_pdf_path,
    session_questions_pdf as questions_pdf_path,
)
from ..deps import get_db
from ...core.errors import friendly_error

from .common import _fail
from .serializers import _session_summary

router = APIRouter(prefix="/api/v1", tags=["v1"])


@router.get("/sessions")
def sessions(db: Session = Depends(get_db)):
    return {"sessions": [_session_summary(item) for item in list_sessions(db)]}


@router.get("/sessions/{session_id}")
def session_detail(session_id: int, request: Request, db: Session = Depends(get_db)):
    item = get_session(db, session_id)
    if item is None:
        return _fail("session not found", 404)
    preferences = app_settings.load(request.app.state.settings.data_dir)
    builds_dir = request.app.state.settings.builds_dir
    questions_pdf = questions_pdf_path(builds_dir, session_id)
    answers_pdf = answers_pdf_path(builds_dir, session_id)
    questions_exists = questions_pdf.exists()
    answers_exists = answers_pdf.exists()
    legacy_pdf = item.copies[0].pdf_path if item.copies else None
    pdf = str(questions_pdf) if questions_exists else legacy_pdf
    return {
        **_session_summary(item),
        "instructor": preferences.instructor,
        "pdf": pdf,
        "pdf_ready": questions_exists and answers_exists,
        "questions_pdf": str(questions_pdf) if questions_exists else None,
        "answers_pdf": str(answers_pdf) if answers_exists else None,
        "copies": [
            {
                "id": copy.id,
                "code": copy.code,
                "student": copy.student.full_name if copy.student else None,
                "student_id": copy.student.external_id if copy.student else None,
                "group": copy.student.group_name if copy.student else None,
                "variant": copy.variant,
                "status": copy.status,
                "score": copy.result.score if copy.result else None,
                "max_score": copy.result.max_score if copy.result else None,
                "manual": bool(copy.result and copy.result.manual),
            }
            for copy in item.copies
        ],
    }


@router.post("/sessions")
async def session_create(request: Request, db: Session = Depends(get_db)):
    payload = await request.json()
    try:
        item = create_session(
            db,
            exam_id=int(payload.get("exam_id", 0)),
            name=str(payload.get("name", "")),
            group_name=str(payload.get("group_name", "")).strip() or None,
            session_date=(
                date.fromisoformat(str(payload["date"]))
                if payload.get("date")
                else None
            ),
            anonymous_count=int(payload.get("anonymous_count", 0) or 0) or None,
            notes=str(payload.get("notes", "")).strip() or None,
            template_id=int(payload["template_id"]) if payload.get("template_id") else None,
        )
        db.commit()
    except (ValueError, TypeError) as exc:
        db.rollback()
        return _fail(friendly_error(exc))
    return _session_summary(item)


@router.post("/sessions/{session_id}/build")
def session_build(session_id: int, request: Request, db: Session = Depends(get_db)):
    preferences = app_settings.load(request.app.state.settings.data_dir)
    try:
        pdf = render_session(
            db,
            session_id,
            request.app.state.settings.builds_dir,
            instructor=preferences.instructor,
            image_root=request.app.state.settings.uploads_dir,
        )
    except (ValueError, RuntimeError) as exc:
        db.rollback()
        return _fail(friendly_error(exc))
    builds_dir = request.app.state.settings.builds_dir
    answers_pdf = answers_pdf_path(builds_dir, session_id)
    return {
        "ok": True,
        "pdf": str(pdf),
        "questions_pdf": str(pdf),
        "answers_pdf": str(answers_pdf),
    }


@router.post("/sessions/{session_id}/open-pdf")
def session_open_pdf(session_id: int, request: Request, db: Session = Depends(get_db)):
    item = get_session(db, session_id)
    if item is None or not item.copies or not item.copies[0].pdf_path:
        return _fail("session has no PDF")
    try:
        open_path(item.copies[0].pdf_path)
    except (OSError, RuntimeError) as exc:
        return _fail(str(exc))
    return {"ok": True}


@router.post("/sessions/{session_id}/open-results")
def session_open_results(session_id: int, request: Request, db: Session = Depends(get_db)):
    item = get_session(db, session_id)
    if item is None:
        return _fail("session not found", 404)
    path = write_generated(
        request.app.state.settings.builds_dir / "exports",
        f"wyniki-sesji-{session_id}.csv",
        export_results_csv(item),
    )
    try:
        open_path(path)
    except (OSError, RuntimeError) as exc:
        return _fail(str(exc))
    return {"ok": True}


@router.post("/sessions/{session_id}/scan")
async def session_scan(
    session_id: int,
    request: Request,
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
):
    settings = request.app.state.settings
    suffix = Path(file.filename or "scan.png").suffix or ".png"
    destination = settings.uploads_dir / f"native-{uuid4().hex}{suffix}"
    destination.write_bytes(await file.read())
    try:
        outcomes = scan_document(
            db,
            session_id,
            destination,
            file.filename or destination.name,
            dpi=settings.omr_dpi,
            image_dir=settings.uploads_dir / "scans" / f"session-{session_id}",
        )
        db.commit()
    except (ValueError, RuntimeError) as exc:
        db.rollback()
        return _fail(friendly_error(exc))
    finally:
        destination.unlink(missing_ok=True)
    return {"ok": True, "outcomes": outcomes}


@router.post("/sessions/{session_id}/grade")
def session_grade(session_id: int, db: Session = Depends(get_db)):
    try:
        count = grade_session(db, session_id)
        db.commit()
    except (ValueError, RuntimeError) as exc:
        db.rollback()
        return _fail(friendly_error(exc))
    return {"ok": True, "graded": count}


@router.delete("/sessions/{session_id}")
def session_delete(session_id: int, db: Session = Depends(get_db)):
    delete_session(db, session_id)
    db.commit()
    return {"ok": True}


@router.get("/sessions/{session_id}/copies/{copy_id}")
def copy_detail(session_id: int, copy_id: int, db: Session = Depends(get_db)):
    item = get_session(db, session_id)
    if item is None:
        return _fail("session not found", 404)
    copy = next((entry for entry in item.copies if entry.id == copy_id), None)
    if copy is None:
        return _fail("copy not found", 404)
    answers = (copy.result.answers if copy.result else {}) or {}
    questions = review_questions(db, item, copy.key_data or {})
    for question in questions:
        question["selected"] = answers.get(str(question["number"]), [])
    return {
        "copy": {
            "id": copy.id,
            "code": copy.code,
            "student": copy.student.full_name if copy.student else None,
            "student_id": copy.student.external_id if copy.student else None,
            "group": copy.student.group_name if copy.student else None,
            "status": copy.status,
            "score": copy.result.score if copy.result else None,
            "max_score": copy.result.max_score if copy.result else None,
            "manual": bool(copy.result and copy.result.manual),
        },
        "questions": questions,
    }


@router.post("/sessions/{session_id}/copies/{copy_id}/answers")
async def copy_answers(
    session_id: int,
    copy_id: int,
    request: Request,
    db: Session = Depends(get_db),
):
    item = get_session(db, session_id)
    if item is None:
        return _fail("session not found", 404)
    copy = next((entry for entry in item.copies if entry.id == copy_id), None)
    if copy is None:
        return _fail("copy not found", 404)
    payload = await request.json()
    raw = payload.get("answers") or {}
    try:
        answers = {
            str(number): sorted({int(value) for value in values})
            for number, values in raw.items()
        }
        save_manual_answers(
            db,
            copy,
            answers,
            negative_points=item.exam.negative_points if item.exam else 0.0,
        )
        if item.copies and all(entry.status == "graded" for entry in item.copies):
            item.status = "graded"
        db.commit()
    except (ValueError, TypeError) as exc:
        db.rollback()
        return _fail(friendly_error(exc))
    return _session_summary(item)


@router.get("/sessions/{session_id}/results.csv")
def session_results_csv(session_id: int, db: Session = Depends(get_db)):
    item = get_session(db, session_id)
    if item is None:
        return _fail("session not found", 404)
    return Response(
        "\ufeff" + export_results_csv(item),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="wyniki-sesji-{session_id}.csv"'},
    )


@router.get("/sessions/{session_id}/questions.pdf")
def session_questions_pdf_route(session_id: int, request: Request, db: Session = Depends(get_db)):
    item = get_session(db, session_id)
    if item is None:
        return _fail("session not found", 404)
    path = questions_pdf_path(request.app.state.settings.builds_dir, session_id)
    if not path.exists():
        return _fail("session has no question PDF")
    return FileResponse(
        path,
        media_type="application/pdf",
        filename=f"sprawdzian-{session_id}-pytania.pdf",
    )


@router.get("/sessions/{session_id}/answer-sheets.pdf")
def session_answers_pdf_route(session_id: int, request: Request, db: Session = Depends(get_db)):
    item = get_session(db, session_id)
    if item is None:
        return _fail("session not found", 404)
    path = answers_pdf_path(request.app.state.settings.builds_dir, session_id)
    if not path.exists():
        return _fail("session has no answer-sheet PDF")
    return FileResponse(
        path,
        media_type="application/pdf",
        filename=f"sprawdzian-{session_id}-karty-odpowiedzi.pdf",
    )


@router.get("/sessions/{session_id}/pdf")
def session_pdf(session_id: int, db: Session = Depends(get_db)):
    item = get_session(db, session_id)
    if item is None or not item.copies or not item.copies[0].pdf_path:
        return _fail("session has no PDF")
    path = Path(item.copies[0].pdf_path)
    if not path.exists():
        return _fail("session has no PDF")
    return FileResponse(path, media_type="application/pdf", filename=f"sprawdzian-{session_id}.pdf")


@router.post("/sessions/{session_id}/retake-failed")
async def session_retake_failed(
    session_id: int, request: Request, db: Session = Depends(get_db)
):
    payload = await request.json()
    preferences = app_settings.load(request.app.state.settings.data_dir)
    threshold = float(payload.get("threshold", preferences.pass_threshold) or 0)
    exam_id = payload.get("exam_id")
    if exam_id is None:
        source = get_session(db, session_id)
        title = source.exam.title if source and source.exam else ""
        candidates = [exam for exam in list_exams(db) if exam.is_retake]
        match = next(
            (exam for exam in candidates if title and title in exam.title),
            candidates[0] if candidates else None,
        )
        if match is None:
            return _fail(
                "Brak poprawkowego zbioru pytań. Utwórz go najpierw w Zbiorze pytań "
                "(opcja „Zbiór poprawkowy” i wybór procentu pytań z testu)."
            )
        exam_id = match.id
    try:
        item = retake_failed(
            db,
            session_id,
            threshold=threshold,
            name=str(payload.get("name", "")).strip() or None,
            exam_id=int(exam_id),
        )
        db.commit()
    except (ValueError, TypeError) as exc:
        db.rollback()
        return _fail(friendly_error(exc))
    return _session_summary(item)
