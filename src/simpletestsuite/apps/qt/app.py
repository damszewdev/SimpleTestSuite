"""Qt/PySide6 desktop application."""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

from PySide6.QtCore import QLibraryInfo, QLocale, QPointF, QSettings, QStandardPaths, Qt, QTimer, QTranslator
from PySide6.QtGui import QColor, QGuiApplication, QPainter, QPen, QPixmap
from PySide6.QtWidgets import (
    QApplication,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMessageBox,
    QStackedWidget,
    QStatusBar,
    QVBoxLayout,
    QWidget,
)

from ... import __version__
from ...core.config import Settings
from ...backend import Api, Backend, BackendError
from .pages_core import DashboardPage, ExamsPage, QuestionsPage, StudentsPage
from .pages_sessions import SessionsPage, SettingsPage, SyncPage, TemplatesPage
from .workers import Tasks
from .widgets import error

def _arrow_icon(direction: str) -> str:
    """Visible spin-box / combo arrow generated for both themes."""

    base = Path(QStandardPaths.writableLocation(QStandardPaths.StandardLocation.CacheLocation))
    directory = base.parent / "simpletestsuite-icons"
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / f"sts-arrow-{direction}.png"
    if not path.exists():
        pixmap = QPixmap(12, 12)
        pixmap.fill(QColor(0, 0, 0, 0))
        painter = QPainter(pixmap)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor("#8a96a3"))
        if direction == "up":
            points = [QPointF(2.0, 8.2), QPointF(6.0, 3.4), QPointF(10.0, 8.2)]
        else:
            points = [QPointF(2.0, 3.8), QPointF(6.0, 8.6), QPointF(10.0, 3.8)]
        painter.drawPolygon(points)
        painter.end()
        pixmap.save(str(path), "PNG")
    return path.as_posix()


def _check_icon() -> str:
    """A visible check mark for QSS-styled checkboxes, generated at run time."""

    base = Path(QStandardPaths.writableLocation(QStandardPaths.StandardLocation.CacheLocation))
    directory = base.parent / "simpletestsuite-icons"
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / "sts-check.png"
    if not path.exists():
        pixmap = QPixmap(16, 16)
        pixmap.fill(QColor(0, 0, 0, 0))
        painter = QPainter(pixmap)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(QPen(QColor("#ffffff"), 2.2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        painter.drawPolyline([QPointF(3.2, 8.2), QPointF(6.6, 11.6), QPointF(12.8, 4.6)])
        painter.end()
        pixmap.save(str(path), "PNG")
    return path.as_posix()


LIGHT = """
* { font-family: "Noto Sans", "DejaVu Sans", sans-serif; font-size: 13px; }
QMainWindow, QWidget { background: #f4f5f7; color: #1b2430; }
#sidebar { background: #ffffff; border-right: 1px solid #e1e5ea; }
#brand { font-size: 18px; font-weight: 700; padding: 16px 14px 10px 16px; }
#nav { background: transparent; border: none; outline: 0; }
#nav::item { padding: 9px 12px; border-radius: 7px; margin: 1px 8px; color: #5c6875; }
#nav::item:selected { background: #e7f0f8; color: #17496f; font-weight: 600; }
#nav::item:hover { background: #f0f3f6; }
#pageTitle { font-size: 24px; font-weight: 700; }
#pageSubtitle, #muted { color: #68737f; }
QLabel { background: transparent; }
#cardTitle { font-size: 15px; font-weight: 600; }
#stat { font-size: 28px; font-weight: 700; }
#statSmall { font-size: 22px; font-weight: 700; }
#card, #preview { background: #ffffff; border: 1px solid #e1e5ea; border-radius: 10px; }
#preview { color: #68737f; }
QPushButton { background: #ffffff; border: 1px solid #d7dde4; border-radius: 7px; padding: 7px 12px; }
QPushButton:hover { background: #f2f5f8; }
QPushButton[primary="true"] { background: #1f5f8b; border-color: #1f5f8b; color: white; font-weight: 600; }
QPushButton[primary="true"]:hover { background: #184d72; }
QPushButton[danger="true"] { color: #b42318; border-color: #e3b4b0; }
QPushButton[danger="true"]:hover { background: #fdf2f1; }
QLineEdit, QPlainTextEdit, QSpinBox, QDoubleSpinBox, QDateEdit, QComboBox {
  background: #ffffff; border: 1px solid #d7dde4; border-radius: 7px; padding: 6px;
  selection-background-color: #cfe4f4;
}
QLineEdit:disabled, QPlainTextEdit:disabled, QSpinBox:disabled, QDoubleSpinBox:disabled,
QDateEdit:disabled, QComboBox:disabled {
  color: #9aa7b4; background: #edf0f3; border-color: #d7dde4;
}
QComboBox::drop-down { border-left: 1px solid #d7dde4; width: 24px; }
QComboBox::down-arrow { image: url({{DOWN}}); width: 10px; height: 10px; }
QSpinBox::up-button, QDoubleSpinBox::up-button, QDateEdit::up-button {
  subcontrol-origin: border; subcontrol-position: top right; width: 22px;
  border-left: 1px solid #d7dde4; border-top-right-radius: 7px; background: #f7f9fb;
}
QSpinBox::down-button, QDoubleSpinBox::down-button, QDateEdit::down-button {
  subcontrol-origin: border; subcontrol-position: bottom right; width: 22px;
  border-left: 1px solid #d7dde4; border-bottom-right-radius: 7px; background: #f7f9fb;
}
QSpinBox::up-arrow, QDoubleSpinBox::up-arrow, QDateEdit::up-arrow {
  image: url({{UP}}); width: 10px; height: 10px;
}
QSpinBox::down-arrow, QDoubleSpinBox::down-arrow, QDateEdit::down-arrow {
  image: url({{DOWN}}); width: 10px; height: 10px;
}
QDateEdit::drop-down { border-left: 1px solid #d7dde4; width: 24px; }
QScrollBar:vertical { background: transparent; width: 12px; margin: 2px 2px 2px 1px; }
QScrollBar::handle:vertical { background: #b7c2cd; min-height: 28px; border-radius: 5px; }
QScrollBar::handle:vertical:hover { background: #8fa0b0; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0px; }
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background: transparent; }
QScrollBar:horizontal { background: transparent; height: 12px; margin: 1px 2px 2px 2px; }
QScrollBar::handle:horizontal { background: #b7c2cd; min-width: 28px; border-radius: 5px; }
QScrollBar::handle:horizontal:hover { background: #8fa0b0; }
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal { width: 0px; }
QScrollBar::add-page:horizontal, QScrollBar::sub-page:horizontal { background: transparent; }
QSlider::groove:horizontal { height: 5px; background: #d7dde4; border-radius: 3px; }
QSlider::sub-page:horizontal { background: #1f5f8b; border-radius: 3px; }
QSlider::handle:horizontal {
  width: 16px; height: 16px; margin: -6px 0; border-radius: 8px;
  background: #1f5f8b; border: 2px solid #ffffff;
}
QTableWidget { background: #ffffff; alternate-background-color: #f8fafb; border: 1px solid #e1e5ea; border-radius: 8px; gridline-color: #edf0f3; }
QHeaderView::section { background: #f7f9fb; border: none; border-bottom: 1px solid #e1e5ea; padding: 7px; color: #68737f; font-weight: 600; }
QTableWidget::item:selected { background: #dcebf7; color: #12212e; }
QStatusBar { color: #68737f; }
QCheckBox { spacing: 7px; }
QCheckBox::indicator, QRadioButton::indicator {
  width: 17px; height: 17px; border: 1px solid #9aa8b6; border-radius: 4px; background: #ffffff;
}
QCheckBox::indicator:hover, QRadioButton::indicator:hover { border-color: #1f5f8b; }
QCheckBox::indicator:checked, QRadioButton::indicator:checked {
  background: #1f5f8b; border-color: #1f5f8b; image: url({{CHECK}});
}
QCheckBox::indicator:disabled, QRadioButton::indicator:disabled { background: #edf0f3; border-color: #c9d1d9; }
QRadioButton::indicator { border-radius: 9px; }
QPushButton:disabled { color: #9aa7b4; background: #edf0f3; border-color: #d7dde4; }
QPushButton[primary="true"]:disabled { background: #a9c3d6; border-color: #a9c3d6; color: #eef4f9; }
QDialog { background: #f4f5f7; color: #1b2430; }
"""

DARK = """
* { font-family: "Noto Sans", "DejaVu Sans", sans-serif; font-size: 13px; }
QMainWindow, QWidget { background: #0d1117; color: #e6edf3; }
#sidebar { background: #161b22; border-right: 1px solid #2a3038; }
#brand { font-size: 18px; font-weight: 700; padding: 16px 14px 10px 16px; color: #e6edf3; }
#nav { background: transparent; border: none; outline: 0; }
#nav::item { padding: 9px 12px; border-radius: 7px; margin: 1px 8px; color: #9aa7b4; }
#nav::item:selected { background: #1b2b3a; color: #8dc3ec; font-weight: 600; }
#nav::item:hover { background: #1c232c; }
#pageTitle { font-size: 24px; font-weight: 700; color: #e6edf3; }
#pageSubtitle, #muted { color: #9aa7b4; }
QLabel { background: transparent; }
#cardTitle { font-size: 15px; font-weight: 600; color: #e6edf3; }
#stat { font-size: 28px; font-weight: 700; color: #e6edf3; }
#statSmall { font-size: 22px; font-weight: 700; color: #e6edf3; }
#card, #preview { background: #161b22; border: 1px solid #2a3038; border-radius: 10px; }
#preview { color: #9aa7b4; }
QPushButton { background: #161b22; border: 1px solid #303841; border-radius: 7px; padding: 7px 12px; color: #e6edf3; }
QPushButton:hover { background: #1c232c; }
QPushButton[primary="true"] { background: #6ea8d8; border-color: #6ea8d8; color: #08121b; font-weight: 600; }
QPushButton[primary="true"]:hover { background: #8abce3; }
QPushButton[danger="true"] { color: #f08a82; border-color: #5b3434; }
QPushButton[danger="true"]:hover { background: #2a1b1b; }
QLineEdit, QPlainTextEdit, QSpinBox, QDoubleSpinBox, QDateEdit, QComboBox {
  background: #0f151c; border: 1px solid #303841; border-radius: 7px; padding: 6px; color: #e6edf3;
  selection-background-color: #284a66;
}
QLineEdit:disabled, QPlainTextEdit:disabled, QSpinBox:disabled, QDoubleSpinBox:disabled,
QDateEdit:disabled, QComboBox:disabled {
  color: #6b7683; background: #121820; border-color: #262d35;
}
QComboBox QAbstractItemView { background: #161b22; color: #e6edf3; selection-background-color: #1b2b3a; }
QComboBox::drop-down { border-left: 1px solid #303841; width: 24px; }
QComboBox::down-arrow { image: url({{DOWN}}); width: 10px; height: 10px; }
QSpinBox::up-button, QDoubleSpinBox::up-button, QDateEdit::up-button {
  subcontrol-origin: border; subcontrol-position: top right; width: 22px;
  border-left: 1px solid #303841; border-top-right-radius: 7px; background: #18212b;
}
QSpinBox::down-button, QDoubleSpinBox::down-button, QDateEdit::down-button {
  subcontrol-origin: border; subcontrol-position: bottom right; width: 22px;
  border-left: 1px solid #303841; border-bottom-right-radius: 7px; background: #18212b;
}
QSpinBox::up-arrow, QDoubleSpinBox::up-arrow, QDateEdit::up-arrow {
  image: url({{UP}}); width: 10px; height: 10px;
}
QSpinBox::down-arrow, QDoubleSpinBox::down-arrow, QDateEdit::down-arrow {
  image: url({{DOWN}}); width: 10px; height: 10px;
}
QDateEdit::drop-down { border-left: 1px solid #303841; width: 24px; }
QScrollBar:vertical { background: transparent; width: 12px; margin: 2px 2px 2px 1px; }
QScrollBar::handle:vertical { background: #3c4855; min-height: 28px; border-radius: 5px; }
QScrollBar::handle:vertical:hover { background: #5c6e80; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0px; }
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background: transparent; }
QScrollBar:horizontal { background: transparent; height: 12px; margin: 1px 2px 2px 2px; }
QScrollBar::handle:horizontal { background: #3c4855; min-width: 28px; border-radius: 5px; }
QScrollBar::handle:horizontal:hover { background: #5c6e80; }
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal { width: 0px; }
QScrollBar::add-page:horizontal, QScrollBar::sub-page:horizontal { background: transparent; }
QSlider::groove:horizontal { height: 5px; background: #303841; border-radius: 3px; }
QSlider::sub-page:horizontal { background: #6ea8d8; border-radius: 3px; }
QSlider::handle:horizontal {
  width: 16px; height: 16px; margin: -6px 0; border-radius: 8px;
  background: #6ea8d8; border: 2px solid #0d1117;
}
QTableWidget { background: #161b22; alternate-background-color: #121820; border: 1px solid #2a3038; border-radius: 8px; gridline-color: #232a32; color: #e6edf3; }
QHeaderView::section { background: #1b222b; border: none; border-bottom: 1px solid #2a3038; padding: 7px; color: #9aa7b4; font-weight: 600; }
QTableWidget::item:selected { background: #22384b; color: #e6edf3; }
QStatusBar { color: #9aa7b4; }
QCheckBox { spacing: 7px; color: #e6edf3; }
QCheckBox::indicator, QRadioButton::indicator {
  width: 17px; height: 17px; border: 1px solid #5b6875; border-radius: 4px; background: #0f151c;
}
QCheckBox::indicator:hover, QRadioButton::indicator:hover { border-color: #8abce3; }
QCheckBox::indicator:checked, QRadioButton::indicator:checked {
  background: #6ea8d8; border-color: #6ea8d8; image: url({{CHECK}});
}
QCheckBox::indicator:disabled, QRadioButton::indicator:disabled { background: #1b222b; border-color: #303841; }
QRadioButton::indicator { border-radius: 9px; }
QPushButton:disabled { color: #65717d; background: #141a21; border-color: #2a3038; }
QPushButton[primary="true"]:disabled { background: #284a66; border-color: #284a66; color: #9aa7b4; }
QDialog { background: #0d1117; color: #e6edf3; }
QMessageBox { background: #0d1117; color: #e6edf3; }
"""


class MainWindow(QMainWindow):
    def __init__(self, api: Api, settings: Settings, tasks: Tasks):
        super().__init__()
        self.api = api
        self.settings = settings
        self.tasks = tasks
        self.store = QSettings("SimpleTestSuite", "SimpleTestSuite")
        self.dark = self.store.value("dark", False, type=bool)
        self.bootstrap: dict = {}
        self.app_settings: dict = {}
        self.questions: list[dict] = []
        self.students: list[dict] = []
        self.exams: list[dict] = []
        self.sessions: list[dict] = []
        self.templates: list[dict] = []
        self._busy = 0

        self.setWindowTitle(f"SimpleTestSuite {__version__}")
        available = QGuiApplication.primaryScreen().availableGeometry()
        self.resize(
            min(1280, max(760, available.width() - 80)),
            min(900, max(560, available.height() - 80)),
        )

        root = QWidget()
        layout = QHBoxLayout(root)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        sidebar = QWidget()
        sidebar.setObjectName("sidebar")
        sidebar.setFixedWidth(220)
        side = QVBoxLayout(sidebar)
        side.setContentsMargins(0, 0, 0, 12)
        side.setSpacing(0)
        title = QWidget()
        title_layout = QVBoxLayout(title)
        title_layout.setContentsMargins(0, 0, 0, 0)
        brand_item = QLabel("SimpleTestSuite")
        brand_item.setObjectName("brand")
        title_layout.addWidget(brand_item)
        side.addWidget(title)
        self.nav = QListWidget()
        self.nav.setObjectName("nav")
        self.nav.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        side.addWidget(self.nav, 1)
        layout.addWidget(sidebar)

        self.stack = QStackedWidget()
        layout.addWidget(self.stack, 1)
        self.setCentralWidget(root)
        self.setStatusBar(QStatusBar())
        self.statusBar().showMessage("Gotowe.")

        self.pages: dict[str, Any] = {
            "dashboard": DashboardPage(self),
            "questions": QuestionsPage(self),
            "students": StudentsPage(self),
            "exams": ExamsPage(self),
            "sessions": SessionsPage(self),
            "templates": TemplatesPage(self),
            "sync": SyncPage(self),
            "settings": SettingsPage(self),
        }
        labels = [
            ("dashboard", "Pulpit"),
            ("questions", "Pytania"),
            ("students", "Uczniowie"),
            ("exams", "Zbiór pytań"),
            ("sessions", "Sprawdziany"),
            ("templates", "Szablony"),
            ("sync", "Synchronizacja"),
            ("settings", "Ustawienia"),
        ]
        for key, label in labels:
            self.stack.addWidget(self.pages[key])
            item = QListWidgetItem(label)
            item.setData(Qt.ItemDataRole.UserRole, key)
            self.nav.addItem(item)
        self.nav.currentRowChanged.connect(self.switch_page)
        self.nav.setCurrentRow(0)
        self.apply_theme()
        QTimer.singleShot(0, self.reload_all)

    # -- infrastructure -------------------------------------------------
    def run(self, work, done=None, failed=None, busy: str | None = None) -> None:
        if busy:
            self.statusBar().showMessage(busy)
            self._busy += 1
            self.setCursor(Qt.CursorShape.BusyCursor)

        def finish() -> None:
            if busy:
                self._busy = max(0, self._busy - 1)
                if self._busy == 0:
                    self.unsetCursor()
                    self.statusBar().showMessage("Gotowe.", 3000)

        def success(result: Any) -> None:
            finish()
            if done is not None:
                done(result)

        def failure(message: str) -> None:
            finish()
            if failed is not None:
                failed(message)
            else:
                error(self, message)

        self.tasks.run(work, success, failure)

    def notify(self, message: str) -> None:
        self.statusBar().showMessage(message, 5000)

    def reload_all(self) -> None:
        def work() -> dict:
            return {
                "bootstrap": self.api.bootstrap(),
                "questions": self.api.questions(),
                "students": self.api.students(),
                "exams": self.api.exams(),
                "sessions": self.api.sessions(),
                "templates": self.api.templates(),
                "app_settings": self.api.get("/api/v1/app-settings"),
            }

        def done(data: dict) -> None:
            self.bootstrap = data["bootstrap"]
            self.questions = data["questions"]
            self.students = data["students"]
            self.exams = data["exams"]
            self.sessions = data["sessions"]
            self.templates = data["templates"]
            self.app_settings = data["app_settings"]
            self.pages["questions"].sync_filters()
            self.pages["students"].sync_filters()
            for page in self.pages.values():
                page.refresh()

        self.run(work, done, busy="Wczytuję dane…")

    def switch_page(self, row: int) -> None:
        if row < 0:
            return
        key = self.nav.item(row).data(Qt.ItemDataRole.UserRole)
        page = self.pages[key]
        self.stack.setCurrentWidget(page)
        if key == "sync":
            page.refresh()

    def open_session_from_table(self, table) -> None:
        from .widgets import selected_id

        session_id = selected_id(table)
        if session_id is not None:
            self.nav.setCurrentRow(4)
            self.pages["sessions"].open_session(session_id)

    def apply_theme(self) -> None:
        app = QApplication.instance()
        if app is not None:
            check = _check_icon()
            up = _arrow_icon("up")
            down = _arrow_icon("down")
            style = (DARK if self.dark else LIGHT).replace("{{CHECK}}", check)
            app.setStyleSheet(style.replace("{{UP}}", up).replace("{{DOWN}}", down))
        settings = self.pages.get("settings") if hasattr(self, "pages") else None
        if settings is not None:
            settings.dark.blockSignals(True)
            settings.dark.setChecked(self.dark)
            settings.dark.blockSignals(False)

    def set_dark(self, value: bool) -> None:
        self.dark = bool(value)
        self.store.setValue("dark", self.dark)
        self.apply_theme()


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv if argv is None else argv)
    data_dir = None
    for index, argument in enumerate(argv):
        if argument == "--data-dir" and index + 1 < len(argv):
            data_dir = Path(argv[index + 1]).expanduser()
    settings = Settings(data_dir=data_dir) if data_dir else Settings()
    import os

    if os.environ.get("DBUS_SESSION_BUS_ADDRESS") and os.environ.get("XDG_CURRENT_DESKTOP"):
        os.environ.setdefault("QT_QPA_PLATFORMTHEME", "xdgdesktopportal")
    app = QApplication(argv)
    translator = QTranslator(app)
    if translator.load(QLocale("pl_PL"), "qtbase", "_", QLibraryInfo.path(QLibraryInfo.LibraryPath.TranslationsPath)):
        app.installTranslator(translator)
    app.setApplicationName("SimpleTestSuite")
    app.setApplicationVersion(__version__)
    app.setStyle("Fusion")
    backend = Backend(settings)
    try:
        api = backend.start()
    except BackendError as exc:
        QMessageBox.critical(None, "SimpleTestSuite", str(exc))
        return 1
    tasks = Tasks()
    window = MainWindow(api, settings, tasks)
    window.show()
    try:
        return app.exec()
    finally:
        tasks.wait(3000)
        api.close()
        backend.stop()

if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
