#!/bin/sh
# Full AppImage verification: CLI init/demo/build/scan, web pages, review image,
# manual correction and CSV.  Requires the project's .venv for rendering.
set -eu

ROOT=$(CDPATH= cd -- "$(dirname "$0")/.." && pwd)
APP=${1:-"$ROOT/dist-appimage/SimpleTestSuite-$(uname -m).AppImage"}

if [ ! -x "$APP" ]; then
	echo "AppImage not found: $APP" >&2
	exit 1
fi

PYTHON=${PYTHON:-"$ROOT/.venv/bin/python"}
if [ ! -x "$PYTHON" ]; then
	echo "project venv not found: $PYTHON" >&2
	exit 1
fi

PYTHONPATH="$ROOT/src" "$PYTHON" "$ROOT/scripts/verify-appimage.py" "$APP"
