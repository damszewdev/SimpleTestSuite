"""Minimal Google Drive client for the desktop app.

Only the standard library and ``cryptography`` are used: OAuth 2.0 with a
loopback redirect and the Drive REST API in the hidden ``appDataFolder``.
"""

from __future__ import annotations

import base64
import hashlib
import json
import os
import secrets
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import webbrowser
from dataclasses import dataclass
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

from ..config import Settings

AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"
USERINFO_URL = "https://www.googleapis.com/oauth2/v3/userinfo"
DRIVE_API = "https://www.googleapis.com/drive/v3"
DRIVE_UPLOAD = "https://www.googleapis.com/upload/drive/v3"
SCOPE = "https://www.googleapis.com/auth/drive.appdata"
TOKEN_FILE = "google-token.json"


class DriveError(RuntimeError):
    pass


@dataclass
class GoogleCredentials:
    client_id: str
    client_secret: str


def _credentials(settings: Settings) -> GoogleCredentials:
    raw = settings.google_credentials()
    if raw is None:
        raise DriveError(
            "Brak konfiguracji Google OAuth. Wklej Client ID i Client secret "
            "aplikacji typu „Desktop” w ustawieniach synchronizacji."
        )
    return GoogleCredentials(*raw)


def token_path(settings: Settings) -> Path:
    return settings.data_dir / TOKEN_FILE


def load_token(settings: Settings) -> dict | None:
    path = token_path(settings)
    try:
        data = json.loads(path.read_text())
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) and data.get("refresh_token") else None


def save_token(settings: Settings, token: dict) -> None:
    settings.ensure_dirs()
    path = token_path(settings)
    path.write_text(json.dumps(token, ensure_ascii=False))
    try:
        os.chmod(path, 0o600)
    except OSError:
        pass


def disconnect(settings: Settings) -> None:
    token_path(settings).unlink(missing_ok=True)


def _post_form(url: str, fields: dict[str, str]) -> dict:
    body = urllib.parse.urlencode(fields).encode()
    request = urllib.request.Request(
        url,
        data=body,
        headers={"Content-Type": "application/x-www-form-urlencoded"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            return json.loads(response.read())
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", "replace")
        try:
            message = json.loads(detail).get("error_description") or detail
        except ValueError:
            message = detail
        raise DriveError(f"Google odrzucił żądanie: {message}") from exc
    except OSError as exc:
        raise DriveError(f"Nie można połączyć się z Google: {exc}") from exc


def access_token(settings: Settings) -> str:
    token = load_token(settings)
    if token is None:
        raise DriveError("Najpierw połącz aplikację z Google.")
    expires = float(token.get("expires_at", 0))
    if token.get("access_token") and expires > time.time() + 60:
        return str(token["access_token"])
    credentials = _credentials(settings)
    refreshed = _post_form(
        TOKEN_URL,
        {
            "client_id": credentials.client_id,
            "client_secret": credentials.client_secret,
            "refresh_token": str(token["refresh_token"]),
            "grant_type": "refresh_token",
        },
    )
    token["access_token"] = refreshed["access_token"]
    token["expires_at"] = time.time() + int(refreshed.get("expires_in", 3600))
    save_token(settings, token)
    return str(token["access_token"])


def _email(access: str) -> str | None:
    request = urllib.request.Request(
        USERINFO_URL, headers={"Authorization": f"Bearer {access}"}
    )
    try:
        with urllib.request.urlopen(request, timeout=20) as response:
            return json.loads(response.read()).get("email")
    except (OSError, ValueError):
        return None


class _CallbackHandler(BaseHTTPRequestHandler):
    server_version = "SimpleTestSuite"

    def log_message(self, *args) -> None:  # noqa: A002
        pass

    def do_GET(self) -> None:  # noqa: N802
        parsed = urllib.parse.urlparse(self.path)
        if parsed.path != "/oauth2callback":
            self.send_error(404)
            return
        query = urllib.parse.parse_qs(parsed.query)
        self.server.result = {key: values[0] for key, values in query.items()}  # type: ignore[attr-defined]
        body = (
            "<!doctype html><meta charset='utf-8'><title>SimpleTestSuite</title>"
            "<p>Autoryzacja zakończona. Możesz wrócić do aplikacji.</p>"
        ).encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


@dataclass
class _Pending:
    url: str
    done: bool = False
    error: str | None = None


_lock = threading.Lock()
_pending: _Pending | None = None


def start_authorization(settings: Settings, *, open_browser: bool = True) -> str:
    """Start the loopback OAuth flow and return the consent URL."""

    global _pending
    credentials = _credentials(settings)
    with _lock:
        if _pending is not None and not _pending.done:
            return _pending.url
        server = HTTPServer(("127.0.0.1", 0), _CallbackHandler)
        server.timeout = 1
        server.result = {}  # type: ignore[attr-defined]
        port = server.server_address[1]
        redirect = f"http://127.0.0.1:{port}/oauth2callback"
        verifier = base64.urlsafe_b64encode(secrets.token_bytes(64)).decode().rstrip("=")
        challenge = (
            base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest())
            .decode()
            .rstrip("=")
        )
        state = secrets.token_urlsafe(24)
        params = {
            "client_id": credentials.client_id,
            "redirect_uri": redirect,
            "response_type": "code",
            "scope": SCOPE,
            "access_type": "offline",
            "prompt": "consent",
            "state": state,
            "code_challenge": challenge,
            "code_challenge_method": "S256",
        }
        url = f"{AUTH_URL}?{urllib.parse.urlencode(params)}"
        pending = _Pending(url=url)
        _pending = pending

    def run() -> None:
        try:
            deadline = time.time() + 300
            while time.time() < deadline and not getattr(server, "result", {}):
                try:
                    server.handle_request()
                except TimeoutError:
                    continue
            result = getattr(server, "result", {}) or {}
            if result.get("error"):
                raise DriveError(f"Google odmówił dostępu: {result['error']}")
            if result.get("state") != state:
                raise DriveError("Niepoprawny stan autoryzacji Google.")
            code = result.get("code")
            if not code:
                raise DriveError("Google nie zwrócił kodu autoryzacji (timeout?).")
            token = _post_form(
                TOKEN_URL,
                {
                    "client_id": credentials.client_id,
                    "client_secret": credentials.client_secret,
                    "code": code,
                    "code_verifier": verifier,
                    "grant_type": "authorization_code",
                    "redirect_uri": redirect,
                },
            )
            if not token.get("refresh_token"):
                raise DriveError(
                    "Google nie zwrócił tokenu odświeżania. Usuń dostęp aplikacji "
                    "w koncie Google i połącz ponownie."
                )
            token["expires_at"] = time.time() + int(token.get("expires_in", 3600))
            token["email"] = _email(str(token.get("access_token", "")))
            save_token(settings, token)
        except Exception as exc:  # noqa: BLE001 - reported to the UI
            pending.error = str(exc)
        finally:
            pending.done = True
            server.server_close()

    threading.Thread(target=run, daemon=True).start()
    if open_browser:
        webbrowser.open(url)
    return url


def authorization_status(settings: Settings) -> dict:
    with _lock:
        pending = _pending
        pending_state = None
        if pending is not None:
            pending_state = {
                "url": pending.url,
                "done": pending.done,
                "error": pending.error,
            }
    token = load_token(settings)
    credentials = settings.google_credentials()
    return {
        "configured": credentials is not None,
        "client_id": credentials[0] if credentials else "",
        "connected": token is not None,
        "email": (token or {}).get("email"),
        "pending": pending_state,
    }


class DriveClient:
    def __init__(self, access: str):
        self.access = access

    def _call(self, request: urllib.request.Request) -> bytes:
        request.add_header("Authorization", f"Bearer {self.access}")
        try:
            with urllib.request.urlopen(request, timeout=60) as response:
                return response.read()
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", "replace")
            try:
                message = json.loads(detail).get("error", {}).get("message") or detail
            except (ValueError, AttributeError):
                message = detail
            raise DriveError(f"Google Drive: {message}") from exc
        except OSError as exc:
            raise DriveError(f"Nie można połączyć się z Google Drive: {exc}") from exc

    def files(self) -> list[dict]:
        params = urllib.parse.urlencode(
            {
                "spaces": "appDataFolder",
                "fields": "files(id,name,modifiedTime,size)",
                "pageSize": "1000",
                "q": "trashed=false",
            }
        )
        raw = self._call(
            urllib.request.Request(f"{DRIVE_API}/files?{params}", method="GET")
        )
        return json.loads(raw).get("files", [])

    def find(self, name: str) -> dict | None:
        return next((item for item in self.files() if item.get("name") == name), None)

    def download(self, file_id: str) -> bytes:
        params = urllib.parse.urlencode({"alt": "media"})
        return self._call(
            urllib.request.Request(f"{DRIVE_API}/files/{file_id}?{params}", method="GET")
        )

    def upload(self, name: str, data: bytes, existing: dict | None = None) -> dict:
        if existing is not None:
            file_id = existing["id"]
            request = urllib.request.Request(
                f"{DRIVE_UPLOAD}/files/{file_id}?uploadType=media",
                data=data,
                headers={"Content-Type": "application/octet-stream"},
                method="PATCH",
            )
            self._call(request)
            return {"id": file_id, "name": name}

        boundary = "sts-" + secrets.token_hex(16)
        metadata = json.dumps({"name": name, "parents": ["appDataFolder"]}).encode()
        body = (
            f"--{boundary}\r\nContent-Type: application/json; charset=UTF-8\r\n\r\n".encode()
            + metadata
            + f"\r\n--{boundary}\r\nContent-Type: application/octet-stream\r\n\r\n".encode()
            + data
            + f"\r\n--{boundary}--\r\n".encode()
        )
        request = urllib.request.Request(
            f"{DRIVE_UPLOAD}/files?uploadType=multipart&fields=id,name",
            data=body,
            headers={"Content-Type": f"multipart/related; boundary={boundary}"},
            method="POST",
        )
        raw = self._call(request)
        return json.loads(raw)
