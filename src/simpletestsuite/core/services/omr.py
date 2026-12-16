"""Optical mark reading for generated answer sheets.

The reader relies on the four ArUco markers printed in the corners: their IDs
map a photographed page onto the millimetre coordinate system used to print the
bubbles.  This is deliberately simpler and more robust than guessing a grid from
the page border, and it works with phone photos, flatbed scans and rotated pages.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import cv2
import numpy as np

from ..typst.layout import SEGMENT_DIGITS

MARKER_DICT = cv2.aruco.DICT_4X4_50
MARKER_IDS = (0, 1, 2, 3)
DEFAULT_PX_PER_MM = 8.0
FILL_THRESHOLD = 0.32
AMBIGUOUS_THRESHOLD = 0.16
CANCEL_THRESHOLD = 0.12


class OmrError(RuntimeError):
    pass


@dataclass
class BubbleReading:
    question: int
    option: int
    fill: float
    filled: bool
    ambiguous: bool = False
    cancelled: bool = False
    cancel_fill: float = 0.0


@dataclass
class PageRead:
    copy_code: str | None
    answers: dict[str, list[int]]
    bubbles: list[BubbleReading] = field(default_factory=list)
    markers_found: int = 0
    qr_found: bool = False
    status: str = "ok"
    message: str = ""
    warped: np.ndarray | None = None
    student_id: str | None = None
    group_number: str | None = None

    @property
    def confidence(self) -> float:
        if not self.bubbles:
            return 0.0
        strong = sum(1 for b in self.bubbles if b.filled and b.fill > 0.5)
        return round(strong / max(1, len(self.answers)), 3)


def _to_gray(image: np.ndarray) -> np.ndarray:
    if image.ndim == 3:
        return cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    return image


def render_pdf_pages(pdf_path: str | Path, dpi: int = 200) -> list[np.ndarray]:
    import pypdfium2 as pdfium

    pdf = pdfium.PdfDocument(str(pdf_path))
    pages: list[np.ndarray] = []
    for index in range(len(pdf)):
        bitmap = pdf[index].render(scale=dpi / 72.0)
        array = bitmap.to_numpy()
        if array.ndim == 3 and array.shape[2] == 4:
            array = array[:, :, :3]
        if array.ndim == 3:
            array = cv2.cvtColor(array, cv2.COLOR_RGB2BGR)
        pages.append(array)
    return pages


def load_pages(path: str | Path, dpi: int = 200) -> list[np.ndarray]:
    path = Path(path)
    if path.suffix.lower() == ".pdf":
        return render_pdf_pages(path, dpi)
    image = cv2.imread(str(path), cv2.IMREAD_COLOR)
    if image is None:
        raise OmrError(f"cannot read image: {path}")
    return [image]


def detect_markers(gray: np.ndarray) -> dict[int, tuple[float, float]]:
    dictionary = cv2.aruco.getPredefinedDictionary(MARKER_DICT)
    params = cv2.aruco.DetectorParameters()
    params.cornerRefinementMethod = cv2.aruco.CORNER_REFINE_SUBPIX
    detector = cv2.aruco.ArucoDetector(dictionary, params)
    corners, ids, _rejected = detector.detectMarkers(gray)
    found: dict[int, tuple[float, float]] = {}
    if ids is None:
        return found
    for marker_id, corner in zip(ids.ravel().tolist(), corners):
        points = corner.reshape(-1, 2)
        found[int(marker_id)] = (float(points[:, 0].mean()), float(points[:, 1].mean()))
    return found


def _homography_to_sheet(
    found: dict[int, tuple[float, float]], geometry: dict[str, Any], px_per_mm: float
):
    if not all(marker_id in found for marker_id in MARKER_IDS):
        return None
    src = np.array([found[marker_id] for marker_id in MARKER_IDS], dtype=np.float32)
    by_id = {m["id"]: m for m in geometry["markers"]}
    dst = np.array(
        [
            [by_id[marker_id]["x_mm"] * px_per_mm, by_id[marker_id]["y_mm"] * px_per_mm]
            for marker_id in MARKER_IDS
        ],
        dtype=np.float32,
    )
    return cv2.getPerspectiveTransform(src, dst)


def _decode_qr(image: np.ndarray) -> str | None:
    detector = cv2.QRCodeDetector()
    try:
        value, _points, _straight = detector.detectAndDecode(image)
    except cv2.error:
        return None
    value = (value or "").strip()
    return value or None


def _bubble_fill(binary: np.ndarray, x: float, y: float, radius: float) -> float:
    mask = np.zeros(binary.shape, dtype=np.uint8)
    cv2.circle(mask, (int(round(x)), int(round(y))), max(1, int(round(radius))), 255, -1)
    total = int(cv2.countNonZero(mask))
    if total == 0:
        return 0.0
    return float(cv2.countNonZero(cv2.bitwise_and(binary, mask))) / total


def _ring_fill(binary: np.ndarray, x: float, y: float, inner: float, outer: float) -> float:
    mask = np.zeros(binary.shape, dtype=np.uint8)
    center = (int(round(x)), int(round(y)))
    cv2.circle(mask, center, max(1, int(round(outer))), 255, -1)
    cv2.circle(mask, center, max(0, int(round(inner))), 0, -1)
    total = int(cv2.countNonZero(mask))
    if total == 0:
        return 0.0
    return float(cv2.countNonZero(cv2.bitwise_and(binary, mask))) / total


def _rect_fill(binary: np.ndarray, x: float, y: float, width: float, height: float) -> float:
    left = max(0, int(round(x - width / 2)))
    top = max(0, int(round(y - height / 2)))
    right = min(binary.shape[1], int(round(x + width / 2)))
    bottom = min(binary.shape[0], int(round(y + height / 2)))
    if right <= left or bottom <= top:
        return 0.0
    area = binary[top:bottom, left:right]
    return float(np.count_nonzero(area)) / max(1, area.size)


def _read_segments(binary: np.ndarray, field: dict[str, Any], px_per_mm: float) -> str | None:
    result: list[str] = []
    found_any = False
    for position in range(int(field.get("digits", 0) or 0)):
        on: set[str] = set()
        for segment in field.get("segments", []):
            if int(segment.get("position", -1)) != position:
                continue
            fill = _rect_fill(
                binary,
                segment["x_mm"] * px_per_mm + 8,
                segment["y_mm"] * px_per_mm + 8,
                segment["width_mm"] * px_per_mm * 0.65,
                segment["height_mm"] * px_per_mm * 0.65,
            )
            if fill >= FILL_THRESHOLD:
                on.add(str(segment["segment"]))
        if not on:
            result.append("")
            continue
        found_any = True
        digit = SEGMENT_DIGITS.get(frozenset(on))
        if digit is None:
            return None
        result.append(digit)
    if not found_any:
        return None
    return "".join(result).strip() or None


def _read_group_letters(
    binary: np.ndarray, field: dict[str, Any], px_per_mm: float
) -> str | None:
    best = ""
    best_fill = 0.0
    for bubble in field.get("bubbles", []):
        fill = _bubble_fill(
            binary,
            bubble["x_mm"] * px_per_mm + 8,
            bubble["y_mm"] * px_per_mm + 8,
            bubble["radius_mm"] * px_per_mm * 0.72,
        )
        if fill > best_fill:
            best_fill = fill
            best = str(bubble.get("letter", ""))
    return best if best_fill >= FILL_THRESHOLD else None


def _read_digits(
    binary: np.ndarray, field: dict[str, Any], px_per_mm: float
) -> str | None:
    digits = int(field.get("digits", 0) or 0)
    if digits <= 0:
        return None
    if field.get("segments"):
        return _read_segments(binary, field, px_per_mm)
    result: list[str] = []
    for position in range(digits):
        best_digit = ""
        best_fill = 0.0
        for bubble in field.get("bubbles", []):
            if int(bubble.get("position", -1)) != position:
                continue
            fill = _bubble_fill(
                binary,
                bubble["x_mm"] * px_per_mm + 8,
                bubble["y_mm"] * px_per_mm + 8,
                bubble["radius_mm"] * px_per_mm * 0.72,
            )
            if fill > best_fill:
                best_fill = fill
                best_digit = str(bubble["digit"])
        result.append(best_digit if best_fill >= FILL_THRESHOLD else "")
    value = "".join(result).strip()
    return value or None


def read_page(
    image: np.ndarray,
    geometry: dict[str, Any],
    *,
    px_per_mm: float = DEFAULT_PX_PER_MM,
    fill_threshold: float = FILL_THRESHOLD,
) -> PageRead:
    gray = _to_gray(image)
    found = detect_markers(gray)
    if len(found) < 4:
        return PageRead(
            copy_code=None,
            answers={},
            markers_found=len(found),
            status="error",
            message=f"Nie widzę czterech narożnych znaczków (jest {len(found)}/4).",
        )

    matrix = _homography_to_sheet(found, geometry, px_per_mm)
    if matrix is None:
        return PageRead(
            copy_code=None,
            answers={},
            markers_found=len(found),
            status="error",
            message="Nie udało się wyrównać zdjęcia.",
        )

    page = geometry["page_mm"]
    width = int(round(page["width"] * px_per_mm))
    height = int(round(page["height"] * px_per_mm))
    warped = cv2.warpPerspective(gray, matrix, (width, height), flags=cv2.INTER_LINEAR)
    warped = cv2.copyMakeBorder(warped, 8, 8, 8, 8, cv2.BORDER_CONSTANT, value=255)

    code = _decode_qr(warped) or _decode_qr(gray)

    _thr, binary = cv2.threshold(
        warped, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU
    )
    cancel_circles = bool(geometry.get("cancel_circles", False))
    bubbles: list[BubbleReading] = []
    by_question: dict[int, list[int]] = {}
    for bubble in geometry["bubbles"]:
        x = (bubble["x_mm"] * px_per_mm) + 8
        y = (bubble["y_mm"] * px_per_mm) + 8
        radius_mm = bubble["radius_mm"]
        radius = radius_mm * px_per_mm * 0.72
        fill = _bubble_fill(binary, x, y, radius)
        filled = fill >= fill_threshold
        ambiguous = (not filled) and fill >= AMBIGUOUS_THRESHOLD
        cancel_fill = 0.0
        cancelled = False
        if filled and cancel_circles:
            cancel_fill = _ring_fill(
                binary,
                x,
                y,
                radius_mm * px_per_mm * 1.35,
                radius_mm * px_per_mm * 2.15,
            )
            cancelled = cancel_fill >= CANCEL_THRESHOLD
        bubbles.append(
            BubbleReading(
                question=int(bubble["question"]),
                option=int(bubble["option"]),
                fill=round(fill, 3),
                filled=filled,
                ambiguous=ambiguous,
                cancelled=cancelled,
                cancel_fill=round(cancel_fill, 3),
            )
        )
        if filled and not cancelled:
            by_question.setdefault(int(bubble["question"]), []).append(int(bubble["option"]))

    identity = geometry.get("identity") or {}
    student_id = _read_digits(
        binary, identity.get("student_id") or {}, px_per_mm
    )
    if identity.get("group_letters"):
        group_number = _read_group_letters(
            binary, identity["group_letters"], px_per_mm
        )
    else:
        group_number = _read_digits(binary, identity.get("group") or {}, px_per_mm)

    question_count = len(geometry["labels"])
    answers = {str(index + 1): sorted(by_question.get(index, [])) for index in range(question_count)}
    return PageRead(
        copy_code=code,
        answers=answers,
        bubbles=bubbles,
        markers_found=len(found),
        qr_found=code is not None,
        status="ok",
        warped=warped,
        student_id=student_id,
        group_number=group_number,
    )


def read_document(
    path: str | Path,
    geometry: dict[str, Any],
    *,
    dpi: int = 200,
    px_per_mm: float = DEFAULT_PX_PER_MM,
    fill_threshold: float = FILL_THRESHOLD,
) -> list[PageRead]:
    pages = load_pages(path, dpi=dpi)
    results: list[PageRead] = []
    for image in pages:
        results.append(
            read_page(
                image,
                geometry,
                px_per_mm=px_per_mm,
                fill_threshold=fill_threshold,
            )
        )
    return results
