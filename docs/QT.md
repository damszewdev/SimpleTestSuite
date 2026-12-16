# Qt/PySide6 AppImage

This is the main desktop frontend. It uses native Qt widgets (PySide6), not a
WebView, and runs the existing Python backend in-process on a random loopback
port.

## What the image contains

- the PySide6 application and Qt platform/style plugins,
- the Python backend, Typst, OpenCV and the built-in templates (bundled by
  PyInstaller),
- a desktop entry and icon.

The backend starts with the window and stops when the application exits. No
extra service or port has to be managed.

## Build

Requirements: Linux, Python 3.11+, the project virtualenv with PyInstaller and
the `qt` extra, and `appimagetool` (the script downloads it when missing).

```sh
.venv/bin/pip install -e '.[dev,qt]'
./scripts/build-qt-appimage.sh
```

Output:

```text
dist-qt/SimpleTestSuite-Qt-x86_64.AppImage
dist-qt/SimpleTestSuite-Qt-x86_64.AppImage.sha256
```

## Run

```sh
./dist-qt/SimpleTestSuite-Qt-x86_64.AppImage
```

From a source checkout with the `qt` extra installed:

```sh
sts-qt
sts-qt --data-dir /tmp/sts-data
```

The application uses the same data directory as the other desktop builds
(`$STS_DATA_DIR` or `~/.local/share/simpletestsuite`), so all frontends can open the same local database. `STS_DATA_DIR` is honored.
`APPIMAGE_EXTRACT_AND_RUN=1` works without FUSE.

## Smoke test

```sh
./scripts/smoke-test-qt-appimage.sh dist-qt/SimpleTestSuite-Qt-x86_64.AppImage
```

The script starts the AppImage under Xvfb, waits for the main window and stops
it. It uses a temporary data directory.

## Notes

- Qt is bundled by PyInstaller; the target system needs the usual X11/Wayland,
  font and graphics libraries. Qt’s xcb plugin requires `libxcb-cursor0`.
- The in-process backend means there is no `sts serve` child process to clean
  up. If the UI crashes, the process exits with it.
- Google Drive sync is available on the Synchronizacja screen; „Zaloguj przez
  Google” uruchamia logowanie OAuth w przeglądarce i pokazuje link awaryjny,
  gdy przeglądarka się nie otworzy. Szczegóły w [`SYNC.md`](SYNC.md).

## Workflow

- **Pytania**: wyszukiwanie po treści, dział i temat, edycja z zaznaczaniem
  poprawnych odpowiedzi, podgląd renderowania Typst w drugiej kolumnie z
  dopasowaniem do szerokości i zoomem oraz dodawanie zdjęć do pytania (zdjęcie
  trafia też do PDF). Przycisk usunięcia
  odpowiedzi jest czerwony i pyta o potwierdzenie, jeśli pole jest wypełnione.
- **Tabele**: kliknięcie nagłówka sortuje kolumnę; przy zmianie szerokości okna
  jedna kolumna się rozciąga, pozostałe zachowują czytelny rozmiar. Tabele nie
  wymuszają szerokości okna, a długie paski akcji zawijają się do nowych linii.
- **Uczniowie**: wyszukiwanie i filtr grupy; pięć pól hierarchii
  (kierunek → rok → wykładowa → ćwiczeniowa → ćwiczeniowa praktyczna) oraz
  picker istniejącej grupy. W tabelach, filtrach, wyborze grupy i podglądach
  grupy są skracane do `wyk`, `ćw`, `ćwpk` (w bazie zostaje pełna nazwa).
  Domyślna kolejność to grupa, nazwisko, imię.
- **Zbiór pytań**: wybór wielu działów i tematów, tryb „którykolwiek/wszystkie”
  dla tematów, „Wybierz wszystkie”, losowanie i elastyczna kolumna treści.
  Osobny przycisk buduje **zbiór poprawkowy** z wybranego testu i procentu
  losowych pytań; taki zbiór jest wymagany przez poprawkę w sprawdzianach.
- **Szablony**: tworzenie, import/eksport JSON, duplikowanie, podgląd testu i
  karty odpowiedzi w zakładkach, z zoomem i odświeżaniem bieżącego (także
  niezapisanego) layoutu. Domyślne szablony są w większości czarno-białe i mają
  różne układy pytań (jedna/dwie kolumny, rozmiar czcionki, odstępy), a zdjęcia
  można opcjonalnie konwertować do skali szarości. Dostępne są też warianty
  **Karta 7Segment** i **Karta Siatka** z jedną stroną odpowiedzi, kolumnami
  A–D i kodowaniem indeksu/grupy.
- **Sprawdziany**: wybór testu i szablonu, uproszczony tryb arkuszy
  anonimowych, ręczna poprawa arkusza, poprawka dla uczniów poniżej progu.
  Nazwa domyślna to `Test poprawkowy - <oryginalny test>`, a poprawka korzysta
  z osobnego zbioru poprawkowego, nie z kopii oryginału.
- **Eksport**: dwa osobne pliki PDF (pytania i karty odpowiedzi) oraz CSV są
  zapisywane przez systemowy dialog plików, a nie tylko otwierane przez backend.
  „Otwórz pytania/odpowiedzi/CSV” otwiera wybrany plik w aplikacji systemowej.
- **Ustawienia**: prowadzący (dodawany do nagłówka PDF i widoku sprawdzianu),
  próg zdawalności oraz edytowalna skala ocen procentowych.
