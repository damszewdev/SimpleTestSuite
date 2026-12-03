# NSH AppImage

The desktop app is built with [NSH](https://nsh.dev) as a Linux AppImage. The
old Tauri and Python-web AppImages are no longer built.

## What the image contains

- the NSH Linux runtime and the TSX app (`desktop/`),
- the Python/FastAPI/Typst/OpenCV backend as a single PyInstaller executable
  (`backend/sts`),
- a desktop entry, icon and AppStream metainfo.

It does **not** bundle GTK or WebKitGTK. The target system needs **GTK 4.14+**
and **WebKitGTK 6.0**. On systems without them the app starts without a window.
`APPIMAGE_EXTRACT_AND_RUN=1` works without FUSE.

## Build

Requirements: Linux, Python 3.11+, `nsh` (`curl -fsSL https://nsh.dev/install.sh | sh`),
`appimagetool` (the script downloads it when missing), and a virtualenv with the
project and PyInstaller installed (`make install` installs the dev extra).

```sh
./scripts/build-nsh-appimage.sh
```

The script:

1. builds `dist/backend/sts` with `scripts/build-backend.sh` (PyInstaller,
   collects `simpletestsuite`, `typst`, `pypdfium2` and `cv2`),
2. runs `nsh package --target linux --format appimage` in `desktop/`,
3. copies the backend to `SimpleTestSuite.AppDir/backend/sts`,
4. writes an `AppRun` that puts the backend on `PATH`, sets `STS_OPEN_PDF=1`
   by default and starts the NSH app,
5. rebuilds the AppImage with `appimagetool`.

Output:

```text
dist-nsh/SimpleTestSuite-x86_64.AppImage
dist-nsh/SimpleTestSuite-x86_64.AppImage.sha256
```

## Run

```sh
./dist-nsh/SimpleTestSuite-x86_64.AppImage
```

The NSH app spawns `sts serve --port 8766`, waits for `/api/health`, and shows
the local UI in a WebView. Closing the window kills the backend process tree.
`STS_PORT` and `STS_DATA_DIR` are honored; `STS_OPEN_PDF=0` disables automatic
PDF opening.

## Smoke test

```sh
./scripts/smoke-test-nsh-appimage.sh dist-nsh/SimpleTestSuite-x86_64.AppImage
```

The script runs the AppImage under `xvfb-run`, waits for `/api/health`, checks
the dashboard and terminates the app. It uses a temporary data directory.

## Layout

```text
desktop/
  App.tsx              NSH shell: spawn backend, health poll, WebView
  nsh.json             name/id/version, icon, capabilities
  assets/icon.png
packaging/backend/
  entry.py             PyInstaller entry point
scripts/
  build-backend.sh     PyInstaller one-file backend
  build-nsh-appimage.sh
  smoke-test-nsh-appimage.sh
```

## Notes

- The PyInstaller one-file backend extracts to a temporary directory on each
  launch, so the first window can take a second or two.
- NSH's Linux AppImage uses the system web engine; if you need a fully
  self-contained image, use a Flatpak package instead (not built here).
- The backend remains Python; the desktop shell and packaging are NSH.
