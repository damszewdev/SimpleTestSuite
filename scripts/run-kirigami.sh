#!/bin/sh
# Start the local backend and the experimental Kirigami/QML frontend.
set -eu
ROOT=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
DATA=${STS_DATA_DIR:-"$HOME/.local/share/simpletestsuite"}
PORT=${STS_PORT:-8765}
PY=${STS_KIRIGAMI_PYTHON:-/usr/bin/python3}
LOG=${STS_KIRIGAMI_BACKEND_LOG:-/tmp/simpletestsuite-kirigami-backend.log}

export PYTHONPATH="${STS_KIRIGAMI_PYTHONPATH:+$STS_KIRIGAMI_PYTHONPATH:}$ROOT/src${PYTHONPATH:+:$PYTHONPATH}"
if [ -n "${STS_KIRIGAMI_LD_LIBRARY_PATH:-}" ]; then
    export LD_LIBRARY_PATH="$STS_KIRIGAMI_LD_LIBRARY_PATH${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
fi

if ! "$PY" -c 'import PySide6; raise SystemExit(0 if PySide6.__version__.startswith("6.11") else 1)' 2>/dev/null; then
    if [ "${STS_KIRIGAMI_IN_CONTAINER:-0}" != "1" ] \
        && command -v distrobox >/dev/null 2>&1 \
        && distrobox list 2>/dev/null | grep -qE "[|][[:space:]]+${STS_KIRIGAMI_CONTAINER:-opencode}[[:space:]]+[|]"; then
        echo "Brak systemowego PySide6 6.11 — uruchamiam w distrobox ${STS_KIRIGAMI_CONTAINER:-opencode}." >&2
        exec distrobox enter "${STS_KIRIGAMI_CONTAINER:-opencode}" -- env \
            -u STS_KIRIGAMI_PYTHONPATH \
            -u STS_KIRIGAMI_LD_LIBRARY_PATH \
            STS_KIRIGAMI_IN_CONTAINER=1 \
            STS_DATA_DIR="$DATA" \
            STS_PORT="$PORT" \
            "$ROOT/scripts/run-kirigami.sh" "$@"
    fi
    echo "Kirigami wymaga PySide6 6.11 dopasowanego do systemowego Qt/Kirigami." >&2
    echo "Fedora/Bazzite: sudo dnf install python3-pyside6" >&2
    echo "Albo utwórz kontener: ./scripts/setup-kirigami-distrobox.sh" >&2
    exit 1
fi

if [ -x "$ROOT/.venv/bin/sts" ]; then
    STS="$ROOT/.venv/bin/sts"
elif [ -x "$ROOT/dist/backend/sts" ]; then
    STS="$ROOT/dist/backend/sts"
else
    echo "Nie znaleziono backendu (sts)." >&2
    exit 1
fi

if ! "$PY" - "$PORT" <<'PY' >/dev/null 2>&1
import sys, urllib.request
urllib.request.urlopen(f"http://127.0.0.1:{sys.argv[1]}/api/health", timeout=1)
PY
then
    "$STS" --data-dir "$DATA" serve --host 127.0.0.1 --port "$PORT" >"$LOG" 2>&1 &
    BACKEND_PID=$!
    trap 'kill "$BACKEND_PID" 2>/dev/null || true' EXIT INT TERM
    for _ in $(seq 1 50); do
        if "$PY" - "$PORT" <<'PY' >/dev/null 2>&1
import sys, urllib.request
urllib.request.urlopen(f"http://127.0.0.1:{sys.argv[1]}/api/health", timeout=1)
PY
        then break; fi
        sleep 0.2
    done
fi

export STS_API_URL="http://127.0.0.1:${PORT}"
export QML2_IMPORT_PATH="/usr/lib64/qt6/qml:/usr/lib/qt6/qml${QML2_IMPORT_PATH:+:$QML2_IMPORT_PATH}"
STATUS=0
"$PY" -m simpletestsuite.apps.kirigami.app "$@" || STATUS=$?
if [ -n "${BACKEND_PID:-}" ]; then
    kill "$BACKEND_PID" 2>/dev/null || true
fi
exit "$STATUS"
