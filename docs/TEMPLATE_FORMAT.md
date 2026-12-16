# Template format

A template is a JSON document validated by the Pydantic models in
`src/simpletestsuite/core/typst/layout.py`. The same document drives Typst rendering
(`typst/render.py`) and, through `answer_sheet_geometry`, the millimetre
coordinates that OMR will sample.

Status: validation, rendering, geometry, database storage and the visual editor
are implemented. Nine built-in layouts are seeded from
`src/simpletestsuite/builtin_templates/` on `sts init` and when the web app
starts: Domyślny, Anonimowy, Klasyczny, Nowoczesny, Kompakt, Egzaminacyjny,
Kolorowy, Karta 7Segment and Karta Siatka. They are mostly monochrome and cover
different question layouts: one or two columns, 8.5–11 pt fonts, several font
families, tighter or looser spacing and line/box student headers. Only
Kolorowy keeps a coloured accent. The editor is at `/templates/{id}/editor`;
the list page has **Utwórz szablon**, **Importuj szablon** and per-template
**Eksportuj**. Exported files use the JSON envelope
`{"format": "simpletestsuite.template", "version": 1, "name", "description",
"layout", "typst_override"}`; importing also accepts a raw layout object.

## Validation rules

- Unknown keys are rejected (`extra="forbid"`), at every level.
- `blocks` must contain exactly one `questions` block.
- At most one `header` block and at most one `answer_sheet` block.
- Block order is preserved for content blocks, but `answer_sheet` is always
  emitted as the final page, after an automatic page break. Its position in the
  `blocks` list only affects validation, not page order.
- `version` is an integer used for built-in template upgrades: existing
  built-in rows are replaced when the packaged template has a higher version.
  Custom templates keep their stored layout.

Parsing entry points: `parse_layout(dict | str)` and `Layout.model_validate`.
Validation failures raise Pydantic `ValidationError`; geometry failures raise
`LayoutError`.

## Index and group grids

`AnswerSheetBlock` can print two OMR digit grids on the answer sheet:

```json
{
  "type": "answer_sheet",
  "student_id_digits": 6,
  "group_digits": 2
}
```

`student_id_digits` is 0–10 and `group_digits` is 0–4. Each position has ten
bubbles (0–9); `answer_sheet_geometry` returns their millimetre coordinates
under `geometry.identity.student_id` and `geometry.identity.group`. The desktop
reader and the Android app sample those bubbles and match the digits to
`Student.external_id` (leading zeros are ignored). The editor exposes both
fields under **Arkusz odpowiedzi**.

## Raw Typst override

A template row can store a `typst_override` document. When it is non-empty,
`render_exam` writes it as `main.typ` instead of generating the document from
the blocks above. The override is a complete Typst document and must read the
build data itself:

```typst
#let spec = json("spec.json")
#set page(width: 210mm, height: 297mm, margin: 15mm)

#for c in spec.copies [
  #text(size: 18pt, weight: "bold")[#c.exam_title]
  #v(4mm)
  #for q in c.questions [
    + #eval(q.text, mode: "markup")
    #for o in q.options [ - #o.letter) #eval(o.text, mode: "markup")]
  ]
]
```

The generated workdir contains `spec.json`, `markers/0.png` … `markers/3.png`
and `qr/<code>.png`. The layout JSON is still validated and its answer-sheet
geometry is still computed, but the override decides what is printed. Use the
layout editor's "Raw Typst override" field to set it; leave it empty to use the
visual editor. This is an escape hatch, not a stable second template language.

## Top level

| Key | Type | Default | Notes |
| --- | --- | --- | --- |
| `version` | integer | `1` | Informational |
| `page` | object | see below | Content pages |
| `theme` | object | see below | Font, size, accent |
| `blocks` | array | required | Ordered content blocks |

### `page`

| Key | Type | Default | Allowed |
| --- | --- | --- | --- |
| `size` | string | `"a4"` | `a4`, `a5`, `letter` |
| `orientation` | string | `"portrait"` | `portrait`, `landscape` |
| `margin_mm` | number | `15.0` | 4 to 60 |

Page dimensions: A4 210 x 297 mm, A5 148 x 210 mm, Letter 215.9 x 279.4 mm.
Landscape swaps width and height. `page.margin_mm` affects content pages only;
it does not affect answer-sheet geometry.

### `theme`

| Key | Type | Default | Allowed |
| --- | --- | --- | --- |
| `font` | string | `"Libertinus Serif"` | Any font available to Typst |
| `font_size_pt` | number | `10.0` | 6 to 18 |
| `accent` | string | `"#1f4e79"` | Exactly `#rrggbb` |
| `show_borders` | boolean | `true` | Accepted but not read by the renderer yet |
| `image_grayscale` | boolean | `true` | Convert attached question images to grayscale in the PDF |

## Blocks

Every block has a `type` discriminator. Fields not listed use the default shown.

### `header`

| Key | Type | Default |
| --- | --- | --- |
| `title` | string | `"{exam_title}"` |
| `subtitle` | string | `"{session_name} · {date}"` |
| `align` | string | `"center"` (`left`, `center`, `right`) |
| `show_rule` | boolean | `true` |

### `student_info`

| Key | Type | Default |
| --- | --- | --- |
| `fields` | array | `["name", "group", "student_id", "code"]` |
| `style` | string | `"line"` (`line`, `box`) |
| `columns` | integer | `3` (1 to 4) |

Allowed field names: `name`, `group`, `student_id`, `code`, `date`, `signature`. `student_id` prints `Student.external_id`; `code` prints the copy QR code.

### `instructions`

| Key | Type | Default |
| --- | --- | --- |
| `title` | string | `"Instructions"` |
| `text` | string | instruction sentence |

### `questions`

| Key | Type | Default |
| --- | --- | --- |
| `columns` | integer | `1` (1 to 2) |
| `show_points` | boolean | `true` |
| `show_option_letters` | boolean | `true` |
| `spacing_mm` | number | `4.0` (1 to 15) |

### `answer_sheet`

| Key | Type | Default | Allowed |
| --- | --- | --- | --- |
| `title` | string | `"Answer sheet"` | |
| `style` | string | `"grid"` | `grid` (unified A–D table) or `columns` (legacy columns) |
| `header_style` | string | `"boxes"` | `boxes` (index + student data boxes) or `standard` |
| `identity_style` | string | `"segments"` | `segments` (7-segment) or `bubbles` |
| `group_letters` | boolean | `true` | Print A–D group checkboxes in the boxed header |
| `show_legend` | boolean | `true` | Print the 0–9 7-segment legend |
| `cancel_circles` | boolean | `true` | A filled box circled by hand cancels the answer |
| `columns` | integer | `3` | 1 to 8 |
| `bubble_radius_mm` | number | `3.0` | 1.4 to 4.5 |
| `bubble_gap_mm` | number | `10.8` | 5 to 18 |
| `row_gap_mm` | number | `12.0` | 5 to 22 |
| `margin_mm` | number | `12.0` | 5 to 30 |
| `marker_size_mm` | number | `10.0` | 6 to 20 |
| `show_name` | boolean | `true` | |
| `show_code` | boolean | `true` | |
| `student_id_digits` | integer | `6` | 0 to 10 |
| `group_digits` | integer | `0` | 0 to 4; used by the standard header/bubble identity |

`show_name` hides the student name in the answer-sheet header. `show_code`
hides the copy code there; the QR code is always printed because scanning needs
it. Group and index are printed when the copy has them. The unified built-in
style uses the boxed header, 7-segment index field, A–D group checkboxes, the
0–9 legend and the A–D answer table. The anonymous template keeps the standard
header with index/group digit bubbles so anonymous sheets can be matched by
index and numeric group; the `columns` layout style remains for older custom
templates.

`style: "grid"` prints compact answer tables: a question-number column and one
column per answer letter (A–D), with a header row containing only the letters.
Each table is at most half the printable page width. Up to 20 questions use one
table on the left of the block; 21–40 flow into two columns, 41–60 into three,
and 61–80 into four. Rows use a compact 6–9 mm pitch capped at 20 rows per
table, so short tests leave free space instead of stretching boxes apart, and
too many questions raise `LayoutError` instead of printing a second page.

`header_style: "boxes"` prints the borderless reference header: index segments
with the 0–9 legend and group A–D checkboxes. Student name, field of study and
signature lines are intentionally omitted because the student is matched by
the index number. There is no outer frame or question-table grid; only the
answer boxes, labels and fillable fields are printed to keep the sheet
uncluttered.

`identity_style: "segments"` replaces the index/group bubble grids with
7-segment displays. The student fills the segments that form each digit; the
OMR reader decodes the digit from the filled segment set.

The boxes are square. `bubble_radius_mm` is half of the square side; the
default is a 6 mm box. The renderer spreads rows over the available page height
and expands option gaps up to the column width, so short exams fill the sheet
instead of leaving a large empty area. `row_gap_mm` is the minimum row spacing,
not a hard cap.

### `footer`

| Key | Type | Default |
| --- | --- | --- |
| `text` | string | `"{exam_title} · strona {page}"` |

If `{page}` is missing from the footer text, the renderer appends
`· strona {page}` automatically, so every content page is numbered.

### `page_break`

No fields. Emits a weak Typst page break (`#pagebreak(weak: true)`). A weak
break at the top of a page does nothing, so an explicit `page_break` before
`answer_sheet` cannot create an empty page. The answer sheet automatically
starts on a new page with the same weak break. Blocks placed after
`answer_sheet` are ignored, so a trailing break cannot add a footer-only page.

## Placeholder and markup behaviour

`{exam_title}`, `{session_name}`, and `{date}` are replaced in header and footer
strings by `render._fill`. `{page}` is handled only in the footer, via the Typst
page counter. Unknown placeholders are left as literal text.

Question text, answer text, header strings, instructions, and footer strings are
inserted into Typst through `#eval(json_string, mode: "markup")`. They are
therefore Typst markup, not escaped plain text. No sanitisation layer exists; a
stray `#`, `$`, or unmatched bracket in imported content can break compilation.
The intended fix is a services-layer escaping/validation step (planned).

## Answer-sheet geometry

`answer_sheet_geometry(layout, question_count, max_options)` computes absolute
millimetres:

- Four markers, `marker_size_mm` square, centred at inset
  `margin_mm + marker_size_mm / 2` from each page edge.
- A QR square of 18 mm at the top right, below the marker.
- A printable area between `left = margin_mm + marker_size_mm + 5`,
  `right = page_width - margin_mm - marker_size_mm - 5`, with similar top and
  bottom insets. The borderless boxed header takes 40 mm below the markers;
  the standard header takes 20 mm (or 4 mm when empty).
- `style: "grid"` (the default) chooses the number of answer-table columns
  automatically: `ceil(question_count / 20)`, so 1–20 questions use one table,
  21–40 two, 41–60 three and 61–80 four. Each table is at most half the
  printable width; the table block is aligned to the left edge of the printable
  area. Questions flow top-to-bottom in one table, then continue in the next
  column.
- Rows use a 6–9 mm pitch. Short tests keep the 9 mm pitch and compact height
  instead of stretching; long tests shrink towards 6 mm. Box size is derived
  from the pitch and option width (3.2–5.6 mm) so the gaps between boxes stay
  visually balanced without letting boxes merge.
- `style: "columns"` is the legacy column layout: `rows = ceil(question_count /
  columns)` and questions fill one column top-to-bottom before the next starts.
- Bubble centres sit on the row baseline, after the question-number column
  whose width grows with the number of digits. Question numbers are centred in
  that column.
- `identity_style: "segments"` returns seven segment bars per digit plus six
  small connector squares at the corners and middle gaps. The squares are
  separate fillable shapes so a student can write a digit with a continuous
  pen stroke; OMR decodes only the seven segment bars and ignores the
  connectors. With `header_style: "boxes"`, the index field sits on the left
  with the 0–9 legend and group A–D checkboxes sit on the right.
- `cancel_circles` enables the OMR ring check: a filled box surrounded by a
  hand-drawn circle is removed from the answer.
- In the legacy `columns` layout, option gaps expand to fill the column width
  (up to 18 mm) and shrink when the requested gap would not fit.

With the default A4 layout (sheet margin 12 mm, marker 10 mm), the sheet spans
x 27 to 183 mm; the header ends at y 68 mm, the option letters sit at y 72 mm
and the answer rows start at y 80 mm. The table block starts at x 27 mm, with
no outer frame or cell grid lines. If boxes would fall below 3.2 mm, more than
four answer columns would be needed, or the page cannot fit the requested
options, geometry raises `LayoutError` with the reason.

## Valid example

This is accepted by `parse_layout` and contains the blocks `render_exam` expects.

```json
{
  "version": 1,
  "page": {
    "size": "a4",
    "orientation": "portrait",
    "margin_mm": 15
  },
  "theme": {
    "font": "Libertinus Serif",
    "font_size_pt": 10,
    "accent": "#1f4e79",
    "show_borders": true
  },
  "blocks": [
    {
      "type": "header",
      "title": "{exam_title}",
      "subtitle": "{session_name} · {date}",
      "align": "center",
      "show_rule": true
    },
    {
      "type": "student_info",
      "fields": ["name", "group", "student_id", "code"],
      "style": "line",
      "columns": 4
    },
    {
      "type": "instructions",
      "title": "Instructions",
      "text": "Fill in exactly one box per question with a dark pen."
    },
    {
      "type": "questions",
      "columns": 1,
      "show_points": true,
      "show_option_letters": true,
      "spacing_mm": 4
    },
    {
      "type": "answer_sheet",
      "style": "grid",
      "header_style": "boxes",
      "identity_style": "segments",
      "group_letters": true,
      "cancel_circles": true,
      "columns": 3,
      "bubble_radius_mm": 3.0,
      "bubble_gap_mm": 10.8,
      "row_gap_mm": 12.0,
      "margin_mm": 12,
      "marker_size_mm": 10,
      "show_name": true,
      "show_code": true,
      "title": "Answer sheet"
    },
    {
      "type": "footer",
      "text": "{exam_title} · strona {page}"
    }
  ]
}
```

To add an explicit break between sections, insert `{"type": "page_break"}` as a
list element. To use two-column questions, set `"columns": 2` in the `questions`
block.

## Common failures

| Symptom | Cause |
| --- | --- |
| `layout must contain exactly one questions block` | Missing or duplicated `questions` |
| `layout may contain at most one answer_sheet block` | Duplicated sheet |
| `accent must be a #rrggbb colour` | Bad hex value |
| `answer sheet does not fit: ...` | Too many questions for rows/page |
| `answer sheet options do not fit in a column` | Too many options or gaps too wide |
| Typst compilation error | Invalid Typst markup in text fields, or generated-source defects; a missing font may only warn |

Changing the schema means editing the models in `layout.py`, the renderer in
`render.py`, this document, and the example above in the same change.
