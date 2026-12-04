"""Runtime configuration.

Everything is local by default: the server binds to 127.0.0.1 and all state
lives under ``data_dir`` (``$STS_DATA_DIR`` or ``~/.local/share/simpletestsuite``).
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from pathlib import Path

APP_NAME = "SimpleTestSuite"


def _env_path(name: str, default: Path) -> Path:
    raw = os.environ.get(name)
    return Path(raw).expanduser() if raw else default


@dataclass(frozen=True)
class Settings:
    data_dir: Path = field(
        default_factory=lambda: _env_path(
            "STS_DATA_DIR", Path.home() / ".local" / "share" / "simpletestsuite"
        )
    )
    host: str = field(default_factory=lambda: os.environ.get("STS_HOST", "127.0.0.1"))
    port: int = field(default_factory=lambda: int(os.environ.get("STS_PORT", "8766")))
    default_locale: str = field(default_factory=lambda: os.environ.get("STS_LOCALE", "pl"))
    omr_dpi: int = field(default_factory=lambda: int(os.environ.get("STS_OMR_DPI", "200")))
    open_pdf: bool = field(default_factory=lambda: os.environ.get("STS_OPEN_PDF") == "1")

    @property
    def db_path(self) -> Path:
        return self.data_dir / "simpletestsuite.sqlite3"

    @property
    def uploads_dir(self) -> Path:
        return self.data_dir / "uploads"

    @property
    def builds_dir(self) -> Path:
        return self.data_dir / "builds"

    @property
    def google_credentials_path(self) -> Path:
        return self.data_dir / "google-oauth.json"

    def google_credentials(self) -> tuple[str, str] | None:
        client_id = os.environ.get("STS_GOOGLE_CLIENT_ID", "")
        client_secret = os.environ.get("STS_GOOGLE_CLIENT_SECRET", "")
        if not client_id or not client_secret:
            try:
                data = json.loads(self.google_credentials_path.read_text())
            except (OSError, ValueError):
                data = {}
            client_id = str(data.get("client_id", "") or "")
            client_secret = str(data.get("client_secret", "") or "")
        if not client_id or not client_secret:
            return None
        return client_id, client_secret

    def save_google_credentials(self, client_id: str, client_secret: str) -> None:
        self.ensure_dirs()
        path = self.google_credentials_path
        path.write_text(
            json.dumps(
                {"client_id": client_id.strip(), "client_secret": client_secret.strip()}
            )
        )
        try:
            os.chmod(path, 0o600)
        except OSError:
            pass

    def ensure_dirs(self) -> None:
        for path in (self.data_dir, self.uploads_dir, self.builds_dir):
            path.mkdir(parents=True, exist_ok=True)


def get_settings() -> Settings:
    return Settings()
