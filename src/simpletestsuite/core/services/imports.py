"""CSV import/export for the question bank and the student roster."""

from __future__ import annotations

import csv
import io
from dataclasses import dataclass, field

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import Question, Student
from .questions import create_question, update_question
from .students import create_student, update_student

QUESTION_HEADER = [
    "external_id",
    "text",
    "kind",
    "category",
    "tags",
    "difficulty",
    "points",
    "explanation",
    "option_a",
    "option_b",
    "option_c",
    "option_d",
    "option_e",
    "option_f",
    "correct",
]

STUDENT_HEADER = ["external_id", "first_name", "last_name", "email", "group"]

_OPTION_COLUMNS = QUESTION_HEADER[8:14]
_LETTERS = "ABCDEF"


@dataclass
class ImportReport:
    created: int = 0
    updated: int = 0
    skipped: int = 0
    errors: list[str] = field(default_factory=list)


def _reader(text: str, header: list[str]) -> csv.DictReader:
    reader = csv.DictReader(io.StringIO(text.lstrip("\ufeff")))
    missing = [name for name in header if name not in (reader.fieldnames or [])]
    if missing:
        raise ValueError("missing columns: " + ", ".join(missing))
    return reader


def _cell(row: dict, name: str) -> str:
    return (row.get(name) or "").strip()


def _integer(cell: str, name: str, default: int) -> int:
    if not cell:
        return default
    try:
        return int(cell)
    except ValueError:
        raise ValueError(f"invalid {name}: {cell!r}") from None


def _number(cell: str, name: str, default: float) -> float:
    if not cell:
        return default
    try:
        return float(cell)
    except ValueError:
        raise ValueError(f"invalid {name}: {cell!r}") from None


def _find_question(session: Session, external_id: str) -> Question | None:
    return session.scalar(select(Question).where(Question.external_id == external_id))


def _find_student(session: Session, external_id: str) -> Student | None:
    return session.scalar(select(Student).where(Student.external_id == external_id))


def _parse_question_row(row: dict) -> dict:
    answers = [
        {"text": value, "is_correct": False}
        for value in (_cell(row, column) for column in _OPTION_COLUMNS)
        if value
    ]
    for letter in (part.strip().upper() for part in _cell(row, "correct").split(",")):
        if not letter:
            continue
        if letter not in _LETTERS:
            raise ValueError(f"invalid correct letter {letter!r}")
        position = _LETTERS.index(letter)
        if position >= len(answers):
            raise ValueError(f"correct letter {letter} has no matching option")
        answers[position]["is_correct"] = True

    return {
        "external_id": _cell(row, "external_id") or None,
        "text": _cell(row, "text"),
        "kind": _cell(row, "kind") or "single",
        "category": _cell(row, "category") or None,
        "tags": [tag.strip() for tag in _cell(row, "tags").split(";") if tag.strip()],
        "difficulty": _integer(_cell(row, "difficulty"), "difficulty", 1),
        "points": _number(_cell(row, "points"), "points", 1.0),
        "explanation": _cell(row, "explanation") or None,
        "answers": answers,
    }


def import_questions_csv(session: Session, text: str) -> ImportReport:
    """Upsert questions by external_id. Rows are 1-based data lines (header is 1)."""
    report = ImportReport()
    try:
        reader = _reader(text, QUESTION_HEADER)
    except ValueError as exc:
        report.errors.append(f"row 1: {exc}")
        return report

    for row_number, row in enumerate(reader, start=2):
        try:
            data = _parse_question_row(row)
            external_id = data.pop("external_id")
            existing = _find_question(session, external_id) if external_id else None
            if existing is not None:
                update_question(session, existing.id, **data)
                report.updated += 1
            else:
                create_question(session, external_id=external_id, **data)
                report.created += 1
        except (ValueError, TypeError) as exc:
            report.errors.append(f"row {row_number}: {exc}")
            report.skipped += 1

    session.commit()
    return report


def export_questions_csv(session: Session) -> str:
    output = io.StringIO(newline="")
    writer = csv.writer(output, lineterminator="\n")
    writer.writerow(QUESTION_HEADER)
    for question in session.scalars(select(Question).order_by(Question.id)):
        answers = list(question.answers)
        row = [
            question.external_id or "",
            question.text,
            question.kind,
            question.category or "",
            ";".join(question.tags or []),
            question.difficulty,
            question.points,
            question.explanation or "",
        ]
        row.extend(answers[i].text if i < len(answers) else "" for i in range(len(_OPTION_COLUMNS)))
        row.append(
            ",".join(
                _LETTERS[i]
                for i, answer in enumerate(answers[: len(_LETTERS)])
                if answer.is_correct
            )
        )
        writer.writerow(row)
    return output.getvalue()


def import_students_csv(session: Session, text: str) -> ImportReport:
    """Upsert students by external_id. Rows are 1-based data lines (header is 1)."""
    report = ImportReport()
    try:
        reader = _reader(text, STUDENT_HEADER)
    except ValueError as exc:
        report.errors.append(f"row 1: {exc}")
        return report

    for row_number, row in enumerate(reader, start=2):
        try:
            external_id = _cell(row, "external_id") or None
            data = {
                "first_name": _cell(row, "first_name"),
                "last_name": _cell(row, "last_name"),
                "email": _cell(row, "email") or None,
                "group_name": _cell(row, "group") or None,
            }
            existing = _find_student(session, external_id) if external_id else None
            if existing is not None:
                update_student(session, existing.id, **data)
                report.updated += 1
            else:
                create_student(session, external_id=external_id, **data)
                report.created += 1
        except (ValueError, TypeError) as exc:
            report.errors.append(f"row {row_number}: {exc}")
            report.skipped += 1

    session.commit()
    return report


def export_students_csv(session: Session) -> str:
    output = io.StringIO(newline="")
    writer = csv.writer(output, lineterminator="\n")
    writer.writerow(STUDENT_HEADER)
    for student in session.scalars(select(Student).order_by(Student.id)):
        writer.writerow(
            [
                student.external_id or "",
                student.first_name,
                student.last_name,
                student.email or "",
                student.group_name or "",
            ]
        )
    return output.getvalue()


def export_results_csv(exam_session) -> str:
    """Render per-copy results for one session as CSV."""

    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(
        ["student", "external_id", "group", "code", "status", "score", "max_score", "manual"]
    )
    for copy in exam_session.copies:
        student = copy.student
        identity_scan = next(
            (
                scan
                for scan in sorted(copy.scans, key=lambda item: item.id or 0, reverse=True)
                if scan.student_id or scan.group_name
            ),
            None,
        )
        writer.writerow(
            [
                student.full_name if student else "",
                student.external_id if student else (identity_scan.student_id if identity_scan else ""),
                student.group_name if student else (identity_scan.group_name if identity_scan else ""),
                copy.code,
                copy.status,
                copy.result.score if copy.result else "",
                copy.result.max_score if copy.result else "",
                "yes" if copy.result and copy.result.manual else "",
            ]
        )
    return output.getvalue()
