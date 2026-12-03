# SimpleTestSuite Android scanner

A small Jetpack Compose client for scanning answer sheets with a phone. It is a
thin front end for the SimpleTestSuite server running on the teacher's computer.

## What it does

- Connects to a server address such as `http://192.168.1.10:8766` and checks
  `GET /api/health`.
- Lists sessions from `GET /api/sessions` with copy/scan/grade counts.
- Opens a CameraX preview with a document frame, torch, front/back camera and
  tap-to-focus.
- Uploads each photo to `POST /api/sessions/{id}/scan` and shows the per-page
  result: matched, manual, unknown, errors and copy codes.
- Falls back to the system image picker when the camera permission is denied.
- Remembers the server address and the last session.

## Pairing

1. Start the desktop app. It listens on the LAN by default; a plain server needs
   `sts serve --lan`.
2. On the computer open **Ustawienia → Skanowanie telefonem**. The page shows
   the LAN address and a QR code.
3. Put the phone on the same Wi-Fi, enter the address in the app and tap
   **Połącz**.

`STS_LAN=0` disables LAN listening in the Tauri app. The server has no
authentication, so only use it on a trusted school/home network. If the phone
cannot connect, allow the application or its port (8766 by default, random in
the Tauri app) through the computer's firewall.

## Build

### Local, no Android Studio

Requires Podman or Docker. The container image provides Android SDK 35,
build-tools 35.0.0 and JDK 21.

```sh
./scripts/build-android-apk.sh
```

Output:

```text
dist-android/SimpleTestSuite-0.6.0-debug.apk
dist-android/SimpleTestSuite-0.6.0-debug.apk.sha256
```

The script runs JVM unit tests, Android lint and `assembleDebug`, then verifies
the APK with `aapt2` and `apksigner`.

### Android Studio

Open the `android/` directory, let Gradle sync, and run the `app` configuration.
The Gradle wrapper is committed (`./gradlew`).

### Command line with a host SDK

```sh
cd android
./gradlew :app:testDebugUnitTest :app:lintDebug :app:assembleDebug
# app/build/outputs/apk/debug/app-debug.apk
```

Requires JDK 17 or 21 and Android SDK 35. Gradle 8.9 is downloaded by the
wrapper.

## Install on a phone

```sh
adb install -r dist-android/SimpleTestSuite-0.6.0-debug.apk
```

The debug APK uses the committed public test key in `keystore/debug.keystore`.
Local and CI builds therefore share a signature and can update each other. It is
fine for testing and sideloading, but not for Play Store distribution. For a
store build, add a release signing config with your own keystore and keep it out
of the repository.

## CI

`.github/workflows/android.yml` runs on changes under `android/`:

1. JDK 21 and Android SDK 35,
2. `testDebugUnitTest`, `lintDebug`, `assembleDebug`,
3. uploads the APK as a workflow artifact,
4. on a `v*` tag, attaches the APK and `SHA256SUMS.txt` to the GitHub release.

## Layout

```text
app/src/main/java/dev/simpletestsuite/mobile/
  MainActivity.kt      navigation, server setup, session list, result screen
  CameraCapture.kt     CameraX preview, permissions, capture, gallery fallback
  ApiClient.kt         health, sessions and multipart scan upload
  ServerAddress.kt     pure URL normalisation (unit tested)
  Prefs.kt             server address and last session
```
