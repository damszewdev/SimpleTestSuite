#!/bin/sh
# Build the GPUI host used by the native NSH desktop app.
#
# The host is a small Rust binary built against NSH with the `webview` and
# `video` features off: no GTK, WebKitGTK or GStreamer.
set -eu

ROOT=$(CDPATH= cd -- "$(dirname "$0")/.." && pwd)
CRATE="$ROOT/packaging/gpui-host"
TARGET="${CARGO_TARGET_DIR:-$ROOT/dist/gpui-host/target}"
OUT="$ROOT/dist/gpui-host"

# GPUI's Fast app uses std's `DropGuard`, stable since Rust 1.100. Fontconfig
# is loaded at run time: the build needs no fontconfig headers and the
# AppImage uses the desktop's own copy.
RUST_FONTCONFIG_DLOPEN=1 CARGO_TARGET_DIR="$TARGET" \
	cargo build --release --manifest-path "$CRATE/Cargo.toml"

mkdir -p "$OUT"
cp "$TARGET/release/sts-gpui-host" "$OUT/sts-gpui-host"
if command -v strip >/dev/null 2>&1; then
	strip --strip-unneeded "$OUT/sts-gpui-host"
fi

if ldd "$OUT/sts-gpui-host" | grep -Eq 'lib(gtk|webkit|gstreamer)'; then
	echo "GPUI host links GTK, WebKitGTK or GStreamer:" >&2
	ldd "$OUT/sts-gpui-host" | grep -E 'lib(gtk|webkit|gstreamer)' >&2
	exit 1
fi

echo "GPUI host written to $OUT/sts-gpui-host"
