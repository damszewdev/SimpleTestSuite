# SimpleTestSuite

A local-first multiple-choice test suite: build a question bank, print Typst
exam PDFs with shuffled variants, scan the answer sheets, and grade them on your
own machine.

SimpleTestSuite is a from-scratch rewrite of the workflow popularised by
[Auto Multiple Choice](https://gitlab.com/auto-multiple-choice/auto-multiple-choice),
with a smaller GUI, Typst instead of LaTeX, and an OMR reader that understands
the sheets it prints.

> Status: **0.9.0 alpha**. Native Qt/PySide6 Linux desktop, Polish web UI and a standalone Android scanner. Local Python builds and AppImages.
> The core workflow works end to end; accounts, migrations and Windows/macOS
> packaging are not there yet.

**[Download the latest AppImage or Android APK](https://github.com/damszewdev/SimpleTestSuite/releases/latest)**
· [`docs/QT.md`](docs/QT.md)

## What works

- **Question bank** — Typst markup, single or multiple correct answers derived
  from the marked options, category and topic pills, difficulty, points,
  explanations, CSV import/export.
- **Student roster** — hierarchical groups (kierunek → year → lecture →
  exercise → practical), index numbers, CSV import/export.
- **Typst templates** — nine monochrome-first built-in styles with different
  question layouts (one/two columns, font sizes, fonts and spacing), create,
  duplicate, JSON import/export, and an editor whose test and answer-sheet
  previews refresh automatically while you type.
- **Exams and sessions** — search/filter questions by category and topic, pick
  X random questions, shuffle questions/answers, print variants, create one copy
  per student, deterministic seeds. Optional “1 question = 1 point” override.
  Wrong answers deduct `negative_points`; the total is floored at zero.
- **Printable PDFs** — two separate print files per session: question sheets
  and answer cards, each with per-copy QR / ArUco markers and absolute
  millimetre geometry. Question PDFs pad odd-page copies with a true blank page
  (no footer) so duplex printing starts every copy on a fresh sheet.
- **OMR** — reads PDFs or phone photos, corrects perspective with the ArUco
  markers, decodes the copy QR, samples the bubbles, and grades against the
  per-copy answer key.
- **Group sets** — hierarchical groups, one answer version per selected group
  (including its subgroups), anonymous question cards, and anonymous answer
  sheets where OpenCV reads the filled index and group number.
- **Scan review** — every answer-sheet page that was read is stored as a warped
  image beside its detected answers; a teacher can correct marks manually and
  the correction is audited.
- **Results** — per-question breakdown, CSV export with index/group fallback for
  anonymous sheets, re-grading, and retakes with fresh copy codes.
- **Local data** — one SQLite file, backup and restore from the UI or CLI.
- **Encrypted Google Drive sync** — answer keys travel to the Android scanner
  and scan results come back, encrypted with a passphrase before upload; see
  [`docs/SYNC.md`](docs/SYNC.md).
- **Optional Supabase cloud** — one private encrypted snapshot per Supabase
  user (Auth + RLS + client-side AES-256-GCM) for central backup while local
  SQLite keeps working offline; see [`docs/SUPABASE.md`](docs/SUPABASE.md).
- **Dark mode** — a persisted light/dark switch in the web UI and in the Android
  app.
- **Native Qt desktop** — the primary desktop frontend, built with PySide6
  widgets (no WebView); it shares the same local database and can be packaged
  as an AppImage.
- **Experimental Kirigami/QML port** — a read-first Qt Quick proof of concept;
  see [`docs/KIRIGAMI.md`](docs/KIRIGAMI.md).
- **Web UI** — the local Polish web interface served by the same backend.
- **Android scanner** — a standalone CameraX/OpenCV app in [`android/`](android/)
  that imports a test key, scans sheets, grades offline and exports CSV.

| Dashboard | Layout editor |
| --- | --- |
| ![Dashboard](docs/images/ui-dashboard.png) | ![Layout editor](docs/images/ui-editor.png) |

| Scan review | Results |
| --- | --- |
| ![Scan review](docs/images/ui-review.png) | ![Results](docs/images/ui-results.png) |

| Printed test page | Printed answer sheet |
| --- | --- |
| ![Test page](docs/images/test-page.png) | ![Answer sheet](docs/images/answer-sheet.png) |

## Quick start

Requires Python 3.11+ and a Linux desktop. Typst is compiled in-process by the
`typst` Python wheel, so there is no separate Typst binary to install.

```sh
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev,server]"

sts init          # create the database and built-in templates
sts demo          # optional: 20 questions, 8 students, one ready session
sts serve --open  # http://127.0.0.1:8766/
```

The server binds to loopback by default. All state lives under
`~/.local/share/simpletestsuite` (override with `STS_DATA_DIR`).

### First real workflow

1. **Questions** → add or import a CSV.
2. **Students** → fill the five group levels (kierunek → year → lecture →
   exercise → practical), or import `external_id,first_name,last_name,email,group`.
3. **Exams** → filter by category/topic, pick random questions if you want, choose
   a template, variants and shuffle settings. You can force 1 point per question.
4. **Sessions** → create a session for a group (subgroups are included); one copy
   per active student. Set “anonymous sheets” to print N sheets where students
   fill their index and group number.
5. **Build PDF** → download two files: `session-<id>-questions.pdf` and
   `session-<id>-answer-sheets.pdf`, then print them (duplex-friendly question
   pages are padded per copy). A session can also use anonymous question cards.
6. **Scan** → upload a PDF or a photo of each answer sheet. OpenCV reads the QR,
   answers and, on anonymous sheets, the filled index/group digits.
7. **Results** → review scores and per-question marks, open a copy to inspect the
   warped scan and correct marks, then export CSV.
8. **Retake** → duplicate the session; new codes and seeds are generated.

The demo data includes two sessions: an empty one and a **pre-filled** one with
correct, partial, blank and manually corrected copies plus a stored scan image,
so every screen can be checked without scanning anything first.

## How it works

```text
Question bank ─┐
Student roster ─┼─> Exam ─> Session ─> Copy rows (code, seed, key)
Template ───────┘                              │
                                               v
                              Typst source + spec.json + ArUco + QR
                                               │
                                               v
                                        printable PDF
                                               │
                                      print, fill, scan
                                               │
                                               v
                        ArUco homography -> QR copy code -> bubbles
                                               │
                                               v
                                     Result -> grades -> CSV
```

The answer-sheet geometry is defined exactly once in
`typst/layout.py::answer_sheet_geometry`. The renderer prints those coordinates
and the OMR reader samples the same coordinates, so print and scan cannot drift
apart.

## Templates

A template is a JSON document with page, theme and block settings. The editor
writes the same JSON; advanced users can edit it directly.

```json
{
  "page": { "size": "a4", "orientation": "portrait", "margin_mm": 15 },
  "theme": { "font": "Libertinus Serif", "font_size_pt": 10, "accent": "#1f4e79" },
  "blocks": [
    { "type": "header", "title": "{exam_title}", "subtitle": "{session_name} · {date}" },
    { "type": "student_info", "fields": ["name", "group", "code"] },
    { "type": "instructions", "text": "Fill one bubble per question." },
    { "type": "questions", "columns": 1, "show_points": true },
    {
      "type": "answer_sheet",
      "style": "grid",
      "header_style": "boxes",
      "identity_style": "segments",
      "group_letters": true,
      "student_id_digits": 6
    },
    { "type": "footer", "text": "{exam_title} · page {page}" }
  ]
}
```

Question text is **Typst markup**, not LaTeX: write math as `$x^2 + 2 a b$`,
not `$x^2 + 2ab$` (Typst reads `ab` as one identifier). See
[`docs/TEMPLATE_FORMAT.md`](docs/TEMPLATE_FORMAT.md).

For full control, the editor also accepts a **raw Typst override**: a complete
document that reads `spec.json`, with the marker and QR assets already in the
build directory. Leave it empty to use the visual editor.

## OMR notes

- The printed sheet has four ArUco markers (`DICT_4X4_50`, IDs 0–3) and a QR
  code containing the copy code.
- Scans are rendered at `STS_OMR_DPI` (default 200).
- Marker centres build a homography to the millimetre coordinate system; the
  page is warped, the QR is decoded, and each bubble is sampled.
- A filled bubble reads at ~0.9–1.0 fill; an empty one with a printed letter is
  ~0.02–0.05. Double marks are reported as multiple selections and graded wrong
  unless the question allows multiple answers.
- If the corner markers are missing, the page is reported as an error instead of
  guessing.

## CLI

```sh
sts init
sts demo [--force]
sts serve [--host 127.0.0.1] [--port 8766] [--open]
sts build <session-id>
sts scan <session-id> scan1.pdf photo.jpg [--no-grade]
sts backup ~/backups/simpletestsuite.sqlite3
sts restore ~/backups/simpletestsuite.sqlite3
```

## Android scanner

`android/` is a **standalone** Jetpack Compose + CameraX app. It does not talk to
the desktop server:

1. On the computer open a session and click **Klucz do telefonu**. The desktop
   exports a JSON file with the sheet geometry, copy codes, students and answer
   keys.
2. Transfer the file to the phone (cable, cloud drive or e-mail) and import it
   in the app.
3. Scan sheets with the camera. OpenCV runs on the phone: it finds the four
   ArUco markers, warps the photo, reads the QR copy code, samples the answer
   bubbles and, for anonymous sheets, reads the filled index and group digits.
4. The app grades the sheet locally, keeps the results and exports a CSV file
   through the Android file picker.

The app keeps **many imported keys**: the home screen lists them with their
session, date, group and scan progress; each key has its own **Skanuj** and
**Wyniki** actions and its own results file. A key can be replaced or deleted
independently. The scanner also has a live camera preview with a sheet frame,
torch, front/back switch and tap-to-focus, a dark-mode switch, a gallery
fallback, overwrite protection for a sheet scanned twice, per-question details
and a missing-sheets list. Everything works offline.

The Android scanner stays on Gradle: CameraX + OpenCV keeps the live preview and on-device OMR. Build the debug APK with Podman/Docker (no Android Studio needed):

```sh
./scripts/build-android-apk.sh
# dist-android/SimpleTestSuite-0.9.0-debug.apk
```

Or open `android/` in Android Studio and run the `app` configuration. The
Gradle wrapper is committed. GitHub Actions builds, tests and lints the APK on
every change under `android/` and attaches it to tagged releases. See
[`android/README.md`](android/README.md) for details.

The APK is about 88 MiB because it bundles OpenCV for arm64 phones and x86_64
emulators. It is signed with a committed public test key, so local and CI builds
can update each other. It installs on a test phone but is not suitable for Play
Store distribution.

## Development

```sh
source .venv/bin/activate
pip install -e ".[dev,server]"
pytest -q
```

The test suite covers the domain model, services, CSV import/export, layout
geometry, Typst rendering, synthetic OMR (including a perspective warp), grading,
scan review/manual correction, retakes, the web workflow, and SQLite
backup/restore.

`make e2e` runs the end-to-end workflow from roster and question creation
(math, symbols, images) through exam/session build, filled scans with different
scores, retake exams and anonymous answer sheets. GitHub Actions
(`.github/workflows/ci.yml`) runs lint, the full pytest matrix, this workflow
test with uploaded PDF/PNG/CSV artifacts, and builds the wheel, sdist and
standalone backend for releases.

Layout:

```text
src/simpletestsuite/
  core/                 config, db, models, services, Typst, seed, errors
  api/                  canonical /api/v1 FastAPI app and domain routes
  apps/
    web/                Jinja templates, static CSS/JS and HTML routes
    qt/                 PySide6 desktop frontend (`sts-qt`)
    kirigami/           experimental QML/Kirigami prototype
  cli.py                headless `sts` commands
  backend.py            in-process backend for desktop apps
  builtin_templates/*.json
tests/
android/                native Compose/CameraX/OpenCV scanner
packaging/backend/      PyInstaller entry point for the backend
packaging/qt/           PyInstaller entry point for Qt
packaging/android/      Android SDK container build
```

## Desktop frontends

The primary desktop frontend is **Qt/PySide6** (`src/simpletestsuite/apps/qt`).
It uses native Qt widgets (no WebView) and the same Python backend as the web UI.

```sh
./scripts/build-qt-appimage.sh
./scripts/smoke-test-qt-appimage.sh dist-qt/SimpleTestSuite-Qt-x86_64.AppImage
```

From a source checkout:

```sh
pip install -e ".[dev,qt]"
sts-qt
```

The **Kirigami/QML** port is an experimental read-first frontend. It requires
system Qt 6.11/Kirigami (a Distrobox container named `opencode` is provided):

```sh
./scripts/setup-kirigami-distrobox.sh
./scripts/run-kirigami.sh
./scripts/build-kirigami-appimage.sh
```

The browser UI is served by `sts serve` (or `python -m simpletestsuite serve`).
The old NSH/GPUI and GPUI Kit frontends were retired to keep one maintained
desktop path. `APPIMAGE_EXTRACT_AND_RUN=1` works without FUSE.
## Linux builds

Local Python builds remain available:

```sh
python -m build            # wheel + sdist in dist/
pip install dist/*.whl
```

Install extras by role: `[server]` for the FastAPI/web backend, `[qt]` for the
native desktop, and `[dev]` for tests and PyInstaller. `sts` itself only needs
the base package; `sts serve` needs `[server]`.

AppImage releases are still built locally with the scripts above. GitHub Actions
covers the Android APK (`android.yml`).

## License

GPL-3.0-or-later. See [LICENSE](LICENSE).
