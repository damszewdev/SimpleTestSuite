"""Tests for student-roster CRUD."""

import pytest

from simpletestsuite.core.db import Database
from simpletestsuite.core.services.students import (
    create_student,
    delete_student,
    get_student,
    list_students,
    update_student,
)


@pytest.fixture
def session():
    db = Database(":memory:")
    db.create_all()
    session = db.session()
    yield session
    session.close()
    db.dispose()


def test_create_and_get_student(session):
    student = create_student(
        session,
        first_name="Ada",
        last_name="Lovelace",
        external_id="s-1",
        email="ada@example.com",
        group_name="Group A",
        active=False,
    )
    assert student.id is not None
    assert student.full_name == "Ada Lovelace"
    assert student.email == "ada@example.com"
    assert student.group_name == "Group A"
    assert student.active is False

    session.commit()
    assert get_student(session, student.id) is student
    assert get_student(session, 999) is None


def test_create_student_validation(session):
    with pytest.raises(ValueError, match="first name must not be empty"):
        create_student(session, first_name="", last_name="Smith")
    with pytest.raises(ValueError, match="last name must not be empty"):
        create_student(session, first_name="Ann", last_name="  ")
    session.rollback()

    create_student(session, first_name="Ann", last_name="Smith", external_id="dup")
    with pytest.raises(ValueError, match="already exists"):
        create_student(session, first_name="Other", last_name="Person", external_id="dup")


def test_list_students_filters(session):
    create_student(session, first_name="Ada", last_name="Lovelace", email="ada@x.test", group_name="A", external_id="s1")
    create_student(session, first_name="Grace", last_name="Hopper", email="grace@x.test", group_name="B")
    create_student(session, first_name="Alan", last_name="Turing", email="alan@x.test", group_name="A", active=False)
    session.commit()

    assert [s.full_name for s in list_students(session)] == ["Ada Lovelace", "Grace Hopper"]
    assert [s.full_name for s in list_students(session, active_only=False)] == [
        "Ada Lovelace",
        "Alan Turing",
        "Grace Hopper",
    ]
    assert [s.full_name for s in list_students(session, group="A")] == ["Ada Lovelace"]
    assert [s.full_name for s in list_students(session, group="A", active_only=False)] == [
        "Ada Lovelace",
        "Alan Turing",
    ]
    assert [s.full_name for s in list_students(session, query="ada")] == ["Ada Lovelace"]
    assert [s.full_name for s in list_students(session, query="HOPPER")] == ["Grace Hopper"]
    assert [s.full_name for s in list_students(session, query="alan@x.test", active_only=False)] == ["Alan Turing"]
    assert [s.full_name for s in list_students(session, query="s1")] == ["Ada Lovelace"]
    assert list_students(session, query="nobody") == []


def test_update_student(session):
    student = create_student(session, first_name="Ada", last_name="Lovelace", external_id="s-1")
    session.commit()

    updated = update_student(
        session,
        student.id,
        first_name="Augusta",
        last_name="King",
        external_id="s-2",
        email="augusta@example.com",
        group_name="Group B",
        active=False,
    )
    assert updated is student
    assert updated.full_name == "Augusta King"
    assert updated.external_id == "s-2"
    assert updated.email == "augusta@example.com"
    assert updated.group_name == "Group B"
    assert updated.active is False

    session.commit()
    assert list_students(session, active_only=False)[0].full_name == "Augusta King"


def test_update_student_validation(session):
    first = create_student(session, first_name="Ann", last_name="Smith", external_id="s1")
    second = create_student(session, first_name="Bob", last_name="Jones", external_id="s2")
    session.commit()

    with pytest.raises(ValueError, match="first name must not be empty"):
        update_student(session, first.id, first_name="")
    with pytest.raises(ValueError, match="already exists"):
        update_student(session, first.id, external_id="s2")
    with pytest.raises(ValueError, match="unknown student field"):
        update_student(session, first.id, nickname="x")
    with pytest.raises(ValueError, match="does not exist"):
        update_student(session, 999, first_name="Nobody")
    session.rollback()
    assert get_student(session, first.id).first_name == "Ann"
    assert get_student(session, second.id).external_id == "s2"


def test_delete_student(session):
    student = create_student(session, first_name="Ann", last_name="Smith")
    session.commit()
    assert delete_student(session, student.id) is True
    session.commit()
    assert delete_student(session, student.id) is False
    assert get_student(session, student.id) is None


def test_crud_flushes_without_committing(session):
    student = create_student(session, first_name="Ann", last_name="Smith")
    assert get_student(session, student.id) is student
    session.rollback()
    assert get_student(session, student.id) is None

    student = create_student(session, first_name="Ann", last_name="Smith")
    session.commit()
    update_student(session, student.id, last_name="Changed")
    assert student.last_name == "Changed"
    session.rollback()
    assert get_student(session, student.id).last_name == "Smith"

    delete_student(session, student.id)
    assert get_student(session, student.id) is None
    session.rollback()
    assert get_student(session, student.id) is not None
