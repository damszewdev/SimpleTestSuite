from __future__ import annotations

import pytest

from simpletestsuite.core.db import Database


@pytest.fixture()
def db() -> Database:
    database = Database(":memory:")
    database.create_all()
    yield database
    database.dispose()


@pytest.fixture()
def db_session(db: Database):
    session = db.session()
    yield session
    session.close()
