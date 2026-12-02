"""Scan uploaded pages and attach the readings to a session."""

from __future__ import annotations

import re
import uuid
from pathlib import Path

import cv2
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import Copy, Result, Scan
from .omr import read_document
from .sessions import get_session, session_geometry


def scan_document(
    session: Session,
    session_id: int,
    file_path: str | Path,
    filename: str,
    *,
    dpi: int = 200,
    auto_grade: bool = True,
    image_dir: str | Path | None = None,
) -> list[dict]:
    exam_session = get_session(session, session_id)
    if exam_session is None:
        raise ValueError(f"session {session_id} not found")
    _layout, geometry = session_geometry(exam_session)
    pages = read_document(file_path, geometry, dpi=dpi)
    copies = {copy.code: copy for copy in exam_session.copies}
    outcomes: list[dict] = []
    for index, page in enumerate(pages, start=1):
        if page.markers_found == 0 and not page.qr_found and len(pages) > 1:
            # A test page from a multi-page PDF has no markers; skip it.  A
            # single uploaded page with no markers is a failed answer sheet and
            # should produce a visible error row.
            continue
        scan = Scan(
            session_id=exam_session.id,
            filename=filename,
            page=index,
            status="error",
            message=page.message or None,
        )
        copy = copies.get(page.copy_code) if page.copy_code else None
        if image_dir is not None and page.warped is not None:
            target = Path(image_dir)
            target.mkdir(parents=True, exist_ok=True)
            raw_code = copy.code if copy else (page.copy_code or "unknown")
            safe_code = re.sub(r"[^A-Za-z0-9_.-]", "_", raw_code)[:48] or "unknown"
            image_path = target / f"{safe_code}-p{index}-{uuid.uuid4().hex[:8]}.png"
            if cv2.imwrite(str(image_path), page.warped):
                # Store only the file name so a restored SQLite backup keeps
                # working when the data directory moves.  The route rebuilds
                # uploads/scans/session-<id>/ from the session id.
                scan.image_path = image_path.name
        if copy is not None:
            scan.copy_id = copy.id
            scan.status = "ok"
            scan.message = (
                f"znaczniki {page.markers_found}/4"
                + ("" if page.qr_found else ", brak kodu QR")
            )
            if copy.result is not None and copy.result.manual:
                # Do not silently destroy a teacher's correction and audit
                # trail with a fresh machine read.
                scan.status = "manual"
                scan.message = "Zachowano ręczne odpowiedzi. Popraw je na stronie arkusza."
            else:
                result = copy.result
                if result is None:
                    result = Result(
                        copy_id=copy.id,
                        answers={},
                        max_score=copy.key_data.get("max_score", 0.0) if copy.key_data else 0.0,
                    )
                    session.add(result)
                    copy.result = result
                result.answers = page.answers
                copy.status = "scanned"
                if auto_grade and copy.key_data:
                    from .grading import apply_grade

                    apply_grade(
                        copy,
                        page.answers,
                        negative_points=exam_session.exam.negative_points,
                    )
                    copy.status = "graded"
                else:
                    result.score = 0.0
                    result.details = {}
                    result.graded_at = None
                    result.manual = False
        elif page.copy_code:
            scan.status = "unknown"
            scan.message = "Ten kod arkusza nie pasuje do tego sprawdzianu."
        else:
            scan.status = "error"
            scan.message = page.message or "Brak kodu arkusza."
        session.add(scan)
        outcomes.append(
            {
                "page": index,
                "status": scan.status,
                "message": scan.message,
                "copy_code": page.copy_code,
                "copy_id": copy.id if copy else None,
                "answers": page.answers,
            }
        )
    if any(row["status"] == "ok" for row in outcomes):
        exam_session.status = (
            "graded"
            if exam_session.copies and all(c.status == "graded" for c in exam_session.copies)
            else "scanned"
        )
    session.commit()
    return outcomes


def copy_code_exists(session: Session, session_id: int, code: str) -> Copy | None:
    return session.scalar(
        select(Copy).where(Copy.session_id == session_id, Copy.code == code)
    )
