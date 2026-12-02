"""Deterministic grading for multiple-choice copies.

Consumes the answer key produced by
:func:`simpletestsuite.typst.render.build_copy_specs` and a map of rendered
(0-based) option indices, then scores every question in the key exactly once.
Grading is a pure function of ``key`` and ``answers``: given the same inputs it
always produces the same report.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import datetime, timezone

from ..models import Copy, Result


@dataclass
class QuestionGrade:
    number: int
    question_id: int | None
    correct: bool
    selected: list[int]
    expected: list[int]
    points: float
    max_points: float
    status: str  # one of {"correct", "wrong", "blank", "invalid"}


@dataclass
class GradeReport:
    score: float
    max_score: float
    questions: list[QuestionGrade]

    def to_details(self) -> dict:
        """JSON-safe serialisation of the report."""
        return {
            "score": self.score,
            "max_score": self.max_score,
            "questions": [asdict(q) for q in self.questions],
        }


def _normalize_answers(answers: dict) -> dict[str, list[int]]:
    """Coerce mixed key/value types into ``{str(question_number): [int, ...]}``.

    Keys may be str or int; values may be an int or a list[int].  Selected
    indices are deduplicated and sorted so the report is deterministic.
    """
    normalized: dict[str, list[int]] = {}
    for raw_key, value in answers.items():
        try:
            number = int(raw_key)
        except (TypeError, ValueError):
            continue
        if isinstance(value, bool):
            selected = [int(value)]
        elif isinstance(value, int):
            selected = [int(value)]
        elif isinstance(value, (list, tuple)):
            selected = [int(v) for v in value]
        else:
            continue
        normalized[str(number)] = sorted(set(selected))
    return normalized


def grade_copy(
    key: dict,
    answers: dict,
    negative_points: float = 0.0,
) -> GradeReport:
    """Score a copy against an answer key without touching the database."""

    key_questions = list(key.get("questions") or [])

    if key_questions:
        max_score = sum(float(q.get("points", 0.0)) for q in key_questions)
    else:
        max_score = float(key.get("max_score", 0.0) or 0.0)

    normalized = _normalize_answers(answers)
    penalty = float(negative_points)

    grades: list[QuestionGrade] = []
    score = 0.0
    for q in key_questions:
        number = int(q["number"])
        max_points = float(q.get("points", 0.0))
        expected = [int(c) for c in q.get("correct", [])]
        option_count = int(q.get("option_count", 0))
        selected = list(normalized.get(str(number), []))

        if not selected:
            status = "blank"
            earned = 0.0
        elif any(index < 0 or index >= option_count for index in selected):
            status = "invalid"
            earned = 0.0
        elif set(selected) == set(expected):
            status = "correct"
            earned = max_points
        else:
            status = "wrong"
            # A wrong answer earns nothing and, with negative marking, deducts
            # a constant penalty.  The total is clamped at zero; individual
            # questions may be negative so the deduction is visible.
            earned = -penalty

        score += earned
        grades.append(
            QuestionGrade(
                number=number,
                question_id=q.get("question_id"),
                correct=status == "correct",
                selected=selected,
                expected=expected,
                points=earned,
                max_points=max_points,
                status=status,
            )
        )

    return GradeReport(
        score=max(0.0, score),
        max_score=max_score,
        questions=grades,
    )


def apply_grade(
    copy: Copy,
    answers: dict,
    negative_points: float = 0.0,
    manual: bool = False,
) -> Result:
    """Grade ``copy`` against ``copy.key_data`` and attach a :class:`Result`.

    Creates or updates ``copy.result`` in memory; does not commit.
    """
    report = grade_copy(copy.key_data or {}, answers, negative_points)

    if copy.result is None:
        copy.result = Result()
    result = copy.result
    result.answers = _normalize_answers(answers)
    result.score = report.score
    result.max_score = report.max_score
    result.details = report.to_details()
    result.graded_at = datetime.now(timezone.utc)
    result.manual = manual
    return result
