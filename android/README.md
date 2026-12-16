# SimpleTestSuite Android scanner

A standalone Android app that grades printed SimpleTestSuite answer sheets
offline. It does not connect to the desktop server; keys can be imported from a
file or fetched through encrypted Google Drive sync.

## Workflow

1. On the computer build the session PDF and click **Klucz do telefonu**
   (`/sessions/{id}/mobile-key.json`), or use encrypted Google Drive sync
   ([`docs/SYNC.md`](../docs/SYNC.md)).
2. Transfer the JSON file to the phone, or download keys on the
   **Synchronizacja** screen.
3. In the app tap **Wgraj klucz** and pick the file.
4. Scan each sheet. The app finds the four ArUco markers, warps the photo,
   decodes the QR copy code and samples the answer bubbles with OpenCV.
5. The score is calculated on the phone. Results are stored locally.
6. **Eksport CSV** writes the results through the Android file picker.

## Features

- **Key library / wybór sprawdzianu**: the home screen lists every imported key
  with its session, date, group and scan progress; each key has its own
  **Skanuj** and **Wyniki** actions and its own results file. Keys can be
  replaced or deleted independently — the test selected for scanning is shown in
  the scanner title bar.
- **Login**: Google OAuth / Google Sign-In is used on the **Synchronizacja**
  screen to access the private Drive `appDataFolder`; local scanning works
  without logging in.
- **Wynik po skanie**: a large result dialog shows the grade from the desktop
  key's grade scale, `punkty / maks. punktów`, percentage and a green **ZDANE**
  or red **NIEZDANE** badge according to the configured pass threshold.
- CameraX preview with a sheet frame, torch, front/back camera and tap-to-focus.
- Gallery fallback when camera permission is denied.
- On-device OMR: ArUco marker detection, perspective warp, QR decoding, Otsu
  threshold and bubble fill ratios.
- Anonymous sheets: reads the filled index number and group digits, then matches
  the index against the student roster in the key.
- Per-copy answer keys, multi-select questions, negative points, blank/invalid
  answers.
- One result per copy code; scanning the same sheet again asks before
  overwriting.
- Results screen with score, percentage, per-question details and a list of
  sheets that have not been scanned.
- CSV export with a UTF-8 BOM for Excel, including per-question answers.
- Manual light/dark mode switch.
- Encrypted Google Drive sync: downloads answer keys, uploads scan results,
  AES-256-GCM with a passphrase; the passphrase can be kept in Android Keystore.
- Network permission is used only for Google Drive sync.
- The scanner stays native (Compose + CameraX + OpenCV) and is built with
  Gradle; NSH is used only for the desktop shell.

## Key file

The desktop export contains:

- exam and session metadata, negative points,
- the answer-sheet geometry in millimetres (page, four markers, bubbles,
  labels, optional index/group digit grids),
- every copy with its code, student, group, external ID and answer key,
- the student roster used to resolve an anonymous sheet's index number.

The app validates the file before saving it under its `id`. Importing a key with
the same id replaces that key and keeps its results; a new key is added to the
library. Results are stored per key.

## Build

### Local, no Android Studio

Requires Podman or Docker. The container image provides Android SDK 35,
build-tools 35.0.0 and JDK 21.

```sh
./scripts/build-android-apk.sh
```

Output:

```text
dist-android/SimpleTestSuite-0.8.0-debug.apk
dist-android/SimpleTestSuite-0.8.0-debug.apk.sha256
```

The script runs JVM unit tests (including the OpenCV OMR test), Android lint and
`assembleDebug`, then verifies the APK with `aapt2` and `apksigner`.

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
adb install -r dist-android/SimpleTestSuite-0.8.0-debug.apk
```

The debug APK uses the committed public test key in `keystore/debug.keystore`.
Local and CI builds therefore share a signature and can update each other. It is
fine for testing and sideloading, but not for Play Store distribution. For a
store build, add a release signing config with your own keystore and keep it out
of the repository.

## Tests

- `KeyParserTest` — parses the desktop export and rejects foreign JSON.
- `KeyStoreTest` — saves, lists, deletes and migrates keys between the old
  single-key layout and the per-key library.
- `GradingTest` — exact, wrong, blank, invalid and negative-point rules.
- `CsvExportTest` — header, escaping and answer letters.
- `OmrReaderTest` — runs the real OpenCV pipeline on a generated demo sheet and
  checks the QR code, answers and full score. It uses the desktop OpenCV natives
  from `org.openpnp:opencv` in the JVM test classpath.

## CI

`.github/workflows/android.yml` runs on changes under `android/`:

1. JDK 21 and Android SDK 35,
2. `testDebugUnitTest`, `lintDebug`, `assembleDebug`,
3. uploads the APK as a workflow artifact,
4. on a `v*` tag, attaches the APK and `SHA256SUMS.txt` to the GitHub release.

## Layout

```text
app/src/main/java/dev/simpletestsuite/mobile/
  MainActivity.kt      key import, camera, results, CSV export UI
  CameraCapture.kt     CameraX preview, permissions, capture, gallery fallback
  KeyFile.kt           key/geometry model and JSON parser
  OmrReader.kt         OpenCV ArUco + QR + bubble reading
  ImageLoader.kt       JPEG decode and EXIF rotation
  Grading.kt           answer-key scoring
  ResultStore.kt       local results JSON
  CsvExport.kt         results CSV
  KeyStore.kt          imported key storage
  ScannerApp.kt        OpenCV initialisation
```
