"""Run the experimental Kirigami frontend against a running backend."""

from __future__ import annotations

import os
import signal
import sys
from pathlib import Path

from PySide6.QtCore import QUrl
from PySide6.QtGui import QGuiApplication, QIcon
from PySide6.QtQml import QQmlApplicationEngine

from .. import __version__
from .bridge import Bridge


def _add_system_qml_paths(engine: QQmlApplicationEngine) -> None:
    for candidate in ("/usr/lib64/qt6/qml", "/usr/lib/qt6/qml"):
        path = Path(candidate)
        if path.is_dir():
            engine.addImportPath(str(path))


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv if argv is None else argv)
    base_url = os.environ.get("STS_API_URL", "http://127.0.0.1:8765")
    os.environ.setdefault("QT_QUICK_CONTROLS_STYLE", "org.kde.desktop")
    app = QGuiApplication(argv)
    app.setApplicationName("SimpleTestSuite")
    app.setApplicationVersion(__version__)
    app.setWindowIcon(QIcon.fromTheme("applications-education"))
    signal.signal(signal.SIGINT, signal.SIG_DFL)

    bridge = Bridge(base_url)
    bridge.reload()

    engine = QQmlApplicationEngine()
    _add_system_qml_paths(engine)
    engine.rootContext().setContextProperty("bridge", bridge)
    qml = Path(__file__).with_name("qml") / "Main.qml"
    engine.load(QUrl.fromLocalFile(str(qml)))
    if not engine.rootObjects():
        return 1
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
