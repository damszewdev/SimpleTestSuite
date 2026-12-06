#!/bin/sh
# Smoke-test the Kirigami AppImage: it must stay up and load the QML shell.
set -eu
APP=${1:?usage: smoke-test-kirigami-appimage.sh /path/to/AppImage}
DATA=$(mktemp -d -t simpletestsuite-kirigami.XXXXXX)
LOG=$(mktemp -t simpletestsuite-kirigami.XXXXXX.log)
export APPIMAGE_EXTRACT_AND_RUN=1
export STS_DATA_DIR="$DATA"
export QT_QUICK_CONTROLS_STYLE=org.kde.desktop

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

sleep 10
if ! kill -0 "$PID" 2>/dev/null; then
    echo "Kirigami application exited during startup" >&2
    cat "$LOG" >&2
    exit 1
fi
if grep -qE "failed to load component|Could not load the Qt platform plugin|Traceback" "$LOG"; then
    echo "Kirigami application reported a startup error" >&2
    cat "$LOG" >&2
    exit 1
fi
echo "Kirigami AppImage smoke test passed."
