"""Small Qt building blocks shared by the pages."""

from __future__ import annotations

from collections.abc import Callable, Iterable
from pathlib import Path
from typing import Any

from PySide6.QtCore import QStandardPaths, Qt, QTimer, QUrl
from PySide6.QtGui import QDesktopServices, QFont, QGuiApplication
from PySide6.QtWidgets import (
    QAbstractItemView,
    QDialog,
    QCheckBox,
    QComboBox,
    QDialogButtonBox,
    QFileDialog,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QSpinBox,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)


def plural(count: int, one: str, few: str, many: str) -> str:
    if count == 1:
        return one
    rest = count % 10
    tens = count % 100
    if 2 <= rest <= 4 and not 12 <= tens <= 14:
        return few
    return many


class Card(QFrame):
    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.setObjectName("card")
        self.body = QVBoxLayout(self)
        self.body.setContentsMargins(16, 14, 16, 14)
        self.body.setSpacing(8)


class Page(QWidget):
    def __init__(self, title: str, subtitle: str = "", parent: QWidget | None = None):
        super().__init__(parent)
        self.root = QVBoxLayout(self)
        self.root.setContentsMargins(24, 20, 24, 20)
        self.root.setSpacing(14)

        header = QHBoxLayout()
        header.setSpacing(10)
        titles = QVBoxLayout()
        titles.setSpacing(2)
        self.title = QLabel(title)
        self.title.setObjectName("pageTitle")
        self.subtitle = QLabel(subtitle)
        self.subtitle.setObjectName("pageSubtitle")
        titles.addWidget(self.title)
        titles.addWidget(self.subtitle)
        header.addLayout(titles, 1)
        self.actions = QHBoxLayout()
        self.actions.setSpacing(8)
        header.addLayout(self.actions)
        self.root.addLayout(header)

        self.body = QVBoxLayout()
        self.body.setSpacing(10)
        self.root.addLayout(self.body, 1)

    def add_action(self, label: str, callback: Callable[[], None], primary: bool = False) -> QPushButton:
        button = QPushButton(label)
        if primary:
            button.setProperty("primary", True)
        button.clicked.connect(callback)
        self.actions.addWidget(button)
        return button

    def refresh(self) -> None:
        pass


def table(headers: list[str], stretch: int | None = None) -> QTableWidget:
    widget = QTableWidget(0, len(headers))
    widget.setHorizontalHeaderLabels(headers)
    widget.verticalHeader().setVisible(False)
    widget.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
    widget.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
    widget.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
    widget.setAlternatingRowColors(True)
    widget.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
    widget.setSortingEnabled(True)
    widget.horizontalHeader().setStretchLastSection(True)
    if stretch is not None:
        widget.horizontalHeader().setSectionResizeMode(stretch, QHeaderView.ResizeMode.Stretch)
    return widget


def configure_table(widget: QTableWidget, stretch: int) -> None:
    """Keep one column flexible and let the other columns size to content."""

    header = widget.horizontalHeader()
    for column in range(widget.columnCount()):
        header.setSectionResizeMode(column, QHeaderView.ResizeMode.Interactive)
    header.setSectionResizeMode(stretch, QHeaderView.ResizeMode.Stretch)
    header.setStretchLastSection(False)


def table_with_stretch(headers: list[str], stretch: int) -> QTableWidget:
    widget = table(headers)
    configure_table(widget, stretch)
    return widget


def fill_table(
    widget: QTableWidget,
    rows: Iterable[dict],
    cells: Callable[[dict], list[Any]],
    *,
    ids: list[Any] | None = None,
) -> None:
    rows = list(rows)
    widget.setSortingEnabled(False)
    widget.setRowCount(len(rows))
    for row_index, row in enumerate(rows):
        for column, value in enumerate(cells(row)):
            item = QTableWidgetItem("" if value is None else str(value))
            item.setData(Qt.ItemDataRole.UserRole, row.get("id"))
            widget.setItem(row_index, column, item)
    if ids is not None:
        ids.clear()
        ids.extend(row.get("id") for row in rows)
    widget.resizeColumnsToContents()
    widget.horizontalHeader().setSortIndicator(-1, Qt.SortOrder.AscendingOrder)
    widget.setSortingEnabled(True)


def selected_id(widget: QTableWidget) -> Any | None:
    row = widget.currentRow()
    if row < 0:
        return None
    item = widget.item(row, 0)
    return item.data(Qt.ItemDataRole.UserRole) if item else None


def error(parent: QWidget, message: str, title: str = "Nie udało się") -> None:
    QMessageBox.critical(parent, title, message)


def info(parent: QWidget, message: str, title: str = "Gotowe") -> None:
    QMessageBox.information(parent, title, message)


class FormDialog(QDialog):
    def __init__(self, parent: QWidget, title: str, width: int = 620):
        super().__init__(parent)
        self.setWindowTitle(title)
        available = QGuiApplication.primaryScreen().availableGeometry()
        width = min(width, max(420, available.width() - 120))
        self.setMinimumWidth(width)
        self.setMaximumHeight(max(360, min(860, available.height() - 120)))
        self.root = QVBoxLayout(self)
        self.root.setContentsMargins(18, 16, 18, 16)
        self.root.setSpacing(12)
        self.form = QFormLayout()
        self.form.setSpacing(9)
        self.form.setLabelAlignment(Qt.AlignmentFlag.AlignLeft)
        self.extra = QVBoxLayout()
        self.extra.setSpacing(8)
        main_content = QWidget()
        main = QVBoxLayout(main_content)
        main.setContentsMargins(0, 0, 0, 0)
        main.setSpacing(8)
        main.addLayout(self.form)
        main.addLayout(self.extra)
        main.addStretch(1)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setWidget(main_content)
        columns = QHBoxLayout()
        columns.setContentsMargins(0, 0, 0, 0)
        columns.setSpacing(14)
        columns.addWidget(scroll, 1)
        self.side = QVBoxLayout()
        self.side.setContentsMargins(0, 0, 0, 0)
        self.side.setSpacing(8)
        columns.addLayout(self.side, 0)
        self.root.addLayout(columns, 1)
        self._main_content = main_content
        self._dialog_width = width
        self._available = available
        self.buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel
        )
        self.buttons.button(QDialogButtonBox.StandardButton.Save).setText("Zapisz")
        self.buttons.button(QDialogButtonBox.StandardButton.Cancel).setText("Anuluj")
        self.buttons.accepted.connect(self.accept)
        self.buttons.rejected.connect(self.reject)
        self.root.addWidget(self.buttons)
        self._snapshot: tuple | None = None
        QTimer.singleShot(0, self._fit)

    def _fit(self) -> None:
        hint = self._main_content.sizeHint().height() + 130
        side = self.side.itemAt(0).widget() if self.side.count() else None
        if side is not None:
            hint = max(hint, side.sizeHint().height() + 90)
        height = min(hint, 860, self._available.height() - 120)
        self.resize(self._dialog_width, max(360, height))

    def _state(self) -> tuple:
        values = []
        for widget in self.findChildren(QWidget):
            if isinstance(widget, QLineEdit):
                values.append(("line", widget.text()))
            elif isinstance(widget, QPlainTextEdit):
                values.append(("text", widget.toPlainText()))
            elif isinstance(widget, QCheckBox):
                values.append(("check", widget.isChecked()))
            elif isinstance(widget, QSpinBox):
                values.append(("spin", widget.value()))
            elif isinstance(widget, QComboBox):
                values.append(("combo", widget.currentData()))
        return tuple(values)

    def track_changes(self) -> None:
        self._snapshot = self._state()

    def reject(self) -> None:
        if self._snapshot is not None and self._state() != self._snapshot:
            if not confirm(self, "Odrzucić zmiany?", "Wprowadzone zmiany nie zostaną zapisane."):
                return
        super().reject()

    def add_row(self, label: str, widget: QWidget) -> None:
        self.form.addRow(label, widget)

    def add(self, widget: QWidget) -> None:
        self.extra.addWidget(widget)

    def add_side(self, widget: QWidget, width: int = 420) -> None:
        widget.setMinimumWidth(width)
        self.side.addWidget(widget, 1)

    def title_label(self, text: str) -> QLabel:
        label = QLabel(text)
        font = QFont(label.font())
        font.setBold(True)
        label.setFont(font)
        return label


def confirm(parent: QWidget, title: str, message: str) -> bool:
    return (
        QMessageBox.question(parent, title, message)
        == QMessageBox.StandardButton.Yes
    )


def save_bytes(
    parent: QWidget,
    caption: str,
    default_name: str,
    file_filter: str,
    data: bytes,
) -> str | None:
    documents = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.DocumentsLocation)
    path, _ = QFileDialog.getSaveFileName(
        parent,
        caption,
        str((Path(documents) if documents else Path.home()) / default_name),
        file_filter,
    )
    if not path:
        return None
    try:
        Path(path).write_bytes(data)
    except OSError as exc:
        error(parent, f"Nie można zapisać pliku: {exc}")
        return None
    return path


def save_text(parent: QWidget, caption: str, default_name: str, file_filter: str, text: str) -> str | None:
    return save_bytes(parent, caption, default_name, file_filter, text.encode("utf-8-sig"))


def open_local(parent: QWidget, path: str | Path) -> None:
    if not Path(path).exists():
        error(parent, "Plik nie istnieje.")
        return
    if not QDesktopServices.openUrl(QUrl.fromLocalFile(str(path))):
        error(parent, "Nie można otworzyć pliku w aplikacji systemowej.")
