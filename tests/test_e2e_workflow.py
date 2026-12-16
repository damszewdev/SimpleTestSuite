"""End-to-end workflow: roster, questions, exams, OMR, retake and anonymous sheets."""

from __future__ import annotations

import csv
import io
import json
import os
import shutil
from pathlib import Path

import cv2
import numpy as np
import pypdfium2 as pdfium
import pytest
from fastapi.testclient import TestClient
from PIL import Image, ImageDraw
from sqlalchemy import select

from simpletestsuite.apps.web.app import create_app
from simpletestsuite.core.config import Settings
from simpletestsuite.core.models import Copy, Scan
from simpletestsuite.core.services.omr import read_page, render_pdf_pages

SCAN_DPI = 200
SCAN_PX_PER_MM = SCAN_DPI / 25.4


@pytest.fixture()
def client(tmp_path):
    settings = Settings(data_dir=tmp_path)
    app = create_app(settings)
    with TestClient(app) as test_client:
        test_client.settings = settings
        test_client.database = app.state.db
        yield test_client


@pytest.fixture()
def artifacts(tmp_path):
    configured = os.environ.get("STS_E2E_ARTIFACT_DIR")
    path = Path(configured) if configured else tmp_path / "artifacts"
    path.mkdir(parents=True, exist_ok=True)
    return path


def _json(response):
    assert response.status_code == 200, response.text
    return response.json()


def _save_file(artifacts: Path, name: str, source: Path) -> None:
    shutil.copy2(source, artifacts / name)


def _save_bytes(artifacts: Path, name: str, data: bytes) -> None:
    (artifacts / name).write_bytes(data)


def _image_bytes() -> bytes:
    image = Image.new("RGB", (320, 140), "white")
    draw = ImageDraw.Draw(image)
    draw.rectangle((12, 12, 150, 128), fill=(220, 30, 30))
    draw.rectangle((170, 12, 308, 128), fill=(30, 170, 60))
    buffer = io.BytesIO()
    image.save(buffer, "PNG")
    return buffer.getvalue()


def _answer_pages(pdf_path: Path, geometry: dict) -> dict[str, "cv2.Mat"]:
    pages: dict[str, object] = {}
    for page in render_pdf_pages(pdf_path, dpi=SCAN_DPI):
        reading = read_page(page, geometry)
        if reading.copy_code and reading.markers_found == 4:
            pages[reading.copy_code] = page
    return pages


def _fill_mark(image, bubble: dict) -> None:
    center = (
        int(round(bubble["x_mm"] * SCAN_PX_PER_MM)),
        int(round(bubble["y_mm"] * SCAN_PX_PER_MM)),
    )
    radius = max(2, int(round(bubble["radius_mm"] * SCAN_PX_PER_MM * 0.85)))
    cv2.circle(image, center, radius, (0, 0, 0), -1)


def _fill_answer_sheet(image, geometry: dict, key: dict, mode: str) -> None:
    questions = {int(item["number"]): item for item in key["questions"]}
    half = max(1, len(questions) // 2)
    for bubble in geometry["bubbles"]:
        number = int(bubble["question"]) + 1
        question = questions[number]
        correct = set(int(value) for value in question["correct"])
        if mode == "all":
            selected = int(bubble["option"]) in correct
        elif mode == "half":
            selected = number <= half and int(bubble["option"]) in correct
        elif mode == "cancel":
            selected = int(bubble["option"]) in correct
        else:
            selected = False
        if not selected:
            continue
        _fill_mark(image, bubble)
        if mode == "cancel":
            center = (
                int(round(bubble["x_mm"] * SCAN_PX_PER_MM)),
                int(round(bubble["y_mm"] * SCAN_PX_PER_MM)),
            )
            cv2.circle(
                image,
                center,
                max(2, int(round(bubble["radius_mm"] * SCAN_PX_PER_MM * 1.65))),
                (0, 0, 0),
                2,
            )


def _fill_identity(image, field: dict, digits: dict[int, int]) -> None:
    for bubble in field["bubbles"]:
        position = int(bubble["position"])
        if digits.get(position) != int(bubble["digit"]):
            continue
        center = (
            int(round(bubble["x_mm"] * SCAN_PX_PER_MM)),
            int(round(bubble["y_mm"] * SCAN_PX_PER_MM)),
        )
        radius = max(2, int(round(bubble["radius_mm"] * SCAN_PX_PER_MM * 0.85)))
        cv2.circle(image, center, radius, (0, 0, 0), -1)


def _scan(client: TestClient, session_id: int, name: str, image) -> list[dict]:
    path = client.settings.uploads_dir / name
    assert cv2.imwrite(str(path), image)
    response = client.post(
        f"/api/v1/sessions/{session_id}/scan",
        files={"file": (name, path.read_bytes(), "image/png")},
    )
    assert response.status_code == 200, response.text
    return response.json()["outcomes"]


def test_full_workflow_from_roster_to_retake_and_anonymous(client, artifacts):
    # 1. Add students and questions with math, symbols and an uploaded image.
    students = {}
    for external_id, first, last in (
        ("900001", "Anna", "Kowalska"),
        ("900002", "Jan", "Nowak"),
        ("900003", "Ewa", "Zielińska"),
    ):
        student = _json(
            client.post(
                "/api/v1/students",
                json={
                    "first_name": first,
                    "last_name": last,
                    "external_id": external_id,
                    "group": "Rok 1 / Grupa A",
                    "active": True,
                },
            )
        )
        students[external_id] = student

    math_question = _json(
        client.post(
            "/api/v1/questions",
            json={
                "external_id": "E2E-MATH",
                "text": "Ile wynosi $1/2 + 1/4$?",
                "category": "matematyka",
                "tags": ["e2e", "math"],
                "difficulty": 2,
                "points": 1,
                "explanation": "Wspólny mianownik daje $3/4$.",
                "answers": [
                    {"text": "$3/4$", "is_correct": True},
                    {"text": "$1/2$", "is_correct": False},
                    {"text": "$1$", "is_correct": False},
                    {"text": "$1/4$", "is_correct": False},
                ],
            },
        )
    )
    symbol_question = _json(
        client.post(
            "/api/v1/questions",
            json={
                "external_id": "E2E-SYMBOL",
                "text": "Która litera grecka oznacza kąt alfa?",
                "category": "matematyka",
                "tags": ["e2e", "symbols"],
                "difficulty": 1,
                "points": 1,
                "answers": [
                    {"text": "$alpha$", "is_correct": True},
                    {"text": "$beta$", "is_correct": False},
                    {"text": "$gamma$", "is_correct": False},
                    {"text": "$pi$", "is_correct": False},
                ],
            },
        )
    )
    image_question = _json(
        client.post(
            "/api/v1/questions",
            json={
                "external_id": "E2E-IMAGE",
                "text": "Który kwadrat na obrazie jest czerwony?",
                "category": "e2e",
                "tags": ["e2e", "image"],
                "difficulty": 1,
                "points": 1,
                "answers": [
                    {"text": "Lewy", "is_correct": True},
                    {"text": "Prawy", "is_correct": False},
                    {"text": "Oba", "is_correct": False},
                    {"text": "Żaden", "is_correct": False},
                ],
            },
        )
    )
    uploaded = _json(
        client.post(
            f"/api/v1/questions/{image_question['id']}/image",
            files={"file": ("colour.png", _image_bytes(), "image/png")},
        )
    )
    assert uploaded["image_path"].startswith("questions/")
    assert client.get(f"/api/v1/questions/{image_question['id']}/image").status_code == 200
    multiple_question = _json(
        client.post(
            "/api/v1/questions",
            json={
                "external_id": "E2E-MULTIPLE",
                "text": "Które liczby są parzyste?",
                "category": "matematyka",
                "tags": ["e2e", "multiple"],
                "difficulty": 1,
                "points": 1,
                "answers": [
                    {"text": "$2$", "is_correct": True},
                    {"text": "$3$", "is_correct": False},
                    {"text": "$4$", "is_correct": True},
                    {"text": "$5$", "is_correct": False},
                ],
            },
        )
    )
    assert multiple_question["kind"] == "multiple"

    question_ids = [
        math_question["id"],
        symbol_question["id"],
        image_question["id"],
        multiple_question["id"],
    ]
    for question, artifact_name in (
        (math_question, "question-math-preview.png"),
        (symbol_question, "question-symbol-preview.png"),
        (image_question, "question-image-preview.png"),
    ):
        preview = client.post(
            "/api/v1/preview/question",
            json={
                "text": question["text"],
                "answers": [answer["text"] for answer in question["answers"]],
                "image_path": question.get("image_path"),
            },
        )
        assert preview.status_code == 200, preview.text
        assert preview.content.startswith(b"\x89PNG")
        _save_bytes(artifacts, artifact_name, preview.content)

    # 2. Create a question set/exam and a named session for the group.
    exam = _json(
        client.post(
            "/api/v1/exams",
            json={
                "title": "Egzamin E2E",
                "question_ids": question_ids,
                "variants": 2,
                "shuffle_questions": True,
                "shuffle_answers": True,
                "negative_points": 0,
                "is_retake": False,
            },
        )
    )
    assert exam["questions"] == 4
    session = _json(
        client.post(
            "/api/v1/sessions",
            json={
                "exam_id": exam["id"],
                "name": "Sprawdzian E2E",
                "group_name": "Rok 1 / Grupa A",
                "date": "2026-12-16",
            },
        )
    )
    session_id = session["id"]
    detail = _json(client.get(f"/api/v1/sessions/{session_id}"))
    assert len(detail["copies"]) == 3
    assert {copy["student_id"] for copy in detail["copies"]} == set(students)
    built = _json(client.post(f"/api/v1/sessions/{session_id}/build"))
    pdf = Path(built["questions_pdf"])
    answers_pdf = Path(built["answers_pdf"])
    assert pdf.is_file() and answers_pdf.is_file()
    _save_file(artifacts, "exam-questions.pdf", pdf)
    _save_file(artifacts, "exam-answers.pdf", answers_pdf)

    workdir = pdf.parent / f"session-{session_id}"
    spec = json.loads((workdir / "spec.json").read_text())
    geometry = spec["geometry"]
    assert geometry["style"] == "grid"
    assert geometry["grid"]["table_columns"] >= 1
    copied_images = list((workdir / "questions").glob("*.png"))
    assert copied_images
    assert Image.open(copied_images[0]).mode == "L"
    source = (workdir / "main.typ").read_text()
    assert "#image(q.image" in source
    assert "1/2 + 1/4" in (workdir / "spec.json").read_text()
    document = pdfium.PdfDocument(str(pdf))
    first_page = document[0]
    first_text = first_page.get_textpage().get_text_range()
    for needle in (
        "Egzamin E2E",
        "Ile wynosi",
        "Która litera grecka",
        "Który kwadrat",
        "Które liczby",
    ):
        assert needle in first_text
    page_pixels = np.array(first_page.render(scale=2.0).to_pil().convert("RGB"))
    assert (page_pixels.mean(axis=2) < 100).sum() > 5000

    with client.database.session() as db:
        copies = list(
            db.scalars(
                select(Copy).where(Copy.session_id == session_id).order_by(Copy.id)
            )
        )
        keys = {copy.code: copy.key_data for copy in copies}
        code_by_student = {copy.student.external_id: copy.code for copy in copies}

    # 3. Print, fill and scan copies with full, half and cancelled answers.
    answer_pages = _answer_pages(answers_pdf, geometry)
    assert set(answer_pages) == set(keys)
    plans = {
        "900001": ("all", 4.0),
        "900002": ("half", 2.0),
        "900003": ("cancel", 0.0),
    }
    for external_id, (mode, expected_score) in plans.items():
        code = code_by_student[external_id]
        image = answer_pages[code].copy()
        _fill_answer_sheet(image, geometry, keys[code], mode)
        if external_id == "900001":
            scan_path = artifacts / "answered-scan.png"
            cv2.imwrite(str(scan_path), image)
        outcomes = _scan(client, session_id, f"e2e-{external_id}.png", image)
        assert len(outcomes) == 1
        assert outcomes[0]["status"] == "ok"
        assert outcomes[0]["copy_code"] == code

    detail = _json(client.get(f"/api/v1/sessions/{session_id}"))
    assert detail["status"] == "graded"
    assert detail["graded"] == 3
    by_student = {copy["student_id"]: copy for copy in detail["copies"]}
    for external_id, (_mode, expected_score) in plans.items():
        assert by_student[external_id]["score"] == pytest.approx(expected_score)
        assert by_student[external_id]["max_score"] == pytest.approx(4.0)
        assert by_student[external_id]["status"] == "graded"

    results_csv = client.get(f"/api/v1/sessions/{session_id}/results.csv")
    assert results_csv.status_code == 200
    _save_bytes(artifacts, "results.csv", results_csv.content)
    rows = {
        row["external_id"]: row
        for row in csv.DictReader(io.StringIO(results_csv.content.decode("utf-8-sig")))
    }
    assert float(rows["900001"]["score"]) == pytest.approx(4.0)
    assert float(rows["900002"]["score"]) == pytest.approx(2.0)
    assert float(rows["900003"]["score"]) == pytest.approx(0.0)

    # 4. Create a retake question set and a retake session for failed students.
    retake_exam = _json(
        client.post(
            "/api/v1/exams",
            json={
                "title": "Test poprawkowy - Egzamin E2E",
                "question_ids": [math_question["id"], symbol_question["id"]],
                "variants": 1,
                "shuffle_questions": False,
                "shuffle_answers": False,
                "is_retake": True,
            },
        )
    )
    assert retake_exam["is_retake"] is True
    retake = _json(
        client.post(
            f"/api/v1/sessions/{session_id}/retake-failed",
            json={"threshold": 75, "exam_id": retake_exam["id"]},
        )
    )
    retake_id = retake["id"]
    assert retake["copies"] == 2
    retake_detail = _json(client.get(f"/api/v1/sessions/{retake_id}"))
    assert {copy["student_id"] for copy in retake_detail["copies"]} == {
        "900002",
        "900003",
    }
    original_codes = set(keys)
    assert not original_codes & {copy["code"] for copy in retake_detail["copies"]}
    retake_built = _json(client.post(f"/api/v1/sessions/{retake_id}/build"))
    retake_pdf = Path(retake_built["questions_pdf"])
    retake_answers = Path(retake_built["answers_pdf"])
    assert retake_pdf.is_file() and retake_answers.is_file()
    _save_file(artifacts, "retake-questions.pdf", retake_pdf)
    _save_file(artifacts, "retake-answers.pdf", retake_answers)
    retake_spec = json.loads(
        (retake_pdf.parent / f"session-{retake_id}" / "spec.json").read_text()
    )
    retake_pages = _answer_pages(retake_answers, retake_spec["geometry"])
    with client.database.session() as db:
        retake_copies = list(
            db.scalars(
                select(Copy).where(Copy.session_id == retake_id).order_by(Copy.id)
            )
        )
        retake_keys = {copy.code: copy.key_data for copy in retake_copies}
        retake_code = next(
            copy.code for copy in retake_copies if copy.student.external_id == "900002"
        )
    retake_image = retake_pages[retake_code].copy()
    _fill_answer_sheet(
        retake_image, retake_spec["geometry"], retake_keys[retake_code], "all"
    )
    outcomes = _scan(client, retake_id, "e2e-retake.png", retake_image)
    assert outcomes[0]["status"] == "ok"
    retake_detail = _json(client.get(f"/api/v1/sessions/{retake_id}"))
    retake_copy = next(
        copy for copy in retake_detail["copies"] if copy["student_id"] == "900002"
    )
    assert retake_copy["score"] == pytest.approx(2.0)
    assert retake_copy["max_score"] == pytest.approx(2.0)

    # 5. Anonymous answer sheets: match by filled index number and group digits.
    templates = _json(client.get("/api/v1/templates"))["templates"]
    anonymous_template = next(
        template for template in templates if template["name"] == "Anonimowy"
    )
    anonymous_exam = _json(
        client.post(
            "/api/v1/exams",
            json={
                "title": "Egzamin anonimowy E2E",
                "question_ids": question_ids,
                "template_id": anonymous_template["id"],
                "variants": 1,
                "shuffle_questions": True,
                "shuffle_answers": True,
            },
        )
    )
    anonymous_session = _json(
        client.post(
            "/api/v1/sessions",
            json={
                "exam_id": anonymous_exam["id"],
                "name": "Anonimowy E2E",
                "date": "2026-12-16",
                "anonymous_count": 2,
                "template_id": anonymous_template["id"],
            },
        )
    )
    anonymous_id = anonymous_session["id"]
    assert anonymous_session["copies"] == 2
    anonymous_built = _json(client.post(f"/api/v1/sessions/{anonymous_id}/build"))
    anonymous_pdf = Path(anonymous_built["questions_pdf"])
    anonymous_answers = Path(anonymous_built["answers_pdf"])
    _save_file(artifacts, "anonymous-questions.pdf", anonymous_pdf)
    _save_file(artifacts, "anonymous-answers.pdf", anonymous_answers)
    anonymous_spec = json.loads(
        (anonymous_pdf.parent / f"session-{anonymous_id}" / "spec.json").read_text()
    )
    anonymous_geometry = anonymous_spec["geometry"]
    assert anonymous_geometry["identity"]["student_id"]["digits"] == 6
    assert anonymous_geometry["identity"]["group"]["digits"] == 2
    anonymous_pages = _answer_pages(anonymous_answers, anonymous_geometry)
    with client.database.session() as db:
        anonymous_copies = list(
            db.scalars(
                select(Copy)
                .where(Copy.session_id == anonymous_id)
                .order_by(Copy.id)
            )
        )
        anonymous_keys = {copy.code: copy.key_data for copy in anonymous_copies}
    codes = [copy.code for copy in anonymous_copies]

    first = anonymous_pages[codes[0]].copy()
    _fill_identity(
        first,
        anonymous_geometry["identity"]["student_id"],
        {0: 9, 1: 0, 2: 0, 3: 0, 4: 0, 5: 1},
    )
    _fill_identity(first, anonymous_geometry["identity"]["group"], {0: 0, 1: 7})
    _fill_answer_sheet(first, anonymous_geometry, anonymous_keys[codes[0]], "all")
    cv2.imwrite(str(artifacts / "anonymous-scan.png"), first)
    outcomes = _scan(client, anonymous_id, "anonymous-1.png", first)
    assert outcomes[0]["status"] == "ok"
    assert outcomes[0]["copy_code"] == codes[0]

    second = anonymous_pages[codes[1]].copy()
    _fill_identity(
        second,
        anonymous_geometry["identity"]["student_id"],
        {0: 9, 1: 9, 2: 9, 3: 9, 4: 9, 5: 9},
    )
    _fill_identity(second, anonymous_geometry["identity"]["group"], {0: 0, 1: 2})
    outcomes = _scan(client, anonymous_id, "anonymous-2.png", second)
    assert outcomes[0]["status"] == "ok"
    assert outcomes[0]["copy_code"] == codes[1]

    with client.database.session() as db:
        scans = list(
            db.scalars(
                select(Scan)
                .where(Scan.session_id == anonymous_id)
                .order_by(Scan.id)
            )
        )
        assert len(scans) == 2
        matched = next(scan for scan in scans if scan.copy_id == anonymous_copies[0].id)
        assert matched.student_id == "900001"
        assert matched.group_name == "07"
        assert "dopasowano ucznia" in (matched.message or "")
        unmatched = next(scan for scan in scans if scan.copy_id == anonymous_copies[1].id)
        assert unmatched.student_id == "999999"
        assert unmatched.group_name == "02"
        assert "nie znaleziono ucznia" in (unmatched.message or "")

    anonymous_detail = _json(client.get(f"/api/v1/sessions/{anonymous_id}"))
    assert anonymous_detail["status"] == "graded"
    anonymous_copies_detail = {
        copy["code"]: copy for copy in anonymous_detail["copies"]
    }
    matched_copy = anonymous_copies_detail[codes[0]]
    assert matched_copy["student"] == "Anna Kowalska"
    assert matched_copy["score"] == pytest.approx(4.0)
    assert matched_copy["max_score"] == pytest.approx(4.0)
    unmatched_copy = anonymous_copies_detail[codes[1]]
    assert unmatched_copy["student"] is None
    assert unmatched_copy["score"] == pytest.approx(0.0)

    anonymous_csv = client.get(f"/api/v1/sessions/{anonymous_id}/results.csv")
    assert anonymous_csv.status_code == 200
    assert "Anna Kowalska" in anonymous_csv.content.decode("utf-8-sig")
