"""The portable answer key the Android scanner imports."""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy.orm import Session

from .. import app_settings
from ..app_settings import AppSettings
from ..models import Session as ExamSession
from .sessions import session_geometry
from .students import list_students

KEY_FORMAT = "simpletestsuite.mobile-key"
RESULTS_FORMAT = "simpletestsuite.mobile-results"
RESULTS_FORMAT = "simpletestsuite.mobile-results"


def session_key_id(exam_session: ExamSession) -> str:
    raw = (
        f"{exam_session.id}|{exam_session.name}|{exam_session.session_date}|"
        f"{exam_session.exam.title if exam_session.exam else ''}"
    )
    return "sts-" + hashlib.sha1(raw.encode("utf-8")).hexdigest()[:12]


def mobile_key_payload(
    db: Session,
    exam_session: ExamSession,
    builds_dir: Path | None = None,
    *,
    preferences: AppSettings | None = None,
) -> dict:
    """Build the key payload; raises ``ValueError`` when no copy has a key."""

    if preferences is None:
        preferences = (
            app_settings.load(Path(builds_dir).parent)
            if builds_dir is not None
            else AppSettings()
        )

    _layout, geometry = session_geometry(exam_session)
    # The printed PDF may use a template that has changed since the build.
    # Prefer the geometry stored next to that PDF.
    if builds_dir is not None:
        spec_path = builds_dir / f"session-{exam_session.id}" / "spec.json"
        if spec_path.exists():
            try:
                built = json.loads(spec_path.read_text())
                geometry = built.get("geometry") or geometry
            except (OSError, ValueError):
                pass
    copies = []
    for copy in exam_session.copies:
        if not copy.key_data:
            continue
        student = copy.student
        copies.append(
            {
                "code": copy.code,
                "student": student.full_name if student else None,
                "group": student.group_name if student else None,
                "external_id": student.external_id if student else None,
                "variant": copy.variant,
                "key": copy.key_data,
            }
        )
    if not copies:
        raise ValueError("najpierw zrób PDF, żeby powstały klucze arkuszy")

    roster = list_students(
        db,
        group=exam_session.group_name or None,
        active_only=True,
    )
    return {
        "format": KEY_FORMAT,
        "version": 1,
        "id": session_key_id(exam_session),
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "students": [
            {
                "external_id": student.external_id,
                "name": student.full_name,
                "group": student.group_name,
            }
            for student in roster
            if student.external_id
        ],
        "exam": {
            "title": exam_session.exam.title if exam_session.exam else None,
            "negative_points": (
                exam_session.exam.negative_points if exam_session.exam else 0.0
            ),
            "pass_threshold": preferences.pass_threshold,
            "grade_scale": preferences.grade_scale,
        },
        "session": {
            "id": exam_session.id,
            "name": exam_session.name,
            "date": exam_session.session_date.isoformat(),
            "group": exam_session.group_name,
        },
        "geometry": geometry,
        "copies": copies,
    }
