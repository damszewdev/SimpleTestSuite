# Roadmap

Status as of the 0.9.0 alpha. No dates are promised. Items are ordered by
dependency, not by appeal.

Legend: `[done]` exists and is exercised by tests, `[partial]` exists but is
incomplete, `[planned]` not written yet.

## Current state

| Area | State | Evidence |
| --- | --- | --- |
| Domain schema and SQLite engine | `[done]` | `models.py`, `db.py`, tests |
| Settings and data directory | `[done]` | `config.py` |
| Question bank + CSV | `[done]` | `services/questions.py`, `services/imports.py` |
| Student roster + CSV | `[done]` | `services/students.py` |
| Template layout + geometry | `[done]` | `typst/layout.py`, `tests/test_layout.py` |
| Typst rendering + PDF | `[done]` | `typst/render.py`, `tests/test_render.py` |
| Visual layout editor + raw Typst override | `[done]` | `/templates/{id}/editor`, live preview |
| Exams and sessions | `[done]` | `services/exams.py`, `services/sessions.py` |
| OMR reader | `[done]` | `services/omr.py`, synthetic and perspective tests |
| Grading | `[done]` | `services/grading.py`, per-question details |
| Local web UI | `[done]` | FastAPI routes and Jinja pages |
| CLI | `[done]` | `simpletestsuite/cli.py` |
| SQLite backup/restore | `[done]` | `services/backup.py` |
| Polish web UI | `[done]` | all templates, flash messages, demo content |
| Android scanner | `[done]` | standalone CameraX/OpenCV app, key export, CSV |
| Migrations | `[partial]` | idempotent column additions in `db.py`; no Alembic yet |
| CI and release packaging | `[partial]` | Android GitHub Actions; Qt/Kirigami AppImages built locally |
| Manual mark correction + scan review | `[done]` | `/sessions/{id}/copies/{id}`, audit, tests |
| Group variants + separate cards | `[done]` | `test_group_workflow.py`, question-cards PDF |
| Hierarchical groups | `[done]` | group paths, prefix filters, `test_exam_builder_changes.py` |
| Anonymous index/group bubbles | `[done]` | digit grids, OMR reading, student matching, `test_anonymous_sheet.py` |
| Template library | `[done]` | seven built-in JSON layouts |
| Dark mode | `[done]` | web toggle + Android switch |
| Qt desktop frontend | `[done]` | `apps/qt/`, shared in-process backend, Qt AppImage |
| Retake session | `[done]` | `services/retake.py`, `/sessions/{id}/duplicate` |

## M1. Trust the scan

The fastest way to lose a teacher's trust is a silent misread. The reader should
show its work.

Done:
- Warped answer-sheet image stored per scan (`Scan.image_path`).
- Review page with the image, per-question checkboxes, correct key and score.
- Manual correction with `Result.manual=True` and a cumulative audit in
  `Result.details["audit"]`; repeated saves append.
- Retake sessions with fresh copy codes and seeds.

Still open:
- Per-bubble confidence and an "uncertain" state that cannot be graded silently.
- A review queue for unknown QR codes and unmatched students.
- Calibration for pencil, copier and phone-camera scans.

Acceptance: every graded copy can be traced to a page image and every uncertain
mark is visible.

## M2. Migrations and packaging

- Add Alembic, with a baseline for the 0.2 schema and tests that upgrade a
  populated database.
- Build a single-file Linux bundle (PyInstaller or AppImage) that includes the
  Typst wheel, OpenCV and the web assets.
- Add a `.desktop` file and an icon.
- Pin the supported Typst/OpenCV version floor and test it in a clean venv.
- CI on Linux: `pytest`, a render smoke test, and a wheel-content check.

Acceptance: a fresh machine can install the bundle, run `sts serve`, and open the
UI without a Python toolchain.

## M3. Classroom workflow

- Print multiple copies per page (2-up/4-up) with a cut line.
- Answer-sheet-only PDFs for schools that print the test separately.
- Export a printable results report, not only CSV.
- Question bank filters by category/tag/difficulty when composing an exam.
- Duplicate a session with fresh seeds for a retake.
- Import/export a whole exam (questions + template) as a portable JSON file.

## M4. Internationalisation and accessibility

- Polish UI is shipped. Extract strings into a locale layer and add English.
- Locale-aware dates and number formatting.
- Keyboard-only workflow for the question editor and layout editor.
- Focus management for flash messages and dialogs.
- Contrast and reduced-motion audit.

## M5. Android

Done:
- Standalone app: no server, no network permission.
- Key export from the desktop session (`mobile-key.json`) with geometry,
  students and per-copy answer keys.
- On-device OpenCV OMR: ArUco markers, perspective warp, QR decoding, bubble
  sampling, index/group digit reading and grading.
- CameraX preview with a sheet frame, torch, camera switch, tap-to-focus and
  gallery fallback.
- Local results, overwrite protection, per-question details, missing-sheet list,
  dark mode and CSV export through the Android file picker.
- JVM tests for key parsing, grading, CSV and the real OMR pipeline; Gradle
  wrapper, lint, container build and GitHub Actions.

Still open:
- Automatic sheet-edge detection and crop before OMR.
- Manual correction of a single question on the phone.
- Import several keys / a class archive and switch between tests.
- Share a key or results as a QR code or Android share intent.

## Later / exploratory

- Import from AMC/LaTeX: question text conversion (`\frac` → `frac(a, b)`,
  `\pi` → `pi`, spacing for implicit multiplication) and an AMC project reader.
- Free-text and numeric questions.
- Barcode-only sheets, custom page sizes.
- A proper Typst package for the template library.

## Non-goals for now

- Cloud hosting, accounts, multi-tenant use.
- Windows and macOS builds.
- Automatic question generation.
- A general-purpose Typst IDE.

## Main risks

1. Geometry drift between print and scan. Mitigation: one geometry function
   consumed by both sides, with tests.
2. Typst markup errors in imported content. Mitigation: compile errors are
   surfaced; a friendlier validator and LaTeX converter are roadmap items.
3. Scan variability. Mitigation: marker-based homography, Otsu threshold,
   ambiguous state; calibration is M1.
4. Schema churn without migrations. Mitigation: Alembic is the first M2 item.
5. Silent misreads. Mitigation: page images and manual review in M1.
