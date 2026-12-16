"""/api/v1 optional Supabase cloud sync endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from ...core.services.supabase import (
    SupabaseError,
    SupabaseHttpError,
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
    return supabase_status(request.app.state.settings)


@router.post("/supabase/login")
async def login(request: Request):
    payload = await request.json()
    try:
        return login_supabase(
            request.app.state.settings,
            str(payload.get("email", "")),
            str(payload.get("password", "")),
        )
    except SupabaseError as exc:
        return _fail(str(exc))


@router.post("/supabase/logout")
def logout(request: Request):
    return logout_supabase(request.app.state.settings)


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
            request.app.state.settings, str(payload.get("passphrase", ""))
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
        )
    except (SupabaseError, SupabaseHttpError) as exc:
        return _fail(str(exc))
