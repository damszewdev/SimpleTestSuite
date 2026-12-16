"""Optional Supabase cloud sync: auth, RLS-safe REST calls and encrypted snapshots."""

from __future__ import annotations

import json
import threading
import time
import urllib.parse
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from simpletestsuite.apps.web.app import create_app
from simpletestsuite.core.config import Settings
from simpletestsuite.core.db import open_database
from simpletestsuite.core.models import Answer, Question, Student
from simpletestsuite.core.services.supabase import (
    SupabaseError,
    SupabaseHttpError,
    auto_sync_once,
    auto_sync_worker,
    configure_auto_sync,
    final_supabase_sync,
    forget_supabase_passphrase,
    load_session,
    load_state,
    login_supabase,
    logout_supabase,
    pull_supabase_snapshot,
    push_supabase_snapshot,
    remember_supabase_passphrase,
    save_config,
    supabase_status,
    test_supabase_connection as check_supabase_connection,
)
from simpletestsuite.core.services.sync_crypto import decrypt, vault_key

USER_ID = "11111111-1111-4111-8111-111111111111"
USER_ID_2 = "22222222-2222-4222-8222-222222222222"
EMAIL = "teacher@example.com"
EMAIL_2 = "second@example.com"
PASSWORD = "supabase-password"
PASSWORD_2 = "second-password"
ANON_KEY = "anon-test-key"
USERS = {
    EMAIL: {"id": USER_ID, "password": PASSWORD},
    EMAIL_2: {"id": USER_ID_2, "password": PASSWORD_2},
}


@pytest.fixture()
def fake_supabase(monkeypatch):
    state = {
        "tables": {
            "sts_sync_meta": {},
            "sts_snapshots": {},
        },
        "requests": [],
        "token_seq": 0,
        "access": {},
        "refresh": {},
    }

    def issue_tokens(email):
        state["token_seq"] += 1
        access = f"access-{state['token_seq']}"
        refresh = f"refresh-{state['token_seq']}"
        state["access"][access] = email
        state["refresh"][refresh] = email
        return access, refresh

    def json_response(payload):
        return json.dumps(payload).encode("utf-8")

    def request(method, url, *, headers=None, body=None, timeout=30):
        headers = headers or {}
        parsed = urllib.parse.urlparse(url)
        path = parsed.path
        query = urllib.parse.parse_qs(parsed.query)
        state["requests"].append((method, url, dict(headers), body))
        if headers.get("apikey") != ANON_KEY:
            raise SupabaseHttpError("Supabase HTTP 401: bad api key", status=401)
        if path == "/auth/v1/token":
            grand = query.get("grant_type", [""])[0]
            payload = json.loads(body or b"{}")
            if grand == "password":
                email = str(payload.get("email") or "")
                account = USERS.get(email)
                if account is None or payload.get("password") != account["password"]:
                    raise SupabaseHttpError("Supabase HTTP 400: invalid credentials", status=400)
                access, refresh = issue_tokens(email)
                return json_response(
                    {
                        "access_token": access,
                        "refresh_token": refresh,
                        "expires_in": 3600,
                        "user": {"id": account["id"], "email": email},
                    }
                )
            if grand == "refresh_token":
                email = state["refresh"].get(payload.get("refresh_token"))
                if not email:
                    raise SupabaseHttpError("Supabase HTTP 400: invalid refresh token", status=400)
                access, refresh = issue_tokens(email)
                return json_response(
                    {
                        "access_token": access,
                        "refresh_token": refresh,
                        "expires_in": 3600,
                        "user": {"id": USER_ID, "email": email},
                    }
                )
            raise SupabaseHttpError("Supabase HTTP 400: bad grant", status=400)
        token = str(headers.get("Authorization") or "").removeprefix("Bearer ")
        email = state["access"].get(token)
        if not email:
            raise SupabaseHttpError("Supabase HTTP 401: unauthorized", status=401)
        user_id = USERS[email]["id"]
        if path == "/auth/v1/user":
            return json_response({"id": user_id, "email": email})
        if path.startswith("/rest/v1/"):
            table = path.removeprefix("/rest/v1/")
            rows = state["tables"].get(table)
            if rows is None:
                raise SupabaseHttpError(
                    "Supabase HTTP 404: table not found", status=404, code="PGRST205"
                )
            if method == "GET":
                result = list(rows.values())
                for key, values in query.items():
                    if key in {"select", "limit", "on_conflict"}:
                        continue
                    value = values[0]
                    if value.startswith("eq."):
                        wanted = value[3:]
                        result = [row for row in result if str(row.get(key)) == wanted]
                if "limit" in query:
                    result = result[: int(query["limit"][0])]
                # Emulate RLS: only the authenticated user's rows are visible.
                result = [dict(row) for row in result if row.get("user_id") == user_id]
                return json_response(result)
            if method == "POST":
                payload = json.loads(body or b"{}")
                if payload.get("user_id") != user_id:
                    raise SupabaseHttpError("Supabase HTTP 403: RLS denied", status=403)
                conflict = query.get("on_conflict", [""])[0]
                key = str(payload[conflict]) if conflict else str(len(rows) + 1)
                if conflict or key not in rows:
                    rows[key] = payload
                else:
                    rows[key].update(payload)
                return json_response([payload])
        raise SupabaseHttpError(f"Supabase HTTP 404: unknown path {path}", status=404)

    monkeypatch.setattr("simpletestsuite.core.services.supabase._request", request)
    return state


def _seed_db(settings: Settings):
    settings.ensure_dirs()
    database = open_database(settings.db_path)
    with database.session() as session:
        question = Question(text="Tajne pytanie Supabase $x^2$", points=2.0)
        question.answers = [
            Answer(text="Poprawna", is_correct=True, position=0),
            Answer(text="Błędna", is_correct=False, position=1),
        ]
        session.add(question)
        session.add(Student(first_name="Anna", last_name="Cloud", external_id="S-1"))
        session.commit()
    return database


def test_supabase_config_login_and_private_files(tmp_path, fake_supabase):
    settings = Settings(data_dir=tmp_path)
    with pytest.raises(SupabaseError, match="HTTPS"):
        save_config(settings, "http://example.com", ANON_KEY)
    config = save_config(settings, "https://demo.supabase.co/", ANON_KEY)
    assert config["url"] == "https://demo.supabase.co"
    assert (tmp_path / "supabase.json").stat().st_mode & 0o777 == 0o600

    status = login_supabase(settings, EMAIL, PASSWORD)
    assert status["configured"] is True
    assert status["connected"] is True
    assert status["email"] == EMAIL
    assert status["user_id"] == USER_ID
    assert (tmp_path / "supabase-session.json").stat().st_mode & 0o777 == 0o600
    assert load_session(settings)["access_token"].startswith("access-")
    serialized = json.dumps(status)
    assert ANON_KEY not in serialized
    assert "access-" not in serialized
    assert "refresh-" not in serialized

    tested = check_supabase_connection(settings)
    assert tested == {
        "ok": True,
        "email": EMAIL,
        "user_id": USER_ID,
        "table_ready": True,
        "warning": None,
    }
    logout_supabase(settings)
    assert supabase_status(settings)["connected"] is False
    assert not (tmp_path / "supabase-session.json").exists()


def test_supabase_push_and_pull_encrypted_snapshot(tmp_path, fake_supabase):
    settings = Settings(data_dir=tmp_path)
    database = _seed_db(settings)
    image_path = settings.uploads_dir / "questions" / "image.png"
    image_path.parent.mkdir(parents=True, exist_ok=True)
    image_path.write_bytes(b"fake-png-content")
    save_config(settings, "https://demo.supabase.co", ANON_KEY)
    login_supabase(settings, EMAIL, PASSWORD)

    pushed = push_supabase_snapshot(settings, "hasło chmury")
    assert pushed["ok"] is True
    assert pushed["uploaded_bytes"] > 1000
    assert pushed["sha256"]
    state = load_state(settings)
    assert state["last_upload_at"] == pushed["last_upload_at"]
    assert state["last_download_at"] is None

    row = fake_supabase["tables"]["sts_snapshots"][USER_ID]
    envelope = row["envelope"]
    assert "Tajne pytanie" not in json.dumps(envelope, ensure_ascii=False)
    vault = fake_supabase["tables"]["sts_sync_meta"][USER_ID]["vault"]
    raw = decrypt(vault_key("hasło chmury", vault), envelope)
    import io
    import zipfile

    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        names = archive.namelist()
        assert "database.sqlite3" in names
        assert "uploads/questions/image.png" in names
        database_bytes = archive.read("database.sqlite3")
    assert b"Tajne pytanie Supabase" in database_bytes

    # Mutate local data and restore the cloud snapshot.
    with database.session() as session:
        question = session.scalar(select(Question))
        assert question is not None
        session.delete(question)
        session.commit()
    with database.session() as session:
        assert session.scalar(select(Question)) is None
    image_path.unlink()

    later = fake_supabase["tables"]["sts_snapshots"][USER_ID]
    later["updated_at"] = row["updated_at"]
    pulled = pull_supabase_snapshot(settings, "hasło chmury", database)
    assert pulled["ok"] is True
    assert pulled["restored"] is True
    assert pulled["sha256"] == pushed["sha256"]
    assert Path(pulled["safety_backup"]).is_file()
    assert pulled["question_images"] == 1
    assert image_path.read_bytes() == b"fake-png-content"
    state = load_state(settings)
    assert state["last_download_at"] == pulled["last_download_at"]

    with database.session() as session:
        question = session.scalar(select(Question))
        assert question is not None
        assert question.text == "Tajne pytanie Supabase $x^2$"
        assert [answer.text for answer in question.answers] == ["Poprawna", "Błędna"]

    previous_download = load_state(settings)["last_download_at"]
    with pytest.raises(SupabaseError):
        pull_supabase_snapshot(settings, "złe hasło", database)
    assert load_state(settings)["last_download_at"] == previous_download


def test_supabase_api_web_and_status(tmp_path, fake_supabase):
    settings = Settings(data_dir=tmp_path)
    app = create_app(settings)
    with TestClient(app) as client:
        status = client.get("/api/v1/supabase/status").json()
        assert status["configured"] is False
        assert status["connected"] is False

        bad = client.put(
            "/api/v1/supabase/config",
            json={"url": "http://remote.example", "anon_key": ANON_KEY},
        )
        assert bad.status_code == 400
        saved = client.put(
            "/api/v1/supabase/config",
            json={"url": "https://demo.supabase.co", "anon_key": ANON_KEY},
        )
        assert saved.status_code == 200
        assert saved.json()["configured"] is True

        logged_in = client.post(
            "/api/v1/supabase/login",
            json={"email": EMAIL, "password": PASSWORD},
        )
        assert logged_in.status_code == 200
        assert logged_in.json()["connected"] is True

        tested = client.post("/api/v1/supabase/test")
        assert tested.status_code == 200
        assert tested.json()["table_ready"] is True

        auto = client.put("/api/v1/supabase/auto", json={"enabled": False})
        assert auto.status_code == 200
        assert auto.json()["auto_sync"] is False
        client.put("/api/v1/supabase/auto", json={"enabled": True})

        client.post("/api/v1/demo")
        pushed = client.post(
            "/api/v1/supabase/push",
            json={"passphrase": "hasło chmury", "remember": True},
        )
        assert pushed.status_code == 200
        assert pushed.json()["ok"] is True
        status = client.get("/api/v1/supabase/status").json()
        assert status["last_upload_at"]
        assert status["passphrase_saved"] is True
        synced = client.post("/api/v1/supabase/sync")
        assert synced.status_code == 200
        assert synced.json()["action"] in {"noop", "pushed", "pulled"}
        forced_push = client.post(
            "/api/v1/supabase/sync",
            json={"mode": "push", "passphrase": "hasło chmury"},
        )
        assert forced_push.status_code == 200
        assert forced_push.json()["action"] == "pushed"
        forced_pull = client.post(
            "/api/v1/supabase/sync",
            json={"mode": "pull", "passphrase": "hasło chmury"},
        )
        assert forced_pull.status_code == 200
        assert forced_pull.json()["action"] == "pulled"

        page = client.get("/settings")
        assert page.status_code == 200
        for label in (
            "Supabase (chmura",
            "Zapisz konfigurację",
            "Zaloguj",
            "Synchronizuj",
            "Wymuś: wyślij lokalną bazę do chmury",
            "Wymuś: pobierz bazę z chmury",
            "Automatyczna synchronizacja po zmianach",
            "Zapomnij hasło",
            "Test połączenia",
        ):
            assert label in page.text
        assert "Wyślij kopię do Supabase" not in page.text
        assert "Pobierz kopię z Supabase" not in page.text
        assert ANON_KEY not in page.text

        forgot = client.delete("/api/v1/supabase/passphrase")
        assert forgot.status_code == 200
        assert forgot.json()["passphrase_saved"] is False
        logged_out = client.post("/api/v1/supabase/logout")
        assert logged_out.json()["connected"] is False


def test_supabase_users_are_isolated_and_api_pull_restores(tmp_path, fake_supabase):
    settings_a = Settings(data_dir=tmp_path / "user-a")
    settings_b = Settings(data_dir=tmp_path / "user-b")
    _seed_db(settings_a)
    db_b = _seed_db(settings_b)
    save_config(settings_a, "https://demo.supabase.co", ANON_KEY)
    save_config(settings_b, "https://demo.supabase.co", ANON_KEY)
    login_supabase(settings_a, EMAIL, PASSWORD)
    login_supabase(settings_b, EMAIL_2, PASSWORD_2)
    push_supabase_snapshot(settings_a, "hasło A")
    assert set(fake_supabase["tables"]["sts_snapshots"]) == {USER_ID}

    with pytest.raises(SupabaseError, match="Brak sejfu"):
        pull_supabase_snapshot(settings_b, "hasło A", db_b)
    push_supabase_snapshot(settings_b, "hasło B")
    assert set(fake_supabase["tables"]["sts_snapshots"]) == {USER_ID, USER_ID_2}
    assert set(fake_supabase["tables"]["sts_sync_meta"]) == {USER_ID, USER_ID_2}
    assert (
        fake_supabase["tables"]["sts_snapshots"][USER_ID]["sha256"]
        != fake_supabase["tables"]["sts_snapshots"][USER_ID_2]["sha256"]
    )

    # API pull restores the user's own snapshot after local mutation.
    settings_c = Settings(data_dir=tmp_path / "user-c")
    app = create_app(settings_c)
    with TestClient(app) as client:
        assert client.put(
            "/api/v1/supabase/config",
            json={"url": "https://demo.supabase.co", "anon_key": ANON_KEY},
        ).status_code == 200
        assert client.post(
            "/api/v1/supabase/login",
            json={"email": EMAIL, "password": PASSWORD},
        ).status_code == 200
        client.post("/api/v1/demo")
        pushed = client.post(
            "/api/v1/supabase/push", json={"passphrase": "hasło A"}
        )
        assert pushed.status_code == 200, pushed.text
        before = client.get("/api/v1/questions").json()["questions"]
        client.delete(f"/api/v1/questions/{before[0]['id']}")
        assert len(client.get("/api/v1/questions").json()["questions"]) == len(before) - 1
        pulled = client.post(
            "/api/v1/supabase/pull", json={"passphrase": "hasło A"}
        )
        assert pulled.status_code == 200, pulled.text
        assert pulled.json()["restored"] is True
        restored = client.get("/api/v1/questions").json()["questions"]
        assert [row["id"] for row in restored] == [row["id"] for row in before]
        assert client.get("/api/v1/supabase/status").json()["last_download_at"]

        # Web form login/push works too.
        client.post("/api/v1/supabase/logout")
        response = client.post(
            "/settings/supabase/login",
            data={"email": EMAIL, "password": PASSWORD},
            follow_redirects=False,
        )
        assert response.status_code == 303
        assert client.get("/api/v1/supabase/status").json()["connected"] is True
        response = client.post(
            "/settings/supabase/sync",
            data={"mode": "push", "passphrase": "hasło A", "remember": "on"},
            follow_redirects=False,
        )
        assert response.status_code == 303
        assert client.get("/api/v1/supabase/status").json()["last_upload_at"]
        response = client.post(
            "/settings/supabase/logout", follow_redirects=False
        )
        assert response.status_code == 303
        assert client.get("/api/v1/supabase/status").json()["connected"] is False


def test_supabase_migration_has_rls_and_no_service_role():
    root = Path(__file__).resolve().parents[1]
    sql = (root / "supabase" / "migrations" / "20261216000000_simpletestsuite.sql").read_text()
    assert "enable row level security" in sql
    assert "auth.uid()" in sql
    assert "to authenticated" in sql
    assert "revoke all" in sql and "from anon" in sql
    assert "to service_role" not in sql


def test_supabase_remembers_passphrase_securely(tmp_path, fake_supabase):
    settings = Settings(data_dir=tmp_path)
    database = _seed_db(settings)
    save_config(settings, "https://demo.supabase.co", ANON_KEY)
    login_supabase(settings, EMAIL, PASSWORD)

    pushed = push_supabase_snapshot(settings, "hasło chmury", remember=True)
    assert pushed["passphrase_saved"] is True
    secrets_file = tmp_path / "supabase-secrets.json"
    assert secrets_file.is_file()
    assert secrets_file.stat().st_mode & 0o777 == 0o600
    assert supabase_status(settings)["passphrase_saved"] is True

    with database.session() as session:
        session.delete(session.scalar(select(Question)))
        session.commit()
    pulled = pull_supabase_snapshot(settings, "", database)
    assert pulled["restored"] is True
    with database.session() as session:
        assert session.scalar(select(Question)) is not None

    forgot = forget_supabase_passphrase(settings)
    assert forgot["passphrase_saved"] is False
    assert not secrets_file.exists()
    with pytest.raises(SupabaseError, match="hasło"):
        push_supabase_snapshot(settings, "")


def test_supabase_auto_sync_pushes_pulls_and_reports_conflicts(tmp_path, fake_supabase):
    settings_a = Settings(data_dir=tmp_path / "device-a")
    db_a = _seed_db(settings_a)
    settings_b = Settings(data_dir=tmp_path / "device-b")
    settings_b.ensure_dirs()
    db_b = open_database(settings_b.db_path)

    for settings in (settings_a, settings_b):
        save_config(settings, "https://demo.supabase.co", ANON_KEY)
        login_supabase(settings, EMAIL, PASSWORD)
    remember_supabase_passphrase(settings_a, "hasło auto")
    remember_supabase_passphrase(settings_b, "hasło auto")
    configure_auto_sync(settings_a, enabled=True)
    configure_auto_sync(settings_b, enabled=True)

    initial = auto_sync_once(settings_a, db_a, force=True)
    assert initial["action"] == "pushed"

    # Device B is empty and has no sync history -> pulls automatically.
    initial_b = auto_sync_once(settings_b, db_b, force=True)
    assert initial_b["action"] == "pulled"
    with db_b.session() as session:
        assert len(list(session.scalars(select(Question)))) == 1

    # Local change on A pushes automatically; unchanged B pulls it.
    with db_a.session() as session:
        question = Question(text="Drugie pytanie", points=1.0)
        question.answers = [
            Answer(text="A", is_correct=True, position=0),
            Answer(text="B", is_correct=False, position=1),
        ]
        session.add(question)
        session.commit()
    pushed = auto_sync_once(settings_a, db_a, force=False)
    assert pushed["action"] == "pushed"
    pulled = auto_sync_once(settings_b, db_b, force=False)
    assert pulled["action"] == "pulled"
    with db_b.session() as session:
        assert len(list(session.scalars(select(Question)))) == 2

    # Remote change on B pulls onto A when A stayed unchanged.
    with db_b.session() as session:
        question = Question(text="Trzecie pytanie", points=1.0)
        question.answers = [
            Answer(text="A", is_correct=True, position=0),
            Answer(text="B", is_correct=False, position=1),
        ]
        session.add(question)
        session.commit()
    assert auto_sync_once(settings_b, db_b, force=False)["action"] == "pushed"
    assert auto_sync_once(settings_a, db_a, force=False)["action"] == "pulled"
    with db_a.session() as session:
        assert len(list(session.scalars(select(Question)))) == 3

    # Changes on both sides: the newer snapshot wins (remote timestamp newer).
    with db_a.session() as session:
        question = Question(text="Czwarte pytanie", points=1.0)
        question.answers = [
            Answer(text="A", is_correct=True, position=0),
            Answer(text="B", is_correct=False, position=1),
        ]
        session.add(question)
        session.commit()
    with db_b.session() as session:
        session.add(Student(first_name="Nowy", last_name="Uczeń", external_id="NEW-1"))
        session.commit()
    assert auto_sync_once(settings_a, db_a, force=False)["action"] == "pushed"
    fake_supabase["tables"]["sts_snapshots"][USER_ID]["updated_at"] = (
        "2999-01-01T00:00:00+00:00"
    )
    resolved = auto_sync_once(settings_b, db_b, force=False)
    assert resolved["action"] == "pulled"
    assert resolved["conflict_resolved"] == "remote_newer"
    assert Path(resolved["safety_backup"]).is_file()
    with db_b.session() as session:
        assert len(list(session.scalars(select(Question)))) == 4
        assert session.scalar(select(Student).where(Student.external_id == "NEW-1")) is None

    # Local newer timestamp wins the other way and pushes the local snapshot.
    with db_b.session() as session:
        session.add(Student(first_name="Lokalny", last_name="Nowszy", external_id="NEW-2"))
        session.commit()
    with db_a.session() as session:
        question = Question(text="Piąte pytanie", points=1.0)
        question.answers = [
            Answer(text="A", is_correct=True, position=0),
            Answer(text="B", is_correct=False, position=1),
        ]
        session.add(question)
        session.commit()
    assert auto_sync_once(settings_a, db_a, force=False)["action"] == "pushed"
    fake_supabase["tables"]["sts_snapshots"][USER_ID]["updated_at"] = (
        "2000-01-01T00:00:00+00:00"
    )
    resolved_local = auto_sync_once(settings_b, db_b, force=False)
    assert resolved_local["action"] == "pushed"
    assert resolved_local["conflict_resolved"] == "local_newer"
    assert fake_supabase["tables"]["sts_snapshots"][USER_ID]["sha256"] == resolved_local["sha256"]
    with db_b.session() as session:
        assert len(list(session.scalars(select(Question)))) == 4
        assert session.scalar(select(Student).where(Student.external_id == "NEW-2")) is not None

    # Disabled auto-sync is skipped by the background loop path.
    configure_auto_sync(settings_b, enabled=False)
    assert auto_sync_once(settings_b, db_b, force=False)["reason"] == "disabled"


def test_database_commit_wakes_auto_sync_event(tmp_path):
    settings = Settings(data_dir=tmp_path)
    database = open_database(settings.db_path)
    try:
        wake = threading.Event()
        database.change_event = wake
        with database.session() as session:
            session.add(Student(first_name="Event", last_name="Test", external_id="EV-1"))
            session.commit()
        assert wake.is_set()
    finally:
        database.dispose()


def test_event_driven_worker_and_sync_on_exit(tmp_path, fake_supabase):
    settings = Settings(data_dir=tmp_path)
    database = _seed_db(settings)
    save_config(settings, "https://demo.supabase.co", ANON_KEY)
    login_supabase(settings, EMAIL, PASSWORD)
    remember_supabase_passphrase(settings, "hasło event")
    configure_auto_sync(settings, enabled=True)

    wake = threading.Event()
    stop = threading.Event()
    worker = threading.Thread(
        target=auto_sync_worker,
        args=(settings, database, wake, stop),
        kwargs={"debounce_seconds": 0.01},
        daemon=True,
    )
    worker.start()
    try:
        deadline = time.time() + 3
        while time.time() < deadline and not fake_supabase["tables"]["sts_snapshots"]:
            time.sleep(0.02)
        assert fake_supabase["tables"]["sts_snapshots"]
        first_sha = fake_supabase["tables"]["sts_snapshots"][USER_ID]["sha256"]

        # A committed database change wakes the worker and triggers a push.
        with database.session() as session:
            session.add(Student(first_name="Nowy", last_name="Event", external_id="EV-2"))
            session.commit()
        wake.set()
        deadline = time.time() + 3
        while time.time() < deadline:
            current = fake_supabase["tables"]["sts_snapshots"][USER_ID]["sha256"]
            if current != first_sha:
                break
            time.sleep(0.02)
        assert fake_supabase["tables"]["sts_snapshots"][USER_ID]["sha256"] != first_sha
    finally:
        stop.set()
        wake.set()
        worker.join(timeout=3)
        assert not worker.is_alive()

    # Changes made after the worker stopped are flushed on application exit.
    before_exit = fake_supabase["tables"]["sts_snapshots"][USER_ID]["sha256"]
    with database.session() as session:
        session.add(Student(first_name="Exit", last_name="Flush", external_id="EV-3"))
        session.commit()
    flushed = final_supabase_sync(settings, database)
    assert flushed["action"] == "pushed"
    assert fake_supabase["tables"]["sts_snapshots"][USER_ID]["sha256"] != before_exit
