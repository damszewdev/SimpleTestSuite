"""Question image storage and path resolution."""

from __future__ import annotations

import io
from pathlib import Path
from uuid import uuid4

ALLOWED_IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".webp", ".gif"}


def resolve_image_path(image_root: Path | str | None, raw: str | Path | None) -> Path | None:
    """Find an image stored relative to uploads, with legacy-path fallbacks."""

    if not raw:
        return None
    raw_path = Path(raw)
    candidates: list[Path] = []
    if raw_path.is_absolute():
        candidates.append(raw_path)
    elif image_root is not None:
        root = Path(image_root)
        candidates.extend(
            [
                root / raw_path,
                root / "questions" / raw_path.name,
                root.parent / raw_path,
            ]
        )
    candidates.append(raw_path)
    for candidate in candidates:
        if candidate.is_file():
            return candidate
    return None


def store_question_image(
    session,
    question,
    uploads_dir: Path,
    filename: str | None,
    data: bytes,
) -> str:
    """Persist an uploaded image for a question and update its path."""

    from PIL import Image

    suffix = Path(filename or "image.png").suffix.lower() or ".png"
    if suffix not in ALLOWED_IMAGE_SUFFIXES:
        raise ValueError("nieobsługiwany format obrazu")
    try:
        Image.open(io.BytesIO(data)).verify()
    except Exception as exc:  # noqa: BLE001
        raise ValueError("nieprawidłowy plik obrazu") from exc

    uploads = Path(uploads_dir)
    directory = uploads / "questions"
    directory.mkdir(parents=True, exist_ok=True)
    name = f"{uuid4().hex}{suffix}"
    destination = directory / name
    destination.write_bytes(data)

    old = resolve_image_path(uploads, question.image_path)
    question.image_path = f"questions/{name}"
    session.flush()
    if old is not None and old != destination:
        try:
            if old.resolve().is_relative_to(uploads.resolve()):
                old.unlink(missing_ok=True)
        except (OSError, ValueError):
            pass
    return question.image_path
