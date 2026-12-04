"""End-to-end encryption for Google Drive sync.

Files are AES-256-GCM envelopes.  The key comes from the sync passphrase and
the random salt of the vault file, so Google only ever sees ciphertext.  The
same format is implemented by the Android scanner.
"""

from __future__ import annotations

import base64
import json
import os
from typing import Any

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC

FORMAT = "simpletestsuite.sync"
VAULT_FORMAT = "simpletestsuite.sync-vault"
VERSION = 1
KDF_ITERATIONS = 210_000
SALT_BYTES = 16
NONCE_BYTES = 12
KEY_BYTES = 32
CHECK = b"simpletestsuite-sync-check"
AAD = b"simpletestsuite.sync:v1"


class SyncCryptoError(ValueError):
    """The vault, the passphrase or an envelope is not usable."""


def _b64(data: bytes) -> str:
    return base64.b64encode(data).decode("ascii")


def _unb64(value: Any, name: str) -> bytes:
    if not isinstance(value, str) or not value:
        raise SyncCryptoError(f"brak pola {name}")
    try:
        return base64.b64decode(value, validate=True)
    except (ValueError, TypeError) as exc:
        raise SyncCryptoError(f"niepoprawne pole {name}") from exc


def derive_key(passphrase: str, salt: bytes, iterations: int = KDF_ITERATIONS) -> bytes:
    if not passphrase:
        raise SyncCryptoError("hasło synchronizacji jest puste")
    if iterations < 100_000:
        raise SyncCryptoError("zbyt mało iteracji KDF")
    kdf = PBKDF2HMAC(
        algorithm=hashes.SHA256(),
        length=KEY_BYTES,
        salt=salt,
        iterations=iterations,
    )
    return kdf.derive(passphrase.encode("utf-8"))


def create_vault(passphrase: str) -> dict:
    salt = os.urandom(SALT_BYTES)
    key = derive_key(passphrase, salt)
    return {
        "format": VAULT_FORMAT,
        "version": VERSION,
        "kdf": {
            "algorithm": "PBKDF2-HMAC-SHA256",
            "salt": _b64(salt),
            "iterations": KDF_ITERATIONS,
        },
        "check": encrypt(key, CHECK),
    }


def vault_key(passphrase: str, vault: dict) -> bytes:
    if not isinstance(vault, dict) or vault.get("format") != VAULT_FORMAT:
        raise SyncCryptoError("to nie jest sejf synchronizacji SimpleTestSuite")
    if int(vault.get("version", 0)) != VERSION:
        raise SyncCryptoError("nieobsługiwana wersja sejfu synchronizacji")
    kdf = vault.get("kdf") or {}
    if kdf.get("algorithm") != "PBKDF2-HMAC-SHA256":
        raise SyncCryptoError("nieobsługiwany KDF sejfu")
    salt = _unb64(kdf.get("salt"), "salt")
    if len(salt) != SALT_BYTES:
        raise SyncCryptoError("niepoprawna długość soli")
    iterations = int(kdf.get("iterations", 0))
    key = derive_key(passphrase, salt, iterations)
    try:
        valid = decrypt(key, vault.get("check")) == CHECK
    except SyncCryptoError as exc:
        raise SyncCryptoError("niepoprawne hasło synchronizacji") from exc
    if not valid:
        raise SyncCryptoError("niepoprawne hasło synchronizacji")
    return key


def encrypt(key: bytes, plaintext: bytes) -> dict:
    nonce = os.urandom(NONCE_BYTES)
    ciphertext = AESGCM(key).encrypt(nonce, plaintext, AAD)
    return {
        "format": FORMAT,
        "version": VERSION,
        "cipher": "AES-256-GCM",
        "nonce": _b64(nonce),
        "data": _b64(ciphertext),
    }


def decrypt(key: bytes, envelope: Any) -> bytes:
    if not isinstance(envelope, dict) or envelope.get("format") != FORMAT:
        raise SyncCryptoError("to nie jest zaszyfrowany plik synchronizacji")
    if int(envelope.get("version", 0)) != VERSION:
        raise SyncCryptoError("nieobsługiwana wersja pliku synchronizacji")
    if envelope.get("cipher") != "AES-256-GCM":
        raise SyncCryptoError("nieobsługiwany szyfr")
    nonce = _unb64(envelope.get("nonce"), "nonce")
    if len(nonce) != NONCE_BYTES:
        raise SyncCryptoError("niepoprawna długość nonce")
    data = _unb64(envelope.get("data"), "data")
    try:
        return AESGCM(key).decrypt(nonce, data, AAD)
    except InvalidTag as exc:
        raise SyncCryptoError("nie można odszyfrować pliku") from exc


def seal_json(key: bytes, payload: Any) -> bytes:
    return json.dumps(encrypt(key, json.dumps(payload, ensure_ascii=False).encode())).encode()


def open_json(key: bytes, raw: bytes) -> Any:
    try:
        envelope = json.loads(raw)
    except (ValueError, UnicodeDecodeError) as exc:
        raise SyncCryptoError("plik synchronizacji nie jest JSON-em") from exc
    return json.loads(decrypt(key, envelope))
