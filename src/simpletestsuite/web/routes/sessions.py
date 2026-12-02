"""Session list, build, scan and results."""

from __future__ import annotations

import csv
import io
from datetime import date
from pathlib import Path
from uuid import uuid4

from fastapi import APIRouter, Depends, File, Request, UploadFile
from fastapi.responses import FileResponse, StreamingResponse
from sqlalchemy.orm import Session

from ...services.exams import list_exams
from ...services.scans import scan_document
from ...services.sessions import (
    create_session,
    delete_session,
    get_session,
    grade_session,
    list_sessions,
    render_session,
)
from ...services.students import list_students
from ..deps import get_db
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
        groups=sorted({s.group_name for s in list_students(db, active_only=True) if s.group_name}),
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
            groups=sorted({s.group_name for s in list_students(db, active_only=True) if s.group_name}),
            selected_exam=int(form.get("exam_id", 0) or 0),
            today=date.today().isoformat(),
            error=str(exc),
        )
    return flash_redirect(f"/sessions/{session.id}", "Session created with copies.")


@router.get("/{session_id}")
def session_detail(session_id: int, request: Request, db: Session = Depends(get_db)):
    session = get_session(db, session_id)
    if session is None:
        return flash_redirect("/sessions", "Session not found.", "bad")
    pdf_path = session.copies[0].pdf_path if session.copies else None
    pdf_ready = bool(pdf_path and Path(pdf_path).exists())
    return render(
        request,
        "sessions/detail.html",
        session=session,
        pdf_ready=pdf_ready,
        pdf_path=pdf_path,
    )


@router.post("/{session_id}/build")
def session_build(session_id: int, request: Request, db: Session = Depends(get_db)):
    try:
        pdf = render_session(db, session_id, request.app.state.settings.builds_dir)
    except (ValueError, RuntimeError) as exc:
        db.rollback()
        return flash_redirect(f"/sessions/{session_id}", f"Build failed: {exc}", "bad")
    return flash_redirect(f"/sessions/{session_id}", f"PDF built: {pdf.name}")


@router.get("/{session_id}/pdf")
def session_pdf(session_id: int, db: Session = Depends(get_db)):
    session = get_session(db, session_id)
    if session is None or not session.copies:
        return flash_redirect("/sessions", "Session not found.", "bad")
    path = session.copies[0].pdf_path
    if not path or not Path(path).exists():
        return flash_redirect(f"/sessions/{session_id}", "Build the PDF first.", "bad")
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
        )
    except (ValueError, RuntimeError) as exc:
        return flash_redirect(f"/sessions/{session_id}", f"Scan failed: {exc}", "bad")
    ok = sum(1 for row in outcomes if row["status"] == "ok")
    unknown = sum(1 for row in outcomes if row["status"] == "unknown")
    error = sum(1 for row in outcomes if row["status"] == "error")
    message = f"Scanned {len(outcomes)} page(s): {ok} matched, {unknown} unknown, {error} error."
    return flash_redirect(f"/sessions/{session_id}", message, "ok" if ok else "bad")


@router.post("/{session_id}/grade")
def session_grade(session_id: int, db: Session = Depends(get_db)):
    try:
        count = grade_session(db, session_id)
    except (ValueError, RuntimeError) as exc:
        db.rollback()
        return flash_redirect(f"/sessions/{session_id}", f"Grading failed: {exc}", "bad")
    return flash_redirect(f"/sessions/{session_id}/results", f"Graded {count} copy/copies.")


@router.get("/{session_id}/results")
def session_results(session_id: int, request: Request, db: Session = Depends(get_db)):
    session = get_session(db, session_id)
    if session is None:
        return flash_redirect("/sessions", "Session not found.", "bad")
    copies = sorted(
        session.copies,
        key=lambda c: (c.student.last_name if c.student else "ZZZ", c.code),
    )
    return render(request, "sessions/results.html", session=session, copies=copies)


@router.get("/{session_id}/results.csv")
def session_results_csv(session_id: int, db: Session = Depends(get_db)):
    session = get_session(db, session_id)
    if session is None:
        return flash_redirect("/sessions", "Session not found.", "bad")
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["student", "external_id", "group", "code", "status", "score", "max_score"])
    for copy in session.copies:
        student = copy.student
        writer.writerow(
            [
                student.full_name if student else "",
                student.external_id if student else "",
                student.group_name if student else "",
                copy.code,
                copy.status,
                copy.result.score if copy.result else "",
                copy.result.max_score if copy.result else "",
            ]
        )
    return StreamingResponse(
        io.BytesIO(output.getvalue().encode("utf-8")),
        media_type="text/csv",
        headers={
            "Content-Disposition": f'attachment; filename="session-{session_id}-results.csv"'
        },
    )


@router.post("/{session_id}/delete")
def session_delete(session_id: int, db: Session = Depends(get_db)):
    delete_session(db, session_id)
    db.commit()
    return flash_redirect("/sessions", "Session deleted.")
