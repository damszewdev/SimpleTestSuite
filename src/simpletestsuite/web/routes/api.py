"""JSON API used by the Android scanner and scripts."""

from __future__ import annotations

from pathlib import Path
from uuid import uuid4

from fastapi import APIRouter, Depends, File, Request, UploadFile
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from ... import __version__
from ...models import Copy
from ...models import Session as ExamSession
from ...services.questions import list_questions, question_to_dict
from ...services.scans import scan_document
from ...services.sessions import get_session, list_sessions
from ..deps import get_db

router = APIRouter(prefix="/api", tags=["api"])


def session_summary(exam_session: ExamSession) -> dict:
    return {
        "id": exam_session.id,
        "name": exam_session.name,
        "exam": exam_session.exam.title if exam_session.exam else None,
        "date": exam_session.session_date.isoformat(),
        "group": exam_session.group_name,
        "status": exam_session.status,
        "copies": len(exam_session.copies),
        "scanned": len({scan.copy_id for scan in exam_session.scans if scan.copy_id}),
        "graded": sum(
            1
            for copy in exam_session.copies
            if copy.result is not None and copy.result.graded_at is not None
        ),
    }


@router.get("/health")
def health():
    return {"status": "ok", "version": __version__}


@router.get("/sessions")
def sessions(db: Session = Depends(get_db)):
    return {
        "status": "ok",
        "sessions": [session_summary(item) for item in list_sessions(db)],
    }


@router.get("/sessions/{session_id}")
def session_detail(session_id: int, db: Session = Depends(get_db)):
    exam_session = get_session(db, session_id)
    if exam_session is None:
        return JSONResponse({"status": "error", "message": "session not found"}, status_code=404)
    return {
        "status": "ok",
        "session": session_summary(exam_session),
        "copies": [
            {
                "code": copy.code,
                "student": copy.student.full_name if copy.student else None,
                "status": copy.status,
                "score": copy.result.score if copy.result else None,
                "max_score": copy.result.max_score if copy.result else None,
            }
            for copy in exam_session.copies
        ],
    }


@router.get("/questions")
def questions(q: str = "", db: Session = Depends(get_db)):
    return {"questions": [question_to_dict(question) for question in list_questions(db, query=q or None)]}


@router.get("/sessions/{session_id}/results")
def session_results(session_id: int, db: Session = Depends(get_db)):
    exam_session = get_session(db, session_id)
    if exam_session is None:
        return JSONResponse({"status": "error", "message": "session not found"}, status_code=404)
    return {
        "status": "ok",
        "session": {
            "id": exam_session.id,
            "name": exam_session.name,
            "status": exam_session.status,
        },
        "copies": [
            {
                "code": copy.code,
                "student": copy.student.full_name if copy.student else None,
                "status": copy.status,
                "score": copy.result.score if copy.result else None,
                "max_score": copy.result.max_score if copy.result else None,
            }
            for copy in exam_session.copies
        ],
    }


@router.post("/sessions/{session_id}/scan")
async def scan(
    session_id: int,
    request: Request,
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
):
    settings = request.app.state.settings
    settings.ensure_dirs()
    if get_session(db, session_id) is None:
        return JSONResponse({"status": "error", "message": "session not found"}, status_code=404)

    suffix = Path(file.filename or "scan.png").suffix or ".png"
    destination = settings.uploads_dir / f"api-{uuid4().hex}{suffix}"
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
    except Exception as exc:
        return JSONResponse(
            {"status": "error", "message": str(exc), "pages": []}, status_code=422
        )
    finally:
        destination.unlink(missing_ok=True)

    for row in outcomes:
        copy = db.get(Copy, row["copy_id"]) if row.get("copy_id") else None
        if copy is not None:
            row["student"] = copy.student.full_name if copy.student else None
            row["score"] = copy.result.score if copy.result else None
            row["max_score"] = copy.result.max_score if copy.result else None

    matched = sum(1 for row in outcomes if row["status"] == "ok")
    manual = sum(1 for row in outcomes if row["status"] == "manual")
    summary = {
        "pages": len(outcomes),
        "matched": matched,
        "manual": manual,
        "unknown": sum(1 for row in outcomes if row["status"] == "unknown"),
        "errors": sum(1 for row in outcomes if row["status"] == "error"),
    }
    return {
        # A manual copy is a successful read that deliberately kept the
        # teacher's corrections.
        "status": "ok" if matched + manual else "error",
        "copy_code": outcomes[0].get("copy_code") if outcomes else None,
        "answers": outcomes[0].get("answers", {}) if outcomes else {},
        "summary": summary,
        "pages": outcomes,
    }
