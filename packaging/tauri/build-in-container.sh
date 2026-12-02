#!/bin/sh
# Build the Tauri desktop shell and package it as an AppImage with
# quick-sharun / Anylinux-AppImages.  Runs inside the Arch container.
set -eu

echo "Installing Tauri and WebKit build dependencies..."
echo "---------------------------------------------------------------"
pacman -Syu --noconfirm \
	base-devel \
	rust \
	cargo \
	webkit2gtk-4.1 \
	gtk3 \
	libsoup3 \
	librsvg \
	openssl \
	libayatana-appindicator \
	pkgconf \
	patchelf \
	strace \
	which \
	wget \
	zsync \
	dbus \
	xorg-server-xvfb \
	python \
	python-pip \
	binutils

echo "Installing debloated Mesa/GTK packages..."
echo "---------------------------------------------------------------"
wget -q https://raw.githubusercontent.com/pkgforge-dev/Anylinux-AppImages/4cbda322b77d72afc750c36b0bdab123a5dda071/useful-tools/get-debloated-pkgs.sh -O /tmp/get-debloated-pkgs.sh
chmod +x /tmp/get-debloated-pkgs.sh
/tmp/get-debloated-pkgs.sh --add-common --prefer-nano

echo "Installing the Python backend into /usr..."
echo "---------------------------------------------------------------"
mkdir -p /work
cp -a /src/. /work/src
python -m pip install --break-system-packages /work/src

echo "Building the Tauri shell..."
echo "---------------------------------------------------------------"
cd /work/src/desktop/src-tauri
cargo build --release
TAURI_BIN=/work/src/desktop/src-tauri/target/release/simpletestsuite-desktop
test -x "$TAURI_BIN"

echo "Preparing AppImage packaging..."
echo "---------------------------------------------------------------"
cp -a /src/packaging/tauri/. /work/
cp -a /src/packaging/appimage/simpletestsuite.png /work/tauri-icon.png
cd /work
wget -q https://raw.githubusercontent.com/pkgforge-dev/Anylinux-AppImages/4cbda322b77d72afc750c36b0bdab123a5dda071/useful-tools/quick-sharun.sh -O quick-sharun
chmod +x quick-sharun

export ARCH="$(uname -m)"
export VERSION="$(python -c 'import simpletestsuite; print(simpletestsuite.__version__)')"
export OUTPATH=/work/dist-tauri
export OUTNAME="SimpleTestSuite-Tauri-$ARCH.AppImage"
export ICON=/work/tauri-icon.png
export DESKTOP=/work/simpletestsuite.desktop
export MAIN_BIN=simpletestsuite-desktop
export DEPLOY_PYTHON=1
export DEPLOY_GTK=1
export DEPLOY_WEBKIT2GTK=1
export GTK_DIR=gtk-3.0
export DEPLOY_OPENGL=0
export DEPLOY_VULKAN=0
export STRACE_MODE=1
export STRACE_TIME=3

mkdir -p "$OUTPATH"
./quick-sharun /usr/bin/sts "$TAURI_BIN"
mkdir -p AppDir/bin
# Quick-sharun reads the default settings from the AppRun; set the sandbox
# escape needed by WebKitGTK in an unprivileged AppImage.
printf '%s\n' 'WEBKIT_DISABLE_SANDBOX_THIS_IS_DANGEROUS=1' >> AppDir/.env

./quick-sharun --make-appimage
./quick-sharun --test "$OUTPATH/$OUTNAME"

mkdir -p /out
cp -f "$OUTPATH/$OUTNAME" /out/
echo "Tauri AppImage written to /out/$OUTNAME"
