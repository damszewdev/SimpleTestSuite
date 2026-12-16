from __future__ import annotations

from simpletestsuite.core.models import Template
from simpletestsuite.core.services.templates import (
    ensure_builtin_templates,
    get_template_by_name,
)
from simpletestsuite.core.typst.layout import PageBreakBlock, default_layout


def test_builtin_templates_upgrade_old_layouts(db_session):
    layout = default_layout().model_dump()
    layout["version"] = 1
    for block in layout["blocks"]:
        if block["type"] == "answer_sheet":
            block.update(columns=4, bubble_radius_mm=1.9, bubble_gap_mm=7, row_gap_mm=8)
    layout["blocks"].insert(-1, PageBreakBlock().model_dump())
    db_session.add(Template(name="Domyślny", layout=layout, builtin=True))
    db_session.commit()

    ensure_builtin_templates(db_session)

    template = get_template_by_name(db_session, "Domyślny")
    assert template is not None
    assert template.layout["version"] == 4
    answer_sheet = next(
        block for block in template.layout["blocks"] if block["type"] == "answer_sheet"
    )
    assert answer_sheet["columns"] == 3
    assert answer_sheet["bubble_radius_mm"] == 3.0
    assert answer_sheet["style"] == "grid"
    assert answer_sheet["header_style"] == "boxes"
    assert answer_sheet["identity_style"] == "segments"
    assert answer_sheet["group_letters"] is True
    assert answer_sheet["student_id_digits"] == 6
    assert all(block["type"] != "page_break" for block in template.layout["blocks"])
