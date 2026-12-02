"""Static checks for the AppImage packaging assets."""

from __future__ import annotations

import configparser
import subprocess
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
PKG = ROOT / "packaging" / "appimage"
SCRIPTS = [
    PKG / "build-in-container.sh",
    PKG / "make-appimage.sh",
    ROOT / "scripts" / "build-appimage.sh",
    ROOT / "scripts" / "smoke-test-appimage.sh",
]


def test_packaging_files_exist():
    for name in (
        "build-in-container.sh",
        "make-appimage.sh",
        "default-serve.hook",
        "simpletestsuite.desktop",
        "simpletestsuite.png",
        "simpletestsuite.svg",
    ):
        assert (PKG / name).is_file(), name


def test_icon_is_a_256_png():
    with Image.open(PKG / "simpletestsuite.png") as image:
        assert image.size == (256, 256)
        assert image.format == "PNG"


def test_desktop_entry_launches_the_server():
    parser = configparser.ConfigParser(interpolation=None)
    parser.read(PKG / "simpletestsuite.desktop")
    entry = parser["Desktop Entry"]
    assert entry["Type"] == "Application"
    assert entry["Exec"].startswith("sts serve")
    assert entry["Icon"] == "simpletestsuite"
    assert "Education" in entry["Categories"]


def test_default_hook_starts_service_only_without_arguments():
    text = (PKG / "default-serve.hook").read_text()
    assert '"$#" -eq 0' in text
    assert "set -- serve --open" in text


def test_make_script_uses_python_deployment_and_tests_the_image():
    text = (PKG / "make-appimage.sh").read_text()
    assert "DEPLOY_PYTHON=1" in text
    assert "MAIN_BIN=sts" in text
    assert "--make-appimage" in text
    assert "--simple-test" in text
    assert "default-serve.hook" in text


def test_container_build_installs_project_into_usr():
    text = (PKG / "build-in-container.sh").read_text()
    assert "quick-sharun" in text
    assert "pip install --break-system-packages" in text
    assert "/src" in text and "/out" in text


def test_shell_scripts_parse():
    for script in SCRIPTS:
        result = subprocess.run(["sh", "-n", str(script)], capture_output=True, text=True)
        assert result.returncode == 0, result.stderr
