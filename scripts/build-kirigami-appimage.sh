#!/bin/sh
# Build the experimental Kirigami/QML frontend as an AppImage.
set -eu

ROOT=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
BUILD="$ROOT/build/kirigami-appimage"
OUT="$ROOT/dist-kirigami"
APPDIR="$BUILD/SimpleTestSuite-Kirigami.AppDir"
VENV="$ROOT/build/kirigami-sys-venv"
NAME=SimpleTestSuite-Kirigami
ARCH=$(uname -m)

if [ "${STS_KIRIGAMI_BUILD_IN_CONTAINER:-0}" != "1" ]; then
    if command -v distrobox >/dev/null 2>&1 \
        && distrobox list 2>/dev/null | grep -qE '[|][[:space:]]+opencode[[:space:]]+[|]'; then
        exec distrobox enter opencode -- env STS_KIRIGAMI_BUILD_IN_CONTAINER=1 \
            "$ROOT/scripts/build-kirigami-appimage.sh"
    fi
    echo "Brak kontenera opencode. Uruchom najpierw ./scripts/setup-kirigami-distrobox.sh" >&2
    exit 1
fi

if [ ! -x "$VENV/bin/pyinstaller" ]; then
    echo "Tworzę venv buildowy (Python 3.15 + systemowe PySide6)..."
    rm -rf "$VENV"
    /usr/bin/python3 -m venv --system-site-packages "$VENV"
    "$VENV/bin/pip" install -q pyinstaller -e "$ROOT" requests
fi

echo "Building the Kirigami app with PyInstaller..."
rm -rf "$BUILD"
PYTHONPATH="$ROOT/src" "$VENV/bin/pyinstaller" \
    --noconfirm --clean --onedir --name "$NAME" \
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
    "$ROOT/packaging/kirigami/entry.py"

APP="$BUILD/dist/$NAME"
test -x "$APP/$NAME"

echo "Assembling the AppImage..."
rm -rf "$APPDIR"
mkdir -p \
    "$APPDIR/usr/lib/simpletestsuite" \
    "$APPDIR/usr/share/applications" \
    "$APPDIR/usr/share/icons/hicolor/256x256/apps"
cp -a "$APP/." "$APPDIR/usr/lib/simpletestsuite/"
cp "$ROOT/desktop/assets/icon.png" "$APPDIR/SimpleTestSuite-Kirigami.png"
cp "$ROOT/desktop/assets/icon.png" "$APPDIR/.DirIcon"
cp "$ROOT/desktop/assets/icon.png" "$APPDIR/usr/share/icons/hicolor/256x256/apps/SimpleTestSuite-Kirigami.png"

cat > "$APPDIR/SimpleTestSuite-Kirigami.desktop" <<'DESKTOP'
[Desktop Entry]
Type=Application
Name=SimpleTestSuite (Kirigami)
Comment=Experimental Kirigami/QML frontend for the local test suite
Exec=AppRun
Icon=SimpleTestSuite-Kirigami
StartupWMClass=SimpleTestSuite
Terminal=false
Categories=Education;Utility;
DESKTOP
cp "$APPDIR/SimpleTestSuite-Kirigami.desktop" "$APPDIR/usr/share/applications/SimpleTestSuite-Kirigami.desktop"

cat > "$APPDIR/AppRun" <<'APPRUN'
#!/bin/sh
HERE="$(dirname "$(readlink -f "$0")")"
LIB="$HERE/usr/lib/simpletestsuite"
export STS_EMBED_BACKEND=1
export QT_QUICK_CONTROLS_STYLE="${QT_QUICK_CONTROLS_STYLE:-org.kde.desktop}"
export LD_LIBRARY_PATH="$LIB/_internal:$LIB/_internal/PySide6/Qt/lib${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
export QT_PLUGIN_PATH="$LIB/_internal/PySide6/Qt/plugins"
export QT_QPA_PLATFORM_PLUGIN_PATH="$LIB/_internal/PySide6/Qt/plugins/platforms"
export QML2_IMPORT_PATH="$LIB/_internal/PySide6/Qt/qml${QML2_IMPORT_PATH:+:$QML2_IMPORT_PATH}"
export XDG_DATA_DIRS="$HERE/usr/share:${XDG_DATA_DIRS:-/usr/local/share:/usr/share}"
if [ -n "${DBUS_SESSION_BUS_ADDRESS:-}" ] && [ -n "${XDG_CURRENT_DESKTOP:-}" ]; then
    export QT_QPA_PLATFORMTHEME="${QT_QPA_PLATFORMTHEME:-xdgdesktopportal}"
fi
exec "$LIB/SimpleTestSuite-Kirigami" "$@"
APPRUN
chmod +x "$APPDIR/AppRun"

APPIMAGETOOL="${APPIMAGETOOL:-}"
TOOL_VERSION=1.9.0
TOOL_SHA256=46fdd785094c7f6e545b61afcfb0f3d98d8eab243f644b4b17698c01d06083d1
if [ -z "$APPIMAGETOOL" ]; then
    APPIMAGETOOL="$ROOT/.cache/appimagetool-$TOOL_VERSION"
    if [ ! -x "$APPIMAGETOOL" ]; then
        mkdir -p "$ROOT/.cache"
        curl -fsSL -o "$APPIMAGETOOL" \
            "https://github.com/AppImage/appimagetool/releases/download/$TOOL_VERSION/appimagetool-x86_64.AppImage"
        chmod +x "$APPIMAGETOOL"
    fi
    printf '%s  %s\n' "$TOOL_SHA256" "$APPIMAGETOOL" | sha256sum -c -
fi

mkdir -p "$OUT"
APPIMAGE_EXTRACT_AND_RUN=1 ARCH="$ARCH" "$APPIMAGETOOL" "$APPDIR" "$OUT/$NAME-$ARCH.AppImage"
( cd "$OUT" && sha256sum "$NAME-$ARCH.AppImage" > "$NAME-$ARCH.AppImage.sha256" )
ls -lh "$OUT/$NAME-$ARCH.AppImage"
