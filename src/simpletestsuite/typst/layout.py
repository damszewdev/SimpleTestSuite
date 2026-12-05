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
    style: Literal["columns", "grid"] = "columns"
    identity_style: Literal["bubbles", "segments"] = "bubbles"
    cancel_circles: bool = True
    columns: int = Field(default=3, ge=1, le=8)
    bubble_radius_mm: float = Field(default=3.0, ge=1.4, le=4.5)
    bubble_gap_mm: float = Field(default=10.8, ge=5.0, le=18.0)
    row_gap_mm: float = Field(default=11.0, ge=5.0, le=22.0)
    margin_mm: float = Field(default=12.0, ge=5.0, le=30.0)
    marker_size_mm: float = Field(default=10.0, ge=6.0, le=20.0)
    show_name: bool = True
    show_code: bool = True
    student_id_digits: int = Field(default=0, ge=0, le=10)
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
    identity["student_id"] = digit_field(
        "student_id", "Numer indeksu", student_x, id_digits
    )
    group_x = student_x + max(id_digits, 1) * column_gap + 14.0
    identity["group"] = digit_field("group", "Grupa", group_x, group_digits)
    if group_x + max(group_digits, 1) * column_gap > right:
        raise LayoutError(
            "answer sheet is too narrow for the index/group digit grids; "
            "reduce the number of digits or use a larger page"
        )
    top = bubble_y0 + 9 * row_gap + 6.0
    return identity, top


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
    thickness = 1.4
    label_y = base_top
    digit_y = base_top + 6.0

    def segments_for(x: float, y: float, field: str, position: int) -> list[dict]:
        entries: list[dict] = []

        def add(name: str, sx: float, sy: float, sw: float, sh: float) -> None:
            entries.append(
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

        # 7-segment display: a top, b upper-right, c lower-right, d bottom,
        # e lower-left, f upper-left, g middle.
        add("a", x + thickness, y, width - 2 * thickness, thickness)
        add("b", x + width - thickness, y + thickness, thickness, height / 2 - 1.5 * thickness)
        add("c", x + width - thickness, y + height / 2 + thickness / 2, thickness, height / 2 - 1.5 * thickness)
        add("d", x + thickness, y + height - thickness, width - 2 * thickness, thickness)
        add("e", x, y + height / 2 + thickness / 2, thickness, height / 2 - 1.5 * thickness)
        add("f", x, y + thickness, thickness, height / 2 - 1.5 * thickness)
        add("g", x + thickness, y + height / 2 - thickness / 2, width - 2 * thickness, thickness)
        return entries

    def field(name: str, label: str, x: float, digits: int) -> dict:
        entries: list[dict] = []
        for position in range(digits):
            entries.extend(segments_for(x + position * (width + gap), digit_y, name, position))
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
            "segments": entries,
        }

    identity: dict[str, dict] = {}
    student_x = left
    identity["student_id"] = field("student_id", "Numer indeksu", student_x, id_digits)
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
    rows = question_count
    header_height = 9.0
    rows_top = top + header_height
    available = bottom - rows_top
    row_height = min(20.0, available / max(rows, 1))
    if row_height < 4.2:
        raise LayoutError(
            "answer sheet does not fit: "
            f"{question_count} questions need {question_count * 4.2:.1f} mm "
            f"but only {available:.1f} mm is available; reduce the number of questions"
        )
    number_width = max(10.0, 5.0 + len(str(question_count)) * 2.2)
    options_left = left + number_width
    option_width = (right - options_left) / max_options
    box = min(6.0, row_height * 0.62, option_width * 0.42)
    if box < 2.0:
        raise LayoutError(
            "answer sheet options do not fit in a column; "
            "reduce the number of options or use a larger page"
        )
    radius = box / 2
    option_headers: list[dict] = []
    for option in range(max_options):
        letter = OPTION_LABELS[option] if option < len(OPTION_LABELS) else str(option + 1)
        option_headers.append(
            {
                "letter": letter,
                "x_mm": _r(options_left + (option + 0.5) * option_width),
                "y_mm": _r(top + 1.5),
            }
        )
    labels: list[dict] = []
    bubbles: list[dict] = []
    for index in range(question_count):
        row_top = rows_top + index * row_height
        center_y = row_top + row_height / 2
        labels.append(
            {
                "x_mm": _r(left),
                "y_mm": _r(center_y - 2.2),
                "text": str(index + 1),
                "kind": "question",
            }
        )
        for option in range(max_options):
            bubbles.append(
                {
                    "question": index,
                    "option": option,
                    "x_mm": _r(options_left + (option + 0.5) * option_width),
                    "y_mm": _r(center_y),
                    "radius_mm": _r(radius),
                    "label": OPTION_LABELS[option]
                    if option < len(OPTION_LABELS)
                    else str(option + 1),
                }
            )
    grid = {
        "style": "grid",
        "left_mm": _r(left),
        "right_mm": _r(right),
        "top_mm": _r(rows_top),
        "bottom_mm": _r(bottom),
        "columns": max_options,
        "rows": question_count,
        "row_gap_mm": _r(row_height),
        "option_header_y_mm": _r(top),
        "option_header_height_mm": header_height,
        "number_width_mm": _r(number_width),
    }
    return bubbles, labels, option_headers, grid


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
    base_top = m + s + 6.0 + header_h
    top = base_top
    bottom = page_h - m - s - 6.0
    if right <= left or bottom <= top:
        raise LayoutError("answer sheet margins leave no room for the grid")

    identity: dict[str, dict] = {}
    id_digits = sheet.student_id_digits
    group_digits = sheet.group_digits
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
    common = {
        "page_mm": {"width": _r(page_w), "height": _r(page_h)},
        "markers": markers,
        "identity": identity,
        "qr": qr,
        "header": header,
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
