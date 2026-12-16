"""Template CRUD and built-in template loading."""

from __future__ import annotations

import json
from importlib import resources
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import Template
from ..typst.layout import Layout, default_layout, parse_layout

BUILTIN_PACKAGE = "simpletestsuite"
BUILTIN_DIR = "builtin_templates"


def list_templates(session: Session) -> list[Template]:
    return list(session.scalars(select(Template).order_by(Template.builtin.desc(), Template.name)))


def get_template(session: Session, template_id: int) -> Template | None:
    return session.get(Template, template_id)


def get_template_by_name(session: Session, name: str) -> Template | None:
    return session.scalar(select(Template).where(Template.name == name))


_UNSET = object()


def create_template(
    session: Session,
    *,
    name: str,
    layout: dict[str, Any] | Layout,
    description: str | None = None,
    typst_override: str | None = None,
    builtin: bool = False,
) -> Template:
    if not name.strip():
        raise ValueError("template name is required")
    if get_template_by_name(session, name):
        raise ValueError(f"template {name!r} already exists")
    payload = layout.model_dump() if isinstance(layout, Layout) else parse_layout(layout).model_dump()
    template = Template(
        name=name.strip(),
        description=description,
        layout=payload,
        typst_override=typst_override,
        builtin=builtin,
    )
    session.add(template)
    session.flush()
    return template


def update_template(
    session: Session,
    template_id: int,
    *,
    name: str | None = None,
    description: str | None = None,
    layout: dict[str, Any] | Layout | None = None,
    typst_override: str | None | object = _UNSET,
) -> Template:
    template = get_template(session, template_id)
    if template is None:
        raise ValueError(f"template {template_id} not found")
    if name is not None and name.strip() != template.name:
        if not name.strip():
            raise ValueError("template name is required")
        other = get_template_by_name(session, name.strip())
        if other and other.id != template.id:
            raise ValueError(f"template {name!r} already exists")
        template.name = name.strip()
    if description is not None:
        template.description = description
    if layout is not None:
        template.layout = (
            layout.model_dump() if isinstance(layout, Layout) else parse_layout(layout).model_dump()
        )
    if typst_override is not _UNSET:
        template.typst_override = (
            str(typst_override).strip() or None if typst_override is not None else None
        )
    session.flush()
    return template


def delete_template(session: Session, template_id: int) -> bool:
    template = get_template(session, template_id)
    if template is None:
        return False
    if template.builtin:
        raise ValueError("built-in templates cannot be deleted")
    session.delete(template)
    session.flush()
    return True


def layout_for_template(template: Template | None) -> Layout:
    if template is None or not template.layout:
        return default_layout()
    return parse_layout(template.layout)


def ensure_builtin_templates(session: Session) -> int:
    created = 0
    updated = 0
    try:
        entries = resources.files(BUILTIN_PACKAGE).joinpath(BUILTIN_DIR).iterdir()
        entries = sorted(entries, key=lambda entry: (entry.name != "default.json", entry.name))
    except (ModuleNotFoundError, FileNotFoundError):
        entries = []
    for entry in entries:
        if not entry.name.endswith(".json"):
            continue
        name = entry.name[:-5].replace("_", " ").title()
        if name == "Default":
            name = "Domyślny"
        data = json.loads(entry.read_text(encoding="utf-8"))
        existing = get_template_by_name(session, name)
        if existing is not None:
            stored = (existing.layout or {}).get("version", 1)
            if existing.builtin and int(stored) < int(data.get("version", 1)):
                existing.layout = parse_layout(data).model_dump()
                updated += 1
            continue
        create_template(session, name=name, layout=data, builtin=True)
        created += 1
    session.commit()
    return created + updated
