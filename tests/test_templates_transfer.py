"""Template creation, JSON import/export and built-in style variety."""

from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient

from simpletestsuite.apps.web.app import create_app
from simpletestsuite.core.config import Settings
from simpletestsuite.core.services.templates import BUILTIN_DIR, BUILTIN_PACKAGE
from simpletestsuite.core.typst.layout import default_layout, parse_layout


@pytest.fixture()
def client(tmp_path):
    settings = Settings(data_dir=tmp_path)
    app = create_app(settings)
    with TestClient(app) as test_client:
        test_client.settings = settings
        yield test_client


def _json(response):
    assert response.status_code == 200, response.text
    return response.json()


def test_template_create_import_export_roundtrip(client):
    layout = default_layout().model_dump()
    layout["page"]["margin_mm"] = 21
    created = _json(
        client.post(
            "/api/v1/templates",
            json={
                "name": "Mój eksport",
                "description": "Testowy szablon",
                "layout": layout,
                "typst_override": "",
            },
        )
    )
    assert created["name"] == "Mój eksport"
    assert created["layout"]["page"]["margin_mm"] == 21

    exported = client.get(f"/api/v1/templates/{created['id']}/export")
    assert exported.status_code == 200
    assert exported.headers["content-type"].startswith("application/json")
    payload = json.loads(exported.text)
    assert payload["format"] == "simpletestsuite.template"
    assert payload["version"] == 1
    assert payload["name"] == "Mój eksport"
    assert payload["layout"]["page"]["margin_mm"] == 21

    imported = _json(
        client.post(
            "/api/v1/templates/import",
            files={
                "file": (
                    "moj-szablon.json",
                    exported.content,
                    "application/json",
                )
            },
        )
    )
    assert imported["name"] == "Mój eksport (2)"
    assert imported["layout"]["page"]["margin_mm"] == 21
    assert imported["description"] == "Testowy szablon"
    assert imported["id"] != created["id"]

    raw_layout_import = _json(
        client.post(
            "/api/v1/templates/import",
            files={
                "file": (
                    "raw.json",
                    json.dumps(layout).encode(),
                    "application/json",
                )
            },
        )
    )
    assert raw_layout_import["layout"]["blocks"]

    assert client.delete(f"/api/v1/templates/{imported['id']}").status_code == 200


def test_web_template_create_export_and_import(client):
    page = client.get("/templates")
    assert page.status_code == 200
    for label in ("Utwórz szablon", "Importuj szablon", "Eksportuj"):
        assert label in page.text

    before = len(_json(client.get("/api/v1/templates"))["templates"])
    created = client.post("/templates/new", follow_redirects=False)
    assert created.status_code == 303
    new_id = int(created.headers["location"].split("/")[2].split("/")[0])
    assert len(_json(client.get("/api/v1/templates"))["templates"]) == before + 1
    assert client.get(f"/templates/{new_id}/editor").status_code == 200

    exported = client.get(f"/templates/{new_id}/export")
    assert exported.status_code == 200
    assert "attachment" in exported.headers["content-disposition"]
    payload = json.loads(exported.text)
    assert payload["format"] == "simpletestsuite.template"
    assert payload["layout"]["blocks"]

    import_page = client.get("/templates/import")
    assert import_page.status_code == 200
    assert "Importuj szablon" in import_page.text
    imported = client.post(
        "/templates/import",
        data={"json": exported.text},
        follow_redirects=False,
    )
    assert imported.status_code == 303
    assert "Zaimportowano" in imported.headers["location"].replace("+", " ")
    assert len(_json(client.get("/api/v1/templates"))["templates"]) == before + 2

    bad = client.post("/templates/import", data={"json": "{not json"})
    assert bad.status_code == 200
    assert "JSON" in bad.text


def test_builtin_templates_have_distinct_question_layouts():
    sources = []
    for entry in sorted(
        resources_join().iterdir(), key=lambda item: item.name
    ):
        if not entry.name.endswith(".json"):
            continue
        data = json.loads(entry.read_text(encoding="utf-8"))
        sources.append((entry.name, data, parse_layout(data)))

    assert len(sources) == 9
    assert {data["version"] for _name, data, _layout in sources} == {5}

    question_columns = {
        layout.block("questions").columns for _name, _data, layout in sources
    }
    font_sizes = {
        layout.theme.font_size_pt for _name, _data, layout in sources
    }
    fonts = {layout.theme.font for _name, _data, layout in sources}
    assert question_columns == {1, 2}
    assert sum(
        1 for _name, _data, layout in sources if layout.block("questions").columns == 2
    ) >= 3
    assert len(font_sizes) >= 5
    assert len(fonts) >= 4
    accents = [layout.theme.accent for _name, _data, layout in sources]
    assert sum(1 for accent in accents if accent != "#111111") <= 1

    signatures = {
        (
            layout.theme.font,
            layout.theme.font_size_pt,
            layout.theme.accent,
            layout.block("questions").columns,
            layout.block("questions").spacing_mm,
            layout.block("header").align,
            layout.block("student_info").style if layout.block("student_info") else None,
        )
        for _name, _data, layout in sources
    }
    assert len(signatures) == len(sources)


def resources_join():
    from importlib import resources

    return resources.files(BUILTIN_PACKAGE).joinpath(BUILTIN_DIR)
