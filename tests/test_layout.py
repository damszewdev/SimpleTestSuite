"""Tests for simpletestsuite.core.typst.layout: model validation and sheet geometry."""

from __future__ import annotations

import copy
import hashlib
import json
from pathlib import Path

import pytest

from simpletestsuite.core.typst.layout import (
    AnswerSheetBlock,
    Layout,
    LayoutError,
    PageCfg,
    PAGE_SIZES_MM,
    answer_sheet_geometry,
    default_layout,
    parse_layout,
)

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_JSON = ROOT / "src/simpletestsuite/builtin_templates/default.json"
LAYOUT_PY = ROOT / "src/simpletestsuite/core/typst/layout.py"

# Captured at import: the last test asserts nothing in this file rewrote the source.
LAYOUT_PY_SHA256 = hashlib.sha256(LAYOUT_PY.read_bytes()).hexdigest()


def _default_json_dict() -> dict:
    return json.loads(DEFAULT_JSON.read_text(encoding="utf-8"))


def _sheet_layout(**overrides) -> Layout:
    """Default layout with the answer-sheet block overridden."""
    layout = default_layout()
    layout.blocks = [
        AnswerSheetBlock(**overrides) if b.type == "answer_sheet" else b
        for b in layout.blocks
    ]
    return layout


# --- parsing ---------------------------------------------------------------


def test_parse_layout_accepts_default_json_text():
    layout = parse_layout(DEFAULT_JSON.read_text(encoding="utf-8"))
    assert isinstance(layout, Layout)
    assert layout.page.size == "a4" and layout.page.orientation == "portrait"
    assert layout.answer_sheet is not None
    assert layout.answer_sheet.columns == 3
    assert [b.type for b in layout.blocks] == [
        "header",
        "student_info",
        "instructions",
        "questions",
        "answer_sheet",
        "footer",
    ]


def test_parse_layout_accepts_default_json_dict():
    layout = parse_layout(_default_json_dict())
    assert isinstance(layout, Layout)
    assert layout.block("questions") is not None


def test_default_layout_round_trips_through_model_dump():
    original = default_layout()
    data = original.model_dump()
    assert isinstance(data, dict)
    parsed = parse_layout(data)
    assert parsed == original
    assert parsed.model_dump() == data


def test_default_answer_sheet_uses_unified_visual_style():
    sheet = default_layout().answer_sheet
    assert sheet is not None
    assert sheet.style == "grid"
    assert sheet.header_style == "boxes"
    assert sheet.identity_style == "segments"
    assert sheet.group_letters is True
    assert sheet.student_id_digits == 6
    assert sheet.show_legend is True
    assert sheet.cancel_circles is True


# --- page sizes ------------------------------------------------------------


@pytest.mark.parametrize("size", ["a4", "a5", "letter"])
def test_page_size_portrait(size):
    w, h = PageCfg(size=size, orientation="portrait").size_mm()
    assert (w, h) == PAGE_SIZES_MM[size]
    assert w < h


@pytest.mark.parametrize("size", ["a4", "a5", "letter"])
def test_page_size_landscape_swaps_dimensions(size):
    pw, ph = PageCfg(size=size, orientation="portrait").size_mm()
    lw, lh = PageCfg(size=size, orientation="landscape").size_mm()
    assert (lw, lh) == (ph, pw)


def test_specific_page_sizes():
    assert PageCfg(size="a4").size_mm() == (210.0, 297.0)
    assert PageCfg(size="letter").size_mm() == (215.9, 279.4)
    assert PageCfg(size="a5").size_mm() == (148.0, 210.0)
    assert PageCfg(size="a4", orientation="landscape").size_mm() == (297.0, 210.0)


# --- invalid layouts -------------------------------------------------------


def test_layout_without_questions_block_raises():
    data = _default_json_dict()
    data["blocks"] = [b for b in data["blocks"] if b["type"] != "questions"]
    with pytest.raises(ValueError, match="exactly one questions"):
        parse_layout(data)


def test_layout_with_two_questions_blocks_raises():
    data = _default_json_dict()
    questions = next(b for b in data["blocks"] if b["type"] == "questions")
    data["blocks"].append(copy.deepcopy(questions))
    with pytest.raises(ValueError, match="exactly one questions"):
        parse_layout(data)


def test_layout_with_two_answer_sheet_blocks_raises():
    data = _default_json_dict()
    sheet = next(b for b in data["blocks"] if b["type"] == "answer_sheet")
    data["blocks"].append(copy.deepcopy(sheet))
    with pytest.raises(ValueError, match="at most one answer_sheet"):
        parse_layout(data)


def test_layout_error_is_a_value_error():
    assert issubclass(LayoutError, ValueError)


# --- geometry: counts, markers, bounds -------------------------------------

Q_COUNT, OPT_COUNT = 10, 4


@pytest.fixture(scope="module")
def geom() -> dict:
    return answer_sheet_geometry(default_layout(), Q_COUNT, OPT_COUNT)


def test_geometry_counts(geom):
    assert len(geom["bubbles"]) == Q_COUNT * OPT_COUNT == 40
    assert len(geom["labels"]) == Q_COUNT == 10
    assert len(geom["markers"]) == 4
    assert {b["question"] for b in geom["bubbles"]} == set(range(Q_COUNT))
    assert {b["option"] for b in geom["bubbles"]} == set(range(OPT_COUNT))


def test_geometry_markers_run_tl_tr_br_bl(geom):
    markers = sorted(geom["markers"], key=lambda m: m["id"])
    assert [m["id"] for m in markers] == [0, 1, 2, 3]
    w, h = geom["page_mm"]["width"], geom["page_mm"]["height"]
    xs = [m["x_mm"] for m in markers]
    ys = [m["y_mm"] for m in markers]
    assert min(xs) == markers[0]["x_mm"] == markers[3]["x_mm"]  # left pair
    assert max(xs) == markers[1]["x_mm"] == markers[2]["x_mm"]  # right pair
    assert min(ys) == markers[0]["y_mm"] == markers[1]["y_mm"]  # top pair
    assert max(ys) == markers[2]["y_mm"] == markers[3]["y_mm"]  # bottom pair
    # explicit corners
    assert (markers[0]["x_mm"], markers[0]["y_mm"]) == (pytest.approx(17.0), pytest.approx(17.0))
    assert markers[1]["x_mm"] == pytest.approx(w - 17.0)
    assert markers[2]["x_mm"] == pytest.approx(w - 17.0)
    assert markers[2]["y_mm"] == pytest.approx(h - 17.0)
    assert markers[3]["y_mm"] == pytest.approx(h - 17.0)


def test_geometry_every_bubble_has_radius_and_label(geom):
    for bubble in geom["bubbles"]:
        assert bubble["radius_mm"] > 0, bubble
        assert isinstance(bubble["label"], str) and bubble["label"], bubble
    # 4 options are lettered A-D on every question
    for q in range(Q_COUNT):
        letters = [b["label"] for b in geom["bubbles"] if b["question"] == q]
        assert letters == ["A", "B", "C", "D"]


def test_geometry_coordinates_inside_page_bounds(geom):
    w, h = geom["page_mm"]["width"], geom["page_mm"]["height"]

    for marker in geom["markers"]:
        half = marker["size_mm"] / 2
        assert 0 <= marker["x_mm"] - half and marker["x_mm"] + half <= w, marker
        assert 0 <= marker["y_mm"] - half and marker["y_mm"] + half <= h, marker

    for bubble in geom["bubbles"]:
        r = bubble["radius_mm"]
        assert 0 <= bubble["x_mm"] - r and bubble["x_mm"] + r <= w, bubble
        assert 0 <= bubble["y_mm"] - r and bubble["y_mm"] + r <= h, bubble

    for label in geom["labels"]:
        assert 0 <= label["x_mm"] <= w, label
        assert 0 <= label["y_mm"] <= h, label

    qr = geom["qr"]
    assert 0 <= qr["x_mm"] and qr["x_mm"] + qr["size_mm"] <= w, qr
    assert 0 <= qr["y_mm"] and qr["y_mm"] + qr["size_mm"] <= h, qr

    header = geom["header"]
    assert 0 <= header["x_mm"] and header["x_mm"] + header["width_mm"] <= w, header
    assert 0 <= header["y_mm"] and header["y_mm"] + header["height_mm"] <= h, header

    grid = geom["grid"]
    assert 0 <= grid["left_mm"] < grid["right_mm"] <= w
    assert 0 <= grid["top_mm"] < grid["bottom_mm"] <= h


def test_markers_inset_by_margin_plus_half_size(geom):
    sheet = default_layout().answer_sheet
    inset = sheet.margin_mm + sheet.marker_size_mm / 2
    w, h = geom["page_mm"]["width"], geom["page_mm"]["height"]
    by_id = {m["id"]: m for m in geom["markers"]}

    assert by_id[0]["x_mm"] == pytest.approx(inset)  # top-left
    assert by_id[0]["y_mm"] == pytest.approx(inset)
    assert w - by_id[1]["x_mm"] == pytest.approx(inset)  # top-right
    assert by_id[1]["y_mm"] == pytest.approx(inset)
    assert w - by_id[2]["x_mm"] == pytest.approx(inset)  # bottom-right
    assert h - by_id[2]["y_mm"] == pytest.approx(inset)
    assert by_id[3]["x_mm"] == pytest.approx(inset)  # bottom-left
    assert h - by_id[3]["y_mm"] == pytest.approx(inset)


def test_grid_boxes_layout_splits_40_questions_into_two_tables():
    layout = _sheet_layout(
        style="grid",
        header_style="boxes",
        identity_style="segments",
        group_letters=True,
        student_id_digits=6,
        show_legend=True,
    )
    geometry = answer_sheet_geometry(layout, 40, 4)
    assert geometry["style"] == "grid"
    assert geometry["header_style"] == "boxes"
    assert len(geometry["grid"]["tables"]) == 2
    assert [table["rows"] for table in geometry["grid"]["tables"]] == [20, 20]
    assert len(geometry["bubbles"]) == 160
    assert len(geometry["labels"]) == 40
    assert len(geometry["legend"]) == 10
    assert len(geometry["identity"]["group_letters"]["bubbles"]) == 4
    assert len(geometry["identity"]["student_id"]["segments"]) == 42


# --- geometry: overflow ----------------------------------------------------


def test_too_many_questions_raises_layout_error():
    layout = default_layout()
    assert layout.page.size == "a4" and layout.page.orientation == "portrait"
    assert layout.answer_sheet.style == "grid"
    with pytest.raises(LayoutError, match="too crowded"):
        answer_sheet_geometry(layout, 200, 4)

    # The legacy column layout still reports its own overflow.
    legacy = _sheet_layout(style="columns", columns=3)
    with pytest.raises(LayoutError, match="does not fit"):
        answer_sheet_geometry(legacy, 200, 4)


def test_too_many_options_raises_layout_error():
    layout = _sheet_layout(style="columns", bubble_gap_mm=15.0)  # widest allowed gap
    with pytest.raises(LayoutError, match="options do not fit"):
        answer_sheet_geometry(layout, 12, 12)


def test_missing_answer_sheet_raises_layout_error():
    layout = default_layout()
    layout.blocks = [b for b in layout.blocks if b.type != "answer_sheet"]
    with pytest.raises(LayoutError, match="no answer_sheet"):
        answer_sheet_geometry(layout, 10, 4)


# --- column distribution ---------------------------------------------------


def test_grid_distribution_10_questions(geom):
    assert geom["grid"]["columns"] == 4
    assert geom["grid"]["rows"] == 10
    assert len(geom["grid"]["tables"]) == 1
    assert [int(label["text"]) for label in geom["labels"]] == list(range(1, 11))
    assert all(label["align"] == "center" for label in geom["labels"])
    assert all(label["width_mm"] == geom["grid"]["number_width_mm"] for label in geom["labels"])
    bubble_y = sorted({bubble["y_mm"] for bubble in geom["bubbles"]})
    label_y = sorted(
        {round(label["y_mm"] + label["height_mm"] / 2, 3) for label in geom["labels"]}
    )
    assert label_y == bubble_y
    headers = {header["letter"]: header for header in geom["option_headers"]}
    for option, letter in enumerate("ABCD"):
        xs = {
            round(bubble["x_mm"], 3)
            for bubble in geom["bubbles"]
            if bubble["option"] == option
        }
        assert len(xs) == 1 and headers[letter]["x_mm"] == pytest.approx(next(iter(xs)))

    by_option = {option: [] for option in range(4)}
    for bubble in geom["bubbles"]:
        by_option[int(bubble["option"])].append(bubble["x_mm"])
    xs = [sorted(set(values))[0] for values in by_option.values()]
    assert xs == sorted(xs) and len(set(xs)) == 4


# --- guard -----------------------------------------------------------------


def test_source_file_not_mutated_by_tests():
    assert hashlib.sha256(LAYOUT_PY.read_bytes()).hexdigest() == LAYOUT_PY_SHA256


def test_grid_auto_columns_keep_tables_compact():
    layout = default_layout()
    usable_width = 183.0 - 27.0
    for question_count, expected_tables in (
        (5, 1),
        (20, 1),
        (21, 2),
        (40, 2),
        (41, 3),
        (60, 3),
        (61, 4),
        (80, 4),
    ):
        geometry = answer_sheet_geometry(layout, question_count, 4)
        grid = geometry["grid"]
        assert grid["left_mm"] == pytest.approx(27.0)
        assert grid["table_columns"] == expected_tables
        assert len(grid["tables"]) == expected_tables
        assert grid["rows"] == -(-question_count // expected_tables)
        assert grid["row_gap_mm"] <= 9.0
        assert grid["box_mm"] >= 3.2
        for table in grid["tables"]:
            width = table["right_mm"] - table["left_mm"]
            assert width <= usable_width / 2 + 1e-6
        assert len(geometry["bubbles"]) == question_count * 4
        assert len(geometry["labels"]) == question_count


def test_segment_identity_has_seven_bars_and_six_fillable_junctions():
    geometry = answer_sheet_geometry(default_layout(), 10, 4)
    assert "line_y_mm" not in geometry["boxes"]
    field = geometry["identity"]["student_id"]
    x0 = field["x_mm"]
    y0 = field["y_mm"]
    width = field["digit_width_mm"]
    height = field["digit_height_mm"]
    segments = field["segments"][:7]
    junctions = field["junctions"][:6]
    assert {segment["segment"] for segment in segments} == set("abcdefg")
    assert {junction["junction"] for junction in junctions} == {
        "tl",
        "tr",
        "ml",
        "mr",
        "bl",
        "br",
    }
    thickness = next(segment for segment in segments if segment["segment"] == "a")[
        "height_mm"
    ]
    rects = []
    for shape in segments + junctions:
        left = shape["x_mm"] - shape["width_mm"] / 2
        top = shape["y_mm"] - shape["height_mm"] / 2
        right = shape["x_mm"] + shape["width_mm"] / 2
        bottom = shape["y_mm"] + shape["height_mm"] / 2
        assert x0 - 1e-6 <= left < right <= x0 + width + 1e-6
        assert y0 - 1e-6 <= top < bottom <= y0 + height + 1e-6
        rects.append((left, top, right, bottom))
    expected_junctions = {
        (x0, y0),
        (x0 + width - thickness, y0),
        (x0, y0 + height / 2 - thickness / 2),
        (x0 + width - thickness, y0 + height / 2 - thickness / 2),
        (x0, y0 + height - thickness),
        (x0 + width - thickness, y0 + height - thickness),
    }
    actual_junctions = {
        (round(junction["x_mm"] - junction["width_mm"] / 2, 3),
         round(junction["y_mm"] - junction["height_mm"] / 2, 3))
        for junction in junctions
    }
    assert actual_junctions == {(round(x, 3), round(y, 3)) for x, y in expected_junctions}
    for index, first in enumerate(rects):
        for second in rects[index + 1 :]:
            overlap_x = min(first[2], second[2]) - max(first[0], second[0])
            overlap_y = min(first[3], second[3]) - max(first[1], second[1])
            assert overlap_x <= 1e-6 or overlap_y <= 1e-6

