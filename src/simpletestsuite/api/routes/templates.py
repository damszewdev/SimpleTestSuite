"""/api/v1 templates endpoints."""

from __future__ import annotations

import json
import tempfile
from pathlib import Path

from fastapi import APIRouter, Depends, File, Request, UploadFile
from fastapi.responses import Response
from sqlalchemy.orm import Session

from ...core.typst.layout import default_layout, parse_layout
from ...core.typst.render import render_layout_preview, render_preview_png
from ...core.services.templates import (
    create_template,
    delete_template,
    export_template,
    get_template,
    import_template,
    list_templates,
    unique_template_name,
    update_template,
)
from ..deps import get_db
from ...core.errors import friendly_error

from .common import _fail
from .serializers import _template

router = APIRouter(prefix="/api/v1", tags=["v1"])


@router.get("/templates")
def templates(db: Session = Depends(get_db)):
    return {"templates": [_template(item) for item in list_templates(db)]}


@router.post("/templates")
async def template_create(request: Request, db: Session = Depends(get_db)):
    try:
        payload = await request.json() if await request.body() else {}
    except ValueError:
        payload = {}
    try:
        name = str(payload.get("name") or "").strip()
        if not name:
            name = unique_template_name(db, "Nowy szablon")
        item = create_template(
            db,
            name=name,
            layout=payload.get("layout") or default_layout(),
            description=str(payload.get("description") or "").strip() or None,
            typst_override=str(payload.get("typst_override") or "").strip() or None,
        )
        db.commit()
    except (ValueError, TypeError) as exc:
        db.rollback()
        return _fail(friendly_error(exc))
    return _template(item)


@router.post("/templates/import")
async def template_import(file: UploadFile = File(...), db: Session = Depends(get_db)):
    try:
        payload = json.loads((await file.read()).decode("utf-8-sig"))
        item = import_template(db, payload)
        db.commit()
    except (ValueError, TypeError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        db.rollback()
        return _fail(friendly_error(exc))
    return _template(item)


@router.post("/templates/preview")
async def template_preview(request: Request):
    payload = await request.json()
    target = str(payload.get("target", "test"))
    override = str(payload.get("typst_override") or "").strip() or None
    try:
        layout = parse_layout(payload.get("layout") or {})
        with tempfile.TemporaryDirectory(prefix="sts-preview-") as raw:
            pdf = render_layout_preview(
                layout,
                Path(raw),
                question_count=8,
                max_options=4,
                typst_override=override,
            )
            import pypdfium2 as pdfium

            document = pdfium.PdfDocument(str(pdf))
            page = 0 if target != "answer" else len(document) - 1
            png = render_preview_png(pdf, page=page, dpi=140)
    except (ValueError, TypeError, RuntimeError) as exc:
        return _fail(friendly_error(exc))
    return Response(png, media_type="image/png")


@router.get("/templates/{template_id}")
def template_detail(template_id: int, db: Session = Depends(get_db)):
    item = get_template(db, template_id)
    if item is None:
        return _fail("template not found", 404)
    return _template(item)


@router.put("/templates/{template_id}")
async def template_update(template_id: int, request: Request, db: Session = Depends(get_db)):
    payload = await request.json()
    override = (
        {"typst_override": str(payload["typst_override"]).strip() or None}
        if "typst_override" in payload
        else {}
    )
    try:
        item = update_template(
            db,
            template_id,
            name=payload.get("name"),
            description=payload.get("description"),
            layout=payload.get("layout"),
            **override,
        )
        db.commit()
    except (ValueError, TypeError) as exc:
        db.rollback()
        return _fail(friendly_error(exc))
    return _template(item)


@router.post("/templates/{template_id}/duplicate")
def template_duplicate(template_id: int, db: Session = Depends(get_db)):
    source = get_template(db, template_id)
    if source is None:
        return _fail("template not found", 404)
    names = {item.name for item in list_templates(db)}
    name = f"{source.name} copy"
    counter = 2
    while name in names:
        name = f"{source.name} copy {counter}"
        counter += 1
    item = create_template(
        db,
        name=name,
        layout=source.layout,
        description=source.description,
        typst_override=source.typst_override,
    )
    db.commit()
    return _template(item)


@router.get("/templates/{template_id}/export")
def template_export(template_id: int, db: Session = Depends(get_db)):
    item = get_template(db, template_id)
    if item is None:
        return _fail("template not found", 404)
    body = json.dumps(export_template(item), ensure_ascii=False, indent=2)
    return Response(
        body,
        media_type="application/json",
        headers={
            "Content-Disposition": f'attachment; filename="template-{template_id}.json"'
        },
    )


@router.delete("/templates/{template_id}")
def template_delete(template_id: int, db: Session = Depends(get_db)):
    try:
        delete_template(db, template_id)
        db.commit()
    except ValueError as exc:
        db.rollback()
        return _fail(friendly_error(exc))
    return {"ok": True}
