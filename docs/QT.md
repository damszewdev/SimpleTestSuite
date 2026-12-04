# Qt/PySide6 AppImage

This is the second desktop frontend. It uses native Qt widgets (PySide6), not a
WebView, and runs the existing Python backend in-process on a random loopback
port. The NSH/GPUI AppImage remains available separately.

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

The application uses the same data directory as the other desktop builds
(`$STS_DATA_DIR` or `~/.local/share/simpletestsuite`), so the Qt and NSH
frontends can open the same local database. `STS_DATA_DIR` is honored.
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
- Google Drive sync is available on the Synchronizacja screen exactly as in
  the NSH build; see [`SYNC.md`](SYNC.md).
