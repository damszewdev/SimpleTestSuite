#!/bin/sh
# Smoke-test the Tauri AppImage.  The Tauri window needs a display; xvfb-run is
# used when available.  The backend health check is the objective signal.
set -eu
APP=${1:?usage: smoke-test-tauri-appimage.sh /path/to/AppImage}
LOG=$(mktemp -t simpletestsuite-tauri.XXXXXX.log)
export APPIMAGE_EXTRACT_AND_RUN=1
export STS_OPEN_PDF=0
PORT=8878
export STS_PORT=$PORT

cleanup() {
	[ -n "${PID:-}" ] && kill "$PID" 2>/dev/null || :
}
trap cleanup EXIT INT TERM

if command -v xvfb-run >/dev/null 2>&1; then
	xvfb-run -a "$APP" >"$LOG" 2>&1 &
else
	"$APP" >"$LOG" 2>&1 &
fi
PID=$!

ready=0
for _ in $(seq 1 40); do
	if curl -fsS "http://127.0.0.1:$PORT/api/health" >/tmp/simpletestsuite-tauri-health.json 2>/dev/null; then
		ready=1
		break
	fi
	sleep 1
done
if [ "$ready" != 1 ]; then
	echo "Tauri backend did not become ready" >&2
	cat "$LOG" >&2
	exit 1
fi
echo "health: $(cat /tmp/simpletestsuite-tauri-health.json)"
curl -fsS "http://127.0.0.1:$PORT/" | grep -q "Twój warsztat"
echo "Tauri AppImage smoke test passed."
