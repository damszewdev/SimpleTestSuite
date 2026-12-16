"""Tests for question-bank CRUD and validation."""

import pytest

from simpletestsuite.core.db import Database
from simpletestsuite.core.services.questions import (
    create_question,
    delete_question,
    get_question,
    list_questions,
    question_to_dict,
    update_question,
)


@pytest.fixture
def session():
    db = Database(":memory:")
    db.create_all()
    session = db.session()
    yield session
    session.close()
    db.dispose()


def answers(*correct):
    return [
        {"text": f"Option {index + 1}", "is_correct": flag}
        for index, flag in enumerate(correct)
    ]


def test_create_and_get_question(session):
    question = create_question(
        session,
        text="What is 2 + 2?",
        answers=answers(True, False, False),
        external_id="q-1",
        category="math",
        tags=["arithmetic", "basic"],
        difficulty=2,
        points=1.5,
        explanation="Four.",
        image_path="images/q1.png",
    )
    assert question.id is not None
    assert question.external_id == "q-1"
    assert question.category == "math"
    assert question.tags == ["arithmetic", "basic"]
    assert (question.difficulty, question.points) == (2, 1.5)
    assert question.explanation == "Four."
    assert question.image_path == "images/q1.png"
    assert [a.position for a in question.answers] == [0, 1, 2]
    assert [a.is_correct for a in question.answers] == [True, False, False]

    session.commit()
    assert get_question(session, question.id) is question
    assert get_question(session, 999) is None


@pytest.mark.parametrize(
    ("text", "answer_list", "kind", "message"),
    [
        ("", answers(True, False), "single", "text must not be empty"),
        ("   ", answers(True, False), "single", "text must not be empty"),
        ("Valid", answers(True), "single", "at least two answers"),
        ("Valid", [], "single", "at least two answers"),
        ("Valid", [{"text": "A", "is_correct": True}, {"text": " ", "is_correct": False}], "single", "answer 2 text must not be empty"),
        ("Valid", answers(False, False), "single", "at least one correct answer"),
        ("Valid", answers(True, True), "single", "exactly one correct answer"),
        ("Valid", answers(True, False), "fill", "kind must be"),
        ("Valid", [{"text": "A"}, {"text": "B", "is_correct": True}], "single", "missing 'is_correct'"),
    ],
)
def test_create_question_validation(session, text, answer_list, kind, message):
    with pytest.raises(ValueError, match=message):
        create_question(session, text=text, answers=answer_list, kind=kind)
    session.rollback()


def test_create_question_with_multiple_correct(session):
    question = create_question(
        session, text="Select primes", answers=answers(True, False, True), kind="multiple"
    )
    assert question.correct_positions == [0, 2]


def test_duplicate_external_id_is_rejected(session):
    create_question(session, text="First", answers=answers(True, False), external_id="dup")
    with pytest.raises(ValueError, match="already exists"):
        create_question(session, text="Second", answers=answers(True, False), external_id="dup")


def test_list_questions_filters_and_pagination(session):
    create_question(session, text="Alpha question", answers=answers(True, False), category="math", tags=["a", "shared"])
    create_question(session, text="Beta question", answers=answers(True, False), category="physics", tags=["b", "shared"])
    create_question(session, text="Gamma", answers=answers(True, False), category="math", tags=["c"])
    create_question(session, text="delta ALPHA", answers=answers(True, False), category="math", tags=["a"])

    assert [q.text for q in list_questions(session)] == [
        "Alpha question",
        "Beta question",
        "Gamma",
        "delta ALPHA",
    ]
    assert [q.text for q in list_questions(session, query="alpha")] == [
        "Alpha question",
        "delta ALPHA",
    ]
    assert [q.text for q in list_questions(session, category="math")] == [
        "Alpha question",
        "Gamma",
        "delta ALPHA",
    ]
    assert [q.text for q in list_questions(session, tag="shared")] == [
        "Alpha question",
        "Beta question",
    ]
    assert [q.text for q in list_questions(session, limit=2, offset=1)] == [
        "Beta question",
        "Gamma",
    ]
    assert list_questions(session, query="nothing") == []


def test_update_question_scalars_and_answers(session):
    question = create_question(
        session,
        text="Old text",
        answers=answers(True, False),
        external_id="q-7",
        category="old",
        tags=["old"],
        difficulty=1,
        points=1.0,
    )
    session.commit()

    updated = update_question(
        session,
        question.id,
        text="New text",
        category="new",
        tags=["fresh", "tag"],
        difficulty=3,
        points=2.5,
        explanation="Now explained.",
        external_id="q-7-new",
        kind="multiple",
        answers=[
            {"text": "Yes", "is_correct": True},
            {"text": "No", "is_correct": False},
            {"text": "Maybe", "is_correct": True},
            {"text": "Never", "is_correct": False},
        ],
    )
    assert updated is question
    assert updated.text == "New text"
    assert updated.category == "new"
    assert updated.tags == ["fresh", "tag"]
    assert (updated.difficulty, updated.points) == (3, 2.5)
    assert updated.explanation == "Now explained."
    assert updated.external_id == "q-7-new"
    assert [a.text for a in updated.answers] == ["Yes", "No", "Maybe", "Never"]
    assert [a.position for a in updated.answers] == [0, 1, 2, 3]
    assert updated.correct_positions == [0, 2]

    session.commit()
    shrunk = update_question(
        session,
        question.id,
        answers=[{"text": "Only", "is_correct": True}, {"text": "Other", "is_correct": False}],
        kind="single",
    )
    assert [a.text for a in shrunk.answers] == ["Only", "Other"]
    assert [a.position for a in shrunk.answers] == [0, 1]
    session.commit()
    assert len(get_question(session, question.id).answers) == 2


def test_update_question_validation_does_not_mutate(session):
    question = create_question(session, text="Original", answers=answers(True, False))
    session.commit()
    original = question_to_dict(question)

    with pytest.raises(ValueError, match="exactly one correct"):
        update_question(
            session,
            question.id,
            kind="single",
            answers=[{"text": "A", "is_correct": True}, {"text": "B", "is_correct": True}],
        )
    session.rollback()
    assert question_to_dict(get_question(session, question.id)) == original

    with pytest.raises(ValueError, match="unknown question field"):
        update_question(session, question.id, nope=1)
    with pytest.raises(ValueError, match="does not exist"):
        update_question(session, 999, text="nope")
    with pytest.raises(ValueError, match="must be an integer"):
        update_question(session, question.id, difficulty="high")


def test_question_to_dict(session):
    question = create_question(
        session,
        text="What?",
        answers=answers(False, True),
        external_id="q-dict",
        tags=["x"],
    )
    data = question_to_dict(question)
    assert data["external_id"] == "q-dict"
    assert data["text"] == "What?"
    assert data["tags"] == ["x"]
    assert data["answers"] == [
        {"text": "Option 1", "is_correct": False, "position": 0},
        {"text": "Option 2", "is_correct": True, "position": 1},
    ]
    assert "answers" in data and len(data) > 5


def test_delete_question(session):
    question = create_question(session, text="Delete me", answers=answers(True, False))
    session.commit()
    assert delete_question(session, question.id) is True
    session.commit()
    assert delete_question(session, question.id) is False
    assert get_question(session, question.id) is None


def test_crud_flushes_without_committing(session):
    question = create_question(session, text="Transaction", answers=answers(True, False))
    assert get_question(session, question.id) is question
    session.rollback()
    assert get_question(session, question.id) is None

    question = create_question(session, text="Committed", answers=answers(True, False))
    session.commit()
    update_question(session, question.id, text="Uncommitted change")
    assert question.text == "Uncommitted change"
    session.rollback()
    assert get_question(session, question.id).text == "Committed"

    delete_question(session, question.id)
    assert get_question(session, question.id) is None
    session.rollback()
    assert get_question(session, question.id) is not None
