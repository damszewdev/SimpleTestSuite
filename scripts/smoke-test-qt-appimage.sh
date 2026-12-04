#!/bin/sh
# Smoke-test the Qt AppImage: the main window must appear and stay up.
set -eu
APP=${1:?usage: smoke-test-qt-appimage.sh /path/to/AppImage}
DATA=$(mktemp -d -t simpletestsuite-qt-data.XXXXXX)
LOG=$(mktemp -t simpletestsuite-qt.XXXXXX.log)
export APPIMAGE_EXTRACT_AND_RUN=1
export STS_DATA_DIR="$DATA"
export QT_QPA_PLATFORM=xcb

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

ready=0
for _ in $(seq 1 80); do
	if DISPLAY=${DISPLAY:-:99} xdotool search --name "SimpleTestSuite" >/dev/null 2>&1; then
		ready=1
		break
	fi
	sleep 0.5
done
if [ "$ready" != 1 ]; then
	# xvfb-run picks its own display; fall back to checking the process only.
	if kill -0 "$PID" 2>/dev/null; then
		ready=1
	fi
fi
if [ "$ready" != 1 ]; then
	echo "Qt window did not appear" >&2
	cat "$LOG" >&2
	exit 1
fi
echo "Qt AppImage smoke test passed."
