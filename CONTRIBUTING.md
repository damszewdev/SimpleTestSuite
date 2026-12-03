# Contributing

Thanks for working on SimpleTestSuite. The project is a 0.1 alpha: the core
workflow works end to end, but there are no migrations, no CI and no release
process yet. The most important rule is simple: **do not break the geometry
contract** between printing and scanning.

- License: GPL-3.0-or-later. By contributing you agree your changes are licensed
  under the same terms.
- Platform: Linux. Windows and macOS are not supported build targets yet.
- Python 3.11+.

## Setup

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
pip install -e ".[dev]"
```

Runtime dependencies: FastAPI, SQLAlchemy 2, Pydantic 2, OpenCV headless,
pypdfium2, segno, the Typst Python wheel, python-multipart. `dev` adds pytest and
httpx.

## Checks

Run the whole suite before a pull request:

```sh
PYTHONPATH=src .venv/bin/python -m pytest -q
```

Useful subsets:

```sh
pytest tests/test_layout.py tests/test_render.py tests/test_omr.py -q
pytest tests/test_web.py -q
```

The tests must not need network access. Rendering tests compile Typst in-process;
OMR tests generate their own markers, QR and sheets.

## Conventions

- Keep the code Python 3.11-compatible; use `from __future__ import annotations`
  in modules with modern annotations.
- Services take an SQLAlchemy `Session`, `flush()` and leave the commit to the
  caller, except CSV imports and scan ingestion, which commit at the end.
- Mutating web routes catch `ValueError`/`RuntimeError`, roll back and show a
  flash message. Do not leak tracebacks to the UI.
- No new frontend build step. The UI is Jinja + one CSS file + one small JS file.
- The web UI is Polish. Keep new user-facing strings Polish; a translation layer for English is future work. Code and docs stay English.

## Geometry rules

- `typst/layout.py::answer_sheet_geometry` is the single source of truth for
  marker, QR, label and bubble positions.
- `typst/render.py` may format those positions but must not recompute them.
- `services/omr.py` must consume the same function with the same question and
  option counts.
- Marker IDs stay 0 top-left, 1 top-right, 2 bottom-right, 3 bottom-left.
- If you change geometry, update `tests/test_layout.py`, `tests/test_omr.py` and
  `docs/TEMPLATE_FORMAT.md` in the same change.

## Template and content rules

- Question text is Typst markup, not LaTeX. Use `$x^2$`, `$1/2$`, `$pi r^2$`.
  Typst reads `2ab` as the identifier `ab`; write `2 a b`.
- Built-in templates live in `src/simpletestsuite/builtin_templates/` and are
  seeded by name. Do not delete a built-in from the database by hand.
- The visual editor covers the common knobs. Advanced users may edit the layout
  JSON or supply a raw `typst_override`; unknown layout keys are rejected by
  Pydantic. An override must read `spec.json` and is responsible for its own
  pages.

## Database

- `db.create_all()` creates missing tables. There is no Alembic baseline yet.
- Schema changes during alpha require a fresh development database or a manual
  migration. Do not silently drop user data.
- SQLite foreign keys are enabled; cascades are declared on the parent side.

## NSH desktop

`desktop/` is an NSH TSX app (`App.tsx`, `nsh.json`). It starts the bundled
Python backend with `process.spawn`, waits for `/api/health`, and shows the local
web UI in a `WebView`. `nsh.json` grants only `sts`, loopback web/network access
and one window.

```sh
./scripts/build-nsh-appimage.sh
./scripts/smoke-test-nsh-appimage.sh dist-nsh/SimpleTestSuite-x86_64.AppImage
```

The build first creates `dist/backend/sts` with PyInstaller, packages the NSH
app, copies the backend into the AppDir, and rebuilds the AppImage with
`appimagetool`. The NSH AppImage uses the system GTK 4.14+ and WebKitGTK 6.0;
unlike the old Tauri image it does not bundle them. `STS_PORT` and
`STS_DATA_DIR` are honored for tests; PDF opening is handled by the backend
through `xdg-open`.

## Android

`android/` is the standalone phone scanner, not part of the Linux build. The
Gradle wrapper is committed; open it in Android Studio, run `./gradlew` with
Android SDK 35, or use `./scripts/build-android-apk.sh` (Podman/Docker). It
consumes the desktop `mobile-key.json` export; keep that schema and the OMR
geometry in sync with `services/sessions.py` and `typst/layout.py` rather than
duplicating layout rules. Run `testDebugUnitTest` and `lintDebug` before sending
changes.
