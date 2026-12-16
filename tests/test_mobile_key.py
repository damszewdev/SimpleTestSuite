"""Portable key export consumed by the standalone Android scanner."""

from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient

from simpletestsuite.core.config import Settings
from simpletestsuite.apps.web.app import create_app


@pytest.fixture()
def client(tmp_path):
    settings = Settings(data_dir=tmp_path)
    app = create_app(settings)
    with TestClient(app) as test_client:
        test_client.settings = settings
        yield test_client


def test_mobile_key_has_geometry_and_copies(client):
    client.post("/settings/demo", data={"force": "on"})
    response = client.get("/sessions/2/mobile-key.json")
    assert response.status_code == 200
    assert "attachment" in response.headers["content-disposition"]

    payload = response.json()
    assert payload["format"] == "simpletestsuite.mobile-key"
    assert payload["version"] == 1
    assert payload["id"].startswith("sts-")
    assert payload["exam"]["title"]
    assert payload["session"]["name"]
    assert payload["geometry"]["markers"]
    assert payload["geometry"]["bubbles"]
    assert payload["geometry"]["labels"]
    assert len(payload["copies"]) == 4

    copy = payload["copies"][0]
    assert copy["code"].startswith("DEMO-")
    assert copy["student"]
    assert copy["key"]["questions"]
    assert copy["key"]["max_score"] > 0
    assert copy["key"]["questions"][0]["correct"]


def test_mobile_key_uses_the_built_geometry(client):
    client.post("/settings/demo", data={"force": "on"})
    response = client.post(
        "/sessions/new",
        data={
            "exam_id": "1",
            "name": "Key geometry",
            "group_name": "1A",
            "session_date": "2026-12-03",
        },
        follow_redirects=False,
    )
    session_id = int(response.headers["location"].split("/")[2].split("?")[0])
    assert client.post(f"/sessions/{session_id}/build", follow_redirects=False).status_code == 303

    spec = json.loads(
        (client.settings.builds_dir / f"session-{session_id}" / "spec.json").read_text()
    )
    payload = client.get(f"/sessions/{session_id}/mobile-key.json").json()
    assert payload["geometry"] == spec["geometry"]


def test_mobile_key_needs_a_built_session(client):
    client.post("/settings/demo", data={"force": "on"})
    response = client.get("/sessions/1/mobile-key.json", follow_redirects=False)
    assert response.status_code == 303
    assert "Najpierw+zr%C3%B3b+PDF" in response.headers["location"]
