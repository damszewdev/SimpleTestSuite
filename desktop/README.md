# SimpleTestSuite desktop (NSH)

The desktop shell is a TSX app built with [NSH](https://nsh.dev). It starts the
bundled Python backend, waits for `/api/health`, and loads the local UI in a
WebView. Closing the window kills the backend process tree.

## Run from the checkout

```sh
./scripts/build-backend.sh
cd desktop
PATH="$PWD/../dist/backend:$PATH" STS_DATA_DIR=/tmp/sts-dev nsh run
```

`STS_PORT` selects the backend port (default `8766`). The app grants `sts`, the
loopback web view and network access in `nsh.json`.

## Build the AppImage

```sh
./scripts/build-nsh-appimage.sh
./scripts/smoke-test-nsh-appimage.sh dist-nsh/SimpleTestSuite-x86_64.AppImage
```

The AppImage carries the NSH runtime and `backend/sts`, but uses the system
GTK 4.14+ and WebKitGTK 6.0.
