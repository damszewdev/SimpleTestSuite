#!/bin/sh
# Build the Android scanner APK on a machine with Podman or Docker.
#
# The container provides the Android SDK, build-tools and JDK 21, so the host
# needs no Android Studio.  Set ANDROID_IMAGE to pin another SDK image.
set -eu

ROOT=$(CDPATH= cd -- "$(dirname "$0")/.." && pwd)
OUT="$ROOT/dist-android"
CACHE="${XDG_CACHE_HOME:-$HOME/.cache}/simpletestsuite-android/gradle"
IMAGE="${ANDROID_IMAGE:-ghcr.io/cirruslabs/android-sdk:35}"

if command -v podman >/dev/null 2>&1; then
	ENGINE=podman
elif command -v docker >/dev/null 2>&1; then
	ENGINE=docker
else
	echo "podman or docker is required" >&2
	exit 1
fi

mkdir -p "$OUT" "$CACHE"

echo "Building $IMAGE with $ENGINE..."
echo "---------------------------------------------------------------"
"$ENGINE" run --rm \
	--security-opt label=disable \
	-v "$ROOT/android":/src:ro \
	-v "$ROOT/pyproject.toml":/pyproject.toml:ro \
	-v "$ROOT/packaging/android/build-in-container.sh":/build.sh:ro \
	-v "$OUT":/out \
	-v "$CACHE":/root/.gradle \
	"$IMAGE" \
	/bin/sh /build.sh

echo "Android APK written to $OUT"
ls -lh "$OUT"/*.apk "$OUT"/*.sha256
