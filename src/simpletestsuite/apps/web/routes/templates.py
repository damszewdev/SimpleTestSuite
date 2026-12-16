"""Template list and simple visual layout editor."""

from __future__ import annotations

import json

from fastapi import APIRouter, Depends, Request
from fastapi.responses import Response
from sqlalchemy.orm import Session

from ....core.services.templates import (
    create_template,
    delete_template,
    export_template,
    get_template,
    import_template,
    layout_for_template,
    list_templates,
    update_template,
)
from ....core.typst.layout import (
    AnswerSheetBlock,
    FooterBlock,
    HeaderBlock,
    InstructionsBlock,
    Layout,
    PageCfg,
    QuestionsBlock,
    StudentInfoBlock,
    ThemeCfg,
)
from ....core.services.open import open_path, write_generated
from ....core.typst.render import render_layout_preview, render_preview_png
from ....api.deps import get_db
from ....core.errors import friendly_error
from ..fonts import available_fonts
from ..templating import flash_redirect, render

router = APIRouter(prefix="/templates", tags=["templates"])


def _checked(form, name: str, default: bool = False) -> bool:
    value = form.get(name)
    if value is None:
        return default
    return str(value).lower() in {"on", "true", "1", "yes"}


def layout_from_form(form) -> Layout:
    fields = [
        name
        for name in ("name", "group", "student_id", "code", "date", "signature")
        if form.get(f"student_field_{name}") is not None
    ]
    title_digits = form.get("student_id_digits")
    blocks = [
        HeaderBlock(
            title=str(form.get("header_title", "{exam_title}")),
            subtitle=str(form.get("header_subtitle", "{session_name} · {date}")),
            align=str(form.get("header_align", "center")),
            show_rule=_checked(form, "header_rule", True),
        ),
        StudentInfoBlock(
            fields=fields or ["name", "group", "code"],
            style=str(form.get("student_style", "line")),
            columns=int(form.get("student_columns", 3) or 3),
        ),
        InstructionsBlock(
            title=str(form.get("instructions_title", "Instrukcja")),
            text=str(form.get("instructions_text", "")),
        ),
        QuestionsBlock(
            columns=int(form.get("questions_columns", 1) or 1),
            show_points=_checked(form, "show_points", True),
            show_option_letters=_checked(form, "show_option_letters", True),
            spacing_mm=float(form.get("spacing_mm", 4) or 4),
        ),
        AnswerSheetBlock(
            style=str(form.get("answer_style", "grid")),
            header_style=str(form.get("header_style", "boxes")),
            identity_style=str(form.get("identity_style", "segments")),
            group_letters=_checked(form, "group_letters", False),
            show_legend=_checked(form, "show_legend", True),
            cancel_circles=_checked(form, "cancel_circles", True),
            columns=int(form.get("answer_columns", 3) or 3),
            bubble_radius_mm=float(form.get("bubble_radius_mm", 3.0) or 3.0),
            bubble_gap_mm=float(form.get("bubble_gap_mm", 10.8) or 10.8),
            row_gap_mm=float(form.get("row_gap_mm", 12.0) or 12.0),
            margin_mm=float(form.get("answer_margin_mm", 12) or 12),
            marker_size_mm=float(form.get("marker_size_mm", 10) or 10),
            show_name=_checked(form, "sheet_show_name", True),
            show_code=_checked(form, "sheet_show_code", True),
            student_id_digits=int(6 if title_digits in (None, "") else title_digits),
            group_digits=int(form.get("group_digits", 0) or 0),
            title=str(form.get("answer_title", "Arkusz odpowiedzi")),
        ),
        FooterBlock(text=str(form.get("footer_text", "{exam_title} · strona {page}"))),
    ]
    return Layout(
        page=PageCfg(
            size=str(form.get("page_size", "a4")),
            orientation=str(form.get("orientation", "portrait")),
            margin_mm=float(form.get("margin_mm", 15) or 15),
        ),
        theme=ThemeCfg(
            font=str(form.get("font", "Libertinus Serif")),
            font_size_pt=float(form.get("font_size_pt", 10) or 10),
            accent=str(form.get("accent", "#111111")),
            image_grayscale=_checked(form, "theme_image_grayscale", True),
        ),
        blocks=blocks,
    )


def _layout_values(layout: Layout) -> dict:
    header = layout.block("header")
    student = layout.block("student_info")
    instructions = layout.block("instructions")
    questions = layout.block("questions")
    sheet = layout.answer_sheet
    footer = layout.block("footer")
    values = {
        "page_size": layout.page.size,
        "orientation": layout.page.orientation,
        "margin_mm": layout.page.margin_mm,
        "font": layout.theme.font,
        "font_size_pt": layout.theme.font_size_pt,
        "accent": layout.theme.accent,
        "theme_image_grayscale": layout.theme.image_grayscale,
        "header_title": getattr(header, "title", "{exam_title}"),
        "header_subtitle": getattr(header, "subtitle", ""),
        "header_align": getattr(header, "align", "center"),
        "header_rule": getattr(header, "show_rule", True),
        "student_fields": list(getattr(student, "fields", [])) if student else [],
        "student_style": getattr(student, "style", "line"),
        "student_columns": getattr(student, "columns", 3),
        "instructions_title": getattr(instructions, "title", "Instrukcja"),
        "instructions_text": getattr(instructions, "text", ""),
        "questions_columns": getattr(questions, "columns", 1),
        "show_points": getattr(questions, "show_points", True),
        "show_option_letters": getattr(questions, "show_option_letters", True),
        "spacing_mm": getattr(questions, "spacing_mm", 4),
        "answer_style": getattr(sheet, "style", "grid"),
        "header_style": getattr(sheet, "header_style", "boxes"),
        "identity_style": getattr(sheet, "identity_style", "segments"),
        "group_letters": getattr(sheet, "group_letters", False),
        "show_legend": getattr(sheet, "show_legend", True),
        "cancel_circles": getattr(sheet, "cancel_circles", True),
        "answer_columns": getattr(sheet, "columns", 4),
        "bubble_radius_mm": getattr(sheet, "bubble_radius_mm", 3.0),
        "bubble_gap_mm": getattr(sheet, "bubble_gap_mm", 10.8),
        "row_gap_mm": getattr(sheet, "row_gap_mm", 12.0),
        "answer_margin_mm": getattr(sheet, "margin_mm", 12),
        "marker_size_mm": getattr(sheet, "marker_size_mm", 10),
        "sheet_show_name": getattr(sheet, "show_name", True),
        "sheet_show_code": getattr(sheet, "show_code", True),
        "student_id_digits": getattr(sheet, "student_id_digits", 6),
        "group_digits": getattr(sheet, "group_digits", 0),
        "answer_title": getattr(sheet, "title", "Arkusz odpowiedzi"),
        "footer_text": getattr(footer, "text", "{exam_title} · strona {page}"),
    }
    return values


@router.get("")
def template_list(request: Request, db: Session = Depends(get_db)):
    return render(request, "templates/list.html", templates=list_templates(db))


@router.post("/new")
def template_new(db: Session = Depends(get_db)):
    names = {t.name for t in list_templates(db)}
    name = "Nowy szablon"
    counter = 2
    while name in names:
        name = f"Nowy szablon {counter}"
        counter += 1
    template = create_template(db, name=name, layout=layout_for_template(None))
    db.commit()
    return flash_redirect(f"/templates/{template.id}/editor", "Szablon zrobiony.")


@router.post("/{template_id}/duplicate")
def template_duplicate(template_id: int, db: Session = Depends(get_db)):
    source = get_template(db, template_id)
    if source is None:
        return flash_redirect("/templates", "Nie znaleziono szablonu.", "bad")
    names = {t.name for t in list_templates(db)}
    name = f"{source.name} copy"
    counter = 2
    while name in names:
        name = f"{source.name} copy {counter}"
        counter += 1
    template = create_template(
        db,
        name=name,
        layout=source.layout,
        description=source.description,
        typst_override=source.typst_override,
    )
    db.commit()
    return flash_redirect(f"/templates/{template.id}/editor", "Szablon skopiowany.")


@router.get("/import")
def template_import_form(request: Request):
    return render(request, "templates/import.html", error=None)


@router.post("/import")
async def template_import(request: Request, db: Session = Depends(get_db)):
    form = await request.form()
    upload = form.get("file")
    raw = str(form.get("json", "") or "")
    if upload is not None and getattr(upload, "filename", ""):
        raw = (await upload.read()).decode("utf-8-sig")
    if not raw.strip():
        return render(
            request,
            "templates/import.html",
            error="Wybierz plik JSON albo wklej zawartość szablonu.",
        )
    try:
        payload = json.loads(raw)
        template = import_template(db, payload)
        db.commit()
    except (ValueError, TypeError, UnicodeDecodeError) as exc:
        db.rollback()
        return render(request, "templates/import.html", error=friendly_error(exc))
    return flash_redirect("/templates", f"Zaimportowano szablon: {template.name}.")


@router.get("/{template_id}/export")
def template_export(template_id: int, db: Session = Depends(get_db)):
    template = get_template(db, template_id)
    if template is None:
        return flash_redirect("/templates", "Nie znaleziono szablonu.", "bad")
    body = json.dumps(export_template(template), ensure_ascii=False, indent=2)
    return Response(
        body,
        media_type="application/json",
        headers={
            "Content-Disposition": f'attachment; filename="template-{template_id}.json"'
        },
    )


@router.get("/{template_id}/editor")
def template_editor(template_id: int, request: Request, db: Session = Depends(get_db)):
    template = get_template(db, template_id)
    if template is None:
        return flash_redirect("/templates", "Nie znaleziono szablonu.", "bad")
    layout = layout_for_template(template)
    values = _layout_values(layout)
    values["typst_override"] = template.typst_override or ""
    return render(
        request,
        "templates/editor.html",
        template=template,
        layout=layout,
        values=values,
        fonts=available_fonts(),
        error=None,
    )


def _preview_pdf(
    request: Request, layout: Layout, key: str, typst_override: str | None = None
):
    out = request.app.state.settings.builds_dir / "previews" / key
    return render_layout_preview(
        layout,
        out,
        question_count=8,
        max_options=4,
        typst_override=typst_override,
    )


def _preview_response(
    request: Request,
    layout: Layout,
    key: str,
    target: str,
    typst_override: str | None = None,
) -> Response:
    pdf_path = _preview_pdf(request, layout, key, typst_override)
    import pypdfium2 as pdfium

    document = pdfium.PdfDocument(str(pdf_path))
    page = 0 if target != "answer" else len(document) - 1
    png = render_preview_png(pdf_path, page=page, dpi=100)
    return Response(content=png, media_type="image/png")


@router.get("/{template_id}/open-preview")
def template_open_preview(
    template_id: int,
    request: Request,
    target: str = "answer",
    db: Session = Depends(get_db),
):
    template = get_template(db, template_id)
    if template is None:
        return flash_redirect("/templates", "Nie znaleziono szablonu.", "bad")
    pdf_path = _preview_pdf(
        request,
        layout_for_template(template),
        f"tpl-{template_id}-open-{target}",
        template.typst_override,
    )
    import pypdfium2 as pdfium

    document = pdfium.PdfDocument(str(pdf_path))
    page = 0 if target != "answer" else len(document) - 1
    png = render_preview_png(pdf_path, page=page, dpi=110)
    path = write_generated(
        request.app.state.settings.builds_dir / "exports",
        f"szablon-{template_id}-{target}.png",
        png,
    )
    try:
        open_path(path)
    except (OSError, RuntimeError) as exc:
        return flash_redirect(f"/templates/{template_id}/editor", f"Nie udało się otworzyć podglądu: {exc}", "bad")
    return flash_redirect(f"/templates/{template_id}/editor", "Podgląd otwarty.")


@router.post("/{template_id}/editor")
async def template_save(template_id: int, request: Request, db: Session = Depends(get_db)):
    form = await request.form()
    try:
        layout = layout_from_form(form)
        update_template(
            db,
            template_id,
            name=str(form.get("name", "")).strip() or None,
            description=str(form.get("description", "")).strip() or None,
            layout=layout,
            typst_override=str(form.get("typst_override", "")).strip() or None,
        )
        db.commit()
    except (ValueError, TypeError) as exc:
        db.rollback()
        template = get_template(db, template_id)
        return render(
            request,
            "templates/editor.html",
            template=template,
            layout=layout_for_template(template),
            values=dict(form),
            fonts=available_fonts(),
            error=friendly_error(exc),
        )
    return flash_redirect(f"/templates/{template_id}/editor", "Szablon zapisany.")


@router.get("/{template_id}/preview.png")
def template_preview_saved(
    template_id: int, request: Request, target: str = "test", db: Session = Depends(get_db)
):
    template = get_template(db, template_id)
    if template is None:
        return Response("template not found", status_code=404)
    return _preview_response(
        request,
        layout_for_template(template),
        f"tpl-{template_id}-{target}",
        target,
        template.typst_override,
    )


@router.post("/{template_id}/preview.png")
async def template_preview_form(template_id: int, request: Request, target: str = "test"):
    form = await request.form()
    try:
        layout = layout_from_form(form)
    except (ValueError, TypeError) as exc:
        return Response(str(exc), status_code=400)
    return _preview_response(
        request,
        layout,
        f"tpl-{template_id}-draft-{target}",
        target,
        str(form.get("typst_override", "")).strip() or None,
    )


@router.post("/{template_id}/delete")
def template_delete(template_id: int, db: Session = Depends(get_db)):
    try:
        delete_template(db, template_id)
        db.commit()
    except ValueError as exc:
        db.rollback()
        return flash_redirect("/templates", friendly_error(exc), "bad")
    return flash_redirect("/templates", "Szablon usunięty.")
