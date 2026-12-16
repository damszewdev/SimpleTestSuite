"""Small Qt building blocks shared by the pages."""

from __future__ import annotations

from collections.abc import Callable, Iterable
from pathlib import Path
from typing import Any

from PySide6.QtCore import QPoint, QRect, QSize, QStandardPaths, Qt, QTimer, QUrl
from PySide6.QtGui import QDesktopServices, QFont, QGuiApplication, QPixmap
from PySide6.QtWidgets import (
    QAbstractItemView,
    QAbstractScrollArea,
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
    QLayout,
    QLayoutItem,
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


GROUP_LABELS = {
    "wykładowa": "wyk",
    "wykład": "wyk",
    "ćwiczeniowa": "ćw",
    "ćwiczenia": "ćw",
    "kliniczna": "ćwpk",
    "klinika": "ćwpk",
    "ćwiczeniowa praktyczna": "ćwpk",
    "praktyczna": "ćwpk",
}


def short_group(value: str) -> str:
    """Return the compact display form of a group hierarchy."""

    return " / ".join(
        GROUP_LABELS.get(part.strip().lower(), part.strip())
        for part in value.split(" / ")
        if part.strip()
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
    widget.setMinimumSize(1, 1)
    widget.setWordWrap(False)
    widget.setSizeAdjustPolicy(QAbstractScrollArea.SizeAdjustPolicy.AdjustIgnored)
    widget.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
    widget.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
    widget.horizontalHeader().setMinimumSectionSize(36)
    widget.setSortingEnabled(True)
    widget.horizontalHeader().setStretchLastSection(True)
    if stretch is not None:
        widget.horizontalHeader().setSectionResizeMode(stretch, QHeaderView.ResizeMode.Stretch)
    return widget


def configure_table(widget: QTableWidget, stretch: int) -> None:
    """Keep one column flexible and let the other columns size to content."""

    widget.setProperty("stretch_column", stretch)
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
    stretch = widget.property("stretch_column")
    for column in range(widget.columnCount()):
        if stretch is not None and column == int(stretch):
            continue
        widget.resizeColumnToContents(column)
        width = widget.horizontalHeader().sectionSize(column)
        if width > 320:
            widget.setColumnWidth(column, 320)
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


class FlowLayout(QLayout):
    """A compact layout that wraps buttons instead of forcing a huge min width."""

    def __init__(self, parent: QWidget | None = None, spacing: int = 6):
        super().__init__(parent)
        self._items: list[QLayoutItem] = []
        self.setSpacing(spacing)

    def addItem(self, item: QLayoutItem) -> None:  # noqa: N802
        self._items.append(item)

    def addWidget(self, widget: QWidget) -> None:  # noqa: N802
        super().addWidget(widget)

    def count(self) -> int:
        return len(self._items)

    def itemAt(self, index: int) -> QLayoutItem | None:  # noqa: N802
        return self._items[index] if 0 <= index < len(self._items) else None

    def takeAt(self, index: int) -> QLayoutItem | None:  # noqa: N802
        return self._items.pop(index) if 0 <= index < len(self._items) else None

    def expandingDirections(self) -> Qt.Orientation:  # noqa: N802
        return Qt.Orientation(0)

    def hasHeightForWidth(self) -> bool:  # noqa: N802
        return True

    def heightForWidth(self, width: int) -> int:  # noqa: N802
        return self._do_layout(QRect(0, 0, width, 0), test_only=True)

    def setGeometry(self, rect: QRect) -> None:  # noqa: N802
        super().setGeometry(rect)
        self._do_layout(rect, test_only=False)

    def sizeHint(self) -> QSize:  # noqa: N802
        return self.minimumSize()

    def minimumSize(self) -> QSize:  # noqa: N802
        size = QSize()
        for item in self._items:
            size = size.expandedTo(item.minimumSize())
        margins = self.contentsMargins()
        return size + QSize(margins.left() + margins.right(), margins.top() + margins.bottom())

    def _do_layout(self, rect: QRect, *, test_only: bool) -> int:
        margins = self.contentsMargins()
        area = rect.adjusted(margins.left(), margins.top(), -margins.right(), -margins.bottom())
        x = area.x()
        y = area.y()
        line_height = 0
        spacing = self.spacing()
        for item in self._items:
            hint = item.sizeHint()
            if x + hint.width() > area.right() and line_height > 0:
                x = area.x()
                y += line_height + spacing
                line_height = 0
            if not test_only:
                item.setGeometry(QRect(QPoint(x, y), hint))
            x += hint.width() + spacing
            line_height = max(line_height, hint.height())
        return y + line_height - rect.y() + margins.bottom()


class ZoomPreview(QWidget):
    """A scrollable PDF preview with fit-to-width and zoom controls."""

    def __init__(self, parent: QWidget | None = None, *, fit_width: bool = True):
        super().__init__(parent)
        self._pixmap = QPixmap()
        self._fit = True
        self._fit_width = fit_width
        self._zoom = 1.0
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(5)
        controls = QHBoxLayout()
        controls.setSpacing(5)
        self.zoom_label = QLabel("Dopasuj")
        self.zoom_label.setObjectName("muted")
        minus = QPushButton("−")
        minus.setFixedWidth(32)
        minus.clicked.connect(lambda: self.zoom_by(1 / 1.2))
        plus = QPushButton("+")
        plus.setFixedWidth(32)
        plus.clicked.connect(lambda: self.zoom_by(1.2))
        fit = QPushButton("Dopasuj")
        fit.clicked.connect(self.fit)
        actual = QPushButton("100%")
        actual.clicked.connect(lambda: self.set_zoom(1.0))
        controls.addWidget(minus)
        controls.addWidget(plus)
        controls.addWidget(fit)
        controls.addWidget(actual)
        controls.addWidget(self.zoom_label)
        controls.addStretch(1)
        layout.addLayout(controls)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(False)
        self.scroll.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.label = QLabel("Podgląd…")
        self.label.setObjectName("preview")
        self.label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.label.setMinimumSize(1, 1)
        self.scroll.setWidget(self.label)
        layout.addWidget(self.scroll, 1)
        self.setMinimumSize(260, 320)

    def set_image(self, data: bytes) -> None:
        pixmap = QPixmap()
        if pixmap.loadFromData(data):
            self._pixmap = pixmap
            self._fit = True
            self._render()
        else:
            self.set_message("Nie można wczytać podglądu.")

    def set_message(self, text: str) -> None:
        self._pixmap = QPixmap()
        self.label.clear()
        self.label.setText(text)
        self.label.resize(self.scroll.viewport().size())
        self.zoom_label.setText("—")

    def fit(self) -> None:
        self._fit = True
        self._render()

    def set_zoom(self, zoom: float) -> None:
        self._fit = False
        self._zoom = max(0.1, min(5.0, zoom))
        self._render()

    def zoom_by(self, factor: float) -> None:
        current = self._current_scale()
        self.set_zoom(current * factor)

    def _current_scale(self) -> float:
        if self._pixmap.isNull():
            return 1.0
        viewport = self.scroll.viewport().size()
        if self._fit:
            if self._fit_width:
                return max(0.05, viewport.width() / self._pixmap.width())
            return max(
                0.05,
                min(
                    viewport.width() / self._pixmap.width(),
                    viewport.height() / self._pixmap.height(),
                ),
            )
        return self._zoom

    def _render(self) -> None:
        if self._pixmap.isNull():
            return
        scale = self._current_scale()
        size = QSize(
            max(1, int(self._pixmap.width() * scale)),
            max(1, int(self._pixmap.height() * scale)),
        )
        self.label.setPixmap(
            self._pixmap.scaled(
                size,
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
        )
        self.label.resize(size)
        self.zoom_label.setText(f"{int(round(scale * 100))}%")

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        if self._fit:
            QTimer.singleShot(0, self._render)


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
        self._pinned: list[QWidget] = []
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
        for widget in self._pinned:
            hint += max(widget.minimumHeight(), widget.sizeHint().height()) + 10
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

    def add_pinned(self, widget: QWidget, stretch: int = 0) -> None:
        """Place a widget below the scrollable form and above the buttons."""

        self._pinned.append(widget)
        self.root.insertWidget(self.root.count() - 1, widget, stretch)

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
