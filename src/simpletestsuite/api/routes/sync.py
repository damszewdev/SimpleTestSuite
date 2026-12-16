"""/api/v1 sync endpoints."""

from __future__ import annotations


from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from ...core.services.google_drive import (
    DriveError,
    authorization_status,
    disconnect,
    start_authorization,
)
from ...core.services.sync import run_sync
from ...core.services.sync_crypto import SyncCryptoError
from ..deps import get_db

from .common import _fail

router = APIRouter(prefix="/api/v1", tags=["v1"])


@router.get("/sync/status")
def sync_status(request: Request):
    return authorization_status(request.app.state.settings)


@router.put("/sync/google")
async def sync_google(request: Request):
    payload = await request.json()
    client_id = str(payload.get("client_id", "")).strip()
    client_secret = str(payload.get("client_secret", "")).strip()
    if not client_id or not client_secret:
        return _fail("podaj Client ID i Client secret")
    request.app.state.settings.save_google_credentials(client_id, client_secret)
    return authorization_status(request.app.state.settings)


@router.post("/sync/google/connect")
def sync_connect(request: Request):
    try:
        url = start_authorization(request.app.state.settings)
    except DriveError as exc:
        return _fail(str(exc))
    return {"url": url}


@router.delete("/sync/google")
def sync_disconnect(request: Request):
    disconnect(request.app.state.settings)
    return authorization_status(request.app.state.settings)


@router.post("/sync/run")
async def sync_run(request: Request, db: Session = Depends(get_db)):
    payload = await request.json()
    try:
        summary = run_sync(
            db, request.app.state.settings, str(payload.get("passphrase", ""))
        )
    except (DriveError, SyncCryptoError, ValueError) as exc:
        db.rollback()
        return _fail(str(exc))
    return {"ok": True, **summary}
