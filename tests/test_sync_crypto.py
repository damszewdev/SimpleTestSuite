from __future__ import annotations

import json

import pytest

from simpletestsuite.core.services.sync_crypto import (
    SyncCryptoError,
    create_vault,
    decrypt,
    derive_key,
    encrypt,
    open_json,
    seal_json,
    vault_key,
)


def test_vault_and_envelope_round_trip():
    vault = create_vault("bardzo tajne hasło")
    key = vault_key("bardzo tajne hasło", vault)
    assert len(key) == 32
    payload = {"format": "simpletestsuite.mobile-results", "results": [{"code": "A"}]}
    raw = seal_json(key, payload)
    assert b"mobile-results" not in raw
    assert open_json(key, raw) == payload


def test_wrong_passphrase_is_rejected():
    vault = create_vault("dobre hasło")
    with pytest.raises(SyncCryptoError, match="hasło"):
        vault_key("złe hasło", vault)


def test_tampered_envelope_is_rejected():
    key = derive_key("hasło", b"0123456789abcdef")
    envelope = encrypt(key, b"tajne")
    envelope["data"] = envelope["data"][:-4] + "AAAA"
    with pytest.raises(SyncCryptoError):
        decrypt(key, envelope)


def test_vault_json_has_no_plaintext_secret():
    vault = create_vault("hasło")
    raw = json.dumps(vault)
    assert "hasło" not in raw
    assert "check" in vault


def test_reads_the_android_test_fixture():
    from pathlib import Path

    fixture = json.loads(
        (
            Path(__file__).resolve().parents[1]
            / "android"
            / "app"
            / "src"
            / "test"
            / "resources"
            / "sync-envelope.json"
        ).read_text()
    )
    key = vault_key(fixture["passphrase"], fixture["vault"])
    payload = json.loads(decrypt(key, fixture["envelope"]))
    assert payload["format"] == "simpletestsuite.mobile-results"
    assert payload["answers"] == [1, 2]
