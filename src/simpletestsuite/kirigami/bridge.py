"""Python bridge between the local HTTP backend and the Kirigami QML UI."""

from __future__ import annotations

import json
import urllib.error
import urllib.parse
import urllib.request
from typing import Any

from PySide6.QtCore import Property, QObject, Signal, Slot


class Api:
    """Tiny standard-library JSON client; the Kirigami UI needs no backend deps."""

    def __init__(self, base: str):
        self.base = base.rstrip("/")

    def _request(self, method: str, path: str, payload: Any = None) -> Any:
        data = None
        headers = {"Accept": "application/json"}
        if payload is not None:
            data = json.dumps(payload).encode("utf-8")
            headers["Content-Type"] = "application/json"
        request = urllib.request.Request(
            f"{self.base}{path}", data=data, headers=headers, method=method
        )
        try:
            with urllib.request.urlopen(request, timeout=120) as response:
                return json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            try:
                message = json.loads(exc.read().decode("utf-8")).get("error")
            except ValueError:
                message = None
            raise RuntimeError(message or f"HTTP {exc.code}") from exc
        except urllib.error.URLError as exc:
            raise RuntimeError(f"Nie można połączyć się z backendem: {exc.reason}") from exc

    def get(self, path: str) -> Any:
        return self._request("GET", path)

    def post(self, path: str, payload: Any = None) -> Any:
        return self._request("POST", path, payload)

    def put(self, path: str, payload: Any) -> Any:
        return self._request("PUT", path, payload)


class Bridge(QObject):
    changed = Signal()

    def __init__(self, base_url: str, parent: QObject | None = None):
        super().__init__(parent)
        self.api = Api(base_url)
        self._counts: dict[str, int] = {}
        self._questions: list[dict] = []
        self._students: list[dict] = []
        self._exams: list[dict] = []
        self._sessions: list[dict] = []
        self._templates: list[dict] = []
        self._bootstrap: dict = {}
        self._settings: dict = {}
        self._error = ""

    @Property("QVariantMap", notify=changed)
    def counts(self) -> dict:
        return self._counts

    @Property("QVariantList", notify=changed)
    def questions(self) -> list[dict]:
        return self._questions

    @Property("QVariantList", notify=changed)
    def students(self) -> list[dict]:
        return self._students

    @Property("QVariantList", notify=changed)
    def exams(self) -> list[dict]:
        return self._exams

    @Property("QVariantList", notify=changed)
    def sessions(self) -> list[dict]:
        return self._sessions

    @Property("QVariantList", notify=changed)
    def templates(self) -> list[dict]:
        return self._templates

    @Property("QVariantMap", notify=changed)
    def settings(self) -> dict:
        return self._settings

    @Property("QVariantMap", notify=changed)
    def bootstrap(self) -> dict:
        return self._bootstrap

    @Property(str, notify=changed)
    def error(self) -> str:
        return self._error

    @Property(str, notify=changed)
    def dataDir(self) -> str:  # noqa: N802 - QML naming
        settings = self._bootstrap.get("settings") or {}
        return str(settings.get("data_dir") or "")

    @Property(str, notify=changed)
    def version(self) -> str:
        return str(self._bootstrap.get("version", ""))

    @Slot()
    def reload(self) -> None:
        try:
            self._bootstrap = self.api.get("/api/native/bootstrap")
            self._counts = dict(self._bootstrap.get("counts") or {})
            self._questions = self.api.get("/api/native/questions").get("questions", [])
            self._students = self.api.get("/api/native/students").get("students", [])
            self._exams = self.api.get("/api/native/exams").get("exams", [])
            self._sessions = self.api.get("/api/native/sessions").get("sessions", [])
            self._templates = self.api.get("/api/native/templates").get("templates", [])
            self._settings = self.api.get("/api/native/app-settings")
            self._error = ""
        except Exception as exc:  # noqa: BLE001 - shown in the UI
            self._error = str(exc)
        self.changed.emit()

    @Slot()
    def loadDemo(self) -> None:  # noqa: N802 - QML naming
        try:
            self.api.post("/api/native/demo")
            self.reload()
        except Exception as exc:  # noqa: BLE001
            self._error = str(exc)
            self.changed.emit()

    @Slot(str, float)
    def saveSettings(self, instructor: str, threshold: float) -> None:  # noqa: N802
        try:
            payload: dict[str, Any] = dict(self._settings)
            payload["instructor"] = instructor
            payload["pass_threshold"] = float(threshold)
            self.api.put("/api/native/app-settings", payload)
            self.reload()
        except Exception as exc:  # noqa: BLE001
            self._error = str(exc)
            self.changed.emit()
