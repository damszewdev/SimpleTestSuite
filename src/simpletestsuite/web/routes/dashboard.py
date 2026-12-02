"""Dashboard and health page."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ...models import Exam, Question, Session as ExamSession, Student
from ..deps import get_db
from ..errors import friendly_error
from ..templating import render

router = APIRouter()


@router.get("/")
def dashboard(request: Request, db: Session = Depends(get_db)):
    counts = {
        "questions": db.scalar(select(func.count()).select_from(Question)) or 0,
        "students": db.scalar(select(func.count()).select_from(Student)) or 0,
        "exams": db.scalar(select(func.count()).select_from(Exam)) or 0,
        "sessions": db.scalar(select(func.count()).select_from(ExamSession)) or 0,
    }
    recent = list(
        db.scalars(
            select(ExamSession).order_by(ExamSession.created_at.desc()).limit(6)
        )
    )
    return render(request, "dashboard.html", counts=counts, recent=recent)
