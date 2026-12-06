from __future__ import annotations

from importlib import resources


def test_kirigami_qml_assets_are_packaged():
    base = resources.files("simpletestsuite.kirigami").joinpath("qml")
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

    launcher = Path(__file__).resolve().parents[1] / "scripts" / "run-kirigami.sh"
    assert launcher.is_file()
    assert launcher.stat().st_mode & 0o111
