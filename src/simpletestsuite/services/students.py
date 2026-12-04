"""Student-roster CRUD helpers."""

from __future__ import annotations

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from ..models import Student

_WRITABLE_FIELDS = frozenset(
    {"first_name", "last_name", "external_id", "email", "group_name", "active"}
)


def _optional_string(value):
    if isinstance(value, str):
        stripped = value.strip()
        return stripped or None
    return value


def _required_string(value, name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{name} must not be empty")
    return value.strip()


def _find_external(session: Session, external_id: str, exclude_id: int | None = None):
    stmt = select(Student).where(Student.external_id == external_id)
    if exclude_id is not None:
        stmt = stmt.where(Student.id != exclude_id)
    return session.scalar(stmt)


GROUP_SEPARATOR = " / "


def split_group(group_name: str | None) -> list[str]:
    return [part.strip() for part in (group_name or "").split(GROUP_SEPARATOR) if part.strip()]


def join_group(parts: list[str] | tuple[str, ...]) -> str | None:
    cleaned = [str(part).strip() for part in parts if str(part).strip()]
    return GROUP_SEPARATOR.join(cleaned) or None


def group_options(session: Session, active_only: bool = True) -> list[str]:
    """Every leaf group path plus its ancestors, for hierarchical selects."""

    stmt = select(Student.group_name).where(Student.group_name.is_not(None))
    if active_only:
        stmt = stmt.where(Student.active.is_(True))
    options: set[str] = set()
    for path in session.scalars(stmt):
        parts = split_group(path)
        for index in range(1, len(parts) + 1):
            options.add(GROUP_SEPARATOR.join(parts[:index]))
    return sorted(options, key=str.casefold)


def list_students(
    session: Session,
    query: str | None = None,
    group: str | None = None,
    active_only: bool = True,
) -> list[Student]:
    stmt = select(Student).order_by(
        Student.group_name, Student.last_name, Student.first_name
    )
    if active_only:
        stmt = stmt.where(Student.active.is_(True))
    if group:
        stmt = stmt.where(
            or_(
                Student.group_name == group,
                Student.group_name.like(f"{group}{GROUP_SEPARATOR}%"),
            )
        )
    if query:
        pattern = f"%{query}%"
        stmt = stmt.where(
            or_(
                Student.first_name.ilike(pattern),
                Student.last_name.ilike(pattern),
                Student.email.ilike(pattern),
                Student.external_id.ilike(pattern),
            )
        )
    return list(session.scalars(stmt))


def get_student(session: Session, student_id: int) -> Student | None:
    return session.get(Student, student_id)


def create_student(
    session: Session,
    *,
    first_name: str,
    last_name: str,
    external_id: str | None = None,
    email: str | None = None,
    group_name: str | None = None,
    active: bool = True,
) -> Student:
    """Create a student and flush it. The caller owns the commit."""
    first_name = _required_string(first_name, "first name")
    last_name = _required_string(last_name, "last name")
    external_id = _optional_string(external_id)
    email = _optional_string(email)
    group_name = _optional_string(group_name)

    if external_id is not None and _find_external(session, external_id) is not None:
        raise ValueError(f"student with external_id {external_id!r} already exists")

    student = Student(
        first_name=first_name,
        last_name=last_name,
        external_id=external_id,
        email=email,
        group_name=group_name,
        active=bool(active),
    )
    session.add(student)
    session.flush()
    return student


def update_student(session: Session, student_id: int, **fields) -> Student:
    """Update supplied fields of a student and flush it."""
    student = get_student(session, student_id)
    if student is None:
        raise ValueError(f"student {student_id} does not exist")

    unknown = set(fields) - _WRITABLE_FIELDS
    if unknown:
        raise ValueError(f"unknown student field(s): {', '.join(sorted(unknown))}")

    new_external_id = (
        _optional_string(fields["external_id"])
        if "external_id" in fields
        else student.external_id
    )
    if new_external_id is not None:
        existing = _find_external(session, new_external_id, exclude_id=student_id)
        if existing is not None:
            raise ValueError(f"student with external_id {new_external_id!r} already exists")

    for name, value in fields.items():
        if name in {"first_name", "last_name"}:
            value = _required_string(value, name.replace("_", " "))
        elif name in {"external_id", "email", "group_name"}:
            value = _optional_string(value)
        elif name == "active":
            value = bool(value)
        setattr(student, name, value)

    session.flush()
    return student


def delete_student(session: Session, student_id: int) -> bool:
    """Delete a student; return False when they do not exist."""
    student = get_student(session, student_id)
    if student is None:
        return False
    session.delete(student)
    session.flush()
    return True
