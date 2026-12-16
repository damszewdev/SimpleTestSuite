"""Tests for simpletestsuite.core.services.grading."""

from __future__ import annotations

import json

from simpletestsuite.core.models import Copy, Result
from simpletestsuite.core.services.grading import (
    GradeReport,
    QuestionGrade,
    apply_grade,
    grade_copy,
)

KEY = {
    "questions": [
        {"number": 1, "question_id": 101, "points": 2.0, "correct": [1], "option_count": 4},
        {"number": 2, "question_id": 102, "points": 3.0, "correct": [0, 2], "option_count": 4},
        {"number": 3, "question_id": 103, "points": 1.0, "correct": [2], "option_count": 3},
    ],
    "max_score": 6.0,
}


def test_exact_match_full_points():
    report = grade_copy(KEY, {"1": [1]})
    assert isinstance(report, GradeReport)
    assert report.score == 2.0
    assert report.max_score == 6.0

    q1, q2, q3 = report.questions
    assert q1 == QuestionGrade(
        number=1, question_id=101, correct=True, selected=[1], expected=[1],
        points=2.0, max_points=2.0, status="correct",
    )
    # unanswered questions are blank with 0 points
    assert q2.status == "blank" and q2.points == 0.0 and q2.selected == []
    assert q3.status == "blank" and q3.points == 0.0


def test_wrong_subtracts_negative_points():
    report = grade_copy(KEY, {"1": [0]}, negative_points=1.0)
    q1 = report.questions[0]
    assert q1.status == "wrong" and q1.points == -1.0
    assert report.score == 0.0  # total clamped at 0

    report = grade_copy(KEY, {"1": [0]}, negative_points=5.0)
    assert report.questions[0].points == -5.0
    assert report.score == 0.0  # total clamped at 0

    # correct answers still earn full points despite the penalty
    report = grade_copy(KEY, {"1": [1]}, negative_points=5.0)
    assert report.questions[0].points == 2.0
    assert report.score == 2.0


def test_blank_empty_selection():
    report = grade_copy(KEY, {"1": [], "2": []})
    assert report.questions[0].status == "blank"
    assert report.questions[0].points == 0.0
    assert report.questions[1].status == "blank"
    # question 3 was never answered at all
    assert report.questions[2].status == "blank"
    assert report.score == 0.0


def test_multiple_select_order_agnostic():
    report = grade_copy(KEY, {"2": [2, 0]})
    q2 = report.questions[1]
    assert q2.status == "correct" and q2.points == 3.0 and q2.selected == [0, 2]

    report = grade_copy(KEY, {"2": [0]})
    assert report.questions[1].status == "wrong"
    # default negative_points is 0, so a wrong answer earns nothing
    assert report.questions[1].points == 0.0

    report = grade_copy(KEY, {"2": [0]}, negative_points=3.0)
    assert report.questions[1].status == "wrong"
    assert report.questions[1].points == -3.0


def test_invalid_index_out_of_range():
    report = grade_copy(KEY, {"1": [4]})
    q1 = report.questions[0]
    assert q1.status == "invalid" and q1.points == 0.0

    report = grade_copy(KEY, {"3": [-1]})
    assert report.questions[2].status == "invalid"

    # invalid questions still count the other questions normally
    report = grade_copy(KEY, {"1": [4], "2": [0, 2]})
    assert report.score == 3.0


def test_negative_points_can_go_below_zero_before_total_clamp():
    report = grade_copy(KEY, {"3": [0]}, negative_points=2.0)
    assert report.questions[2].points == -2.0
    assert report.score == 0.0


def test_int_keys_and_int_values():
    report = grade_copy(KEY, {1: 1, 2: [0, 2]})
    assert report.score == 5.0
    assert report.questions[0].status == "correct"
    assert report.questions[1].status == "correct"


def test_extra_answer_keys_ignored():
    report = grade_copy(KEY, {"1": [1], "42": [0], "99": [1, 2]})
    assert report.score == 2.0
    assert len(report.questions) == 3


def test_max_score_falls_back_to_key():
    report = grade_copy({"questions": [], "max_score": 9.5}, {})
    assert report.max_score == 9.5
    assert report.score == 0.0
    assert report.questions == []


def test_to_details_is_json_safe():
    report = grade_copy(KEY, {"1": [1], "2": [0, 2]}, negative_points=1.0)
    details = report.to_details()
    assert details["score"] == 5.0
    assert details["max_score"] == 6.0
    assert len(details["questions"]) == 3
    assert details["questions"][0]["status"] == "correct"
    assert details["questions"][1]["selected"] == [0, 2]
    assert details["questions"][2]["status"] == "blank"
    json.dumps(details)  # must not raise


def test_apply_grade_creates_result():
    copy = Copy(code="C1", key_data=KEY)
    result = apply_grade(copy, {"1": [1], "2": [0, 2]}, negative_points=1.0)

    assert isinstance(result, Result)
    assert result is copy.result
    assert result.answers == {"1": [1], "2": [0, 2]}
    assert result.score == 5.0
    assert result.max_score == 6.0
    assert result.details == grade_copy(KEY, {"1": [1], "2": [0, 2]}, negative_points=1.0).to_details()
    assert result.manual is False
    assert result.graded_at is not None


def test_apply_grade_updates_existing_result_without_duplication():
    copy = Copy(code="C2", key_data=KEY)
    first = apply_grade(copy, {"1": [1]})
    assert first.score == 2.0
    first_graded_at = first.graded_at

    second = apply_grade(copy, {"3": [2]})
    assert second is first  # same object, updated in place
    assert second.answers == {"3": [2]}
    assert second.score == 1.0
    assert second.max_score == 6.0
    assert second.manual is False
    assert second.graded_at >= first_graded_at
