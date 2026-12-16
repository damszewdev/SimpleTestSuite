"""/api/v1 optional Supabase cloud sync endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from ...core.services.supabase import (
    SupabaseError,
    SupabaseHttpError,
    auto_sync_once,
    configure_auto_sync,
    forget_supabase_passphrase,
    login_supabase,
    logout_supabase,
    pull_supabase_snapshot,
    push_supabase_snapshot,
    save_config,
    supabase_status,
    test_supabase_connection,
)
from ..deps import get_db

from .common import _fail

router = APIRouter(prefix="/api/v1", tags=["v1"])


def _wake_auto(request: Request) -> None:
    wake = getattr(request.app.state.db, "change_event", None)
    if wake is not None:
        wake.set()


@router.get("/supabase/status")
def status(request: Request):
    return supabase_status(request.app.state.settings)


@router.put("/supabase/config")
async def config(request: Request):
    payload = await request.json()
    try:
        save_config(
            request.app.state.settings,
            str(payload.get("url", "")),
            str(payload.get("anon_key", "")),
        )
    except SupabaseError as exc:
        return _fail(str(exc))
    _wake_auto(request)
    return supabase_status(request.app.state.settings)


@router.post("/supabase/login")
async def login(request: Request):
    payload = await request.json()
    try:
        result = login_supabase(
            request.app.state.settings,
            str(payload.get("email", "")),
            str(payload.get("password", "")),
        )
    except SupabaseError as exc:
        return _fail(str(exc))
    _wake_auto(request)
    return result


@router.post("/supabase/logout")
def logout(request: Request):
    result = logout_supabase(request.app.state.settings)
    return result


@router.post("/supabase/test")
def test_connection(request: Request):
    try:
        return test_supabase_connection(request.app.state.settings)
    except SupabaseError as exc:
        return _fail(str(exc))


@router.post("/supabase/push")
async def push(request: Request):
    payload = await request.json()
    try:
        return push_supabase_snapshot(
            request.app.state.settings,
            str(payload.get("passphrase", "")),
            remember=bool(payload.get("remember", False)),
        )
    except SupabaseError as exc:
        return _fail(str(exc))


@router.post("/supabase/pull")
async def pull(request: Request, db: Session = Depends(get_db)):
    payload = await request.json()
    db.close()
    try:
        return pull_supabase_snapshot(
            request.app.state.settings,
            str(payload.get("passphrase", "")),
            request.app.state.db,
            remember=bool(payload.get("remember", False)),
        )
    except (SupabaseError, SupabaseHttpError) as exc:
        return _fail(str(exc))


@router.put("/supabase/auto")
async def auto_config(request: Request):
    payload = await request.json()
    try:
        result = configure_auto_sync(
            request.app.state.settings,
            enabled=payload.get("enabled") if "enabled" in payload else None,
        )
    except SupabaseError as exc:
        return _fail(str(exc))
    _wake_auto(request)
    return result


@router.post("/supabase/sync")
async def sync_now(request: Request, db: Session = Depends(get_db)):
    try:
        payload = await request.json() if await request.body() else {}
    except ValueError:
        payload = {}
    mode = str(payload.get("mode", "auto") or "auto").strip().lower()
    passphrase = str(payload.get("passphrase", ""))
    remember = bool(payload.get("remember", False))
    settings = request.app.state.settings
    if mode not in {"auto", "push", "pull"}:
        return _fail("tryb synchronizacji musi być auto, push albo pull")
    try:
        if mode == "push":
            result = push_supabase_snapshot(
                settings, passphrase, remember=remember
            )
            return {"ok": True, "action": "pushed", **result}
        if mode == "pull":
            db.close()
            result = pull_supabase_snapshot(
                settings, passphrase, request.app.state.db, remember=remember
            )
            return {"ok": True, "action": "pulled", **result}
        db.close()
        return auto_sync_once(
            settings,
            request.app.state.db,
            force=True,
            passphrase=passphrase,
            remember=remember,
        )
    except (SupabaseError, SupabaseHttpError) as exc:
        return _fail(str(exc))


@router.delete("/supabase/passphrase")
def forget_passphrase(request: Request):
    return forget_supabase_passphrase(request.app.state.settings)
