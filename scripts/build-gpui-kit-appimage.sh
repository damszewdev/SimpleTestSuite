#!/bin/sh
# Build the native GPUI Kit (gpui-shell) desktop app into an AppImage.
set -eu

ROOT=$(CDPATH= cd -- "$(dirname "$0")/.." && pwd)
OUT="$ROOT/dist-gpui-kit"
WORK="$ROOT/build/gpui-kit"
APPDIR="$WORK/SimpleTestSuite.AppDir"
GPUI_SHELL="${GPUI_SHELL:-$HOME/.local/bin/gpui-shell}"
NSH="${NSH:-$HOME/.nsh/bin/nsh}"
ARCH=$(uname -m)

if [ ! -x "$GPUI_SHELL" ]; then
	echo "gpui-shell not found at $GPUI_SHELL; install it from https://gpui-kit.com/shell/install.sh" >&2
	exit 1
fi

APPIMAGETOOL="${APPIMAGETOOL:-}"
APPIMAGETOOL_VERSION=1.9.0
APPIMAGETOOL_SHA256=46fdd785094c7f6e545b61afcfb0f3d98d8eab243f644b4b17698c01d06083d1
if [ -z "$APPIMAGETOOL" ]; then
	APPIMAGETOOL=$(command -v appimagetool || true)
fi
if [ -z "$APPIMAGETOOL" ]; then
	APPIMAGETOOL="$ROOT/.cache/appimagetool-$APPIMAGETOOL_VERSION"
	mkdir -p "$ROOT/.cache"
	if [ ! -x "$APPIMAGETOOL" ]; then
		curl -fsSL -o "$APPIMAGETOOL" \
			"https://github.com/AppImage/appimagetool/releases/download/$APPIMAGETOOL_VERSION/appimagetool-x86_64.AppImage"
		chmod +x "$APPIMAGETOOL"
	fi
	printf '%s  %s\n' "$APPIMAGETOOL_SHA256" "$APPIMAGETOOL" | sha256sum -c -
fi

"$ROOT/scripts/build-backend.sh"

echo "Assembling the GPUI Kit AppImage..."
echo "---------------------------------------------------------------"
rm -rf "$APPDIR"
mkdir -p \
	"$APPDIR/usr/bin" \
	"$APPDIR/usr/lib/simpletestsuite/backend" \
	"$APPDIR/usr/lib/simpletestsuite/gpui-app" \
	"$APPDIR/usr/share/applications" \
	"$APPDIR/usr/share/icons/hicolor/256x256/apps"

cp "$GPUI_SHELL" "$APPDIR/usr/bin/gpui-shell"
cp "$ROOT/dist/backend/sts" "$APPDIR/usr/lib/simpletestsuite/backend/sts"
cp "$ROOT/desktop-gpui-kit/gpui-shell.json" "$ROOT/desktop-gpui-kit/main.js" "$APPDIR/usr/lib/simpletestsuite/gpui-app/"
cp "$ROOT/desktop/assets/icon.png" "$APPDIR/SimpleTestSuite.png"
cp "$ROOT/desktop/assets/icon.png" "$APPDIR/.DirIcon"
cp "$ROOT/desktop/assets/icon.png" "$APPDIR/usr/share/icons/hicolor/256x256/apps/SimpleTestSuite.png"

cat > "$APPDIR/SimpleTestSuite-GPUI-Kit.desktop" <<'DESKTOP'
[Desktop Entry]
Type=Application
Name=SimpleTestSuite (GPUI Kit)
Comment=Local question bank, exams and OMR results
Exec=AppRun
Icon=SimpleTestSuite
StartupWMClass=dev.simpletestsuite.gpui
Terminal=false
Categories=Education;Utility;
DESKTOP
cp "$APPDIR/SimpleTestSuite-GPUI-Kit.desktop" "$APPDIR/usr/share/applications/SimpleTestSuite-GPUI-Kit.desktop"

cat > "$APPDIR/AppRun" <<'APPRUN'
#!/bin/sh
HERE="$(dirname "$(readlink -f "$0")")"
LIB="$HERE/usr/lib/simpletestsuite"
PORT="${STS_PORT:-8766}"
export STS_PORT="$PORT"
export PATH="$LIB/backend:$PATH"
STATE="${XDG_STATE_HOME:-$HOME/.local/state}/simpletestsuite"
mkdir -p "$STATE"
"$LIB/backend/sts" serve --port "$PORT" >>"$STATE/gpui-kit-backend.log" 2>&1 &
BACKEND=$!
cleanup() {
	kill "$BACKEND" 2>/dev/null || :
	wait "$BACKEND" 2>/dev/null || :
}
trap cleanup EXIT INT TERM
if command -v curl >/dev/null 2>&1; then
	for _ in $(seq 1 80); do
		curl -fsS "http://127.0.0.1:$PORT/api/health" >/dev/null 2>&1 && break
		kill -0 "$BACKEND" 2>/dev/null || break
		sleep 0.25
	done
else
	sleep 3
fi
exec "$HERE/usr/bin/gpui-shell" run -d "$LIB/gpui-app" --packaged
APPRUN
chmod +x "$APPDIR/AppRun"

mkdir -p "$OUT"
ARCH="$ARCH" "$APPIMAGETOOL" "$APPDIR" "$OUT/SimpleTestSuite-GPUI-Kit-$ARCH.AppImage"
( cd "$OUT" && sha256sum "SimpleTestSuite-GPUI-Kit-$ARCH.AppImage" > "SimpleTestSuite-GPUI-Kit-$ARCH.AppImage.sha256" )
ls -lh "$OUT"/SimpleTestSuite-GPUI-Kit-*.AppImage
