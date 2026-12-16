from __future__ import annotations

from importlib import resources


def test_kirigami_qml_assets_are_packaged():
    base = resources.files("simpletestsuite.apps.kirigami").joinpath("qml")
    for name in (
        "Main.qml",
        "DashboardPage.qml",
        "QuestionsPage.qml",
        "StudentsPage.qml",
        "ExamsPage.qml",
        "SessionsPage.qml",
        "TemplatesPage.qml",
        "SettingsPage.qml",
    ):
        assert base.joinpath(name).is_file(), name


def test_kirigami_launcher_is_executable():
    from pathlib import Path

    scripts = Path(__file__).resolve().parents[1] / "scripts"
    for name in (
        "run-kirigami.sh",
        "setup-kirigami-distrobox.sh",
        "build-kirigami-appimage.sh",
        "smoke-test-kirigami-appimage.sh",
    ):
        launcher = scripts / name
        assert launcher.is_file(), name
        assert launcher.stat().st_mode & 0o111, name
