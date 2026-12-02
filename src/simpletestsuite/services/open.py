"""Open files and folders with the desktop's default handler."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path


def open_path(path: str | Path) -> None:
    target = Path(path).expanduser()
    if not target.exists():
        raise FileNotFoundError(str(target))
    opener = shutil.which("xdg-open")
    if opener is None:
        raise RuntimeError("Brak programu xdg-open.")
    subprocess.Popen(
        [opener, str(target)],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
    )
