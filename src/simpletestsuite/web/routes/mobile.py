"""Phone-first scan page for the camera on a mobile browser."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from ...services.sessions import list_sessions
from ..deps import get_db
from ..templating import render

router = APIRouter(tags=["mobile"])


@router.get("/mobile")
def mobile_page(request: Request, db: Session = Depends(get_db)):
    sessions = [item for item in list_sessions(db) if item.copies]
    return render(request, "mobile.html", sessions=sessions)
