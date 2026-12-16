"""/api/v1 students endpoints."""

from __future__ import annotations


from fastapi import APIRouter, Depends, File, Request, UploadFile
from fastapi.responses import Response
from sqlalchemy.orm import Session

from ...core.services.imports import (
    export_students_csv,
    import_students_csv,
)
from ...core.services.open import open_path, write_generated
from ...core.services.students import (
    create_student,
    delete_student,
    list_students,
    update_student,
)
from ..deps import get_db
from ...core.errors import friendly_error

from .common import _fail
from .serializers import _student

router = APIRouter(prefix="/api/v1", tags=["v1"])


@router.get("/students")
def students(q: str = "", group: str = "", db: Session = Depends(get_db)):
    rows = list_students(db, query=q or None, group=group or None, active_only=False)
    return {"students": [_student(row) for row in rows]}


@router.post("/students")
async def student_create(request: Request, db: Session = Depends(get_db)):
    payload = await request.json()
    try:
        student = create_student(
            db,
            first_name=str(payload.get("first_name", "")),
            last_name=str(payload.get("last_name", "")),
            external_id=str(payload.get("external_id", "")).strip() or None,
            email=str(payload.get("email", "")).strip() or None,
            group_name=str(payload.get("group", "")).strip() or None,
            active=bool(payload.get("active", True)),
        )
        db.commit()
    except (ValueError, TypeError) as exc:
        db.rollback()
        return _fail(friendly_error(exc))
    return _student(student)


@router.put("/students/{student_id}")
async def student_update(student_id: int, request: Request, db: Session = Depends(get_db)):
    payload = await request.json()
    try:
        student = update_student(
            db,
            student_id,
            first_name=str(payload.get("first_name", "")),
            last_name=str(payload.get("last_name", "")),
            external_id=str(payload.get("external_id", "")).strip() or None,
            email=str(payload.get("email", "")).strip() or None,
            group_name=str(payload.get("group", "")).strip() or None,
            active=bool(payload.get("active", True)),
        )
        db.commit()
    except (ValueError, TypeError) as exc:
        db.rollback()
        return _fail(friendly_error(exc))
    return _student(student)


@router.delete("/students/{student_id}")
def student_delete(student_id: int, db: Session = Depends(get_db)):
    try:
        delete_student(db, student_id)
        db.commit()
    except ValueError as exc:
        db.rollback()
        return _fail(friendly_error(exc))
    return {"ok": True}


@router.post("/students/import")
async def student_import(file: UploadFile = File(...), db: Session = Depends(get_db)):
    report = import_students_csv(db, (await file.read()).decode("utf-8-sig"))
    return {"created": report.created, "updated": report.updated, "skipped": report.skipped, "errors": report.errors}


@router.post("/students/open-export")
def student_export(request: Request, db: Session = Depends(get_db)):
    path = write_generated(
        request.app.state.settings.builds_dir / "exports",
        "uczniowie.csv",
        export_students_csv(db),
    )
    open_path(path)
    return {"ok": True}


@router.get("/export/students.csv")
def students_export_csv(db: Session = Depends(get_db)):
    return Response(
        "\ufeff" + export_students_csv(db),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="uczniowie.csv"'},
    )
