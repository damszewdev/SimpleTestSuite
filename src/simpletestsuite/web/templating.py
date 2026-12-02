"""Shared Jinja setup and small response helpers."""

from __future__ import annotations

from pathlib import Path
from urllib.parse import urlencode

from fastapi import Request
from fastapi.responses import RedirectResponse
from fastapi.templating import Jinja2Templates

TEMPLATE_DIR = Path(__file__).resolve().parent / "templates"
templates = Jinja2Templates(directory=str(TEMPLATE_DIR))
templates.env.globals["app_name"] = "SimpleTestSuite"


def option_label(index: int) -> str:
    return chr(ord("A") + index) if 0 <= index < 26 else str(index + 1)


templates.env.globals["option_label"] = option_label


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
