"""Group variants and separate anonymous question cards."""

from __future__ import annotations

from datetime import date

import pypdfium2 as pdfium
import pytest

from simpletestsuite.core.models import Answer, Exam, ExamQuestion, Question, Session, Student
from simpletestsuite.core.services.sessions import create_session, get_session, render_session
from simpletestsuite.core.typst.layout import default_layout


def _exam(session):
    questions = []
    for index in range(3):
        question = Question(text=f"Pytanie {index + 1}")
        for option in range(3):
            question.answers.append(
                Answer(text=f"Odpowiedź {option}", is_correct=option == index, position=option)
            )
        session.add(question)
        questions.append(question)
    session.flush()
    exam = Exam(title="Grupowy test", variants=2, variant_mode="group", separate_answer_sheet=True)
    session.add(exam)
    session.flush()
    for position, question in enumerate(questions):
        session.add(ExamQuestion(exam_id=exam.id, question_id=question.id, position=position))
    session.flush()
    return exam


def _students(session):
    result = []
    for first, group in (("A1", "1A"), ("A2", "1A"), ("B1", "1B"), ("B2", "1B")):
        student = Student(first_name=first, last_name="Test", group_name=group, external_id=f"ID-{first}")
        session.add(student)
        result.append(student)
    session.flush()
    return result


def test_group_variants_are_even_and_stable(db_session):
    exam = _exam(db_session)
    students = _students(db_session)
    exam_session = create_session(db_session, exam_id=exam.id, name="Grupy", student_ids=[s.id for s in students])
    copies = {copy.student.external_id: copy for copy in exam_session.copies}
    assert copies["ID-A1"].variant == copies["ID-A2"].variant
    assert copies["ID-B1"].variant == copies["ID-B2"].variant
    assert copies["ID-A1"].variant != copies["ID-B1"].variant
    assert copies["ID-A1"].seed == copies["ID-A2"].seed


def test_separate_question_cards_and_named_answer_sheets(db_session, tmp_path):
    exam = _exam(db_session)
    students = _students(db_session)
    exam_session = create_session(db_session, exam_id=exam.id, name="Grupy", student_ids=[s.id for s in students])
    answer_pdf = render_session(db_session, exam_session.id, tmp_path)
    cards = tmp_path / f"session-{exam_session.id}-question-cards.pdf"
    assert answer_pdf.exists() and cards.exists()
    assert len(pdfium.PdfDocument(str(answer_pdf))) == 4
    assert len(pdfium.PdfDocument(str(cards))) == 2
    with db_session:
        loaded = get_session(db_session, exam_session.id)
        assert all(copy.student.external_id for copy in loaded.copies)
