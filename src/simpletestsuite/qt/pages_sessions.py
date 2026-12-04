"""Sessions, templates, synchronization and settings pages."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from PySide6.QtCore import QDate, Qt, QTimer
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDateEdit,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QSpinBox,
    QStackedWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from .widgets import Card, FormDialog, Page, error, fill_table, plural, selected_id, table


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
            self.group.addItem(value, value)
        self.date = QDateEdit(QDate.currentDate())
        self.date.setCalendarPopup(True)
        self.anonymous = QSpinBox()
        self.anonymous.setRange(0, 500)
        self.add_row("Test", self.exam)
        self.add_row("Nazwa sprawdzianu", self.name)
        self.add_row("Grupa", self.group)
        self.add_row("Data", self.date)
        self.add_row("Anonimowe arkusze", self.anonymous)
        hint = QLabel(
            "0 = arkusze dla uczniów z grupy. Większa liczba = anonimowe arkusze; "
            "wybierz szablon „Anonimowy”, aby odczytać indeks i grupę."
        )
        hint.setWordWrap(True)
        hint.setObjectName("muted")
        self.add(hint)

    def accept(self) -> None:
        if self.exam.currentData() is None:
            error(self, "Najpierw utwórz test.")
            return
        if not self.name.text().strip():
            error(self, "Nazwa sprawdzianu jest wymagana.")
            return
        group = self.group.currentText().strip()
        if group == "Wszyscy aktywni":
            group = ""
        payload = {
            "exam_id": self.exam.currentData(),
            "name": self.name.text().strip(),
            "group_name": group,
            "date": self.date.date().toString("yyyy-MM-dd"),
            "anonymous_count": self.anonymous.value(),
        }
        try:
            session = self.page.main.api.post("/api/native/sessions", payload)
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
        self.table_widget = table(["Nazwa", "Test", "Data", "Grupa", "Status", "Zeskanowane"])
        self.table_widget.cellDoubleClicked.connect(lambda *_: self.open_selected())
        self.list_page.body.addWidget(self.table_widget, 1)
        actions = QHBoxLayout()
        open_button = QPushButton("Otwórz")
        open_button.clicked.connect(self.open_selected)
        remove = QPushButton("Usuń")
        remove.clicked.connect(self.delete_selected)
        actions.addStretch(1)
        actions.addWidget(open_button)
        actions.addWidget(remove)
        self.list_page.body.addLayout(actions)
        self.stack.addWidget(self.list_page)

        self.detail_page = Page("Sprawdzian", "")
        self.detail_page.add_action("Zbuduj PDF", lambda: self.action("build"), primary=True)
        self.detail_page.add_action("Otwórz PDF", lambda: self.action("open-pdf"))
        self.detail_page.add_action("Wyniki CSV", lambda: self.action("open-results"))
        self.detail_page.add_action("Skanuj", self.scan)
        self.detail_page.add_action("Sprawdź", lambda: self.action("grade"))
        self.detail_page.add_action("Wróć", self.show_list)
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
        self.copies = table(["Uczeń", "Kod", "Status", "Wynik"])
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
                item.get("group") or "wszyscy",
                {
                    "draft": "szkic",
                    "ready": "gotowy",
                    "graded": "oceniony",
                }.get(item.get("status"), item.get("status")),
                f"{item.get('scanned', 0)}/{item.get('copies', 0)}",
            ],
        )
        if self.session_id is not None and self.detail is not None:
            self.copies.setRowCount(len(self.detail.get("copies", [])))
            for row, copy in enumerate(self.detail.get("copies", [])):
                self.copies.setItem(row, 0, QTableWidgetItem(copy.get("student") or "Anonim"))
                self.copies.setItem(row, 1, QTableWidgetItem(copy.get("code") or ""))
                self.copies.setItem(row, 2, QTableWidgetItem(copy.get("status") or ""))
                self.copies.setItem(
                    row,
                    3,
                    QTableWidgetItem(
                        "—" if copy.get("score") is None else f"{copy.get('score')} / {copy.get('max_score')}"
                    ),
                )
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
            detail = self.main.api.get(f"/api/native/sessions/{session_id}")
        except Exception as exc:  # noqa: BLE001
            error(self, str(exc))
            return
        self.detail = detail
        self.detail_page.title.setText(detail.get("name") or "Sprawdzian")
        self.detail_page.subtitle.setText(
            f"{detail.get('exam') or ''} · {detail.get('date')} · {detail.get('group') or 'wszyscy'}"
        )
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
            self.main.api.delete(f"/api/native/sessions/{source['id']}")
        except Exception as exc:  # noqa: BLE001
            error(self, str(exc))
            return
        self.main.reload_all()
        self.main.notify("Sprawdzian usunięty.")

    def action(self, name: str) -> None:
        if self.session_id is None:
            return
        self.main.run(
            lambda: self.main.api.post(f"/api/native/sessions/{self.session_id}/{name}"),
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
            result = self.main.api.upload(f"/api/native/sessions/{session_id}/scan", name, data, content_type)
            return result

        self.main.run(work, lambda _: self._after_action("scan"), busy="Skanuję…")


class TemplateDialog(FormDialog):
    def __init__(self, page: "TemplatesPage", source: dict | None):
        super().__init__(page, "Edytuj szablon" if source else "Szablon", 900)
        self.page = page
        self.source = source
        if source is None:
            error(self, "Nowe szablony tworzy się przez duplikowanie istniejącego.")
            QTimer.singleShot(0, self.reject)
            return
        self.name = QLineEdit(source.get("name") or "")
        self.description = QLineEdit(source.get("description") or "")
        self.layout = QPlainTextEdit(json.dumps(source.get("layout") or {}, ensure_ascii=False, indent=2))
        self.layout.setMinimumHeight(260)
        self.override = QPlainTextEdit(source.get("typst_override") or "")
        self.override.setMinimumHeight(90)
        self.add_row("Nazwa", self.name)
        self.add_row("Opis", self.description)
        self.add_row("Layout JSON", self.layout)
        self.add_row("Własny Typst", self.override)
        self.preview = QLabel("Podgląd…")
        self.preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.preview.setMinimumSize(300, 380)
        self.preview.setObjectName("preview")
        self.add(self.preview)
        refresh = QPushButton("Odśwież podgląd")
        refresh.clicked.connect(self.load_preview)
        self.add(refresh)
        QTimer.singleShot(100, self.load_preview)

    def load_preview(self) -> None:
        if self.source is None:
            return
        template_id = self.source["id"]

        def work():
            return self.page.main.api.image(
                f"/templates/{template_id}/preview.png", {"target": "answer", "v": 1}
            )

        def done(data: bytes) -> None:
            from PySide6.QtGui import QPixmap

            pixmap = QPixmap()
            if pixmap.loadFromData(data):
                self.preview.setPixmap(
                    pixmap.scaled(
                        self.preview.size(),
                        Qt.AspectRatioMode.KeepAspectRatio,
                        Qt.TransformationMode.SmoothTransformation,
                    )
                )
            else:
                self.preview.setText("Nie można wczytać podglądu.")

        def failed(message: str) -> None:
            self.preview.setText(message)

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
            self.page.main.api.put(f"/api/native/templates/{self.source['id']}", payload)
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
        self.table_widget = table(["Nazwa", "Opis", "Rodzaj", "Strona"])
        self.table_widget.cellDoubleClicked.connect(lambda *_: self.edit_template())
        self.body.addWidget(self.table_widget, 1)
        actions = QHBoxLayout()
        edit = QPushButton("Edytuj")
        edit.clicked.connect(self.edit_template)
        duplicate = QPushButton("Duplikuj")
        duplicate.clicked.connect(self.duplicate)
        remove = QPushButton("Usuń")
        remove.clicked.connect(self.delete)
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

    def selected(self) -> dict | None:
        template_id = selected_id(self.table_widget)
        return next((t for t in self.main.templates if t.get("id") == template_id), None)

    def edit_template(self) -> None:
        source = self.selected()
        if source is not None:
            TemplateDialog(self, source).exec()

    def duplicate(self) -> None:
        source = self.selected()
        if source is None:
            return
        try:
            self.main.api.post(f"/api/native/templates/{source['id']}/duplicate")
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
            self.main.api.delete(f"/api/native/templates/{source['id']}")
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
        self.connect_button = QPushButton("Połącz z Google")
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
            lambda: self.main.api.get("/api/native/sync/status"),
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
        elif self.status.get("configured"):
            self.google_status.setText("Aplikacja nie jest jeszcze połączona z Google.")
        else:
            self.google_status.setText("Brak Client ID i Client secret aplikacji OAuth typu Desktop.")
        self.connect_button.setEnabled(bool(self.status.get("configured")))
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
                "/api/native/sync/google",
                {"client_id": client_id, "client_secret": client_secret},
            ),
            lambda status: (self._apply_status(status), self.config.setVisible(False), self.main.notify("Dane OAuth zapisane.")),
        )

    def connect(self) -> None:
        self.message.setText("Autoryzacja w przeglądarce…")
        self.polling = True

        def done(_: Any) -> None:
            self.message.setText("Potwierdź dostęp w przeglądarce.")
            self.poll()

        self.main.run(
            lambda: self.main.api.post("/api/native/sync/google/connect"),
            done,
            lambda message: (self.message.setText(message), setattr(self, "polling", False)),
        )

    def poll(self) -> None:
        if not self.polling:
            return
        self.main.run(
            lambda: self.main.api.get("/api/native/sync/status"),
            self._apply_status,
            self._status_error,
        )

    def disconnect(self) -> None:
        self.main.run(
            lambda: self.main.api.delete("/api/native/sync/google"),
            lambda status: (self._apply_status(status), self.main.notify("Rozłączono z Google.")),
        )

    def synchronize(self) -> None:
        passphrase = self.passphrase.text()
        if not passphrase:
            error(self, "Podaj hasło synchronizacji.")
            return
        self.message.setText("Synchronizacja…")
        self.main.run(
            lambda: self.main.api.post("/api/native/sync/run", {"passphrase": passphrase}, timeout=600),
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
        open_folder.clicked.connect(lambda: self.main.run(lambda: self.main.api.post("/api/native/open-data"), lambda _: None))
        backup = QPushButton("Kopia SQLite")
        backup.clicked.connect(lambda: self.main.run(lambda: self.main.api.post("/api/native/backup"), lambda _: self.main.notify("Kopia zapisana.")))
        demo = QPushButton("Wczytaj przykład")
        demo.clicked.connect(lambda: self.main.run(lambda: self.main.api.post("/api/native/demo"), lambda _: (self.main.reload_all(), self.main.notify("Przykład wczytany."))))
        for button in (open_folder, backup, demo):
            buttons.addWidget(button)
        buttons.addStretch(1)
        data.body.addLayout(buttons)
        self.body.addWidget(data)

        appearance = Card()
        appearance.body.addWidget(self._title("Wygląd"))
        self.dark = QCheckBox("Ciemny motyw")
        self.dark.toggled.connect(self.main.set_dark)
        appearance.body.addWidget(self.dark)
        self.body.addWidget(appearance)

        about = Card()
        about.body.addWidget(self._title("O aplikacji"))
        version = (self.main.bootstrap or {}).get("version", "")
        label = QLabel(f"SimpleTestSuite {version} · Qt/PySide6 · lokalna baza SQLite")
        label.setObjectName("muted")
        about.body.addWidget(label)
        self.body.addWidget(about)
        self.body.addStretch(1)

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
