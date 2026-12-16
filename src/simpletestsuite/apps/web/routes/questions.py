"""Question bank routes."""

from __future__ import annotations

import io

from fastapi import APIRouter, Depends, Request
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from ....core.services.imports import export_questions_csv, import_questions_csv
from ....core.services.open import open_path, write_generated
from ....core.services.questions import (
    create_question,
    delete_question,
    get_question,
    list_questions,
    question_to_dict,
    update_question,
)
from ....api.deps import get_db
from ....core.errors import friendly_error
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


def _kind_from_form(form) -> str:
    return "multiple" if len(set(form.getlist("answer_correct"))) > 1 else "single"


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
        "kind": _kind_from_form(form),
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
    tag: str = "",
    db: Session = Depends(get_db),
):
    questions = list_questions(
        db, query=q or None, category=category or None, tag=tag or None
    )
    all_questions = list_questions(db)
    categories = sorted({row.category for row in all_questions if row.category})
    topics = sorted({item for row in all_questions for item in (row.tags or [])})
    return render(
        request,
        "questions/list.html",
        questions=questions,
        q=q,
        category=category,
        tag=tag,
        categories=categories,
        topics=topics,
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
            kind=_kind_from_form(form),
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
            error=friendly_error(exc),
        )
    return flash_redirect(f"/questions/{question.id}/edit", "Pytanie zapisane.")


@router.get("/{question_id}/edit")
def question_edit(question_id: int, request: Request, db: Session = Depends(get_db)):
    question = get_question(db, question_id)
    if question is None:
        return flash_redirect("/questions", "Nie znaleziono pytania.", "bad")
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
            kind=_kind_from_form(form),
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
            error=friendly_error(exc),
        )
    return flash_redirect("/questions", "Pytanie zapisane.")


@router.post("/{question_id}/delete")
def question_delete(question_id: int, db: Session = Depends(get_db)):
    try:
        delete_question(db, question_id)
        db.commit()
    except ValueError as exc:
        db.rollback()
        return flash_redirect("/questions", friendly_error(exc), "bad")
    return flash_redirect("/questions", "Pytanie usunięte.")


@router.get("/export.csv")
def question_export(db: Session = Depends(get_db)):
    data = export_questions_csv(db)
    return StreamingResponse(
        io.BytesIO(data.encode("utf-8")),
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="questions.csv"'},
    )


def _question_sample_csv() -> str:
    import csv

    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(
        [
            "external_id",
            "text",
            "kind",
            "category",
            "tags",
            "difficulty",
            "points",
            "explanation",
            "option_a",
            "option_b",
            "option_c",
            "option_d",
            "option_e",
            "option_f",
            "correct",
        ]
    )
    writer.writerow(
        [
            "Q001",
            "Ile to $2+2$?",
            "single",
            "matematyka",
            "arytmetyka;podstawy",
            1,
            1,
            "Dwa dodać dwa to cztery.",
            3,
            4,
            5,
            6,
            "",
            "",
            "B",
        ]
    )
    writer.writerow(
        [
            "Q002",
            "Które z tych liczb są *parzyste*?",
            "multiple",
            "matematyka",
            "liczby;parzystość",
            2,
            2,
            "Liczby parzyste dzielą się przez 2.",
            2,
            3,
            4,
            5,
            "",
            "",
            "A,C",
        ]
    )
    writer.writerow(
        [
            "Q003",
            "Jaka jest stolica Polski?",
            "single",
            "geografia",
            "Europa;stolice",
            1,
            1,
            "Stolicą Polski jest Warszawa.",
            "Warszawa",
            "Kraków",
            "Gdańsk",
            "Poznań",
            "",
            "",
            "A",
        ]
    )
    return output.getvalue()


@router.get("/template.csv")
def question_template():
    return StreamingResponse(
        io.BytesIO(_question_sample_csv().encode("utf-8")),
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="przyklad-pytania.csv"'},
    )


@router.get("/open-export.csv")
def question_open_export(request: Request, db: Session = Depends(get_db)):
    path = write_generated(
        request.app.state.settings.builds_dir / "exports",
        "pytania.csv",
        export_questions_csv(db),
    )
    try:
        open_path(path)
    except (OSError, RuntimeError) as exc:
        return flash_redirect("/questions", f"Nie udało się otworzyć CSV: {exc}", "bad")
    return flash_redirect("/questions", "CSV pytań otwarty.")


@router.get("/open-sample.csv")
def question_open_sample(request: Request):
    path = write_generated(
        request.app.state.settings.builds_dir / "exports",
        "przyklad-pytania.csv",
        _question_sample_csv(),
    )
    try:
        open_path(path)
    except (OSError, RuntimeError) as exc:
        return flash_redirect("/questions", f"Nie udało się otworzyć przykładu: {exc}", "bad")
    return flash_redirect("/questions", "Przykład CSV otwarty.")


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
        return render(request, "questions/import.html", error="Wklej CSV albo wybierz plik.")
    try:
        report = import_questions_csv(db, text)
    except ValueError as exc:
        return render(request, "questions/import.html", error=friendly_error(exc))
    return render(request, "questions/import.html", report=report)
