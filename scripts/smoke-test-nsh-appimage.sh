#!/bin/sh
# Smoke-test the native NSH AppImage: the backend health check and the native
# JSON API are the objective signals; the GPUI host must stay up.
set -eu
APP=${1:?usage: smoke-test-nsh-appimage.sh /path/to/AppImage}
PORT=${2:-8877}
LOG=$(mktemp -t simpletestsuite-nsh.XXXXXX.log)
DATA=$(mktemp -d -t simpletestsuite-nsh-data.XXXXXX)
export APPIMAGE_EXTRACT_AND_RUN=1
export STS_OPEN_PDF=0
export STS_PORT=$PORT
export STS_DATA_DIR=$DATA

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
for _ in $(seq 1 60); do
	if curl -fsS "http://127.0.0.1:$PORT/api/health" >/tmp/simpletestsuite-nsh-health.json 2>/dev/null; then
		ready=1
		break
	fi
	sleep 1
done
if [ "$ready" != 1 ]; then
	echo "NSH backend did not become ready" >&2
	cat "$LOG" >&2
	exit 1
fi
echo "health: $(cat /tmp/simpletestsuite-nsh-health.json)"

curl -fsS "http://127.0.0.1:$PORT/api/native/bootstrap" >/tmp/simpletestsuite-nsh-bootstrap.json
grep -q '"version"' /tmp/simpletestsuite-nsh-bootstrap.json
grep -q '"sessions"' /tmp/simpletestsuite-nsh-bootstrap.json
curl -fsS "http://127.0.0.1:$PORT/api/native/sync/status" | grep -q '"configured"'

sleep 5
if ! pgrep -f sts-gpui-host >/dev/null 2>&1; then
	echo "GPUI host did not stay running" >&2
	cat "$LOG" >&2
	exit 1
fi
curl -fsS "http://127.0.0.1:$PORT/api/health" >/dev/null
echo "NSH AppImage smoke test passed."
