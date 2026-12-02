#!/bin/sh
# Build a Tauri AppImage on a machine with Podman.  The Arch container provides
# WebKitGTK 4.1, which is not installed on the host.
set -eu

ROOT=$(CDPATH= cd -- "$(dirname "$0")/.." && pwd)
OUT="$ROOT/dist-tauri"
mkdir -p "$OUT"

if ! command -v podman >/dev/null 2>&1; then
	echo "podman is required" >&2
	exit 1
fi

podman run --rm \
	--security-opt label=disable \
	-v "$ROOT":/src:ro \
	-v "$OUT":/out \
	docker.io/archlinux:latest \
	/src/packaging/tauri/build-in-container.sh

ls -lh "$OUT"/*.AppImage
