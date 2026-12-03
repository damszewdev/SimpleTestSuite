# Native NSH AppImage

The desktop app is built with [NSH](https://nsh.dev) on GPUI as a Linux
AppImage. The UI is native NSH elements drawn by GPUI: there is no WebView, no
GTK and no WebKitGTK. The old Tauri and Python-web AppImages are no longer
built.

## What the image contains

- a GPUI host (`sts-gpui-host`) built from NSH without its `webview` and
  `video` features,
- the release TSX bundle (`bundle.nshc`) and its assets,
- the Python/FastAPI/Typst/OpenCV backend as a single PyInstaller executable
  (`backend/sts`),
- a desktop entry and icon.

The host links no GTK, WebKitGTK or GStreamer; `scripts/build-gpui-host.sh`
fails the build if `ldd` finds any of them. The target system needs a working
Vulkan driver, X11 or Wayland with `libxkbcommon`, and `libfontconfig.so.1`
(loaded at run time; headers are not needed to build). `APPIMAGE_EXTRACT_AND_RUN=1`
works without FUSE.

## Build

Requirements: Linux, Python 3.11+, Rust 1.100+ (`rustup update stable`), `nsh`
0.8.0 (`curl -fsSL https://nsh.dev/install.sh | sh`), `cargo` for the GPUI host,
`appimagetool` (the script downloads it when missing), and a virtualenv with
the project and PyInstaller installed (`make install` installs the dev extra).

```sh
./scripts/build-nsh-appimage.sh
```

The script:

1. builds `dist/backend/sts` with `scripts/build-backend.sh` (PyInstaller,
   collects `simpletestsuite`, `typst`, `pypdfium2` and `cv2`),
2. builds `dist/gpui-host/sts-gpui-host` with `scripts/build-gpui-host.sh`
   (NSH pinned to the CLI's release, `webview`/`video` off, fontconfig
   dlopen-ed),
3. runs `nsh build App.tsx --release` in `desktop/`,
4. assembles `SimpleTestSuite.AppDir` with the host, the bundle, the backend,
   the icon and a desktop entry,
5. writes an `AppRun` that starts the backend, waits for `/api/health`, runs the
   GPUI host and stops the backend on exit,
6. builds the AppImage with `appimagetool`.

Output:

```text
dist-nsh/SimpleTestSuite-x86_64.AppImage
dist-nsh/SimpleTestSuite-x86_64.AppImage.sha256
```

## Run

```sh
./dist-nsh/SimpleTestSuite-x86_64.AppImage
```

`AppRun` starts `sts serve --port 8766`, waits for the backend, then opens the
native window. Closing the window stops the backend. `STS_PORT` and
`STS_DATA_DIR` are honored; `STS_OPEN_PDF=0` disables automatic PDF opening.
Backend output goes to `$XDG_STATE_HOME/simpletestsuite/backend.log` (usually
`~/.local/state/simpletestsuite/backend.log`).

## Smoke test

```sh
./scripts/smoke-test-nsh-appimage.sh dist-nsh/SimpleTestSuite-x86_64.AppImage
```

The script runs the AppImage under `xvfb-run`, waits for `/api/health`, checks
the native JSON API (`/api/native/bootstrap`), verifies that `sts-gpui-host`
stays running, and terminates the app. It uses a temporary data directory.

## Layout

```text
desktop/
  App.tsx              native NSH screens (no WebView)
  nsh.json             name/id/version, icon, capabilities
  assets/icon.png
packaging/backend/
  entry.py             PyInstaller entry point
packaging/gpui-host/
  Cargo.toml           NSH dependency without webview/video
  src/main.rs          window, bundle and app-id arguments
scripts/
  build-backend.sh     PyInstaller one-file backend
  build-gpui-host.sh   GPUI host, checked for GTK/WebKit/GStreamer
  build-nsh-appimage.sh
  smoke-test-nsh-appimage.sh
```

## Notes

- The PyInstaller one-file backend extracts to a temporary directory on each
  launch, so the first window can take a second or two.
- The backend remains Python; the desktop shell, UI and packaging are NSH.
- A packaged GPUI binary uses the system's Vulkan and windowing libraries;
  systems without a Vulkan driver are unsupported.
