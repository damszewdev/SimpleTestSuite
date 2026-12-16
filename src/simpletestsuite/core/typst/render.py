"""Turn an exam + layout into a printable Typst PDF.

The generated document is data-driven: the layout JSON controls the flow, while
the answer-sheet page uses absolute millimetre coordinates from
:func:`simpletestsuite.core.typst.layout.answer_sheet_geometry`.  That is the same
geometry the OMR reader samples, so printing and scanning stay aligned.
"""

from __future__ import annotations

import json
import random
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterable

import cv2
import segno

from ..images import resolve_image_path
from .layout import (
    AnswerSheetBlock,
    FooterBlock,
    HeaderBlock,
    InstructionsBlock,
    Layout,
    QuestionsBlock,
    StudentInfoBlock,
    answer_sheet_geometry,
)

MARKER_DICT = cv2.aruco.DICT_4X4_50


class RenderError(RuntimeError):
    pass


@dataclass
class CopySpec:
    code: str
    student_name: str
    group: str
    variant: int
    questions: list[dict[str, Any]]
    student_id: str = ""
    key: dict[str, Any] = field(default_factory=dict)


@dataclass
class RenderResult:
    pdf_path: Path
    workdir: Path
    keys: dict[str, dict[str, Any]]


def _fill(template: str, values: dict[str, str]) -> str:
    text = template
    for key, value in values.items():
        text = text.replace("{" + key + "}", value)
    return text


def _lit(value: str) -> str:
    return json.dumps(value, ensure_ascii=False)


def _markup(value: str) -> str:
    return f"#eval({_lit(value)}, mode: \"markup\")"


_GROUP_LABELS = {
    "wykładowa": "wyk",
    "wykład": "wyk",
    "ćwiczeniowa": "ćw",
    "ćwiczenia": "ćw",
    "kliniczna": "ćwpk",
    "klinika": "ćwpk",
    "ćwiczeniowa praktyczna": "ćwpk",
    "praktyczna": "ćwpk",
}


def _short_group(value: str) -> str:
    return " / ".join(
        _GROUP_LABELS.get(part.strip().lower(), part.strip())
        for part in value.split(" / ")
        if part.strip()
    )


def _header_block(block: HeaderBlock, meta: dict[str, str], accent: str) -> str:
    align = {"left": "left", "center": "center", "right": "right"}[block.align]
    parts = [
        f"#align({align})[",
        f"#text(size: 17pt, weight: \"bold\")[{_markup(_fill(block.title, meta))}]",
    ]
    subtitle = _fill(block.subtitle, meta)
    if subtitle:
        parts.append(f"#linebreak()#text(size: 9pt, fill: luma(80))[{_markup(subtitle)}]")
    if meta.get("instructor"):
        parts.append(
            f"#linebreak()#text(size: 8.5pt, fill: luma(90))[{_markup(str(meta['instructor']))}]"
        )
    if block.show_rule:
        parts.append(f"#v(4pt)#line(length: 100%, stroke: 0.8pt + rgb({_lit(accent)}))")
    parts.append("]")
    return "".join(parts)


STUDENT_LABELS = {
    "name": "Imię i nazwisko",
    "group": "Grupa",
    "student_id": "Numer indeksu",
    "code": "Kod",
    "date": "Data",
    "signature": "Podpis",
}

STUDENT_WEIGHTS = {
    "name": 2.2,
    "group": 1.3,
    "student_id": 0.9,
    "code": 1.0,
    "date": 0.85,
    "signature": 1.2,
}


def _student_block(block: StudentInfoBlock, meta: dict[str, str]) -> str:
    """Stacked label/value cells sized so names and indexes stay on one line."""

    values = {
        "name": "#c.student_name",
        "group": "#c.group_short",
        "student_id": '#eval(c.student_id, mode: "markup")',
        "code": "#c.code",
        "date": _markup(meta.get("date", "")),
        "signature": "",
    }
    n = max(1, min(4, block.columns))
    fields = list(block.fields)
    rows: list[list[str]] = []
    if "name" in fields and len(fields) > 1:
        # The name gets a full row so long names never wrap into the other data.
        rows.append(["name"])
        fields = [field for field in fields if field != "name"]
    rows.extend(fields[index : index + n] for index in range(0, len(fields), n))
    grids: list[str] = []
    for row in rows:
        cells = []
        for name in row:
            label = STUDENT_LABELS.get(name, name.title())
            value = values.get(name, "") or "#h(1fr)"
            if block.style == "box":
                cells.append(
                    f"[#block(width: 100%, stroke: 0.45pt + luma(196), "
                    "inset: (x: 6pt, y: 4pt), radius: 2pt)["
                    f"#text(size: 6.6pt, fill: luma(110), tracking: 0.35pt)"
                    f"[{label.upper()}]#linebreak()"
                    f"#text(size: 9.6pt, weight: \"medium\")[{value}]]]"
                )
            else:
                cells.append(
                    f"[#block(width: 100%)["
                    f"#text(size: 6.6pt, fill: luma(110), tracking: 0.2pt)[{label}]"
                    f"#linebreak()#text(size: 9.6pt, weight: \"medium\")[{value}]"
                    "#v(1.5pt)#line(length: 100%, stroke: 0.35pt + luma(178))]]"
                )
        weights = ", ".join(f"{STUDENT_WEIGHTS.get(name, 1.0):.2f}fr" for name in row)
        grids.append(
            f"#grid(columns: ({weights}), column-gutter: 7mm, "
            "row-gutter: 4mm, " + ", ".join(cells) + ")"
        )
    return "\n".join(grids)


def _instructions_block(block: InstructionsBlock) -> str:
    return (
        "#block(width: 100%, fill: luma(244), inset: 8pt, radius: 3pt)["
        f"#text(weight: \"bold\", size: 9pt)[{_markup(block.title)}]"
        f"#linebreak()#text(size: 8.5pt)[{_markup(block.text)}]]"
    )


def _questions_block(block: QuestionsBlock) -> str:
    point_expr = (
        "[#text(size: 8pt, fill: luma(115))[#(q.points)] #text(size: 7pt)[pkt]]"
        if block.show_points
        else "[]"
    )
    letter_expr = (
        "[#text(weight: \"bold\", size: 8pt)[#o.letter]]"
        if block.show_option_letters
        else "[]"
    )
    body = (
        "#for q in c.questions ["
        f"#block(above: 0pt, below: {block.spacing_mm}mm)["
        "#grid(columns: (8mm, 1fr, auto), column-gutter: 4mm, "
        "[#text(weight: \"bold\")[#(q.number).]], "
        "[#eval(q.text, mode: \"markup\")], "
        f"{point_expr})"
        "#v(2pt)"
        "#if q.image != \"\" [#block(width: 100%)[#image(q.image, width: 90mm)]#v(2pt)]"
        "#for o in q.options ["
        "#grid(columns: (8mm, 1fr), column-gutter: 2.5mm, "
        f"{letter_expr}, [#eval(o.text, mode: \"markup\")])"
        "]"
        "]"
        "]"
    )
    if block.columns == 2:
        return f"#columns(2, gutter: 8mm)[{body}]"
    return body


def _footer_content(block: FooterBlock, meta: dict[str, str]) -> str:
    """Footer for the page template; supports ``{page}`` via the page counter."""

    page_token = "\u0000PAGE\u0000"
    footer_text = block.text.strip()
    if "{page}" not in footer_text:
        footer_text = f"{footer_text} · strona {{page}}" if footer_text else "strona {page}"
    text = _fill(footer_text.replace("{page}", page_token), meta)
    style = "#text(size: 7.5pt, fill: luma(92))"
    chunks = text.split(page_token)
    body = _markup(chunks[0])
    for chunk in chunks[1:]:
        body += "#context counter(page).display()" + _markup(chunk)
    return f"align(center)[{style}[{body}]]"


def _answer_sheet_page(block: AnswerSheetBlock, geometry: dict[str, Any], layout: Layout) -> str:
    page = geometry["page_mm"]
    accent = layout.theme.accent
    parts = [
        f"#page(margin: 0mm, width: {page['width']:.3f}mm, height: {page['height']:.3f}mm, "
        "footer: none, header: none)["
    ]
    for marker in geometry["markers"]:
        x = marker["x_mm"] - marker["size_mm"] / 2
        y = marker["y_mm"] - marker["size_mm"] / 2
        parts.append(
            f"#place(dx: {x:.3f}mm, dy: {y:.3f}mm)["
            f"#image(\"markers/{marker['id']}.png\", width: {marker['size_mm']:.3f}mm)]"
        )
    header = geometry["header"]
    qr = geometry["qr"]
    boxes = geometry.get("boxes")
    if boxes:
        left = boxes["left_mm"]
        right = boxes["right_mm"]
        top = boxes["top_mm"]
        bottom = boxes["bottom_mm"]
        split = boxes["split_mm"]
        parts.append(
            f"#place(dx: {left:.3f}mm, dy: {top:.3f}mm)["
            f"#rect(width: {right - left:.3f}mm, height: {bottom - top:.3f}mm, "
            f"stroke: 0.7pt + luma(90))]"
        )
        parts.append(
            f"#place(dx: {split:.3f}mm, dy: {top:.3f}mm)["
            f"#line(length: {bottom - top:.3f}mm, angle: 90deg, stroke: 0.7pt + luma(90))]"
        )
        for title, x in (
            (boxes["left_title"], left + 3),
            (boxes["right_title"], split + 3),
        ):
            parts.append(
                f"#place(dx: {x:.3f}mm, dy: {top + 2:.3f}mm)["
                f"#text(size: 8pt, weight: \"bold\")[{title}]]"
            )
        group_letters = (geometry.get("identity") or {}).get("group_letters")
        if group_letters:
            parts.append(
                f"#place(dx: {group_letters['label_x_mm']:.3f}mm, "
                f"dy: {group_letters['label_y_mm']:.3f}mm)["
                f"#text(size: 8pt, weight: \"bold\")[{group_letters['label']}]]"
            )
            for bubble in group_letters["bubbles"]:
                x = bubble["x_mm"]
                y = bubble["y_mm"]
                r = bubble["radius_mm"]
                parts.append(
                    f"#place(dx: {bubble['label_x_mm']:.3f}mm, "
                    f"dy: {bubble['label_y_mm']:.3f}mm)["
                    f"#text(size: 8pt, weight: \"bold\")[{bubble['letter']}]]"
                )
                parts.append(
                    f"#place(dx: {x - r:.3f}mm, dy: {y - r:.3f}mm)["
                    f"#rect(width: {2 * r:.3f}mm, height: {2 * r:.3f}mm, "
                    f"stroke: 0.7pt + rgb({_lit(accent)}))]"
                )
        lines = boxes.get("line_y_mm") or []
        line_labels = ("Imię i nazwisko:", "Kierunek / Rok:", "Podpis studenta:")
        line_values = ("#c.student_name", "#c.group_short", "")
        for y, label, value in zip(lines, line_labels, line_values):
            parts.append(
                f"#place(dx: {split + 4:.3f}mm, dy: {y - 4.2:.3f}mm)["
                f"#text(size: 7.5pt)[{label}]]"
            )
            parts.append(
                f"#place(dx: {split + 38:.3f}mm, dy: {y:.3f}mm)["
                f"#line(length: {right - split - 42:.3f}mm, stroke: 0.45pt + luma(150))]"
            )
            if value:
                parts.append(
                    f"#place(dx: {split + 39:.3f}mm, dy: {y - 4.2:.3f}mm)["
                    f"#text(size: 7.5pt)[{value}]]"
                )
        legend = geometry.get("legend") or []
        if legend:
            parts.append(
                f"#place(dx: {left + 4:.3f}mm, dy: {boxes['legend_title_y_mm']:.3f}mm)["
                f"#text(size: 6.5pt, fill: luma(80))[Wzór zapisu cyfr 0–9]]"
            )
            for item in legend:
                for segment in item["segments"]:
                    x = segment["x_mm"] - segment["width_mm"] / 2
                    y = segment["y_mm"] - segment["height_mm"] / 2
                    fill = (
                        f"rgb({_lit(accent)})"
                        if segment["on"]
                        else "rgb(255, 255, 255)"
                    )
                    parts.append(
                        f"#place(dx: {x:.3f}mm, dy: {y:.3f}mm)["
                        f"#rect(width: {segment['width_mm']:.3f}mm, "
                        f"height: {segment['height_mm']:.3f}mm, "
                        f"fill: {fill}, stroke: 0.25pt + luma(120))]"
                    )
                parts.append(
                    f"#place(dx: {item['x_mm'] + item['width_mm'] / 2 - 1.4:.3f}mm, "
                    f"dy: {item['y_mm'] + item['height_mm'] + 0.8:.3f}mm)["
                    f"#text(size: 5.5pt)[{item['digit']}]]"
                )
    else:
        text_width = max(60.0, qr["x_mm"] - header["x_mm"] - 5.0)
        name_expr = "#c.student_name" if block.show_name else ""
        meta_expr = (
            "#{"
            "let parts = ();"
            'if c.group_short != "" { parts.push("grupa " + c.group_short) };'
            'if c.student_id != "" { parts.push("nr indeksu: " + c.student_id) };'
            'parts.push("wersja " + str(c.variant + 1));'
            'if c.code != "" { parts.push(c.code) };'
            'parts.join(" · ")'
            "}"
        )
        parts.append(
            f"#place(dx: {header['x_mm']:.3f}mm, dy: {header['y_mm']:.3f}mm)["
            f"#block(width: {text_width:.3f}mm)["
            f"#text(size: 13pt, weight: \"bold\")[{_markup(block.title)}]"
            + (f"#linebreak()#text(size: 10.5pt, weight: \"medium\")[{name_expr}]" if name_expr else "")
            + "#linebreak()#text(size: 8pt, fill: luma(95))["
            + meta_expr
            + "]]]"
        )
    parts.append(
        f"#place(dx: {qr['x_mm']:.3f}mm, dy: {qr['y_mm']:.3f}mm)["
        f"#image(\"qr/\" + c.code + \".png\", width: {qr['size_mm']:.3f}mm)]"
    )
    parts.append(
        "#place(center + bottom, dy: -5mm)["
        "#text(size: 7pt, fill: luma(120))["
        "strona #context counter(page).display()]]"
    )

    def digit_box(x: float, y: float, radius: float, digit: str) -> str:
        return (
            f"#place(dx: {x - radius:.3f}mm, dy: {y - radius:.3f}mm)["
            f"#rect(width: {2 * radius:.3f}mm, height: {2 * radius:.3f}mm, "
            f"stroke: 0.45pt + rgb({_lit(accent)}))"
            f"#place(center + horizon)[#text(size: 4.2pt, fill: luma(45))[{digit}]]]"
        )

    for identity_field in (geometry.get("identity") or {}).values():
        if int(identity_field.get("digits", 0)) <= 0:
            continue
        parts.append(
            f"#place(dx: {identity_field['label_x_mm']:.3f}mm, "
            f"dy: {identity_field['label_y_mm']:.3f}mm)["
            f"#text(size: 7pt, weight: \"bold\")[{_markup(identity_field['label'])}]]"
        )
        if identity_field.get("segments"):
            for segment in identity_field["segments"]:
                x = segment["x_mm"] - segment["width_mm"] / 2
                y = segment["y_mm"] - segment["height_mm"] / 2
                parts.append(
                    f"#place(dx: {x:.3f}mm, dy: {y:.3f}mm)["
                    f"#rect(width: {segment['width_mm']:.3f}mm, "
                    f"height: {segment['height_mm']:.3f}mm, "
                    f"stroke: 0.45pt + rgb({_lit(accent)}))]"
                )
            continue
        for position in range(int(identity_field["digits"])):
            x = identity_field["x_mm"] + position * identity_field["column_gap_mm"] - 1.5
            parts.append(
                f"#place(dx: {x:.3f}mm, dy: {identity_field['header_y_mm']:.3f}mm)["
                f"#text(size: 6pt, fill: luma(95))[{position + 1}]]"
            )
        for bubble in identity_field["bubbles"]:
            parts.append(
                digit_box(
                    bubble["x_mm"],
                    bubble["y_mm"],
                    bubble["radius_mm"],
                    str(bubble["digit"]),
                )
            )
    for header in geometry.get("option_headers") or []:
        parts.append(
            f"#place(dx: {header['x_mm'] - 1.8:.3f}mm, dy: {header['y_mm']:.3f}mm)["
            f"#text(size: 9pt, weight: \"bold\")[{header['letter']}]]"
        )
    grid_style = geometry.get("style") == "grid"
    tables = (geometry.get("grid") or {}).get("tables") or []
    if grid_style and tables:
        for table in tables:
            left = table["left_mm"]
            right = table["right_mm"]
            top = table["top_mm"]
            bottom = table["bottom_mm"]
            parts.append(
                f"#place(dx: {left:.3f}mm, dy: {top:.3f}mm)["
                f"#rect(width: {right - left:.3f}mm, height: {bottom - top:.3f}mm, "
                f"stroke: 0.5pt + luma(120))]"
            )
            for x in table["column_x_mm"]:
                parts.append(
                    f"#place(dx: {x:.3f}mm, dy: {top:.3f}mm)["
                    f"#line(length: {bottom - top:.3f}mm, angle: 90deg, "
                    f"stroke: 0.35pt + luma(160))]"
                )
            for y in table["row_y_mm"]:
                parts.append(
                    f"#place(dx: {left:.3f}mm, dy: {y:.3f}mm)["
                    f"#line(length: {right - left:.3f}mm, stroke: 0.35pt + luma(160))]"
                )
    elif grid_style and geometry.get("option_headers"):
        top = geometry["grid"]["top_mm"]
        parts.append(
            f"#place(dx: {geometry['grid']['left_mm']:.3f}mm, dy: {top - 1.2:.3f}mm)["
            f"#line(length: {geometry['grid']['right_mm'] - geometry['grid']['left_mm']:.3f}mm, "
            f"stroke: 0.5pt + luma(165))]"
        )
    for label in geometry["labels"]:
        width = label.get("width_mm")
        if width:
            parts.append(
                f"#place(dx: {label['x_mm']:.3f}mm, dy: {label['y_mm']:.3f}mm)["
                f"#box(width: {width:.3f}mm)["
                f"#align(center)[#text(size: 8pt, weight: \"bold\")[{label['text']}]]]]"
            )
        else:
            parts.append(
                f"#place(dx: {label['x_mm']:.3f}mm, dy: {label['y_mm']:.3f}mm)["
                f"#text(size: 8pt, weight: \"bold\")[{label['text']}]]"
            )
    for bubble in geometry["bubbles"]:
        x = bubble["x_mm"]
        y = bubble["y_mm"]
        size = 2 * bubble["radius_mm"]
        inside = (
            ""
            if grid_style
            else f"#place(center + horizon)[#text(size: 5.6pt, fill: luma(45))[{bubble['label']}]]"
        )
        parts.append(
            f"#place(dx: {x - size / 2:.3f}mm, dy: {y - size / 2:.3f}mm)["
            f"#rect(width: {size:.3f}mm, height: {size:.3f}mm, "
            f"stroke: 0.7pt + rgb({_lit(accent)})){inside}]"
        )
    parts.append("]")
    return "".join(parts)
def build_copy_specs(exam, session, copies: Iterable) -> tuple[list[CopySpec], int, int]:
    """Materialise per-copy question order, option order and answer key."""

    exam_questions = list(exam.questions)
    if not exam_questions:
        raise RenderError("exam has no questions")
    max_options = 0
    for link in exam_questions:
        answers = list(link.question.answers)
        if not answers:
            raise RenderError(f"question {link.question_id} has no answers")
        max_options = max(max_options, len(answers))
        if not any(a.is_correct for a in answers):
            raise RenderError(f"question {link.question_id} has no correct answer")

    specs: list[CopySpec] = []
    for copy in copies:
        rng = random.Random(copy.seed or copy.id or 0)
        ordered = list(exam_questions)
        if exam.shuffle_questions:
            rng.shuffle(ordered)
        questions: list[dict[str, Any]] = []
        key_questions: list[dict[str, Any]] = []
        for number, link in enumerate(ordered, start=1):
            answers = list(link.question.answers)
            if exam.shuffle_answers:
                rng.shuffle(answers)
            correct = [i for i, answer in enumerate(answers) if answer.is_correct]
            questions.append(
                {
                    "number": number,
                    "question_id": link.question_id,
                    "text": link.question.text,
                    "image": link.question.image_path or "",
                    "points": 1.0 if exam.force_unit_points else float(link.effective_points),
                    "options": [
                        {
                            "letter": chr(ord("A") + i) if i < 26 else str(i + 1),
                            "text": answer.text,
                        }
                        for i, answer in enumerate(answers)
                    ],
                }
            )
            key_questions.append(
                {
                    "number": number,
                    "question_id": link.question_id,
                    "points": 1.0 if exam.force_unit_points else float(link.effective_points),
                    "correct": correct,
                    "option_count": len(answers),
                    "original_positions": [a.position for a in answers],
                    "text": link.question.text,
                    "options": [a.text for a in answers],
                    "kind": link.question.kind,
                }
            )
        specs.append(
            CopySpec(
                code=copy.code,
                student_name=copy.student.full_name if copy.student else "",
                group=(copy.student.group_name or "") if copy.student else "",
                student_id=(copy.student.external_id or "") if copy.student else "",
                variant=copy.variant,
                questions=questions,
                key={
                    "questions": key_questions,
                    "max_score": round(sum(q["points"] for q in questions), 4),
                },
            )
        )
    return specs, len(exam_questions), max_options


def _write_image(source: Path, destination: Path, grayscale: bool) -> None:
    """Copy a question image into the build, normalising it for Typst.

    Grayscale conversion is the default for print; formats Typst cannot read
    directly (or an unreadable source) are converted to PNG instead of being
    copied with an unknown extension.
    """

    try:
        import io

        from PIL import Image, ImageOps

        image = Image.open(io.BytesIO(source.read_bytes()))
        image = ImageOps.exif_transpose(image)
        if grayscale:
            if image.mode in {"RGBA", "LA"} or "transparency" in image.info:
                rgba = image.convert("RGBA")
                background = Image.new("RGBA", rgba.size, "white")
                image = Image.alpha_composite(background, rgba)
            image = image.convert("L")
            image.save(destination, format="PNG")
            return
        if source.suffix.lower() in {".png", ".jpg", ".jpeg"}:
            destination.write_bytes(source.read_bytes())
            return
        image.save(destination, format="PNG")
    except Exception:  # noqa: BLE001 - keep a usable copy when Pillow cannot decode
        if destination.suffix.lower() in {".png", ".jpg", ".jpeg"}:
            destination.write_bytes(source.read_bytes())
        else:
            raise RenderError(f"cannot embed question image: {source.name}")


def _write_assets(workdir: Path, specs: list[CopySpec]) -> None:
    markers = workdir / "markers"
    qr = workdir / "qr"
    markers.mkdir(parents=True, exist_ok=True)
    qr.mkdir(parents=True, exist_ok=True)
    dictionary = cv2.aruco.getPredefinedDictionary(MARKER_DICT)
    for marker_id in range(4):
        image = cv2.aruco.generateImageMarker(dictionary, marker_id, 400)
        cv2.imwrite(str(markers / f"{marker_id}.png"), image)
    for spec in specs:
        segno.make(spec.code, error="m", micro=False).save(
            str(qr / f"{spec.code}.png"), scale=10, border=4
        )


def _render_source(
    layout: Layout,
    meta: dict[str, str],
    geometry: dict[str, Any],
    *,
    include_answer_sheet: bool = True,
    answer_sheets_only: bool = False,
    omit_student_block: bool = False,
) -> str:
    width, height = layout.page.size_mm()
    accent = layout.theme.accent
    footer = layout.block("footer")
    page_args = (
        f"width: {width:.3f}mm, height: {height:.3f}mm, "
        f"margin: {layout.page.margin_mm:.3f}mm"
    )
    if isinstance(footer, FooterBlock):
        page_args += f", footer: {_footer_content(footer, meta)}"
    lines = [
        '#let spec = json("spec.json")',
        f"#set page({page_args})",
        f"#set text(font: {_lit(layout.theme.font)}, size: {layout.theme.font_size_pt:.2f}pt)",
        "#set par(justify: false, leading: 0.62em)",
        "#for (i, c) in spec.copies.enumerate() [",
    ]
    if not include_answer_sheet and not answer_sheets_only:
        lines.append("#if i > 0 [#pagebreak(weak: true)]")
    sheet: AnswerSheetBlock | None = None
    after_sheet = False
    for block in layout.blocks:
        if after_sheet:
            # The answer sheet is always the final page; ignore trailing blocks.
            continue
        if answer_sheets_only and not isinstance(block, AnswerSheetBlock):
            continue
        if isinstance(block, AnswerSheetBlock):
            if include_answer_sheet:
                sheet = block
            after_sheet = True
            continue
        if isinstance(block, HeaderBlock):
            lines.append(_header_block(block, meta, accent) + "#v(5pt)")
        elif isinstance(block, StudentInfoBlock):
            if not omit_student_block:
                lines.append(_student_block(block, meta) + "#v(5pt)")
        elif isinstance(block, InstructionsBlock):
            lines.append(_instructions_block(block) + "#v(6pt)")
        elif isinstance(block, QuestionsBlock):
            lines.append(_questions_block(block) + "#v(4pt)")
        elif block.type == "page_break":
            if not answer_sheets_only and include_answer_sheet:
                lines.append("#pagebreak(weak: true)")
    if sheet is not None and include_answer_sheet:
        if not answer_sheets_only:
            # Weak breaks never produce an empty page with only a footer.
            lines.append("#pagebreak(weak: true)")
        lines.append(_answer_sheet_page(sheet, geometry, layout))
    lines.append("]")
    return "\n".join(lines)


def render_exam(
    exam,
    session,
    copies: list,
    layout: Layout,
    output_dir: str | Path,
    *,
    title: str | None = None,
    typst_override: str | None = None,
    pdf_name: str | None = None,
    include_answer_sheet: bool = True,
    answer_sheets_only: bool = False,
    omit_student_block: bool = False,
    instructor: str | None = None,
    image_root: Path | None = None,
) -> RenderResult:
    specs, question_count, max_options = build_copy_specs(exam, session, copies)
    geometry = answer_sheet_geometry(layout, question_count, max_options)

    output_dir = Path(output_dir)
    workdir = output_dir / f"session-{session.id}"
    workdir.mkdir(parents=True, exist_ok=True)
    for spec in specs:
        for question in spec.questions:
            raw = question.get("image")
            if not raw:
                continue
            source_image = resolve_image_path(image_root, raw)
            if source_image is not None:
                target = workdir / "questions"
                target.mkdir(exist_ok=True)
                suffix = (
                    ".png"
                    if layout.theme.image_grayscale
                    or source_image.suffix.lower() not in {".png", ".jpg", ".jpeg"}
                    else source_image.suffix.lower()
                )
                question_id = question.get("question_id")
                prefix = f"q{question_id}-" if question_id else ""
                destination = target / f"{prefix}{source_image.stem}{suffix}"
                _write_image(source_image, destination, layout.theme.image_grayscale)
                question["image"] = f"questions/{destination.name}"
            else:
                question["image"] = ""
    _write_assets(workdir, specs)

    meta = {
        "exam_title": title or exam.title,
        "session_name": session.name,
        "date": session.session_date.isoformat(),
        "instructor": instructor or "",
    }
    spec = {
        "meta": meta,
        "geometry": geometry,
        "copies": [
            {
                "code": s.code,
                "student_name": s.student_name,
                "group": s.group,
                "group_short": _short_group(s.group),
                "student_id": s.student_id,
                "variant": s.variant,
                "exam_title": meta["exam_title"],
                "session_name": meta["session_name"],
                "date": meta["date"],
                "questions": s.questions,
            }
            for s in specs
        ],
    }
    (workdir / "spec.json").write_text(
        json.dumps(spec, ensure_ascii=False, indent=1), "utf-8"
    )

    source = (
        typst_override
        if typst_override and typst_override.strip()
        else _render_source(
            layout,
            meta,
            geometry,
            include_answer_sheet=include_answer_sheet,
            answer_sheets_only=answer_sheets_only,
            omit_student_block=omit_student_block,
        )
    )
    (workdir / "main.typ").write_text(source, "utf-8")
    pdf_path = output_dir / (pdf_name or f"session-{session.id}.pdf")
    try:
        import typst

        typst.compile(str(workdir / "main.typ"), output=str(pdf_path), root=str(workdir))
    except Exception as exc:  # pragma: no cover - surfaced to the UI
        raise RenderError(f"Typst compilation failed: {exc}") from exc

    return RenderResult(
        pdf_path=pdf_path,
        workdir=workdir,
        keys={s.code: s.key for s in specs},
    )


def render_question_cards(
    exam,
    session,
    layout: Layout,
    output_dir: str | Path,
    *,
    image_root: Path | None = None,
) -> Path:
    """Render anonymous question cards, one per variant."""

    import hashlib
    from types import SimpleNamespace

    copies = []
    for variant in range(max(1, exam.variants)):
        seed = int(
            hashlib.sha256(f"questions:{session.id}:{variant}".encode()).hexdigest()[:8],
            16,
        )
        copies.append(
            SimpleNamespace(
                id=variant + 1,
                code=f"WERSJA-{variant + 1}",
                student=None,
                seed=seed,
                variant=variant,
            )
        )
    result = render_exam(
        exam,
        session,
        copies,
        layout,
        output_dir,
        title=f"{exam.title} — karty pytań",
        pdf_name=f"session-{session.id}-question-cards.pdf",
        include_answer_sheet=False,
        omit_student_block=True,
        image_root=image_root,
    )
    return result.pdf_path


def render_layout_preview(
    layout: Layout,
    output_dir: str | Path,
    *,
    question_count: int = 10,
    max_options: int = 4,
    code: str = "PREVIEW-0001",
    typst_override: str | None = None,
) -> Path:
    """Compile a layout with sample content for the visual editor.

    No database rows are involved, so the editor can preview unsaved changes.
    """

    from datetime import date

    geometry = answer_sheet_geometry(layout, question_count, max_options)
    sample = [
        "Które wyrażenie równa się $x^2 + 2x + 1$?",
        "Jaka jest stolica Francji?",
        "Który narząd pompuje krew w ciele?",
        "Ile wynosi $pi$ z dokładnością do dwóch miejsc?",
        "W jaki sposób rośliny wytwarzają cukier?",
    ]
    questions = []
    for index in range(question_count):
        questions.append(
            {
                "number": index + 1,
                "question_id": index + 1,
                "text": sample[index % len(sample)],
                "image": "",
                "points": 1.0 + (index % 3),
                "options": [
                    {
                        "letter": chr(ord("A") + option),
                        "text": f"Przykładowa odpowiedź {chr(ord('A') + option)} do pytania {index + 1}",
                    }
                    for option in range(max_options)
                ],
            }
        )
    output_dir = Path(output_dir)
    workdir = output_dir / "preview"
    workdir.mkdir(parents=True, exist_ok=True)
    spec_copy = CopySpec(code=code, student_name="Przykładowy uczeń", group="1A", student_id="S001", variant=0, questions=questions)
    _write_assets(workdir, [spec_copy])
    meta = {
        "exam_title": "Przykładowy test",
        "session_name": "Przykładowy sprawdzian",
        "date": date.today().isoformat(),
    }
    spec = {
        "meta": meta,
        "geometry": geometry,
        "copies": [
            {
                "code": code,
                "student_name": spec_copy.student_name,
                "group": spec_copy.group,
                "group_short": _short_group(spec_copy.group),
                "student_id": spec_copy.student_id,
                "variant": 0,
                "exam_title": meta["exam_title"],
                "session_name": meta["session_name"],
                "date": meta["date"],
                "questions": questions,
            }
        ],
    }
    (workdir / "spec.json").write_text(
        json.dumps(spec, ensure_ascii=False, indent=1), "utf-8"
    )
    source = (
        typst_override
        if typst_override and typst_override.strip()
        else _render_source(layout, meta, geometry)
    )
    (workdir / "main.typ").write_text(source, "utf-8")
    pdf_path = workdir / "preview.pdf"
    try:
        import typst

        typst.compile(str(workdir / "main.typ"), output=str(pdf_path), root=str(workdir))
    except Exception as exc:  # pragma: no cover - surfaced to the editor
        raise RenderError(f"Typst compilation failed: {exc}") from exc
    return pdf_path


def render_preview_png(pdf_path: str | Path, page: int = 0, dpi: int = 110) -> bytes:
    """Render one PDF page to PNG bytes for the layout editor."""

    import pypdfium2 as pdfium

    pdf = pdfium.PdfDocument(str(pdf_path))
    if page < 0 or page >= len(pdf):
        raise RenderError(f"page {page} out of range (document has {len(pdf)} pages)")
    bitmap = pdf[page].render(scale=dpi / 72.0)
    array = bitmap.to_numpy()
    if array.ndim == 3 and array.shape[2] == 4:
        array = array[:, :, :3]
    bgr = cv2.cvtColor(array, cv2.COLOR_RGB2BGR) if array.ndim == 3 else array
    ok, buffer = cv2.imencode(".png", bgr)
    if not ok:
        raise RenderError("could not encode preview")
    return buffer.tobytes()
