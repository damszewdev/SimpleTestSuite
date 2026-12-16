"""/api/v1 questions endpoints."""

from __future__ import annotations

import base64

from fastapi import APIRouter, Depends, File, Request, UploadFile
from fastapi.responses import FileResponse, Response
from sqlalchemy.orm import Session

from ...core.services.imports import (
    export_questions_csv,
    import_questions_csv,
)
from ...core.images import resolve_image_path, store_question_image
from ...core.services.open import open_path, write_generated
from ...core.services.question_preview import render_question_preview
from ...core.services.questions import (
    create_question,
    delete_question,
    get_question,
    list_questions,
    update_question,
)
from ..deps import get_db
from ...core.errors import friendly_error

from .common import _fail
from .serializers import _answers, _kind, _question

router = APIRouter(prefix="/api/v1", tags=["v1"])


@router.get("/questions")
def questions(
    q: str = "",
    category: str = "",
    tag: str = "",
    db: Session = Depends(get_db),
):
    rows = list_questions(
        db,
        query=q or None,
        category=category or None,
        tag=tag or None,
    )
    return {"questions": [_question(row) for row in rows]}


@router.get("/questions/{question_id}")
def question_detail(question_id: int, db: Session = Depends(get_db)):
    question = get_question(db, question_id)
    if question is None:
        return _fail("question not found", 404)
    return _question(question)


@router.post("/questions")
async def question_create(request: Request, db: Session = Depends(get_db)):
    payload = await request.json()
    answers = _answers(payload)
    try:
        question = create_question(
            db,
            text=str(payload.get("text", "")),
            answers=answers,
            external_id=str(payload.get("external_id", "")).strip() or None,
            kind=_kind(answers),
            category=str(payload.get("category", "")).strip() or None,
            tags=payload.get("tags") or [],
            difficulty=int(payload.get("difficulty", 1) or 1),
            points=float(payload.get("points", 1) or 1),
            explanation=str(payload.get("explanation", "")).strip() or None,
            image_path=payload.get("image_path") or None,
        )
        db.commit()
    except (ValueError, TypeError) as exc:
        db.rollback()
        return _fail(friendly_error(exc))
    return _question(question)


@router.put("/questions/{question_id}")
async def question_update(question_id: int, request: Request, db: Session = Depends(get_db)):
    payload = await request.json()
    answers = _answers(payload)
    try:
        question = update_question(
            db,
            question_id,
            text=str(payload.get("text", "")),
            answers=answers,
            external_id=str(payload.get("external_id", "")).strip() or None,
            kind=_kind(answers),
            category=str(payload.get("category", "")).strip() or None,
            tags=payload.get("tags") or [],
            difficulty=int(payload.get("difficulty", 1) or 1),
            points=float(payload.get("points", 1) or 1),
            explanation=str(payload.get("explanation", "")).strip() or None,
            image_path=payload.get("image_path") or None,
        )
        db.commit()
    except (ValueError, TypeError) as exc:
        db.rollback()
        return _fail(friendly_error(exc))
    return _question(question)


@router.delete("/questions/{question_id}")
def question_delete(question_id: int, db: Session = Depends(get_db)):
    try:
        delete_question(db, question_id)
        db.commit()
    except ValueError as exc:
        db.rollback()
        return _fail(friendly_error(exc))
    return {"ok": True}


@router.post("/preview/question")
async def question_preview(request: Request):
    payload = await request.json()
    answers = [
        str(item.get("text", "") if isinstance(item, dict) else item)
        for item in (payload.get("answers") or [])
        if str(item.get("text", "") if isinstance(item, dict) else item).strip()
    ]
    settings = request.app.state.settings
    image_bytes = None
    encoded = payload.get("image_data")
    if isinstance(encoded, str) and encoded:
        try:
            image_bytes = base64.b64decode(encoded, validate=True)
        except ValueError:
            return _fail("nieprawidłowe dane zdjęcia")
    try:
        png = render_question_preview(
            str(payload.get("text", "")),
            answers,
            image_path=payload.get("image_path"),
            image_root=settings.uploads_dir,
            image_bytes=image_bytes,
        )
    except (ValueError, RuntimeError) as exc:
        return _fail(friendly_error(exc))
    return Response(png, media_type="image/png")


@router.post("/questions/{question_id}/image")
async def question_image(question_id: int, request: Request, file: UploadFile = File(...), db: Session = Depends(get_db)):
    question = get_question(db, question_id)
    if question is None:
        return _fail("question not found", 404)
    settings = request.app.state.settings
    try:
        image_path = store_question_image(
            db,
            question,
            settings.uploads_dir,
            file.filename,
            await file.read(),
        )
    except ValueError as exc:
        db.rollback()
        return _fail(str(exc))
    db.commit()
    return {"ok": True, "image_path": image_path}


@router.get("/questions/{question_id}/image")
def question_image_get(question_id: int, request: Request, db: Session = Depends(get_db)):
    question = get_question(db, question_id)
    if question is None or not question.image_path:
        return _fail("question has no image", 404)
    path = resolve_image_path(request.app.state.settings.uploads_dir, question.image_path)
    if path is None:
        return _fail("question image not found", 404)
    return FileResponse(path)


@router.post("/questions/import")
async def question_import(file: UploadFile = File(...), db: Session = Depends(get_db)):
    report = import_questions_csv(db, (await file.read()).decode("utf-8-sig"))
    return {"created": report.created, "updated": report.updated, "skipped": report.skipped, "errors": report.errors}


@router.post("/questions/open-export")
def question_export(request: Request, db: Session = Depends(get_db)):
    path = write_generated(
        request.app.state.settings.builds_dir / "exports",
        "pytania.csv",
        export_questions_csv(db),
    )
    open_path(path)
    return {"ok": True}


@router.get("/export/questions.csv")
def questions_export_csv(db: Session = Depends(get_db)):
    return Response(
        "\ufeff" + export_questions_csv(db),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="pytania.csv"'},
    )
