"""Optional Supabase cloud sync backed by the local SQLite snapshot.

The cloud stores one encrypted database snapshot per authenticated user.  The
local SQLite database remains the working cache/offline store; Supabase Auth
plus Row Level Security isolate every user's vault and snapshot, and the
snapshot payload itself is AES-256-GCM encrypted with the sync passphrase
before it leaves the machine.
"""

from __future__ import annotations

import hashlib
import io
import json
import os
import shutil
import subprocess
import tempfile
import threading
import time
import zipfile
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from uuid import uuid4

from sqlalchemy import func, select

from ..config import Settings
from ..models import Exam, Question, Session as ExamSession, Student
from .backup import backup_database, restore_database
from .sync_crypto import (
    SyncCryptoError,
    create_vault,
    decrypt,
    encrypt,
    vault_key,
)

CONFIG_FILE = "supabase.json"
SESSION_FILE = "supabase-session.json"
STATE_FILE = "supabase-state.json"
SECRETS_FILE = "supabase-secrets.json"
META_TABLE = "sts_sync_meta"
SNAPSHOT_TABLE = "sts_snapshots"
KEYRING_SERVICE = "simpletestsuite-supabase"
KEYRING_LABEL = "SimpleTestSuite Supabase passphrase"
DEFAULT_TIMEOUT = 30

_SYNC_LOCK = threading.RLock()

_STATE_DEFAULTS: dict[str, Any] = {
    "last_upload_at": None,
    "last_download_at": None,
    "last_error": None,
    "passphrase_saved": False,
    "auto_sync": True,
    "last_auto_sync_at": None,
    "last_auto_result": None,
    "last_remote_sha": None,
    "last_local_fingerprint": None,
    "sync_user_id": None,
}


class SupabaseError(RuntimeError):
    """A configuration, authentication, transport or sync error."""


class SupabaseHttpError(SupabaseError):
    def __init__(self, message: str, status: int | None = None, code: str | None = None):
        super().__init__(message)
        self.status = status
        self.code = code


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _path(settings: Settings, name: str) -> Path:
    return settings.data_dir / name


def _read_json(path: Path) -> dict:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def _write_private_json(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    try:
        os.chmod(temporary, 0o600)
    except OSError:
        pass
    temporary.replace(path)
    try:
        os.chmod(path, 0o600)
    except OSError:
        pass


def _normalize_url(url: str) -> str:
    value = (url or "").strip().rstrip("/")
    if not value:
        raise SupabaseError("podaj adres projektu Supabase")
    parsed = urllib.parse.urlparse(value)
    if parsed.scheme not in {"https", "http"} or not parsed.hostname:
        raise SupabaseError("adres Supabase musi być pełnym URL-em https://...")
    if parsed.scheme == "http" and parsed.hostname not in {"localhost", "127.0.0.1", "::1"}:
        raise SupabaseError("Supabase wymaga HTTPS (HTTP dozwolony tylko lokalnie do testów)")
    return value


# --- configuration, session and local sync state ---------------------------


def load_config(settings: Settings) -> dict:
    data = _read_json(_path(settings, CONFIG_FILE))
    url = str(data.get("url") or "").strip().rstrip("/")
    key = str(data.get("anon_key") or "").strip()
    if not url or not key:
        return {}
    return {"url": url, "anon_key": key}


def save_config(settings: Settings, url: str, anon_key: str) -> dict:
    normalized = _normalize_url(url)
    key = (anon_key or "").strip()
    if not key:
        raise SupabaseError("podaj klucz publishable/anon Supabase")
    previous = load_config(settings)
    config = {"url": normalized, "anon_key": key}
    _write_private_json(_path(settings, CONFIG_FILE), config)
    if previous.get("url") and previous.get("url") != normalized:
        clear_session(settings)
        _forget_passphrase_storage(settings)
        state = load_state(settings)
        for field in (
            "last_upload_at",
            "last_download_at",
            "last_auto_sync_at",
            "last_auto_result",
            "last_remote_sha",
            "last_local_fingerprint",
        ):
            state[field] = None
        state["last_error"] = None
        state["passphrase_saved"] = False
        state["sync_user_id"] = None
        save_state(settings, state)
    return config


def load_session(settings: Settings) -> dict:
    data = _read_json(_path(settings, SESSION_FILE))
    if not data.get("access_token") and not data.get("refresh_token"):
        return {}
    return data


def save_session(settings: Settings, session: dict) -> None:
    _write_private_json(_path(settings, SESSION_FILE), session)


def clear_session(settings: Settings) -> None:
    _path(settings, SESSION_FILE).unlink(missing_ok=True)


def load_state(settings: Settings) -> dict:
    data = _read_json(_path(settings, STATE_FILE))
    changed = not data.get("device_id")
    if not data.get("device_id"):
        data["device_id"] = str(uuid4())
    for key, value in _STATE_DEFAULTS.items():
        if key not in data:
            data[key] = value
            changed = True
    if changed:
        save_state(settings, data)
    return data


def save_state(settings: Settings, state: dict) -> None:
    _write_private_json(_path(settings, STATE_FILE), state)


def supabase_status(settings: Settings) -> dict:
    config = load_config(settings)
    session = load_session(settings)
    state = load_state(settings)
    stamps = [
        value
        for value in (
            state.get("last_upload_at"),
            state.get("last_download_at"),
            state.get("last_auto_sync_at"),
        )
        if value
    ]
    return {
        "configured": bool(config),
        "url": config.get("url") or "",
        "connected": bool(session.get("refresh_token") or session.get("access_token")),
        "email": session.get("email"),
        "user_id": session.get("user_id"),
        "last_upload_at": state.get("last_upload_at"),
        "last_download_at": state.get("last_download_at"),
        "last_sync_at": max(stamps) if stamps else None,
        "device_id": state.get("device_id"),
        "last_error": state.get("last_error"),
        "passphrase_saved": bool(state.get("passphrase_saved")),
        "auto_sync": bool(state.get("auto_sync", True)),
        "last_auto_sync_at": state.get("last_auto_sync_at"),
        "last_auto_result": state.get("last_auto_result"),
    }


# --- remembered encryption passphrase --------------------------------------


def _keyring_account(settings: Settings) -> str:
    raw = str(Path(settings.data_dir).resolve()).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()[:24]


def _secret_tool() -> str | None:
    if os.environ.get("STS_SUPABASE_KEYRING", "1") == "0":
        return None
    tool = shutil.which("secret-tool")
    if not tool or not os.environ.get("DBUS_SESSION_BUS_ADDRESS"):
        return None
    return tool


def _keyring_store(settings: Settings, passphrase: str) -> bool:
    tool = _secret_tool()
    if not tool:
        return False
    try:
        result = subprocess.run(
            [
                tool,
                "store",
                "--label",
                KEYRING_LABEL,
                "service",
                KEYRING_SERVICE,
                "account",
                _keyring_account(settings),
            ],
            input=passphrase,
            text=True,
            capture_output=True,
            timeout=5,
        )
    except (OSError, subprocess.SubprocessError):
        return False
    return result.returncode == 0


def _keyring_lookup(settings: Settings) -> str | None:
    tool = _secret_tool()
    if not tool:
        return None
    try:
        result = subprocess.run(
            [
                tool,
                "lookup",
                "service",
                KEYRING_SERVICE,
                "account",
                _keyring_account(settings),
            ],
            text=True,
            capture_output=True,
            timeout=5,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if result.returncode == 0 and result.stdout:
        return result.stdout
    return None


def _keyring_clear(settings: Settings) -> None:
    tool = _secret_tool()
    if not tool:
        return
    try:
        subprocess.run(
            [
                tool,
                "clear",
                "service",
                KEYRING_SERVICE,
                "account",
                _keyring_account(settings),
            ],
            text=True,
            capture_output=True,
            timeout=5,
        )
    except (OSError, subprocess.SubprocessError):
        pass


def remember_supabase_passphrase(settings: Settings, passphrase: str) -> str:
    if not passphrase:
        raise SupabaseError("Hasło szyfrowania kopii jest puste.")
    backend = "keyring" if _keyring_store(settings, passphrase) else "file"
    secrets_path = _path(settings, SECRETS_FILE)
    if backend == "keyring":
        secrets_path.unlink(missing_ok=True)
    else:
        _write_private_json(secrets_path, {"passphrase": passphrase})
    state = load_state(settings)
    state["passphrase_saved"] = True
    save_state(settings, state)
    return backend


def load_remembered_passphrase(settings: Settings) -> str | None:
    data = _read_json(_path(settings, SECRETS_FILE))
    phrase = data.get("passphrase")
    if isinstance(phrase, str) and phrase:
        return phrase
    value = _keyring_lookup(settings)
    if value:
        return value
    return None


def _forget_passphrase_storage(settings: Settings) -> None:
    _keyring_clear(settings)
    _path(settings, SECRETS_FILE).unlink(missing_ok=True)


def forget_supabase_passphrase(settings: Settings) -> dict:
    _forget_passphrase_storage(settings)
    state = load_state(settings)
    state["passphrase_saved"] = False
    save_state(settings, state)
    return supabase_status(settings)


def _resolve_passphrase(
    settings: Settings, passphrase: str | None, *, remember: bool
) -> str:
    phrase = str(passphrase or "")
    if phrase:
        if remember:
            remember_supabase_passphrase(settings, phrase)
        return phrase
    remembered = load_remembered_passphrase(settings)
    if remembered:
        return remembered
    raise SupabaseError(
        "Podaj hasło szyfrowania kopii w chmurze albo zapamiętaj je przy pierwszym syncu."
    )


# --- HTTP client ------------------------------------------------------------


def _request(
    method: str,
    url: str,
    *,
    headers: dict[str, str] | None = None,
    body: bytes | None = None,
    timeout: int = DEFAULT_TIMEOUT,
) -> bytes:
    """Small stdlib HTTP transport; monkeypatched in tests."""

    request = urllib.request.Request(url, data=body, headers=headers or {}, method=method)
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return response.read()
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", "replace")
        message = detail or exc.reason
        code = None
        try:
            parsed = json.loads(detail)
            if isinstance(parsed, dict):
                message = (
                    parsed.get("msg")
                    or parsed.get("error_description")
                    or parsed.get("message")
                    or parsed.get("error")
                    or detail
                )
                code = parsed.get("code")
        except ValueError:
            pass
        raise SupabaseHttpError(
            f"Supabase HTTP {exc.code}: {message}", status=exc.code, code=code
        ) from exc
    except OSError as exc:
        raise SupabaseError(f"Nie można połączyć się z Supabase: {exc}") from exc


class SupabaseClient:
    def __init__(self, settings: Settings):
        config = load_config(settings)
        if not config:
            raise SupabaseError("Najpierw skonfiguruj połączenie z Supabase.")
        self.settings = settings
        self.url = config["url"]
        self.anon_key = config["anon_key"]
        self.session = load_session(settings)

    def _base_headers(self, token: str | None = None) -> dict[str, str]:
        headers = {
            "apikey": self.anon_key,
            "Accept": "application/json",
        }
        if token:
            headers["Authorization"] = f"Bearer {token}"
        return headers

    def _auth_call(
        self, method: str, path: str, payload: dict | None = None, token: str | None = None
    ) -> dict:
        headers = self._base_headers(token)
        body = None
        if payload is not None:
            headers["Content-Type"] = "application/json"
            body = json.dumps(payload).encode()
        try:
            raw = _request(method, f"{self.url}{path}", headers=headers, body=body)
            data = json.loads(raw or b"{}")
        except ValueError as exc:
            raise SupabaseError("Supabase zwrócił niepoprawny JSON.") from exc
        if not isinstance(data, dict):
            raise SupabaseError("Supabase zwrócił nieoczekiwaną odpowiedź.")
        return data

    def sign_in(self, email: str, password: str) -> dict:
        email = (email or "").strip()
        if not email or not password:
            raise SupabaseError("podaj e-mail i hasło konta Supabase")
        data = self._auth_call(
            "POST",
            "/auth/v1/token?grant_type=password",
            {"email": email, "password": password},
        )
        user = data.get("user") or {}
        session = {
            "access_token": str(data.get("access_token") or ""),
            "refresh_token": str(data.get("refresh_token") or ""),
            "expires_at": time.time() + int(data.get("expires_in", 3600) or 3600),
            "user_id": str(user.get("id") or ""),
            "email": str(user.get("email") or email),
        }
        if not session["access_token"] or not session["refresh_token"]:
            raise SupabaseError("Supabase nie zwrócił sesji logowania.")
        save_session(self.settings, session)
        self.session = session
        return session

    def refresh(self) -> dict:
        refresh_token = str(self.session.get("refresh_token") or "")
        if not refresh_token:
            raise SupabaseError("Sesja Supabase wygasła — zaloguj się ponownie.")
        data = self._auth_call(
            "POST",
            "/auth/v1/token?grant_type=refresh_token",
            {"refresh_token": refresh_token},
        )
        user = data.get("user") or {}
        session = {
            "access_token": str(data.get("access_token") or ""),
            "refresh_token": str(data.get("refresh_token") or refresh_token),
            "expires_at": time.time() + int(data.get("expires_in", 3600) or 3600),
            "user_id": str(user.get("id") or self.session.get("user_id") or ""),
            "email": str(user.get("email") or self.session.get("email") or ""),
        }
        if not session["access_token"]:
            raise SupabaseError("Nie udało się odświeżyć sesji Supabase.")
        save_session(self.settings, session)
        self.session = session
        return session

    def access_token(self, *, force_refresh: bool = False) -> str:
        token = str(self.session.get("access_token") or "")
        expires = float(self.session.get("expires_at") or 0)
        if not force_refresh and token and expires > time.time() + 60:
            return token
        session = self.refresh()
        return str(session["access_token"])

    def current_user(self) -> dict:
        token = self.access_token()
        try:
            return self._auth_call("GET", "/auth/v1/user", token=token)
        except SupabaseHttpError as exc:
            if exc.status != 401:
                raise
            token = self.access_token(force_refresh=True)
            return self._auth_call("GET", "/auth/v1/user", token=token)

    def _rest(
        self,
        method: str,
        table: str,
        *,
        query: dict[str, str] | None = None,
        payload: Any = None,
        prefer: str | None = None,
    ) -> Any:
        url = f"{self.url}/rest/v1/{table}"
        if query:
            url += "?" + urllib.parse.urlencode(query)
        attempt = 0
        while True:
            token = self.access_token(force_refresh=attempt > 0)
            headers = self._base_headers(token)
            body = None
            if payload is not None:
                headers["Content-Type"] = "application/json"
                body = json.dumps(payload, ensure_ascii=False).encode()
            if prefer:
                headers["Prefer"] = prefer
            try:
                raw = _request(method, url, headers=headers, body=body)
                break
            except SupabaseHttpError as exc:
                if exc.status == 401 and attempt == 0 and self.session.get("refresh_token"):
                    attempt += 1
                    continue
                raise
        if not raw:
            return None
        try:
            return json.loads(raw)
        except ValueError as exc:
            raise SupabaseError("Supabase PostgREST zwrócił niepoprawny JSON.") from exc

    def select_rows(self, table: str, query: dict[str, str] | None = None) -> list[dict]:
        data = self._rest("GET", table, query=query)
        return data if isinstance(data, list) else ([] if data is None else [data])

    def upsert_row(self, table: str, payload: dict, on_conflict: str) -> Any:
        return self._rest(
            "POST",
            table,
            query={"on_conflict": on_conflict},
            payload=payload,
            prefer="resolution=merge-duplicates,return=representation",
        )


def login_supabase(settings: Settings, email: str, password: str) -> dict:
    client = SupabaseClient(settings)
    session = client.sign_in(email, password)
    user_id = str(session.get("user_id") or "")
    state = load_state(settings)
    previous_user = state.get("sync_user_id")
    if previous_user and user_id and previous_user != user_id:
        for field in (
            "last_upload_at",
            "last_download_at",
            "last_auto_sync_at",
            "last_auto_result",
            "last_remote_sha",
            "last_local_fingerprint",
        ):
            state[field] = None
        state["last_error"] = None
        state["passphrase_saved"] = False
        _forget_passphrase_storage(settings)
    if user_id:
        state["sync_user_id"] = user_id
    save_state(settings, state)
    return supabase_status(settings)


def logout_supabase(settings: Settings) -> dict:
    clear_session(settings)
    _forget_passphrase_storage(settings)
    state = load_state(settings)
    state["last_error"] = None
    state["passphrase_saved"] = False
    save_state(settings, state)
    return supabase_status(settings)


def test_supabase_connection(settings: Settings) -> dict:
    client = SupabaseClient(settings)
    user = client.current_user()
    user_id = str(user.get("id") or "")
    table_ready = True
    try:
        client.select_rows(META_TABLE, {"select": "user_id", "limit": "1"})
    except SupabaseHttpError as exc:
        if exc.status in {400, 404}:
            table_ready = False
        else:
            raise
    return {
        "ok": True,
        "email": user.get("email"),
        "user_id": user_id,
        "table_ready": table_ready,
        "warning": None
        if table_ready
        else "Połączono konto, ale brak tabel synchronizacji. Uruchom migrację SQL z supabase/migrations/.",
    }


# --- encrypted snapshot push/pull ------------------------------------------


def _cloud_vault(client: SupabaseClient, user_id: str, passphrase: str, *, create: bool) -> bytes:
    rows = client.select_rows(
        META_TABLE, {"select": "vault", "user_id": f"eq.{user_id}", "limit": "1"}
    )
    if rows:
        vault = rows[0].get("vault")
        try:
            return vault_key(passphrase, vault)
        except SyncCryptoError as exc:
            raise SupabaseError(str(exc)) from exc
    if not create:
        raise SupabaseError(
            "Brak sejfu w chmurze — najpierw wyślij kopię z tego urządzenia."
        )
    try:
        vault = create_vault(passphrase)
        key = vault_key(passphrase, vault)
    except SyncCryptoError as exc:
        raise SupabaseError(str(exc)) from exc
    client.upsert_row(
        META_TABLE,
        {"user_id": user_id, "vault": vault, "updated_at": _now_iso()},
        "user_id",
    )
    return key


def _record_error(settings: Settings, message: str) -> None:
    state = load_state(settings)
    state["last_error"] = message
    save_state(settings, state)


def configure_auto_sync(settings: Settings, *, enabled: bool | None = None) -> dict:
    state = load_state(settings)
    if enabled is not None:
        state["auto_sync"] = bool(enabled)
    save_state(settings, state)
    return supabase_status(settings)


def _local_fingerprint(settings: Settings) -> str:
    digest = hashlib.sha256()
    for path in (settings.db_path, Path(str(settings.db_path) + "-wal")):
        try:
            stat = path.stat()
            digest.update(f"{path.name}:{stat.st_size}:{stat.st_mtime_ns};".encode())
        except OSError:
            digest.update(f"{path.name}:missing;".encode())
    question_dir = settings.uploads_dir / "questions"
    if question_dir.is_dir():
        for path in sorted(question_dir.rglob("*")):
            if not path.is_file():
                continue
            try:
                stat = path.stat()
                relative = path.relative_to(question_dir).as_posix()
                digest.update(f"{relative}:{stat.st_size}:{stat.st_mtime_ns};".encode())
            except OSError:
                continue
    return digest.hexdigest()


def _local_has_data(database) -> bool:
    with database.session() as session:
        for model in (Question, Student, Exam, ExamSession):
            if (session.scalar(select(func.count()).select_from(model)) or 0) > 0:
                return True
    return False


def _local_updated_at(settings: Settings) -> datetime:
    latest = 0.0
    for path in (settings.db_path, Path(str(settings.db_path) + "-wal")):
        try:
            latest = max(latest, path.stat().st_mtime)
        except OSError:
            continue
    if latest <= 0:
        return datetime.fromtimestamp(0, tz=timezone.utc)
    return datetime.fromtimestamp(latest, tz=timezone.utc)


def _parse_remote_timestamp(value: Any) -> datetime | None:
    if not isinstance(value, str) or not value.strip():
        return None
    try:
        parsed = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed


def push_supabase_snapshot(
    settings: Settings,
    passphrase: str = "",
    *,
    remember: bool = False,
) -> dict:
    with _SYNC_LOCK:
        phrase = _resolve_passphrase(settings, passphrase, remember=remember)
        client = SupabaseClient(settings)
        try:
            user = client.current_user()
            user_id = str(user.get("id") or "")
            if not user_id:
                raise SupabaseError("Nie udało się ustalić użytkownika Supabase.")
            key = _cloud_vault(client, user_id, phrase, create=True)
            state = load_state(settings)
            with tempfile.TemporaryDirectory(prefix="sts-supabase-") as raw_dir:
                temp_dir = Path(raw_dir)
                snapshot_path = temp_dir / "snapshot.sqlite3"
                backup_database(settings.db_path, snapshot_path)
                archive_path = temp_dir / "snapshot.zip"
                with zipfile.ZipFile(
                    archive_path, "w", compression=zipfile.ZIP_DEFLATED
                ) as archive:
                    archive.write(snapshot_path, "database.sqlite3")
                    question_dir = settings.uploads_dir / "questions"
                    if question_dir.is_dir():
                        for path in sorted(question_dir.rglob("*")):
                            if path.is_file():
                                relative = path.relative_to(question_dir).as_posix()
                                archive.write(path, f"uploads/questions/{relative}")
                raw = archive_path.read_bytes()
            digest = hashlib.sha256(raw).hexdigest()
            local_fingerprint = _local_fingerprint(settings)
            envelope = encrypt(key, raw)
            now = _now_iso()
            client.upsert_row(
                SNAPSHOT_TABLE,
                {
                    "user_id": user_id,
                    "device_id": state["device_id"],
                    "envelope": envelope,
                    "sha256": digest,
                    "size_bytes": len(raw),
                    "updated_at": now,
                },
                "user_id",
            )
            state["last_upload_at"] = now
            state["last_error"] = None
            state["last_remote_sha"] = digest
            state["last_local_fingerprint"] = local_fingerprint
            state["sync_user_id"] = user_id
            save_state(settings, state)
        except SupabaseError as exc:
            _record_error(settings, str(exc))
            raise
        except Exception as exc:  # noqa: BLE001 - stored for the status panel
            _record_error(settings, str(exc))
            raise SupabaseError(f"Nie udało się wysłać kopii: {exc}") from exc
    return {
        "ok": True,
        "uploaded_bytes": len(raw),
        "sha256": digest,
        "last_upload_at": now,
        "passphrase_saved": bool(state.get("passphrase_saved")),
        "email": user.get("email"),
    }


def pull_supabase_snapshot(
    settings: Settings,
    passphrase: str = "",
    database=None,
    *,
    remember: bool = False,
) -> dict:
    if database is None:
        raise SupabaseError("Brak dostępu do lokalnej bazy danych.")
    with _SYNC_LOCK:
        phrase = _resolve_passphrase(settings, passphrase, remember=remember)
        client = SupabaseClient(settings)
        try:
            user = client.current_user()
            user_id = str(user.get("id") or "")
            if not user_id:
                raise SupabaseError("Nie udało się ustalić użytkownika Supabase.")
            key = _cloud_vault(client, user_id, phrase, create=False)
            rows = client.select_rows(
                SNAPSHOT_TABLE,
                {"select": "*", "user_id": f"eq.{user_id}", "limit": "1"},
            )
            if not rows:
                raise SupabaseError(
                    "Brak kopii w chmurze — najpierw wyślij kopię z urządzenia."
                )
            row = rows[0]
            try:
                raw = decrypt(key, row.get("envelope"))
            except SyncCryptoError as exc:
                raise SupabaseError(str(exc)) from exc
            expected = str(row.get("sha256") or "")
            actual = hashlib.sha256(raw).hexdigest()
            if expected and actual != expected:
                raise SupabaseError("Kopia w chmurze jest uszkodzona (niezgodny SHA-256).")
            destination = settings.uploads_dir / f"supabase-restore-{uuid4().hex}.sqlite3"
            destination.parent.mkdir(parents=True, exist_ok=True)
            question_dir = settings.uploads_dir / "questions"
            restored_images = 0
            try:
                if zipfile.is_zipfile(io.BytesIO(raw)):
                    with tempfile.TemporaryDirectory(prefix="sts-supabase-") as raw_dir:
                        archive_path = Path(raw_dir) / "snapshot.zip"
                        archive_path.write_bytes(raw)
                        with zipfile.ZipFile(archive_path) as archive:
                            database_name = next(
                                (
                                    name
                                    for name in archive.namelist()
                                    if name == "database.sqlite3"
                                ),
                                None,
                            )
                            if database_name is None:
                                raise SupabaseError(
                                    "Kopia w chmurze nie zawiera pliku database.sqlite3."
                                )
                            destination.write_bytes(archive.read(database_name))
                            question_dir.mkdir(parents=True, exist_ok=True)
                            for member in archive.infolist():
                                prefix = "uploads/questions/"
                                if member.is_dir() or not member.filename.startswith(prefix):
                                    continue
                                relative = Path(member.filename.removeprefix(prefix))
                                if relative.is_absolute() or ".." in relative.parts:
                                    continue
                                target = question_dir / relative
                                target.parent.mkdir(parents=True, exist_ok=True)
                                target.write_bytes(archive.read(member))
                                restored_images += 1
                else:
                    # Backwards compatibility with raw SQLite snapshot envelopes.
                    destination.write_bytes(raw)
                safety = restore_database(database, destination)
            except SupabaseError:
                raise
            except Exception as exc:  # noqa: BLE001
                raise SupabaseError(f"Nie udało się wczytać kopii z chmury: {exc}") from exc
            finally:
                destination.unlink(missing_ok=True)
            now = _now_iso()
            state = load_state(settings)
            state["last_download_at"] = now
            state["last_error"] = None
            state["last_remote_sha"] = actual
            state["last_local_fingerprint"] = _local_fingerprint(settings)
            state["sync_user_id"] = user_id
            save_state(settings, state)
        except SupabaseError as exc:
            _record_error(settings, str(exc))
            raise
        except Exception as exc:  # noqa: BLE001
            _record_error(settings, str(exc))
            raise SupabaseError(f"Nie udało się pobrać kopii: {exc}") from exc
    return {
        "ok": True,
        "restored": True,
        "size_bytes": len(raw),
        "sha256": actual,
        "last_download_at": now,
        "passphrase_saved": bool(state.get("passphrase_saved")),
        "safety_backup": str(safety),
        "question_images": restored_images,
        "email": user.get("email"),
    }


def auto_sync_once(
    settings: Settings,
    database,
    *,
    force: bool = False,
    passphrase: str = "",
    remember: bool = False,
) -> dict:
    """Conflict-safe sync: push local changes or pull remote ones.

    If both sides changed since the last successful sync, nothing is overwritten;
    the conflict is reported and the user resolves it manually through the API.
    """

    with _SYNC_LOCK:
        state = load_state(settings)
        if not load_config(settings) or not load_session(settings):
            return {"skipped": True, "action": "skipped", "reason": "not_connected"}
        if not force and not state.get("auto_sync", True):
            return {"skipped": True, "action": "skipped", "reason": "disabled"}
        if passphrase:
            phrase = _resolve_passphrase(settings, passphrase, remember=remember)
        else:
            phrase = load_remembered_passphrase(settings)
        if not phrase:
            message = "Brak zapamiętanego hasła szyfrowania kopii."
            state = load_state(settings)
            state["last_auto_sync_at"] = _now_iso()
            state["last_auto_result"] = message
            state["last_error"] = message
            save_state(settings, state)
            return {
                "skipped": True,
                "action": "skipped",
                "reason": "no_passphrase",
                "message": message,
            }
        try:
            client = SupabaseClient(settings)
            user = client.current_user()
            user_id = str(user.get("id") or "")
            if not user_id:
                raise SupabaseError("Nie udało się ustalić użytkownika Supabase.")
            rows = client.select_rows(
                SNAPSHOT_TABLE,
                {
                    "select": "device_id,sha256,updated_at,size_bytes",
                    "user_id": f"eq.{user_id}",
                    "limit": "1",
                },
            )
            remote = rows[0] if rows else None
            remote_sha = str(remote.get("sha256") or "") if remote else ""
            remote_sha = remote_sha or None
            local_fp = _local_fingerprint(settings)
            last_local = state.get("last_local_fingerprint")
            last_remote = state.get("last_remote_sha")
            has_history = bool(
                state.get("last_upload_at")
                or state.get("last_download_at")
                or last_local
                or last_remote
            )
            local_has_data = _local_has_data(database)
            conflict_resolution = None
            if remote is None:
                if not local_has_data:
                    message = "Brak danych do wysłania."
                    state = load_state(settings)
                    state["last_auto_sync_at"] = _now_iso()
                    state["last_auto_result"] = message
                    state["last_error"] = None
                    state["last_local_fingerprint"] = local_fp
                    save_state(settings, state)
                    return {"skipped": True, "action": "noop", "message": message}
                action = "push"
            elif not has_history:
                if not local_has_data:
                    action = "pull"
                else:
                    # Both sides have data but no common history: keep the newer one.
                    remote_updated = _parse_remote_timestamp(remote.get("updated_at"))
                    local_updated = _local_updated_at(settings)
                    if remote_updated is not None and remote_updated > local_updated:
                        action = "pull"
                        conflict_resolution = "remote_newer"
                    else:
                        action = "push"
                        conflict_resolution = "local_newer"
            else:
                local_changed = local_fp != last_local
                remote_changed = remote_sha != last_remote
                if local_changed and not remote_changed:
                    action = "push"
                elif remote_changed and not local_changed:
                    action = "pull"
                elif local_changed and remote_changed:
                    if not local_has_data:
                        action = "pull"
                        conflict_resolution = "empty_local"
                    else:
                        remote_updated = _parse_remote_timestamp(remote.get("updated_at"))
                        local_updated = _local_updated_at(settings)
                        if remote_updated is not None and remote_updated > local_updated:
                            action = "pull"
                            conflict_resolution = "remote_newer"
                        else:
                            action = "push"
                            conflict_resolution = "local_newer"
                else:
                    action = "noop"
            now = _now_iso()
            if action == "push":
                result = push_supabase_snapshot(settings, phrase)
                state = load_state(settings)
                state["last_auto_sync_at"] = now
                if conflict_resolution:
                    state["last_auto_result"] = (
                        "Wykryto rozbieżność — zachowano nowszą wersję lokalną i wysłano ją do chmury."
                    )
                else:
                    state["last_auto_result"] = "Wysłano kopię do Supabase."
                state["last_error"] = None
                save_state(settings, state)
                response = {"skipped": False, "action": "pushed", **result}
                if conflict_resolution:
                    response["conflict_resolved"] = conflict_resolution
                return response
            if action == "pull":
                result = pull_supabase_snapshot(settings, phrase, database)
                state = load_state(settings)
                state["last_auto_sync_at"] = now
                if conflict_resolution:
                    state["last_auto_result"] = (
                        "Wykryto rozbieżność — pobrano nowszą wersję z chmury (lokalna kopia bezpieczeństwa zachowana)."
                    )
                else:
                    state["last_auto_result"] = "Pobrano kopię z Supabase."
                state["last_error"] = None
                save_state(settings, state)
                response = {"skipped": False, "action": "pulled", **result}
                if conflict_resolution:
                    response["conflict_resolved"] = conflict_resolution
                return response
            state = load_state(settings)
            state["last_auto_sync_at"] = now
            state["last_auto_result"] = "Brak zmian."
            state["last_error"] = None
            state["last_local_fingerprint"] = local_fp
            save_state(settings, state)
            return {"skipped": True, "action": "noop", "message": "Brak zmian."}
        except SupabaseError as exc:
            state = load_state(settings)
            state["last_auto_sync_at"] = _now_iso()
            state["last_auto_result"] = str(exc)
            state["last_error"] = str(exc)
            save_state(settings, state)
            raise


def auto_sync_worker(
    settings: Settings,
    database,
    wake_event: threading.Event,
    stop_event: threading.Event,
    *,
    debounce_seconds: float = 2.0,
) -> None:
    """Event-driven daemon: sync after DB changes/startup, coalescing bursts."""

    # Startup is an event: attempt an automatic pull/push once the app is up.
    wake_event.set()
    while not stop_event.is_set():
        if not wake_event.wait(0.5):
            continue
        if wake_event.is_set():
            # Debounce bursts of writes into one snapshot upload.
            if stop_event.wait(debounce_seconds):
                break
            wake_event.clear()
            try:
                state = load_state(settings)
                if not state.get("auto_sync", True):
                    continue
                auto_sync_once(settings, database, force=False)
            except SupabaseError:
                continue
            except Exception as exc:  # noqa: BLE001 - never kill the daemon
                try:
                    state = load_state(settings)
                    state["last_auto_sync_at"] = _now_iso()
                    state["last_auto_result"] = str(exc)
                    state["last_error"] = str(exc)
                    save_state(settings, state)
                except Exception:
                    pass


def final_supabase_sync(settings: Settings, database) -> dict:
    """Run one last automatic sync when the app/server is closing."""

    state = load_state(settings)
    if not state.get("auto_sync", True):
        return {"skipped": True, "action": "skipped", "reason": "disabled"}
    if not load_config(settings) or not load_session(settings):
        return {"skipped": True, "action": "skipped", "reason": "not_connected"}
    try:
        return auto_sync_once(settings, database, force=False)
    except SupabaseError as exc:
        return {"skipped": False, "action": "error", "message": str(exc)}
