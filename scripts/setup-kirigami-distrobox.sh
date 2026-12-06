#!/bin/sh
# Create the 'opencode' distrobox with system Qt 6.11 + Kirigami packages.
set -eu
NAME=${STS_KIRIGAMI_CONTAINER:-opencode}
IMAGE=${STS_KIRIGAMI_IMAGE:-registry.fedoraproject.org/fedora-toolbox:45}

if ! command -v distrobox >/dev/null 2>&1; then
    echo "Brak distrobox. Zainstaluj distrobox albo użyj systemowego python3-pyside6." >&2
    exit 1
fi

if ! distrobox list 2>/dev/null | grep -qE "[|][[:space:]]+$NAME[[:space:]]+[|]"; then
    distrobox create --name "$NAME" --image "$IMAGE" --yes
fi

distrobox enter "$NAME" -- sudo dnf install -y \
    python3-pyside6 \
    kf6-kirigami \
    kf6-kirigami-addons \
    kf6-qqc2-desktop-style \
    breeze-icon-theme \
    google-noto-sans-fonts \
    binutils \
    desktop-file-utils \
    xorg-x11-server-Xvfb

echo "Kontener '$NAME' gotowy. Uruchom: ./scripts/run-kirigami.sh"
