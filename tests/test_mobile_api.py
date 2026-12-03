"""Mobile scanner API, web page and LAN pairing details."""

from __future__ import annotations

import json

import cv2
import pytest
from fastapi.testclient import TestClient

from simpletestsuite.config import Settings
from simpletestsuite.services.mobile import is_loopback, mobile_urls
from simpletestsuite.services.omr import read_page, render_pdf_pages
from simpletestsuite.web.app import create_app


def _client(tmp_path, **settings_kwargs) -> TestClient:
    settings = Settings(data_dir=tmp_path, **settings_kwargs)
    app = create_app(settings)
    client = TestClient(app)
    client.__enter__()
    client.settings = settings
    client.database = app.state.db
    return client


@pytest.fixture()
def client(tmp_path):
    test_client = _client(tmp_path)
    yield test_client
    test_client.__exit__(None, None, None)


def _built_scan(client: TestClient) -> tuple[int, bytes]:
    """Create a session, build its PDF and return one rendered answer page."""

    client.post("/settings/demo", data={"force": "on"})
    response = client.post(
        "/sessions/new",
        data={
            "exam_id": "1",
            "name": "Mobile scan",
            "group_name": "1A",
            "session_date": "2026-12-03",
        },
        follow_redirects=False,
    )
    assert response.status_code == 303
    session_id = int(response.headers["location"].split("/")[2].split("?")[0])
    assert client.post(f"/sessions/{session_id}/build", follow_redirects=False).status_code == 303

    pdf = client.settings.builds_dir / f"session-{session_id}.pdf"
    spec = json.loads((client.settings.builds_dir / f"session-{session_id}" / "spec.json").read_text())
    for page in render_pdf_pages(pdf, dpi=140):
        if read_page(page, spec["geometry"]).copy_code:
            return session_id, cv2.imencode(".png", page)[1].tobytes()
    raise AssertionError("no answer page found in the built PDF")


def test_mobile_page_lists_sessions(client):
    client.post("/settings/demo", data={"force": "on"})
    response = client.get("/mobile")
    assert response.status_code == 200
    assert "Zrób zdjęcie arkusza" in response.text
    assert 'capture="environment"' in response.text
    assert "Przykład: pusty sprawdzian" in response.text


def test_api_lists_sessions_and_details(client):
    client.post("/settings/demo", data={"force": "on"})
    listing = client.get("/api/sessions")
    assert listing.status_code == 200
    payload = listing.json()
    assert payload["status"] == "ok"
    assert len(payload["sessions"]) == 2
    first = payload["sessions"][0]
    assert {"id", "name", "copies", "scanned", "graded"} <= set(first)

    detail = client.get(f"/api/sessions/{first['id']}")
    assert detail.status_code == 200
    assert detail.json()["session"]["id"] == first["id"]
    assert client.get("/api/sessions/9999").status_code == 404


def test_api_scan_returns_page_summary(client):
    session_id, image = _built_scan(client)
    response = client.post(
        f"/api/sessions/{session_id}/scan",
        files={"file": ("phone.png", image, "image/png")},
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "ok"
    assert payload["summary"]["matched"] == 1
    page = payload["pages"][0]
    assert page["copy_code"]
    assert payload["copy_code"] == page["copy_code"]
    assert "student" in page
    assert page["score"] is not None
    assert page["max_score"] is not None


def test_api_scan_keeps_manual_answers(client):
    session_id, image = _built_scan(client)
    first = client.post(
        f"/api/sessions/{session_id}/scan",
        files={"file": ("phone.png", image, "image/png")},
    )
    assert first.status_code == 200

    with client.database.session() as db:
        from simpletestsuite.models import Copy

        copy = db.query(Copy).filter(Copy.session_id == session_id).first()
        assert copy is not None and copy.result is not None
        copy.result.manual = True
        db.commit()

    again = client.post(
        f"/api/sessions/{session_id}/scan",
        files={"file": ("phone.png", image, "image/png")},
    )
    assert again.status_code == 200
    payload = again.json()
    assert payload["status"] == "ok"
    assert payload["summary"]["manual"] >= 1


def test_api_scan_rejects_unknown_session(client):
    response = client.post(
        "/api/sessions/9999/scan",
        files={"file": ("phone.png", b"not-an-image", "image/png")},
    )
    assert response.status_code == 404
    assert response.json()["message"] == "session not found"


def test_pairing_urls_and_qr(tmp_path):
    assert is_loopback("127.0.0.1")
    assert not is_loopback("0.0.0.0")
    assert mobile_urls(Settings(host="127.0.0.1", port=8766)) == []
    assert mobile_urls(Settings(host="192.168.1.50", port=8766)) == [
        "http://192.168.1.50:8766/mobile"
    ]

    client = _client(tmp_path, host="192.168.1.50")
    try:
        page = client.get("/settings")
        assert "Skanowanie telefonem" in page.text
        assert "http://192.168.1.50:8766/mobile" in page.text
        qr = client.get("/settings/mobile-qr.png")
        assert qr.status_code == 200
        assert qr.content.startswith(b"\x89PNG")
    finally:
        client.__exit__(None, None, None)


def test_loopback_server_hides_the_pairing_card(tmp_path):
    client = _client(tmp_path, host="127.0.0.1")
    try:
        page = client.get("/settings")
        assert "Skanowanie telefonem" in page.text
        assert "Udostępnianie w sieci lokalnej jest wyłączone" in page.text
        assert client.get("/settings/mobile-qr.png").status_code == 404
    finally:
        client.__exit__(None, None, None)
