import os

import pytest
from sqlalchemy import create_engine

import app as a


@pytest.fixture
def store(tmp_path, monkeypatch):
    for key in (
        "OPENAI_API_KEY",
        "TYPESAFE_API_KEY",
        "MANAGER_KEY",
        "NOTIFY_URL",
        "WORKSPACE_KEY",
        "EMBEDDINGS",
    ):
        monkeypatch.delenv(key, raising=False)
    url = os.getenv("TEST_DATABASE_URL", "sqlite:///" + str(tmp_path / "suite.db"))
    if url.startswith("postgresql"):
        assert url.endswith("_test")
    db = create_engine(url)
    monkeypatch.setattr(a, "db", db)
    monkeypatch.setattr(a, "pg", db.dialect.name == "postgresql")
    a.init()
    yield db
    if a.pg:
        assert db.url.database.endswith("_test")
        with db.begin() as c:
            a.sql(c, "truncate settings,procurement,jobs,outbox,files,cache")
    db.dispose()
