#!/bin/sh
# Build the native Qt/PySide6 desktop app into an AppImage.
set -eu

ROOT=$(CDPATH= cd -- "$(dirname "$0")/.." && pwd)
OUT="$ROOT/dist-qt"
BUILD="$ROOT/build/qt"
APPDIR="$BUILD/SimpleTestSuite.AppDir"
PYTHON="${PYTHON:-$ROOT/.venv/bin/python}"
PYINSTALLER="${PYINSTALLER:-$ROOT/.venv/bin/pyinstaller}"
ARCH=$(uname -m)

if [ ! -x "$PYTHON" ] || [ ! -x "$PYINSTALLER" ]; then
	echo "PyInstaller virtualenv not found; run make install and pip install '.[qt]'" >&2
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

echo "Building the Qt desktop app with PyInstaller..."
echo "---------------------------------------------------------------"
rm -rf "$BUILD"
PYTHONPATH="$ROOT/src" "$PYINSTALLER" \
	--noconfirm --clean --onedir --name SimpleTestSuite \
	--distpath "$BUILD/dist" \
	--workpath "$BUILD/work" \
	--specpath "$BUILD" \
	--paths "$ROOT/src" \
	--collect-all simpletestsuite \
	--collect-all typst \
	--collect-all pypdfium2 \
	--collect-all cv2 \
	--collect-submodules uvicorn \
	--hidden-import multipart \
	--hidden-import multipart.multipart \
	"$ROOT/packaging/qt/entry.py"

APP="$BUILD/dist/SimpleTestSuite"
test -x "$APP/SimpleTestSuite"

echo "Assembling the AppImage..."
echo "---------------------------------------------------------------"
rm -rf "$APPDIR"
mkdir -p \
	"$APPDIR/usr/lib/simpletestsuite" \
	"$APPDIR/usr/share/applications" \
	"$APPDIR/usr/share/icons/hicolor/256x256/apps"
cp -a "$APP/." "$APPDIR/usr/lib/simpletestsuite/"
cp "$ROOT/desktop/assets/icon.png" "$APPDIR/SimpleTestSuite.png"
cp "$ROOT/desktop/assets/icon.png" "$APPDIR/.DirIcon"
cp "$ROOT/desktop/assets/icon.png" "$APPDIR/usr/share/icons/hicolor/256x256/apps/SimpleTestSuite.png"

cat > "$APPDIR/SimpleTestSuite.desktop" <<'DESKTOP'
[Desktop Entry]
Type=Application
Name=SimpleTestSuite (Qt)
Comment=Local question bank, exams and OMR results
Exec=AppRun
Icon=SimpleTestSuite
StartupWMClass=SimpleTestSuite
Terminal=false
Categories=Education;Utility;
DESKTOP
cp "$APPDIR/SimpleTestSuite.desktop" "$APPDIR/usr/share/applications/SimpleTestSuite.desktop"

cat > "$APPDIR/AppRun" <<'APPRUN'
#!/bin/sh
HERE="$(dirname "$(readlink -f "$0")")"
LIB="$HERE/usr/lib/simpletestsuite"
export QT_QPA_PLATFORM_PLUGIN_PATH="$LIB/_internal/PySide6/Qt/plugins/platforms"
export QT_PLUGIN_PATH="$LIB/_internal/PySide6/Qt/plugins"
if [ -n "${DBUS_SESSION_BUS_ADDRESS:-}" ] && [ -n "${XDG_CURRENT_DESKTOP:-}" ]; then
	export QT_QPA_PLATFORMTHEME="${QT_QPA_PLATFORMTHEME:-xdgdesktopportal}"
fi
exec "$LIB/SimpleTestSuite" "$@"
APPRUN
chmod +x "$APPDIR/AppRun"

mkdir -p "$OUT"
ARCH="$ARCH" "$APPIMAGETOOL" "$APPDIR" "$OUT/SimpleTestSuite-Qt-$ARCH.AppImage"
( cd "$OUT" && sha256sum "SimpleTestSuite-Qt-$ARCH.AppImage" > "SimpleTestSuite-Qt-$ARCH.AppImage.sha256" )
ls -lh "$OUT"/SimpleTestSuite-Qt-*.AppImage
