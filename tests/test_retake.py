"""Tests for creating a retake of a session (duplicate_session)."""

from __future__ import annotations

import pytest

from simpletestsuite.core.models import Session
from simpletestsuite.core.seed import create_demo
from simpletestsuite.core.services.exams import create_exam
from simpletestsuite.core.services.questions import create_question
from simpletestsuite.core.services.retake import duplicate_session
from simpletestsuite.core.services.sessions import create_session, get_session


def answers(*correct):
    return [
        {"text": f"Option {index + 1}", "is_correct": flag}
        for index, flag in enumerate(correct)
    ]


def test_duplicate_demo_session_returns_new_session(db, db_session):
    demo = create_demo(db)
    source = get_session(db_session, demo["session_id"])
    assert source is not None

    retake = duplicate_session(db_session, demo["session_id"])

    assert retake is not source
    assert retake.id != source.id
    assert retake.exam_id == source.exam_id
    assert retake.group_name == source.group_name
    assert retake.name == f"{source.name} (retake)"
    assert retake.name.endswith("(retake)")


def test_duplicate_demo_session_copies_students_and_status(db, db_session):
    demo = create_demo(db)
    source = get_session(db_session, demo["session_id"])
    source_student_ids = sorted(
        copy.student_id for copy in source.copies if copy.student_id
    )

    retake = duplicate_session(db_session, demo["session_id"])

    assert retake.status == "ready"
    assert len(retake.copies) == len(source.copies)
    assert sorted(
        copy.student_id for copy in retake.copies if copy.student_id
    ) == source_student_ids
    assert all(copy.status == "ready" for copy in retake.copies)

    all_codes = {copy.code for copy in source.copies} | {
        copy.code for copy in retake.copies
    }
    assert len(all_codes) == len(source.copies) + len(retake.copies)

    # source session is unchanged
    assert source.name == "Przykład: pusty sprawdzian"
    assert source.status == "draft"
    assert len(source.copies) == 4


def test_duplicate_uses_explicit_name(db, db_session):
    demo = create_demo(db)
    retake = duplicate_session(db_session, demo["session_id"], name="Retake: Demo")
    assert retake.name == "Retake: Demo"


def test_duplicate_missing_id_raises(db_session):
    with pytest.raises(ValueError, match="not found"):
        duplicate_session(db_session, 123456)


def test_duplicate_anonymous_session_preserves_copy_count(db_session):
    questions = []
    for index in range(2):
        question = create_question(
            db_session,
            text=f"Anonymous question {index + 1}?",
            answers=answers(True, False, False, False),
            external_id=f"anon-{index + 1}",
        )
        questions.append(question)
    db_session.flush()

    exam = create_exam(
        db_session,
        title="Anonymous exam",
        question_ids=[question.id for question in questions],
        variants=1,
    )

    source = create_session(
        db_session,
        exam_id=exam.id,
        name="Anonymous session",
        group_name=None,
        student_ids=[],
        anonymous_count=3,
    )
    assert source.status == "ready"
    assert len(source.copies) == 3
    assert all(copy.student_id is None for copy in source.copies)

    retake = duplicate_session(db_session, source.id)

    assert retake.status == "ready"
    assert len(retake.copies) == len(source.copies) == 3
    assert all(copy.student_id is None for copy in retake.copies)

    all_codes = {copy.code for copy in source.copies} | {
        copy.code for copy in retake.copies
    }
    assert len(all_codes) == 6
