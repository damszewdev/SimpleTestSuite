"""Safety tests for M1: retakes, manual preservation and rebuild status."""

from __future__ import annotations

from simpletestsuite.core.seed import create_demo
from simpletestsuite.core.services.omr import PageRead
from simpletestsuite.core.services.retake import duplicate_session
from simpletestsuite.core.services.review import save_manual_answers
from simpletestsuite.core.services.scans import scan_document
from simpletestsuite.core.services.sessions import (
    get_session,
    grade_session,
    render_session,
)


def _demo_session(db):
    demo = create_demo(db)
    with db.session() as session:
        exam_session = get_session(session, demo["session_id"])
        return demo, session, exam_session


def test_retake_preserves_mixed_student_links(db):
    demo = create_demo(db)
    with db.session() as session:
        source = get_session(session, demo["session_id"])
        source.copies[0].student_id = None
        session.commit()
        retake = duplicate_session(session, demo["session_id"])
        assert len(retake.copies) == len(source.copies) == 4
        linked = [copy.student_id for copy in retake.copies if copy.student_id]
        assert len(linked) == 3
        assert sum(1 for copy in retake.copies if copy.student_id is None) == 1
        codes = {copy.code for copy in source.copies} | {copy.code for copy in retake.copies}
        assert len(codes) == 8


def _manual_copy(session, demo):
    exam_session = get_session(session, demo["session_id"])
    copy = exam_session.copies[0]
    copy.key_data = {
        "questions": [
            {
                "number": 1,
                "question_id": 1,
                "points": 2.0,
                "correct": [0],
                "option_count": 4,
                "original_positions": [0, 1, 2, 3],
                "text": "Question",
                "options": ["A", "B", "C", "D"],
            }
        ],
        "max_score": 2.0,
    }
    save_manual_answers(session, copy, {"1": [0]})
    session.commit()
    return exam_session, copy


def test_rescan_does_not_erase_manual_result(db, monkeypatch):
    demo, session, exam_session = _demo_session(db)
    copy = exam_session.copies[0]
    exam_session, copy = _manual_copy(session, demo)

    def fake_read_document(*_args, **_kwargs):
        return [
            PageRead(
                copy_code=copy.code,
                answers={"1": [1]},
                markers_found=4,
                qr_found=True,
                status="ok",
            )
        ]

    monkeypatch.setattr(
        "simpletestsuite.core.services.scans.read_document", fake_read_document
    )
    outcomes = scan_document(session, demo["session_id"], "/tmp/scan.png", "scan.png")
    assert outcomes[0]["status"] == "manual"
    session.refresh(copy)
    assert copy.result.manual is True
    assert copy.result.answers == {"1": [0]}


def test_grade_session_keeps_manual_audit(db):
    demo, session, _exam_session = _demo_session(db)
    _manual_copy(session, demo)
    count = grade_session(session, demo["session_id"])
    assert count == 1
    copy = get_session(session, demo["session_id"]).copies[0]
    assert copy.result.manual is True
    sources = [entry["source"] for entry in copy.result.details["audit"]]
    assert sources == ["manual", "regrade"]


def test_rebuild_keeps_graded_copy_status(db, tmp_path):
    demo = create_demo(db)
    with db.session() as session:
        exam_session = get_session(session, demo["session_id"])
        exam_session.copies[0].status = "graded"
        session.commit()
        render_session(session, demo["session_id"], tmp_path)
        exam_session = get_session(session, demo["session_id"])
        assert exam_session.copies[0].status == "graded"
        assert exam_session.status == "graded"
        assert exam_session.copies[1].status == "printed"
