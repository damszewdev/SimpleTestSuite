"""Anonymous answer sheet: index/group bubbles and student matching."""

from __future__ import annotations

import json

import cv2
import numpy as np
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from simpletestsuite.core.config import Settings
from simpletestsuite.core.models import Copy, Scan, Student, Template
from simpletestsuite.core.services.omr import read_page, render_pdf_pages
from simpletestsuite.apps.web.app import create_app


@pytest.fixture()
def client(tmp_path):
    settings = Settings(data_dir=tmp_path)
    app = create_app(settings)
    with TestClient(app) as test_client:
        test_client.settings = settings
        test_client.database = app.state.db
        yield test_client


def _fill(target, bubbles, ppmm, wanted):
    for bubble in bubbles:
        if bubble["position"] in wanted and bubble["digit"] == wanted[bubble["position"]]:
            cv2.circle(
                target,
                (int(round(bubble["x_mm"] * ppmm)), int(round(bubble["y_mm"] * ppmm))),
                max(2, int(round(bubble["radius_mm"] * ppmm * 0.85))),
                (0, 0, 0),
                -1,
            )


def test_anonymous_sheet_reads_index_and_group(client):
    client.post("/settings/demo", data={"force": "on"})

    client.post(
        "/students/new",
        data={
            "first_name": "Anna",
            "last_name": "Indeks",
            "external_id": "123456",
            "group_level_1": "Rok 1",
            "group_level_2": "Wykład A",
            "group_level_3": "Ćwiczenia 1",
            "active": "on",
        },
    )
    with client.database.session() as db:
        template = db.scalar(select(Template).where(Template.name == "Anonimowy"))
        assert template is not None
        student = db.scalar(select(Student).where(Student.external_id == "123456"))
        assert student is not None
        template_id = template.id

    response = client.post(
        "/exams/new",
        data={
            "title": "Anonimowy test",
            "question_ids": ["1", "2", "3", "4"],
            "template_id": str(template_id),
            "variants": "1",
            "shuffle_questions": "on",
            "shuffle_answers": "on",
            "force_unit_points": "on",
        },
        follow_redirects=False,
    )
    assert response.status_code == 303
    exam_id = int(response.headers["location"].split("/")[2].split("?")[0])

    response = client.post(
        "/sessions/new",
        data={
            "exam_id": str(exam_id),
            "name": "Anonimowy sprawdzian",
            "group_name": "Rok 1",
            "session_date": "2026-12-03",
            "anonymous_count": "1",
        },
        follow_redirects=False,
    )
    assert response.status_code == 303
    session_id = int(response.headers["location"].split("/")[2].split("?")[0])
    assert client.post(f"/sessions/{session_id}/build", follow_redirects=False).status_code == 303

    spec = json.loads(
        (client.settings.builds_dir / f"session-{session_id}" / "spec.json").read_text()
    )
    geometry = spec["geometry"]
    assert geometry["identity"]["student_id"]["digits"] == 6
    assert geometry["identity"]["group"]["digits"] == 2

    pages = render_pdf_pages(client.settings.builds_dir / f"session-{session_id}.pdf", dpi=140)
    target = None
    for page in pages:
        if read_page(page, geometry).copy_code:
            target = page
            break
    assert target is not None

    ppmm = 140 / 25.4
    _fill(
        target,
        geometry["identity"]["student_id"]["bubbles"],
        ppmm,
        {0: 1, 1: 2, 2: 3, 3: 4, 4: 5, 5: 6},
    )
    _fill(
        target,
        geometry["identity"]["group"]["bubbles"],
        ppmm,
        {0: 0, 1: 7},
    )
    with client.database.session() as db:
        copy = db.scalar(select(Copy).where(Copy.session_id == session_id))
        assert copy is not None and copy.key_data
        key_questions = copy.key_data["questions"]
        for bubble in geometry["bubbles"]:
            number = int(bubble["question"]) + 1
            correct = next(
                q["correct"] for q in key_questions if int(q["number"]) == number
            )
            if int(bubble["option"]) in correct:
                cv2.circle(
                    target,
                    (
                        int(round(bubble["x_mm"] * ppmm)),
                        int(round(bubble["y_mm"] * ppmm)),
                    ),
                    max(2, int(round(bubble["radius_mm"] * ppmm * 0.85))),
                    (0, 0, 0),
                    -1,
                )
    path = client.settings.uploads_dir / "anonymous.png"
    cv2.imwrite(str(path), target)

    response = client.post(
        f"/sessions/{session_id}/scan",
        files={"file": ("anonymous.png", path.read_bytes(), "image/png")},
        follow_redirects=False,
    )
    assert response.status_code == 303

    with client.database.session() as db:
        scan = db.scalar(
            select(Scan).where(Scan.session_id == session_id).order_by(Scan.id.desc())
        )
        assert scan is not None
        assert scan.student_id == "123456"
        assert scan.group_name == "07"
        copy = db.scalar(select(Copy).where(Copy.session_id == session_id))
        assert copy is not None
        assert copy.student is not None
        assert copy.student.external_id == "123456"
        assert copy.result is not None
        assert copy.result.score == 4.0
        assert copy.result.max_score == 4.0
