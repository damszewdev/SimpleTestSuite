"""Static checks for the Qt and GPUI Kit desktop frontends."""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_qt_frontend_assets():
    qt = ROOT / "src" / "simpletestsuite" / "qt"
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


def test_gpui_kit_frontend_assets():
    app = ROOT / "desktop-gpui-kit"
    manifest = json.loads((app / "gpui-shell.json").read_text())
    assert manifest["entry"] == "main.js"
    assert manifest["window"]["width"] >= 1024
    assert "127.0.0.1" in manifest["capabilities"]["network"]["hosts"]
    main = (app / "main.js").read_text()
    assert "gpui-kit" in main
    assert "fetch(" in main
    assert "WebView" not in main
    script = ROOT / "scripts" / "build-gpui-kit-appimage.sh"
    assert script.is_file()
    assert "gpui-shell" in script.read_text()
    assert (ROOT / "docs" / "GPUI_KIT.md").is_file()
