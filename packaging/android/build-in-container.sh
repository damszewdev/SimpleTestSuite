#!/bin/sh
# Build and verify the Android scanner APK inside the Android SDK container.
set -eu

echo "Copying the Android project into a writable work directory..."
echo "---------------------------------------------------------------"
mkdir -p /work
cp -a /src/. /work/
cd /work

echo "Running unit tests, lint and the debug build..."
echo "---------------------------------------------------------------"
./gradlew :app:testDebugUnitTest :app:lintDebug :app:assembleDebug \
	--no-daemon --console=plain

APK="app/build/outputs/apk/debug/app-debug.apk"
test -f "$APK"

BUILD_TOOLS=$(ls -d "$ANDROID_HOME"/build-tools/* | sort -V | tail -n 1)
VERSION=$("$BUILD_TOOLS/aapt2" dump badging "$APK" | sed -n "s/.*versionName='\([^']*\)'.*/\1/p")
test -n "$VERSION"

echo "Verifying the APK..."
echo "---------------------------------------------------------------"
"$BUILD_TOOLS/aapt2" dump badging "$APK" | head -n 4
"$BUILD_TOOLS/apksigner" verify --verbose "$APK" | head -n 6

mkdir -p /out
OUT="/out/SimpleTestSuite-${VERSION}-debug.apk"
cp "$APK" "$OUT"
( cd /out && sha256sum "$(basename "$OUT")" > "$(basename "$OUT").sha256" )
ls -lh "$OUT"
