#!/bin/sh
# Build a portable SimpleTestSuite AppImage on any machine with Podman.
set -eu

ROOT=$(CDPATH= cd -- "$(dirname "$0")/.." && pwd)
OUT="$ROOT/dist-appimage"
mkdir -p "$OUT"

if ! command -v podman >/dev/null 2>&1; then
	echo "podman is required to build in the Arch Linux container" >&2
	exit 1
fi

podman run --rm \
	--security-opt label=disable \
	-v "$ROOT":/src:ro \
	-v "$OUT":/out \
	docker.io/archlinux:latest \
	/src/packaging/appimage/build-in-container.sh

ls -lh "$OUT"/*.AppImage
