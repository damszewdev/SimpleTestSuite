from __future__ import annotations

from datetime import date

import pytest

from simpletestsuite.core.models import Answer, Copy, Exam, ExamQuestion, Question, Session, Student
from simpletestsuite.core.typst.layout import (
    AnswerSheetBlock,
    FooterBlock,
    PageBreakBlock,
    default_layout,
    parse_layout,
)
from simpletestsuite.core.typst.render import (
    RenderError,
    _short_group,
    render_exam,
    render_layout_preview,
    render_preview_png,
)
from simpletestsuite.core.services.templates import BUILTIN_DIR, BUILTIN_PACKAGE


def _make_exam(session, count: int = 3):
    questions = []
    for index in range(count):
        question = Question(text=f"Question {index + 1}: what is $x_{index}$?", points=1.0 + index)
        for option in range(4):
            question.answers.append(
                Answer(
                    text=f"Option {option} for {index}",
                    is_correct=(option == index % 4),
                    position=option,
                )
            )
        session.add(question)
        questions.append(question)
    session.flush()
    exam = Exam(title="Render test", shuffle_questions=True, shuffle_answers=True, variants=2)
    session.add(exam)
    session.flush()
    for position, question in enumerate(questions):
        session.add(ExamQuestion(exam_id=exam.id, question_id=question.id, position=position))
    session.flush()
    session.refresh(exam)
    exam_session = Session(exam_id=exam.id, name="Session", session_date=date(2026, 12, 2))
    session.add(exam_session)
    session.flush()
    copies = []
    for index, name in enumerate(["Alice Smith", "Bob Jones"]):
        student = Student(first_name=name.split()[0], last_name=name.split()[1], group_name="1A")
        session.add(student)
        session.flush()
        copy = Copy(
            session_id=exam_session.id,
            student_id=student.id,
            variant=index,
            seed=100 + index,
            code=f"TEST-{index + 1:04d}",
        )
        session.add(copy)
        copies.append(copy)
    session.flush()
    return exam, exam_session, copies


def test_short_group_uses_compact_labels():
    assert _short_group("2024 / wykładowa / ćwiczeniowa / klinika") == "2024 / wyk / ćw / ćwpk"
    assert _short_group("kierunek lekarski / 2024 / wykład / ćwiczenia") == (
        "kierunek lekarski / 2024 / wyk / ćw"
    )


def test_render_exam_creates_pdf_and_keys(db_session, tmp_path):
    exam, exam_session, copies = _make_exam(db_session)
    result = render_exam(exam, exam_session, copies, default_layout(), tmp_path)
    assert result.pdf_path.exists()
    assert result.pdf_path.stat().st_size > 1000
    assert set(result.keys) == {copy.code for copy in copies}
    for key in result.keys.values():
        assert key["max_score"] == pytest.approx(6.0)
        assert len(key["questions"]) == 3
        assert all(question["correct"] for question in key["questions"])


def test_render_uses_weak_breaks_and_no_blank_pages(db_session, tmp_path):
    import pypdfium2 as pdfium

    exam, exam_session, copies = _make_exam(db_session)
    result = render_exam(exam, exam_session, copies, default_layout(), tmp_path)
    source = result.workdir.joinpath("main.typ").read_text(encoding="utf-8")
    assert "#pagebreak(weak: true)" in source
    assert "#pagebreak()" not in source
    assert "#rect(width:" in source
    assert "#circle(" not in source
    assert "Kierunek / Rok" not in source
    assert "Podpis studenta" not in source

    document = pdfium.PdfDocument(str(result.pdf_path))
    # Three short questions fit one page; every copy has one question page and
    # one answer sheet page.  A duplicate page break would make six pages.
    assert len(document) == 4
    for page in document:
        text = page.get_textpage().get_text_range().strip()
        assert len(text) > 30


def test_footer_adds_page_numbers_and_ignores_trailing_breaks(db_session, tmp_path):
    import pypdfium2 as pdfium

    layout = default_layout()
    sheet = next(b for b in layout.blocks if isinstance(b, AnswerSheetBlock))
    layout.blocks = [
        block
        for block in layout.blocks
        if block.type not in {"answer_sheet", "footer"}
    ] + [
        sheet,
        PageBreakBlock(),
        FooterBlock(text="{exam_title}"),
    ]
    exam, exam_session, copies = _make_exam(db_session)
    result = render_exam(exam, exam_session, copies, layout, tmp_path)

    document = pdfium.PdfDocument(str(result.pdf_path))
    assert len(document) == 4
    for page in document:
        text = page.get_textpage().get_text_range()
        assert "strona" in text


def test_footer_page_numbers_increment(db_session, tmp_path):
    import pypdfium2 as pdfium

    exam, exam_session, copies = _make_exam(db_session)
    result = render_exam(exam, exam_session, copies, default_layout(), tmp_path)
    document = pdfium.PdfDocument(str(result.pdf_path))
    first = document[0].get_textpage().get_text_range()
    third = document[2].get_textpage().get_text_range()
    assert "strona 1" in first
    assert "strona 3" in third
    assert "strona 1" not in third


def test_render_is_deterministic_for_same_seed(db_session, tmp_path):
    exam, exam_session, copies = _make_exam(db_session)
    first = render_exam(exam, exam_session, copies, default_layout(), tmp_path / "a")
    second = render_exam(exam, exam_session, copies, default_layout(), tmp_path / "b")
    assert first.keys == second.keys


def test_preview_png_is_a_png(db_session, tmp_path):
    exam, exam_session, copies = _make_exam(db_session)
    result = render_exam(exam, exam_session, copies, default_layout(), tmp_path)
    png = render_preview_png(result.pdf_path, page=0, dpi=80)
    assert png.startswith(b"\x89PNG\r\n\x1a\n")


def test_custom_typst_override(db_session, tmp_path):
    exam, exam_session, copies = _make_exam(db_session)
    source = (
        '#let spec = json("spec.json")\n'
        '#set page(width: 100mm, height: 60mm, margin: 5mm)\n'
        '#for c in spec.copies [Custom sheet #c.code]\n'
    )
    result = render_exam(
        exam, exam_session, copies, default_layout(), tmp_path, typst_override=source
    )
    assert result.pdf_path.exists()
    import pypdfium2 as pdfium

    assert len(pdfium.PdfDocument(str(result.pdf_path))) == 1
    assert "Custom sheet" in (tmp_path / "session-1" / "main.typ").read_text()


def test_render_rejects_question_without_correct_answer(db_session, tmp_path):
    exam, exam_session, copies = _make_exam(db_session)
    for answer in exam.questions[0].question.answers:
        answer.is_correct = False
    db_session.flush()
    with pytest.raises(RenderError, match="no correct answer"):
        render_exam(exam, exam_session, copies, default_layout(), tmp_path)


@pytest.mark.parametrize(
    "name",
    [
        "anonimowy",
        "default",
        "egzaminacyjny",
        "karta_7segment",
        "karta_siatka",
        "klasyczny",
        "kolorowy",
        "kompakt",
        "nowoczesny",
    ],
)
def test_every_builtin_template_previews(name, tmp_path):
    import json
    from importlib import resources

    source = (
        resources.files(BUILTIN_PACKAGE)
        .joinpath(BUILTIN_DIR, f"{name}.json")
        .read_text()
    )
    layout = parse_layout(json.loads(source))
    pdf = render_layout_preview(layout, tmp_path)
    assert pdf.exists()


def test_session_renders_separate_questions_and_answer_pdfs_with_duplex_padding(
    db_session, tmp_path
):
    import pypdfium2 as pdfium
    from simpletestsuite.core.services.sessions import (
        render_session,
        session_answers_pdf,
        session_questions_pdf,
    )

    exam, exam_session, copies = _make_exam(db_session)
    exam_session.copies = copies
    exam_session.status = "ready"
    db_session.flush()
    db_session.commit()

    questions_pdf = render_session(db_session, exam_session.id, tmp_path)
    answers_pdf = session_answers_pdf(tmp_path, exam_session.id)
    assert questions_pdf == session_questions_pdf(tmp_path, exam_session.id)
    assert questions_pdf.is_file() and answers_pdf.is_file()
    assert questions_pdf.name == f"session-{exam_session.id}-questions.pdf"
    assert answers_pdf.name == f"session-{exam_session.id}-answer-sheets.pdf"

    questions = pdfium.PdfDocument(str(questions_pdf))
    answers = pdfium.PdfDocument(str(answers_pdf))
    # Each copy has one question page (odd), so one duplex blank page is added
    # after it before the next copy; answer cards are one page per copy.
    assert len(questions) == 4
    assert len(answers) == 2
    question_texts = [
        page.get_textpage().get_text_range() for page in questions
    ]
    assert question_texts[1].strip() == ""
    assert question_texts[3].strip() == ""
    for index in (0, 2):
        text = question_texts[index]
        assert "Render test" in text
        assert f"strona {index + 1}" in text
    for index, text in enumerate(
        page.get_textpage().get_text_range() for page in answers
    ):
        assert "GRUPA:" in text
        assert f"strona {index + 1}" in text


def test_multipage_session_pagination_has_no_footer_only_pages(db_session, tmp_path):
    import re

    import pypdfium2 as pdfium
    from simpletestsuite.core.models import Copy, Student
    from simpletestsuite.core.services.sessions import (
        render_session,
        session_answers_pdf,
        session_questions_pdf,
    )

    questions = []
    for index in range(30):
        question = Question(
            text=f"Pytanie {index + 1}: "
            + (
                f"Bardzo długa treść z matematyką $x^2 + {index}$ i opisem, "
                "który zajmuje kilka linii. "
            )
            * 4,
            points=1.0,
        )
        for option in range(4):
            question.answers.append(
                Answer(
                    text=f"Odpowiedź {option} do pytania {index + 1} " + "tekst " * 5,
                    is_correct=option == 0,
                    position=option,
                )
            )
        db_session.add(question)
        questions.append(question)
    db_session.flush()
    exam = Exam(title="Długi test", variants=1, shuffle_questions=False, shuffle_answers=False)
    db_session.add(exam)
    db_session.flush()
    for position, question in enumerate(questions):
        db_session.add(
            ExamQuestion(exam_id=exam.id, question_id=question.id, position=position)
        )
    db_session.flush()
    session = Session(exam_id=exam.id, name="Wielostronicowy", session_date=date(2026, 12, 16))
    db_session.add(session)
    db_session.flush()
    for index in range(2):
        student = Student(
            first_name=f"Student{index}",
            last_name="Długi",
            external_id=f"DL-{index}",
            group_name="1A",
        )
        db_session.add(student)
        db_session.flush()
        db_session.add(
            Copy(
                session_id=session.id,
                student_id=student.id,
                variant=0,
                seed=index + 1,
                code=f"DLUGI-{index + 1}",
            )
        )
    db_session.flush()
    db_session.commit()

    questions_pdf = render_session(db_session, session.id, tmp_path)
    answers_pdf = session_answers_pdf(tmp_path, session.id)
    assert questions_pdf == session_questions_pdf(tmp_path, session.id)

    for pdf_path, expect_blank in ((questions_pdf, True), (answers_pdf, False)):
        document = pdfium.PdfDocument(str(pdf_path))
        if expect_blank:
            assert len(document) >= 4
        else:
            assert len(document) == 2
        blank_pages = 0
        for page_index, page in enumerate(document):
            text = page.get_textpage().get_text_range()
            if not text.strip():
                assert expect_blank, f"unexpected blank page {page_index + 1}"
                blank_pages += 1
                continue
            match = re.search(r"strona (\d+)", text)
            assert match is not None, f"page {page_index + 1} has no page number"
            assert int(match.group(1)) == page_index + 1
            # A footer-only page would have almost no text besides the footer.
            assert len(text.strip()) > 100
        if expect_blank:
            assert blank_pages >= 1
