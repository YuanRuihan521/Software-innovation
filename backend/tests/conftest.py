import os
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.schema import CreateSchema, DropSchema

from backend import main


@pytest.fixture
def api(tmp_path, monkeypatch):
    url = os.getenv("KEJI_TEST_POSTGRES")
    if url:
        schema = "keji_test_" + uuid4().hex
        engine = create_engine(url, connect_args={"options": f"-csearch_path={schema}"})
        with engine.begin() as connection:
            connection.execute(CreateSchema(schema))
    else:
        engine = create_engine(f"sqlite:///{tmp_path / 'test.db'}")
    monkeypatch.setattr(main, "engine", engine)
    with TestClient(
        main.app, headers={"Authorization": "Bearer " + "a" * 32}
    ) as client:
        yield client
    if url:
        with engine.begin() as connection:
            connection.execute(DropSchema(schema, cascade=True))
    engine.dispose()
