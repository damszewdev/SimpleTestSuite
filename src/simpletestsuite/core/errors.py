"""Turn service exceptions into short Polish messages for the web UI."""

from __future__ import annotations

FRIENDLY = (
    ("question text must not be empty", "Wpisz treść pytania."),
    ("at least two answers", "Dodaj co najmniej 2 odpowiedzi."),
    ("exactly one correct", "Zaznacz dokładnie jedną poprawną odpowiedź."),
    ("single-choice question", "Zaznacz dokładnie jedną poprawną odpowiedź."),
    ("at least one correct", "Zaznacz co najmniej jedną poprawną odpowiedź."),
    ("answers must", "Popraw odpowiedzi."),
    ("question with external_id", "Taki kod pytania już jest w bazie."),
    ("question", "Nie ma takiego pytania."),
    ("first name", "Wpisz imię."),
    ("last name", "Wpisz nazwisko."),
    ("student with external_id", "Taki numer indeksu już jest na liście."),
    ("student", "Nie ma takiego ucznia."),
    ("exam title is required", "Wpisz nazwę testu."),
    ("an exam needs at least one question", "Wybierz co najmniej jedno pytanie."),
    ("variants must be at least 1", "Liczba wersji musi być większa od zera."),
    ("exam has no questions", "Ten test nie ma pytań."),
    ("exam", "Nie ma takiego testu."),
    ("session name is required", "Wpisz nazwę sprawdzianu."),
    ("session has no copies", "Ten sprawdzian nie ma arkuszy."),
    ("session", "Nie ma takiego sprawdzianu."),
    ("template name is required", "Wpisz nazwę szablonu."),
    ("built-in templates cannot be deleted", "Nie można usunąć wbudowanego szablonu."),
    ("template", "Nie ma takiego szablonu."),
    ("database not found", "Nie znaleziono bazy."),
    ("not a SQLite database", "To nie jest plik bazy SQLite."),
    ("missing tables", "Ta kopia bazy jest niepełna."),
    ("Typst compilation failed", "Nie udało się zrobić PDF. Sprawdź treść pytań."),
    ("found 0/4 corner markers", "Nie widzę czterech narożnych znaczków. Zrób wyraźniejsze zdjęcie."),
    ("this copy has no answer key", "Nie ma klucza odpowiedzi. Najpierw zrób PDF."),
    ("invalid option value", "Nieprawidłowa odpowiedź."),
    ("option outside", "Wybrano odpowiedź, której nie ma na arkuszu."),
    ("no option count", "Brak numerów odpowiedzi. Zrób PDF jeszcze raz."),
    ("source session has no copies", "Ten sprawdzian nie ma arkuszy."),
    ("no copy code", "Nie widzę kodu arkusza. Zrób wyraźniejsze zdjęcie."),
)


def friendly_error(exc: object) -> str:
    text = str(exc)
    lowered = text.lower()
    for needle, message in FRIENDLY:
        if needle.lower() in lowered:
            return message
    return "Nie udało się. Sprawdź pola i spróbuj jeszcze raz."


def friendly_row_error(text: str) -> str:
    match = __import__("re").match(r"row (\d+): (.*)", text, flags=__import__("re").IGNORECASE)
    if match:
        return f"wiersz {match.group(1)}: {friendly_error(match.group(2))}"
    return friendly_error(text)
