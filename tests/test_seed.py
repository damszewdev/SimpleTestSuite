"""Tests for the deterministic demo dataset."""

from __future__ import annotations

import re
from datetime import date

import pytest
from sqlalchemy import func, select

from simpletestsuite.core.db import Database
from simpletestsuite.core.models import Answer, Copy, Exam, ExamQuestion, Question, Session, Student
from simpletestsuite.core.seed import create_demo


@pytest.fixture()
def db():
    database = Database(":memory:")
    database.create_all()
    try:
        yield database
    finally:
        database.dispose()


def _count(db, model) -> int:
    with db.session() as db_sess:
        return db_sess.scalar(select(func.count()).select_from(model)) or 0


def test_create_demo_returns_expected_counts(db):
    result = create_demo(db)

    assert result["questions"] == 20
    assert result["students"] == 8
    assert result["copies"] == 8
    assert result["filled_copies"] == 4
    assert isinstance(result["filled_session_id"], int)
    assert isinstance(result["exam_id"], int)
    assert isinstance(result["session_id"], int)

    assert _count(db, Question) == 20
    assert _count(db, Student) == 8
    assert _count(db, Exam) == 1
    assert _count(db, Session) == 2
    assert _count(db, Copy) == 8


def test_create_demo_is_idempotent(db):
    first = create_demo(db)
    second = create_demo(db)

    assert second == first
    assert _count(db, Question) == 20
    assert _count(db, Student) == 8
    assert _count(db, Exam) == 1
    assert _count(db, Session) == 2
    assert _count(db, Copy) == 8


def test_force_reseed_does_not_duplicate(db):
    create_demo(db)
    result = create_demo(db, force=True)

    assert result["questions"] == 20
    assert result["students"] == 8
    assert result["copies"] == 8
    assert result["filled_copies"] == 4
    assert isinstance(result["filled_session_id"], int)
    assert _count(db, Question) == 20
    assert _count(db, Student) == 8
    assert _count(db, Exam) == 1
    assert _count(db, Session) == 2
    assert _count(db, Copy) == 8


def test_questions_have_one_correct_answer_and_valid_fields(db):
    create_demo(db)

    with db.session() as db_sess:
        questions = list(db_sess.scalars(select(Question).order_by(Question.id)))
        assert len({question.category for question in questions}) == 4
        assert {question.category for question in questions} == {
            "matematyka",
            "fizyka",
            "biologia",
            "historia",
        }

        inline_math = 0
        styled_markup = 0
        for question in questions:
            assert len(question.answers) == 4
            assert len([answer for answer in question.answers if answer.is_correct]) == 1
            assert 1.0 <= question.points <= 3.0
            assert 1 <= question.difficulty <= 5
            assert 1 <= len(question.tags) <= 3
            assert question.explanation

            if re.search(r"\$[^$]+\$", question.text):
                inline_math += 1
            if re.search(r"\*[^*]+\*|_[^_]+_", question.text):
                styled_markup += 1

        assert inline_math >= 4
        assert styled_markup >= 2
        assert _count(db, Answer) == 80


def test_exam_session_and_copies_are_wired_up(db):
    result = create_demo(db)

    with db.session() as db_sess:
        exam = db_sess.get(Exam, result["exam_id"])
        assert exam is not None
        assert exam.title == "Przykładowy test"
        assert exam.shuffle_questions is True
        assert exam.shuffle_answers is True
        assert exam.variants == 2

        links = list(db_sess.scalars(select(ExamQuestion).order_by(ExamQuestion.position)))
        assert len(links) == 20
        assert [link.position for link in links] == list(range(20))
        assert all(link.question_id is not None for link in links)

        session = db_sess.get(Session, result["session_id"])
        assert session is not None
        assert session.name == "Przykład: pusty sprawdzian"
        assert session.group_name == "1A"
        assert session.session_date == date.today()
        assert session.exam_id == exam.id

        copies = list(
            db_sess.scalars(
                select(Copy)
                .where(Copy.session_id == session.id)
                .order_by(Copy.code)
            )
        )
        assert len(copies) == 4
        assert [copy.code for copy in copies] == [
            "DEMO-0001",
            "DEMO-0002",
            "DEMO-0003",
            "DEMO-0004",
        ]
        assert [copy.seed for copy in copies] == [1000, 1001, 1002, 1003]
        assert len({copy.code for copy in copies}) == len(copies)
        assert all(copy.session_id == session.id for copy in copies)
        assert all(copy.variant in (0, 1) for copy in copies)
        assert all(copy.student.group_name == "1A" for copy in copies)
        assert {copy.student.external_id for copy in copies} == {
            "S001",
            "S002",
            "S003",
            "S004",
        }

        students = list(db_sess.scalars(select(Student).order_by(Student.external_id)))
        assert [student.external_id for student in students] == [
            f"S{index:03d}" for index in range(1, 9)
        ]
        assert {student.group_name for student in students} == {"1A", "1B"}
        assert all(student.first_name and student.last_name for student in students)


def test_filled_demo_session_has_results_and_manual_copy(db):
    result = create_demo(db)
    with db.session() as db_sess:
        session = db_sess.get(Session, result["filled_session_id"])
        assert session is not None
        assert session.name == "Przykład: wypełniony sprawdzian"
        assert session.status == "graded"
        assert len(session.copies) == 4
        assert all(copy.status == "graded" for copy in session.copies)
        assert all(copy.result is not None for copy in session.copies)
        assert any(copy.result.manual for copy in session.copies)
        assert all(copy.key_data for copy in session.copies)
        assert session.copies[0].result.score == session.copies[0].result.max_score
        assert session.copies[2].result.score == 0
