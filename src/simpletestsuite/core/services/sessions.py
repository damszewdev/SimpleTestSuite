"""Session lifecycle: create copies, build PDFs, grade results."""

from __future__ import annotations

import hashlib
from datetime import date
from pathlib import Path

from sqlalchemy import or_, select
from sqlalchemy.orm import Session, selectinload

from ..models import (
    Copy,
    Exam,
    ExamQuestion,
    Question,
    Result,
    Session as ExamSession,
    Student,
    utcnow,
)
from ..typst.layout import Layout, answer_sheet_geometry
from ..typst.render import render_exam, render_question_cards
from .exams import get_exam
from .templates import layout_for_template


def list_sessions(session: Session) -> list[ExamSession]:
    return list(
        session.scalars(select(ExamSession).order_by(ExamSession.created_at.desc()))
    )


def get_session(session: Session, session_id: int) -> ExamSession | None:
    return session.scalar(
        select(ExamSession)
        .where(ExamSession.id == session_id)
        .options(
            selectinload(ExamSession.exam)
            .selectinload(Exam.questions)
            .selectinload(ExamQuestion.question)
            .selectinload(Question.answers),
            selectinload(ExamSession.exam).selectinload(Exam.template),
            selectinload(ExamSession.template),
            selectinload(ExamSession.copies).selectinload(Copy.student),
            selectinload(ExamSession.copies).selectinload(Copy.result),
            selectinload(ExamSession.scans),
        )
    )


def _seed(session_id: int, student_id: int | None, index: int) -> int:
    raw = f"{session_id}:{student_id}:{index}".encode()
    return int(hashlib.sha256(raw).hexdigest()[:8], 16)


def create_session(
    session: Session,
    *,
    exam_id: int,
    name: str,
    group_name: str | None = None,
    session_date: date | None = None,
    student_ids: list[int] | None = None,
    anonymous_count: int | None = None,
    notes: str | None = None,
    template_id: int | None = None,
) -> ExamSession:
    exam = get_exam(session, exam_id)
    if exam is None:
        raise ValueError(f"exam {exam_id} not found")
    if not name.strip():
        raise ValueError("session name is required")
    if not exam.questions:
        raise ValueError("exam has no questions")

    if anonymous_count is not None and anonymous_count > 0:
        students = []
    elif student_ids is None:
        query = select(Student).where(Student.active.is_(True))
        if group_name:
            query = query.where(
                or_(
                    Student.group_name == group_name,
                    Student.group_name.like(f"{group_name} / %"),
                )
            )
        students = list(session.scalars(query.order_by(Student.last_name, Student.first_name)))
    else:
        students = [session.get(Student, sid) for sid in student_ids]
        students = [s for s in students if s is not None]

    if exam.variant_mode == "group":
        if group_name:
            groups = [group_name]
        else:
            groups = sorted(
                {
                    (student.group_name or "wszyscy")
                    for student in students
                }
                or {"wszyscy"}
            )
        mapping = dict(exam.group_variants or {})
        for position, group in enumerate(groups):
            mapping.setdefault(group, position % max(1, exam.variants))
        exam.group_variants = mapping

    exam_session = ExamSession(
        exam_id=exam.id,
        name=name.strip(),
        group_name=group_name,
        session_date=session_date or date.today(),
        notes=notes,
        template_id=template_id,
        status="draft",
    )
    session.add(exam_session)
    session.flush()

    if not students:
        # Anonymous copies: useful for a quick print-and-scan run.
        count = max(1, anonymous_count if anonymous_count is not None else exam.variants)
        for index in range(count):
            code = f"STS-{exam_session.id:04d}-{index + 1:04d}"
            variant = index % max(1, exam.variants)
            session.add(
                Copy(
                    session_id=exam_session.id,
                    student_id=None,
                    variant=variant,
                    seed=_seed(exam_session.id, None, variant if exam.variant_mode == "group" else index),
                    code=code,
                )
            )
    else:
        for index, student in enumerate(students):
            code = f"STS-{exam_session.id:04d}-{index + 1:04d}"
            if exam.variant_mode == "group":
                key = group_name or student.group_name or "wszyscy"
                variant = int((exam.group_variants or {}).get(key, 0)) % max(1, exam.variants)
                seed = _seed(exam_session.id, None, variant)
            else:
                variant = index % max(1, exam.variants)
                seed = _seed(exam_session.id, student.id, index)
            session.add(
                Copy(
                    session_id=exam_session.id,
                    student_id=student.id,
                    variant=variant,
                    seed=seed,
                    code=code,
                )
            )
    exam_session.status = "ready"
    session.flush()
    return exam_session


def session_questions_pdf(output_dir: str | Path, session_id: int) -> Path:
    return Path(output_dir) / f"session-{session_id}-questions.pdf"


def session_answers_pdf(output_dir: str | Path, session_id: int) -> Path:
    return Path(output_dir) / f"session-{session_id}-answer-sheets.pdf"


def _copy_page_counts(pdf_path: Path, codes: list[str]) -> list[int] | None:
    import pypdfium2 as pdfium

    document = pdfium.PdfDocument(str(pdf_path))
    starts: dict[str, int] = {}
    try:
        for index in range(len(document)):
            text = document[index].get_textpage().get_text_range()
            for code in codes:
                if code not in starts and f"STSCOPY{code}END" in text:
                    starts[code] = index
    finally:
        document.close()
    if len(starts) != len(codes):
        return None
    ordered = sorted(starts.items(), key=lambda item: item[1])
    if [code for code, _index in ordered] != list(codes):
        return None
    document = pdfium.PdfDocument(str(pdf_path))
    try:
        total_pages = len(document)
    finally:
        document.close()
    counts: list[int] = []
    for index, (_code, start) in enumerate(ordered):
        end = ordered[index + 1][1] if index + 1 < len(ordered) else total_pages
        counts.append(end - start)
    if any(count <= 0 for count in counts):
        return None
    return counts


def _render_question_sheets(
    exam,
    session,
    copies,
    layout: Layout,
    output_dir: Path,
    *,
    template_override: str | None,
    instructor: str | None,
    image_root: Path | None,
) -> Path:
    final_path = session_questions_pdf(output_dir, session.id)
    common = dict(
        layout=layout,
        output_dir=output_dir,
        typst_override=template_override,
        include_answer_sheet=False,
        instructor=instructor,
        image_root=image_root,
    )
    if template_override:
        render_exam(
            exam,
            session,
            copies,
            pdf_name=final_path.name,
            **common,
        )
        return final_path
    probe_path = output_dir / f"session-{session.id}-questions.probe.pdf"
    render_exam(
        exam,
        session,
        copies,
        pdf_name=probe_path.name,
        copy_markers=True,
        **common,
    )
    codes = [copy.code for copy in copies]
    try:
        counts = _copy_page_counts(probe_path, codes)
        blank_after = (
            tuple(index for index, count in enumerate(counts) if count % 2 == 1)
            if counts is not None
            else ()
        )
        render_exam(
            exam,
            session,
            copies,
            pdf_name=final_path.name,
            blank_after_copies=blank_after,
            **common,
        )
    finally:
        probe_path.unlink(missing_ok=True)
    return final_path


def render_session(
    session: Session,
    session_id: int,
    output_dir: str | Path,
    *,
    instructor: str | None = None,
    image_root: Path | None = None,
) -> Path:
    exam_session = get_session(session, session_id)
    if exam_session is None:
        raise ValueError(f"session {session_id} not found")
    if not exam_session.copies:
        raise ValueError("session has no copies")
    template = exam_session.template or exam_session.exam.template
    layout = layout_for_template(template)
    template_override = template.typst_override if template else None
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    copies = list(exam_session.copies)
    answers_pdf = session_answers_pdf(output_dir, exam_session.id)
    result = render_exam(
        exam_session.exam,
        exam_session,
        copies,
        layout,
        output_dir,
        typst_override=template_override,
        instructor=instructor,
        image_root=image_root,
        pdf_name=answers_pdf.name,
        answer_sheets_only=True,
    )
    if exam_session.exam.separate_answer_sheet:
        questions_pdf = render_question_cards(
            exam_session.exam,
            exam_session,
            layout,
            output_dir,
            image_root=image_root,
            pdf_name=session_questions_pdf(output_dir, exam_session.id).name,
        )
    else:
        questions_pdf = _render_question_sheets(
            exam_session.exam,
            exam_session,
            copies,
            layout,
            output_dir,
            template_override=template_override,
            instructor=instructor,
            image_root=image_root,
        )
    for copy in exam_session.copies:
        copy.key_data = result.keys.get(copy.code, {})
        copy.pdf_path = str(questions_pdf)
        if copy.status not in {"graded", "scanned"}:
            copy.status = "printed"
    if any(copy.status == "graded" for copy in exam_session.copies):
        exam_session.status = "graded"
    elif any(copy.status == "scanned" for copy in exam_session.copies):
        exam_session.status = "scanned"
    else:
        exam_session.status = "printed"
    session.commit()
    return questions_pdf


def session_geometry(exam_session: ExamSession) -> tuple[object, dict]:
    layout = layout_for_template(exam_session.template or exam_session.exam.template)
    question_count = len(exam_session.exam.questions)
    max_options = max(
        (len(link.question.answers) for link in exam_session.exam.questions), default=0
    )
    return layout, answer_sheet_geometry(layout, question_count, max_options)


def grade_session(session: Session, session_id: int) -> int:
    from .grading import apply_grade

    exam_session = get_session(session, session_id)
    if exam_session is None:
        raise ValueError(f"session {session_id} not found")
    exam = exam_session.exam
    graded = 0
    for copy in exam_session.copies:
        if not copy.key_data:
            continue
        result = copy.result
        if result is None:
            result = Result(
                copy_id=copy.id,
                answers={},
                max_score=copy.key_data.get("max_score", 0.0),
            )
            session.add(result)
            copy.result = result
        if not result.answers:
            continue
        was_manual = bool(result.manual)
        audit = list((result.details or {}).get("audit") or [])
        apply_grade(
            copy,
            result.answers,
            negative_points=exam.negative_points,
            manual=was_manual,
        )
        if was_manual:
            details = dict(result.details or {})
            details["audit"] = audit + [
                {
                    "at": utcnow().isoformat(),
                    "source": "regrade",
                    "answers": result.answers,
                }
            ]
            result.details = details
        copy.status = "graded"
        graded += 1
    if exam_session.copies and graded == len(exam_session.copies):
        exam_session.status = "graded"
    elif graded:
        exam_session.status = "scanned"
    session.commit()
    return graded


def delete_session(session: Session, session_id: int) -> bool:
    exam_session = session.get(ExamSession, session_id)
    if exam_session is None:
        return False
    session.delete(exam_session)
    session.flush()
    return True
