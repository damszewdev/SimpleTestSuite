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
wget -q https://raw.githubusercontent.com/pkgforge-dev/Anylinux-AppImages/refs/heads/main/useful-tools/quick-sharun.sh -O quick-sharun
chmod +x quick-sharun

sh ./make-appimage.sh

mkdir -p /out
cp -f "/work/dist-appimage/SimpleTestSuite-$(uname -m).AppImage" /out/
echo "AppImage written to /out/SimpleTestSuite-$(uname -m).AppImage"
