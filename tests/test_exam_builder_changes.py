"""Exam builder, group hierarchy, templates and question-form changes."""

from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from simpletestsuite.core.config import Settings
from simpletestsuite.core.models import Copy, Question, Student
from simpletestsuite.apps.web.app import create_app


@pytest.fixture()
def client(tmp_path):
    settings = Settings(data_dir=tmp_path)
    app = create_app(settings)
    with TestClient(app) as test_client:
        test_client.settings = settings
        test_client.database = app.state.db
        yield test_client


def _exam(client, **extra):
    data = {
        "title": "Test builder",
        "question_ids": ["1", "2", "3"],
        "variants": "1",
        "shuffle_questions": "on",
        "shuffle_answers": "on",
    }
    data.update(extra)
    response = client.post("/exams/new", data=data, follow_redirects=False)
    assert response.status_code == 303
    return int(response.headers["location"].split("/")[2].split("?")[0])


def _session(client, exam_id, **extra):
    data = {
        "exam_id": str(exam_id),
        "name": "Sesja",
        "session_date": "2026-12-03",
    }
    data.update(extra)
    response = client.post("/sessions/new", data=data, follow_redirects=False)
    assert response.status_code == 303
    return int(response.headers["location"].split("/")[2].split("?")[0])


def test_force_unit_points_overrides_question_points(client):
    client.post("/settings/demo", data={"force": "on"})
    exam_id = _exam(client, force_unit_points="on")
    session_id = _session(client, exam_id)
    assert client.post(f"/sessions/{session_id}/build", follow_redirects=False).status_code == 303

    with client.database.session() as db:
        copy = db.scalar(select(Copy).where(Copy.session_id == session_id))
        assert copy is not None
        assert [q["points"] for q in copy.key_data["questions"]] == [1.0, 1.0, 1.0]
        assert copy.key_data["max_score"] == 3.0


def test_hierarchical_group_includes_descendants(client):
    client.post("/settings/demo", data={"force": "on"})
    for index, levels in enumerate(
        [
            ("Rok 1", "Wykład A", "Ćwiczenia 1"),
            ("Rok 1", "Wykład A", "Ćwiczenia 2"),
            ("Rok 2", "Wykład B", "Ćwiczenia 1"),
        ]
    ):
        response = client.post(
            "/students/new",
            data={
                "first_name": f"Osoba{index}",
                "last_name": "Grupowa",
                "external_id": f"G{index}",
                "group_level_1": levels[0],
                "group_level_2": levels[1],
                "group_level_3": levels[2],
                "active": "on",
            },
            follow_redirects=False,
        )
        assert response.status_code == 303

    listing = client.get("/students?group=Rok%201")
    assert "Osoba0" in listing.text
    assert "Osoba1" in listing.text
    assert "Osoba2" not in listing.text

    exam_id = _exam(client)
    session_id = _session(client, exam_id, group_name="Rok 1")
    with client.database.session() as db:
        copies = list(db.scalars(select(Copy).where(Copy.session_id == session_id)))
        names = {copy.student.first_name for copy in copies if copy.student}
        assert "Osoba0" in names and "Osoba1" in names
        assert "Osoba2" not in names


def test_group_variants_use_selected_parent_group(client):
    client.post("/settings/demo", data={"force": "on"})
    client.post(
        "/students/new",
        data={
            "first_name": "A",
            "last_name": "Jeden",
            "external_id": "G1",
            "group_level_1": "Rok 1",
            "group_level_2": "Wykład A",
            "active": "on",
        },
    )
    client.post(
        "/students/new",
        data={
            "first_name": "B",
            "last_name": "Dwa",
            "external_id": "G2",
            "group_level_1": "Rok 1",
            "group_level_2": "Wykład B",
            "active": "on",
        },
    )
    exam_id = _exam(client, variants="2", variants_by_group="on")
    session_id = _session(client, exam_id, group_name="Rok 1")
    with client.database.session() as db:
        copies = [
            copy
            for copy in db.scalars(select(Copy).where(Copy.session_id == session_id))
            if copy.student and copy.student.external_id in {"G1", "G2"}
        ]
        assert len(copies) == 2
        assert {copy.variant for copy in copies} == {0}


def test_builtin_templates_and_default_first(client):
    templates = client.get("/templates")
    for name in ("Domyślny", "Anonimowy", "Klasyczny", "Nowoczesny", "Kompakt", "Egzaminacyjny", "Kolorowy"):
        assert name in templates.text
    assert client.get("/templates/1/editor").status_code == 200
    page = client.get("/templates/1/editor").text
    assert "Domyślny" in page


def test_question_kind_is_derived_from_correct_answers(client):
    response = client.post(
        "/questions/new",
        data={
            "text": "Wiele poprawnych",
            "answer_text": ["A", "B", "C"],
            "answer_correct": ["0", "1"],
            "points": "1",
        },
        follow_redirects=False,
    )
    assert response.status_code == 303
    response = client.post(
        "/questions/new",
        data={
            "text": "Jedna poprawna",
            "answer_text": ["A", "B"],
            "answer_correct": ["0"],
            "points": "1",
        },
        follow_redirects=False,
    )
    assert response.status_code == 303
    with client.database.session() as db:
        multiple = db.scalar(select(Question).where(Question.text == "Wiele poprawnych"))
        single = db.scalar(select(Question).where(Question.text == "Jedna poprawna"))
        assert multiple is not None and multiple.kind == "multiple"
        assert single is not None and single.kind == "single"

    form = client.get("/questions/new")
    assert "Rodzaj odpowiedzi" not in form.text
    assert "data-tag-field" in form.text
    student_form = client.get("/students/new")
    assert "Numer indeksu" in student_form.text


def test_question_picker_has_filters_and_random(client):
    client.post("/settings/demo", data={"force": "on"})
    page = client.get("/exams/new")
    assert "picker-search" in page.text
    assert "picker-category" in page.text
    assert "picker-topic" in page.text
    assert "picker-random" in page.text
    assert "data-picker-row" in page.text


def test_template_editor_has_identity_fields_and_live_preview(client):
    page = client.get("/templates/1/editor")
    assert 'name="student_id_digits"' in page.text
    assert 'name="group_digits"' in page.text
    assert 'id="preview-status"' in page.text
    assert "automatycznie" in page.text
    js = client.get("/static/app.js")
    assert 'form.addEventListener("input", schedule)' in js.text


def test_dark_mode_toggle_is_available(client):
    page = client.get("/")
    assert 'id="theme-toggle"' in page.text
    css = client.get("/static/app.css")
    assert 'html[data-theme="dark"]' in css.text
    js = client.get("/static/app.js")
    assert "initTheme" in js.text
