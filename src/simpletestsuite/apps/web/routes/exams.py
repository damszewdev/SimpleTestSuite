"""Exam builder routes."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from ....core.services.exams import (
    create_exam,
    delete_exam,
    get_exam,
    list_exams,
    update_exam,
)
from ....core.services.questions import list_questions
from ....core.services.templates import list_templates
from ....api.deps import get_db
from ....core.errors import friendly_error
from ..templating import flash_redirect, int_list, render

router = APIRouter(prefix="/exams", tags=["exams"])


def _facets(questions):
    categories = sorted({q.category for q in questions if q.category})
    topics = sorted({tag for q in questions for tag in (q.tags or [])})
    return categories, topics


@router.get("")
def exam_list(request: Request, db: Session = Depends(get_db)):
    return render(request, "exams/list.html", exams=list_exams(db))


@router.get("/new")
def exam_new(request: Request, q: str = "", db: Session = Depends(get_db)):
    questions = list_questions(db, query=q or None)
    categories, topics = _facets(questions)
    return render(
        request,
        "exams/form.html",
        exam=None,
        questions=questions,
        selected=[],
        templates=list_templates(db),
        values={},
        q=q,
        categories=categories,
        topics=topics,
        error=None,
    )


@router.post("/new")
async def exam_create(request: Request, db: Session = Depends(get_db)):
    form = await request.form()
    try:
        exam = create_exam(
            db,
            title=str(form.get("title", "")),
            question_ids=int_list(form.getlist("question_ids")),
            template_id=int(form.get("template_id")) if form.get("template_id") else None,
            description=str(form.get("description", "")).strip() or None,
            shuffle_questions=form.get("shuffle_questions", "on") == "on",
            shuffle_answers=form.get("shuffle_answers", "on") == "on",
            variants=int(form.get("variants", 1) or 1),
            negative_points=float(form.get("negative_points", 0) or 0),
            force_unit_points=form.get("force_unit_points") == "on",
            variant_mode="group" if form.get("variants_by_group") == "on" else "student",
            separate_answer_sheet=form.get("separate_answer_sheet") == "on",
        )
        db.commit()
    except (ValueError, TypeError) as exc:
        db.rollback()
        return render(
            request,
            "exams/form.html",
            exam=None,
            questions=list_questions(db),
            selected=int_list(form.getlist("question_ids")),
            templates=list_templates(db),
            values=dict(form),
            q="",
            categories=_facets(list_questions(db))[0],
            topics=_facets(list_questions(db))[1],
            error=friendly_error(exc),
        )
    return flash_redirect(f"/exams/{exam.id}/edit", "Test zrobiony.")


@router.get("/{exam_id}/edit")
def exam_edit(exam_id: int, request: Request, q: str = "", db: Session = Depends(get_db)):
    exam = get_exam(db, exam_id)
    if exam is None:
        return flash_redirect("/exams", "Nie znaleziono testu.", "bad")
    questions = list_questions(db, query=q or None)
    categories, topics = _facets(questions)
    return render(
        request,
        "exams/form.html",
        exam=exam,
        questions=questions,
        selected=[link.question_id for link in exam.questions],
        templates=list_templates(db),
        values={},
        q=q,
        categories=categories,
        topics=topics,
        error=None,
    )


@router.post("/{exam_id}/edit")
async def exam_update(exam_id: int, request: Request, db: Session = Depends(get_db)):
    form = await request.form()
    try:
        update_exam(
            db,
            exam_id,
            title=str(form.get("title", "")),
            question_ids=int_list(form.getlist("question_ids")),
            template_id=int(form.get("template_id")) if form.get("template_id") else None,
            description=str(form.get("description", "")).strip() or None,
            shuffle_questions=form.get("shuffle_questions", "on") == "on",
            shuffle_answers=form.get("shuffle_answers", "on") == "on",
            variants=int(form.get("variants", 1) or 1),
            negative_points=float(form.get("negative_points", 0) or 0),
            force_unit_points=form.get("force_unit_points") == "on",
            variant_mode="group" if form.get("variants_by_group") == "on" else "student",
            separate_answer_sheet=form.get("separate_answer_sheet") == "on",
        )
        db.commit()
    except (ValueError, TypeError) as exc:
        db.rollback()
        return render(
            request,
            "exams/form.html",
            exam=get_exam(db, exam_id),
            questions=list_questions(db),
            selected=int_list(form.getlist("question_ids")),
            templates=list_templates(db),
            values=dict(form),
            q="",
            categories=_facets(list_questions(db))[0],
            topics=_facets(list_questions(db))[1],
            error=friendly_error(exc),
        )
    return flash_redirect("/exams", "Test zapisany.")


@router.post("/{exam_id}/delete")
def exam_delete(exam_id: int, db: Session = Depends(get_db)):
    delete_exam(db, exam_id)
    db.commit()
    return flash_redirect("/exams", "Test usunięty.")
