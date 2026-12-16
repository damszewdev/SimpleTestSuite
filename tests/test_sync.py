from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient

from simpletestsuite.core.config import Settings
from simpletestsuite.core.services import sync as sync_service
from simpletestsuite.core.services.sync_crypto import seal_json, vault_key
from simpletestsuite.apps.web.app import create_app


class FakeDrive:
    """In-memory appDataFolder."""

    def __init__(self) -> None:
        self.data: dict[str, bytes] = {}
        self.names: dict[str, str] = {}

    def files(self) -> list[dict]:
        return [
            {"id": self.names[name], "name": name}
            for name in sorted(self.data)
        ]

    def download(self, file_id: str) -> bytes:
        for name, stored in self.names.items():
            if stored == file_id:
                return self.data[name]
        raise AssertionError(file_id)

    def upload(self, name: str, data: bytes, existing: dict | None = None) -> dict:
        if existing is None:
            self.names[name] = f"id-{len(self.names) + 1}"
        self.data[name] = data
        return {"id": self.names[name], "name": name}


@pytest.fixture()
def client(tmp_path, monkeypatch):
    settings = Settings(data_dir=tmp_path)
    app = create_app(settings)
    with TestClient(app) as test_client:
        test_client.settings = settings
        yield test_client


def _built_session(client) -> tuple[int, dict]:
    client.post("/api/v1/demo")
    response = client.post(
        "/api/v1/sessions",
        json={
            "exam_id": 1,
            "name": "Synchronizacja",
            "group_name": None,
            "date": "2026-12-04",
            "anonymous_count": 2,
        },
    )
    session_id = response.json()["id"]
    client.post(f"/api/v1/sessions/{session_id}/build")
    key = client.get(f"/sessions/{session_id}/mobile-key.json").json()
    return session_id, key


def _run(client, fake: FakeDrive, monkeypatch, passphrase="hasło sync"):
    monkeypatch.setattr(sync_service, "access_token", lambda settings: "token")
    monkeypatch.setattr(sync_service, "DriveClient", lambda access: fake)
    return client.post(
        "/api/v1/sync/run", json={"passphrase": passphrase}
    )


def test_sync_uploads_encrypted_keys_and_merges_results(client, monkeypatch):
    session_id, key = _built_session(client)
    fake = FakeDrive()
    response = _run(client, fake, monkeypatch)
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["vault_created"] is True
    assert body["keys_uploaded"] >= 1
    key_file = f"sts-key-{key['id']}.sts"
    assert key_file in fake.data
    assert b"simpletestsuite.mobile-key" not in fake.data[key_file]

    vault = json.loads(fake.data["sts-vault.json"])
    crypto_key = vault_key("hasło sync", vault)
    copy = key["copies"][0]
    answers = {
        str(question["number"]): question["correct"]
        for question in copy["key"]["questions"]
    }
    payload = {
        "format": "simpletestsuite.mobile-results",
        "version": 1,
        "key_id": key["id"],
        "results": [
            {
                "code": copy["code"],
                "answers": answers,
                "scanned_at": "2026-12-04T10:00:00+00:00",
            }
        ],
    }
    fake.upload(f"sts-results-{key['id']}.sts", seal_json(crypto_key, payload))

    response = _run(client, fake, monkeypatch)
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["results_imported"] == 1
    detail = client.get(f"/api/v1/sessions/{session_id}").json()
    scanned = next(item for item in detail["copies"] if item["code"] == copy["code"])
    assert scanned["status"] == "graded"
    assert scanned["score"] == scanned["max_score"]


def test_sync_rejects_a_wrong_passphrase(client, monkeypatch):
    _built_session(client)
    fake = FakeDrive()
    assert _run(client, fake, monkeypatch).status_code == 200
    response = _run(client, fake, monkeypatch, passphrase="inne hasło")
    assert response.status_code == 400
    assert "hasło" in response.json()["error"]


def test_sync_skips_manual_results(client, monkeypatch):
    session_id, key = _built_session(client)
    fake = FakeDrive()
    _run(client, fake, monkeypatch)
    vault = json.loads(fake.data["sts-vault.json"])
    crypto_key = vault_key("hasło sync", vault)
    copy = key["copies"][0]
    payload = {
        "format": "simpletestsuite.mobile-results",
        "version": 1,
        "key_id": key["id"],
        "results": [
            {
                "code": copy["code"],
                "answers": {str(q["number"]): q["correct"] for q in copy["key"]["questions"]},
                "scanned_at": "2026-12-04T11:00:00+00:00",
            }
        ],
    }
    fake.upload(f"sts-results-{key['id']}.sts", seal_json(crypto_key, payload))
    _run(client, fake, monkeypatch)
    # A teacher's manual correction must survive the next sync.
    db = client.app.state.db.session()
    try:
        from simpletestsuite.core.models import Copy

        row = db.query(Copy).filter(Copy.code == copy["code"]).one()
        assert row.result is not None
        row.result.manual = True
        db.commit()
    finally:
        db.close()
    response = _run(client, fake, monkeypatch)
    assert response.json()["results_imported"] == 0
    assert response.json()["results_skipped"] == 1
