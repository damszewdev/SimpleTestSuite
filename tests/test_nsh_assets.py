"""Static checks for the NSH desktop packaging assets."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
DESKTOP = ROOT / "desktop"
SCRIPTS = [
    ROOT / "scripts" / "build-backend.sh",
    ROOT / "scripts" / "build-nsh-appimage.sh",
    ROOT / "scripts" / "smoke-test-nsh-appimage.sh",
]


def test_nsh_project_and_capabilities():
    config = json.loads((DESKTOP / "nsh.json").read_text())
    assert config["name"] == "SimpleTestSuite"
    assert config["id"] == "dev.simpletestsuite.desktop"
    assert config["icon"] == "assets/icon.png"
    capabilities = config["capabilities"]
    assert "sts" in capabilities["process"]["execute"]
    assert "127.0.0.1" in capabilities["webview"]["hosts"]
    assert capabilities["windows"]["max"] >= 1


def test_nsh_app_starts_backend_and_shows_webview():
    source = (DESKTOP / "App.tsx").read_text()
    assert 'process.spawn("sts"' in source
    assert "WebView" in source
    assert 'Application.on("quit"' in source
    assert "/api/health" in source


def test_icon_is_a_256_png():
    with Image.open(DESKTOP / "assets" / "icon.png") as image:
        assert image.size == (256, 256)
        assert image.format == "PNG"


def test_backend_entry_and_scripts_exist():
    assert (ROOT / "packaging" / "backend" / "entry.py").is_file()
    for script in SCRIPTS:
        assert script.is_file(), script
        result = subprocess.run(["sh", "-n", str(script)], capture_output=True, text=True)
        assert result.returncode == 0, result.stderr


def test_old_tauri_and_python_appimage_builds_are_gone():
    assert not (DESKTOP / "src-tauri").exists()
    assert not (ROOT / "packaging" / "tauri").exists()
    assert not (ROOT / "packaging" / "appimage").exists()
    assert not (ROOT / "scripts" / "build-appimage.sh").exists()
    assert not (ROOT / "scripts" / "build-tauri-appimage.sh").exists()
