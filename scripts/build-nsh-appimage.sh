#!/bin/sh
# Build the NSH desktop app and bundle the Python backend into an AppImage.
set -eu

ROOT=$(CDPATH= cd -- "$(dirname "$0")/.." && pwd)
DESKTOP="$ROOT/desktop"
OUT="$ROOT/dist-nsh"
NSH="${NSH:-$HOME/.local/bin/nsh}"
ARCH=$(uname -m)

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

echo "Packaging the NSH desktop app..."
echo "---------------------------------------------------------------"
cd "$DESKTOP"
NSH_APPIMAGETOOL="$APPIMAGETOOL" "$NSH" package --target linux --format appimage

APPDIR="$DESKTOP/.nsh/out/SimpleTestSuite.AppDir"
test -d "$APPDIR"
mkdir -p "$APPDIR/backend"
cp "$ROOT/dist/backend/sts" "$APPDIR/backend/sts"

cat > "$APPDIR/AppRun" <<'APPRUN'
#!/bin/sh
HERE="$(dirname "$(readlink -f "$0")")"
export PATH="$HERE/backend:$PATH"
export STS_OPEN_PDF="${STS_OPEN_PDF:-1}"
exec "$HERE/usr/lib/dev.simpletestsuite.desktop/SimpleTestSuite" "$@"
APPRUN
chmod +x "$APPDIR/AppRun"

mkdir -p "$OUT"
ARCH="$ARCH" "$APPIMAGETOOL" "$APPDIR" "$OUT/SimpleTestSuite-$ARCH.AppImage"
( cd "$OUT" && sha256sum "SimpleTestSuite-$ARCH.AppImage" > "SimpleTestSuite-$ARCH.AppImage.sha256" )
ls -lh "$OUT"/SimpleTestSuite-*.AppImage
