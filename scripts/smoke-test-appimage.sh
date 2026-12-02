#!/bin/sh
# Smoke-test a built AppImage without FUSE.  Starts the local server, checks the
# health endpoint and the HTML pages, then stops it.
set -eu

APP=${1:?usage: smoke-test-appimage.sh /path/to/SimpleTestSuite.appimage}
PORT=${2:-8877}
LOG=$(mktemp -t simpletestsuite-appimage.XXXXXX.log)
export APPIMAGE_EXTRACT_AND_RUN=1

cleanup() {
	if [ -n "${PID:-}" ]; then
		kill "$PID" 2>/dev/null || :
		wait "$PID" 2>/dev/null || :
	fi
}
trap cleanup EXIT INT TERM

echo "Starting $APP on port $PORT ..."
"$APP" serve --port "$PORT" >"$LOG" 2>&1 &
PID=$!

ready=0
count=0
while [ "$count" -lt 40 ]; do
	if curl -fsS "http://127.0.0.1:$PORT/api/health" >/tmp/simpletestsuite-health.json 2>/dev/null; then
		ready=1
		break
	fi
	sleep 1
	count=$((count + 1))
done

if [ "$ready" != 1 ]; then
	echo "server did not become ready; log follows" >&2
	cat "$LOG" >&2
	exit 1
fi

echo "health: $(cat /tmp/simpletestsuite-health.json)"
curl -fsS "http://127.0.0.1:$PORT/" >/tmp/simpletestsuite-index.html
curl -fsS "http://127.0.0.1:$PORT/templates" >/tmp/simpletestsuite-templates.html
grep -q "Your test workshop" /tmp/simpletestsuite-index.html
grep -q "Templates" /tmp/simpletestsuite-templates.html
echo "dashboard and templates pages: OK"
echo "AppImage smoke test passed."
