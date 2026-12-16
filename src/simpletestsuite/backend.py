"""In-process local backend and its small loopback HTTP client.

Shared by desktop frontends; importing it requires the ``requests`` and server
dependencies. The CLI does not import this module.
"""

from __future__ import annotations

import socket
import threading
import time
from typing import Any

import requests

from .config import Settings, get_settings
from .web.app import create_app


class BackendError(RuntimeError):
    pass


class ApiError(RuntimeError):
    def __init__(self, message: str, status: int = 0):
        super().__init__(message)
        self.status = status


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        probe.bind(("127.0.0.1", 0))
        return int(probe.getsockname()[1])


class Backend:
    """Uvicorn in a daemon thread; the UI talks to it over loopback HTTP."""

    def __init__(self, settings: Settings | None = None):
        self.settings = settings or get_settings()
        self.settings.ensure_dirs()
        self.port = _free_port()
        self.base = f"http://127.0.0.1:{self.port}"
        self._server = None
        self._thread: threading.Thread | None = None
        self._api: Api | None = None

    def start(self, timeout: float = 20.0) -> "Api":
        import uvicorn

        object.__setattr__(self.settings, "host", "127.0.0.1")
        object.__setattr__(self.settings, "port", self.port)
        app = create_app(self.settings)
        config = uvicorn.Config(
            app,
            host="127.0.0.1",
            port=self.port,
            log_level="warning",
            access_log=False,
        )
        self._server = uvicorn.Server(config)
        self._thread = threading.Thread(target=self._server.run, daemon=True, name="sts-backend")
        self._thread.start()
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if getattr(self._server, "started", False):
                api = Api(self.base)
                for _ in range(40):
                    try:
                        api.get("/api/health")
                        self._api = api
                        return api
                    except ApiError:
                        time.sleep(0.1)
            if self._thread is not None and not self._thread.is_alive():
                break
            time.sleep(0.05)
        raise BackendError("Nie udało się uruchomić lokalnego backendu.")

    def stop(self) -> None:
        if self._server is not None:
            self._server.should_exit = True
        if self._thread is not None:
            self._thread.join(timeout=5)
        self._thread = None
        self._server = None

    @property
    def api(self) -> "Api":
        if self._api is None:
            raise BackendError("Backend nie jest uruchomiony.")
        return self._api


class Api:
    def __init__(self, base: str):
        self.base = base.rstrip("/")
        self._local = threading.local()

    def _session(self) -> requests.Session:
        session = getattr(self._local, "session", None)
        if session is None:
            session = requests.Session()
            session.headers["Accept"] = "application/json"
            self._local.session = session
        return session

    def close(self) -> None:
        session = getattr(self._local, "session", None)
        if session is not None:
            session.close()
            self._local.session = None

    def _request(self, method: str, path: str, **kwargs) -> Any:
        kwargs.setdefault("timeout", 120)
        try:
            response = self._session().request(method, f"{self.base}{path}", **kwargs)
        except requests.RequestException as exc:
            raise ApiError(f"Nie można połączyć się z backendem: {exc}") from exc
        if not response.ok:
            try:
                body = response.json()
                message = body.get("error") or body.get("detail") or response.text
            except ValueError:
                message = response.text
            raise ApiError(str(message or f"HTTP {response.status_code}"), response.status_code)
        try:
            return response.json()
        except ValueError as exc:
            raise ApiError("Backend zwrócił niepoprawny JSON.") from exc

    def get(self, path: str, **params) -> Any:
        return self._request("GET", path, params=params or None)

    def post(self, path: str, json: Any = None, timeout: int | None = None) -> Any:
        kwargs = {"json": json} if json is not None else {}
        if timeout is not None:
            kwargs["timeout"] = timeout
        return self._request("POST", path, **kwargs)

    def put(self, path: str, json: Any) -> Any:
        return self._request("PUT", path, json=json)

    def delete(self, path: str) -> Any:
        return self._request("DELETE", path)

    def upload(self, path: str, filename: str, data: bytes, content_type: str = "application/octet-stream") -> Any:
        return self._request(
            "POST",
            path,
            files={"file": (filename, data, content_type)},
            timeout=300,
        )

    def post_bytes(self, path: str, json: Any = None) -> bytes:
        response = self._session().post(f"{self.base}{path}", json=json, timeout=120)
        if not response.ok:
            try:
                message = response.json().get("error") or response.text
            except ValueError:
                message = response.text
            raise ApiError(str(message or f"HTTP {response.status_code}"), response.status_code)
        return response.content

    def download(self, path: str, params: dict | None = None) -> bytes:
        response = self._session().get(f"{self.base}{path}", params=params, timeout=120)
        if not response.ok:
            try:
                message = response.json().get("error") or response.text
            except ValueError:
                message = response.text
            raise ApiError(str(message or f"HTTP {response.status_code}"), response.status_code)
        return response.content

    def image(self, path: str, params: dict | None = None) -> bytes:
        response = self._session().get(f"{self.base}{path}", params=params, timeout=60)
        if not response.ok:
            raise ApiError(f"Nie można pobrać obrazu (HTTP {response.status_code}).")
        return response.content

    # Convenience wrappers used by more than one page.
    def bootstrap(self) -> dict:
        return self.get("/api/native/bootstrap")

    def questions(self) -> list[dict]:
        return self.get("/api/native/questions")["questions"]

    def students(self) -> list[dict]:
        return self.get("/api/native/students")["students"]

    def exams(self) -> list[dict]:
        return self.get("/api/native/exams")["exams"]

    def sessions(self) -> list[dict]:
        return self.get("/api/native/sessions")["sessions"]

    def templates(self) -> list[dict]:
        return self.get("/api/native/templates")["templates"]
