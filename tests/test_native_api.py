"""The JSON API the native desktop UI talks to."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from simpletestsuite.config import Settings
from simpletestsuite.typst.layout import default_layout
from simpletestsuite.web.app import create_app


@pytest.fixture()
def client(tmp_path, monkeypatch):
    opened: list[str] = []
    monkeypatch.setattr(
        "simpletestsuite.web.routes.native.open_path",
        lambda path: opened.append(str(path)),
    )
    settings = Settings(data_dir=tmp_path)
    with TestClient(create_app(settings)) as test_client:
        test_client.opened = opened
        yield test_client


def test_bootstrap_and_demo(client):
    client.post("/api/native/demo")
    data = client.get("/api/native/bootstrap").json()
    assert data["counts"]["questions"] >= 20
    assert data["counts"]["students"] >= 8
    assert data["sessions"]
    assert data["templates"]
    assert data["settings"]["db_path"].endswith("simpletestsuite.sqlite3")


def test_question_crud_and_validation(client):
    payload = {
        "text": "Ile to 2+2?",
        "category": "matematyka",
        "tags": ["arytmetyka"],
        "answers": [
            {"text": "4", "is_correct": True},
            {"text": "5", "is_correct": False},
        ],
    }
    created = client.post("/api/native/questions", json=payload).json()
    assert created["kind"] == "single"
    assert created["tags"] == ["arytmetyka"]

    payload["text"] = "Ile to 3+3?"
    updated = client.put(f"/api/native/questions/{created['id']}", json=payload).json()
    assert updated["text"] == "Ile to 3+3?"

    listed = client.get("/api/native/questions", params={"q": "3+3"}).json()["questions"]
    assert [row["id"] for row in listed] == [created["id"]]

    invalid = client.post("/api/native/questions", json={"text": "", "answers": []})
    assert invalid.status_code == 400
    assert invalid.json()["error"]

    assert client.delete(f"/api/native/questions/{created['id']}").json() == {"ok": True}
    assert client.get(f"/api/native/questions/{created['id']}").status_code == 404


def test_students_exams_and_sessions(client):
    client.post("/api/native/demo")
    student = client.post(
        "/api/native/students",
        json={
            "first_name": "Anna",
            "last_name": "Nowak",
            "external_id": "N-1",
            "group": "Rok 1 / A",
            "active": True,
        },
    ).json()
    assert student["full_name"] == "Anna Nowak"
    assert student["group"] == "Rok 1 / A"

    questions = client.get("/api/native/questions").json()["questions"][:2]
    exam = client.post(
        "/api/native/exams",
        json={"title": "Test natywny", "question_ids": [q["id"] for q in questions]},
    ).json()
    assert exam["questions"] == 2

    session = client.post(
        "/api/native/sessions",
        json={
            "exam_id": exam["id"],
            "name": "Sprawdzian natywny",
            "group_name": "Rok 1 / A",
            "date": "2026-12-04",
            "anonymous_count": 1,
        },
    ).json()
    detail = client.get(f"/api/native/sessions/{session['id']}").json()
    assert detail["copies"]
    assert detail["exam"] == "Test natywny"

    built = client.post(f"/api/native/sessions/{session['id']}/build").json()
    assert built["ok"] is True
    assert built["pdf"].endswith(".pdf")

    graded = client.post(f"/api/native/sessions/{session['id']}/grade").json()
    assert graded["ok"] is True

    client.post(f"/api/native/sessions/{session['id']}/open-results")
    client.post(f"/api/native/sessions/{session['id']}/open-pdf")
    assert len(client.opened) == 2


def test_templates(client):
    templates = client.get("/api/native/templates").json()["templates"]
    assert templates
    source = templates[0]
    copy = client.post(f"/api/native/templates/{source['id']}/duplicate").json()
    assert copy["name"].startswith(source["name"])
    layout = copy["layout"]
    layout["page"]["margin_mm"] = 24
    changed = client.put(
        f"/api/native/templates/{copy['id']}",
        json={"name": "Nowy szablon", "layout": layout, "typst_override": "#set page(margin: 1mm)"},
    ).json()
    assert changed["name"] == "Nowy szablon"
    assert changed["layout"]["page"]["margin_mm"] == 24
    assert changed["typst_override"] == "#set page(margin: 1mm)"
    assert client.delete(f"/api/native/templates/{copy['id']}").status_code == 200
    assert client.delete(f"/api/native/templates/{source['id']}").status_code == 400


def test_sync_configuration_and_status(client, monkeypatch):
    status = client.get("/api/native/sync/status").json()
    assert status == {
        "configured": False,
        "client_id": "",
        "connected": False,
        "email": None,
        "pending": None,
    }

    saved = client.put(
        "/api/native/sync/google",
        json={"client_id": "id.apps.googleusercontent.com", "client_secret": "secret"},
    ).json()
    assert saved["configured"] is True
    assert saved["client_id"] == "id.apps.googleusercontent.com"
    assert saved["connected"] is False

    monkeypatch.setattr(
        "simpletestsuite.web.routes.native.start_authorization",
        lambda settings: "https://accounts.google.com/oauth?state=x",
    )
    connected = client.post("/api/native/sync/google/connect").json()
    assert connected["url"].startswith("https://accounts.google.com/")

    reset = client.delete("/api/native/sync/google").json()
    assert reset["connected"] is False


def test_sync_run_requires_a_google_connection(client):
    response = client.post("/api/native/sync/run", json={"passphrase": "hasło"})
    assert response.status_code == 400
    assert "Google" in response.json()["error"]


def test_app_settings_and_retake(client):
    settings = client.put(
        "/api/native/app-settings",
        json={"instructor": "dr Jan Kowalski", "pass_threshold": 90, "grade_scale": [
            {"min": 0, "max": 50, "grade": "2"},
            {"min": 50, "max": 100, "grade": "3"},
        ]},
    ).json()
    assert settings["instructor"] == "dr Jan Kowalski"
    assert settings["pass_threshold"] == 90

    client.post("/api/native/demo")
    detail = client.get("/api/native/sessions/2").json()
    assert detail["instructor"] == "dr Jan Kowalski"
    assert detail["copies"]

    missing = client.post("/api/native/sessions/2/retake-failed", json={"threshold": 90})
    assert missing.status_code == 400
    assert "poprawkowego zbioru" in missing.json()["error"]

    questions = client.get("/api/native/questions").json()["questions"][:4]
    retake_exam = client.post(
        "/api/native/exams",
        json={
            "title": "Test poprawkowy - Przykładowy test",
            "question_ids": [question["id"] for question in questions],
            "is_retake": True,
        },
    ).json()
    assert retake_exam["is_retake"] is True
    retake = client.post(
        "/api/native/sessions/2/retake-failed",
        json={"threshold": 90, "exam_id": retake_exam["id"]},
    ).json()
    assert retake["copies"] >= 1
    assert retake["name"] == "Test poprawkowy - Przykładowy test"


def test_manual_copy_review(client):
    client.post("/api/native/demo")
    detail = client.get("/api/native/sessions/2").json()
    copy_id = detail["copies"][0]["id"]
    review = client.get(f"/api/native/sessions/2/copies/{copy_id}").json()
    assert review["questions"]
    answers = {
        str(question["number"]): list(question.get("correct") or [])
        for question in review["questions"]
    }
    response = client.post(
        f"/api/native/sessions/2/copies/{copy_id}/answers", json={"answers": answers}
    )
    assert response.status_code == 200
    updated = client.get(f"/api/native/sessions/2/copies/{copy_id}").json()
    assert updated["copy"]["manual"] is True


def test_export_endpoints(client):
    client.post("/api/native/demo")
    for path, suffix in (
        ("/api/native/export/questions.csv", ".csv"),
        ("/api/native/export/students.csv", ".csv"),
        ("/api/native/sessions/2/results.csv", ".csv"),
    ):
        response = client.get(path)
        assert response.status_code == 200, path
        assert response.content.startswith(b"\xef\xbb\xbf")


def test_question_preview_and_image(client):
    preview = client.post(
        "/api/native/preview/question",
        json={"text": "Ile to $2+2$?", "answers": ["3", "4"]},
    )
    assert preview.status_code == 200
    assert preview.headers["content-type"].startswith("image/png")
    assert preview.content.startswith(b"\x89PNG")

    import base64
    import io

    from PIL import Image

    buffer = io.BytesIO()
    Image.new("RGB", (20, 10), "red").save(buffer, "PNG")
    preview_with_image = client.post(
        "/api/native/preview/question",
        json={
            "text": "Pytanie z obrazem",
            "answers": ["A", "B"],
            "image_data": base64.b64encode(buffer.getvalue()).decode(),
        },
    )
    assert preview_with_image.status_code == 200
    assert preview_with_image.content.startswith(b"\x89PNG")

    created = client.post(
        "/api/native/questions",
        json={"text": "Pytanie z obrazem", "answers": [
            {"text": "A", "is_correct": True}, {"text": "B", "is_correct": False},
        ]},
    ).json()
    uploaded = client.post(
        f"/api/native/questions/{created['id']}/image",
        files={"file": ("image.png", buffer.getvalue(), "image/png")},
    )
    assert uploaded.status_code == 200
    assert uploaded.json()["image_path"].startswith("questions/")
    image = client.get(f"/api/native/questions/{created['id']}/image")
    assert image.status_code == 200
    assert image.content.startswith(b"\x89PNG")


def test_exam_pdf_embeds_question_image(client):
    import io
    from pathlib import Path

    import numpy as np
    import pypdfium2 as pdfium
    from PIL import Image

    created = client.post(
        "/api/native/questions",
        json={
            "text": "Pytanie z czerwonym zdjęciem",
            "answers": [
                {"text": "A", "is_correct": True},
                {"text": "B", "is_correct": False},
            ],
        },
    ).json()
    buffer = io.BytesIO()
    Image.new("RGB", (240, 80), (220, 20, 20)).save(buffer, "PNG")
    upload = client.post(
        f"/api/native/questions/{created['id']}/image",
        files={"file": ("red.png", buffer.getvalue(), "image/png")},
    )
    assert upload.status_code == 200

    exam = client.post(
        "/api/native/exams",
        json={"title": "Test ze zdjęciem", "question_ids": [created["id"]]},
    ).json()
    session = client.post(
        "/api/native/sessions",
        json={
            "exam_id": exam["id"],
            "name": "Zdjęcie",
            "date": "2026-12-05",
            "anonymous_count": 1,
        },
    ).json()
    built = client.post(f"/api/native/sessions/{session['id']}/build").json()
    assert built["ok"] is True

    document = pdfium.PdfDocument(built["pdf"])
    image = np.array(document[0].render(scale=2.0).to_pil().convert("RGB"))
    # Templates default to grayscale, so the embedded red block is dark gray.
    dark = image.mean(axis=2) < 100
    assert dark.sum() > 5000

    workdir = Path(built["pdf"]).parent / f"session-{session['id']}" / "questions"
    copied = next(workdir.glob("*.png"))
    assert Image.open(copied).mode == "L"


def test_template_preview_uses_current_layout(client):
    layout = default_layout().model_dump()
    preview = client.post(
        "/api/native/templates/preview",
        json={"layout": layout, "target": "test"},
    )
    assert preview.status_code == 200
    assert preview.headers["content-type"].startswith("image/png")
    assert preview.content.startswith(b"\x89PNG")

    answer = client.post(
        "/api/native/templates/preview",
        json={"layout": layout, "target": "answer"},
    )
    assert answer.status_code == 200
    assert answer.content.startswith(b"\x89PNG")


def test_import_and_export(client):
    questions = (
        "external_id,text,kind,category,tags,difficulty,points,explanation,"
        "option_a,option_b,option_c,option_d,option_e,option_f,correct\n"
        "Q1,Importowane,single,test,tag,2,3,,A,B,,,,,A\n"
    )
    report = client.post(
        "/api/native/questions/import",
        files={"file": ("pytania.csv", questions, "text/csv")},
    ).json()
    assert report["created"] == 1
    assert report["errors"] == []

    students = "external_id,first_name,last_name,email,group\nS1,Jan,Kowalski,,Rok 2 / B\n"
    report = client.post(
        "/api/native/students/import",
        files={"file": ("uczniowie.csv", students, "text/csv")},
    ).json()
    assert report["created"] == 1

    client.post("/api/native/questions/open-export")
    client.post("/api/native/students/open-export")
    client.post("/api/native/backup")
    client.post("/api/native/open-data")
    assert len(client.opened) == 4
