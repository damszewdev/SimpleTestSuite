# Struktura projektu — przegląd i propozycja uproszczenia

Stan: 0.9.0 alpha, grudzień 2026. Dokument opisuje obecny stan, granice
odpowiedzialności, wykonane rozdzielenie CLI/frontendów oraz rekomendację
docelowego frontendu.

## 0. Stan po wdrożeniu

Refaktor z tego dokumentu został wykonany:

- kod podzielono na `core/`, `api/` i `apps/{web,qt,kirigami}`,
- kanoniczne API to `/api/v1`; `/api/health` zostało dla launcherów,
- `routes/` w API podzielono domenowo, a serializatory są w
  `api/serializers.py`,
- `native.py` i stare `/api` zostały usunięte,
- NSH, GPUI Kit i ich skrypty/buildy wycofano z głównej gałęzi,
- CLI nie zawiera `qt`; jest osobny entry point `sts-qt`,
- zależności podzielono na bazę, `[server]`, `[qt]`, `[dev]`,
- Android i eksperymentalne Kirigami pozostały.

Nadal otwarte: Alembic, opcjonalny moduł demo poza rdzeniem, stopniowe
przepisanie formularzy web na `/api/v1` oraz test zgodności kontraktu Android
z geometrią.

## 1. Co było w repozytorium przed refaktorem

```text
src/simpletestsuite/
  config.py, db.py, models.py, app_settings.py, seed.py
  services/                 # logika domenowa + OMR, import/eksport, sync, retake
  typst/                    # model layoutu, geometria arkuszy, render PDF
  web/
    app.py                  # FastAPI factory
    routes/                 # HTML, /api i /api/native
    templates/, static/     # frontend webowy (Jinja + vanilla JS)
  qt/                       # pełny desktop PySide6 (Qt Widgets)
  kirigami/                 # eksperymentalny prototyp QML/Kirigami
  cli.py                    # polecenia `sts`
desktop/                    # NSH TSX (GPUI), osobny host
desktop-gpui-kit/           # GPUI Kit JS, osobny host
android/                    # samodzielny skaner Compose + CameraX + OpenCV
packaging/, scripts/, docs/, tests/
```

Liczby (przybliżone, bez artefaktów):

- rdzeń + usługi + Typst: ~4 tys. linii Pythona,
- `web/`: ~2,8 tys. linii route'ów + szablony/static,
- `qt/`: ~3,6 tys. linii,
- `kirigami/`: ~0,6 tys. linii QML/Pythona,
- `desktop/App.tsx`: ~1,5 tys. linii,
- `desktop-gpui-kit/main.js`: ~0,7 tys. linii,
- `android/`: osobny projekt Gradle (~434 MB z artefaktami),
- cztery desktopowe wydania (NSH, GPUI Kit, Qt, Kirigami) i web,
- testy: 30 plików, głównie domena/API; UI ma tylko testy obecności/smoke.

## 2. Główne problemy strukturalne

1. **Cztery desktopowe frontendy dla jednego produktu.** NSH, GPUI Kit, Qt i
   Kirigami mają różny poziom funkcji i własne buildy. Tylko Qt ma pełną
   zgodność funkcjonalną; Kirigami jest read-first, GPUI Kit nie ma natywnego
   wyboru plików, a NSH wymaga zewnętrznego hosta.
2. **Trzy sposoby rozmowy z backendem.** `/api` (skrypty/Android), `/api/native`
   (desktop) i formularze HTML (web) mają osobne walidacje i serializatory.
   Przykładowo `_question`, `_exam`, `_session_summary` w `native.py` oraz
   `question_to_dict`/`session_summary` w `services`/`api.py` opisują te same
   dane w kilku miejscach.
3. **Monolityczne moduły transportowe.** `web/routes/native.py` ma ~1000 linii i
   łączy wszystkie domeny, eksporty, OAuth, podglądy Typst i otwieranie plików.
   Podobnie `services/sessions.py`, `services/scans.py` i `typst/render.py`
   łączą kilka odpowiedzialności.
4. **Zależności frontendów w głównym pakiecie.** `web`, `qt` i `kirigami` leżą
   w tym samym pakiecie `simpletestsuite`; opcjonalny PySide6 jest potrzebny
   tylko przez `qt`, a systemowe Qt/Kirigami tylko przez `kirigami`. CLI nie
   powinno znać żadnego z nich.
5. **Stare i nowe wersje obok siebie.** README i `docs/ARCHITECTURE.md` opisują
   NSH/GPUI z czasów, gdy był to główny desktop, a jednocześnie istnieją Qt,
   Kirigami, GPUI Kit i Android. Dokumentacja i `Makefile` mają osobne ścieżki
   dla każdego wariantu.
6. **Brak jednej granicy aplikacyjnej.** Część logiki (np. otwieranie plików,
   format odpowiedzi, ustawienia) żyje w route'ach zamiast w usługach albo w
   jednym schemacie API.
7. **Brak migracji** (planowany Alembic), co utrudnia zmiany modelu niezależnie
   od struktury frontendów.

## 3. Wykonane rozdzielenie CLI od frontendów

W tym kroku:

- `qt` zniknął z parsera `sts`; CLI nie importuje już `simpletestsuite.qt`;
- uruchamianie desktopu Qt ma osobny entry point `sts-qt`
  (`simpletestsuite.qt.app:main`) — nadal instalowany tylko z extra `[qt]`;
- wspólny `Backend` i klient HTTP zostali przeniesieni z `qt/backend.py` do
  `simpletestsuite/backend.py`; Qt i Kirigami importują go z tamtego miejsca;
- `sts serve` pozostało świadomie, bo jest serwerem lokalnym używanym przez
  AppImage (sidecar backendu) i webowy interfejs; nie jest komendą GUI.

To jest minimalny, bezpieczny krok: `sts` obsługuje dziś inicjalizację, demo,
build PDF, skan, backup/restore i serwer, a GUI jest uruchamiane osobnymi
entry pointami.

## 4. Proponowana struktura docelowa

```text
src/simpletestsuite/
  core/
    config.py, db.py, models.py, app_settings.py
    services/                  # czysta logika domenowa
    typst/                     # layout + render
  api/
    app.py                     # FastAPI, jeden prefiks /api/v1
    schemas.py                 # Pydantic request/response (jedno źródło prawdy)
    routes/                    # questions, students, exams, sessions, templates, sync, system
  cli/
    __main__.py                # tylko komendy headless
  apps/
    web/                       # Jinja/static albo SPA korzystające z /api/v1
    qt/                        # jedyny pełny desktop (Qt Widgets)
    kirigami/                  # opcjonalny eksperyment, poza domyślnym buildem
android/                       # osobny projekt, wspólny kontrakt JSON + geometria
```

Zasady:

- `core` nie importuje FastAPI, Jinja, PySide6 ani QML;
- `api` jest jedynym miejscem, które tłumaczy domenę na JSON i statusy HTTP;
- `cli` importuje `core` (i ewentualnie `api` tylko do `serve`), nigdy `apps`;
- `apps/*` mogą zależeć od `api`/`core`, ale nie odwrotnie;
- opcjonalne zależności są w extra: `[server]` (FastAPI, Uvicorn, Jinja,
  multipart), `[qt]` (PySide6), `[dev]`; bazowy `pip install` wystarcza do
  komend headless;
- `[project.scripts]`: `sts`, `sts-qt` (opcjonalnie `sts-web`/`sts-serve`).

Dodatkowe cięcia:

1. **Jedno API** — połączyć `/api` i `/api/native` w `/api/v1`, przenieść
   serializatory do `api/schemas.py`, zostawić `web` jako klienta tego API
   (lub świadomie utrzymać server-side forms, ale bez trzeciego zestawu
   kontraktów). `native.py` podzielić na route'y domenowe i usunąć z niego
   logikę plików/OAuth.
2. **Jeden główny desktop** — zostawić Qt; NSH, GPUI Kit i Kirigami przenieść
   do katalogu `experiments/` lub usunąć z głównej gałęzi.
3. **Jedna ścieżka pakowania na frontend** — wspólny `packaging/` i skrypty
   build/smoke tylko dla wspieranych aplikacji.
4. **Demo poza rdzeniem** — `seed.py` traktować jako opcjonalne dane
   developerskie (`simpletestsuite.demo`), nie część instalacji produkcyjnej.
5. **Migrations first** — Alembic przed dalszym rozrostem modelu.
6. **Wspólny kontrakt Android/desktop** — wersjonowany JSON (już jest
   `mobile-key.json`) i test zgodności geometrii, zamiast polegać na zbieżności
   kodu Kotlin/Python.

## 5. Który frontend wybrać

Kryteria: zgodność funkcji, koszt utrzymania, natywne pliki/druk, pakowanie,
cross-platform, dostępność i ryzyko.

| Frontend | Zgodność | Pakowanie | Natywne pliki/druk | Ryzyko | Werdykt |
| --- | --- | --- | --- | --- | --- |
| **Qt Widgets / PySide6** | pełna (skan, PDF/CSV, review, retake, ustawienia) | AppImage ~200 MB, stabilny | tak, XDG portal | średnie (monolityczny kod Qt) | **główny desktop** |
| Web (FastAPI + Jinja/JS) | wysoka, ale ograniczone pliki/druk | brak, przeglądarka | przez upload/download | niskie | **drugi, opcjonalny** |
| Kirigami/QML | prototyp read-first | wymaga Qt 6.11/Kirigami, duży AppImage | dobre na KDE | wysokie | eksperyment / potem ewentualnie KDE |
| NSH/GPUI | częściowa, zależny host | osobny host + backend | ograniczone | wysokie | wycofać |
| GPUI Kit | brak natywnego pickera | osobny host + backend | ograniczone | wysokie | wycofać |
| Tauri/Electron | zależny od web UI | WebView | przez web | średnie | tylko jeśli no-WebView nie jest wymogiem |
| Android Compose | osobny skaner offline | APK | aparat | średnie | zostawić jako osobny produkt |

### Rekomendacja

**Głównym frontendem powinien pozostać Qt Widgets (PySide6).** To jedyny
interfejs, który ma pełny workflow nauczyciela: wybór plików przez XDG portal,
zapis i otwieranie PDF/CSV, podglądy Typst, skan, ręczna poprawa, retake i
ustawienia. Jest pisany w tym samym języku co backend, działa in-process i ma
sensowny rozmiar AppImage.

**Web UI warto zostawić jako drugi, opcjonalny interfejs** do pracy w
przeglądarce/na innym komputerze, ale nie powinien wymuszać utrzymywania
równoległego pełnego API i formularzy dla każdej funkcji. Jeśli priorytetem jest
maksymalne uproszczenie, wersja web powinna być ograniczona do podglądu i
podstawowej edycji, albo docelowo korzystać z tego samego `/api/v1`.

**Kirigami nie jest dobrym wyborem na teraz** jako główny frontend: wymaga
systemowego Qt/Kirigami w wersji 6.11, ma problem z pakowaniem i jest
read-first. Ma sens tylko wtedy, gdy celem jest aplikacja KDE/Plasma lub
urządzenia dotykowe. **NSH i GPUI Kit** należy wycofać z głównej gałęzi —
generują koszt bez przewagi funkcjonalnej. **Android** zostaje jako osobny
skaner offline.
