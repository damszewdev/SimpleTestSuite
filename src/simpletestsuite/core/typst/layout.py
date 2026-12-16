"""Template layout model and answer-sheet geometry.

A template is a JSON document (validated by :class:`Layout`) that describes the
page, theme and an ordered list of blocks.  The same layout is used twice:

* ``services.render`` turns it into Typst source;
* :func:`answer_sheet_geometry` turns the answer-sheet block into millimetre
  coordinates that both Typst and the OMR reader use.

Keeping geometry in one place is what makes scanning work: the printed bubbles
and the sampled bubbles can never drift apart.
"""

from __future__ import annotations

from math import ceil
from typing import Annotated, Literal, Union

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

PAGE_SIZES_MM: dict[str, tuple[float, float]] = {
    "a4": (210.0, 297.0),
    "a5": (148.0, 210.0),
    "letter": (215.9, 279.4),
}

OPTION_LABELS = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"

SEGMENT_DIGITS: dict[frozenset[str], str] = {
    frozenset("abcdef"): "0",
    frozenset("bc"): "1",
    frozenset("abdeg"): "2",
    frozenset("abcdg"): "3",
    frozenset("bcfg"): "4",
    frozenset("acdfg"): "5",
    frozenset("acdefg"): "6",
    frozenset("abc"): "7",
    frozenset("abcdefg"): "8",
    frozenset("abcdfg"): "9",
}


class LayoutError(ValueError):
    """Raised when a layout cannot be rendered or scanned."""


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid")


class PageCfg(_Model):
    size: Literal["a4", "a5", "letter"] = "a4"
    orientation: Literal["portrait", "landscape"] = "portrait"
    margin_mm: float = Field(default=15.0, ge=4.0, le=60.0)

    def size_mm(self) -> tuple[float, float]:
        width, height = PAGE_SIZES_MM[self.size]
        if self.orientation == "landscape":
            return height, width
        return width, height


class ThemeCfg(_Model):
    font: str = "Libertinus Serif"
    font_size_pt: float = Field(default=10.0, ge=6.0, le=18.0)
    accent: str = "#111111"
    show_borders: bool = True
    image_grayscale: bool = True

    @field_validator("accent")
    @classmethod
    def _hex_colour(cls, value: str) -> str:
        value = value.strip()
        if not (len(value) == 7 and value.startswith("#")):
            raise ValueError("accent must be a #rrggbb colour")
        int(value[1:], 16)
        return value


class HeaderBlock(_Model):
    type: Literal["header"] = "header"
    title: str = "{exam_title}"
    subtitle: str = "{session_name} · {date}"
    align: Literal["left", "center", "right"] = "center"
    show_rule: bool = True


class StudentInfoBlock(_Model):
    type: Literal["student_info"] = "student_info"
    fields: list[Literal["name", "group", "student_id", "code", "date", "signature"]] = [
        "name",
        "group",
        "student_id",
        "code",
    ]
    style: Literal["line", "box"] = "line"
    columns: int = Field(default=4, ge=1, le=4)


class InstructionsBlock(_Model):
    type: Literal["instructions"] = "instructions"
    title: str = "Instrukcja"
    text: str = (
        "Zamaluj jedno pole przy każdym pytaniu. Aby anulować zaznaczenie, "
        "otocz zamalowane pole kółkiem. Użyj ciemnego długopisu."
    )


class QuestionsBlock(_Model):
    type: Literal["questions"] = "questions"
    columns: int = Field(default=1, ge=1, le=2)
    show_points: bool = True
    show_option_letters: bool = True
    spacing_mm: float = Field(default=4.0, ge=1.0, le=15.0)


class AnswerSheetBlock(_Model):
    type: Literal["answer_sheet"] = "answer_sheet"
    style: Literal["columns", "grid"] = "grid"
    header_style: Literal["standard", "boxes"] = "boxes"
    identity_style: Literal["bubbles", "segments"] = "segments"
    group_letters: bool = True
    show_legend: bool = True
    cancel_circles: bool = True
    columns: int = Field(default=3, ge=1, le=8)
    bubble_radius_mm: float = Field(default=3.0, ge=1.4, le=4.5)
    bubble_gap_mm: float = Field(default=10.8, ge=5.0, le=18.0)
    row_gap_mm: float = Field(default=12.0, ge=5.0, le=22.0)
    margin_mm: float = Field(default=12.0, ge=5.0, le=30.0)
    marker_size_mm: float = Field(default=10.0, ge=6.0, le=20.0)
    show_name: bool = True
    show_code: bool = True
    student_id_digits: int = Field(default=6, ge=0, le=10)
    group_digits: int = Field(default=0, ge=0, le=4)
    title: str = "Arkusz odpowiedzi"


class FooterBlock(_Model):
    type: Literal["footer"] = "footer"
    text: str = "{exam_title} · strona {page}"


class PageBreakBlock(_Model):
    type: Literal["page_break"] = "page_break"


Block = Annotated[
    Union[
        HeaderBlock,
        StudentInfoBlock,
        InstructionsBlock,
        QuestionsBlock,
        AnswerSheetBlock,
        FooterBlock,
        PageBreakBlock,
    ],
    Field(discriminator="type"),
]


class Layout(_Model):
    version: int = 1
    page: PageCfg = Field(default_factory=PageCfg)
    theme: ThemeCfg = Field(default_factory=ThemeCfg)
    blocks: list[Block]

    @model_validator(mode="after")
    def _check_blocks(self) -> "Layout":
        types = [b.type for b in self.blocks]
        if types.count("questions") != 1:
            raise ValueError("layout must contain exactly one questions block")
        if types.count("answer_sheet") > 1:
            raise ValueError("layout may contain at most one answer_sheet block")
        if types.count("header") > 1:
            raise ValueError("layout may contain at most one header block")
        return self

    def block(self, kind: str) -> Block | None:
        return next((b for b in self.blocks if b.type == kind), None)

    @property
    def answer_sheet(self) -> AnswerSheetBlock | None:
        block = self.block("answer_sheet")
        return block if isinstance(block, AnswerSheetBlock) else None


def default_layout() -> Layout:
    return Layout(
        page=PageCfg(),
        theme=ThemeCfg(),
        blocks=[
            HeaderBlock(),
            StudentInfoBlock(),
            InstructionsBlock(),
            QuestionsBlock(),
            PageBreakBlock(),
            AnswerSheetBlock(),
            FooterBlock(),
        ],
    )


def parse_layout(data: dict | str) -> Layout:
    if isinstance(data, str):
        return Layout.model_validate_json(data)
    return Layout.model_validate(data)


def _r(value: float) -> float:
    return round(value, 3)


def _bubble_identity(
    *,
    left: float,
    right: float,
    base_top: float,
    id_digits: int,
    group_digits: int,
) -> tuple[dict[str, dict], float]:
    column_gap = 8.0
    row_gap = 3.0
    digit_radius = 1.15
    identity_label_width = 30.0
    bubble_y0 = base_top + 7.0

    def digit_field(name: str, label: str, x: float, digits: int) -> dict:
        entries = []
        for position in range(digits):
            for digit in range(10):
                entries.append(
                    {
                        "field": name,
                        "position": position,
                        "digit": digit,
                        "x_mm": _r(x + position * column_gap),
                        "y_mm": _r(bubble_y0 + digit * row_gap),
                        "radius_mm": digit_radius,
                    }
                )
        return {
            "label": label,
            "digits": digits,
            "x_mm": _r(x),
            "y_mm": _r(bubble_y0),
            "column_gap_mm": column_gap,
            "row_gap_mm": row_gap,
            "radius_mm": digit_radius,
            "label_x_mm": _r(left if name == "student_id" else x),
            "label_y_mm": _r(base_top),
            "header_y_mm": _r(base_top + 3.8),
            "bubbles": entries,
        }

    identity: dict[str, dict] = {}
    student_x = left + identity_label_width
    if id_digits:
        identity["student_id"] = digit_field(
            "student_id", "Numer indeksu", student_x, id_digits
        )
    if group_digits:
        group_x = student_x + max(id_digits, 1) * column_gap + 14.0
        identity["group"] = digit_field("group", "Grupa", group_x, group_digits)
        if group_x + max(group_digits, 1) * column_gap > right:
            raise LayoutError(
                "answer sheet is too narrow for the index/group digit grids; "
                "reduce the number of digits or use a larger page"
            )
    top = bubble_y0 + 9 * row_gap + 6.0
    return identity, top


def _segment_shapes(
    x: float, y: float, width: float, height: float, thickness: float
) -> tuple[dict[str, tuple[float, float, float, float]], dict[str, tuple[float, float, float, float]]]:
    """Return the seven segment bars and six small junction squares.

    The bars use the classic slightly inset 7-segment look.  The squares between
    them (the four outer corners and the two middle side gaps) are separate
    fillable shapes, so a student can mark a digit with one continuous stroke
    without leaving ambiguous gaps for OMR.
    """

    segments = {
        "a": (x + thickness, y, width - 2 * thickness, thickness),
        "b": (
            x + width - thickness,
            y + thickness,
            thickness,
            height / 2 - 1.5 * thickness,
        ),
        "c": (
            x + width - thickness,
            y + height / 2 + thickness / 2,
            thickness,
            height / 2 - 1.5 * thickness,
        ),
        "d": (x + thickness, y + height - thickness, width - 2 * thickness, thickness),
        "e": (
            x,
            y + height / 2 + thickness / 2,
            thickness,
            height / 2 - 1.5 * thickness,
        ),
        "f": (
            x,
            y + thickness,
            thickness,
            height / 2 - 1.5 * thickness,
        ),
        "g": (x + thickness, y + height / 2 - thickness / 2, width - 2 * thickness, thickness),
    }
    middle_y = y + height / 2 - thickness / 2
    junctions = {
        "tl": (x, y, thickness, thickness),
        "tr": (x + width - thickness, y, thickness, thickness),
        "ml": (x, middle_y, thickness, thickness),
        "mr": (x + width - thickness, middle_y, thickness, thickness),
        "bl": (x, y + height - thickness, thickness, thickness),
        "br": (x + width - thickness, y + height - thickness, thickness, thickness),
    }
    return segments, junctions


def _segment_identity(
    *,
    left: float,
    right: float,
    base_top: float,
    id_digits: int,
    group_digits: int,
) -> tuple[dict[str, dict], float]:
    width = 8.0
    height = 14.0
    gap = 2.0
    thickness = 1.6
    label_y = base_top
    digit_y = base_top + 6.0

    def shapes_for(x: float, y: float, field: str, position: int) -> tuple[list[dict], list[dict]]:
        segments: list[dict] = []
        junctions: list[dict] = []
        segment_shapes, junction_shapes = _segment_shapes(x, y, width, height, thickness)
        for name, (sx, sy, sw, sh) in segment_shapes.items():
            segments.append(
                {
                    "field": field,
                    "position": position,
                    "segment": name,
                    "x_mm": _r(sx + sw / 2),
                    "y_mm": _r(sy + sh / 2),
                    "width_mm": _r(sw),
                    "height_mm": _r(sh),
                }
            )
        for name, (sx, sy, sw, sh) in junction_shapes.items():
            junctions.append(
                {
                    "field": field,
                    "position": position,
                    "junction": name,
                    "x_mm": _r(sx + sw / 2),
                    "y_mm": _r(sy + sh / 2),
                    "width_mm": _r(sw),
                    "height_mm": _r(sh),
                }
            )
        return segments, junctions

    def field(name: str, label: str, x: float, digits: int) -> dict:
        segments: list[dict] = []
        junctions: list[dict] = []
        for position in range(digits):
            digit_segments, digit_junctions = shapes_for(
                x + position * (width + gap), digit_y, name, position
            )
            segments.extend(digit_segments)
            junctions.extend(digit_junctions)
        return {
            "label": label,
            "digits": digits,
            "x_mm": _r(x),
            "y_mm": _r(digit_y),
            "digit_width_mm": width,
            "digit_height_mm": height,
            "digit_gap_mm": gap,
            "label_x_mm": _r(x),
            "label_y_mm": _r(label_y),
            "segments": segments,
            "junctions": junctions,
        }

    identity: dict[str, dict] = {}
    student_x = left
    if id_digits:
        identity["student_id"] = field(
            "student_id", "Numer indeksu", student_x, id_digits
        )
    if group_digits:
        group_x = student_x + id_digits * (width + gap) + (12.0 if id_digits else 0.0)
        identity["group"] = field("group", "Grupa", group_x, group_digits)
        end = group_x + max(group_digits, 1) * (width + gap) - gap
        if end > right:
            raise LayoutError(
                "answer sheet is too narrow for the 7-segment index/group fields; "
                "reduce the number of digits or use a larger page"
            )
    return identity, digit_y + height + 6.0


def _grid_answer_sheet(
    *,
    sheet: AnswerSheetBlock,
    left: float,
    right: float,
    top: float,
    bottom: float,
    question_count: int,
    max_options: int,
) -> tuple[list[dict], list[dict], list[dict], dict]:
    header_height = 8.0
    rows_top = top + header_height
    available_height = bottom - rows_top
    if available_height <= 0:
        raise LayoutError("answer sheet margins leave no room for the answer table")

    min_row_pitch = 6.0
    max_row_pitch = 9.0
    max_rows_limit = min(20, max(1, int(available_height // min_row_pitch)))
    table_columns = max(1, ceil(question_count / max_rows_limit))
    rows = ceil(question_count / table_columns)
    row_pitch = min(max_row_pitch, available_height / rows)
    if row_pitch < min_row_pitch:
        raise LayoutError(
            "answer sheet does not fit: "
            f"{question_count} questions need {rows * min_row_pitch:.1f} mm "
            f"but only {available_height:.1f} mm is available; "
            "reduce the number of questions"
        )

    table_gap = 6.0
    page_span = right - left
    slot_width = (page_span - table_gap * (table_columns - 1)) / table_columns
    max_table_width = min(slot_width, page_span / 2.0)
    number_width = max(8.5, 4.0 + len(str(question_count)) * 2.2)
    if max_table_width <= number_width:
        raise LayoutError(
            "answer sheet is too crowded: "
            f"{question_count} questions need {table_columns} answer columns"
        )
    preferred_box = min(2 * sheet.bubble_radius_mm, 5.6)
    max_option_width = (max_table_width - number_width) / max_options
    option_width = min(max_option_width, preferred_box + 5.0)
    table_width = number_width + max_options * option_width
    if table_width > max_table_width + 1e-6:
        table_width = max_table_width
        option_width = (table_width - number_width) / max_options
    box = min(preferred_box, row_pitch * 0.65, option_width * 0.55)
    if box < 3.2:
        raise LayoutError(
            "answer sheet is too crowded: "
            f"{question_count} questions need {table_columns} answer columns "
            "with boxes smaller than 3.2 mm"
        )
    row_pitch = min(row_pitch, max(min_row_pitch, box + 4.2))
    radius = box / 2

    group_width = table_columns * table_width + table_gap * (table_columns - 1)
    group_left = left
    option_headers: list[dict] = []
    labels: list[dict] = []
    bubbles: list[dict] = []
    tables: list[dict] = []
    for column_index in range(table_columns):
        table_left = group_left + column_index * (table_width + table_gap)
        table_right = table_left + table_width
        count = min(rows, question_count - column_index * rows)
        columns_x = [table_left, table_left + number_width]
        columns_x.extend(
            table_left + number_width + option * option_width
            for option in range(1, max_options)
        )
        columns_x.append(table_right)
        row_y = [rows_top + index * row_pitch for index in range(count + 1)]
        tables.append(
            {
                "left_mm": _r(table_left),
                "right_mm": _r(table_right),
                "top_mm": _r(top),
                "bottom_mm": _r(rows_top + count * row_pitch),
                "header_height_mm": header_height,
                "rows": count,
                "row_y_mm": [_r(value) for value in row_y],
                "column_x_mm": [_r(value) for value in columns_x],
            }
        )
        option_headers.append(
            {
                "letter": "Nr",
                "x_mm": _r(table_left + number_width / 2),
                "y_mm": _r(top + header_height / 2),
                "width_mm": _r(number_width),
                "height_mm": _r(header_height),
            }
        )
        for option in range(max_options):
            letter = OPTION_LABELS[option] if option < len(OPTION_LABELS) else str(option + 1)
            option_headers.append(
                {
                    "letter": letter,
                    "x_mm": _r(table_left + number_width + (option + 0.5) * option_width),
                    "y_mm": _r(top + header_height / 2),
                    "width_mm": _r(option_width),
                    "height_mm": _r(header_height),
                }
            )
        for row in range(count):
            question = column_index * rows + row
            center_y = rows_top + row * row_pitch + row_pitch / 2
            labels.append(
                {
                    "x_mm": _r(table_left),
                    "y_mm": _r(rows_top + row * row_pitch),
                    "width_mm": _r(number_width),
                    "height_mm": _r(row_pitch),
                    "align": "center",
                    "text": str(question + 1),
                    "kind": "question",
                }
            )
            for option in range(max_options):
                bubbles.append(
                    {
                        "question": question,
                        "option": option,
                        "x_mm": _r(
                            table_left + number_width + (option + 0.5) * option_width
                        ),
                        "y_mm": _r(center_y),
                        "radius_mm": _r(radius),
                        "label": OPTION_LABELS[option]
                        if option < len(OPTION_LABELS)
                        else str(option + 1),
                    }
                )
    grid = {
        "style": "grid",
        "left_mm": _r(group_left),
        "right_mm": _r(group_left + group_width),
        "top_mm": _r(rows_top),
        "bottom_mm": _r(min(bottom, rows_top + rows * row_pitch)),
        "columns": max_options,
        "table_columns": table_columns,
        "rows": rows,
        "row_gap_mm": _r(row_pitch),
        "box_mm": _r(box),
        "option_gap_mm": _r(option_width - box),
        "option_header_y_mm": _r(top),
        "option_header_height_mm": header_height,
        "number_width_mm": _r(number_width),
        "tables": tables,
    }
    return bubbles, labels, option_headers, grid


def _legend_geometry(x: float, y: float) -> list[dict]:
    width = 5.2
    height = 8.6
    thickness = 0.9
    gap = 1.2
    inverse = {digit: segments for segments, digit in SEGMENT_DIGITS.items()}
    entries: list[dict] = []

    for index, digit in enumerate("0123456789"):
        dx = x + index * (width + gap)
        on = inverse[digit]
        result: list[dict] = []
        shapes, _junctions = _segment_shapes(dx, y, width, height, thickness)
        for name, (sx, sy, sw, sh) in shapes.items():
            result.append(
                {
                    "segment": name,
                    "x_mm": _r(sx + sw / 2),
                    "y_mm": _r(sy + sh / 2),
                    "width_mm": _r(sw),
                    "height_mm": _r(sh),
                    "on": name in on,
                }
            )
        entries.append(
            {
                "digit": digit,
                "x_mm": _r(dx),
                "y_mm": _r(y),
                "width_mm": width,
                "height_mm": height,
                "segments": result,
            }
        )
    return entries


def answer_sheet_geometry(
    layout: Layout,
    question_count: int,
    max_options: int,
) -> dict:
    """Compute absolute millimetre geometry for the answer sheet page.

    The sheet is its own page.  Four ArUco markers sit in the corners and the
    OMR reader maps a photo onto this coordinate system using their centres.
    """

    sheet = layout.answer_sheet
    if sheet is None:
        raise LayoutError("layout has no answer_sheet block")
    if question_count < 1:
        raise LayoutError("answer sheet needs at least one question")
    if max_options < 1:
        raise LayoutError("answer sheet needs at least one option")

    page_w, page_h = layout.page.size_mm()
    m = sheet.margin_mm
    s = sheet.marker_size_mm
    r = sheet.bubble_radius_mm
    header_h = 20.0 if (
        sheet.show_name
        or sheet.show_code
        or sheet.student_id_digits
        or sheet.group_digits
    ) else 4.0

    markers = [
        {"id": 0, "x_mm": _r(m + s / 2), "y_mm": _r(m + s / 2), "size_mm": s},
        {"id": 1, "x_mm": _r(page_w - m - s / 2), "y_mm": _r(m + s / 2), "size_mm": s},
        {"id": 2, "x_mm": _r(page_w - m - s / 2), "y_mm": _r(page_h - m - s / 2), "size_mm": s},
        {"id": 3, "x_mm": _r(m + s / 2), "y_mm": _r(page_h - m - s / 2), "size_mm": s},
    ]

    left = m + s + 5.0
    right = page_w - m - s - 5.0
    bottom = page_h - m - s - 6.0
    identity: dict[str, dict] = {}
    id_digits = sheet.student_id_digits
    group_digits = sheet.group_digits
    boxes = None
    legend: list[dict] = []
    if sheet.header_style == "boxes":
        box_top = m + s + 6.0
        base_top = box_top
        split = left + (right - left) * 0.52
        if id_digits or group_digits:
            if sheet.identity_style == "segments":
                identity, _ = _segment_identity(
                    left=left,
                    right=split - 4.0,
                    base_top=base_top,
                    id_digits=id_digits,
                    group_digits=0,
                )
            else:
                identity, _ = _bubble_identity(
                    left=left,
                    right=split - 4.0,
                    base_top=base_top,
                    id_digits=id_digits,
                    group_digits=0,
                )
        legend_title_y = box_top + 22.5
        if sheet.identity_style == "segments" and sheet.show_legend:
            legend = _legend_geometry(left, box_top + 26.5)
        if sheet.group_letters:
            group_bubbles = []
            for index, letter in enumerate("ABCD"):
                x = split + 18.0 + index * 13.0
                group_bubbles.append(
                    {
                        "letter": letter,
                        "x_mm": _r(x),
                        "y_mm": _r(box_top + 8.5),
                        "radius_mm": 2.2,
                        "label_x_mm": _r(x - 1.5),
                        "label_y_mm": _r(box_top + 0.5),
                    }
                )
            identity["group_letters"] = {
                "label": "GRUPA:",
                "label_x_mm": _r(split + 2.0),
                "label_y_mm": _r(box_top + 0.5),
                "bubbles": group_bubbles,
            }
        box_bottom = box_top + 40.0
        boxes = {
            "left_mm": _r(left),
            "right_mm": _r(right),
            "top_mm": _r(box_top),
            "bottom_mm": _r(box_bottom),
            "split_mm": _r(split),
            "legend_title_y_mm": _r(legend_title_y),
        }
        top = box_bottom + 4.0
        qr_size = 18.0
        qr = {
            "x_mm": _r((page_w - qr_size) / 2),
            "y_mm": 2.0,
            "size_mm": qr_size,
        }
        header = {
            "x_mm": _r(left),
            "y_mm": _r(box_top),
            "width_mm": _r(right - left),
            "height_mm": _r(box_bottom - box_top),
        }
    else:
        base_top = m + s + 6.0 + header_h
        top = base_top
        if id_digits or group_digits:
            if sheet.identity_style == "segments":
                identity, top = _segment_identity(
                    left=left,
                    right=right,
                    base_top=base_top,
                    id_digits=id_digits,
                    group_digits=group_digits,
                )
            else:
                identity, top = _bubble_identity(
                    left=left,
                    right=right,
                    base_top=base_top,
                    id_digits=id_digits,
                    group_digits=group_digits,
                )
        qr_size = 18.0
        qr = {
            "x_mm": _r(right - qr_size),
            "y_mm": _r(m + s + 3.0),
            "size_mm": qr_size,
        }
        header = {
            "x_mm": _r(left),
            "y_mm": _r(m + s + 3.0),
            "width_mm": _r(right - left),
            "height_mm": header_h,
        }
    if right <= left or bottom <= top:
        raise LayoutError("answer sheet margins leave no room for the grid")

    common = {
        "page_mm": {"width": _r(page_w), "height": _r(page_h)},
        "markers": markers,
        "identity": identity,
        "qr": qr,
        "header": header,
        "header_style": sheet.header_style,
        "boxes": boxes,
        "legend": legend,
        "cancel_circles": sheet.cancel_circles,
        "style": sheet.style,
        "identity_style": sheet.identity_style,
    }

    if sheet.style == "grid":
        bubbles, labels, option_headers, grid = _grid_answer_sheet(
            sheet=sheet,
            left=left,
            right=right,
            top=top,
            bottom=bottom,
            question_count=question_count,
            max_options=max_options,
        )
        common.update(
            bubbles=bubbles,
            labels=labels,
            option_headers=option_headers,
            grid=grid,
        )
        return common

    rows = ceil(question_count / sheet.columns)
    available_height = bottom - top
    row_gap = min(18.0, max(sheet.row_gap_mm, available_height / max(rows, 1)))
    if row_gap * rows > available_height:
        row_gap = available_height / max(rows, 1)
    if row_gap < 4.0:
        raise LayoutError(
            "answer sheet does not fit: "
            f"{question_count} questions in {sheet.columns} columns needs "
            f"{question_count / sheet.columns:.0f} rows but only "
            f"{available_height:.1f} mm is available; "
            "increase columns or use a larger page"
        )

    col_width = (right - left) / sheet.columns
    label_width = 5.0 + len(str(question_count)) * 1.6
    option_space = col_width - label_width - 2.0
    bubble_gap = min(18.0, max(4.5, (option_space - 2 * r) / max(max_options - 1, 1)))
    option_span = (max_options - 1) * bubble_gap + 2 * r
    if option_span > option_space:
        raise LayoutError(
            "answer sheet options do not fit in a column: "
            f"need {option_span:.1f} mm, have {option_space:.1f} mm; "
            "reduce bubble_gap_mm, bubble_radius_mm or columns"
        )

    bubbles: list[dict] = []
    labels: list[dict] = []
    for index in range(question_count):
        column = index // rows
        row = index % rows
        x0 = left + column * col_width
        y = top + row * row_gap
        labels.append(
            {"x_mm": _r(x0), "y_mm": _r(y), "text": str(index + 1), "kind": "question"}
        )
        for option in range(max_options):
            x = x0 + label_width + r + option * bubble_gap
            bubbles.append(
                {
                    "question": index,
                    "option": option,
                    "x_mm": _r(x),
                    "y_mm": _r(y),
                    "radius_mm": r,
                    "label": OPTION_LABELS[option]
                    if option < len(OPTION_LABELS)
                    else str(option + 1),
                }
            )

    common.update(
        bubbles=bubbles,
        labels=labels,
        option_headers=[],
        grid={
            "style": "columns",
            "left_mm": _r(left),
            "right_mm": _r(right),
            "top_mm": _r(top),
            "bottom_mm": _r(bottom),
            "columns": sheet.columns,
            "rows": rows,
            "row_gap_mm": _r(row_gap),
            "bubble_gap_mm": _r(bubble_gap),
        },
    )
    return common
