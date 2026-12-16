"""Tests for simpletestsuite.core.services.review."""

from __future__ import annotations

from datetime import datetime

import pytest

from simpletestsuite.core.models import Copy, Exam, Scan, Session as ExamSession
from simpletestsuite.core.services.review import (
    latest_scan,
    parse_answers_form,
    save_manual_answers,
)

KEY_DATA = {
    "questions": [
        {"number": 1, "question_id": 101, "points": 2.0, "correct": [0], "option_count": 4},
        {"number": 2, "question_id": 102, "points": 1.0, "correct": [1], "option_count": 4},
    ],
    "max_score": 3.0,
}


class FakeForm:
    def __init__(self, values=None):
        self._values = values or {}

    def getlist(self, name):
        return list(self._values.get(name, []))


def _make_copy(db_session, code="C1"):
    exam = Exam(title=f"Exam {code}")
    db_session.add(exam)
    db_session.flush()
    exam_session = ExamSession(exam_id=exam.id, name=f"Session {code}")
    db_session.add(exam_session)
    db_session.flush()
    copy = Copy(session_id=exam_session.id, code=code, key_data=KEY_DATA)
    db_session.add(copy)
    db_session.flush()
    return copy, exam_session


def _add_scan(db_session, exam_session, copy, image_path, filename="scan.png"):
    scan = Scan(
        session_id=exam_session.id,
        copy_id=copy.id if copy else None,
        filename=filename,
        image_path=image_path,
    )
    db_session.add(scan)
    db_session.flush()
    return scan


def test_parse_answers_form_valid():
    form = FakeForm({"q_1": ["0"], "q_2": ["1", "2"]})
    assert parse_answers_form(form, KEY_DATA) == {"1": [0], "2": [1, 2]}


def test_parse_answers_form_missing_fields_become_empty():
    assert parse_answers_form(FakeForm({"q_1": ["0"]}), KEY_DATA) == {"1": [0], "2": []}
    assert parse_answers_form(FakeForm({}), KEY_DATA) == {"1": [], "2": []}


def test_parse_answers_form_invalid_option_index():
    with pytest.raises(ValueError, match="question 1"):
        parse_answers_form(FakeForm({"q_1": ["4"]}), KEY_DATA)
    with pytest.raises(ValueError, match="question 2"):
        parse_answers_form(FakeForm({"q_2": ["-1"]}), KEY_DATA)


def test_parse_answers_form_invalid_string():
    with pytest.raises(ValueError, match="question 1"):
        parse_answers_form(FakeForm({"q_1": ["two"]}), KEY_DATA)


def test_parse_answers_form_empty_key():
    with pytest.raises(ValueError, match="no answer key"):
        parse_answers_form(FakeForm({}), {})
    with pytest.raises(ValueError, match="no answer key"):
        parse_answers_form(FakeForm({}), {"questions": []})


def test_latest_scan_newest_with_image_wins(db_session):
    copy, exam_session = _make_copy(db_session, "C1")
    other, other_session = _make_copy(db_session, "C2")

    _add_scan(db_session, exam_session, copy, "/tmp/old.png", "old.png")
    newest = _add_scan(db_session, exam_session, copy, "/tmp/new.png", "new.png")
    _add_scan(db_session, exam_session, copy, None, "no-image.png")
    other_scan = _add_scan(db_session, other_session, other, "/tmp/other.png")

    assert latest_scan(db_session, copy.id) is newest
    assert latest_scan(db_session, other.id) is other_scan


def test_latest_scan_none_without_usable_scan(db_session):
    copy, exam_session = _make_copy(db_session)
    assert latest_scan(db_session, copy.id) is None

    _add_scan(db_session, exam_session, copy, None)
    assert latest_scan(db_session, copy.id) is None


def test_save_manual_answers_all_correct(db_session):
    copy, _ = _make_copy(db_session)

    result = save_manual_answers(db_session, copy, {"1": [0], "2": [1]})

    assert result is copy.result
    assert result.score == 3.0
    assert result.max_score == 3.0
    assert result.manual is True
    assert copy.status == "graded"
    assert len(result.details["audit"]) == 1
    entry = result.details["audit"][0]
    assert entry["source"] == "manual"
    assert entry["answers"] == {"1": [0], "2": [1]}
    assert datetime.fromisoformat(entry["at"]).tzinfo is not None


def test_save_manual_answers_updates_score(db_session):
    copy, _ = _make_copy(db_session)

    first = save_manual_answers(db_session, copy, {"1": [0], "2": [1]})
    second = save_manual_answers(db_session, copy, {"1": [], "2": [1]})

    assert second is first
    assert second.score == 1.0
    assert copy.status == "graded"


def test_save_manual_answers_keeps_audit_history(db_session):
    copy, _ = _make_copy(db_session)

    save_manual_answers(db_session, copy, {"1": [0], "2": [1]})
    second = save_manual_answers(db_session, copy, {"1": [], "2": [1]})

    assert len(second.details["audit"]) == 2


def test_save_manual_answers_wrong_question_scores_zero(db_session):
    copy, _ = _make_copy(db_session)

    result = save_manual_answers(db_session, copy, {"1": [1], "2": [1]})

    q1 = next(q for q in result.details["questions"] if q["number"] == 1)
    assert q1["status"] == "wrong"
    assert q1["points"] == 0.0
    assert result.score == 1.0


def test_save_manual_answers_wrong_question_with_penalty(db_session):
    copy, _ = _make_copy(db_session)

    result = save_manual_answers(
        db_session, copy, {"1": [1], "2": [1]}, negative_points=2.0
    )

    q1 = next(q for q in result.details["questions"] if q["number"] == 1)
    assert q1["status"] == "wrong"
    assert q1["points"] == -2.0
    assert result.score == 0.0
