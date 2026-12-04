"""Small Qt building blocks shared by the pages."""

from __future__ import annotations

from collections.abc import Callable, Iterable
from typing import Any

from PySide6.QtCore import Qt
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QAbstractItemView,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMessageBox,
    QPushButton,
    QSizePolicy,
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
    widget.horizontalHeader().setStretchLastSection(True)
    if stretch is not None:
        widget.horizontalHeader().setSectionResizeMode(stretch, QHeaderView.ResizeMode.Stretch)
    return widget


def fill_table(
    widget: QTableWidget,
    rows: Iterable[dict],
    cells: Callable[[dict], list[Any]],
    *,
    ids: list[Any] | None = None,
) -> None:
    rows = list(rows)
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
        self.setMinimumWidth(width)
        self.root = QVBoxLayout(self)
        self.root.setContentsMargins(18, 16, 18, 16)
        self.root.setSpacing(12)
        self.form = QFormLayout()
        self.form.setSpacing(9)
        self.form.setLabelAlignment(Qt.AlignmentFlag.AlignLeft)
        self.root.addLayout(self.form)
        self.extra = QVBoxLayout()
        self.extra.setSpacing(8)
        self.root.addLayout(self.extra)
        self.buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel
        )
        self.buttons.button(QDialogButtonBox.StandardButton.Save).setText("Zapisz")
        self.buttons.button(QDialogButtonBox.StandardButton.Cancel).setText("Anuluj")
        self.buttons.accepted.connect(self.accept)
        self.buttons.rejected.connect(self.reject)
        self.root.addWidget(self.buttons)

    def add_row(self, label: str, widget: QWidget) -> None:
        self.form.addRow(label, widget)

    def add(self, widget: QWidget) -> None:
        self.extra.addWidget(widget)

    def title_label(self, text: str) -> QLabel:
        label = QLabel(text)
        font = QFont(label.font())
        font.setBold(True)
        label.setFont(font)
        return label
