from __future__ import annotations

import cv2
import numpy as np
import pypdfium2 as pdfium
import segno

from simpletestsuite.core.services.omr import SEGMENT_DIGITS, read_page
from simpletestsuite.core.typst.layout import AnswerSheetBlock, answer_sheet_geometry, default_layout
from simpletestsuite.core.typst.render import render_layout_preview

PX_PER_MM = 8.0


def _synthetic_sheet(qr_path, code: str = "TEST-0001", marked: dict[int, list[int]] | None = None):
    geometry = answer_sheet_geometry(default_layout(), question_count=5, max_options=4)
    page = geometry["page_mm"]
    width = int(page["width"] * PX_PER_MM)
    height = int(page["height"] * PX_PER_MM)
    image = np.full((height, width, 3), 255, dtype=np.uint8)

    dictionary = cv2.aruco.getPredefinedDictionary(cv2.aruco.DICT_4X4_50)
    for marker in geometry["markers"]:
        size = int(marker["size_mm"] * PX_PER_MM)
        marker_image = cv2.aruco.generateImageMarker(dictionary, marker["id"], size)
        marker_image = cv2.cvtColor(marker_image, cv2.COLOR_GRAY2BGR)
        x = int(marker["x_mm"] * PX_PER_MM - size / 2)
        y = int(marker["y_mm"] * PX_PER_MM - size / 2)
        image[y : y + size, x : x + size] = marker_image

    qr = geometry["qr"]
    qr_size = int(qr["size_mm"] * PX_PER_MM)
    segno.make(code, error="m", micro=False).save(str(qr_path), scale=8, border=4)
    qr_image = cv2.imread(str(qr_path), cv2.IMREAD_COLOR)
    qr_image = cv2.resize(qr_image, (qr_size, qr_size), interpolation=cv2.INTER_NEAREST)
    x = int(qr["x_mm"] * PX_PER_MM)
    y = int(qr["y_mm"] * PX_PER_MM)
    image[y : y + qr_size, x : x + qr_size] = qr_image

    marked = marked or {}
    for bubble in geometry["bubbles"]:
        center = (
            int(bubble["x_mm"] * PX_PER_MM),
            int(bubble["y_mm"] * PX_PER_MM),
        )
        half = int(bubble["radius_mm"] * PX_PER_MM)
        top_left = (center[0] - half, center[1] - half)
        bottom_right = (center[0] + half, center[1] + half)
        if bubble["option"] in marked.get(bubble["question"], []):
            cv2.rectangle(image, top_left, bottom_right, (0, 0, 0), -1)
        else:
            cv2.rectangle(image, top_left, bottom_right, (40, 40, 40), 2)
    return image, geometry


def _perspective(image: np.ndarray) -> np.ndarray:
    height, width = image.shape[:2]
    source = np.float32([[0, 0], [width, 0], [width, height], [0, height]])
    target = np.float32([[60, 40], [width - 30, 90], [width - 5, height - 20], [30, height - 60]])
    background = np.full((int(height * 1.1), int(width * 1.1), 3), 190, dtype=np.uint8)
    matrix = cv2.getPerspectiveTransform(source, target)
    warped = cv2.warpPerspective(image, matrix, (background.shape[1], background.shape[0]))
    noise = np.random.default_rng(3).normal(0, 2, warped.shape).astype(np.int16)
    return np.clip(warped.astype(np.int16) + noise, 0, 255).astype(np.uint8)


def test_read_page_plain_sheet(tmp_path):
    marked = {0: [0], 1: [2], 2: [], 3: [3], 4: [1]}
    image, geometry = _synthetic_sheet(tmp_path / "qr.png", marked=marked)
    result = read_page(image, geometry, px_per_mm=PX_PER_MM)
    assert result.status == "ok"
    assert result.markers_found == 4
    assert result.copy_code == "TEST-0001"
    assert result.answers == {"1": [0], "2": [2], "3": [], "4": [3], "5": [1]}


def test_read_page_survives_perspective_and_noise(tmp_path):
    marked = {0: [1], 1: [0], 2: [2], 3: [3], 4: [0, 2]}
    image, geometry = _synthetic_sheet(tmp_path / "qr.png", marked=marked)
    result = read_page(_perspective(image), geometry, px_per_mm=PX_PER_MM)
    assert result.status == "ok"
    assert result.copy_code == "TEST-0001"
    assert result.answers["1"] == [1]
    assert result.answers["5"] == [0, 2]


def test_read_page_reports_missing_markers(tmp_path):
    image = np.full((1200, 900, 3), 255, dtype=np.uint8)
    _image, geometry = _synthetic_sheet(tmp_path / "qr.png")
    result = read_page(image, geometry, px_per_mm=PX_PER_MM)
    assert result.status == "error"
    assert result.markers_found == 0
    assert "narożn" in result.message


def test_grid_sheet_segment_identity_and_cancelled_answer(tmp_path):
    layout = default_layout()
    layout.blocks = [
        AnswerSheetBlock(
            style="grid",
            header_style="standard",
            identity_style="segments",
            student_id_digits=3,
            group_digits=2,
            show_name=False,
        )
        if block.type == "answer_sheet"
        else block
        for block in layout.blocks
    ]
    pdf = render_layout_preview(layout, tmp_path, question_count=10, max_options=4)
    document = pdfium.PdfDocument(str(pdf))
    page = document[len(document) - 1]
    dpi = 200
    px = dpi / 25.4
    rgb = np.array(page.render(scale=dpi / 72).to_pil().convert("RGB"))
    image = np.ascontiguousarray(rgb[:, :, ::-1])
    geometry = answer_sheet_geometry(layout, 10, 4)

    marked = {0: [0], 1: [2], 2: [3], 3: [1]}
    cancelled = {(2, 3)}
    for bubble in geometry["bubbles"]:
        if bubble["option"] not in marked.get(bubble["question"], []):
            continue
        x = int(bubble["x_mm"] * px)
        y = int(bubble["y_mm"] * px)
        r = int(bubble["radius_mm"] * px * 0.8)
        cv2.rectangle(image, (x - r, y - r), (x + r, y + r), (0, 0, 0), -1)
        if (bubble["question"], bubble["option"]) in cancelled:
            cv2.circle(image, (x, y), int(bubble["radius_mm"] * px * 1.65), (0, 0, 0), 2)

    inverse = {digit: segments for segments, digit in SEGMENT_DIGITS.items()}
    for field_name, value in (("student_id", "123"), ("group", "45")):
        field = geometry["identity"][field_name]
        for position, digit in enumerate(value):
            on = inverse[digit]
            for segment in field["segments"]:
                if int(segment["position"]) != position or segment["segment"] not in on:
                    continue
                x = int(segment["x_mm"] * px)
                y = int(segment["y_mm"] * px)
                w = int(segment["width_mm"] * px)
                h = int(segment["height_mm"] * px)
                cv2.rectangle(image, (x - w // 2, y - h // 2), (x + w // 2, y + h // 2), (0, 0, 0), -1)
            # Continuous pen strokes also pass through the small connector squares.
            for junction in field.get("junctions", []):
                if int(junction["position"]) != position:
                    continue
                x = int(junction["x_mm"] * px)
                y = int(junction["y_mm"] * px)
                w = int(junction["width_mm"] * px)
                h = int(junction["height_mm"] * px)
                cv2.rectangle(image, (x - w // 2, y - h // 2), (x + w // 2, y + h // 2), (0, 0, 0), -1)

    result = read_page(image, geometry, px_per_mm=px)
    assert result.status == "ok"
    assert result.copy_code == "PREVIEW-0001"
    assert result.student_id == "123"
    assert result.group_number == "45"
    assert result.answers["1"] == [0]
    assert result.answers["2"] == [2]
    assert result.answers["3"] == []
    assert result.answers["4"] == [1]
    cancelled_bubbles = [bubble for bubble in result.bubbles if bubble.cancelled]
    assert len(cancelled_bubbles) == 1
    assert (cancelled_bubbles[0].question, cancelled_bubbles[0].option) == (2, 3)


def test_boxed_sheet_reads_group_letters(tmp_path):
    layout = default_layout()
    layout.blocks = [
        AnswerSheetBlock(
            style="grid",
            header_style="boxes",
            identity_style="segments",
            group_letters=True,
            student_id_digits=3,
            show_legend=True,
        )
        if block.type == "answer_sheet"
        else block
        for block in layout.blocks
    ]
    pdf = render_layout_preview(layout, tmp_path, question_count=10, max_options=4)
    document = pdfium.PdfDocument(str(pdf))
    page = document[len(document) - 1]
    dpi = 200
    px = dpi / 25.4
    rgb = np.array(page.render(scale=dpi / 72).to_pil().convert("RGB"))
    image = np.ascontiguousarray(rgb[:, :, ::-1])
    geometry = answer_sheet_geometry(layout, 10, 4)

    bubble = next(
        item
        for item in geometry["identity"]["group_letters"]["bubbles"]
        if item["letter"] == "B"
    )
    x = int(bubble["x_mm"] * px)
    y = int(bubble["y_mm"] * px)
    r = int(bubble["radius_mm"] * px * 0.8)
    cv2.rectangle(image, (x - r, y - r), (x + r, y + r), (0, 0, 0), -1)

    result = read_page(image, geometry, px_per_mm=px)
    assert result.status == "ok"
    assert result.group_number == "B"
