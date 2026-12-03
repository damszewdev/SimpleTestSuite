#!/bin/sh
# Build the Python backend as a single executable for the NSH desktop app.
set -eu

ROOT=$(CDPATH= cd -- "$(dirname "$0")/.." && pwd)
PYTHON="${PYTHON:-$ROOT/.venv/bin/python}"
PYINSTALLER="${PYINSTALLER:-$ROOT/.venv/bin/pyinstaller}"

if [ ! -x "$PYTHON" ]; then
	echo "Python virtualenv not found at $PYTHON; run make install first" >&2
	exit 1
fi
if [ ! -x "$PYINSTALLER" ]; then
	echo "PyInstaller not found at $PYINSTALLER; run make install first" >&2
	exit 1
fi

rm -rf "$ROOT/build/backend" "$ROOT/dist/backend"
PYTHONPATH="$ROOT/src" "$PYINSTALLER" \
	--noconfirm --clean --onefile --name sts \
	--distpath "$ROOT/dist/backend" \
	--workpath "$ROOT/build/backend" \
	--specpath "$ROOT/build/backend" \
	--paths "$ROOT/src" \
	--collect-all simpletestsuite \
	--collect-all typst \
	--collect-all pypdfium2 \
	--collect-all cv2 \
	--collect-submodules uvicorn \
	--hidden-import multipart \
	--hidden-import multipart.multipart \
	"$ROOT/packaging/backend/entry.py"

"$ROOT/dist/backend/sts" --version
echo "Backend written to $ROOT/dist/backend/sts"
