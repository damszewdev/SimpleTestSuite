"""JSON API for the native NSH desktop UI."""

from __future__ import annotations

import base64
import tempfile
from datetime import date
from pathlib import Path
from uuid import uuid4

from fastapi import APIRouter, Depends, File, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse, Response
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ... import __version__
from ... import app_settings
from ...models import Exam, Question, Session as ExamSession, Student, Template
from ...services.backup import backup_database
from ...services.google_drive import (
    DriveError,
    authorization_status,
    disconnect,
    start_authorization,
)
from ...services.exams import create_exam, delete_exam, get_exam, list_exams, update_exam
from ...services.imports import (
    export_questions_csv,
    export_students_csv,
    import_questions_csv,
    import_students_csv,
)
from ...services.open import open_path, write_generated
from ...services.question_preview import render_question_preview
from ...services.questions import (
    create_question,
    delete_question,
    get_question,
    list_questions,
    update_question,
)
from ...services.scans import scan_document
from ...services.retake import retake_failed
from ...services.review import review_questions, save_manual_answers
from ...services.sessions import (
    create_session,
    delete_session,
    get_session,
    grade_session,
    list_sessions,
    render_session,
)
from ...services.sync import run_sync
from ...services.sync_crypto import SyncCryptoError
from ...typst.layout import parse_layout
from ...typst.render import render_layout_preview, render_preview_png
from ...services.students import (
    create_student,
    delete_student,
    group_options,
    list_students,
    update_student,
)
from ...services.templates import (
    create_template,
    delete_template,
    get_template,
    list_templates,
    update_template,
)
from ...seed import create_demo
from ..deps import get_db
from ..errors import friendly_error

router = APIRouter(prefix="/api/native", tags=["native"])


def _fail(message: str, status: int = 400):
    return JSONResponse({"error": message}, status_code=status)


def _question(question: Question) -> dict:
    return {
        "id": question.id,
        "external_id": question.external_id,
        "text": question.text,
        "kind": question.kind,
        "category": question.category,
        "tags": list(question.tags or []),
        "difficulty": question.difficulty,
        "points": question.points,
        "explanation": question.explanation,
        "image_path": question.image_path,
        "answers": [
            {"text": answer.text, "is_correct": answer.is_correct}
            for answer in question.answers
        ],
    }


def _student(student: Student) -> dict:
    return {
        "id": student.id,
        "external_id": student.external_id,
        "first_name": student.first_name,
        "last_name": student.last_name,
        "full_name": student.full_name,
        "email": student.email,
        "group": student.group_name,
        "active": student.active,
    }


def _exam(exam: Exam) -> dict:
    return {
        "id": exam.id,
        "title": exam.title,
        "description": exam.description,
        "template_id": exam.template_id,
        "shuffle_questions": exam.shuffle_questions,
        "shuffle_answers": exam.shuffle_answers,
        "variants": exam.variants,
        "negative_points": exam.negative_points,
        "force_unit_points": exam.force_unit_points,
        "variant_mode": exam.variant_mode,
        "separate_answer_sheet": exam.separate_answer_sheet,
        "is_retake": exam.is_retake,
        "question_ids": [link.question_id for link in exam.questions],
        "questions": len(exam.questions),
        "max_score": exam.max_score,
    }


def _session_summary(item: ExamSession) -> dict:
    return {
        "id": item.id,
        "name": item.name,
        "exam": item.exam.title if item.exam else None,
        "date": item.session_date.isoformat(),
        "group": item.group_name,
        "template_id": item.template_id,
        "template": item.template.name if item.template else None,
        "status": item.status,
        "copies": len(item.copies),
        "scanned": len({scan.copy_id for scan in item.scans if scan.copy_id}),
        "graded": sum(
            1
            for copy in item.copies
            if copy.result is not None and copy.result.graded_at is not None
        ),
    }


def _template(template: Template) -> dict:
    return {
        "id": template.id,
        "name": template.name,
        "description": template.description,
        "builtin": template.builtin,
        "layout": template.layout,
        "typst_override": template.typst_override,
    }


def _answers(payload: dict) -> list[dict]:
    answers = []
    for item in payload.get("answers") or []:
        text = str(item.get("text", "")).strip()
        if text:
            answers.append({"text": text, "is_correct": bool(item.get("is_correct"))})
    return answers


def _kind(answers: list[dict]) -> str:
    return "multiple" if sum(1 for answer in answers if answer["is_correct"]) > 1 else "single"


@router.get("/bootstrap")
def bootstrap(request: Request, db: Session = Depends(get_db)):
    settings = request.app.state.settings
    questions = list_questions(db)
    return {
        "version": __version__,
        "settings": {
            "data_dir": str(settings.data_dir),
            "db_path": str(settings.db_path),
            "uploads_dir": str(settings.uploads_dir),
            "builds_dir": str(settings.builds_dir),
        },
        "counts": {
            "questions": len(questions),
            "students": db.scalar(select(func.count()).select_from(Student)) or 0,
            "exams": db.scalar(select(func.count()).select_from(Exam)) or 0,
            "sessions": db.scalar(select(func.count()).select_from(ExamSession)) or 0,
        },
        "sessions": [_session_summary(item) for item in list_sessions(db)[:12]],
        "groups": group_options(db),
        "categories": sorted({q.category for q in questions if q.category}),
        "topics": sorted({tag for q in questions for tag in (q.tags or [])}),
        "exams": [_exam(item) for item in list_exams(db)],
        "templates": [_template(item) for item in list_templates(db)],
    }


@router.get("/questions")
def questions(
    q: str = "",
    category: str = "",
    tag: str = "",
    db: Session = Depends(get_db),
):
    rows = list_questions(
        db,
        query=q or None,
        category=category or None,
        tag=tag or None,
    )
    return {"questions": [_question(row) for row in rows]}


@router.get("/questions/{question_id}")
def question_detail(question_id: int, db: Session = Depends(get_db)):
    question = get_question(db, question_id)
    if question is None:
        return _fail("question not found", 404)
    return _question(question)


@router.post("/questions")
async def question_create(request: Request, db: Session = Depends(get_db)):
    payload = await request.json()
    answers = _answers(payload)
    try:
        question = create_question(
            db,
            text=str(payload.get("text", "")),
            answers=answers,
            external_id=str(payload.get("external_id", "")).strip() or None,
            kind=_kind(answers),
            category=str(payload.get("category", "")).strip() or None,
            tags=payload.get("tags") or [],
            difficulty=int(payload.get("difficulty", 1) or 1),
            points=float(payload.get("points", 1) or 1),
            explanation=str(payload.get("explanation", "")).strip() or None,
            image_path=payload.get("image_path") or None,
        )
        db.commit()
    except (ValueError, TypeError) as exc:
        db.rollback()
        return _fail(friendly_error(exc))
    return _question(question)


@router.put("/questions/{question_id}")
async def question_update(question_id: int, request: Request, db: Session = Depends(get_db)):
    payload = await request.json()
    answers = _answers(payload)
    try:
        question = update_question(
            db,
            question_id,
            text=str(payload.get("text", "")),
            answers=answers,
            external_id=str(payload.get("external_id", "")).strip() or None,
            kind=_kind(answers),
            category=str(payload.get("category", "")).strip() or None,
            tags=payload.get("tags") or [],
            difficulty=int(payload.get("difficulty", 1) or 1),
            points=float(payload.get("points", 1) or 1),
            explanation=str(payload.get("explanation", "")).strip() or None,
            image_path=payload.get("image_path") or None,
        )
        db.commit()
    except (ValueError, TypeError) as exc:
        db.rollback()
        return _fail(friendly_error(exc))
    return _question(question)


@router.delete("/questions/{question_id}")
def question_delete(question_id: int, db: Session = Depends(get_db)):
    try:
        delete_question(db, question_id)
        db.commit()
    except ValueError as exc:
        db.rollback()
        return _fail(friendly_error(exc))
    return {"ok": True}


@router.post("/preview/question")
async def question_preview(request: Request):
    payload = await request.json()
    answers = [
        str(item.get("text", "") if isinstance(item, dict) else item)
        for item in (payload.get("answers") or [])
        if str(item.get("text", "") if isinstance(item, dict) else item).strip()
    ]
    settings = request.app.state.settings
    image_bytes = None
    encoded = payload.get("image_data")
    if isinstance(encoded, str) and encoded:
        try:
            image_bytes = base64.b64decode(encoded, validate=True)
        except ValueError:
            return _fail("nieprawidłowe dane zdjęcia")
    try:
        png = render_question_preview(
            str(payload.get("text", "")),
            answers,
            image_path=payload.get("image_path"),
            image_root=settings.uploads_dir,
            image_bytes=image_bytes,
        )
    except (ValueError, RuntimeError) as exc:
        return _fail(friendly_error(exc))
    return Response(png, media_type="image/png")


@router.post("/questions/{question_id}/image")
async def question_image(question_id: int, request: Request, file: UploadFile = File(...), db: Session = Depends(get_db)):
    question = get_question(db, question_id)
    if question is None:
        return _fail("question not found", 404)
    settings = request.app.state.settings
    suffix = Path(file.filename or "image.png").suffix.lower() or ".png"
    if suffix not in {".png", ".jpg", ".jpeg", ".webp", ".gif"}:
        return _fail("nieobsługiwany format obrazu")
    directory = settings.uploads_dir / "questions"
    directory.mkdir(parents=True, exist_ok=True)
    name = f"{uuid4().hex}{suffix}"
    (directory / name).write_bytes(await file.read())
    question.image_path = f"questions/{name}"
    db.commit()
    return {"ok": True, "image_path": question.image_path}


@router.get("/questions/{question_id}/image")
def question_image_get(question_id: int, request: Request, db: Session = Depends(get_db)):
    question = get_question(db, question_id)
    if question is None or not question.image_path:
        return _fail("question has no image", 404)
    path = request.app.state.settings.uploads_dir / question.image_path
    if not path.is_file():
        return _fail("question image not found", 404)
    return FileResponse(path)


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


@router.get("/exams")
def exams(db: Session = Depends(get_db)):
    return {"exams": [_exam(item) for item in list_exams(db)]}


@router.get("/exams/{exam_id}")
def exam_detail(exam_id: int, db: Session = Depends(get_db)):
    exam = get_exam(db, exam_id)
    if exam is None:
        return _fail("exam not found", 404)
    return _exam(exam)


@router.post("/exams")
async def exam_create(request: Request, db: Session = Depends(get_db)):
    payload = await request.json()
    try:
        exam = create_exam(
            db,
            title=str(payload.get("title", "")),
            question_ids=[int(item) for item in payload.get("question_ids") or []],
            template_id=payload.get("template_id"),
            description=str(payload.get("description", "")).strip() or None,
            shuffle_questions=bool(payload.get("shuffle_questions", True)),
            shuffle_answers=bool(payload.get("shuffle_answers", True)),
            variants=int(payload.get("variants", 1) or 1),
            negative_points=float(payload.get("negative_points", 0) or 0),
            force_unit_points=bool(payload.get("force_unit_points", False)),
            variant_mode=str(payload.get("variant_mode", "student")),
            separate_answer_sheet=bool(payload.get("separate_answer_sheet", False)),
            is_retake=bool(payload.get("is_retake", False)),
        )
        db.commit()
    except (ValueError, TypeError) as exc:
        db.rollback()
        return _fail(friendly_error(exc))
    return _exam(exam)


@router.put("/exams/{exam_id}")
async def exam_update(exam_id: int, request: Request, db: Session = Depends(get_db)):
    payload = await request.json()
    try:
        exam = update_exam(
            db,
            exam_id,
            title=str(payload.get("title", "")),
            question_ids=[int(item) for item in payload.get("question_ids") or []],
            template_id=payload.get("template_id"),
            description=str(payload.get("description", "")).strip() or None,
            shuffle_questions=bool(payload.get("shuffle_questions", True)),
            shuffle_answers=bool(payload.get("shuffle_answers", True)),
            variants=int(payload.get("variants", 1) or 1),
            negative_points=float(payload.get("negative_points", 0) or 0),
            force_unit_points=bool(payload.get("force_unit_points", False)),
            variant_mode=str(payload.get("variant_mode", "student")),
            separate_answer_sheet=bool(payload.get("separate_answer_sheet", False)),
            is_retake=bool(payload.get("is_retake", False)),
        )
        db.commit()
    except (ValueError, TypeError) as exc:
        db.rollback()
        return _fail(friendly_error(exc))
    return _exam(exam)


@router.delete("/exams/{exam_id}")
def exam_delete(exam_id: int, db: Session = Depends(get_db)):
    delete_exam(db, exam_id)
    db.commit()
    return {"ok": True}


@router.get("/sessions")
def sessions(db: Session = Depends(get_db)):
    return {"sessions": [_session_summary(item) for item in list_sessions(db)]}


@router.get("/sessions/{session_id}")
def session_detail(session_id: int, request: Request, db: Session = Depends(get_db)):
    item = get_session(db, session_id)
    if item is None:
        return _fail("session not found", 404)
    preferences = app_settings.load(request.app.state.settings.data_dir)
    pdf = item.copies[0].pdf_path if item.copies else None
    return {
        **_session_summary(item),
        "instructor": preferences.instructor,
        "pdf": pdf,
        "pdf_ready": bool(pdf and Path(pdf).exists()),
        "copies": [
            {
                "id": copy.id,
                "code": copy.code,
                "student": copy.student.full_name if copy.student else None,
                "student_id": copy.student.external_id if copy.student else None,
                "group": copy.student.group_name if copy.student else None,
                "variant": copy.variant,
                "status": copy.status,
                "score": copy.result.score if copy.result else None,
                "max_score": copy.result.max_score if copy.result else None,
                "manual": bool(copy.result and copy.result.manual),
            }
            for copy in item.copies
        ],
    }


@router.post("/sessions")
async def session_create(request: Request, db: Session = Depends(get_db)):
    payload = await request.json()
    try:
        item = create_session(
            db,
            exam_id=int(payload.get("exam_id", 0)),
            name=str(payload.get("name", "")),
            group_name=str(payload.get("group_name", "")).strip() or None,
            session_date=(
                date.fromisoformat(str(payload["date"]))
                if payload.get("date")
                else None
            ),
            anonymous_count=int(payload.get("anonymous_count", 0) or 0) or None,
            notes=str(payload.get("notes", "")).strip() or None,
            template_id=int(payload["template_id"]) if payload.get("template_id") else None,
        )
        db.commit()
    except (ValueError, TypeError) as exc:
        db.rollback()
        return _fail(friendly_error(exc))
    return _session_summary(item)


@router.post("/sessions/{session_id}/build")
def session_build(session_id: int, request: Request, db: Session = Depends(get_db)):
    preferences = app_settings.load(request.app.state.settings.data_dir)
    try:
        pdf = render_session(
            db,
            session_id,
            request.app.state.settings.builds_dir,
            instructor=preferences.instructor,
            image_root=request.app.state.settings.uploads_dir,
        )
    except (ValueError, RuntimeError) as exc:
        db.rollback()
        return _fail(friendly_error(exc))
    return {"ok": True, "pdf": str(pdf)}


@router.post("/sessions/{session_id}/open-pdf")
def session_open_pdf(session_id: int, request: Request, db: Session = Depends(get_db)):
    item = get_session(db, session_id)
    if item is None or not item.copies or not item.copies[0].pdf_path:
        return _fail("session has no PDF")
    try:
        open_path(item.copies[0].pdf_path)
    except (OSError, RuntimeError) as exc:
        return _fail(str(exc))
    return {"ok": True}


@router.post("/sessions/{session_id}/open-results")
def session_open_results(session_id: int, request: Request, db: Session = Depends(get_db)):
    from .sessions import _results_csv

    item = get_session(db, session_id)
    if item is None:
        return _fail("session not found", 404)
    path = write_generated(
        request.app.state.settings.builds_dir / "exports",
        f"wyniki-sesji-{session_id}.csv",
        _results_csv(item),
    )
    try:
        open_path(path)
    except (OSError, RuntimeError) as exc:
        return _fail(str(exc))
    return {"ok": True}


@router.post("/sessions/{session_id}/scan")
async def session_scan(
    session_id: int,
    request: Request,
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
):
    settings = request.app.state.settings
    suffix = Path(file.filename or "scan.png").suffix or ".png"
    destination = settings.uploads_dir / f"native-{uuid4().hex}{suffix}"
    destination.write_bytes(await file.read())
    try:
        outcomes = scan_document(
            db,
            session_id,
            destination,
            file.filename or destination.name,
            dpi=settings.omr_dpi,
            image_dir=settings.uploads_dir / "scans" / f"session-{session_id}",
        )
        db.commit()
    except (ValueError, RuntimeError) as exc:
        db.rollback()
        return _fail(friendly_error(exc))
    finally:
        destination.unlink(missing_ok=True)
    return {"ok": True, "outcomes": outcomes}


@router.post("/sessions/{session_id}/grade")
def session_grade(session_id: int, db: Session = Depends(get_db)):
    try:
        count = grade_session(db, session_id)
        db.commit()
    except (ValueError, RuntimeError) as exc:
        db.rollback()
        return _fail(friendly_error(exc))
    return {"ok": True, "graded": count}


@router.delete("/sessions/{session_id}")
def session_delete(session_id: int, db: Session = Depends(get_db)):
    delete_session(db, session_id)
    db.commit()
    return {"ok": True}


@router.get("/templates")
def templates(db: Session = Depends(get_db)):
    return {"templates": [_template(item) for item in list_templates(db)]}


@router.post("/templates/preview")
async def template_preview(request: Request):
    payload = await request.json()
    target = str(payload.get("target", "test"))
    override = str(payload.get("typst_override") or "").strip() or None
    try:
        layout = parse_layout(payload.get("layout") or {})
        with tempfile.TemporaryDirectory(prefix="sts-preview-") as raw:
            pdf = render_layout_preview(
                layout,
                Path(raw),
                question_count=8,
                max_options=4,
                typst_override=override,
            )
            import pypdfium2 as pdfium

            document = pdfium.PdfDocument(str(pdf))
            page = 0 if target != "answer" else len(document) - 1
            png = render_preview_png(pdf, page=page, dpi=140)
    except (ValueError, TypeError, RuntimeError) as exc:
        return _fail(friendly_error(exc))
    return Response(png, media_type="image/png")


@router.get("/templates/{template_id}")
def template_detail(template_id: int, db: Session = Depends(get_db)):
    item = get_template(db, template_id)
    if item is None:
        return _fail("template not found", 404)
    return _template(item)


@router.put("/templates/{template_id}")
async def template_update(template_id: int, request: Request, db: Session = Depends(get_db)):
    payload = await request.json()
    override = (
        {"typst_override": str(payload["typst_override"]).strip() or None}
        if "typst_override" in payload
        else {}
    )
    try:
        item = update_template(
            db,
            template_id,
            name=payload.get("name"),
            description=payload.get("description"),
            layout=payload.get("layout"),
            **override,
        )
        db.commit()
    except (ValueError, TypeError) as exc:
        db.rollback()
        return _fail(friendly_error(exc))
    return _template(item)


@router.post("/templates/{template_id}/duplicate")
def template_duplicate(template_id: int, db: Session = Depends(get_db)):
    source = get_template(db, template_id)
    if source is None:
        return _fail("template not found", 404)
    names = {item.name for item in list_templates(db)}
    name = f"{source.name} copy"
    counter = 2
    while name in names:
        name = f"{source.name} copy {counter}"
        counter += 1
    item = create_template(
        db,
        name=name,
        layout=source.layout,
        description=source.description,
        typst_override=source.typst_override,
    )
    db.commit()
    return _template(item)


@router.delete("/templates/{template_id}")
def template_delete(template_id: int, db: Session = Depends(get_db)):
    try:
        delete_template(db, template_id)
        db.commit()
    except ValueError as exc:
        db.rollback()
        return _fail(friendly_error(exc))
    return {"ok": True}


@router.post("/questions/import")
async def question_import(file: UploadFile = File(...), db: Session = Depends(get_db)):
    report = import_questions_csv(db, (await file.read()).decode("utf-8-sig"))
    return {"created": report.created, "updated": report.updated, "skipped": report.skipped, "errors": report.errors}


@router.post("/students/import")
async def student_import(file: UploadFile = File(...), db: Session = Depends(get_db)):
    report = import_students_csv(db, (await file.read()).decode("utf-8-sig"))
    return {"created": report.created, "updated": report.updated, "skipped": report.skipped, "errors": report.errors}


@router.post("/questions/open-export")
def question_export(request: Request, db: Session = Depends(get_db)):
    path = write_generated(
        request.app.state.settings.builds_dir / "exports",
        "pytania.csv",
        export_questions_csv(db),
    )
    open_path(path)
    return {"ok": True}


@router.post("/students/open-export")
def student_export(request: Request, db: Session = Depends(get_db)):
    path = write_generated(
        request.app.state.settings.builds_dir / "exports",
        "uczniowie.csv",
        export_students_csv(db),
    )
    open_path(path)
    return {"ok": True}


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


@router.get("/sessions/{session_id}/copies/{copy_id}")
def copy_detail(session_id: int, copy_id: int, db: Session = Depends(get_db)):
    item = get_session(db, session_id)
    if item is None:
        return _fail("session not found", 404)
    copy = next((entry for entry in item.copies if entry.id == copy_id), None)
    if copy is None:
        return _fail("copy not found", 404)
    answers = (copy.result.answers if copy.result else {}) or {}
    questions = review_questions(db, item, copy.key_data or {})
    for question in questions:
        question["selected"] = answers.get(str(question["number"]), [])
    return {
        "copy": {
            "id": copy.id,
            "code": copy.code,
            "student": copy.student.full_name if copy.student else None,
            "student_id": copy.student.external_id if copy.student else None,
            "group": copy.student.group_name if copy.student else None,
            "status": copy.status,
            "score": copy.result.score if copy.result else None,
            "max_score": copy.result.max_score if copy.result else None,
            "manual": bool(copy.result and copy.result.manual),
        },
        "questions": questions,
    }


@router.post("/sessions/{session_id}/copies/{copy_id}/answers")
async def copy_answers(
    session_id: int,
    copy_id: int,
    request: Request,
    db: Session = Depends(get_db),
):
    item = get_session(db, session_id)
    if item is None:
        return _fail("session not found", 404)
    copy = next((entry for entry in item.copies if entry.id == copy_id), None)
    if copy is None:
        return _fail("copy not found", 404)
    payload = await request.json()
    raw = payload.get("answers") or {}
    try:
        answers = {
            str(number): sorted({int(value) for value in values})
            for number, values in raw.items()
        }
        save_manual_answers(
            db,
            copy,
            answers,
            negative_points=item.exam.negative_points if item.exam else 0.0,
        )
        if item.copies and all(entry.status == "graded" for entry in item.copies):
            item.status = "graded"
        db.commit()
    except (ValueError, TypeError) as exc:
        db.rollback()
        return _fail(friendly_error(exc))
    return _session_summary(item)


@router.get("/app-settings")
def get_app_settings(request: Request):
    return app_settings.load(request.app.state.settings.data_dir).as_dict()


@router.put("/app-settings")
async def put_app_settings(request: Request):
    payload = await request.json()
    current = app_settings.load(request.app.state.settings.data_dir)
    values = app_settings.AppSettings.from_dict({**current.as_dict(), **payload})
    app_settings.save(request.app.state.settings.data_dir, values)
    return values.as_dict()


@router.get("/export/questions.csv")
def questions_export_csv(db: Session = Depends(get_db)):
    return Response(
        "\ufeff" + export_questions_csv(db),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="pytania.csv"'},
    )


@router.get("/export/students.csv")
def students_export_csv(db: Session = Depends(get_db)):
    return Response(
        "\ufeff" + export_students_csv(db),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="uczniowie.csv"'},
    )


@router.get("/sessions/{session_id}/results.csv")
def session_results_csv(session_id: int, db: Session = Depends(get_db)):
    from .sessions import _results_csv

    item = get_session(db, session_id)
    if item is None:
        return _fail("session not found", 404)
    return Response(
        "\ufeff" + _results_csv(item),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="wyniki-sesji-{session_id}.csv"'},
    )


@router.get("/sessions/{session_id}/pdf")
def session_pdf(session_id: int, db: Session = Depends(get_db)):
    item = get_session(db, session_id)
    if item is None or not item.copies or not item.copies[0].pdf_path:
        return _fail("session has no PDF")
    path = Path(item.copies[0].pdf_path)
    if not path.exists():
        return _fail("session has no PDF")
    return FileResponse(path, media_type="application/pdf", filename=f"sprawdzian-{session_id}.pdf")


@router.post("/sessions/{session_id}/retake-failed")
async def session_retake_failed(
    session_id: int, request: Request, db: Session = Depends(get_db)
):
    payload = await request.json()
    preferences = app_settings.load(request.app.state.settings.data_dir)
    threshold = float(payload.get("threshold", preferences.pass_threshold) or 0)
    exam_id = payload.get("exam_id")
    if exam_id is None:
        source = get_session(db, session_id)
        title = source.exam.title if source and source.exam else ""
        candidates = [exam for exam in list_exams(db) if exam.is_retake]
        match = next(
            (exam for exam in candidates if title and title in exam.title),
            candidates[0] if candidates else None,
        )
        if match is None:
            return _fail(
                "Brak poprawkowego zbioru pytań. Utwórz go najpierw w Zbiorze pytań "
                "(opcja „Zbiór poprawkowy” i wybór procentu pytań z testu)."
            )
        exam_id = match.id
    try:
        item = retake_failed(
            db,
            session_id,
            threshold=threshold,
            name=str(payload.get("name", "")).strip() or None,
            exam_id=int(exam_id),
        )
        db.commit()
    except (ValueError, TypeError) as exc:
        db.rollback()
        return _fail(friendly_error(exc))
    return _session_summary(item)


@router.post("/demo")
async def demo(request: Request, db: Session = Depends(get_db)):
    try:
        result = create_demo(request.app.state.db, force=True)
    except Exception as exc:
        db.rollback()
        return _fail(friendly_error(exc))
    return {"ok": True, **result}


@router.post("/backup")
def backup(request: Request):
    settings = request.app.state.settings
    destination = settings.builds_dir / "simpletestsuite-backup.sqlite3"
    backup_database(settings.db_path, destination)
    open_path(destination)
    return {"ok": True, "path": str(destination)}


@router.post("/open-data")
def open_data(request: Request):
    open_path(request.app.state.settings.data_dir)
    return {"ok": True}
