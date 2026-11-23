from __future__ import annotations

import duckdb
import pytest

from tutor import datagen


@pytest.fixture(scope="session")
def practice_db(tmp_path_factory):
    path = tmp_path_factory.mktemp("data") / "practice.duckdb"
    datagen.build(path)
    return path


@pytest.fixture()
def con(practice_db):
    connection = duckdb.connect(str(practice_db), read_only=True)
    yield connection
    connection.close()
