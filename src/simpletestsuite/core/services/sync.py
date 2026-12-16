"""Encrypted Google Drive sync between the desktop and the Android scanner."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any

from sqlalchemy.orm import Session

from .. import app_settings
from ..models import Session as ExamSession
from .google_drive import DriveClient, DriveError, access_token
from .grading import apply_grade
from .mobile import RESULTS_FORMAT, mobile_key_payload, session_key_id
from .sessions import list_sessions
from .sync_crypto import (
    SyncCryptoError,
    create_vault,
    open_json,
    seal_json,
    vault_key,
)

VAULT_NAME = "sts-vault.json"
KEY_PREFIX = "sts-key-"
RESULTS_PREFIX = "sts-results-"


def _vault(drive: DriveClient, files: dict[str, dict], passphrase: str) -> tuple[bytes, bool]:
    meta = files.get(VAULT_NAME)
    if meta is not None:
        raw = drive.download(meta["id"])
        try:
            vault = json.loads(raw)
        except (ValueError, UnicodeDecodeError) as exc:
            raise SyncCryptoError("sejf synchronizacji jest uszkodzony") from exc
        return vault_key(passphrase, vault), False
    vault = create_vault(passphrase)
    drive.upload(VAULT_NAME, json.dumps(vault).encode())
    return vault_key(passphrase, vault), True


def _sessions_by_key(db: Session) -> dict[str, ExamSession]:
    result: dict[str, ExamSession] = {}
    for exam_session in list_sessions(db):
        result[session_key_id(exam_session)] = exam_session
    return result


def _scanned_at(value: Any) -> datetime | None:
    if not isinstance(value, str) or not value:
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed


def import_results(
    db: Session,
    payload: Any,
    sessions: dict[str, ExamSession] | None = None,
) -> dict:
    """Merge one decrypted results file into the database."""

    if not isinstance(payload, dict) or payload.get("format") != RESULTS_FORMAT:
        raise ValueError("to nie jest plik wyników SimpleTestSuite")
    if int(payload.get("version", 0)) != 1:
        raise ValueError("nieobsługiwana wersja wyników")
    key_id = str(payload.get("key_id", ""))
    sessions = sessions or _sessions_by_key(db)
    exam_session = sessions.get(key_id)
    if exam_session is None:
        return {"key_id": key_id, "imported": 0, "skipped": len(payload.get("results") or [])}
    copies = {copy.code: copy for copy in exam_session.copies}
    imported = 0
    skipped = 0
    for item in payload.get("results") or []:
        if not isinstance(item, dict):
            skipped += 1
            continue
        copy = copies.get(str(item.get("code", "")))
        if copy is None or not copy.key_data:
            skipped += 1
            continue
        stamp = _scanned_at(item.get("scanned_at"))
        if copy.result is not None:
            if copy.result.manual:
                skipped += 1
                continue
            graded = copy.result.graded_at
            if graded is not None and stamp is not None:
                if graded.tzinfo is None:
                    graded = graded.replace(tzinfo=timezone.utc)
                if stamp <= graded:
                    skipped += 1
                    continue
        answers = item.get("answers") or {}
        if not isinstance(answers, dict):
            skipped += 1
            continue
        result = apply_grade(
            copy,
            answers,
            negative_points=(
                exam_session.exam.negative_points if exam_session.exam else 0.0
            ),
        )
        if stamp is not None:
            result.graded_at = stamp
        details = dict(result.details or {})
        details["mobile"] = {
            "key_id": key_id,
            "scanned_at": item.get("scanned_at"),
            "imported_at": datetime.now(timezone.utc).isoformat(),
        }
        result.details = details
        copy.status = "graded"
        imported += 1
    if exam_session.copies and all(
        copy.status == "graded" for copy in exam_session.copies
    ):
        exam_session.status = "graded"
    return {"key_id": key_id, "imported": imported, "skipped": skipped}


def run_sync(db: Session, settings, passphrase: str) -> dict:
    """Upload every built answer key and merge every mobile results file."""

    if not passphrase:
        raise SyncCryptoError("podaj hasło synchronizacji")
    access = access_token(settings)
    drive = DriveClient(access)
    files = {item["name"]: item for item in drive.files() if item.get("name")}

    key, created_vault = _vault(drive, files, passphrase)
    summary = {
        "vault_created": created_vault,
        "keys_uploaded": 0,
        "results_files": 0,
        "results_imported": 0,
        "results_skipped": 0,
        "errors": [],
    }

    preferences = app_settings.load(settings.data_dir)
    for exam_session in list_sessions(db):
        try:
            payload = mobile_key_payload(
                db,
                exam_session,
                settings.builds_dir,
                preferences=preferences,
            )
        except ValueError:
            continue
        key_id = session_key_id(exam_session)
        name = f"{KEY_PREFIX}{key_id}.sts"
        drive.upload(name, seal_json(key, payload), files.get(name))
        summary["keys_uploaded"] += 1

    sessions = _sessions_by_key(db)
    for name, meta in files.items():
        if not (name.startswith(RESULTS_PREFIX) and name.endswith(".sts")):
            continue
        try:
            payload = open_json(key, drive.download(meta["id"]))
            report = import_results(db, payload, sessions)
        except (SyncCryptoError, ValueError, DriveError) as exc:
            summary["errors"].append(f"{name}: {exc}")
            continue
        summary["results_files"] += 1
        summary["results_imported"] += report["imported"]
        summary["results_skipped"] += report["skipped"]

    db.commit()
    return summary
