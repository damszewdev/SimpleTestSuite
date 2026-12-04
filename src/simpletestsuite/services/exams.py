"""Exam CRUD and question ordering."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from ..models import Exam, ExamQuestion, Question


def list_exams(session: Session) -> list[Exam]:
    return list(session.scalars(select(Exam).order_by(Exam.created_at.desc())))


def get_exam(session: Session, exam_id: int) -> Exam | None:
    return session.scalar(
        select(Exam)
        .where(Exam.id == exam_id)
        .options(
            selectinload(Exam.questions)
            .selectinload(ExamQuestion.question)
            .selectinload(Question.answers),
            selectinload(Exam.template),
        )
    )


def create_exam(
    session: Session,
    *,
    title: str,
    question_ids: list[int],
    template_id: int | None = None,
    description: str | None = None,
    shuffle_questions: bool = True,
    shuffle_answers: bool = True,
    variants: int = 1,
    negative_points: float = 0.0,
    force_unit_points: bool = False,
    variant_mode: str = "student",
    group_variants: dict[str, int] | None = None,
    separate_answer_sheet: bool = False,
    is_retake: bool = False,
) -> Exam:
    if not title.strip():
        raise ValueError("exam title is required")
    if not question_ids:
        raise ValueError("an exam needs at least one question")
    if variants < 1:
        raise ValueError("variants must be at least 1")
    exam = Exam(
        title=title.strip(),
        description=description,
        template_id=template_id,
        shuffle_questions=shuffle_questions,
        shuffle_answers=shuffle_answers,
        variants=variants,
        negative_points=negative_points,
        force_unit_points=force_unit_points,
        variant_mode=variant_mode,
        group_variants=group_variants or {},
        separate_answer_sheet=separate_answer_sheet,
        is_retake=is_retake,
    )
    session.add(exam)
    session.flush()
    set_questions(session, exam.id, question_ids)
    return exam


def set_questions(session: Session, exam_id: int, question_ids: list[int]) -> None:
    exam = session.get(Exam, exam_id)
    if exam is None:
        raise ValueError(f"exam {exam_id} not found")
    for link in list(exam.questions):
        session.delete(link)
    session.flush()
    seen: set[int] = set()
    position = 0
    links: list[ExamQuestion] = []
    for question_id in question_ids:
        if question_id in seen:
            continue
        question = session.get(Question, question_id)
        if question is None:
            raise ValueError(f"question {question_id} not found")
        seen.add(question_id)
        links.append(
            ExamQuestion(exam_id=exam.id, question_id=question_id, position=position)
        )
        position += 1
    if position == 0:
        raise ValueError("an exam needs at least one question")
    # Assign through the relationship, not just session.add: a caller that
    # already touched exam.questions can otherwise keep a cached empty
    # collection in the identity map and later think the exam has no questions.
    exam.questions = links
    session.flush()


def update_exam(session: Session, exam_id: int, **fields) -> Exam:
    exam = session.get(Exam, exam_id)
    if exam is None:
        raise ValueError(f"exam {exam_id} not found")
    question_ids = fields.pop("question_ids", None)
    if "title" in fields:
        title = (fields["title"] or "").strip()
        if not title:
            raise ValueError("exam title is required")
        exam.title = title
    for key in (
        "description",
        "template_id",
        "shuffle_questions",
        "shuffle_answers",
        "variants",
        "negative_points",
        "force_unit_points",
        "variant_mode",
        "group_variants",
        "separate_answer_sheet",
        "is_retake",
    ):
        if key in fields:
            setattr(exam, key, fields[key])
    if question_ids is not None:
        set_questions(session, exam_id, question_ids)
    session.flush()
    return exam


def delete_exam(session: Session, exam_id: int) -> bool:
    exam = session.get(Exam, exam_id)
    if exam is None:
        return False
    session.delete(exam)
    session.flush()
    return True
