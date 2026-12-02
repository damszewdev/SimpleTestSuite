"""Question bank routes."""

from __future__ import annotations

import io

from fastapi import APIRouter, Depends, Request
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from ...services.imports import export_questions_csv, import_questions_csv
from ...services.questions import (
    create_question,
    delete_question,
    get_question,
    list_questions,
    question_to_dict,
    update_question,
)
from ..deps import get_db
from ..templating import flash_redirect, render

router = APIRouter(prefix="/questions", tags=["questions"])


def _answer_payload(form) -> list[dict]:
    texts = form.getlist("answer_text")
    correct = set(form.getlist("answer_correct"))
    answers = []
    for index, value in enumerate(texts):
        value = str(value).strip()
        if value:
            answers.append({"text": value, "is_correct": str(index) in correct})
    return answers


def _form_state(form) -> dict:
    texts = form.getlist("answer_text")
    correct = set(form.getlist("answer_correct"))
    answers = [
        {"text": str(value), "is_correct": str(index) in correct}
        for index, value in enumerate(texts)
        if str(value).strip()
    ]
    if not answers:
        answers = [{"text": "", "is_correct": False} for _ in range(4)]
    return {
        "text": form.get("text", ""),
        "kind": form.get("kind", "single"),
        "category": form.get("category", ""),
        "tags": form.get("tags", ""),
        "difficulty": form.get("difficulty", 1),
        "points": form.get("points", 1),
        "external_id": form.get("external_id", ""),
        "explanation": form.get("explanation", ""),
        "answers": answers,
    }


@router.get("")
def question_list(
    request: Request,
    q: str = "",
    category: str = "",
    db: Session = Depends(get_db),
):
    questions = list_questions(db, query=q or None, category=category or None)
    categories = sorted({row.category for row in questions if row.category})
    return render(
        request,
        "questions/list.html",
        questions=questions,
        q=q,
        category=category,
        categories=categories,
    )


@router.get("/new")
def question_new(request: Request):
    return render(request, "questions/form.html", question=None, form={}, error=None)


@router.post("/new")
async def question_create(request: Request, db: Session = Depends(get_db)):
    form = await request.form()
    try:
        question = create_question(
            db,
            text=str(form.get("text", "")),
            answers=_answer_payload(form),
            external_id=str(form.get("external_id", "")).strip() or None,
            kind=str(form.get("kind", "single")),
            category=str(form.get("category", "")).strip() or None,
            tags=[t.strip() for t in str(form.get("tags", "")).replace(";", ",").split(",") if t.strip()],
            difficulty=int(form.get("difficulty", 1) or 1),
            points=float(form.get("points", 1.0) or 1.0),
            explanation=str(form.get("explanation", "")).strip() or None,
        )
        db.commit()
    except (ValueError, TypeError) as exc:
        db.rollback()
        return render(
            request,
            "questions/form.html",
            question=None,
            form=_form_state(form),
            error=str(exc),
        )
    return flash_redirect(f"/questions/{question.id}/edit", "Question created.")


@router.get("/{question_id}/edit")
def question_edit(question_id: int, request: Request, db: Session = Depends(get_db)):
    question = get_question(db, question_id)
    if question is None:
        return flash_redirect("/questions", "Question not found.", "bad")
    return render(
        request,
        "questions/form.html",
        question=question,
        form=question_to_dict(question),
        error=None,
    )


@router.post("/{question_id}/edit")
async def question_update(question_id: int, request: Request, db: Session = Depends(get_db)):
    form = await request.form()
    try:
        update_question(
            db,
            question_id,
            text=str(form.get("text", "")),
            answers=_answer_payload(form),
            external_id=str(form.get("external_id", "")).strip() or None,
            kind=str(form.get("kind", "single")),
            category=str(form.get("category", "")).strip() or None,
            tags=[t.strip() for t in str(form.get("tags", "")).replace(";", ",").split(",") if t.strip()],
            difficulty=int(form.get("difficulty", 1) or 1),
            points=float(form.get("points", 1.0) or 1.0),
            explanation=str(form.get("explanation", "")).strip() or None,
        )
        db.commit()
    except (ValueError, TypeError) as exc:
        db.rollback()
        question = get_question(db, question_id)
        return render(
            request,
            "questions/form.html",
            question=question,
            form=_form_state(form),
            error=str(exc),
        )
    return flash_redirect("/questions", "Question saved.")


@router.post("/{question_id}/delete")
def question_delete(question_id: int, db: Session = Depends(get_db)):
    try:
        delete_question(db, question_id)
        db.commit()
    except ValueError as exc:
        db.rollback()
        return flash_redirect("/questions", str(exc), "bad")
    return flash_redirect("/questions", "Question deleted.")


@router.get("/export.csv")
def question_export(db: Session = Depends(get_db)):
    data = export_questions_csv(db)
    return StreamingResponse(
        io.BytesIO(data.encode("utf-8")),
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="questions.csv"'},
    )


@router.get("/template.csv")
def question_template():
    header = (
        "external_id,text,kind,category,tags,difficulty,points,explanation,"
        "option_a,option_b,option_c,option_d,option_e,option_f,correct\n"
    )
    row = (
        "Q001,\"What is $2+2$?\",single,math,\"arithmetic;basics\",1,1,"
        "Two plus two.,3,4,5,6,,,\"B\"\n"
    )
    return StreamingResponse(
        io.BytesIO((header + row).encode("utf-8")),
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="questions-template.csv"'},
    )


@router.get("/import")
def question_import_form(request: Request):
    return render(request, "questions/import.html")


@router.post("/import")
async def question_import(request: Request, db: Session = Depends(get_db)):
    form = await request.form()
    upload = form.get("file")
    text = str(form.get("csv", ""))
    if upload is not None and getattr(upload, "filename", ""):
        text = (await upload.read()).decode("utf-8-sig")
    if not text.strip():
        return render(request, "questions/import.html", error="Paste CSV or choose a file.")
    try:
        report = import_questions_csv(db, text)
    except ValueError as exc:
        return render(request, "questions/import.html", error=str(exc))
    return render(request, "questions/import.html", report=report)
