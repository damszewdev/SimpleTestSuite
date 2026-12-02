"""JSON API used by the Android prototype and scripts."""

from __future__ import annotations

from pathlib import Path
from uuid import uuid4

from fastapi import APIRouter, Depends, File, Request, UploadFile
from sqlalchemy.orm import Session

from ... import __version__
from ...services.questions import list_questions, question_to_dict
from ...services.scans import scan_document
from ...services.sessions import get_session
from ..deps import get_db

router = APIRouter(prefix="/api", tags=["api"])


@router.get("/health")
def health():
    return {"status": "ok", "version": __version__}


@router.get("/questions")
def questions(q: str = "", db: Session = Depends(get_db)):
    return {"questions": [question_to_dict(question) for question in list_questions(db, query=q or None)]}


@router.get("/sessions/{session_id}/results")
def session_results(session_id: int, db: Session = Depends(get_db)):
    session = get_session(db, session_id)
    if session is None:
        return {"status": "error", "message": "session not found"}
    return {
        "status": "ok",
        "session": {"id": session.id, "name": session.name, "status": session.status},
        "copies": [
            {
                "code": copy.code,
                "student": copy.student.full_name if copy.student else None,
                "status": copy.status,
                "score": copy.result.score if copy.result else None,
                "max_score": copy.result.max_score if copy.result else None,
            }
            for copy in session.copies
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
        return {"status": "error", "message": str(exc)}
    first = outcomes[0] if outcomes else {}
    return {
        "status": "ok" if outcomes else "error",
        "copy_code": first.get("copy_code"),
        "answers": first.get("answers", {}),
        "pages": outcomes,
    }
