# Kirigami / Qt Quick test port

This is an experimental, read-first port of the PySide6 desktop frontend to
KDE Kirigami. It is not a replacement for the native Qt/PySide frontend yet.

## Why a separate launcher

Kirigami on Fedora/Bazzite is built against the system Qt 6.11 private API.
The project `.venv` currently has PySide6 6.12, whose Qt 6.12 libraries cannot
load the system Kirigami QML plugin. The test port therefore uses the system
PySide6/Qt/Kirigami and talks to the existing backend over HTTP.

Requirements:

- Native host: `sudo dnf install python3-pyside6` (plus `kf6-kirigami`,
  `kf6-qqc2-desktop-style`, `kf6-kirigami-addons`).
- Or a reproducible Distrobox container named `opencode`:

```sh
./scripts/setup-kirigami-distrobox.sh
```

The setup script creates `opencode` from Fedora Toolbox 45 and installs
`python3-pyside6`, Kirigami, the Qt 6 desktop style and the icon/font packages.

## Run

```sh
./scripts/run-kirigami.sh
```

The script starts `sts serve` on `127.0.0.1:8765` with the normal data
directory, waits for `/api/health`, and then starts the QML app. The backend is
stopped when the app exits. If the host has no PySide6 6.11 but the `opencode`
Distrobox container exists, the launcher automatically re-executes itself
inside the container. Options:

```sh
STS_DATA_DIR=/path/to/data STS_PORT=8766 ./scripts/run-kirigami.sh
```

If PySide6 6.11 is installed in a non-standard prefix, set
`STS_KIRIGAMI_PYTHON`, `STS_KIRIGAMI_PYTHONPATH`, and
`STS_KIRIGAMI_LD_LIBRARY_PATH`. The container name can be changed with
`STS_KIRIGAMI_CONTAINER`.

## What is ported

- `Main.qml`: Kirigami ApplicationWindow with a GlobalDrawer and PageStack.
- `DashboardPage.qml`: counts and recent sessions.
- `QuestionsPage.qml`: question list with a live text filter.
- `StudentsPage.qml`: student list with a live text filter.
- `ExamsPage.qml`: question-set list.
- `SessionsPage.qml`: session list with scan/status counters.
- `TemplatesPage.qml`: template list, including the 7-segment/siatka built-ins.
- `SettingsPage.qml`: instructor and pass threshold, saved through the native
  settings endpoint.

The bridge is `src/simpletestsuite/apps/kirigami/bridge.py`: a QObject exposing
`QVariantList`/`QVariantMap` properties to QML. It uses only the Python standard
library for HTTP, so the QML process does not import FastAPI, SQLAlchemy or the
rest of the backend.

## AppImage

The test port can also be packaged as an AppImage. It embeds the local backend
and the Kirigami/QML runtime, so it does not need the `sts` process running
outside the image.

```sh
./scripts/build-kirigami-appimage.sh
./scripts/smoke-test-kirigami-appimage.sh \
    dist-kirigami/SimpleTestSuite-Kirigami-x86_64.AppImage
```

Output: `dist-kirigami/SimpleTestSuite-Kirigami-x86_64.AppImage`.
The build runs inside the `opencode` Distrobox and uses the system Qt 6.11 /
Kirigami runtime. `STS_DATA_DIR` is honored, as in the other frontends.

## Not ported yet

Editing dialogs, file pickers, PDF/CSV export, OMR scanning, manual review,
retakes and Google sync are still only in the native PySide frontend. The test
port intentionally focuses on the shell, navigation and the main data views.
