"""Dashboard, questions, students and exams pages."""

from __future__ import annotations


from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QComboBox,
    QFileDialog,
    QHeaderView,
    QListWidget,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QSizePolicy,
    QSpinBox,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from .widgets import Card, FormDialog, Page, confirm, error, fill_table, plural, save_bytes, selected_id, table, table_with_stretch


class DashboardPage(Page):
    def __init__(self, main):
        super().__init__("Pulpit", "Lokalna baza pytań, arkuszy i wyników")
        self.main = main
        self.add_action("Wczytaj przykład", self.load_demo)
        self.cards = QHBoxLayout()
        self.cards.setSpacing(12)
        self.body.addLayout(self.cards)
        self.values: dict[str, QLabel] = {}
        for key, label in (
            ("questions", "Pytania"),
            ("students", "Uczniowie"),
            ("exams", "Testy"),
            ("sessions", "Sprawdziany"),
        ):
            card = Card()
            caption = QLabel(label)
            caption.setObjectName("muted")
            value = QLabel("—")
            value.setObjectName("stat")
            card.body.addWidget(caption)
            card.body.addWidget(value)
            self.cards.addWidget(card, 1)
            self.values[key] = value

        recent = Card()
        recent.body.addWidget(self._heading("Ostatnie sprawdziany"))
        self.recent = table(["Nazwa", "Test", "Data", "Zeskanowane", "Ocenione"])
        self.recent.cellDoubleClicked.connect(lambda *_: self.main.open_session_from_table(self.recent))
        recent.body.addWidget(self.recent)
        self.body.addWidget(recent, 1)

        quick = QHBoxLayout()
        quick.setSpacing(8)
        for label, action in (
            ("Nowe pytanie", lambda: self.main.pages["questions"].new_question()),
            ("Nowy uczeń", lambda: self.main.pages["students"].new_student()),
            ("Nowy test", lambda: self.main.pages["exams"].new_exam()),
            ("Nowy sprawdzian", lambda: self.main.pages["sessions"].new_session()),
        ):
            button = QPushButton(label)
            button.clicked.connect(action)
            quick.addWidget(button)
        quick.addStretch(1)
        self.body.addLayout(quick)

    def _heading(self, text: str) -> QLabel:
        label = QLabel(text)
        label.setObjectName("cardTitle")
        return label

    def refresh(self) -> None:
        data = self.main.bootstrap or {}
        counts = data.get("counts", {})
        for key, label in self.values.items():
            label.setText(str(counts.get(key, 0)))
        sessions = data.get("sessions", [])
        fill_table(
            self.recent,
            sessions,
            lambda item: [
                item.get("name"),
                item.get("exam") or "—",
                item.get("date"),
                f"{item.get('scanned', 0)}/{item.get('copies', 0)}",
                item.get("graded", 0),
            ],
        )
        header = self.recent.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        for column in range(1, self.recent.columnCount()):
            header.setSectionResizeMode(column, QHeaderView.ResizeMode.ResizeToContents)

    def load_demo(self) -> None:
        self.main.run(
            lambda: self.main.api.post("/api/native/demo"),
            lambda result: (
                self.main.reload_all(),
                self.main.notify("Przykład wczytany."),
            ),
        )


class AnswerRow(QWidget):
    def __init__(self, parent: QWidget, text: str = "", correct: bool = False):
        super().__init__(parent)
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(6)
        self.text = QLineEdit(text)
        self.text.setPlaceholderText("Treść odpowiedzi")
        self.correct = QCheckBox("Poprawna")
        self.correct.setChecked(correct)
        self.removed = False
        remove = QPushButton("×")
        remove.setFixedWidth(30)
        remove.setProperty("danger", True)
        remove.clicked.connect(self.remove_row)
        row.addWidget(self.text, 1)
        row.addWidget(self.correct)
        row.addWidget(remove)

    def remove_row(self) -> None:
        if self.text.text().strip() and QMessageBox.question(
            self, "Usunąć odpowiedź?", self.text.text()
        ) != QMessageBox.StandardButton.Yes:
            return
        self.removed = True
        self.setVisible(False)


class QuestionDialog(FormDialog):
    def __init__(self, page: "QuestionsPage", source: dict | None):
        super().__init__(page, "Edytuj pytanie" if source else "Nowe pytanie", 1240)
        self.page = page
        self.source = source
        self.image_bytes: bytes | None = None
        self.image_name = ""
        self.image_path = source.get("image_path") if source else None
        self.text = QPlainTextEdit(source.get("text", "") if source else "")
        self.text.setMinimumHeight(110)
        self.category = QLineEdit(source.get("category") or "" if source else "")
        self.tags = QLineEdit(", ".join(source.get("tags", [])) if source else "")
        self.points = QSpinBox()
        self.points.setRange(0, 100)
        self.points.setValue(int(float(source.get("points", 1))) if source else 1)
        self.difficulty = QSpinBox()
        self.difficulty.setRange(1, 5)
        self.difficulty.setValue(int(source.get("difficulty", 1)) if source else 1)
        self.external = QLineEdit(source.get("external_id") or "" if source else "")
        self.explanation = QPlainTextEdit(source.get("explanation") or "" if source else "")
        self.explanation.setMinimumHeight(60)

        self.add_row("Treść", self.text)
        self.add_row("Dział", self.category)
        self.add_row("Tematy (po przecinku)", self.tags)
        self.add_row("Kod pytania", self.external)
        row = QHBoxLayout()
        row.addWidget(QLabel("Punkty"))
        row.addWidget(self.points)
        row.addSpacing(12)
        row.addWidget(QLabel("Trudność"))
        row.addWidget(self.difficulty)
        row.addStretch(1)
        wrapper = QWidget()
        wrapper.setLayout(row)
        self.add(wrapper)
        self.add(self.title_label("Odpowiedzi — zaznacz poprawne"))
        self.answers_box = QVBoxLayout()
        self.answers_box.setSpacing(4)
        self.add_layout(self.answers_box)
        add = QPushButton("Dodaj odpowiedź")
        add.clicked.connect(self.add_answer)
        self.add(add)
        self.add(self.title_label("Wyjaśnienie"))
        self.add(self.explanation)
        self.add(self.title_label("Zdjęcie"))
        image_row = QHBoxLayout()
        image_button = QPushButton("Dodaj zdjęcie…")
        image_button.clicked.connect(self.pick_image)
        clear_image = QPushButton("Usuń zdjęcie")
        clear_image.setProperty("danger", True)
        clear_image.clicked.connect(self.clear_image)
        image_row.addWidget(image_button)
        image_row.addWidget(clear_image)
        image_row.addStretch(1)
        image_widget = QWidget()
        image_widget.setLayout(image_row)
        self.add(image_widget)
        self.image_label = QLabel("Brak zdjęcia")
        self.image_label.setObjectName("muted")
        self.image_label.setMinimumHeight(40)
        self.add(self.image_label)

        panel = QWidget()
        panel_layout = QVBoxLayout(panel)
        panel_layout.setContentsMargins(0, 0, 0, 0)
        panel_layout.setSpacing(6)
        header = QHBoxLayout()
        header.addWidget(self.title_label("Podgląd renderowania"))
        header.addStretch(1)
        preview_button = QPushButton("Odśwież")
        preview_button.clicked.connect(self.refresh_preview)
        header.addWidget(preview_button)
        panel_layout.addLayout(header)
        self.preview = QLabel("Podgląd renderowania…")
        self.preview.setObjectName("preview")
        self.preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.preview.setMinimumSize(390, 460)
        self.preview.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        panel_layout.addWidget(self.preview, 1)
        self.add_side(panel, 420)
        self._preview_pixmap = None
        self._preview_generation = 0
        self.preview_timer = QTimer(self)
        self.preview_timer.setSingleShot(True)
        self.preview_timer.timeout.connect(self.refresh_preview)
        self.text.textChanged.connect(lambda: self.preview_timer.start(600))
        if self.image_path:
            self.load_image_preview()
        self.refresh_preview()
        QTimer.singleShot(300, self.refresh_preview)

        answers = source.get("answers", []) if source else []
        if not answers:
            answers = [{"text": "", "is_correct": False} for _ in range(4)]
        for answer in answers:
            row = AnswerRow(self, answer.get("text", ""), answer.get("is_correct", False))
            row.text.textChanged.connect(lambda *_: self.preview_timer.start(600))
            self.answers_box.addWidget(row)
        self.track_changes()

    def add_answer(self) -> None:
        row = AnswerRow(self)
        row.text.textChanged.connect(lambda *_: self.preview_timer.start(600))
        self.answers_box.addWidget(row)
        self.preview_timer.start(600)

    def pick_image(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, "Wybierz zdjęcie do pytania", "", "Obrazy (*.png *.jpg *.jpeg *.webp *.gif)"
        )
        if not path:
            return
        from pathlib import Path

        self.image_bytes = Path(path).read_bytes()
        self.image_name = Path(path).name
        self.image_label.setText(f"Zdjęcie: {self.image_name} (zostanie wgrane po zapisie)")
        self.show_image_bytes(self.image_bytes)

    def clear_image(self) -> None:
        if self.image_bytes is not None or self.image_path:
            if not confirm(self, "Usunąć zdjęcie?", "Zdjęcie zostanie odłączone od pytania."):
                return
        self.image_bytes = None
        self.image_name = ""
        self.image_path = None
        self.image_label.setText("Brak zdjęcia")
        self.preview.setText("Podgląd renderowania…")
        self.refresh_preview()

    def show_image_bytes(self, data: bytes) -> None:
        from PySide6.QtGui import QPixmap

        pixmap = QPixmap()
        if pixmap.loadFromData(data):
            self.image_label.setPixmap(
                pixmap.scaled(360, 140, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
            )
        else:
            self.image_label.setText("Nie można wczytać zdjęcia.")

    def load_image_preview(self) -> None:
        if self.source is None or not self.image_path:
            return
        question_id = self.source["id"]

        def work():
            return self.page.main.api.download(f"/api/native/questions/{question_id}/image")

        def done(data):
            self.show_image_bytes(data)

        self.page.main.tasks.run(work, done, lambda message: self.image_label.setText(message))

    def refresh_preview(self) -> None:
        answers = [
            row.text.text().strip()
            for row in self.findChildren(AnswerRow)
            if not row.removed and row.text.text().strip()
        ]
        payload = {"text": self.text.toPlainText(), "answers": answers, "image_path": self.image_path}
        if self.image_bytes is not None:
            import base64

            payload["image_data"] = base64.b64encode(self.image_bytes).decode("ascii")

        self._preview_generation += 1
        generation = self._preview_generation

        def work():
            return self.page.main.api.post_bytes("/api/native/preview/question", payload)

        def done(data):
            if generation != self._preview_generation:
                return
            from PySide6.QtGui import QPixmap

            pixmap = QPixmap()
            if pixmap.loadFromData(data):
                self._preview_pixmap = pixmap
                self.scale_preview()
            else:
                self.preview.setText("Nie można wyrenderować podglądu.")

        def failed(message):
            if generation == self._preview_generation:
                self.preview.setText(message)

        self.page.main.tasks.run(work, done, failed)

    def scale_preview(self) -> None:
        if self._preview_pixmap is None or self._preview_pixmap.isNull():
            return
        self.preview.setPixmap(
            self._preview_pixmap.scaled(
                self.preview.size(),
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
        )

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        self.scale_preview()

    def add_layout(self, layout: QVBoxLayout) -> None:
        wrapper = QWidget()
        wrapper.setLayout(layout)
        self.add(wrapper)

    def accept(self) -> None:
        rows = [
            self.answers_box.itemAt(index).widget()
            for index in range(self.answers_box.count())
        ]
        answers = [
            {"text": row.text.text().strip(), "is_correct": row.correct.isChecked()}
            for row in rows
            if isinstance(row, AnswerRow) and not row.removed and row.text.text().strip()
        ]
        if not self.text.toPlainText().strip():
            error(self, "Treść pytania jest wymagana.")
            return
        if len(answers) < 2:
            error(self, "Dodaj co najmniej 2 odpowiedzi.")
            return
        if not any(answer["is_correct"] for answer in answers):
            error(self, "Zaznacz co najmniej jedną poprawną odpowiedź.")
            return
        payload = {
            "text": self.text.toPlainText().strip(),
            "category": self.category.text().strip(),
            "tags": [tag.strip() for tag in self.tags.text().split(",") if tag.strip()],
            "points": self.points.value(),
            "difficulty": self.difficulty.value(),
            "external_id": self.external.text().strip(),
            "explanation": self.explanation.toPlainText().strip(),
            "image_path": self.image_path,
            "answers": answers,
        }
        path = (
            f"/api/native/questions/{self.source['id']}"
            if self.source
            else "/api/native/questions"
        )
        method = self.page.main.api.put if self.source else self.page.main.api.post
        try:
            saved = method(path, payload)
            if self.image_bytes is not None:
                self.page.main.api.upload(
                    f"/api/native/questions/{saved['id']}/image",
                    self.image_name or "image.png",
                    self.image_bytes,
                    "application/octet-stream",
                )
        except Exception as exc:  # noqa: BLE001
            error(self, str(exc))
            return
        super().accept()
        self.page.main.reload_all()
        self.page.main.notify("Pytanie zapisane.")


class QuestionsPage(Page):
    def __init__(self, main):
        super().__init__("Pytania", "")
        self.main = main
        self.add_action("Import CSV", self.import_csv)
        self.add_action("Eksport CSV", self.export_csv)
        self.add_action("Nowe pytanie", self.new_question, primary=True)

        filters = QHBoxLayout()
        filters.setSpacing(8)
        self.search = QLineEdit()
        self.search.setPlaceholderText("Szukaj pytania")
        self.search.textChanged.connect(lambda *_: self.refresh())
        self.category = QComboBox()
        self.category.currentIndexChanged.connect(lambda *_: self.refresh())
        self.topic = QComboBox()
        self.topic.currentIndexChanged.connect(lambda *_: self.refresh())
        filters.addWidget(self.search, 2)
        filters.addWidget(self.category, 1)
        filters.addWidget(self.topic, 1)
        self.body.addLayout(filters)

        self.table_widget = table_with_stretch(["Treść", "Dział", "Tematy", "Punkty"], 0)
        self.table_widget.cellDoubleClicked.connect(lambda *_: self.edit_question())
        self.body.addWidget(self.table_widget, 1)

        actions = QHBoxLayout()
        edit = QPushButton("Edytuj")
        edit.clicked.connect(self.edit_question)
        remove = QPushButton("Usuń")
        remove.clicked.connect(self.delete_question)
        remove.setProperty("danger", True)
        actions.addStretch(1)
        actions.addWidget(edit)
        actions.addWidget(remove)
        self.body.addLayout(actions)

    def _filtered(self) -> list[dict]:
        needle = self.search.text().strip().lower()
        category = self.category.currentData()
        topic = self.topic.currentData()
        rows = []
        for question in self.main.questions:
            if needle and needle not in (question.get("text") or "").lower():
                continue
            if category and question.get("category") != category:
                continue
            if topic and topic not in (question.get("tags") or []):
                continue
            rows.append(question)
        return rows

    def refresh(self) -> None:
        rows = self._filtered()
        self.subtitle.setText(f"{len(rows)} {plural(len(rows), 'pytanie', 'pytania', 'pytań')}")
        fill_table(
            self.table_widget,
            rows,
            lambda q: [
                q.get("text"),
                q.get("category") or "—",
                ", ".join(q.get("tags") or []),
                q.get("points"),
            ],
        )
        if self.table_widget.rowCount() and self.table_widget.currentRow() < 0:
            self.table_widget.selectRow(0)

    def sync_filters(self) -> None:
        bootstrap = self.main.bootstrap or {}
        self.category.blockSignals(True)
        self.topic.blockSignals(True)
        selected_category = self.category.currentData()
        selected_topic = self.topic.currentData()
        self.category.clear()
        self.category.addItem("Wszystkie działy", None)
        for value in bootstrap.get("categories", []):
            self.category.addItem(value, value)
        self.topic.clear()
        self.topic.addItem("Wszystkie tematy", None)
        for value in bootstrap.get("topics", []):
            self.topic.addItem(value, value)
        if selected_category:
            index = self.category.findData(selected_category)
            self.category.setCurrentIndex(max(0, index))
        if selected_topic:
            index = self.topic.findData(selected_topic)
            self.topic.setCurrentIndex(max(0, index))
        self.category.blockSignals(False)
        self.topic.blockSignals(False)

    def selected(self) -> dict | None:
        question_id = selected_id(self.table_widget)
        return next((q for q in self.main.questions if q.get("id") == question_id), None)

    def new_question(self) -> None:
        dialog = QuestionDialog(self, None)
        dialog.exec()

    def edit_question(self) -> None:
        source = self.selected()
        if source is not None:
            QuestionDialog(self, source).exec()

    def delete_question(self) -> None:
        source = self.selected()
        if source is None:
            return
        if QMessageBox.question(self, "Usunąć pytanie?", source.get("text", "")) != QMessageBox.StandardButton.Yes:
            return
        try:
            self.main.api.delete(f"/api/native/questions/{source['id']}")
        except Exception as exc:  # noqa: BLE001
            error(self, str(exc))
            return
        self.main.reload_all()
        self.main.notify("Pytanie usunięte.")

    def import_csv(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Import pytań", "", "CSV (*.csv)")
        if not path:
            return
        with open(path, "rb") as handle:
            data = handle.read()
        try:
            report = self.main.api.upload("/api/native/questions/import", __import__("pathlib").Path(path).name, data, "text/csv")
        except Exception as exc:  # noqa: BLE001
            error(self, str(exc))
            return
        self.main.reload_all()
        errors = report.get("errors") or []
        self.main.notify(f"Import: +{report.get('created', 0)}, ~{report.get('updated', 0)}, pominięte {report.get('skipped', 0)}.")
        if errors:
            QMessageBox.warning(self, "Import z ostrzeżeniami", "\n".join(errors[:12]))

    def export_csv(self) -> None:
        try:
            data = self.main.api.download("/api/native/export/questions.csv")
        except Exception as exc:  # noqa: BLE001
            error(self, str(exc))
            return
        path = save_bytes(self, "Zapisz pytania", "pytania.csv", "CSV (*.csv)", data)
        if path:
            self.main.notify(f"Zapisano {path}.")


def short_group(value: str) -> str:
    mapping = {
        "wykładowa": "wyk",
        "wykład": "wyk",
        "ćwiczeniowa": "ćw",
        "ćwiczenia": "ćw",
        "kliniczna": "ćwpk",
        "klinika": "ćwpk",
        "ćwiczeniowa praktyczna": "ćwpk",
        "praktyczna": "ćwpk",
    }
    return " / ".join(mapping.get(part.strip().lower(), part.strip()) for part in value.split(" / ") if part.strip())


class StudentDialog(FormDialog):
    def __init__(self, page: "StudentsPage", source: dict | None):
        super().__init__(page, "Edytuj ucznia" if source else "Nowy uczeń", 600)
        self.page = page
        self.source = source
        self.first = QLineEdit(source.get("first_name") or "" if source else "")
        self.last = QLineEdit(source.get("last_name") or "" if source else "")
        self.external = QLineEdit(source.get("external_id") or "" if source else "")
        self.email = QLineEdit(source.get("email") or "" if source else "")
        levels = (source.get("group") or "" if source else "").split(" / ")
        levels = [part for part in levels if part.strip()]
        if len(levels) == 4:
            # Pre-kierunek groups: year / lecture / exercises / practical.
            levels = [""] + levels
        self.level0 = QLineEdit(levels[0] if len(levels) > 0 else "")
        self.level0.setPlaceholderText("np. kierunek lekarski")
        self.level1 = QLineEdit(levels[1] if len(levels) > 1 else "")
        self.level2 = QLineEdit(levels[2] if len(levels) > 2 else "")
        self.level2.setPlaceholderText("wykładowa (wyk)")
        self.level3 = QLineEdit(levels[3] if len(levels) > 3 else "")
        self.level3.setPlaceholderText("ćwiczeniowa (ćw)")
        self.level4 = QLineEdit(levels[4] if len(levels) > 4 else "")
        self.level4.setPlaceholderText("ćwiczeniowa praktyczna (ćwpk)")
        self.group_picker = QComboBox()
        self.group_picker.addItem("Wybierz istniejącą grupę…", "")
        for value in (page.main.bootstrap or {}).get("groups", []):
            self.group_picker.addItem(value, value)
        self.group_picker.currentIndexChanged.connect(self._load_group)
        self.active = QCheckBox("Aktywny")
        self.active.setChecked(bool(source.get("active", True)) if source else True)

        self.add_row("Imię", self.first)
        self.add_row("Nazwisko", self.last)
        self.add_row("Numer indeksu", self.external)
        self.add_row("E-mail", self.email)
        self.add_row("Istniejąca grupa", self.group_picker)
        self.add_row("Kierunek", self.level0)
        self.add_row("Rok / zakres", self.level1)
        self.add_row("Wykładowa (wyk)", self.level2)
        self.add_row("Ćwiczeniowa (ćw)", self.level3)
        self.add_row("Ćwiczeniowa praktyczna (ćwpk)", self.level4)
        hint = QLabel("Każdy poziom hierarchii jest osobnym polem; picker wypełnia je z istniejącej grupy.")
        hint.setObjectName("muted")
        self.add(hint)
        self.add(self.active)
        self.track_changes()

    def _load_group(self) -> None:
        value = self.group_picker.currentData()
        if not value:
            return
        levels = [part for part in str(value).split(" / ") if part.strip()]
        if len(levels) == 4:
            levels = [""] + levels
        self.level0.setText(levels[0] if len(levels) > 0 else "")
        self.level1.setText(levels[1] if len(levels) > 1 else "")
        self.level2.setText(levels[2] if len(levels) > 2 else "")
        self.level3.setText(levels[3] if len(levels) > 3 else "")
        self.level4.setText(levels[4] if len(levels) > 4 else "")

    def accept(self) -> None:
        first = self.first.text().strip()
        last = self.last.text().strip()
        if not first or not last:
            error(self, "Imię i nazwisko są wymagane.")
            return
        payload = {
            "first_name": first,
            "last_name": last,
            "external_id": self.external.text().strip(),
            "email": self.email.text().strip(),
            "group": " / ".join(
                value.strip()
                for value in (
                    self.level0.text(), self.level1.text(), self.level2.text(),
                    self.level3.text(), self.level4.text(),
                )
                if value.strip()
            ),
            "active": self.active.isChecked(),
        }
        path = f"/api/native/students/{self.source['id']}" if self.source else "/api/native/students"
        method = self.page.main.api.put if self.source else self.page.main.api.post
        try:
            method(path, payload)
        except Exception as exc:  # noqa: BLE001
            error(self, str(exc))
            return
        super().accept()
        self.page.main.reload_all()
        self.page.main.notify("Uczeń zapisany.")


class StudentsPage(Page):
    def __init__(self, main):
        super().__init__("Uczniowie", "")
        self.main = main
        self.add_action("Import CSV", self.import_csv)
        self.add_action("Eksport CSV", self.export_csv)
        self.add_action("Nowy uczeń", self.new_student, primary=True)

        filters = QHBoxLayout()
        self.search = QLineEdit()
        self.search.setPlaceholderText("Szukaj imienia, nazwiska lub indeksu")
        self.search.textChanged.connect(lambda *_: self.refresh())
        self.group = QComboBox()
        self.group.currentIndexChanged.connect(lambda *_: self.refresh())
        filters.addWidget(self.search, 2)
        filters.addWidget(self.group, 1)
        self.body.addLayout(filters)

        self.table_widget = table_with_stretch(["Uczeń", "Indeks", "Grupa", "Aktywny"], 0)
        self.table_widget.cellDoubleClicked.connect(lambda *_: self.edit_student())
        self.body.addWidget(self.table_widget, 1)

        actions = QHBoxLayout()
        edit = QPushButton("Edytuj")
        edit.clicked.connect(self.edit_student)
        remove = QPushButton("Usuń")
        remove.clicked.connect(self.delete_student)
        remove.setProperty("danger", True)
        actions.addStretch(1)
        actions.addWidget(edit)
        actions.addWidget(remove)
        self.body.addLayout(actions)

    def _filtered(self) -> list[dict]:
        needle = self.search.text().strip().lower()
        group = self.group.currentData()
        rows = []
        for student in sorted(
            self.main.students,
            key=lambda item: (
                (item.get("group") or "").casefold(),
                (item.get("last_name") or "").casefold(),
                (item.get("first_name") or "").casefold(),
            ),
        ):
            haystack = f"{student.get('first_name', '')} {student.get('last_name', '')} {student.get('external_id') or ''}".lower()
            if needle and needle not in haystack:
                continue
            if group and student.get("group") != group:
                continue
            rows.append(student)
        return rows

    def refresh(self) -> None:
        rows = self._filtered()
        self.subtitle.setText(f"{len(rows)} {plural(len(rows), 'uczeń', 'uczniów', 'uczniów')}")
        fill_table(
            self.table_widget,
            rows,
            lambda s: [
                s.get("full_name"),
                s.get("external_id") or "—",
                short_group(s.get("group") or "") or "—",
                "tak" if s.get("active", True) else "nie",
            ],
        )
        if self.table_widget.rowCount() and self.table_widget.currentRow() < 0:
            self.table_widget.selectRow(0)

    def sync_filters(self) -> None:
        selected = self.group.currentData()
        self.group.blockSignals(True)
        self.group.clear()
        self.group.addItem("Wszystkie grupy", None)
        for value in (self.main.bootstrap or {}).get("groups", []):
            self.group.addItem(value, value)
        if selected:
            self.group.setCurrentIndex(max(0, self.group.findData(selected)))
        self.group.blockSignals(False)

    def selected(self) -> dict | None:
        student_id = selected_id(self.table_widget)
        return next((s for s in self.main.students if s.get("id") == student_id), None)

    def new_student(self) -> None:
        StudentDialog(self, None).exec()

    def edit_student(self) -> None:
        source = self.selected()
        if source is not None:
            StudentDialog(self, source).exec()

    def delete_student(self) -> None:
        source = self.selected()
        if source is None:
            return
        if QMessageBox.question(self, "Usunąć ucznia?", source.get("full_name", "")) != QMessageBox.StandardButton.Yes:
            return
        try:
            self.main.api.delete(f"/api/native/students/{source['id']}")
        except Exception as exc:  # noqa: BLE001
            error(self, str(exc))
            return
        self.main.reload_all()
        self.main.notify("Uczeń usunięty.")

    def import_csv(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Import uczniów", "", "CSV (*.csv)")
        if not path:
            return
        with open(path, "rb") as handle:
            data = handle.read()
        try:
            report = self.main.api.upload("/api/native/students/import", __import__("pathlib").Path(path).name, data, "text/csv")
        except Exception as exc:  # noqa: BLE001
            error(self, str(exc))
            return
        self.main.reload_all()
        errors = report.get("errors") or []
        self.main.notify(f"Import: +{report.get('created', 0)}, ~{report.get('updated', 0)}, pominięte {report.get('skipped', 0)}.")
        if errors:
            QMessageBox.warning(self, "Import z ostrzeżeniami", "\n".join(errors[:12]))

    def export_csv(self) -> None:
        try:
            data = self.main.api.download("/api/native/export/students.csv")
        except Exception as exc:  # noqa: BLE001
            error(self, str(exc))
            return
        path = save_bytes(self, "Zapisz uczniów", "uczniowie.csv", "CSV (*.csv)", data)
        if path:
            self.main.notify(f"Zapisano {path}.")


class ExamDialog(FormDialog):
    def __init__(self, page: "ExamsPage", source: dict | None):
        super().__init__(page, "Edytuj test" if source else "Nowy test", 1040)
        self.page = page
        self.source = source
        self.title = QLineEdit(source.get("title") or "" if source else "")
        self.description = QPlainTextEdit(source.get("description") or "" if source else "")
        self.description.setMinimumHeight(60)
        self.template = QComboBox()
        self.template.addItem("Domyślny wygląd", None)
        for template in (page.main.bootstrap or {}).get("templates", []):
            self.template.addItem(template["name"], template["id"])
        if source and source.get("template_id"):
            self.template.setCurrentIndex(max(0, self.template.findData(source["template_id"])))
        self.variants = QSpinBox()
        self.variants.setRange(1, 20)
        self.variants.setValue(int(source.get("variants", 1)) if source else 1)
        self.negative = QSpinBox()
        self.negative.setRange(0, 10)
        self.negative.setValue(int(float(source.get("negative_points", 0))) if source else 0)
        self.shuffle_questions = QCheckBox("Pomieszaj pytania")
        self.shuffle_questions.setChecked(bool(source.get("shuffle_questions", True)) if source else True)
        self.shuffle_answers = QCheckBox("Pomieszaj odpowiedzi")
        self.shuffle_answers.setChecked(bool(source.get("shuffle_answers", True)) if source else True)
        self.by_group = QCheckBox("Wersje według grup")
        self.by_group.setChecked(bool(source and source.get("variant_mode") == "group"))
        self.separate = QCheckBox("Osobne karty pytań")
        self.separate.setChecked(bool(source.get("separate_answer_sheet", False)) if source else False)
        self.unit = QCheckBox("1 pytanie = 1 punkt")
        self.unit.setChecked(bool(source.get("force_unit_points", False)) if source else False)
        self.is_retake = QCheckBox("Zbiór poprawkowy")
        self.is_retake.setChecked(bool(source.get("is_retake", False)) if source else False)

        self.add_row("Nazwa testu", self.title)
        self.add_row("Opis", self.description)
        row = QHBoxLayout()
        row.addWidget(QLabel("Szablon"))
        row.addWidget(self.template, 1)
        row.addSpacing(10)
        row.addWidget(QLabel("Wersje"))
        row.addWidget(self.variants)
        row.addSpacing(10)
        row.addWidget(QLabel("Minus za błąd"))
        row.addWidget(self.negative)
        wrapper = QWidget()
        wrapper.setLayout(row)
        self.add(wrapper)
        flags = QHBoxLayout()
        flags.setSpacing(12)
        for checkbox in (
            self.shuffle_questions, self.shuffle_answers, self.by_group,
            self.separate, self.unit, self.is_retake,
        ):
            flags.addWidget(checkbox)
        flags.addStretch(1)
        flags_widget = QWidget()
        flags_widget.setLayout(flags)
        self.add(flags_widget)

        retake_row = QHBoxLayout()
        retake_row.addWidget(QLabel("Nowy zbiór z testu"))
        self.based_on = QComboBox()
        self.based_on.addItem("— wybierz test —", None)
        for exam in page.main.exams:
            if source is None or exam.get("id") != source.get("id"):
                self.based_on.addItem(exam["title"], exam["id"])
        retake_row.addWidget(self.based_on, 1)
        retake_row.addWidget(QLabel("Procent pytań"))
        self.retake_percent = QSpinBox()
        self.retake_percent.setRange(1, 100)
        self.retake_percent.setValue(50)
        retake_row.addWidget(self.retake_percent)
        make_retake = QPushButton("Zbuduj zbiór")
        make_retake.clicked.connect(self.build_retake)
        retake_row.addWidget(make_retake)
        retake_widget = QWidget()
        retake_widget.setLayout(retake_row)
        self.add(retake_widget)
        hint = QLabel(
            "Zaznacz „Zbiór poprawkowy” i zbuduj nowy zestaw pytań z procentu innego testu. "
            "Dopiero taki zbiór może posłużyć do poprawki w sprawdzianach."
        )
        hint.setWordWrap(True)
        hint.setObjectName("muted")
        self.add(hint)

        self.add(self.title_label("Pytania — wybrano 0"))
        filter_row = QHBoxLayout()
        self.search = QLineEdit()
        self.search.setPlaceholderText("Szukaj")
        self.search.textChanged.connect(self.rebuild_questions)
        filter_row.addWidget(self.search, 2)
        filter_widget = QWidget()
        filter_widget.setLayout(filter_row)
        self.add(filter_widget)
        self.category_list = QListWidget()
        self.category_list.setSelectionMode(QAbstractItemView.SelectionMode.MultiSelection)
        for value in (page.main.bootstrap or {}).get("categories", []):
            self.category_list.addItem(value)
        self.category_list.setMaximumHeight(90)
        self.category_list.itemSelectionChanged.connect(self.rebuild_questions)
        self.topic_list = QListWidget()
        self.topic_list.setSelectionMode(QAbstractItemView.SelectionMode.MultiSelection)
        for value in (page.main.bootstrap or {}).get("topics", []):
            self.topic_list.addItem(value)
        self.topic_list.setMaximumHeight(90)
        self.topic_list.itemSelectionChanged.connect(self.rebuild_questions)
        self.match_all_topics = QCheckBox("Tematy: wymagaj wszystkich zaznaczonych")
        self.match_all_topics.toggled.connect(self.rebuild_questions)
        lists_row = QHBoxLayout()
        cat_box = QVBoxLayout()
        cat_box.addWidget(QLabel("Działy (można wybrać kilka)"))
        cat_box.addWidget(self.category_list)
        topic_box = QVBoxLayout()
        topic_box.addWidget(QLabel("Tematy (można wybrać kilka)"))
        topic_box.addWidget(self.topic_list)
        lists_row.addLayout(cat_box, 1)
        lists_row.addLayout(topic_box, 1)
        lists_widget = QWidget()
        lists_widget.setLayout(lists_row)
        self.add(lists_widget)
        self.add(self.match_all_topics)

        random_row = QHBoxLayout()
        self.random_count = QSpinBox()
        self.random_count.setRange(1, 200)
        self.random_count.setValue(5)
        random_button = QPushButton("Wybierz losowe")
        random_button.clicked.connect(self.select_random)
        clear_button = QPushButton("Wyczyść wybór")
        clear_button.clicked.connect(self.clear_selection)
        all_button = QPushButton("Wybierz wszystkie")
        all_button.clicked.connect(self.select_all)
        random_row.addWidget(self.random_count)
        random_row.addWidget(random_button)
        random_row.addWidget(clear_button)
        random_row.addWidget(all_button)
        random_row.addStretch(1)
        random_widget = QWidget()
        random_widget.setLayout(random_row)
        self.add(random_widget)

        self.question_table = table(["✓", "Treść", "Dział / punkty"])
        self.question_table.setMinimumHeight(260)
        self.question_table.setColumnWidth(0, 34)
        self.question_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.question_table.setColumnWidth(2, 190)
        self.question_table.itemChanged.connect(lambda *_: self.update_count())
        self.add(self.question_table)

        self.selected_ids: set[int] = set(source.get("question_ids") or []) if source else set()
        self.rebuild_questions()
        self.track_changes()

    def add_layout(self, layout) -> None:
        wrapper = QWidget()
        wrapper.setLayout(layout)
        self.add(wrapper)

    def filtered_questions(self) -> list[dict]:
        needle = self.search.text().strip().lower()
        categories = {item.text() for item in self.category_list.selectedItems()}
        topics = {item.text() for item in self.topic_list.selectedItems()}
        rows = []
        for question in self.page.main.questions:
            if needle and needle not in (question.get("text") or "").lower():
                continue
            if categories and question.get("category") not in categories:
                continue
            tags = set(question.get("tags") or [])
            if topics:
                if self.match_all_topics.isChecked():
                    if not topics.issubset(tags):
                        continue
                elif not topics.intersection(tags):
                    continue
            rows.append(question)
        return rows

    def rebuild_questions(self) -> None:
        self.question_table.blockSignals(True)
        rows = self.filtered_questions()
        self.question_table.setRowCount(len(rows))
        for index, question in enumerate(rows):
            check = QTableWidgetItem()
            check.setFlags(Qt.ItemFlag.ItemIsUserCheckable | Qt.ItemFlag.ItemIsEnabled)
            check.setCheckState(
                Qt.CheckState.Checked if question["id"] in self.selected_ids else Qt.CheckState.Unchecked
            )
            check.setData(Qt.ItemDataRole.UserRole, question["id"])
            self.question_table.setItem(index, 0, check)
            self.question_table.setItem(index, 1, QTableWidgetItem(question.get("text", "")))
            self.question_table.setItem(
                index,
                2,
                QTableWidgetItem(f"{question.get('category') or '—'} · {question.get('points')} pkt"),
            )
        self.question_table.blockSignals(False)
        self.update_count()

    def collect_checked(self) -> None:
        visible: set[int] = set()
        checked: set[int] = set()
        for row in range(self.question_table.rowCount()):
            item = self.question_table.item(row, 0)
            if item is None:
                continue
            question_id = int(item.data(Qt.ItemDataRole.UserRole))
            visible.add(question_id)
            if item.checkState() == Qt.CheckState.Checked:
                checked.add(question_id)
        self.selected_ids = (self.selected_ids - visible) | checked

    def update_count(self) -> None:
        self.collect_checked()
        for label in self.findChildren(QLabel):
            if label.text().startswith("Pytania — wybrano"):
                label.setText(f"Pytania — wybrano {len(self.selected_ids)}")
                break

    def select_random(self) -> None:
        import random

        pool = [q["id"] for q in self.filtered_questions()]
        random.shuffle(pool)
        self.selected_ids = set(pool[: self.random_count.value()])
        self.rebuild_questions()

    def clear_selection(self) -> None:
        self.selected_ids = set()
        self.rebuild_questions()

    def select_all(self) -> None:
        self.selected_ids = {question["id"] for question in self.filtered_questions()}
        self.rebuild_questions()

    def build_retake(self) -> None:
        base_id = self.based_on.currentData()
        base = next((exam for exam in self.page.main.exams if exam.get("id") == base_id), None)
        if base is None:
            error(self, "Wybierz test, z którego losujemy pytania.")
            return
        import random

        pool = list(base.get("question_ids") or [])
        if not pool:
            error(self, "Wybrany test nie ma pytań.")
            return
        count = max(1, round(len(pool) * self.retake_percent.value() / 100))
        random.shuffle(pool)
        self.selected_ids = set(pool[:count])
        self.is_retake.setChecked(True)
        if not self.title.text().strip():
            self.title.setText(f"Test poprawkowy - {base['title']}")
        self.rebuild_questions()

    def accept(self) -> None:
        self.collect_checked()
        if not self.title.text().strip():
            error(self, "Nazwa testu jest wymagana.")
            return
        if not self.selected_ids:
            error(self, "Wybierz co najmniej jedno pytanie.")
            return
        payload = {
            "title": self.title.text().strip(),
            "description": self.description.toPlainText().strip(),
            "template_id": self.template.currentData(),
            "variants": self.variants.value(),
            "negative_points": self.negative.value(),
            "shuffle_questions": self.shuffle_questions.isChecked(),
            "shuffle_answers": self.shuffle_answers.isChecked(),
            "variant_mode": "group" if self.by_group.isChecked() else "student",
            "separate_answer_sheet": self.separate.isChecked(),
            "force_unit_points": self.unit.isChecked(),
            "is_retake": self.is_retake.isChecked(),
            "question_ids": sorted(self.selected_ids),
        }
        path = f"/api/native/exams/{self.source['id']}" if self.source else "/api/native/exams"
        method = self.page.main.api.put if self.source else self.page.main.api.post
        try:
            method(path, payload)
        except Exception as exc:  # noqa: BLE001
            error(self, str(exc))
            return
        super().accept()
        self.page.main.reload_all()
        self.page.main.notify("Test zapisany.")


class ExamsPage(Page):
    def __init__(self, main):
        super().__init__("Zbiór pytań", "")
        self.main = main
        self.add_action("Nowy test", self.new_exam, primary=True)
        self.table_widget = table_with_stretch(["Nazwa", "Pytania", "Wersje", "Maks.", "Ustawienia"], 0)
        self.table_widget.cellDoubleClicked.connect(lambda *_: self.edit_exam())
        self.body.addWidget(self.table_widget, 1)
        actions = QHBoxLayout()
        edit = QPushButton("Edytuj")
        edit.clicked.connect(self.edit_exam)
        remove = QPushButton("Usuń")
        remove.clicked.connect(self.delete_exam)
        remove.setProperty("danger", True)
        actions.addStretch(1)
        actions.addWidget(edit)
        actions.addWidget(remove)
        self.body.addLayout(actions)

    def refresh(self) -> None:
        self.subtitle.setText(f"{len(self.main.exams)} {plural(len(self.main.exams), 'test', 'testy', 'testów')}")
        fill_table(
            self.table_widget,
            self.main.exams,
            lambda exam: [
                exam.get("title"),
                exam.get("questions"),
                exam.get("variants"),
                exam.get("max_score"),
                ("poprawkowy · " if exam.get("is_retake") else "") + (" · ".join(
                    part
                    for part in (
                        "grupowe" if exam.get("variant_mode") == "group" else "",
                        "osobne karty" if exam.get("separate_answer_sheet") else "",
                        "1 pkt/pytanie" if exam.get("force_unit_points") else "",
                    )
                    if part
                ) or "—"),
            ],
        )
        if self.table_widget.rowCount() and self.table_widget.currentRow() < 0:
            self.table_widget.selectRow(0)

    def selected(self) -> dict | None:
        exam_id = selected_id(self.table_widget)
        return next((e for e in self.main.exams if e.get("id") == exam_id), None)

    def new_exam(self) -> None:
        ExamDialog(self, None).exec()

    def edit_exam(self) -> None:
        source = self.selected()
        if source is not None:
            ExamDialog(self, source).exec()

    def delete_exam(self) -> None:
        source = self.selected()
        if source is None:
            return
        if QMessageBox.question(self, "Usunąć test?", source.get("title", "")) != QMessageBox.StandardButton.Yes:
            return
        try:
            self.main.api.delete(f"/api/native/exams/{source['id']}")
        except Exception as exc:  # noqa: BLE001
            error(self, str(exc))
            return
        self.main.reload_all()
        self.main.notify("Test usunięty.")
