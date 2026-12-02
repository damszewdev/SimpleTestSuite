#!/bin/sh
# Build SimpleTestSuite as a portable AppImage inside an Arch Linux container.
# This is the entry point used by scripts/build-appimage.sh.
set -eu

echo "Installing build dependencies..."
echo "---------------------------------------------------------------"
pacman -Syu --noconfirm \
	binutils \
	python \
	python-pip \
	wget \
	patchelf \
	strace \
	which \
	zsync

echo "Installing the application into /usr..."
echo "---------------------------------------------------------------"
mkdir -p /work
cp -a /src/. /work/src
python -m pip install --break-system-packages /work/src

echo "Preparing packaging workspace..."
echo "---------------------------------------------------------------"
cp -a /src/packaging/appimage/. /work/
cd /work
# Pin the quick-sharun revision used for the release build.
QUICK_SHARUN_URL=${QUICK_SHARUN_URL:-https://raw.githubusercontent.com/pkgforge-dev/Anylinux-AppImages/4cbda322b77d72afc750c36b0bdab123a5dda071/useful-tools/quick-sharun.sh}
wget -q "$QUICK_SHARUN_URL" -O quick-sharun
chmod +x quick-sharun

sh ./make-appimage.sh

mkdir -p /out
cp -f "/work/dist-appimage/SimpleTestSuite-$(uname -m).AppImage" /out/
echo "AppImage written to /out/SimpleTestSuite-$(uname -m).AppImage"
