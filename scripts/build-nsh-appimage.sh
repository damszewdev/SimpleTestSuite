#!/bin/sh
# Build the native NSH desktop app (GPUI host + bundle + Python backend) into
# an AppImage. No WebView, GTK or WebKit is involved.
set -eu

ROOT=$(CDPATH= cd -- "$(dirname "$0")/.." && pwd)
DESKTOP="$ROOT/desktop"
OUT="$ROOT/dist-nsh"
WORK="$ROOT/dist/gpui-appimage"
APPDIR="$WORK/SimpleTestSuite.AppDir"
NSH="${NSH:-$HOME/.nsh/bin/nsh}"
ARCH=$(uname -m)

if [ ! -x "$NSH" ] && [ -x "$HOME/.local/bin/nsh" ]; then
	NSH="$HOME/.local/bin/nsh"
fi
if [ ! -x "$NSH" ]; then
	echo "NSH CLI not found at $NSH; install it from https://nsh.dev/install.sh" >&2
	exit 1
fi

APPIMAGETOOL="${NSH_APPIMAGETOOL:-}"
APPIMAGETOOL_VERSION=1.9.0
APPIMAGETOOL_SHA256=46fdd785094c7f6e545b61afcfb0f3d98d8eab243f644b4b17698c01d06083d1
if [ -z "$APPIMAGETOOL" ]; then
	APPIMAGETOOL=$(command -v appimagetool || true)
fi
if [ -z "$APPIMAGETOOL" ]; then
	APPIMAGETOOL="$ROOT/.cache/appimagetool-$APPIMAGETOOL_VERSION"
	mkdir -p "$ROOT/.cache"
	if [ ! -x "$APPIMAGETOOL" ]; then
		echo "Downloading appimagetool $APPIMAGETOOL_VERSION..."
		curl -fsSL -o "$APPIMAGETOOL" \
			"https://github.com/AppImage/appimagetool/releases/download/$APPIMAGETOOL_VERSION/appimagetool-x86_64.AppImage"
		chmod +x "$APPIMAGETOOL"
	fi
	printf '%s  %s\n' "$APPIMAGETOOL_SHA256" "$APPIMAGETOOL" | sha256sum -c -
fi

"$ROOT/scripts/build-backend.sh"
"$ROOT/scripts/build-gpui-host.sh"

echo "Building the native NSH bundle..."
echo "---------------------------------------------------------------"
( cd "$DESKTOP" && "$NSH" build App.tsx --release )
test -f "$DESKTOP/.nsh/out/bundle.nshc"

echo "Assembling the AppImage..."
echo "---------------------------------------------------------------"
rm -rf "$APPDIR"
mkdir -p \
	"$APPDIR/usr/bin" \
	"$APPDIR/usr/lib/simpletestsuite/backend" \
	"$APPDIR/usr/share/applications" \
	"$APPDIR/usr/share/icons/hicolor/256x256/apps"

cp "$ROOT/dist/gpui-host/sts-gpui-host" "$APPDIR/usr/bin/sts-gpui-host"
cp "$DESKTOP/.nsh/out/bundle.nshc" "$APPDIR/usr/lib/simpletestsuite/bundle.nshc"
cp -R "$DESKTOP/.nsh/out/assets" "$APPDIR/usr/lib/simpletestsuite/assets" 2>/dev/null || true
cp "$ROOT/dist/backend/sts" "$APPDIR/usr/lib/simpletestsuite/backend/sts"

cp "$DESKTOP/assets/icon.png" "$APPDIR/dev.simpletestsuite.desktop.png"
cp "$DESKTOP/assets/icon.png" "$APPDIR/.DirIcon"
cp "$DESKTOP/assets/icon.png" \
	"$APPDIR/usr/share/icons/hicolor/256x256/apps/dev.simpletestsuite.desktop.png"

cat > "$APPDIR/dev.simpletestsuite.desktop.desktop" <<'DESKTOP_ENTRY'
[Desktop Entry]
Type=Application
Name=SimpleTestSuite
Comment=Local question bank, exams and OMR results
Exec=AppRun
Icon=dev.simpletestsuite.desktop
StartupWMClass=dev.simpletestsuite.desktop
Terminal=false
Categories=Education;Utility;
DESKTOP_ENTRY
cp "$APPDIR/dev.simpletestsuite.desktop.desktop" \
	"$APPDIR/usr/share/applications/dev.simpletestsuite.desktop.desktop"

cat > "$APPDIR/AppRun" <<'APPRUN'
#!/bin/sh
# Start the Python backend, show the native GPUI window, stop the backend.
HERE="$(dirname "$(readlink -f "$0")")"
LIB="$HERE/usr/lib/simpletestsuite"
PORT="${STS_PORT:-8766}"
export STS_PORT="$PORT"
export STS_OPEN_PDF="${STS_OPEN_PDF:-1}"
export PATH="$LIB/backend:$PATH"

STATE="${XDG_STATE_HOME:-$HOME/.local/state}/simpletestsuite"
mkdir -p "$STATE"
"$LIB/backend/sts" serve --port "$PORT" >>"$STATE/backend.log" 2>&1 &
BACKEND=$!

cleanup() {
	kill "$BACKEND" 2>/dev/null || :
	wait "$BACKEND" 2>/dev/null || :
}
trap cleanup EXIT INT TERM

# The UI retries too; this keeps the usual case free of a visible retry.
if command -v curl >/dev/null 2>&1; then
	for _ in $(seq 1 80); do
		curl -fsS "http://127.0.0.1:$PORT/api/health" >/dev/null 2>&1 && break
		kill -0 "$BACKEND" 2>/dev/null || break
		sleep 0.25
	done
else
	sleep 3
fi

"$HERE/usr/bin/sts-gpui-host" \
	--bundle "$LIB/bundle.nshc" \
	--app-id dev.simpletestsuite.desktop \
	--window-size 1280x900
APPRUN
chmod +x "$APPDIR/AppRun"

mkdir -p "$OUT"
ARCH="$ARCH" "$APPIMAGETOOL" "$APPDIR" "$OUT/SimpleTestSuite-$ARCH.AppImage"
( cd "$OUT" && sha256sum "SimpleTestSuite-$ARCH.AppImage" > "SimpleTestSuite-$ARCH.AppImage.sha256" )
ls -lh "$OUT"/SimpleTestSuite-*.AppImage
