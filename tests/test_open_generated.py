"""Every generated export must have an xdg-open action."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from simpletestsuite.core.config import Settings
from simpletestsuite.core.models import Scan
from simpletestsuite.apps.web.app import create_app


@pytest.fixture()
def client(tmp_path):
    settings = Settings(data_dir=tmp_path)
    app = create_app(settings)
    with TestClient(app) as test_client:
        test_client.settings = settings
        test_client.database = app.state.db
        yield test_client


def _capture(monkeypatch, module: str):
    opened: list[Path] = []
    monkeypatch.setattr(f"simpletestsuite.apps.web.routes.{module}.open_path", opened.append)
    return opened


def test_open_question_and_student_csv(client, monkeypatch):
    opened = _capture(monkeypatch, "questions")
    response = client.get("/questions/open-export.csv", follow_redirects=False)
    assert response.status_code == 303
    assert opened and opened[-1].read_text().startswith("external_id,text")

    opened = _capture(monkeypatch, "students")
    response = client.get("/students/open-sample.csv", follow_redirects=False)
    assert response.status_code == 303
    assert opened and "first_name" in opened[-1].read_text()


def test_open_results_and_backup(client, monkeypatch):
    client.post("/settings/demo", data={"force": "on"})
    opened = _capture(monkeypatch, "sessions")
    response = client.get("/sessions/2/open-results.csv", follow_redirects=False)
    assert response.status_code == 303
    assert opened and opened[-1].read_text().startswith("student,external_id")

    opened = _capture(monkeypatch, "settings")
    response = client.get("/settings/open-backup", follow_redirects=False)
    assert response.status_code == 303
    assert opened and opened[-1].read_bytes().startswith(b"SQLite format 3")


def test_open_template_preview_and_scan(client, monkeypatch):
    client.post("/settings/demo", data={"force": "on"})
    opened = _capture(monkeypatch, "templates")
    response = client.get("/templates/1/open-preview?target=test", follow_redirects=False)
    assert response.status_code == 303
    assert opened and opened[-1].read_bytes().startswith(b"\x89PNG")

    with client.database.session() as db:
        scan = db.scalar(select(Scan).where(Scan.image_path.is_not(None)).limit(1))
        assert scan is not None
        scan_id = scan.id
        session_id = scan.session_id
    opened = _capture(monkeypatch, "sessions")
    response = client.get(
        f"/sessions/{session_id}/scans/{scan_id}/open-image", follow_redirects=False
    )
    assert response.status_code == 303
    assert opened and opened[-1].exists()
