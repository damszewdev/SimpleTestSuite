"""Review and manually correct a scanned copy."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import Copy, Result, Scan, utcnow
from .grading import apply_grade


def latest_scan(session: Session, copy_id: int) -> Scan | None:
    return session.scalar(
        select(Scan)
        .where(Scan.copy_id == copy_id, Scan.image_path.is_not(None))
        .order_by(Scan.id.desc())
        .limit(1)
    )


def review_questions(
    session: Session, exam_session, key_data: dict[str, Any]
) -> list[dict[str, Any]]:
    """Enrich stored keys with question text for older builds.

    Keys generated before text/options were stored still have question_id and
    original_positions, so the review page can stay useful without rebuilding.
    """

    questions = [dict(item) for item in (key_data.get("questions") or [])]
    by_id = {
        link.question_id: link.question for link in exam_session.exam.questions
    }
    for question in questions:
        source = by_id.get(question.get("question_id"))
        if source is None:
            continue
        question.setdefault("text", source.text)
        if not question.get("options"):
            # Old keys did not store option text.  Do not reconstruct it from
            # live Answer rows: editing or reordering the question after the
            # build would silently mislabel the stored correct indices.
            question["options"] = []
            question["legacy"] = True
        if not question.get("option_count"):
            question["option_count"] = len(question.get("original_positions") or [])
        question.setdefault("kind", source.kind)
    return questions


def parse_answers_form(form, key_data: dict[str, Any]) -> dict[str, list[int]]:
    """Convert ``q_<number>`` checkbox fields into normalized answers.

    Every question in the key gets an entry, including an empty list, so a
    manual save cannot leave stale marks behind.
    """

    questions = list(key_data.get("questions") or [])
    if not questions:
        raise ValueError("this copy has no answer key; build the PDF first")
    answers: dict[str, list[int]] = {}
    for question in questions:
        number = str(question["number"])
        option_count = int(
            question.get("option_count")
            or len(question.get("original_positions") or [])
            or 0
        )
        if option_count <= 0:
            raise ValueError(
                f"question {number}: no option count in the key; rebuild the PDF"
            )
        raw_values = form.getlist(f"q_{number}")
        try:
            selected = sorted({int(value) for value in raw_values})
        except (TypeError, ValueError) as exc:
            raise ValueError(f"question {number}: invalid option value") from exc
        if any(value < 0 or value >= option_count for value in selected):
            raise ValueError(
                f"question {number}: option outside 0..{option_count - 1}"
            )
        answers[number] = selected
    return answers


def save_manual_answers(
    session: Session,
    copy: Copy,
    answers: dict[str, list[int]],
    negative_points: float = 0.0,
) -> Result:
    """Grade a copy from a human correction and record an audit entry."""

    previous_audit = (
        list((copy.result.details or {}).get("audit") or [])
        if copy.result is not None
        else []
    )
    result = apply_grade(copy, answers, negative_points, manual=True)
    details = dict(result.details or {})
    details["audit"] = previous_audit + [
        {
            "at": utcnow().isoformat(),
            "source": "manual",
            "answers": result.answers,
        }
    ]
    result.details = details
    copy.status = "graded"
    session.flush()
    return result


def scan_image_path(scan: Scan | None, image_root: Path | None = None) -> Path | None:
    if scan is None or not scan.image_path:
        return None
    stored = Path(scan.image_path)
    if stored.is_absolute():
        return stored if stored.exists() else None
    if image_root is None:
        return None
    candidate = Path(image_root) / stored.name
    return candidate if candidate.exists() else None
