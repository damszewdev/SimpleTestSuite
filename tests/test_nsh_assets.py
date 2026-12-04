"""Static checks for the native NSH desktop packaging assets."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
DESKTOP = ROOT / "desktop"
SCRIPTS = [
    ROOT / "scripts" / "build-backend.sh",
    ROOT / "scripts" / "build-gpui-host.sh",
    ROOT / "scripts" / "build-nsh-appimage.sh",
    ROOT / "scripts" / "smoke-test-nsh-appimage.sh",
]


def test_nsh_project_and_capabilities():
    config = json.loads((DESKTOP / "nsh.json").read_text())
    assert config["name"] == "SimpleTestSuite"
    assert config["id"] == "dev.simpletestsuite.desktop"
    assert config["icon"] == "assets/icon.png"
    capabilities = config["capabilities"]
    assert "webview" not in capabilities
    assert "127.0.0.1" in capabilities["network"]["hosts"]
    assert capabilities["picker"] is True
    assert capabilities["windows"]["max"] >= 1


def test_nsh_app_uses_the_native_api_and_no_webview():
    source = (DESKTOP / "App.tsx").read_text()
    assert "WebView" not in source
    assert "process.spawn" not in source
    assert "/api/native/" in source
    assert "STS_PORT" in source
    for screen in ("Pulpit", "Pytania", "Uczniowie", "Testy", "Sprawdziany", "Szablony"):
        assert screen in source
    assert "Synchronizacja" in source
    assert "/api/native/sync/run" in source


def test_android_sync_assets():
    manifest = (ROOT / "android" / "app" / "src" / "main" / "AndroidManifest.xml").read_text()
    assert "android.permission.INTERNET" in manifest
    gradle = (ROOT / "android" / "gradle" / "libs.versions.toml").read_text()
    assert "play-services-auth" in gradle
    for name in ("SyncCrypto.kt", "SyncManager.kt", "GoogleDrive.kt", "GoogleAuth.kt"):
        assert (ROOT / "android" / "app" / "src" / "main" / "java" / "dev" / "simpletestsuite" / "mobile" / name).is_file()
    assert (ROOT / "docs" / "SYNC.md").is_file()


def test_gpui_host_has_no_webview_or_video():
    manifest = (ROOT / "packaging" / "gpui-host" / "Cargo.toml").read_text()
    assert "default-features = false" in manifest
    assert '"webview"' not in manifest
    assert '"video"' not in manifest
    script = (ROOT / "scripts" / "build-gpui-host.sh").read_text()
    assert "RUST_FONTCONFIG_DLOPEN=1" in script
    assert "lib(gtk|webkit|gstreamer)" in script
    main = (ROOT / "packaging" / "gpui-host" / "src" / "main.rs").read_text()
    assert "inline_root: true" in main
    assert "AppView" in main
    assert "run_app" not in main


def test_appimage_launcher_runs_and_stops_the_backend():
    script = (ROOT / "scripts" / "build-nsh-appimage.sh").read_text()
    assert '"$LIB/backend/sts" serve' in script
    assert "sts-gpui-host" in script
    assert "kill \"$BACKEND\"" in script
    assert "bundle.nshc" in script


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
