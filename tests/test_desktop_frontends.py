"""Static checks for the supported desktop frontend."""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_qt_frontend_assets():
    qt = ROOT / "src" / "simpletestsuite" / "apps" / "qt"
    for name in ("app.py", "pages_core.py", "pages_sessions.py", "widgets.py"):
        assert (qt / name).is_file(), name
    assert (ROOT / "src" / "simpletestsuite" / "backend.py").is_file()
    script = ROOT / "scripts" / "build-qt-appimage.sh"
    smoke = ROOT / "scripts" / "smoke-test-qt-appimage.sh"
    assert script.is_file()
    assert smoke.is_file()
    assert "PySide6" in script.read_text() or "PySide6" in (ROOT / "pyproject.toml").read_text()
    assert (ROOT / "docs" / "QT.md").is_file()
    text = (qt / "app.py").read_text()
    assert "QApplication" in text
    assert "WebEngine" not in text


def test_template_page_has_create_import_export_controls():
    text = (
        ROOT
        / "src"
        / "simpletestsuite"
        / "apps"
        / "qt"
        / "pages_sessions.py"
    ).read_text()
    for label in ("Utwórz", "Importuj", "Eksportuj"):
        assert label in text
