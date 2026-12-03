"""Open files and folders with the desktop's default handler."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path


def write_generated(directory: str | Path, filename: str, content: str | bytes) -> Path:
    """Write a generated export and return its path for `open_path`."""

    target_dir = Path(directory)
    target_dir.mkdir(parents=True, exist_ok=True)
    target = target_dir / filename
    if isinstance(content, str):
        target.write_text(content, encoding="utf-8")
    else:
        target.write_bytes(content)
    return target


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
