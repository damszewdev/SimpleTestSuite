# SimpleTestSuite

A local-first multiple-choice test suite: build a question bank, print Typst
exam PDFs with shuffled variants, scan the answer sheets, and grade them on your
own machine.

SimpleTestSuite is a from-scratch rewrite of the workflow popularised by
[Auto Multiple Choice](https://gitlab.com/auto-multiple-choice/auto-multiple-choice),
with a smaller GUI, Typst instead of LaTeX, and an OMR reader that understands
the sheets it prints.

> Status: **0.6.0 alpha**. Linux desktop and Android scanner. Polish web UI. Local Python builds and a portable AppImage.
> The core workflow works end to end; accounts, migrations and Windows/macOS
> packaging are not there yet.

**[Download the latest AppImage or Android APK](https://github.com/damszewdev/SimpleTestSuite/releases/latest)**
· [`docs/APPIMAGE.md`](docs/APPIMAGE.md)

## What works

- **Question bank** — Typst markup, single or multiple correct answers,
  categories, tags, difficulty, points, explanations, CSV import/export.
- **Student roster** — groups, external IDs, CSV import/export.
- **Typst templates** — JSON layout model, built-in `Default` template, and a
  simple visual editor with live test-page and answer-sheet previews.
- **Exams and sessions** — pick questions, shuffle questions/answers, print
  variants, create one copy per student, deterministic seeds. Wrong answers
  deduct `negative_points`; the total is floored at zero.
- **Printable PDFs** — per-copy QR code, four ArUco corner markers, absolute
  millimetre bubble geometry.
- **OMR** — reads PDFs or phone photos, corrects perspective with the ArUco
  markers, decodes the copy QR, samples the bubbles, and grades against the
  per-copy answer key.
- **Group sets** — one answer order per class group, evenly assigned variants,
  anonymous question cards and named answer sheets with student ID and group.
- **Scan review** — every answer-sheet page that was read is stored as a warped
  image beside its detected answers; a teacher can correct marks manually and
  the correction is audited.
- **Results** — per-question breakdown, CSV export, re-grading, and retakes with
  fresh copy codes.
- **Local data** — one SQLite file, backup and restore from the UI or CLI.
- **Tauri desktop app** — a native window around the local UI, with a bundled
  Python backend, native file pickers and xdg-open for PDFs.
- **Portable AppImage** — Python, Typst, OpenCV, templates and web assets in one
  file, built with quick-sharun/Anylinux-AppImages.
- **Android scanner** — a CameraX app in [`android/`](android/) that lists
  sessions, photographs answer sheets and uploads them straight to the running
  desktop server. A phone-friendly browser page is at `/mobile`.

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
pip install -e ".[dev]"

sts init          # create the database and built-in template
sts demo          # optional: 20 questions, 8 students, one ready session
sts serve --open  # http://127.0.0.1:8766/
```

The server binds to loopback by default. All state lives under
`~/.local/share/simpletestsuite` (override with `STS_DATA_DIR`).

### First real workflow

1. **Questions** → add or import a CSV.
2. **Students** → add a group, or import `external_id,first_name,last_name,email,group`.
3. **Exams** → choose questions, a template, variants and shuffle settings.
4. **Sessions** → create a session for a group; one copy per active student.
5. **Build PDF** → download `session-<id>.pdf` and print it.  In group mode,
   `Karty pytań` are anonymous and `Arkusze odpowiedzi` are named.
6. **Scan** → upload a PDF or a photo of each answer sheet.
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
    { "type": "answer_sheet", "columns": 4, "bubble_radius_mm": 1.9 },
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

`android/` is a Jetpack Compose + CameraX app for fast phone scanning:

- pick a session from the desktop database,
- live camera preview with a sheet frame, torch, front/back switch and tap to
  focus,
- the photo is uploaded to `/api/sessions/{id}/scan` immediately and the page
  summary (matched / manual / unknown / errors) is shown,
- gallery fallback when camera permission is denied,
- server address and last session are remembered.

The desktop server listens on the LAN so the phone can reach it. The Tauri app
does this by default; `STS_LAN=0` keeps it loopback-only. A plain
`sts serve --lan` does the same. There is no login, so only use it on a trusted
home or school network. If the phone cannot connect, allow the app or its port
through the computer's firewall. Open **Ustawienia → Skanowanie telefonem** on
the computer to see the address and QR code, or use the browser page at
`/mobile`.

Build the debug APK with Podman/Docker (no Android Studio needed):

```sh
./scripts/build-android-apk.sh
# dist-android/SimpleTestSuite-0.6.0-debug.apk
```

Or open `android/` in Android Studio and run the `app` configuration. The
Gradle wrapper is committed. GitHub Actions builds, tests and lints the APK on
every change under `android/` and attaches it to tagged releases. See
[`android/README.md`](android/README.md) for details.

The debug APK is signed with a committed public test key, so local and CI builds
can update each other. It installs on a test phone but is not suitable for Play
Store distribution.

## Development

```sh
source .venv/bin/activate
pip install -e ".[dev]"
pytest -q
```

The test suite covers the domain model, services, CSV import/export, layout
geometry, Typst rendering, synthetic OMR (including a perspective warp), grading,
scan review/manual correction, retakes, the web workflow, and SQLite
backup/restore.

Layout:

```text
src/simpletestsuite/
  models.py, db.py, config.py, seed.py, cli.py
  services/     questions, students, imports, exams, sessions, scans, omr,
                grading, templates, backup
  typst/        layout.py (geometry), render.py (Typst source + compile)
  web/          FastAPI app, routes, Jinja templates, static CSS/JS
  builtin_templates/default.json
tests/
android/
docs/
```

## Tauri desktop

The primary desktop build is a Tauri v2 shell.  It starts the bundled Python
backend on a free loopback port, opens the existing Polish web UI in a native
window, and stops the backend when the window closes.  Every generated file
(PDF, CSV export, CSV example, results CSV, SQLite backup, template preview,
scan image) has an `Otwórz` action that uses `xdg-open`; download links remain
available.  The backend also listens on the local network so the phone scanner
can upload photos; set `STS_LAN=0` to keep it loopback-only.

```sh
./scripts/build-tauri-appimage.sh
./scripts/smoke-test-tauri-appimage.sh dist-tauri/SimpleTestSuite-Tauri-x86_64.AppImage
```

The Tauri AppImage is built in an Arch container with WebKitGTK 4.1 and
quick-sharun; it bundles WebKit, GTK, Python and the application.  It is larger
than the pure-Python AppImage (about 186 MiB) but needs no WebKit on the host.

## Python AppImage

The lightweight local-web build uses
[quick-sharun](https://github.com/pkgforge-dev/Anylinux-AppImages) inside an Arch
container. It bundles Python, FastAPI, Typst, OpenCV, SQLite, the web assets and
the built-in templates.

```sh
./scripts/build-appimage.sh
./scripts/smoke-test-appimage.sh dist-appimage/SimpleTestSuite-x86_64.AppImage
./scripts/verify-appimage.sh dist-appimage/SimpleTestSuite-x86_64.AppImage
```

The full verification runs `init`, `demo`, PDF build, a synthetic scan, grading,
the web UI, the review page, a manual correction and CSV export against the
AppImage itself. A successful run ends with `APPIMAGE E2E PASSED`. The current
x86_64 image is about 98 MiB and needs no FUSE (`APPIMAGE_EXTRACT_AND_RUN=1` is
supported). See [`docs/APPIMAGE.md`](docs/APPIMAGE.md).

## Linux builds

Local Python builds remain available:

```sh
python -m build            # wheel + sdist in dist/
pip install dist/*.whl
```

AppImage releases are still built locally with the scripts above. GitHub Actions
covers the Android APK (`android.yml`).

## License

GPL-3.0-or-later. See [LICENSE](LICENSE).
