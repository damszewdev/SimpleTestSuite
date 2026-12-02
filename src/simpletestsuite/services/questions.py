"""Question-bank CRUD and validation helpers."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import Answer, Question

_KINDS = ("single", "multiple")

_WRITABLE_FIELDS = frozenset(
    {
        "text",
        "answers",
        "external_id",
        "kind",
        "category",
        "tags",
        "difficulty",
        "points",
        "explanation",
        "image_path",
    }
)


def _optional_string(value):
    if isinstance(value, str):
        stripped = value.strip()
        return stripped or None
    return value


def _normalize_tags(tags) -> list[str]:
    if tags is None:
        return []
    if isinstance(tags, str):
        return [tags] if tags.strip() else []
    return [str(tag) for tag in tags]


def _as_int(value, name: str) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        raise ValueError(f"{name} must be an integer, got {value!r}") from None


def _as_float(value, name: str) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        raise ValueError(f"{name} must be a number, got {value!r}") from None


def _validate_answers(text, answers, kind) -> list[dict]:
    """Return normalized answer dicts with ``position`` assigned in order."""
    if not isinstance(text, str) or not text.strip():
        raise ValueError("question text must not be empty")
    if kind not in _KINDS:
        raise ValueError(f"kind must be 'single' or 'multiple', got {kind!r}")
    if not isinstance(answers, (list, tuple)) or len(answers) < 2:
        raise ValueError("question must have at least two answers")

    normalized = []
    correct_count = 0
    for index, answer in enumerate(answers):
        if not isinstance(answer, dict):
            raise ValueError(f"answer {index + 1} must be a dict with 'text' and 'is_correct'")
        if "text" not in answer:
            raise ValueError(f"answer {index + 1} is missing 'text'")
        answer_text = answer["text"]
        if not isinstance(answer_text, str) or not answer_text.strip():
            raise ValueError(f"answer {index + 1} text must not be empty")
        if "is_correct" not in answer:
            raise ValueError(f"answer {index + 1} is missing 'is_correct'")
        is_correct = bool(answer["is_correct"])
        correct_count += int(is_correct)
        normalized.append(
            {"text": answer_text, "is_correct": is_correct, "position": index}
        )

    if correct_count == 0:
        raise ValueError("question must have at least one correct answer")
    if kind == "single" and correct_count != 1:
        raise ValueError("single-choice question must have exactly one correct answer")
    return normalized


def _find_external(session: Session, external_id: str, exclude_id: int | None = None):
    stmt = select(Question).where(Question.external_id == external_id)
    if exclude_id is not None:
        stmt = stmt.where(Question.id != exclude_id)
    return session.scalar(stmt)


def list_questions(
    session: Session,
    query: str | None = None,
    category: str | None = None,
    tag: str | None = None,
    limit: int | None = None,
    offset: int = 0,
) -> list[Question]:
    """Return questions ordered by id, optionally filtered and paginated."""
    questions = list(session.scalars(select(Question).order_by(Question.id)))

    if query:
        needle = query.casefold()
        questions = [
            q
            for q in questions
            if needle in (q.text or "").casefold()
            or needle in (q.external_id or "").casefold()
        ]
    if category is not None:
        questions = [q for q in questions if q.category == category]
    if tag is not None:
        questions = [q for q in questions if tag in (q.tags or [])]

    if offset:
        questions = questions[offset:]
    if limit is not None:
        questions = questions[:limit]
    return questions


def get_question(session: Session, question_id: int) -> Question | None:
    return session.get(Question, question_id)


def create_question(
    session: Session,
    *,
    text: str,
    answers: list[dict],
    external_id: str | None = None,
    kind: str = "single",
    category: str | None = None,
    tags: list[str] | None = None,
    difficulty: int = 1,
    points: float = 1.0,
    explanation: str | None = None,
    image_path: str | None = None,
) -> Question:
    """Create a question and flush it. The caller owns the commit."""
    normalized = _validate_answers(text, answers, kind)
    external_id = _optional_string(external_id)
    category = _optional_string(category)
    explanation = _optional_string(explanation)
    image_path = _optional_string(image_path)
    difficulty = _as_int(difficulty, "difficulty")
    points = _as_float(points, "points")

    if external_id is not None and _find_external(session, external_id) is not None:
        raise ValueError(f"question with external_id {external_id!r} already exists")

    question = Question(
        external_id=external_id,
        text=text,
        kind=kind,
        category=category,
        tags=_normalize_tags(tags),
        difficulty=difficulty,
        points=points,
        explanation=explanation,
        image_path=image_path,
    )
    question.answers = [
        Answer(text=a["text"], is_correct=a["is_correct"], position=a["position"])
        for a in normalized
    ]
    session.add(question)
    session.flush()
    return question


def update_question(session: Session, question_id: int, **fields) -> Question:
    """Update supplied fields of a question and flush it."""
    question = get_question(session, question_id)
    if question is None:
        raise ValueError(f"question {question_id} does not exist")

    unknown = set(fields) - _WRITABLE_FIELDS
    if unknown:
        raise ValueError(f"unknown question field(s): {', '.join(sorted(unknown))}")

    new_text = fields.get("text", question.text)
    new_kind = fields.get("kind", question.kind)
    if "answers" in fields:
        new_answers = fields["answers"]
    else:
        new_answers = [
            {"text": a.text, "is_correct": a.is_correct} for a in question.answers
        ]
    normalized = _validate_answers(new_text, new_answers, new_kind)

    new_external_id = (
        _optional_string(fields["external_id"])
        if "external_id" in fields
        else question.external_id
    )
    if new_external_id is not None:
        existing = _find_external(session, new_external_id, exclude_id=question_id)
        if existing is not None:
            raise ValueError(f"question with external_id {new_external_id!r} already exists")

    for name, value in fields.items():
        if name == "answers":
            continue
        if name in {"external_id", "category", "explanation", "image_path"}:
            value = _optional_string(value)
        elif name == "tags":
            value = _normalize_tags(value)
        elif name == "difficulty":
            value = _as_int(value, "difficulty")
        elif name == "points":
            value = _as_float(value, "points")
        setattr(question, name, value)

    current = list(question.answers)
    for index, answer_data in enumerate(normalized):
        if index < len(current):
            answer = current[index]
        else:
            answer = Answer()
            question.answers.append(answer)
        answer.text = answer_data["text"]
        answer.is_correct = answer_data["is_correct"]
        answer.position = answer_data["position"]
    for extra in current[len(normalized) :]:
        question.answers.remove(extra)

    session.flush()
    return question


def delete_question(session: Session, question_id: int) -> bool:
    """Delete a question; return False when it does not exist."""
    question = get_question(session, question_id)
    if question is None:
        return False
    session.delete(question)
    session.flush()
    return True


def question_to_dict(question: Question) -> dict:
    return {
        "id": question.id,
        "external_id": question.external_id,
        "text": question.text,
        "kind": question.kind,
        "category": question.category,
        "tags": list(question.tags or []),
        "difficulty": question.difficulty,
        "points": question.points,
        "explanation": question.explanation,
        "image_path": question.image_path,
        "answers": [
            {
                "text": answer.text,
                "is_correct": answer.is_correct,
                "position": answer.position,
            }
            for answer in question.answers
        ],
    }
