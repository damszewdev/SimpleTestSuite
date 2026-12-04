from __future__ import annotations

import cv2
import numpy as np
import segno

from simpletestsuite.services.omr import read_page
from simpletestsuite.typst.layout import answer_sheet_geometry, default_layout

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
