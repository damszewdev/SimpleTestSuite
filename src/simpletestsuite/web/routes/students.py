"""Student roster routes."""

from __future__ import annotations

import io

from fastapi import APIRouter, Depends, Request
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from ...services.imports import export_students_csv, import_students_csv
from ...services.open import open_path, write_generated
from ...services.students import (
    create_student,
    delete_student,
    get_student,
    list_students,
    update_student,
)
from ..deps import get_db
from ..errors import friendly_error, friendly_row_error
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
            error=friendly_error(exc),
        )
    return flash_redirect(f"/students/{student.id}/edit", "Uczeń zapisany.")


@router.get("/{student_id}/edit")
def student_edit(student_id: int, request: Request, db: Session = Depends(get_db)):
    student = get_student(db, student_id)
    if student is None:
        return flash_redirect("/students", "Nie znaleziono ucznia.", "bad")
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
            error=friendly_error(exc),
        )
    return flash_redirect("/students", "Uczeń zapisany.")


@router.post("/{student_id}/delete")
def student_delete(student_id: int, db: Session = Depends(get_db)):
    try:
        delete_student(db, student_id)
        db.commit()
    except ValueError as exc:
        db.rollback()
        return flash_redirect("/students", friendly_error(exc), "bad")
    return flash_redirect("/students", "Uczeń usunięty.")


@router.get("/export.csv")
def student_export(db: Session = Depends(get_db)):
    data = export_students_csv(db)
    return StreamingResponse(
        io.BytesIO(data.encode("utf-8")),
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="students.csv"'},
    )


def _student_sample_csv() -> str:
    import csv

    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["external_id", "first_name", "last_name", "email", "group"])
    writer.writerow(["S001", "Anna", "Kowalska", "anna@example.com", "1A"])
    writer.writerow(["S002", "Bartosz", "Nowak", "bartosz@example.com", "1A"])
    writer.writerow(["S003", "Celina", "Wiśniewska", "celina@example.com", "1B"])
    return output.getvalue()


@router.get("/template.csv")
def student_template():
    return StreamingResponse(
        io.BytesIO(_student_sample_csv().encode("utf-8")),
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="przyklad-uczniowie.csv"'},
    )


@router.get("/open-export.csv")
def student_open_export(request: Request, db: Session = Depends(get_db)):
    path = write_generated(
        request.app.state.settings.builds_dir / "exports",
        "uczniowie.csv",
        export_students_csv(db),
    )
    try:
        open_path(path)
    except (OSError, RuntimeError) as exc:
        return flash_redirect("/students", f"Nie udało się otworzyć CSV: {exc}", "bad")
    return flash_redirect("/students", "CSV uczniów otwarty.")


@router.get("/open-sample.csv")
def student_open_sample(request: Request):
    path = write_generated(
        request.app.state.settings.builds_dir / "exports",
        "przyklad-uczniowie.csv",
        _student_sample_csv(),
    )
    try:
        open_path(path)
    except (OSError, RuntimeError) as exc:
        return flash_redirect("/students", f"Nie udało się otworzyć przykładu: {exc}", "bad")
    return flash_redirect("/students", "Przykład CSV otwarty.")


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
        return render(request, "students/import.html", error="Wklej CSV albo wybierz plik.")
    try:
        report = import_students_csv(db, text)
    except ValueError as exc:
        return render(request, "students/import.html", error=friendly_error(exc))
    return render(request, "students/import.html", report=report)
