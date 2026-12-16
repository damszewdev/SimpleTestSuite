from __future__ import annotations

import csv
import io
import json
from urllib.parse import unquote_plus

import cv2
import pytest
from fastapi.testclient import TestClient

from simpletestsuite.core.config import Settings
from simpletestsuite.core.services.omr import read_page, render_pdf_pages
from simpletestsuite.apps.web.app import create_app


@pytest.fixture()
def client(tmp_path):
    settings = Settings(data_dir=tmp_path)
    app = create_app(settings)
    with TestClient(app) as test_client:
        test_client.settings = settings
        yield test_client


def test_pages_render(client):
    for path in ["/", "/questions", "/students", "/exams", "/sessions", "/templates", "/settings"]:
        response = client.get(path)
        assert response.status_code == 200, path
    health = client.get("/api/health")
    assert health.status_code == 200
    assert health.json()["status"] == "ok"
    assert "Twój warsztat" in client.get("/").text


def test_demo_and_question_crud(client):
    response = client.post("/settings/demo", data={"force": "on"}, follow_redirects=False)
    assert response.status_code == 303
    assert "pytania: 20" in unquote_plus(response.headers["location"])

    response = client.post(
        "/questions/new",
        data={
            "text": "Ile to $1+1$?",
            "kind": "single",
            "category": "matematyka",
            "tags": "basics, addition",
            "difficulty": "1",
            "points": "1",
            "answer_text": ["2", "3", "4", "5"],
            "answer_correct": ["0"],
        },
        follow_redirects=False,
    )
    assert response.status_code == 303
    assert "/questions/" in response.headers["location"]

    listing = client.get("/questions?q=1%2B1")
    assert "Ile to 1+1?" in listing.text
    assert client.get("/questions/export.csv").status_code == 200


def test_build_scan_and_results(client):
    client.post("/settings/demo", data={"force": "on"})
    response = client.post(
        "/sessions/new",
        data={
            "exam_id": "1",
            "name": "Web test session",
            "group_name": "1A",
            "session_date": "2026-12-02",
        },
        follow_redirects=False,
    )
    assert response.status_code == 303
    session_id = int(response.headers["location"].split("/")[2].split("?")[0])

    response = client.post(f"/sessions/{session_id}/build", follow_redirects=False)
    assert response.status_code == 303
    detail = client.get(f"/sessions/{session_id}")
    assert detail.status_code == 200
    assert f"/sessions/{session_id}/questions.pdf" in detail.text
    assert f"/sessions/{session_id}/answer-sheets.pdf" in detail.text
    assert client.get(f"/sessions/{session_id}/questions.pdf").status_code == 200
    assert client.get(f"/sessions/{session_id}/answer-sheets.pdf").status_code == 200

    settings = client.settings
    pdf = settings.builds_dir / f"session-{session_id}-answer-sheets.pdf"
    spec = json.loads((settings.builds_dir / f"session-{session_id}" / "spec.json").read_text())
    pages = render_pdf_pages(pdf, dpi=140)
    target = None
    for page in pages:
        result = read_page(page, spec["geometry"])
        if result.copy_code:
            target = page
            break
    assert target is not None
    scan_path = settings.uploads_dir / "test-scan.png"
    cv2.imwrite(str(scan_path), target)
    response = client.post(
        f"/sessions/{session_id}/scan",
        files={"file": ("test-scan.png", scan_path.read_bytes(), "image/png")},
        follow_redirects=False,
    )
    assert response.status_code == 303
    assert "Dopasowane: 1" in unquote_plus(response.headers["location"])

    results = client.get(f"/sessions/{session_id}/results")
    assert results.status_code == 200
    assert "Anna Kowalska" in results.text
    assert client.get(f"/sessions/{session_id}/results.csv").status_code == 200


def test_template_editor_and_preview(client):
    listing = client.get("/templates")
    assert listing.status_code == 200
    response = client.get("/templates/1/editor")
    assert response.status_code == 200
    preview = client.post(
        "/templates/1/preview.png?target=test",
        data={
            "page_size": "a4",
            "orientation": "portrait",
            "margin_mm": "15",
            "font": "Libertinus Serif",
            "font_size_pt": "10",
            "accent": "#1f4e79",
            "header_title": "{exam_title}",
            "header_subtitle": "{session_name}",
            "header_align": "center",
            "header_rule": "on",
            "student_field_name": "on",
            "student_field_group": "on",
            "student_field_code": "on",
            "student_style": "line",
            "student_columns": "3",
            "instructions_title": "Instructions",
            "instructions_text": "Fill bubbles.",
            "questions_columns": "1",
            "spacing_mm": "4",
            "show_points": "on",
            "show_option_letters": "on",
            "answer_columns": "4",
            "bubble_radius_mm": "1.9",
            "bubble_gap_mm": "7",
            "row_gap_mm": "8",
            "answer_margin_mm": "12",
            "marker_size_mm": "10",
            "answer_title": "Answer sheet",
            "sheet_show_name": "on",
            "sheet_show_code": "on",
            "footer_text": "{exam_title}",
        },
    )
    assert preview.status_code == 200
    assert preview.headers["content-type"] == "image/png"
    assert preview.content.startswith(b"\x89PNG\r\n\x1a\n")

    source = (
        '#let spec = json("spec.json")\n'
        '#set page(width: 80mm, height: 40mm, margin: 4mm)\n'
        '#for c in spec.copies [Override #c.code]\n'
    )
    override = client.post(
        "/templates/1/preview.png?target=test",
        data={
            "page_size": "a4",
            "orientation": "portrait",
            "margin_mm": "15",
            "typst_override": source,
        },
    )
    assert override.status_code == 200
    assert override.content.startswith(b"\x89PNG\r\n\x1a\n")

    saved = client.post(
        "/templates/1/editor",
        data={"name": "Default", "typst_override": source},
        follow_redirects=False,
    )
    assert saved.status_code == 303
    editor = client.get("/templates/1/editor")
    assert "Override #c.code" in editor.text


def test_backup_restore_roundtrip(client):
    client.post("/settings/demo", data={"force": "on"})
    backup = client.get("/settings/backup")
    assert backup.status_code == 200
    assert backup.content.startswith(b"SQLite format 3")
    response = client.post(
        "/settings/restore",
        files={"file": ("backup.sqlite3", backup.content, "application/vnd.sqlite3")},
        follow_redirects=False,
    )
    assert response.status_code == 303
    assert "wczytana" in unquote_plus(response.headers["location"]).lower()
    assert client.get("/").status_code == 200


def test_csv_examples(client):
    questions = client.get("/questions/template.csv")
    assert questions.status_code == 200
    rows = list(csv.DictReader(io.StringIO(questions.text)))
    assert len(rows) >= 2
    assert rows[0]["correct"] == "B"
    assert rows[1]["kind"] == "multiple"

    students = client.get("/students/template.csv")
    assert students.status_code == 200
    rows = list(csv.DictReader(io.StringIO(students.text)))
    assert len(rows) >= 2
    assert rows[0]["first_name"] == "Anna"
    assert rows[0]["group"] == "1A"


def test_validation_messages_are_simple_polish(client):
    response = client.post(
        "/questions/new",
        data={"text": "", "answer_text": ["A", "B"], "answer_correct": ["0"]},
    )
    assert response.status_code == 200
    assert "Wpisz treść pytania." in response.text

    response = client.post("/exams/new", data={"title": ""})
    assert response.status_code == 200
    assert "Wpisz nazwę testu." in response.text
