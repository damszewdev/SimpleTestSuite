# Architecture

SimpleTestSuite is a local-first multiple-choice test suite. It stores a question
bank and student roster, builds per-student exam PDFs from JSON layout templates,
and grades scanned answer sheets with optical mark recognition (OMR).

- Language: Python 3.11+ (`pyproject.toml`)
- License: GPL-3.0-or-later
- Platform: Linux desktop + a standalone Android CameraX/OpenCV scanner
- Storage: one SQLite file under `STS_DATA_DIR`
- Sync: encrypted files in the Google Drive `appDataFolder`, shared by the
  desktop and Android OAuth clients in one Google Cloud project
- Rendering: the `typst` Python wheel compiles in-process
- UI: FastAPI + Jinja + a small vanilla-JS layer, bound to loopback
- Desktop UI: native NSH TSX screens on GPUI over the local JSON API

## Runtime topology

```text
Browser (localhost:8766)      NSH GPUI desktop (native)
        |                              |
        +--------------+---------------+
                       v
FastAPI app (web/app.py)
        |
        +--> services/          business logic
        |       |
        |       +--> SQLAlchemy 2 --> SQLite
        |       +--> typst wheel  --> PDF
        |       +--> OpenCV       --> ArUco + bubble + index sampling
        |       +--> segno        --> copy QR
        |
        +--> data_dir/
                 simpletestsuite.sqlite3
                 uploads/
                 builds/
```

No queue, container, remote service or authentication. The server binds to
`127.0.0.1` by default. The Android app is offline: the desktop exports a JSON
key (`/sessions/{id}/mobile-key.json`), the phone imports it and runs OMR,
grading and CSV export on device. No photo ever leaves the phone. Anonymous
answer sheets use printed index/group digit grids; the desktop reader and the
Android key both carry that geometry.

## Repository layout

```text
src/simpletestsuite/
  config.py          Settings, paths, env overrides
  db.py              engine, session factory, SQLite PRAGMAs
  models.py          domain schema
  seed.py            deterministic demo data
  cli.py             headless sts entry point (no GUI imports)
  backend.py         in-process backend + loopback HTTP client for desktop apps
  services/
    questions.py     question CRUD + validation
    students.py      roster CRUD, hierarchical group paths
    imports.py       CSV import/export + ImportReport
    exams.py         exam CRUD, ordered questions
    sessions.py      copies, build, grade
    scans.py         attach OMR pages to copies, save warped images
    review.py        latest scan, manual answer parsing, audited re-grade
    retake.py        duplicate a session with fresh codes/seeds
    omr.py           marker/QR/bubble reader
    grading.py       pure grading + Result update
    templates.py     template CRUD + built-in seeding
    backup.py        SQLite backup/restore
  typst/
    layout.py        Pydantic layout + answer-sheet geometry
    render.py        copy specs, Typst source, PDF, PNG preview
  qt/                native PySide6 desktop (sts-qt)
  kirigami/          experimental QML/Kirigami prototype
  web/
    app.py           application factory
    deps.py          DB session dependency
    templating.py    Jinja setup + flash redirect
    routes/          dashboard, questions, students, templates, exams,
                     sessions, settings, api
    templates/       Jinja pages
    static/          app.css, app.js
  builtin_templates/default.json
tests/               pytest suite
android/             standalone Compose + CameraX + OpenCV scanner
desktop/            NSH TSX native screens (GPUI + backend)
packaging/backend/  PyInstaller entry point for the bundled backend
packaging/android/  Android SDK container build script
scripts/             NSH AppImage/Android build, smoke and verification
docs/                architecture, template format, OMR, review, AppImage, roadmap
```

## Domain model

```text
Question 1---* Answer
    |
    | (ExamQuestion join: position, optional points override)
    |
Exam 1---* ExamQuestion *---1 Question
 |
 +---* Session 1---* Copy 1---0..1 Result
 |                    |
 |                    +---* Scan (copy_id nullable)
 +---* Scan
Template 1---* Exam (template_id nullable, ON DELETE SET NULL)
Student 1---* Copy (student_id nullable, ON DELETE SET NULL)
```

| Entity | Purpose | Notable fields |
| --- | --- | --- |
| `Question` | Bank item | `text` (Typst markup), `kind`, `category`, `tags` JSON, `difficulty`, `points`, `explanation` |
| `Answer` | Option | `text`, `is_correct`, `position`; unique `(question_id, position)` |
| `Student` | Roster entry | names, `external_id`, `group_name`, `active` |
| `Template` | Named layout | `layout` JSON, optional raw `typst_override`, `builtin` |
| `Exam` | Ordered question set | shuffle flags, `variants`, `negative_points`, `variant_mode`, `group_variants`, `separate_answer_sheet` |
| `ExamQuestion` | Join row | `position`, optional `points` override |
| `Session` | One administration | `session_date`, `group_name`, `status`, `notes` |
| `Copy` | One printed booklet | unique `code`, `seed`, `variant`, `key_data` JSON, `status`, `pdf_path` |
| `Scan` | One uploaded page | filename, page, status, message, `image_path` (file name under `uploads/scans/session-<id>/`) |
| `Result` | Grading outcome | `answers` JSON, `score`, `max_score`, `details` JSON, `manual` |

No migration tool yet: `db.create_all()` creates missing tables. Schema changes
during the alpha require a fresh development database; Alembic is a release
blocker.

## Data flow

```text
Question / Answer bank ---+
Student roster ------------+--> Exam (ordered ExamQuestion rows,
Template (layout JSON) ----+          shuffle flags, variants)
                                      |
                                      v
                                   Session
                                      |
                                      v
                        Copy rows (code, seed, variant)
                                      |
                                      v
                   typst/render.py :: build_copy_specs()
                   - seeded random.Random per copy
                   - optional shuffle of questions and answers
                   - per-copy key with rendered correct indices
                                      |
                                      v
                   typst/layout.py :: answer_sheet_geometry()
                   - absolute mm positions for markers, QR, labels, bubbles
                                      |
                                      v
             workdir: spec.json, main.typ, markers/*.png, qr/*.png
                                      |
                                      v
                   typst.compile() --> session-<id>.pdf
                                      |
                                      v
                            print, fill, scan
                                      |
                                      v
                   services/omr.py
                   - ArUco marker centres -> homography -> mm space
                   - QR decode -> Copy.code
                   - Otsu threshold -> per-bubble fill fraction
                                      |
                                      v
                   services/scans.py -> Scan rows + warped PNG -> Result
                                      |
                                      v
                   services/grading.py -> score + per-question details
                                      |
                                      v
                   services/review.py -> manual correction + audit
                   services/retake.py -> fresh session, codes and seeds
```

Group mode assigns one variant per student group (round-robin and stable),
so a whole group has the same answer order.  `separate_answer_sheet` renders
anonymous question cards for every variant plus named answer sheets for every
student.  `render_session` persists the returned key into `Copy.key_data` and the PDF path
into `Copy.pdf_path`. `scan_document` matches the QR code to a copy in the
session, stores the warped page name in `Scan.image_path`, stores the reading in
`Result.answers`, and grades immediately when the copy already has a key.

Grading: a correct set earns full points, a blank earns 0, a wrong set earns
`-Exam.negative_points`, and the report total is floored at zero. Manual
correction goes through `services/review.py`, sets `Result.manual`, and appends
to `Result.details["audit"]`. `services/retake.py` duplicates a session with
fresh codes and seeds.

## Rendering pipeline

`render_exam(exam, session, copies, layout, output_dir)`:

1. `build_copy_specs` validates the exam (questions exist, answers exist, at
   least one correct answer per question), seeds `random.Random(copy.seed or
   copy.id or 0)` per copy, shuffles according to the exam flags, and records the
   correct indices in the rendered option order.
2. `answer_sheet_geometry` validates that the layout has an answer-sheet block
   and that the grid fits the page. It returns millimetres for markers, labels,
   bubbles, QR and header.
3. `_write_assets` writes four ArUco marker PNGs (`DICT_4X4_50`, IDs 0–3) and one
   QR PNG per copy (`segno`, error level M, `micro=False`).
4. `spec.json` stores metadata, geometry and per-copy questions. `main.typ` is
   generated from the layout; question text is evaluated with `eval(..., mode:
   "markup")`, so it is Typst markup. A non-empty `Template.typst_override`
   replaces the generated source; it receives the same `spec.json` and assets.
5. `typst.compile` writes `session-<id>.pdf` and `render_preview_png` rasterises
   pages for the editor.

### Invariants

- Geometry lives in exactly one function, `answer_sheet_geometry`. Renderer and
  OMR must consume it. Do not recompute bubble positions elsewhere.
- The answer sheet is its own page with zero margin; positions are absolute
  millimetres.
- Marker IDs are fixed: 0 top-left, 1 top-right, 2 bottom-right, 3 bottom-left.
- Question count and maximum option count come from the exam.
- The QR payload is the exact `Copy.code`.
- The answer-sheet block always produces the final page of each copy.

## OMR pipeline

`services/omr.py`:

1. Rasterise PDF pages at `dpi` (default 200) with `pypdfium2`, or read an image.
2. Detect ArUco markers. Fewer than four is a hard error.
3. Build a homography from marker centres in the photo to marker centres in
   millimetre space, then warp to `8 px/mm`.
4. Decode the QR with `cv2.QRCodeDetector`; fall back to the original image.
5. Otsu-threshold the warped page and sample a disk of `0.72 * radius` at every
   bubble centre. Fill fraction ≥ 0.32 is a mark; 0.16–0.32 is ambiguous.
6. Group marks per question; `PageRead.answers` is `{"1": [0], ...}` using
   rendered option indices.

`services/scans.py` skips test pages in multi-page PDFs (no markers, no QR),
records error rows for failed single pages, and matches codes to copies.

## Web layer

| Prefix | Responsibility |
| --- | --- |
| `/` | dashboard and recent sessions |
| `/questions` | CRUD, search, CSV import/export |
| `/students` | CRUD, search, CSV import/export |
| `/templates` | list, duplicate, visual editor, live preview |
| `/exams` | question picker, shuffle/variant settings |
| `/sessions` | create, build PDF, scan upload, results, CSV, copy review, manual answers, retake |
| `/settings` | paths, SQLite backup/restore, demo data, Android scanner info, dark mode |
| `/api` | health, sessions, questions, results, multipart scan (scripts) |

All mutating routes call the services layer and commit or roll back per request.
The dependency `web.deps.get_db` yields one SQLAlchemy session per request.

## Storage and configuration

| Variable | Default | Used by |
| --- | --- | --- |
| `STS_DATA_DIR` | `~/.local/share/simpletestsuite` | DB, uploads, builds |
| `STS_HOST` | `127.0.0.1` | web server |
| `STS_PORT` | `8766` | web server |
| `STS_LOCALE` | `pl` | UI language (Polish; English is future work) |
| `STS_OMR_DPI` | `200` | scan rasterisation |

Derived paths: `simpletestsuite.sqlite3`, `uploads/`, `builds/`. SQLite uses
foreign keys, WAL (except in-memory) and `synchronous=NORMAL`.

## Known gaps

- No migrations; a fresh development database is still required after schema changes.
- Per-bubble confidence and an uncertain state are not shown in the review UI.
- No authentication. Local-only by design; do not expose the port publicly.
- `ThemeCfg.show_borders` is reserved, not read.
- Typst content is trusted; malformed markup produces a compile error, not a
  friendly field-level validation message.
- A raw `typst_override` must know the `spec.json` contract; the layout JSON is
  still validated and its geometry still computed, but the override controls the
  pages.
- Android has no manual correction UI yet; a wrong read is fixed by rescanning or editing the CSV.
- Android keeps Gradle: NSH standalone has no live camera preview, and CameraX/OpenCV already provide the scanner.
- No Windows/macOS packaging; CI currently builds only the Android APK.

See `docs/TEMPLATE_FORMAT.md`, `docs/OMR.md`, `docs/REVIEW.md` and
`docs/ROADMAP.md`.
