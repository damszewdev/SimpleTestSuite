"""Question image storage, lookup and preview regression tests."""

from __future__ import annotations

import io

from PIL import Image
from simpletestsuite.core.db import Database
from simpletestsuite.core.images import resolve_image_path, store_question_image
from simpletestsuite.core.models import Question
from simpletestsuite.core.services.question_preview import render_question_preview


def _png_bytes(colour: str = "red") -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", (40, 20), colour).save(buffer, "PNG")
    return buffer.getvalue()


def test_resolve_image_path_supports_current_and_legacy_locations(tmp_path):
    uploads = tmp_path / "uploads"
    questions = uploads / "questions"
    questions.mkdir(parents=True)
    current = questions / "current.png"
    current.write_bytes(_png_bytes())

    assert resolve_image_path(uploads, "questions/current.png") == current
    assert resolve_image_path(uploads, "current.png") == current

    legacy = uploads / "images" / "legacy.png"
    legacy.parent.mkdir()
    legacy.write_bytes(_png_bytes())
    assert resolve_image_path(uploads, "images/legacy.png") == legacy

    outside = tmp_path / "external.png"
    outside.write_bytes(_png_bytes())
    assert resolve_image_path(None, outside) == outside
    assert resolve_image_path(uploads, outside) == outside
    assert resolve_image_path(uploads, "missing.png") is None


def test_store_question_image_validates_replaces_and_removes_old(tmp_path):
    db = Database(":memory:")
    db.create_all()
    session = db.session()
    try:
        question = Question(text="Pytanie")
        session.add(question)
        session.flush()

        store_question_image(session, question, tmp_path, "first.png", _png_bytes("red"))
        first = resolve_image_path(tmp_path, question.image_path)
        assert first is not None and first.is_file()

        store_question_image(session, question, tmp_path, "second.png", _png_bytes("blue"))
        second = resolve_image_path(tmp_path, question.image_path)
        assert second is not None and second.is_file() and second != first
        assert not first.exists()

        try:
            store_question_image(session, question, tmp_path, "bad.png", b"not an image")
        except ValueError as exc:
            assert "obraz" in str(exc)
        else:
            raise AssertionError("invalid image should be rejected")
        assert resolve_image_path(tmp_path, question.image_path) == second
    finally:
        session.close()
        db.dispose()


def test_question_preview_embeds_stored_and_uploaded_images(tmp_path):
    uploads = tmp_path / "uploads"
    uploads.mkdir()
    stored = uploads / "questions" / "picture.png"
    stored.parent.mkdir()
    stored.write_bytes(_png_bytes())

    from_path = render_question_preview(
        "Pytanie",
        ["A", "B"],
        image_path="questions/picture.png",
        image_root=uploads,
    )
    assert from_path.startswith(b"\x89PNG")

    from_bytes = render_question_preview(
        "Pytanie",
        ["A", "B"],
        image_bytes=_png_bytes("blue"),
    )
    assert from_bytes.startswith(b"\x89PNG")
