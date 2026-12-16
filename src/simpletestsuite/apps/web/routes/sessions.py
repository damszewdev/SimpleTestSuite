"""Session list, build, scan and results."""

from __future__ import annotations

import io
from datetime import date
from pathlib import Path
from uuid import uuid4

from fastapi import APIRouter, Depends, File, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse, Response, StreamingResponse
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from ....core.models import Scan
from ....core import app_settings
from ....core.services.exams import list_exams
from ....core.services.imports import export_results_csv
from ....core.services.mobile import mobile_key_payload
from ....core.services.open import open_path, write_generated
from ....core.typst.render import render_question_cards
from ....core.services.templates import layout_for_template
from ....core.services.retake import duplicate_session
from ....core.services.review import (
    latest_scan,
    parse_answers_form,
    review_questions,
    save_manual_answers,
)
from ....core.services.scans import scan_document
from ....core.services.sessions import (
    create_session,
    delete_session,
    get_session,
    grade_session,
    list_sessions,
    render_session,
    session_answers_pdf as answers_pdf_path,
    session_questions_pdf as questions_pdf_path,
)
from ....core.services.students import group_options, list_students
from ....api.deps import get_db
from ....core.errors import friendly_error
from ..templating import flash_redirect, render

router = APIRouter(prefix="/sessions", tags=["sessions"])


@router.get("")
def session_list(request: Request, db: Session = Depends(get_db)):
    return render(request, "sessions/list.html", sessions=list_sessions(db))


@router.get("/new")
def session_new(request: Request, exam_id: int | None = None, db: Session = Depends(get_db)):
    return render(
        request,
        "sessions/form.html",
        exams=list_exams(db),
        students=list_students(db, active_only=True),
        groups=group_options(db),
        selected_exam=exam_id,
        today=date.today().isoformat(),
        error=None,
    )


@router.post("/new")
async def session_create(request: Request, db: Session = Depends(get_db)):
    form = await request.form()
    try:
        exam_id = int(form.get("exam_id", 0))
        session_date = date.fromisoformat(str(form.get("session_date", "")) or date.today().isoformat())
        session = create_session(
            db,
            exam_id=exam_id,
            name=str(form.get("name", "")),
            group_name=str(form.get("group_name", "")).strip() or None,
            session_date=session_date,
            anonymous_count=int(form.get("anonymous_count", 0) or 0) or None,
            notes=str(form.get("notes", "")).strip() or None,
        )
        db.commit()
    except (ValueError, TypeError) as exc:
        db.rollback()
        return render(
            request,
            "sessions/form.html",
            exams=list_exams(db),
            students=list_students(db, active_only=True),
            groups=group_options(db),
            selected_exam=int(form.get("exam_id", 0) or 0),
            today=date.today().isoformat(),
            error=friendly_error(exc),
        )
    return flash_redirect(f"/sessions/{session.id}", "Sprawdzian zrobiony. Są arkusze.")


@router.get("/{session_id}")
def session_detail(session_id: int, request: Request, db: Session = Depends(get_db)):
    session = get_session(db, session_id)
    if session is None:
        return flash_redirect("/sessions", "Nie znaleziono sprawdzianu.", "bad")
    builds_dir = request.app.state.settings.builds_dir
    questions_path = questions_pdf_path(builds_dir, session_id)
    answers_path = answers_pdf_path(builds_dir, session_id)
    questions_ready = questions_path.exists()
    answers_ready = answers_path.exists()
    pdf_path = session.copies[0].pdf_path if session.copies else None
    pdf_ready = questions_ready and answers_ready
    return render(
        request,
        "sessions/detail.html",
        session=session,
        pdf_ready=pdf_ready,
        pdf_path=pdf_path,
        questions_ready=questions_ready,
        answers_ready=answers_ready,
        questions_pdf_path=questions_path if questions_ready else None,
        answers_pdf_path=answers_path if answers_ready else None,
    )


@router.post("/{session_id}/duplicate")
def session_duplicate(session_id: int, db: Session = Depends(get_db)):
    try:
        new_session = duplicate_session(db, session_id)
        db.commit()
    except (ValueError, RuntimeError, SQLAlchemyError) as exc:
        db.rollback()
        return flash_redirect(f"/sessions/{session_id}", f"Nie udało się powtórzyć sprawdzianu: {friendly_error(exc)}", "bad")
    return flash_redirect(
        f"/sessions/{new_session.id}", "Nowy sprawdzian zrobiony. Ma nowe kody arkuszy."
    )


@router.post("/{session_id}/build")
def session_build(session_id: int, request: Request, db: Session = Depends(get_db)):
    try:
        pdf = render_session(
            db,
            session_id,
            request.app.state.settings.builds_dir,
            instructor=app_settings.load(request.app.state.settings.data_dir).instructor,
            image_root=request.app.state.settings.uploads_dir,
        )
    except (ValueError, RuntimeError) as exc:
        db.rollback()
        return flash_redirect(f"/sessions/{session_id}", f"Nie udało się zrobić PDF: {friendly_error(exc)}", "bad")
    if request.app.state.settings.open_pdf:
        try:
            open_path(pdf)
        except (OSError, RuntimeError):
            pass
    return flash_redirect(f"/sessions/{session_id}", f"PDF-y zrobione: {pdf.name} + karty odpowiedzi.")


@router.get("/{session_id}/open-pdf")
def session_open_pdf(session_id: int, db: Session = Depends(get_db)):
    exam_session = get_session(db, session_id)
    if exam_session is None or not exam_session.copies:
        return flash_redirect("/sessions", "Nie znaleziono sprawdzianu.", "bad")
    path = exam_session.copies[0].pdf_path
    if not path or not Path(path).exists():
        return flash_redirect(f"/sessions/{session_id}", "Najpierw zrób PDF.", "bad")
    try:
        open_path(path)
    except (OSError, RuntimeError) as exc:
        return flash_redirect(f"/sessions/{session_id}", f"Nie udało się otworzyć PDF: {exc}", "bad")
    return flash_redirect(f"/sessions/{session_id}", "PDF otwarty w systemowej przeglądarce.")


def _question_cards_path(request: Request, session_id: int) -> Path:
    return request.app.state.settings.builds_dir / f"session-{session_id}-questions.pdf"


@router.get("/{session_id}/questions.pdf")
def session_questions_pdf(
    session_id: int, request: Request, db: Session = Depends(get_db)
):
    exam_session = get_session(db, session_id)
    if exam_session is None:
        return flash_redirect("/sessions", "Nie znaleziono sprawdzianu.", "bad")
    path = questions_pdf_path(request.app.state.settings.builds_dir, session_id)
    if not path.exists():
        return flash_redirect(f"/sessions/{session_id}", "Najpierw zrób PDF.", "bad")
    return FileResponse(
        path,
        media_type="application/pdf",
        filename=f"sprawdzian-{session_id}-pytania.pdf",
    )


@router.get("/{session_id}/open-questions")
def session_open_questions(
    session_id: int, request: Request, db: Session = Depends(get_db)
):
    path = questions_pdf_path(request.app.state.settings.builds_dir, session_id)
    if not path.exists():
        return flash_redirect(f"/sessions/{session_id}", "Najpierw zrób PDF.", "bad")
    try:
        open_path(path)
    except (OSError, RuntimeError) as exc:
        return flash_redirect(f"/sessions/{session_id}", f"Nie udało się otworzyć PDF: {exc}", "bad")
    return flash_redirect(f"/sessions/{session_id}", "Pytania otwarte w systemowej przeglądarce.")


@router.get("/{session_id}/answer-sheets.pdf")
def session_answers_pdf(
    session_id: int, request: Request, db: Session = Depends(get_db)
):
    exam_session = get_session(db, session_id)
    if exam_session is None:
        return flash_redirect("/sessions", "Nie znaleziono sprawdzianu.", "bad")
    path = answers_pdf_path(request.app.state.settings.builds_dir, session_id)
    if not path.exists():
        return flash_redirect(f"/sessions/{session_id}", "Najpierw zrób PDF.", "bad")
    return FileResponse(
        path,
        media_type="application/pdf",
        filename=f"sprawdzian-{session_id}-karty-odpowiedzi.pdf",
    )


@router.get("/{session_id}/open-answer-sheets")
def session_open_answers(
    session_id: int, request: Request, db: Session = Depends(get_db)
):
    path = answers_pdf_path(request.app.state.settings.builds_dir, session_id)
    if not path.exists():
        return flash_redirect(f"/sessions/{session_id}", "Najpierw zrób PDF.", "bad")
    try:
        open_path(path)
    except (OSError, RuntimeError) as exc:
        return flash_redirect(f"/sessions/{session_id}", f"Nie udało się otworzyć PDF: {exc}", "bad")
    return flash_redirect(f"/sessions/{session_id}", "Karty odpowiedzi otwarte w systemowej przeglądarce.")


@router.get("/{session_id}/question-cards.pdf")
def session_question_cards(
    session_id: int, request: Request, db: Session = Depends(get_db)
):
    exam_session = get_session(db, session_id)
    if exam_session is None:
        return flash_redirect("/sessions", "Nie znaleziono sprawdzianu.", "bad")
    path = _question_cards_path(request, session_id)
    if not path.exists():
        layout = layout_for_template(exam_session.exam.template)
        render_question_cards(
            exam_session.exam, exam_session, layout,
            request.app.state.settings.builds_dir,
            image_root=request.app.state.settings.uploads_dir,
        )
    return FileResponse(path, media_type="application/pdf", filename=path.name)


@router.get("/{session_id}/open-question-cards")
def session_open_question_cards(
    session_id: int, request: Request, db: Session = Depends(get_db)
):
    path = _question_cards_path(request, session_id)
    if not path.exists():
        return flash_redirect(f"/sessions/{session_id}", "Najpierw zrób karty pytań.", "bad")
    try:
        open_path(path)
    except (OSError, RuntimeError) as exc:
        return flash_redirect(f"/sessions/{session_id}", f"Nie udało się otworzyć kart: {exc}", "bad")
    return flash_redirect(f"/sessions/{session_id}", "Karty pytań otwarte.")


@router.get("/{session_id}/mobile-key.json")
def session_mobile_key(
    session_id: int,
    request: Request,
    db: Session = Depends(get_db),
):
    """Portable answer key for the standalone Android scanner."""

    exam_session = get_session(db, session_id)
    if exam_session is None:
        return flash_redirect("/sessions", "Nie znaleziono sprawdzianu.", "bad")
    try:
        payload = mobile_key_payload(
            db,
            exam_session,
            request.app.state.settings.builds_dir,
            preferences=app_settings.load(request.app.state.settings.data_dir),
        )
    except ValueError:
        return flash_redirect(
            f"/sessions/{session_id}",
            "Najpierw zrób PDF, żeby powstały klucze arkuszy.",
            "bad",
        )
    return JSONResponse(
        payload,
        headers={
            "Content-Disposition": f'attachment; filename="session-{session_id}-mobile-key.json"'
        },
    )


@router.get("/{session_id}/pdf")
def session_pdf(session_id: int, db: Session = Depends(get_db)):
    session = get_session(db, session_id)
    if session is None or not session.copies:
        return flash_redirect("/sessions", "Nie znaleziono sprawdzianu.", "bad")
    path = session.copies[0].pdf_path
    if not path or not Path(path).exists():
        return flash_redirect(f"/sessions/{session_id}", "Najpierw zrób PDF.", "bad")
    return FileResponse(path, media_type="application/pdf", filename=f"session-{session_id}.pdf")


@router.post("/{session_id}/scan")
async def session_scan(
    session_id: int,
    request: Request,
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
):
    settings = request.app.state.settings
    suffix = Path(file.filename or "scan.png").suffix or ".png"
    destination = settings.uploads_dir / f"{uuid4().hex}{suffix}"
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
    except (ValueError, RuntimeError) as exc:
        return flash_redirect(f"/sessions/{session_id}", f"Nie udało się odczytać zdjęcia: {friendly_error(exc)}", "bad")
    ok = sum(1 for row in outcomes if row["status"] == "ok")
    manual = sum(1 for row in outcomes if row["status"] == "manual")
    unknown = sum(1 for row in outcomes if row["status"] == "unknown")
    error = sum(1 for row in outcomes if row["status"] == "error")
    message = (
        f"Odczytano strony: {len(outcomes)}. Dopasowane: {ok}, "
        f"ręczne: {manual}, nieznane: {unknown}, błędy: {error}."
    )
    return flash_redirect(f"/sessions/{session_id}", message, "ok" if ok else "bad")


@router.post("/{session_id}/grade")
def session_grade(session_id: int, db: Session = Depends(get_db)):
    try:
        count = grade_session(db, session_id)
    except (ValueError, RuntimeError) as exc:
        db.rollback()
        return flash_redirect(f"/sessions/{session_id}", f"Nie udało się sprawdzić: {friendly_error(exc)}", "bad")
    return flash_redirect(f"/sessions/{session_id}/results", f"Sprawdzone arkusze: {count}.")


@router.get("/{session_id}/copies/{copy_id}")
def copy_review(
    session_id: int,
    copy_id: int,
    request: Request,
    db: Session = Depends(get_db),
):
    exam_session = get_session(db, session_id)
    if exam_session is None:
        return flash_redirect("/sessions", "Nie znaleziono sprawdzianu.", "bad")
    copy = next((item for item in exam_session.copies if item.id == copy_id), None)
    if copy is None:
        return flash_redirect(f"/sessions/{session_id}", "Nie znaleziono arkusza.", "bad")
    scan = latest_scan(db, copy.id)
    answers = copy.result.answers if copy.result else {}
    return render(
        request,
        "sessions/review.html",
        session=exam_session,
        copy=copy,
        scan=scan,
        key_questions=review_questions(db, exam_session, copy.key_data or {}),
        answers=answers,
    )


@router.post("/{session_id}/copies/{copy_id}/answers")
async def copy_manual_answers(
    session_id: int,
    copy_id: int,
    request: Request,
    db: Session = Depends(get_db),
):
    exam_session = get_session(db, session_id)
    if exam_session is None:
        return flash_redirect("/sessions", "Nie znaleziono sprawdzianu.", "bad")
    copy = next((item for item in exam_session.copies if item.id == copy_id), None)
    if copy is None:
        return flash_redirect(f"/sessions/{session_id}", "Nie znaleziono arkusza.", "bad")
    form = await request.form()
    try:
        answers = parse_answers_form(form, copy.key_data or {})
        save_manual_answers(
            db,
            copy,
            answers,
            negative_points=exam_session.exam.negative_points,
        )
        if exam_session.copies and all(
            item.status == "graded" for item in exam_session.copies
        ):
            exam_session.status = "graded"
        db.commit()
    except (ValueError, TypeError) as exc:
        db.rollback()
        return flash_redirect(
            f"/sessions/{session_id}/copies/{copy_id}",
            f"Nie udało się zapisać: {friendly_error(exc)}",
            "bad",
        )
    return flash_redirect(
        f"/sessions/{session_id}/copies/{copy_id}",
        "Ręczne odpowiedzi zapisane. Arkusz sprawdzony.",
    )


def _scan_path(request: Request, session_id: int, scan: Scan | None) -> Path | None:
    if scan is None or scan.session_id != session_id or not scan.image_path:
        return None
    uploads = request.app.state.settings.uploads_dir.resolve()
    stored = Path(scan.image_path)
    candidates = []
    if stored.is_absolute():
        # Backwards compatibility with the first 0.1 builds.
        candidates.append(stored)
    else:
        candidates.append(uploads / "scans" / f"session-{session_id}" / stored.name)
    path = next((item.resolve() for item in candidates if item.exists()), None)
    if path is None or not path.is_relative_to(uploads):
        return None
    return path


@router.get("/{session_id}/scans/{scan_id}/image")
def scan_image(
    session_id: int,
    scan_id: int,
    request: Request,
    db: Session = Depends(get_db),
):
    path = _scan_path(request, session_id, db.get(Scan, scan_id))
    if path is None:
        return Response("scan image not found", status_code=404)
    return FileResponse(path, media_type="image/png")


@router.get("/{session_id}/scans/{scan_id}/open-image")
def scan_open_image(
    session_id: int,
    scan_id: int,
    request: Request,
    db: Session = Depends(get_db),
):
    path = _scan_path(request, session_id, db.get(Scan, scan_id))
    if path is None:
        return flash_redirect(f"/sessions/{session_id}", "Nie znaleziono zdjęcia arkusza.", "bad")
    try:
        open_path(path)
    except (OSError, RuntimeError) as exc:
        return flash_redirect(f"/sessions/{session_id}", f"Nie udało się otworzyć zdjęcia: {exc}", "bad")
    return flash_redirect(f"/sessions/{session_id}", "Zdjęcie arkusza otwarte.")


@router.get("/{session_id}/results")
def session_results(session_id: int, request: Request, db: Session = Depends(get_db)):
    session = get_session(db, session_id)
    if session is None:
        return flash_redirect("/sessions", "Nie znaleziono sprawdzianu.", "bad")
    copies = sorted(
        session.copies,
        key=lambda c: (c.student.last_name if c.student else "ZZZ", c.code),
    )
    return render(request, "sessions/results.html", session=session, copies=copies)


@router.get("/{session_id}/results.csv")
def session_results_csv(session_id: int, db: Session = Depends(get_db)):
    session = get_session(db, session_id)
    if session is None:
        return flash_redirect("/sessions", "Nie znaleziono sprawdzianu.", "bad")
    return StreamingResponse(
        io.BytesIO(export_results_csv(session).encode("utf-8")),
        media_type="text/csv",
        headers={
            "Content-Disposition": f'attachment; filename="session-{session_id}-results.csv"'
        },
    )


@router.get("/{session_id}/open-results.csv")
def session_open_results_csv(
    session_id: int, request: Request, db: Session = Depends(get_db)
):
    session = get_session(db, session_id)
    if session is None:
        return flash_redirect("/sessions", "Nie znaleziono sprawdzianu.", "bad")
    path = write_generated(
        request.app.state.settings.builds_dir / "exports",
        f"wyniki-sesji-{session_id}.csv",
        export_results_csv(session),
    )
    try:
        open_path(path)
    except (OSError, RuntimeError) as exc:
        return flash_redirect(f"/sessions/{session_id}/results", f"Nie udało się otworzyć CSV: {exc}", "bad")
    return flash_redirect(f"/sessions/{session_id}/results", "Wyniki CSV otwarte.")


@router.post("/{session_id}/delete")
def session_delete(session_id: int, db: Session = Depends(get_db)):
    delete_session(db, session_id)
    db.commit()
    return flash_redirect("/sessions", "Sprawdzian usunięty.")
