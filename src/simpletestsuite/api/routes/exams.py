"""/api/v1 exams endpoints."""

from __future__ import annotations


from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from ...core.services.exams import create_exam, delete_exam, get_exam, list_exams, update_exam
from ..deps import get_db
from ...core.errors import friendly_error

from .common import _fail
from .serializers import _exam

router = APIRouter(prefix="/api/v1", tags=["v1"])


@router.get("/exams")
def exams(db: Session = Depends(get_db)):
    return {"exams": [_exam(item) for item in list_exams(db)]}


@router.get("/exams/{exam_id}")
def exam_detail(exam_id: int, db: Session = Depends(get_db)):
    exam = get_exam(db, exam_id)
    if exam is None:
        return _fail("exam not found", 404)
    return _exam(exam)


@router.post("/exams")
async def exam_create(request: Request, db: Session = Depends(get_db)):
    payload = await request.json()
    try:
        exam = create_exam(
            db,
            title=str(payload.get("title", "")),
            question_ids=[int(item) for item in payload.get("question_ids") or []],
            template_id=payload.get("template_id"),
            description=str(payload.get("description", "")).strip() or None,
            shuffle_questions=bool(payload.get("shuffle_questions", True)),
            shuffle_answers=bool(payload.get("shuffle_answers", True)),
            variants=int(payload.get("variants", 1) or 1),
            negative_points=float(payload.get("negative_points", 0) or 0),
            force_unit_points=bool(payload.get("force_unit_points", False)),
            variant_mode=str(payload.get("variant_mode", "student")),
            separate_answer_sheet=bool(payload.get("separate_answer_sheet", False)),
            is_retake=bool(payload.get("is_retake", False)),
        )
        db.commit()
    except (ValueError, TypeError) as exc:
        db.rollback()
        return _fail(friendly_error(exc))
    return _exam(exam)


@router.put("/exams/{exam_id}")
async def exam_update(exam_id: int, request: Request, db: Session = Depends(get_db)):
    payload = await request.json()
    try:
        exam = update_exam(
            db,
            exam_id,
            title=str(payload.get("title", "")),
            question_ids=[int(item) for item in payload.get("question_ids") or []],
            template_id=payload.get("template_id"),
            description=str(payload.get("description", "")).strip() or None,
            shuffle_questions=bool(payload.get("shuffle_questions", True)),
            shuffle_answers=bool(payload.get("shuffle_answers", True)),
            variants=int(payload.get("variants", 1) or 1),
            negative_points=float(payload.get("negative_points", 0) or 0),
            force_unit_points=bool(payload.get("force_unit_points", False)),
            variant_mode=str(payload.get("variant_mode", "student")),
            separate_answer_sheet=bool(payload.get("separate_answer_sheet", False)),
            is_retake=bool(payload.get("is_retake", False)),
        )
        db.commit()
    except (ValueError, TypeError) as exc:
        db.rollback()
        return _fail(friendly_error(exc))
    return _exam(exam)


@router.delete("/exams/{exam_id}")
def exam_delete(exam_id: int, db: Session = Depends(get_db)):
    delete_exam(db, exam_id)
    db.commit()
    return {"ok": True}
