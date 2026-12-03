# AppImage

SimpleTestSuite ships two Linux images:

- **Tauri desktop AppImage** (`dist-tauri/`): native WebKit window, bundled
  Python backend, xdg-open for every generated file (PDFs, CSV, SQLite backup,
  previews, scans), native file pickers.  Built with
  [`packaging/tauri`](../packaging/tauri) and quick-sharun; requires WebKitGTK
  4.1 at build time, but not on the target machine.
- **Python web AppImage** (`dist-appimage/`): lightweight local-web build for a
  browser at `127.0.0.1:8766`, with LAN listening for the phone scanner.

The rest of this document describes the Python web image; the Tauri image uses
the same backend and the same verification steps, with the Tauri window as the
frontend.

## Python AppImage

The portable Linux build uses
[quick-sharun](https://github.com/pkgforge-dev/Anylinux-AppImages).  The image
bundles Python, every Python dependency, the Typst compiler, OpenCV, the web
assets and the built-in templates, so the target machine does not need Python or
a Typst binary.

## Build

Requirements: Linux, Podman, network access, and enough disk for the Arch build
container (roughly 2 GB).

```sh
./scripts/build-appimage.sh
```

The script starts `docker.io/archlinux:latest`, installs the project into `/usr`
inside the container (required by quick-sharun), deploys it with
`DEPLOY_PYTHON=1`, adds the default-serve hook, and writes:

```text
dist-appimage/SimpleTestSuite-x86_64.AppImage
```

The current x86_64 build is about 98 MiB.  The release asset is available at
<https://github.com/damszewdev/SimpleTestSuite/releases/latest>.  Only the packaging files are copied into the build workspace; application code is
installed from the repository as a wheel.  The AppImage build does not modify
the source tree.

## Run

```sh
./dist-appimage/SimpleTestSuite-x86_64.AppImage
```

With no arguments the `default-serve.hook` starts `sts serve --open --lan` and
opens the UI at `http://127.0.0.1:8766/`.  LAN listening lets the phone scanner
connect; set `STS_LAN=0` to keep it loopback-only.  CLI arguments pass through:

```sh
./dist-appimage/SimpleTestSuite-x86_64.AppImage serve --port 9000
./dist-appimage/SimpleTestSuite-x86_64.AppImage --version
./dist-appimage/SimpleTestSuite-x86_64.AppImage demo
```

The AppImage uses uruntime/DwarFS and can run without FUSE;
`APPIMAGE_EXTRACT_AND_RUN=1` is supported.

## Smoke test

```sh
./scripts/smoke-test-appimage.sh dist-appimage/SimpleTestSuite-x86_64.AppImage 8877
```

The script starts the bundled server with FUSE disabled, waits for
`/api/health`, checks the dashboard and template pages, and terminates the
server.  It exercises the bundled Python, FastAPI, Jinja, SQLite and static
assets.

For the full workflow use:

```sh
./scripts/verify-appimage.sh dist-appimage/SimpleTestSuite-x86_64.AppImage
```

This runs `init`, `demo`, PDF build, a synthetic filled scan, OMR grading, SQLite
backup/restore, all web sections, CSV/JSON exports, the API, the Typst template
previews, the review page, the stored scan image, a manual correction and the CSV
manual flag against the AppImage itself.  A successful run ends with
`APPIMAGE E2E PASSED`.

## Layout

```text
packaging/appimage/
  build-in-container.sh   Arch container: install deps, install project, build
  make-appimage.sh         quick-sharun deployment + appimagetool
  default-serve.hook       no-argument launch -> `serve --open --lan`
  simpletestsuite.desktop  desktop integration
  simpletestsuite.svg/png  icon
scripts/
  build-appimage.sh        host wrapper (Podman)
  smoke-test-appimage.sh   runtime smoke test
```

## Why these choices

- `DEPLOY_PYTHON=1` bundles the system Python and its site-packages, as
  required by quick-sharun for Python applications.
- `DEPLOY_OPENGL=0` and `DEPLOY_VULKAN=0`: the app is a headless local web
  server; it has no GUI toolkit.  OpenCV is deployed through the Python
  site-packages.
- The main binary is the console script `sts`; the AppRun hook supplies the
  default command when a user double-clicks the image.
- `quick-sharun --simple-test` is run on the generated image.  The full
  `--test`/xvfb path is not used because there is no GUI window; the real
  runtime check is `scripts/smoke-test-appimage.sh`.
- `--make-appimage` produces the final DwarFS AppImage.  The build does not
  rename it afterwards, so zsync updates remain valid.
