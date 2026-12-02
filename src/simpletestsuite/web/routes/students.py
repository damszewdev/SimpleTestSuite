"""Student roster routes."""

from __future__ import annotations

import io

from fastapi import APIRouter, Depends, Request
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from ...services.imports import export_students_csv, import_students_csv
from ...services.students import (
    create_student,
    delete_student,
    get_student,
    list_students,
    update_student,
)
from ..deps import get_db
from ..templating import flash_redirect, render

router = APIRouter(prefix="/students", tags=["students"])


@router.get("")
def student_list(request: Request, q: str = "", group: str = "", db: Session = Depends(get_db)):
    students = list_students(db, query=q or None, group=group or None, active_only=False)
    groups = sorted({s.group_name for s in students if s.group_name})
    return render(
        request,
        "students/list.html",
        students=students,
        q=q,
        group=group,
        groups=groups,
    )


@router.get("/new")
def student_new(request: Request):
    return render(request, "students/form.html", student=None, form={}, error=None)


@router.post("/new")
async def student_create(request: Request, db: Session = Depends(get_db)):
    form = await request.form()
    try:
        student = create_student(
            db,
            first_name=str(form.get("first_name", "")),
            last_name=str(form.get("last_name", "")),
            external_id=str(form.get("external_id", "")).strip() or None,
            email=str(form.get("email", "")).strip() or None,
            group_name=str(form.get("group_name", "")).strip() or None,
            active=form.get("active", "on") == "on",
        )
        db.commit()
    except (ValueError, TypeError) as exc:
        db.rollback()
        return render(
            request,
            "students/form.html",
            student=None,
            form=dict(form),
            error=str(exc),
        )
    return flash_redirect(f"/students/{student.id}/edit", "Student created.")


@router.get("/{student_id}/edit")
def student_edit(student_id: int, request: Request, db: Session = Depends(get_db)):
    student = get_student(db, student_id)
    if student is None:
        return flash_redirect("/students", "Student not found.", "bad")
    return render(
        request,
        "students/form.html",
        student=student,
        form={
            "first_name": student.first_name,
            "last_name": student.last_name,
            "external_id": student.external_id or "",
            "email": student.email or "",
            "group_name": student.group_name or "",
            "active": student.active,
        },
        error=None,
    )


@router.post("/{student_id}/edit")
async def student_update(student_id: int, request: Request, db: Session = Depends(get_db)):
    form = await request.form()
    try:
        update_student(
            db,
            student_id,
            first_name=str(form.get("first_name", "")),
            last_name=str(form.get("last_name", "")),
            external_id=str(form.get("external_id", "")).strip() or None,
            email=str(form.get("email", "")).strip() or None,
            group_name=str(form.get("group_name", "")).strip() or None,
            active=form.get("active", "on") == "on",
        )
        db.commit()
    except (ValueError, TypeError) as exc:
        db.rollback()
        student = get_student(db, student_id)
        return render(
            request,
            "students/form.html",
            student=student,
            form=dict(form),
            error=str(exc),
        )
    return flash_redirect("/students", "Student saved.")


@router.post("/{student_id}/delete")
def student_delete(student_id: int, db: Session = Depends(get_db)):
    try:
        delete_student(db, student_id)
        db.commit()
    except ValueError as exc:
        db.rollback()
        return flash_redirect("/students", str(exc), "bad")
    return flash_redirect("/students", "Student deleted.")


@router.get("/export.csv")
def student_export(db: Session = Depends(get_db)):
    data = export_students_csv(db)
    return StreamingResponse(
        io.BytesIO(data.encode("utf-8")),
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="students.csv"'},
    )


@router.get("/import")
def student_import_form(request: Request):
    return render(request, "students/import.html")


@router.post("/import")
async def student_import(request: Request, db: Session = Depends(get_db)):
    form = await request.form()
    upload = form.get("file")
    text = str(form.get("csv", ""))
    if upload is not None and getattr(upload, "filename", ""):
        text = (await upload.read()).decode("utf-8-sig")
    if not text.strip():
        return render(request, "students/import.html", error="Paste CSV or choose a file.")
    try:
        report = import_students_csv(db, text)
    except ValueError as exc:
        return render(request, "students/import.html", error=str(exc))
    return render(request, "students/import.html", report=report)
