from __future__ import annotations

import json
from pathlib import Path
from urllib.parse import unquote_plus

import cv2
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from simpletestsuite.core.config import Settings
from simpletestsuite.core.models import Copy, Result, Scan
from simpletestsuite.core.services.omr import read_page, render_pdf_pages
from simpletestsuite.apps.web.app import create_app


@pytest.fixture()
def client(tmp_path):
    settings = Settings(data_dir=tmp_path)
    app = create_app(settings)
    with TestClient(app) as test_client:
        test_client.settings = settings
        test_client.database = app.state.db
        yield test_client


def test_copy_review_and_manual_correction(client):
    response = client.post("/settings/demo", data={"force": "on"}, follow_redirects=False)
    assert response.status_code == 303

    response = client.post(
        "/sessions/new",
        data={
            "exam_id": "1",
            "name": "Review web test",
            "group_name": "1A",
            "session_date": "2026-12-02",
        },
        follow_redirects=False,
    )
    assert response.status_code == 303
    session_id = int(response.headers["location"].split("/")[2].split("?")[0])

    response = client.post(f"/sessions/{session_id}/build", follow_redirects=False)
    assert response.status_code == 303

    settings = client.settings
    pdf = settings.builds_dir / f"session-{session_id}-answer-sheets.pdf"
    spec = json.loads((settings.builds_dir / f"session-{session_id}" / "spec.json").read_text())
    target = None
    copy_code = None
    for page in render_pdf_pages(pdf, dpi=140):
        reading = read_page(page, spec["geometry"])
        if reading.copy_code:
            target = page
            copy_code = reading.copy_code
            break
    assert target is not None and copy_code

    scan_path = settings.uploads_dir / "review-scan.png"
    cv2.imwrite(str(scan_path), target)
    response = client.post(
        f"/sessions/{session_id}/scan",
        files={"file": ("review-scan.png", scan_path.read_bytes(), "image/png")},
        follow_redirects=False,
    )
    assert response.status_code == 303
    assert "Dopasowane: 1" in unquote_plus(response.headers["location"])

    with client.database.session() as db:
        copy = db.scalar(
            select(Copy).where(Copy.session_id == session_id, Copy.code == copy_code)
        )
        assert copy is not None
        copy_id = copy.id
        student_name = copy.student.full_name if copy.student else None
        key_data = dict(copy.key_data or {})
        scan = db.scalar(
            select(Scan)
            .where(Scan.copy_id == copy_id, Scan.image_path.is_not(None))
            .order_by(Scan.id.desc())
        )
        assert scan is not None
        assert not Path(scan.image_path).is_absolute()
        scan_id = scan.id

    review = client.get(f"/sessions/{session_id}/copies/{copy_id}")
    assert review.status_code == 200
    assert copy_code in review.text or (
        student_name is not None and student_name in review.text
    )
    assert "Zapisz ręczne odpowiedzi" in review.text

    image = client.get(f"/sessions/{session_id}/scans/{scan_id}/image")
    assert image.status_code == 200
    assert image.headers["content-type"].startswith("image/png")

    questions = list(key_data.get("questions") or [])
    assert questions
    form_values = {
        f"q_{question['number']}": [str(int(index)) for index in question.get("correct", [])]
        for question in questions
    }
    response = client.post(
        f"/sessions/{session_id}/copies/{copy_id}/answers",
        data=form_values,
        follow_redirects=False,
    )
    assert response.status_code == 303
    assert "Ręczne odpowiedzi zapisane" in unquote_plus(response.headers["location"])

    with client.database.session() as db:
        result = db.scalar(select(Result).where(Result.copy_id == copy_id))
        assert result is not None
        assert result.manual is True
        assert result.score == pytest.approx(result.max_score)
        audit = (result.details or {}).get("audit") or []
        assert len(audit) >= 1

    csv = client.get(f"/sessions/{session_id}/results.csv")
    assert csv.status_code == 200
    assert "manual" in csv.text.splitlines()[0].split(",")
