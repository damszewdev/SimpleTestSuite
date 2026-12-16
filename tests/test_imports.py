"""Tests for CSV import/export of questions and students."""

import csv
import io

import pytest

from simpletestsuite.core.db import Database
from simpletestsuite.core.services.imports import (
    QUESTION_HEADER,
    STUDENT_HEADER,
    ImportReport,
    export_questions_csv,
    export_students_csv,
    import_questions_csv,
    import_students_csv,
)
from simpletestsuite.core.services.questions import list_questions, question_to_dict


@pytest.fixture
def db():
    database = Database(":memory:")
    database.create_all()
    yield database
    database.dispose()


@pytest.fixture
def session(db):
    session = db.session()
    yield session
    session.close()


def make_csv(header, rows):
    output = io.StringIO(newline="")
    writer = csv.writer(output, lineterminator="\n")
    writer.writerow(header)
    writer.writerows(rows)
    return output.getvalue()


def question_row(
    external_id="",
    text="Question",
    kind="single",
    category="math",
    tags="one;two",
    difficulty="2",
    points="1.5",
    explanation="Because.",
    options=("First", "Second", "Third", "", "", ""),
    correct="A",
):
    options = tuple(options) + ("",) * (6 - len(options))
    return [
        external_id,
        text,
        kind,
        category,
        tags,
        difficulty,
        points,
        explanation,
        *options,
        correct,
    ]


def student_row(external_id="", first="Ada", last="Lovelace", email="ada@x.test", group="A"):
    return [external_id, first, last, email, group]


def test_import_report_defaults():
    report = ImportReport()
    assert (report.created, report.updated, report.skipped) == (0, 0, 0)
    assert report.errors == []
    other = ImportReport()
    report.errors.append("row 2: bad")
    assert other.errors == []


def test_import_and_export_questions_round_trip(session):
    csv_text = make_csv(
        QUESTION_HEADER,
        [
            question_row("q1", "What is 2+2?", options=("Four", "Five", "Six"), correct="A"),
            question_row(
                "q2",
                "Choose primes",
                kind="multiple",
                tags="numbers;hard",
                difficulty="3",
                points="2",
                explanation="",
                options=("2", "3", "4", "5"),
                correct="A,B,D",
            ),
        ],
    )
    report = import_questions_csv(session, csv_text)
    assert (report.created, report.updated, report.skipped, report.errors) == (2, 0, 0, [])

    questions = list_questions(session)
    assert [q.external_id for q in questions] == ["q1", "q2"]
    assert questions[0].tags == ["one", "two"]
    assert (questions[0].difficulty, questions[0].points) == (2, 1.5)
    assert [a.text for a in questions[0].answers] == ["Four", "Five", "Six"]
    assert questions[0].correct_positions == [0]
    assert questions[1].correct_positions == [0, 1, 3]
    assert questions[1].explanation is None

    exported = export_questions_csv(session)
    assert exported.splitlines()[0] == ",".join(QUESTION_HEADER)

    second_db = Database(":memory:")
    second_db.create_all()
    try:
        with second_db.session() as other:
            other_report = import_questions_csv(other, exported)
            assert (other_report.created, other_report.updated, other_report.skipped) == (2, 0, 0)
            without_ids = lambda q: {
                key: value for key, value in question_to_dict(q).items() if key != "id"
            }
            assert [without_ids(q) for q in list_questions(other)] == [
                without_ids(q) for q in questions
            ]
            assert export_questions_csv(other) == exported
    finally:
        second_db.dispose()


def test_question_upsert_by_external_id(session):
    first = make_csv(QUESTION_HEADER, [question_row("q1", "Original", correct="A")])
    assert import_questions_csv(session, first).created == 1
    session.commit()

    second = make_csv(
        QUESTION_HEADER,
        [
            question_row("q1", "Revised", options=("Yes", "No"), correct="B"),
            question_row(text="No external id", options=("Yes", "No"), correct="A"),
        ],
    )
    report = import_questions_csv(session, second)
    assert (report.created, report.updated, report.skipped, report.errors) == (1, 1, 0, [])

    questions = list_questions(session)
    assert len(questions) == 2
    assert questions[0].external_id == "q1"
    assert questions[0].text == "Revised"
    assert [a.text for a in questions[0].answers] == ["Yes", "No"]
    assert questions[0].correct_positions == [1]
    assert questions[1].external_id is None
    assert questions[1].text == "No external id"


def test_question_import_reports_invalid_rows(session):
    csv_text = make_csv(
        QUESTION_HEADER,
        [
            question_row("ok", "Good question", options=("A", "B"), correct="A"),
            question_row("bad-difficulty", "Bad difficulty", difficulty="high"),
            question_row("no-correct", "No correct answer", options=("A", "B"), correct=""),
            question_row("bad-letter", "Bad letter", options=("A", "B"), correct="Z"),
            question_row("missing-option", "Missing option", options=("A", "B"), correct="D"),
            question_row("two-correct", "Two correct", options=("A", "B"), correct="A,B"),
            question_row("one-option", "One option", options=("A", ""), correct="A"),
            question_row("no-text", "", options=("A", "B"), correct="A"),
        ],
    )
    report = import_questions_csv(session, csv_text)
    assert (report.created, report.updated, report.skipped) == (1, 0, 7)
    assert len(report.errors) == 7
    assert all(error.startswith(f"row {number}: ") for number, error in enumerate(report.errors, start=3))
    assert "invalid difficulty" in report.errors[0]
    assert "at least one correct answer" in report.errors[1]
    assert "invalid correct letter" in report.errors[2]
    assert "no matching option" in report.errors[3]
    assert "exactly one correct" in report.errors[4]
    assert "at least two answers" in report.errors[5]
    assert "text must not be empty" in report.errors[6]
    assert [q.external_id for q in list_questions(session)] == ["ok"]


def test_question_import_validates_header(session):
    report = import_questions_csv(session, "external_id,text\nq1,Question\n")
    assert report.skipped == 0
    assert report.errors and report.errors[0].startswith("row 1: missing columns:")
    assert list_questions(session) == []


def test_import_commits_questions_at_end(session, db):
    import_questions_csv(
        session, make_csv(QUESTION_HEADER, [question_row("q1", "Committed", correct="A")])
    )
    with db.session() as other:
        assert [q.text for q in list_questions(other)] == ["Committed"]


def test_import_and_export_students_round_trip(session):
    csv_text = make_csv(
        STUDENT_HEADER,
        [
            student_row("s1", "Ada", "Lovelace", "ada@x.test", "A"),
            student_row("s2", "Grace", "Hopper", "", ""),
        ],
    )
    report = import_students_csv(session, csv_text)
    assert (report.created, report.updated, report.skipped, report.errors) == (2, 0, 0, [])

    exported = export_students_csv(session)
    assert exported.splitlines()[0] == ",".join(STUDENT_HEADER)

    second_db = Database(":memory:")
    second_db.create_all()
    try:
        with second_db.session() as other:
            second_report = import_students_csv(other, exported)
            assert (second_report.created, second_report.updated, second_report.skipped) == (2, 0, 0)
            assert export_students_csv(other) == exported
    finally:
        second_db.dispose()


def test_student_upsert_by_external_id(session):
    import_students_csv(session, make_csv(STUDENT_HEADER, [student_row("s1", "Ada", "Lovelace")]))
    session.commit()

    report = import_students_csv(
        session,
        make_csv(
            STUDENT_HEADER,
            [
                student_row("s1", "Augusta", "King", "augusta@x.test", "B"),
                student_row(first="Bob", last="Jones"),
            ],
        ),
    )
    assert (report.created, report.updated, report.skipped, report.errors) == (1, 1, 0, [])
    rows = list(csv.DictReader(io.StringIO(export_students_csv(session))))
    assert len(rows) == 2
    assert rows[0] == {
        "external_id": "s1",
        "first_name": "Augusta",
        "last_name": "King",
        "email": "augusta@x.test",
        "group": "B",
    }
    assert rows[1]["external_id"] == ""
    assert rows[1]["first_name"] == "Bob"


def test_student_import_reports_invalid_rows(session):
    csv_text = make_csv(
        STUDENT_HEADER,
        [
            student_row("s1", "Ada", "Lovelace"),
            student_row("s2", "", "Smith"),
            student_row("s3", "John", ""),
        ],
    )
    report = import_students_csv(session, csv_text)
    assert (report.created, report.updated, report.skipped) == (1, 0, 2)
    assert len(report.errors) == 2
    assert report.errors[0] == "row 3: first name must not be empty"
    assert report.errors[1] == "row 4: last name must not be empty"
    assert [row["external_id"] for row in csv.DictReader(io.StringIO(export_students_csv(session)))] == ["s1"]


def test_student_import_validates_header(session):
    report = import_students_csv(session, "external_id,name\ns1,Ada\n")
    assert report.skipped == 0
    assert report.errors and report.errors[0].startswith("row 1: missing columns:")
    assert export_students_csv(session).splitlines() == [",".join(STUDENT_HEADER)]


def test_import_commits_students_at_end(session, db):
    import_students_csv(
        session, make_csv(STUDENT_HEADER, [student_row("s1", "Ada", "Lovelace")])
    )
    with db.session() as other:
        rows = list(csv.DictReader(io.StringIO(export_students_csv(other))))
        assert [row["first_name"] for row in rows] == ["Ada"]
