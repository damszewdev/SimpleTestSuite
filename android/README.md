# SimpleTestSuite Android

Minimal Jetpack Compose prototype for the SimpleTestSuite mobile client.

## What it does

- **Home**: set the server URL and run `GET /api/health`.
- **Scan**: pick an image with the system picker and upload it to `POST /api/sessions/{id}/scan` as multipart field `file`.
- **Result**: show the returned `copy_code`, `answers`, and `status`.

The default server URL is `http://10.0.2.2:8766`, which reaches the host machine from the Android emulator.

## Build

This directory does **not** include a committed Gradle wrapper JAR. Use one of these options:

### Android Studio

1. Open the `android/` directory in Android Studio.
2. Let Android Studio sync Gradle and download any required components.
3. Run the `app` configuration on an emulator or device.

### Command line

1. Install a compatible system Gradle (Gradle 8.9+ recommended for AGP 8.7.x).
2. Generate the wrapper from the `android/` directory:

   ```bash
   gradle wrapper
   ```

3. Build the debug APK:

   ```bash
   ./gradlew assembleDebug
   ```

The APK output will be under `app/build/outputs/apk/debug/`.

## Notes

- The app uses Android built-ins (`HttpURLConnection`, `org.json`) and Kotlin coroutines; no OkHttp/Retrofit.
- Network access requires a reachable SimpleTestSuite server. The app allows cleartext HTTP for local/emulator development.
- No APK is built by this prototype setup; build it locally with Android Studio or Gradle.
