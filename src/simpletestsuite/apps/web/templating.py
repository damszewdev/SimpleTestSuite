"""Shared Jinja setup and small response helpers."""

from __future__ import annotations

import re
from pathlib import Path
from urllib.parse import urlencode

from fastapi import Request
from fastapi.responses import RedirectResponse
from fastapi.templating import Jinja2Templates
from markupsafe import Markup, escape

TEMPLATE_DIR = Path(__file__).resolve().parent / "templates"
templates = Jinja2Templates(directory=str(TEMPLATE_DIR))
templates.env.globals["app_name"] = "SimpleTestSuite"


def option_label(index: int) -> str:
    return chr(ord("A") + index) if 0 <= index < 26 else str(index + 1)


templates.env.globals["option_label"] = option_label

STATUS_PL = {
    "draft": "szkic",
    "ready": "gotowy",
    "printed": "wydrukowany",
    "scanned": "zeskanowany",
    "graded": "sprawdzony",
    "ok": "OK",
    "unknown": "nieznany",
    "error": "błąd",
    "pending": "czeka",
    "manual": "ręcznie",
    "correct": "dobrze",
    "wrong": "źle",
    "blank": "brak",
    "invalid": "błąd",
    "active": "aktywny",
    "inactive": "nieaktywny",
}


def status_label(value: str) -> str:
    return STATUS_PL.get(str(value), str(value))


templates.env.globals["status_label"] = status_label

FIELD_PL = {
    "name": "Imię i nazwisko",
    "group": "Grupa",
    "student_id": "Numer indeksu",
    "code": "Kod",
    "date": "Data",
    "signature": "Podpis",
}


def field_label(field: str) -> str:
    return FIELD_PL.get(field, field)


templates.env.globals["field_label"] = field_label


def plain_markup(value: object) -> Markup:
    """Small, safe preview of Typst markup for HTML lists.

    It handles the constructs used by the demo bank: inline math, *bold* and
    _italic_.  It is deliberately not a full Typst renderer; the PDF is still
    compiled by Typst.
    """

    text = str(escape(str(value)))

    def math(match: re.Match[str]) -> str:
        body = match.group(1)
        for source, target in (
            ("pi", "π"),
            ("times", "×"),
            ("cdot", "·"),
            ("le", "≤"),
            ("ge", "≥"),
            ("ne", "≠"),
            ("->", "→"),
        ):
            body = body.replace(source, target)
        return re.sub(r"\^([A-Za-z0-9]+)", r"<sup>\1</sup>", body)

    text = re.sub(r"\$([^$]*)\$", math, text)
    text = re.sub(r"\*([^*]+)\*", r"<strong>\1</strong>", text)
    text = re.sub(r"_([^_]+)_", r"<em>\1</em>", text)
    return Markup(text)


templates.env.filters["plain"] = plain_markup


def points_label(value: object) -> str:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return str(value)
    return f"{number:.2f}".rstrip("0").rstrip(".").replace(".", ",")


templates.env.filters["points"] = points_label


def render(request: Request, name: str, **context):
    context.setdefault("request", request)
    return templates.TemplateResponse(request, name, context)


def flash_redirect(url: str, message: str | None = None, kind: str = "ok") -> RedirectResponse:
    if message:
        separator = "&" if "?" in url else "?"
        url = f"{url}{separator}{urlencode({'msg': message, 'kind': kind})}"
    return RedirectResponse(url, status_code=303)


def int_list(values) -> list[int]:
    result = []
    for value in values or []:
        try:
            result.append(int(value))
        except (TypeError, ValueError):
            continue
    return result
