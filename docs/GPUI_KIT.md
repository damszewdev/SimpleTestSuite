# GPUI Kit AppImage

This desktop frontend is a native [GPUI Kit](https://github.com/longbridge/gpui-kit)
application. It is drawn by GPUI, not by a WebView: no HTML, CSS, GTK or WebKit.
The Python backend runs as a sidecar and is reached over loopback HTTP.

## What the image contains

- the `gpui-shell` runtime and the `desktop-gpui-kit/` JavaScript application,
- the PyInstaller Python backend and its data,
- a desktop entry and icon.

The application uses GPUI Kit components and GPUI Base controls (buttons,
inputs, checkboxes, lists, title bar).

## Build

Requirements: Linux, the project virtualenv with PyInstaller, `gpui-shell`
0.12 (`curl -fsSL https://gpui-kit.com/shell/install.sh | sh`) and
`appimagetool` (downloaded by the script when missing).

```sh
./scripts/build-gpui-kit-appimage.sh
```

Output:

```text
dist-gpui-kit/SimpleTestSuite-GPUI-Kit-x86_64.AppImage
dist-gpui-kit/SimpleTestSuite-GPUI-Kit-x86_64.AppImage.sha256
```

## Run

```sh
./dist-gpui-kit/SimpleTestSuite-GPUI-Kit-x86_64.AppImage
```

`AppRun` starts `backend/sts serve` on port 8766, waits for health, then opens
the GPUI Kit window. Closing it stops the backend. `STS_DATA_DIR` is honored.
The app shares its SQLite database with the NSH and Qt frontends.

## Scope

The GPUI Kit frontend covers the dashboard, question/student/test CRUD,
session creation, PDF building, grading, result export, templates, Google Drive
sync and settings. Scanning a photo/PDF is currently available in the Qt and
NSH frontends; GPUI Shell has no native file-picker component yet.
