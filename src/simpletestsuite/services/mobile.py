"""Pairing details for the phone scanner.

A plain ``sts serve`` listens on loopback only.  When it is started with
``--lan`` (or ``STS_HOST=0.0.0.0``) the phone can reach it over the local
network, and this module works out which address to show and encodes it as a
QR code.  The Tauri and AppImage launchers pass ``--lan`` by default.
"""

from __future__ import annotations

import io
import ipaddress
import socket

import segno

from ..config import Settings

LOOPBACK_HOSTS = {"127.0.0.1", "localhost", "::1"}
WILDCARD_HOSTS = {"0.0.0.0", "::", ""}


def is_loopback(host: str) -> bool:
    return host.strip().lower() in LOOPBACK_HOSTS


def lan_addresses() -> list[str]:
    """Best-effort list of this machine's LAN IPv4 addresses."""

    found: list[str] = []

    def add(value: str) -> None:
        try:
            address = ipaddress.ip_address(value)
        except ValueError:
            return
        if address.version != 4 or address.is_loopback or address.is_link_local:
            return
        if address.is_unspecified or str(address) in found:
            return
        found.append(str(address))

    # The UDP connect does not send anything; it only asks the kernel which
    # local address would be used for an outbound route.
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            sock.connect(("1.1.1.1", 80))
            add(sock.getsockname()[0])
    except OSError:
        pass

    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            add(info[4][0])
    except OSError:
        pass

    return found


def mobile_urls(settings: Settings) -> list[str]:
    """URLs the phone can open, or an empty list on a loopback-only server."""

    host = settings.host.strip()
    if is_loopback(host):
        return []
    hosts = lan_addresses() if host in WILDCARD_HOSTS else [host]
    return [f"http://{address}:{settings.port}/mobile" for address in hosts]


def qr_png(url: str, *, scale: int = 6, border: int = 2) -> bytes:
    buffer = io.BytesIO()
    segno.make(url, error="m", micro=False).save(
        buffer, kind="png", scale=scale, border=border
    )
    return buffer.getvalue()
