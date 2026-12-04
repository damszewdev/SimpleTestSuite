# SimpleTestSuite desktop (NSH)

The desktop UI is a TSX app built with [NSH](https://nsh.dev) on GPUI. It has
native screens, not a WebView, and talks to the local Python backend over
`http://127.0.0.1:8766/api/native`. The AppImage's `AppRun` starts the backend,
waits for `/api/health`, runs the GPUI host and stops the backend on exit.

## Run from the checkout

```sh
./scripts/build-backend.sh
./scripts/build-gpui-host.sh
STS_DATA_DIR=/tmp/sts-dev ./dist/backend/sts serve &
cd desktop
nsh build App.tsx --release
../dist/gpui-host/sts-gpui-host --bundle .nsh/out/bundle.nshc --window-size 1280x900
```

`STS_PORT` selects the backend port (default `8766`); the app reads it through
`process.env`. `nsh.json` grants loopback network access, the file picker and
`STS_PORT`; it grants no WebView and no process spawning.

## Build the AppImage

```sh
./scripts/build-nsh-appimage.sh
./scripts/smoke-test-nsh-appimage.sh dist-nsh/SimpleTestSuite-x86_64.AppImage
```

The AppImage carries the GPUI host, the bundle and `backend/sts`. It links no
GTK, WebKitGTK or GStreamer; it uses the system's Vulkan, X11/Wayland,
`libxkbcommon` and `libfontconfig.so.1`.

## Google Drive sync

The **Synchronizacja** screen uploads built session keys and imports results
scanned on the phone. Files go to the hidden Drive `appDataFolder`, encrypted
with AES-256-GCM using a passphrase you enter on both devices. Connect Google
once with OAuth client credentials (Desktop app type) in the same Google Cloud
project as the Android app; the Android scanner uses its registered Android
client. Setup and conflict rules: [`docs/SYNC.md`](../docs/SYNC.md).
