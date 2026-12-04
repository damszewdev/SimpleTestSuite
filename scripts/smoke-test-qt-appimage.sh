#!/bin/sh
# Smoke-test the Qt AppImage: the application process must stay up.
set -eu
APP=${1:?usage: smoke-test-qt-appimage.sh /path/to/AppImage}
DATA=$(mktemp -d -t simpletestsuite-qt-data.XXXXXX)
LOG=$(mktemp -t simpletestsuite-qt.XXXXXX.log)
export APPIMAGE_EXTRACT_AND_RUN=1
export STS_DATA_DIR="$DATA"

cleanup() {
	if [ -n "${PID:-}" ]; then
		kill -- -"$PID" 2>/dev/null || kill "$PID" 2>/dev/null || :
	fi
	rm -rf "$DATA"
}
trap cleanup EXIT INT TERM

if command -v xvfb-run >/dev/null 2>&1; then
	setsid xvfb-run -a "$APP" >"$LOG" 2>&1 &
else
	setsid "$APP" >"$LOG" 2>&1 &
fi
PID=$!

sleep 8
if ! kill -0 "$PID" 2>/dev/null; then
	echo "Qt application exited during startup" >&2
	cat "$LOG" >&2
	exit 1
fi
if grep -qE "Traceback|Could not load the Qt platform plugin|failed to start" "$LOG"; then
	echo "Qt application reported a startup error" >&2
	cat "$LOG" >&2
	exit 1
fi
echo "Qt AppImage smoke test passed."
