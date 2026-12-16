"""Sessions, templates, synchronization and settings pages."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from PySide6.QtCore import QDate, Qt, QTimer
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDateEdit,
    QDoubleSpinBox,
    QTableWidget,
    QFileDialog,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QRadioButton,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QButtonGroup,
    QStackedWidget,
    QTabWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from .widgets import (
    Card,
    FlowLayout,
    FormDialog,
    Page,
    ZoomPreview,
    error,
    fill_table,
    open_local,
    plural,
    save_bytes,
    selected_id,
    short_group,
    table_with_stretch,
)


class SessionDialog(FormDialog):
    def __init__(self, page: "SessionsPage"):
        super().__init__(page, "Nowy sprawdzian", 620)
        self.page = page
        self.exam = QComboBox()
        for exam in page.main.exams:
            self.exam.addItem(exam["title"], exam["id"])
        self.name = QLineEdit()
        self.name.setPlaceholderText("np. Sprawdzian · 1A")
        self.group = QComboBox()
        self.group.setEditable(True)
        self.group.addItem("Wszyscy aktywni", "")
        for value in (page.main.bootstrap or {}).get("groups", []):
            self.group.addItem(short_group(value), value)
        self.date = QDateEdit(QDate.currentDate())
        self.date.setCalendarPopup(True)
        self.anonymous = QSpinBox()
        self.anonymous.setRange(1, 500)
        self.anonymous.setValue(4)
        self.template = QComboBox()
        self.template.addItem("Szablon testu", None)
        for template in page.main.templates:
            self.template.addItem(template["name"], template["id"])
        self.mode_group = QRadioButton("Dla uczniów z grupy")
        self.mode_anonymous = QRadioButton("Arkusze anonimowe")
        self.mode_group.setChecked(True)
        self.mode = QButtonGroup(self)
        self.mode.addButton(self.mode_group)
        self.mode.addButton(self.mode_anonymous)
        self.mode_group.toggled.connect(self._mode_changed)
        self.anonymous.setEnabled(False)
        mode_row = QHBoxLayout()
        mode_row.addWidget(self.mode_group)
        mode_row.addWidget(self.mode_anonymous)
        mode_row.addStretch(1)
        mode_widget = QWidget()
        mode_widget.setLayout(mode_row)
        self.add_row("Rodzaj arkuszy", mode_widget)
        self.add_row("Test", self.exam)
        self.add_row("Nazwa sprawdzianu", self.name)
        self.add_row("Grupa", self.group)
        self.add_row("Data", self.date)
        self.add_row("Liczba anonimowych", self.anonymous)
        self.add_row("Szablon", self.template)
        hint = QLabel(
            "Dla uczniów z grupy arkusze dostają dane uczniów. Tryb anonimowy tworzy "
            "puste arkusze — uczeń wpisuje indeks i grupę, a skaner je odczyta."
        )
        hint.setWordWrap(True)
        hint.setObjectName("muted")
        self.add(hint)
        self.exam.currentIndexChanged.connect(self._exam_changed)
        self._exam_changed()
        self.track_changes()

    def _mode_changed(self) -> None:
        anonymous = self.mode_anonymous.isChecked()
        self.anonymous.setEnabled(anonymous)
        self.group.setEnabled(not anonymous)

    def _exam_changed(self) -> None:
        exam_id = self.exam.currentData()
        exam = next((item for item in self.page.main.exams if item.get("id") == exam_id), None)
        if exam and exam.get("template_id"):
            index = self.template.findData(exam["template_id"])
            if index >= 0:
                self.template.setCurrentIndex(index)

    def accept(self) -> None:
        if self.exam.currentData() is None:
            error(self, "Najpierw utwórz test.")
            return
        if not self.name.text().strip():
            error(self, "Nazwa sprawdzianu jest wymagana.")
            return
        group = self.group.currentData()
        if group is None:
            group = self.group.currentText().strip()
        group = str(group or "").strip()
        if group in {"Wszyscy aktywni", "Wszyscy aktywni "}:
            group = ""
        payload = {
            "exam_id": self.exam.currentData(),
            "name": self.name.text().strip(),
            "group_name": group,
            "date": self.date.date().toString("yyyy-MM-dd"),
            "anonymous_count": self.anonymous.value() if self.mode_anonymous.isChecked() else 0,
            "template_id": self.template.currentData(),
        }
        try:
            session = self.page.main.api.post("/api/v1/sessions", payload)
        except Exception as exc:  # noqa: BLE001
            error(self, str(exc))
            return
        super().accept()
        self.page.main.reload_all()
        self.page.open_session(session["id"])
        self.page.main.notify("Sprawdzian utworzony.")


class SessionsPage(QWidget):
    def __init__(self, main):
        super().__init__()
        self.main = main
        self.stack = QStackedWidget(self)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.stack)

        self.list_page = Page("Sprawdziany", "")
        self.list_page.add_action("Nowy sprawdzian", self.new_session, primary=True)
        self.table_widget = table_with_stretch(["Nazwa", "Test", "Data", "Grupa", "Status", "Zeskanowane"], 0)
        self.table_widget.cellDoubleClicked.connect(lambda *_: self.open_selected())
        self.list_page.body.addWidget(self.table_widget, 1)
        actions = QHBoxLayout()
        open_button = QPushButton("Otwórz")
        open_button.clicked.connect(self.open_selected)
        remove = QPushButton("Usuń")
        remove.setProperty("danger", True)
        remove.clicked.connect(self.delete_selected)
        actions.addStretch(1)
        actions.addWidget(open_button)
        actions.addWidget(remove)
        self.list_page.body.addLayout(actions)
        self.stack.addWidget(self.list_page)

        self.detail_page = Page("Sprawdzian", "")
        self.detail_page.add_action("Wróć", self.show_list)
        detail_actions = FlowLayout(spacing=6)
        for label, callback, primary in (
            ("Zbuduj PDF", lambda: self.action("build"), True),
            ("Pytania PDF", self.save_questions_pdf, False),
            ("Karty odpowiedzi PDF", self.save_answers_pdf, False),
            ("Otwórz pytania", self.open_questions_pdf, False),
            ("Otwórz odpowiedzi", self.open_answers_pdf, False),
            ("Zapisz CSV", self.save_csv, False),
            ("Otwórz CSV", lambda: self.save_csv(open_after=True), False),
            ("Klucz telefonu", self.save_mobile_key, False),
            ("Skanuj", self.scan, False),
            ("Sprawdź", lambda: self.action("grade"), False),
            ("Popraw arkusz", self.review_copy, False),
            ("Poprawka", self.retake_failed, False),
        ):
            button = QPushButton(label)
            if primary:
                button.setProperty("primary", True)
            button.clicked.connect(callback)
            detail_actions.addWidget(button)
        self.detail_page.body.addLayout(detail_actions)
        self.stats = QHBoxLayout()
        self.stats.setSpacing(12)
        self.stat_labels: dict[str, QLabel] = {}
        for key, label in (("copies", "Arkusze"), ("scanned", "Zeskanowane"), ("graded", "Ocenione")):
            card = Card()
            caption = QLabel(label)
            caption.setObjectName("muted")
            value = QLabel("—")
            value.setObjectName("statSmall")
            card.body.addWidget(caption)
            card.body.addWidget(value)
            self.stats.addWidget(card, 1)
            self.stat_labels[key] = value
        self.detail_page.body.addLayout(self.stats)
        self.copies = table_with_stretch(["Uczeń", "Kod", "Status", "Wynik", "Ocena"], 0)
        self.copies.cellDoubleClicked.connect(lambda *_: self.review_copy())
        self.detail_page.body.addWidget(self.copies, 1)
        self.stack.addWidget(self.detail_page)

        self.session_id: int | None = None
        self.detail: dict | None = None

    def refresh(self) -> None:
        sessions = self.main.sessions
        self.list_page.subtitle.setText(
            f"{len(sessions)} {plural(len(sessions), 'sprawdzian', 'sprawdziany', 'sprawdzianów')}"
        )
        fill_table(
            self.table_widget,
            sessions,
            lambda item: [
                item.get("name"),
                item.get("exam") or "—",
                item.get("date"),
                short_group(item.get("group") or "") or "wszyscy",
                {
                    "draft": "szkic",
                    "ready": "gotowy",
                    "graded": "oceniony",
                }.get(item.get("status"), item.get("status")),
                f"{item.get('scanned', 0)}/{item.get('copies', 0)}",
            ],
        )
        if self.table_widget.rowCount() and self.table_widget.currentRow() < 0:
            self.table_widget.selectRow(0)
        if self.session_id is not None and self.detail is not None:
            self.copies.setRowCount(len(self.detail.get("copies", [])))
            for row, copy in enumerate(self.detail.get("copies", [])):
                student_item = QTableWidgetItem(copy.get("student") or "Anonim")
                student_item.setData(Qt.ItemDataRole.UserRole, copy.get("id"))
                self.copies.setItem(row, 0, student_item)
                self.copies.setItem(row, 1, QTableWidgetItem(copy.get("code") or ""))
                self.copies.setItem(row, 2, QTableWidgetItem({
                    "ready": "gotowy",
                    "pending": "oczekuje",
                    "scanned": "zeskanowany",
                    "graded": "oceniony",
                    "manual": "ręcznie",
                }.get(copy.get("status"), copy.get("status") or "")))
                score = copy.get("score")
                max_score = copy.get("max_score")
                self.copies.setItem(
                    row,
                    3,
                    QTableWidgetItem("—" if score is None else f"{score} / {max_score}"),
                )
                grade = "—"
                if score is not None and max_score:
                    percent = float(score) / float(max_score) * 100
                    bands = (self.main.app_settings or {}).get("grade_scale", [])
                    for index, band in enumerate(bands):
                        minimum = float(band.get("min", 0))
                        maximum = float(band.get("max", 100))
                        if minimum <= percent < maximum or (
                            index == len(bands) - 1 and percent >= minimum
                        ):
                            grade = str(band.get("grade", "—"))
                            break
                self.copies.setItem(row, 4, QTableWidgetItem(grade))
                if self.copies.rowCount() and self.copies.currentRow() < 0:
                    self.copies.selectRow(0)
            self.copies.resizeColumnsToContents()

    def new_session(self) -> None:
        if not self.main.exams:
            error(self, "Najpierw utwórz test.")
            return
        SessionDialog(self).exec()

    def selected(self) -> dict | None:
        session_id = selected_id(self.table_widget)
        return next((s for s in self.main.sessions if s.get("id") == session_id), None)

    def open_selected(self) -> None:
        source = self.selected()
        if source is not None:
            self.open_session(source["id"])

    def open_session(self, session_id: int) -> None:
        self.session_id = session_id
        try:
            detail = self.main.api.get(f"/api/v1/sessions/{session_id}")
        except Exception as exc:  # noqa: BLE001
            error(self, str(exc))
            return
        self.detail = detail
        self.detail_page.title.setText(detail.get("name") or "Sprawdzian")
        subtitle = (
            f"{detail.get('exam') or ''} · {detail.get('date')} · "
            f"{short_group(detail.get('group') or '') or 'wszyscy'}"
        )
        if detail.get("instructor"):
            subtitle = f"{detail['instructor']} · {subtitle}"
        self.detail_page.subtitle.setText(subtitle)
        self.stat_labels["copies"].setText(str(len(detail.get("copies", []))))
        self.stat_labels["scanned"].setText(str(detail.get("scanned", 0)))
        self.stat_labels["graded"].setText(str(detail.get("graded", 0)))
        self.stack.setCurrentWidget(self.detail_page)
        self.refresh()

    def show_list(self) -> None:
        self.stack.setCurrentWidget(self.list_page)
        self.main.reload_all()

    def delete_selected(self) -> None:
        source = self.selected()
        if source is None:
            return
        if QMessageBox.question(self, "Usunąć sprawdzian?", source.get("name", "")) != QMessageBox.StandardButton.Yes:
            return
        try:
            self.main.api.delete(f"/api/v1/sessions/{source['id']}")
        except Exception as exc:  # noqa: BLE001
            error(self, str(exc))
            return
        self.main.reload_all()
        self.main.notify("Sprawdzian usunięty.")

    def action(self, name: str) -> None:
        if self.session_id is None:
            return
        self.main.run(
            lambda: self.main.api.post(f"/api/v1/sessions/{self.session_id}/{name}"),
            lambda _: self._after_action(name),
            busy="Pracuję…",
        )

    def _after_action(self, name: str) -> None:
        if name == "build":
            self.main.notify("PDF zbudowany.")
        elif name == "grade":
            self.main.notify("Arkusze sprawdzone.")
        else:
            self.main.notify("Gotowe.")
        if self.session_id is not None:
            self.open_session(self.session_id)
            self.main.reload_all()

    def save_questions_pdf(self) -> None:
        self._save_session_pdf("questions.pdf", "Zapisz pytania PDF", "pytania")

    def save_answers_pdf(self) -> None:
        self._save_session_pdf(
            "answer-sheets.pdf", "Zapisz karty odpowiedzi PDF", "karty-odpowiedzi"
        )

    def _save_session_pdf(self, endpoint: str, caption: str, suffix: str) -> None:
        if self.session_id is None:
            return
        try:
            data = self.main.api.download(
                f"/api/v1/sessions/{self.session_id}/{endpoint}"
            )
        except Exception as exc:  # noqa: BLE001
            error(self, str(exc))
            return
        path = save_bytes(
            self,
            caption,
            f"sprawdzian-{self.session_id}-{suffix}.pdf",
            "PDF (*.pdf)",
            data,
        )
        if path:
            self.main.notify(f"Zapisano {path}.")

    def open_questions_pdf(self) -> None:
        if self.detail and self.detail.get("questions_pdf"):
            open_local(self, self.detail["questions_pdf"])
        else:
            error(self, "Najpierw zbuduj PDF-y.")

    def open_answers_pdf(self) -> None:
        if self.detail and self.detail.get("answers_pdf"):
            open_local(self, self.detail["answers_pdf"])
        else:
            error(self, "Najpierw zbuduj PDF-y.")

    def save_csv(self, open_after: bool = False) -> None:
        if self.session_id is None:
            return
        try:
            data = self.main.api.download(f"/api/v1/sessions/{self.session_id}/results.csv")
        except Exception as exc:  # noqa: BLE001
            error(self, str(exc))
            return
        path = save_bytes(self, "Zapisz wyniki", f"wyniki-sesji-{self.session_id}.csv", "CSV (*.csv)", data)
        if path:
            self.main.notify(f"Zapisano {path}.")
            if open_after:
                open_local(self, path)

    def retake_failed(self) -> None:
        if self.session_id is None:
            return
        preferences = getattr(self.main, "app_settings", {}) or {}
        retake_exams = [exam for exam in self.main.exams if exam.get("is_retake")]
        if not retake_exams:
            QMessageBox.information(
                self,
                "Brak zbioru poprawkowego",
                "Nie ma jeszcze poprawkowego zbioru pytań.\n\n"
                "Przejdź do „Zbiór pytań”, wybierz „Nowy test”, zaznacz "
                "„Zbiór poprawkowy”, wskaż test źródłowy i procent losowanych pytań, "
                "a następnie zapisz zbiór. Wróć tutaj, aby utworzyć sprawdzian dla "
                "uczniów poniżej progu.",
            )
            return
        source = self.detail or {}
        default_name = f"Test poprawkowy - {source.get('exam') or source.get('name') or 'test'}"
        dialog = RetakeDialog(
            self,
            float(preferences.get("pass_threshold", 50)),
            retake_exams,
            default_name,
        )
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        exam_id, threshold, name = dialog.values()
        try:
            created = self.main.api.post(
                f"/api/v1/sessions/{self.session_id}/retake-failed",
                {"threshold": threshold, "name": name, "exam_id": exam_id},
            )
        except Exception as exc:  # noqa: BLE001
            error(self, str(exc))
            return
        self.main.reload_all()
        self.main.notify("Utworzono poprawkę.")
        self.open_session(created["id"])

    def review_copy(self) -> None:
        if self.session_id is None:
            return
        row = self.copies.currentRow()
        if row < 0:
            error(self, "Wybierz arkusz do poprawy.")
            return
        item = self.copies.item(row, 0)
        copy_id = item.data(Qt.ItemDataRole.UserRole) if item else None
        if copy_id is None:
            return
        try:
            data = self.main.api.get(f"/api/v1/sessions/{self.session_id}/copies/{copy_id}")
        except Exception as exc:  # noqa: BLE001
            error(self, str(exc))
            return
        dialog = ReviewDialog(self, self.session_id, data)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self.open_session(self.session_id)

    def save_mobile_key(self) -> None:
        if self.session_id is None:
            return
        try:
            data = self.main.api.download(f"/sessions/{self.session_id}/mobile-key.json")
        except Exception as exc:  # noqa: BLE001
            error(self, str(exc))
            return
        path = save_bytes(self, "Zapisz klucz telefonu", f"klucz-{self.session_id}.json", "JSON (*.json)", data)
        if path:
            self.main.notify(f"Zapisano {path}.")

    def scan(self) -> None:
        if self.session_id is None:
            return
        path, _ = QFileDialog.getOpenFileName(
            self,
            "Wybierz skan",
            "",
            "Obrazy i PDF (*.png *.jpg *.jpeg *.tif *.tiff *.pdf)",
        )
        if not path:
            return
        with open(path, "rb") as handle:
            data = handle.read()
        name = Path(path).name
        content_type = "application/pdf" if name.lower().endswith(".pdf") else "image/png"
        session_id = self.session_id

        def work():
            result = self.main.api.upload(f"/api/v1/sessions/{session_id}/scan", name, data, content_type)
            return result

        self.main.run(work, lambda _: self._after_action("scan"), busy="Skanuję…")


class ReviewDialog(QDialog):
    def __init__(self, page: "SessionsPage", session_id: int, data: dict):
        super().__init__(page)
        self.page = page
        self.session_id = session_id
        self.data = data
        self.setWindowTitle(f"Popraw arkusz · {data['copy'].get('student') or data['copy'].get('code')}")
        self.resize(920, 820)
        root = QVBoxLayout(self)
        root.setContentsMargins(16, 14, 16, 14)
        header = QLabel(
            f"{data['copy'].get('student') or 'Anonim'} · {data['copy'].get('code')} · "
            f"{data['copy'].get('score')} / {data['copy'].get('max_score')}"
        )
        header.setObjectName("cardTitle")
        root.addWidget(header)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        content = QWidget()
        layout = QVBoxLayout(content)
        layout.setSpacing(10)
        self.option_boxes: dict[int, list[QCheckBox]] = {}
        for question in data.get("questions", []):
            box = QGroupBox(
                f"Pytanie {question['number']} · {question.get('points', 0)} pkt"
            )
            inner = QVBoxLayout(box)
            text = QLabel(question.get("text") or "")
            text.setWordWrap(True)
            inner.addWidget(text)
            options = question.get("options") or []
            selected = set(question.get("selected") or [])
            if not options:
                inner.addWidget(QLabel("Ten klucz nie ma treści odpowiedzi."))
            boxes = []
            for index, option in enumerate(options):
                label = f"{chr(65 + index)}. {option}"
                checkbox = QCheckBox(label)
                checkbox.setChecked(index in selected)
                inner.addWidget(checkbox)
                boxes.append(checkbox)
            self.option_boxes[int(question["number"])] = boxes
            key = ", ".join(chr(65 + index) for index in (question.get("correct") or []))
            key_label = QLabel(f"Klucz: {key or '—'}")
            key_label.setObjectName("muted")
            inner.addWidget(key_label)
            layout.addWidget(box)
        layout.addStretch(1)
        scroll.setWidget(content)
        root.addWidget(scroll, 1)
        buttons = QHBoxLayout()
        buttons.addStretch(1)
        cancel = QPushButton("Anuluj")
        cancel.clicked.connect(self.reject)
        save = QPushButton("Zapisz poprawki")
        save.setProperty("primary", True)
        save.clicked.connect(self.save)
        buttons.addWidget(cancel)
        buttons.addWidget(save)
        root.addLayout(buttons)

    def save(self) -> None:
        answers = {
            str(number): [index for index, box in enumerate(boxes) if box.isChecked()]
            for number, boxes in self.option_boxes.items()
        }
        try:
            self.page.main.api.post(
                f"/api/v1/sessions/{self.session_id}/copies/{self.data['copy']['id']}/answers",
                {"answers": answers},
            )
        except Exception as exc:  # noqa: BLE001
            error(self, str(exc))
            return
        self.page.main.reload_all()
        self.page.main.notify("Ręczne odpowiedzi zapisane.")
        super().accept()


class RetakeDialog(FormDialog):
    def __init__(self, parent: QWidget, threshold: float, exams: list[dict], default_name: str):
        super().__init__(parent, "Poprawka dla uczniów poniżej progu", 560)
        self.exam = QComboBox()
        for exam in exams:
            self.exam.addItem(exam["title"], exam["id"])
        self.threshold = QDoubleSpinBox()
        self.threshold.setRange(0, 100)
        self.threshold.setDecimals(1)
        self.threshold.setSuffix(" %")
        self.threshold.setValue(threshold)
        self.name = QLineEdit(default_name)
        self.add_row("Zbiór poprawkowy", self.exam)
        self.add_row("Próg zdawalności", self.threshold)
        self.add_row("Nazwa sprawdzianu", self.name)
        hint = QLabel(
            "Nowy sprawdzian dostanie tylko uczniów, których wynik jest poniżej progu. "
            "Używa wybranego zbioru poprawkowego, a nie kopii oryginalnego testu."
        )
        hint.setWordWrap(True)
        hint.setObjectName("muted")
        self.add(hint)
        self.track_changes()

    def values(self) -> tuple[int, float, str | None]:
        return self.exam.currentData(), self.threshold.value(), self.name.text().strip() or None


class TemplateDialog(QDialog):
    def __init__(self, page: "TemplatesPage", source: dict | None):
        super().__init__(page)
        self.page = page
        self.source = source
        self.setWindowTitle("Edytuj szablon")
        from PySide6.QtGui import QGuiApplication

        available = QGuiApplication.primaryScreen().availableGeometry()
        self.resize(min(1460, available.width() - 80), min(920, available.height() - 80))
        root = QVBoxLayout(self)
        root.setContentsMargins(16, 14, 16, 14)
        root.setSpacing(10)
        if source is None:
            error(self, "Nowe szablony tworzy się przez duplikowanie istniejącego.")
            QTimer.singleShot(0, self.reject)
            return
        self.name = QLineEdit(source.get("name") or "")
        self.description = QLineEdit(source.get("description") or "")
        self.layout = QPlainTextEdit(json.dumps(source.get("layout") or {}, ensure_ascii=False, indent=2))
        self.layout.setMinimumHeight(360)
        self.override = QPlainTextEdit(source.get("typst_override") or "")
        self.override.setMinimumHeight(120)
        split = QHBoxLayout()
        split.setSpacing(16)
        left = QWidget()
        left_form = QVBoxLayout(left)
        left_form.setContentsMargins(0, 0, 0, 0)
        left_form.addWidget(QLabel("Nazwa"))
        left_form.addWidget(self.name)
        left_form.addWidget(QLabel("Opis"))
        left_form.addWidget(self.description)
        self.grayscale = QCheckBox("Zdjęcia czarno-białe")
        self.grayscale.setChecked(
            bool((source.get("layout") or {}).get("theme", {}).get("image_grayscale", True))
        )
        self.grayscale.toggled.connect(self._set_grayscale)
        left_form.addWidget(self.grayscale)
        left_form.addWidget(QLabel("Layout JSON"))
        left_form.addWidget(self.layout, 1)
        left_form.addWidget(QLabel("Własny Typst"))
        left_form.addWidget(self.override)
        split.addWidget(left, 5)
        right = QWidget()
        right_column = QVBoxLayout(right)
        right_column.setContentsMargins(0, 0, 0, 0)
        right_column.addWidget(QLabel("Podgląd Typst"))
        self.preview_tabs = QTabWidget()
        self.preview_test = ZoomPreview(fit_width=True)
        self.preview_answer = ZoomPreview(fit_width=True)
        self.preview_tabs.addTab(self.preview_test, "Strona testu")
        self.preview_tabs.addTab(self.preview_answer, "Karta odpowiedzi")
        self.preview_tabs.currentChanged.connect(lambda _: self.load_preview())
        right_column.addWidget(self.preview_tabs, 1)
        refresh = QPushButton("Odśwież podgląd")
        refresh.clicked.connect(self.load_preview)
        right_column.addWidget(refresh)
        split.addWidget(right, 7)
        root.addLayout(split, 1)
        buttons = QHBoxLayout()
        buttons.addStretch(1)
        cancel = QPushButton("Anuluj")
        cancel.clicked.connect(self.reject)
        save = QPushButton("Zapisz szablon")
        save.setProperty("primary", True)
        save.clicked.connect(self.accept)
        buttons.addWidget(cancel)
        buttons.addWidget(save)
        root.addLayout(buttons)
        self._preview_generation = 0
        self.preview_timer = QTimer(self)
        self.preview_timer.setSingleShot(True)
        self.preview_timer.timeout.connect(self.load_preview)
        self.layout.textChanged.connect(self._sync_grayscale)
        self.layout.textChanged.connect(lambda: self.preview_timer.start(700))
        self.override.textChanged.connect(lambda: self.preview_timer.start(700))
        QTimer.singleShot(250, self.load_preview)

    def _sync_grayscale(self) -> None:
        try:
            data = json.loads(self.layout.toPlainText())
        except ValueError:
            return
        enabled = bool((data.get("theme") or {}).get("image_grayscale", True))
        self.grayscale.blockSignals(True)
        self.grayscale.setChecked(enabled)
        self.grayscale.blockSignals(False)

    def _set_grayscale(self, enabled: bool) -> None:
        try:
            data = json.loads(self.layout.toPlainText())
        except ValueError:
            return
        theme = data.setdefault("theme", {})
        theme["image_grayscale"] = bool(enabled)
        self.layout.blockSignals(True)
        self.layout.setPlainText(json.dumps(data, ensure_ascii=False, indent=2))
        self.layout.blockSignals(False)
        self.preview_timer.start(150)

    def load_preview(self) -> None:
        if self.source is None:
            return
        try:
            layout = json.loads(self.layout.toPlainText())
        except ValueError as exc:
            message = f"Layout JSON jest niepoprawny: {exc}"
            self.preview_test.set_message(message)
            self.preview_answer.set_message(message)
            return
        override = self.override.toPlainText().strip() or None
        self._preview_generation += 1
        generation = self._preview_generation

        def work():
            return (
                self.page.main.api.post_bytes(
                    "/api/v1/templates/preview",
                    {"layout": layout, "typst_override": override, "target": "test"},
                ),
                self.page.main.api.post_bytes(
                    "/api/v1/templates/preview",
                    {"layout": layout, "typst_override": override, "target": "answer"},
                ),
            )

        def done(payload) -> None:
            if generation != self._preview_generation:
                return
            self.preview_test.set_image(payload[0])
            self.preview_answer.set_image(payload[1])

        def failed(message: str) -> None:
            if generation == self._preview_generation:
                self.preview_test.set_message(message)
                self.preview_answer.set_message(message)

        self.page.main.tasks.run(work, done, failed)

    def accept(self) -> None:
        if self.source is None:
            super().accept()
            return
        try:
            layout = json.loads(self.layout.toPlainText())
        except ValueError as exc:
            error(self, f"Layout JSON jest niepoprawny: {exc}")
            return
        payload = {
            "name": self.name.text().strip(),
            "description": self.description.text().strip(),
            "layout": layout,
            "typst_override": self.override.toPlainText().strip(),
        }
        try:
            self.page.main.api.put(f"/api/v1/templates/{self.source['id']}", payload)
        except Exception as exc:  # noqa: BLE001
            error(self, str(exc))
            return
        super().accept()
        self.page.main.reload_all()
        self.page.main.notify("Szablon zapisany.")


class TemplatesPage(Page):
    def __init__(self, main):
        super().__init__("Szablony", "")
        self.main = main
        self.table_widget = table_with_stretch(["Nazwa", "Opis", "Rodzaj", "Strona"], 0)
        self.table_widget.cellDoubleClicked.connect(lambda *_: self.edit_template())
        self.body.addWidget(self.table_widget, 1)
        actions = QHBoxLayout()
        create = QPushButton("Utwórz")
        create.setProperty("primary", True)
        create.clicked.connect(self.create_template)
        import_button = QPushButton("Importuj")
        import_button.clicked.connect(self.import_template)
        export_button = QPushButton("Eksportuj")
        export_button.clicked.connect(self.export_template)
        edit = QPushButton("Edytuj")
        edit.clicked.connect(self.edit_template)
        duplicate = QPushButton("Duplikuj")
        duplicate.clicked.connect(self.duplicate)
        remove = QPushButton("Usuń")
        remove.setProperty("danger", True)
        remove.clicked.connect(self.delete)
        actions.addWidget(create)
        actions.addWidget(import_button)
        actions.addWidget(export_button)
        actions.addStretch(1)
        actions.addWidget(edit)
        actions.addWidget(duplicate)
        actions.addWidget(remove)
        self.body.addLayout(actions)

    def refresh(self) -> None:
        self.subtitle.setText(f"{len(self.main.templates)} {plural(len(self.main.templates), 'szablon', 'szablony', 'szablonów')}")
        fill_table(
            self.table_widget,
            self.main.templates,
            lambda item: [
                item.get("name"),
                item.get("description") or "—",
                "wbudowany" if item.get("builtin") else "własny",
                (item.get("layout") or {}).get("page", {}).get("size", "a4"),
            ],
        )
        if self.table_widget.rowCount() and self.table_widget.currentRow() < 0:
            self.table_widget.selectRow(0)

    def selected(self) -> dict | None:
        template_id = selected_id(self.table_widget)
        return next((t for t in self.main.templates if t.get("id") == template_id), None)

    def edit_template(self) -> None:
        source = self.selected()
        if source is not None:
            TemplateDialog(self, source).exec()

    def create_template(self) -> None:
        try:
            created = self.main.api.post("/api/v1/templates", {})
        except Exception as exc:  # noqa: BLE001
            error(self, str(exc))
            return
        self.main.reload_all()
        self.main.notify("Szablon utworzony.")
        TemplateDialog(self, created).exec()

    def import_template(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, "Importuj szablon", "", "Szablony JSON (*.json)"
        )
        if not path:
            return
        try:
            data = Path(path).read_bytes()
            created = self.main.api.upload(
                "/api/v1/templates/import",
                Path(path).name,
                data,
                "application/json",
            )
        except Exception as exc:  # noqa: BLE001
            error(self, str(exc))
            return
        self.main.reload_all()
        self.main.notify(f"Zaimportowano szablon: {created.get('name', '')}.")

    def export_template(self) -> None:
        source = self.selected()
        if source is None:
            error(self, "Wybierz szablon do eksportu.")
            return
        try:
            data = self.main.api.download(f"/api/v1/templates/{source['id']}/export")
        except Exception as exc:  # noqa: BLE001
            error(self, str(exc))
            return
        filename = "".join(
            character if character.isalnum() or character in {"-", "_", "."} else "_"
            for character in f"{source.get('name') or 'szablon'}.json"
        )
        path = save_bytes(self, "Eksportuj szablon", filename, "JSON (*.json)", data)
        if path:
            self.main.notify(f"Zapisano {path}.")

    def duplicate(self) -> None:
        source = self.selected()
        if source is None:
            return
        try:
            self.main.api.post(f"/api/v1/templates/{source['id']}/duplicate")
        except Exception as exc:  # noqa: BLE001
            error(self, str(exc))
            return
        self.main.reload_all()
        self.main.notify("Szablon zduplikowany.")

    def delete(self) -> None:
        source = self.selected()
        if source is None:
            return
        if source.get("builtin"):
            error(self, "Nie można usunąć szablonu wbudowanego.")
            return
        if QMessageBox.question(self, "Usunąć szablon?", source.get("name", "")) != QMessageBox.StandardButton.Yes:
            return
        try:
            self.main.api.delete(f"/api/v1/templates/{source['id']}")
        except Exception as exc:  # noqa: BLE001
            error(self, str(exc))
            return
        self.main.reload_all()
        self.main.notify("Szablon usunięty.")


class SyncPage(Page):
    def __init__(self, main):
        super().__init__("Synchronizacja", "Zaszyfrowane klucze i wyniki przez Google Drive")
        self.main = main
        self.status: dict = {}
        self.polling = False

        google = Card()
        google.body.addWidget(self._title("Konto Google"))
        self.google_status = QLabel("Sprawdzam…")
        self.google_status.setWordWrap(True)
        google.body.addWidget(self.google_status)
        buttons = QHBoxLayout()
        self.connect_button = QPushButton("Zaloguj przez Google")
        self.connect_button.setProperty("primary", True)
        self.connect_button.clicked.connect(self.connect)
        self.disconnect_button = QPushButton("Rozłącz")
        self.disconnect_button.clicked.connect(self.disconnect)
        self.config_button = QPushButton("Dane OAuth")
        self.config_button.clicked.connect(self.toggle_config)
        buttons.addWidget(self.connect_button)
        buttons.addWidget(self.disconnect_button)
        buttons.addWidget(self.config_button)
        buttons.addStretch(1)
        google.body.addLayout(buttons)
        self.login_link = QLabel("")
        self.login_link.setOpenExternalLinks(True)
        self.login_link.setWordWrap(True)
        self.login_link.setVisible(False)
        google.body.addWidget(self.login_link)
        browser_hint = QLabel(
            "Połączenie odbywa się w przeglądarce: Google pokaże ekran zgody, "
            "a aplikacja nigdy nie widzi hasła. Po powrocie status zmieni się "
            "na „Połączono”."
        )
        browser_hint.setWordWrap(True)
        browser_hint.setObjectName("muted")
        google.body.addWidget(browser_hint)

        self.config = QWidget()
        config_form = QFormLayout(self.config)
        self.client_id = QLineEdit()
        self.client_id.setPlaceholderText("…apps.googleusercontent.com")
        self.client_secret = QLineEdit()
        self.client_secret.setEchoMode(QLineEdit.EchoMode.Password)
        self.client_secret.setPlaceholderText("GOCSPX-…")
        config_form.addRow("Client ID", self.client_id)
        config_form.addRow("Client secret", self.client_secret)
        save = QPushButton("Zapisz dane OAuth")
        save.clicked.connect(self.save_credentials)
        config_form.addRow("", save)
        hint = QLabel(
            "Google Cloud → włącz Google Drive API → utwórz OAuth client typu "
            "„Desktop app”. Android używa tego samego projektu (klient Android)."
        )
        hint.setWordWrap(True)
        hint.setObjectName("muted")
        config_form.addRow(hint)
        self.config.setVisible(False)
        google.body.addWidget(self.config)
        self.body.addWidget(google)

        vault = Card()
        vault.body.addWidget(self._title("Sejf synchronizacji"))
        text = QLabel(
            "Wpisz to samo hasło na komputerze i telefonie. Pliki na Dysku Google "
            "są szyfrowane AES-256-GCM; bez hasła nie da się ich odczytać."
        )
        text.setWordWrap(True)
        text.setObjectName("muted")
        vault.body.addWidget(text)
        self.passphrase = QLineEdit()
        self.passphrase.setEchoMode(QLineEdit.EchoMode.Password)
        self.passphrase.setPlaceholderText("długie hasło znane obu urządzeniom")
        vault.body.addWidget(self.passphrase)
        self.sync_button = QPushButton("Synchronizuj teraz")
        self.sync_button.setProperty("primary", True)
        self.sync_button.clicked.connect(self.synchronize)
        vault.body.addWidget(self.sync_button)
        self.message = QLabel("")
        self.message.setWordWrap(True)
        vault.body.addWidget(self.message)
        self.body.addWidget(vault)

        info = Card()
        info.body.addWidget(self._title("Co jest synchronizowane"))
        description = QLabel(
            "Komputer wysyła klucze sprawdzianów (po zrobieniu PDF). Telefon pobiera "
            "klucze i wysyła wyniki skanów. Ręczne poprawki na komputerze nie są "
            "nadpisywane przez starsze skany z telefonu."
        )
        description.setWordWrap(True)
        description.setObjectName("muted")
        info.body.addWidget(description)
        self.body.addWidget(info)
        self.body.addStretch(1)

    def _title(self, text: str) -> QLabel:
        label = QLabel(text)
        label.setObjectName("cardTitle")
        return label

    def refresh(self) -> None:
        self.main.run(
            lambda: self.main.api.get("/api/v1/sync/status"),
            self._apply_status,
            self._status_error,
        )

    def _status_error(self, message: str) -> None:
        self.google_status.setText(message)

    def _apply_status(self, status: dict) -> None:
        self.status = status or {}
        self.client_id.setText(self.status.get("client_id") or "")
        if self.status.get("connected"):
            email = self.status.get("email")
            self.google_status.setText(f"Połączono{(' jako ' + email) if email else ''}.")
            self.login_link.setVisible(False)
        elif self.status.get("configured"):
            self.google_status.setText(
                "Aplikacja nie jest jeszcze połączona z Google. Kliknij "
                "„Zaloguj przez Google”, aby zalogować się w przeglądarce."
            )
        else:
            self.google_status.setText(
                "Brak Client ID i Client secret aplikacji OAuth typu Desktop. "
                "Dodaj je w „Dane OAuth”, a następnie zaloguj się przez przeglądarkę."
            )
            self.config.setVisible(True)
        self.connect_button.setEnabled(True)
        self.disconnect_button.setVisible(bool(self.status.get("connected")))
        self.sync_button.setEnabled(bool(self.status.get("connected")))
        pending = self.status.get("pending") or {}
        if pending.get("error"):
            self.message.setText(str(pending["error"]))
            self.polling = False
        if self.polling and not self.status.get("connected"):
            QTimer.singleShot(1500, self.poll)

    def toggle_config(self) -> None:
        self.config.setVisible(not self.config.isVisible())

    def save_credentials(self) -> None:
        client_id = self.client_id.text().strip()
        client_secret = self.client_secret.text().strip()
        if not client_id or not client_secret:
            error(self, "Podaj Client ID i Client secret.")
            return
        self.main.run(
            lambda: self.main.api.put(
                "/api/v1/sync/google",
                {"client_id": client_id, "client_secret": client_secret},
            ),
            lambda status: (self._apply_status(status), self.config.setVisible(False), self.main.notify("Dane OAuth zapisane.")),
        )

    def connect(self) -> None:
        if not self.status.get("configured"):
            self._apply_status(self.status)
            self.config.setVisible(True)
            error(
                self,
                "Najpierw dodaj Client ID i Client secret aplikacji OAuth typu "
                "„Desktop” w sekcji „Dane OAuth”, potem zaloguj się przez przeglądarkę.",
            )
            return
        self.message.setText("Otwieram przeglądarkę…")
        self.polling = True

        def done(payload: Any) -> None:
            url = (payload or {}).get("url") if isinstance(payload, dict) else None
            if url:
                self.login_link.setText(
                    f'<a href="{url}">Otwórz stronę logowania Google w przeglądarce</a>'
                )
                self.login_link.setVisible(True)
            self.message.setText(
                "Potwierdź dostęp w przeglądarce. Jeśli okno się nie otworzyło, "
                "użyj linku powyżej."
            )
            self.poll()

        self.main.run(
            lambda: self.main.api.post("/api/v1/sync/google/connect"),
            done,
            lambda message: (self.message.setText(message), setattr(self, "polling", False)),
        )

    def poll(self) -> None:
        if not self.polling:
            return
        self.main.run(
            lambda: self.main.api.get("/api/v1/sync/status"),
            self._apply_status,
            self._status_error,
        )

    def disconnect(self) -> None:
        self.main.run(
            lambda: self.main.api.delete("/api/v1/sync/google"),
            lambda status: (self._apply_status(status), self.main.notify("Rozłączono z Google.")),
        )

    def synchronize(self) -> None:
        passphrase = self.passphrase.text()
        if not passphrase:
            error(self, "Podaj hasło synchronizacji.")
            return
        self.message.setText("Synchronizacja…")
        self.main.run(
            lambda: self.main.api.post("/api/v1/sync/run", {"passphrase": passphrase}, timeout=600),
            self._synced,
            lambda message: self.message.setText(message),
            busy="Synchronizacja…",
        )

    def _synced(self, report: dict) -> None:
        parts = [
            f"wysłane klucze: {report.get('keys_uploaded', 0)}",
            f"pliki wyników: {report.get('results_files', 0)}",
            f"zaimportowane wyniki: {report.get('results_imported', 0)}",
            f"pominięte: {report.get('results_skipped', 0)}",
        ]
        if report.get("vault_created"):
            parts.append("utworzono sejf")
        errors = report.get("errors") or []
        if errors:
            parts.append("; ".join(errors[:4]))
        self.message.setText(" · ".join(parts))
        self.main.reload_all()


class SettingsPage(Page):
    def __init__(self, main):
        super().__init__("Ustawienia")
        self.main = main

        data = Card()
        data.body.addWidget(self._title("Dane lokalne"))
        self.folder = QLabel("—")
        self.database = QLabel("—")
        self.folder.setObjectName("muted")
        self.database.setObjectName("muted")
        self.folder.setWordWrap(True)
        self.database.setWordWrap(True)
        data.body.addWidget(self.folder)
        data.body.addWidget(self.database)
        buttons = QHBoxLayout()
        open_folder = QPushButton("Otwórz folder")
        open_folder.clicked.connect(lambda: self.main.run(lambda: self.main.api.post("/api/v1/open-data"), lambda _: None))
        backup = QPushButton("Kopia SQLite")
        backup.clicked.connect(lambda: self.main.run(lambda: self.main.api.post("/api/v1/backup"), lambda _: self.main.notify("Kopia zapisana.")))
        demo = QPushButton("Wczytaj przykład")
        demo.clicked.connect(lambda: self.main.run(lambda: self.main.api.post("/api/v1/demo"), lambda _: (self.main.reload_all(), self.main.notify("Przykład wczytany."))))
        for button in (open_folder, backup, demo):
            buttons.addWidget(button)
        buttons.addStretch(1)
        data.body.addLayout(buttons)
        self.body.addWidget(data)

        cloud = Card()
        cloud.body.addWidget(self._title("Supabase (chmura, opcjonalnie)"))
        self.supabase_label = QLabel("Ładowanie…")
        self.supabase_label.setObjectName("muted")
        self.supabase_label.setWordWrap(True)
        cloud.body.addWidget(self.supabase_label)
        self.supabase_url = QLineEdit()
        self.supabase_url.setPlaceholderText("https://xxxx.supabase.co")
        self.supabase_anon = QLineEdit()
        self.supabase_anon.setEchoMode(QLineEdit.EchoMode.Password)
        self.supabase_anon.setPlaceholderText("Klucz publishable / anon (nie service_role)")
        self.supabase_email = QLineEdit()
        self.supabase_email.setPlaceholderText("E-mail konta Supabase")
        self.supabase_password = QLineEdit()
        self.supabase_password.setEchoMode(QLineEdit.EchoMode.Password)
        self.supabase_password.setPlaceholderText("Hasło konta Supabase")
        self.supabase_passphrase = QLineEdit()
        self.supabase_passphrase.setEchoMode(QLineEdit.EchoMode.Password)
        self.supabase_passphrase.setPlaceholderText("Hasło szyfrowania kopii w chmurze")
        self.supabase_remember = QCheckBox("Zapamiętaj hasło szyfrowania")
        self.supabase_remember.setChecked(True)
        self.supabase_auto = QCheckBox("Automatyczna synchronizacja w tle")
        self.supabase_auto.setChecked(True)
        self.supabase_interval = QSpinBox()
        self.supabase_interval.setRange(15, 86400)
        self.supabase_interval.setValue(60)
        self.supabase_interval.setSuffix(" s")
        self._supabase_passphrase_saved = False
        for label, widget in (
            ("URL projektu", self.supabase_url),
            ("Klucz publishable / anon", self.supabase_anon),
            ("E-mail", self.supabase_email),
            ("Hasło konta", self.supabase_password),
            ("Hasło szyfrowania kopii", self.supabase_passphrase),
        ):
            cloud.body.addWidget(QLabel(label))
            cloud.body.addWidget(widget)
        cloud.body.addWidget(self.supabase_remember)
        auto_row = QHBoxLayout()
        auto_row.addWidget(self.supabase_auto)
        auto_row.addWidget(QLabel("Co"))
        auto_row.addWidget(self.supabase_interval)
        auto_row.addStretch(1)
        auto_widget = QWidget()
        auto_widget.setLayout(auto_row)
        cloud.body.addWidget(auto_widget)
        cloud_buttons = FlowLayout(spacing=6)
        save_supabase = QPushButton("Zapisz konfigurację")
        save_supabase.clicked.connect(self.save_supabase)
        login_supabase = QPushButton("Zaloguj")
        login_supabase.clicked.connect(self.login_supabase)
        test_supabase = QPushButton("Test połączenia")
        test_supabase.clicked.connect(self.test_supabase)
        push_supabase = QPushButton("Wyślij kopię")
        push_supabase.setProperty("primary", True)
        push_supabase.clicked.connect(self.push_supabase)
        pull_supabase = QPushButton("Pobierz kopię")
        pull_supabase.clicked.connect(self.pull_supabase)
        sync_supabase = QPushButton("Synchronizuj teraz")
        sync_supabase.clicked.connect(self.sync_now_supabase)
        save_auto = QPushButton("Zapisz automat")
        save_auto.clicked.connect(self.save_auto_supabase)
        forget_pass = QPushButton("Zapomnij hasło")
        forget_pass.clicked.connect(self.forget_supabase_password)
        logout_supabase = QPushButton("Wyloguj")
        logout_supabase.clicked.connect(self.logout_supabase)
        for button in (
            save_supabase,
            login_supabase,
            test_supabase,
            push_supabase,
            pull_supabase,
            sync_supabase,
            save_auto,
            forget_pass,
            logout_supabase,
        ):
            cloud_buttons.addWidget(button)
        cloud.body.addLayout(cloud_buttons)
        self.body.addWidget(cloud)

        appearance = Card()
        appearance.body.addWidget(self._title("Wygląd"))
        self.dark = QCheckBox("Ciemny motyw")
        self.dark.toggled.connect(self.main.set_dark)
        appearance.body.addWidget(self.dark)
        self.body.addWidget(appearance)

        teaching = Card()
        teaching.body.addWidget(self._title("Prowadzący i ocenianie"))
        self.instructor = QLineEdit()
        self.instructor.setPlaceholderText("Imię i nazwisko prowadzącego")
        self.threshold = QDoubleSpinBox()
        self.threshold.setRange(0, 100)
        self.threshold.setDecimals(1)
        self.threshold.setSuffix(" %")
        teaching.body.addWidget(QLabel("Prowadzący"))
        teaching.body.addWidget(self.instructor)
        teaching.body.addWidget(QLabel("Próg zdawalności"))
        teaching.body.addWidget(self.threshold)
        teaching.body.addWidget(QLabel("Skala ocen"))
        self.scale = QTableWidget(0, 3)
        self.scale.setHorizontalHeaderLabels(["Od %", "Do %", "Ocena"])
        self.scale.verticalHeader().setVisible(False)
        self.scale.setMinimumHeight(180)
        teaching.body.addWidget(self.scale)
        scale_buttons = QHBoxLayout()
        add_band = QPushButton("Dodaj zakres")
        add_band.clicked.connect(lambda: self.scale.insertRow(self.scale.rowCount()))
        remove_band = QPushButton("Usuń zakres")
        remove_band.clicked.connect(lambda: self.scale.removeRow(self.scale.currentRow()) if self.scale.currentRow() >= 0 else None)
        scale_buttons.addWidget(add_band)
        scale_buttons.addWidget(remove_band)
        scale_buttons.addStretch(1)
        teaching.body.addLayout(scale_buttons)
        save_teaching = QPushButton("Zapisz ustawienia")
        save_teaching.setProperty("primary", True)
        save_teaching.clicked.connect(self.save_teaching)
        teaching.body.addWidget(save_teaching)
        self.body.addWidget(teaching)

        about = Card()
        about.body.addWidget(self._title("O aplikacji"))
        version = (self.main.bootstrap or {}).get("version", "")
        label = QLabel(f"SimpleTestSuite {version} · Qt/PySide6 · lokalna baza SQLite")
        label.setObjectName("muted")
        about.body.addWidget(label)
        self.body.addWidget(about)
        self.body.addStretch(1)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        content = QWidget()
        inner = QVBoxLayout(content)
        inner.setContentsMargins(0, 0, 0, 0)
        inner.setSpacing(10)
        while self.body.count():
            item = self.body.takeAt(0)
            widget = item.widget()
            if widget is not None:
                inner.addWidget(widget)
            elif item.layout() is not None:
                inner.addLayout(item.layout())
        scroll.setWidget(content)
        self.body.addWidget(scroll, 1)

    def _title(self, text: str) -> QLabel:
        label = QLabel(text)
        label.setObjectName("cardTitle")
        return label

    def refresh(self) -> None:
        settings = (self.main.bootstrap or {}).get("settings", {})
        self.folder.setText(f"Folder: {settings.get('data_dir') or '—'}")
        self.database.setText(f"Baza: {settings.get('db_path') or '—'}")
        self.dark.blockSignals(True)
        self.dark.setChecked(self.main.dark)
        self.dark.blockSignals(False)
        values = getattr(self.main, "app_settings", {}) or {}
        self.instructor.setText(values.get("instructor", ""))
        self.threshold.setValue(float(values.get("pass_threshold", 50)))
        scale = values.get("grade_scale") or []
        self.scale.setRowCount(len(scale))
        for row, band in enumerate(scale):
            self.scale.setItem(row, 0, QTableWidgetItem(str(band.get("min", ""))))
            self.scale.setItem(row, 1, QTableWidgetItem(str(band.get("max", ""))))
            self.scale.setItem(row, 2, QTableWidgetItem(str(band.get("grade", ""))))
        self.scale.resizeColumnsToContents()
        self.main.run(
            lambda: self.main.api.get("/api/v1/supabase/status"),
            self._apply_supabase_status,
            lambda _message: None,
        )

    def _apply_supabase_status(self, data: dict) -> None:
        if not isinstance(data, dict):
            return
        if data.get("url"):
            self.supabase_url.setText(data.get("url") or "")
        if data.get("email"):
            self.supabase_email.setText(data.get("email") or "")
        self._supabase_passphrase_saved = bool(data.get("passphrase_saved"))
        self.supabase_remember.setChecked(True)
        self.supabase_auto.setChecked(bool(data.get("auto_sync", True)))
        self.supabase_interval.setValue(int(data.get("auto_interval_seconds") or 60))
        if self._supabase_passphrase_saved:
            self.supabase_passphrase.setPlaceholderText(
                "Hasło zapamiętane — zostaw puste"
            )
        else:
            self.supabase_passphrase.setPlaceholderText(
                "Hasło szyfrowania kopii w chmurze"
            )
        parts = [
            "połączono" if data.get("connected") else "lokalnie",
            data.get("email") or "niezalogowano",
            f"hasło: {'zapamiętane' if self._supabase_passphrase_saved else 'brak'}",
            f"automat: {'co ' + str(data.get('auto_interval_seconds') or 60) + ' s' if data.get('auto_sync', True) else 'wyłączony'}",
            f"ostatnie wysłanie: {data.get('last_upload_at') or '—'}",
            f"ostatnie pobranie: {data.get('last_download_at') or '—'}",
        ]
        if data.get("last_auto_result"):
            parts.append(f"automat: {data.get('last_auto_result')}")
        if data.get("last_error"):
            parts.append(f"błąd: {data['last_error']}")
        self.supabase_label.setText(" · ".join(parts))

    def save_supabase(self) -> None:
        payload = {
            "url": self.supabase_url.text().strip(),
            "anon_key": self.supabase_anon.text().strip(),
        }
        self.main.run(
            lambda: self.main.api.put("/api/v1/supabase/config", payload),
            lambda data: (self._apply_supabase_status(data), self.supabase_anon.clear(), self.main.notify("Konfiguracja Supabase zapisana.")),
            lambda message: error(self, message),
        )

    def login_supabase(self) -> None:
        payload = {
            "email": self.supabase_email.text().strip(),
            "password": self.supabase_password.text(),
        }
        self.main.run(
            lambda: self.main.api.post("/api/v1/supabase/login", payload),
            lambda data: (self._apply_supabase_status(data), self.supabase_password.clear(), self.main.notify("Zalogowano do Supabase.")),
            lambda message: error(self, message),
        )

    def test_supabase(self) -> None:
        def done(result: dict) -> None:
            message = f"Połączono z Supabase jako {result.get('email') or '—'}."
            if not result.get("table_ready"):
                message += " " + str(result.get("warning") or "Brak tabel synchronizacji.")
            self.main.notify(message)
        self.main.run(
            lambda: self.main.api.post("/api/v1/supabase/test"),
            done,
            lambda message: error(self, message),
        )

    def logout_supabase(self) -> None:
        self.main.run(
            lambda: self.main.api.post("/api/v1/supabase/logout"),
            lambda data: (self._apply_supabase_status(data), self.main.notify("Wylogowano z Supabase.")),
            lambda message: error(self, message),
        )

    def push_supabase(self) -> None:
        passphrase = self.supabase_passphrase.text()
        if not passphrase and not self._supabase_passphrase_saved:
            error(self, "Podaj hasło szyfrowania kopii.")
            return
        payload = {
            "passphrase": passphrase,
            "remember": self.supabase_remember.isChecked(),
        }
        self.main.run(
            lambda: self.main.api.post("/api/v1/supabase/push", payload, timeout=600),
            lambda result: (self.supabase_passphrase.clear(), self.main.notify(f"Kopia wysłana do Supabase ({result.get('uploaded_bytes', 0)} B)."), self.refresh()),
            lambda message: error(self, message),
            busy="Wysyłanie kopii do Supabase…",
        )

    def pull_supabase(self) -> None:
        passphrase = self.supabase_passphrase.text()
        if not passphrase and not self._supabase_passphrase_saved:
            error(self, "Podaj hasło szyfrowania kopii.")
            return
        if QMessageBox.question(
            self, "Pobrać kopię z Supabase?", "Lokalna baza zostanie zastąpiona kopią z chmury."
        ) != QMessageBox.StandardButton.Yes:
            return
        payload = {
            "passphrase": passphrase,
            "remember": self.supabase_remember.isChecked(),
        }
        self.main.run(
            lambda: self.main.api.post("/api/v1/supabase/pull", payload, timeout=600),
            lambda result: (self.supabase_passphrase.clear(), self.main.notify(f"Kopia z Supabase wczytana ({result.get('size_bytes', 0)} B)."), self.main.reload_all()),
            lambda message: error(self, message),
            busy="Pobieranie kopii z Supabase…",
        )

    def save_auto_supabase(self) -> None:
        payload = {
            "enabled": self.supabase_auto.isChecked(),
            "interval_seconds": self.supabase_interval.value(),
        }
        self.main.run(
            lambda: self.main.api.put("/api/v1/supabase/auto", payload),
            lambda data: (self._apply_supabase_status(data), self.main.notify("Automatyczna synchronizacja zapisana.")),
            lambda message: error(self, message),
        )

    def sync_now_supabase(self) -> None:
        self.main.run(
            lambda: self.main.api.post("/api/v1/supabase/sync", {}, timeout=600),
            lambda result: (
                self.main.notify(str(result.get("message") or result.get("action") or "Synchronizacja zakończona.")),
                self.refresh(),
            ),
            lambda message: error(self, message),
            busy="Synchronizacja z Supabase…",
        )

    def forget_supabase_password(self) -> None:
        self.main.run(
            lambda: self.main.api.delete("/api/v1/supabase/passphrase"),
            lambda data: (self._apply_supabase_status(data), self.supabase_passphrase.clear(), self.main.notify("Zapamiętane hasło usunięte.")),
            lambda message: error(self, message),
        )

    def save_teaching(self) -> None:
        scale = []
        for row in range(self.scale.rowCount()):
            cells = [self.scale.item(row, column) for column in range(3)]
            if any(cell is None or not cell.text().strip() for cell in cells):
                continue
            try:
                scale.append(
                    {
                        "min": float(cells[0].text()),
                        "max": float(cells[1].text()),
                        "grade": cells[2].text().strip(),
                    }
                )
            except ValueError:
                error(self, "Zakresy ocen muszą być liczbami.")
                return
        payload = {
            "instructor": self.instructor.text().strip(),
            "pass_threshold": self.threshold.value(),
            "grade_scale": scale,
        }
        self.main.run(
            lambda: self.main.api.put("/api/v1/app-settings", payload),
            lambda values: (setattr(self.main, "app_settings", values), self.main.notify("Ustawienia zapisane.")),
            lambda message: error(self, message),
        )
