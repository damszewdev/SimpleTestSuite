#!/bin/sh
# Deploy and package SimpleTestSuite.  Run inside the Arch build container from
# /work, after /usr/bin/sts and quick-sharun are available.
set -eu

ARCH=$(uname -m)
VERSION=$(python -c 'import simpletestsuite; print(simpletestsuite.__version__)')
export ARCH VERSION

export OUTPATH="${OUTPATH:-/work/dist-appimage}"
export OUTNAME="SimpleTestSuite-$ARCH.AppImage"
export ICON="${ICON:-/work/simpletestsuite.png}"
export DESKTOP="${DESKTOP:-/work/simpletestsuite.desktop}"
export DEPLOY_PYTHON=1
export MAIN_BIN=sts
export STRACE_MODE=1
export STRACE_TIME=3
# The app is a local web server; do not pull in GUI toolkits or OpenGL.
export DEPLOY_OPENGL=0
export DEPLOY_VULKAN=0

mkdir -p "$OUTPATH"

echo "Deploying the application..."
echo "---------------------------------------------------------------"
./quick-sharun /usr/bin/sts

echo "Adding the default-serve hook..."
echo "---------------------------------------------------------------"
mkdir -p AppDir/bin
cp -f ./default-serve.hook AppDir/bin/default-serve.hook

echo "Creating the AppImage..."
echo "---------------------------------------------------------------"
./quick-sharun --make-appimage

echo "Running the quick-sharun smoke test..."
echo "---------------------------------------------------------------"
./quick-sharun --simple-test "$OUTPATH/$OUTNAME" --version || true

echo "AppImage written to $OUTPATH/$OUTNAME"
