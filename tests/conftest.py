import os

import pytest
from sqlalchemy import create_engine, event

import app as a


@pytest.fixture(scope="session")
def reference_ledger(tmp_path_factory):
    from ledger_factory import regression_fixtures

    path = tmp_path_factory.mktemp("reference")
    regression_fixtures(path)
    return path


@pytest.fixture
def store(tmp_path, monkeypatch, reference_ledger, request):
    if getattr(request, "param", None) != "dock":
        monkeypatch.setattr(a, "root", reference_ledger)
    for key in (
        "PROOFLINE_ORDER_LOOKUP",
        "LANGSMITH_API_KEY",
        "PROOFLINE_SAFE_TRACING",
        "PROOFLINE_READER_BUDGET",
        "PROOFLINE_READER",
        "PROOFLINE_OCR",
        "OPENAI_API_KEY",
        "GROQ_API_KEY",
        "TYPESAFE_API_KEY",
        "PROOFLINE_ENABLE_JEV",
        "PROOFLINE_DEPLOYMENT",
        "PROOFLINE_DECIDE_DIR",
        "MANAGER_KEY",
        "NOTIFY_URL",
        "WORKSPACE_KEY",
        "PROOFLINE_ACCESS_FILE",
        "PROOFLINE_BGE_DIR",
        "EMBEDDINGS",
    ):
        monkeypatch.delenv(key, raising=False)
    url = os.getenv("TEST_DATABASE_URL", "sqlite:///" + str(tmp_path / "suite.db"))
    if url.startswith("postgresql"):
        assert url.endswith("_test")
    db = create_engine(url)
    monkeypatch.setattr(a, "db", db)
    monkeypatch.setattr(a, "pg", db.dialect.name == "postgresql")
    monkeypatch.setattr(a, "directory", ())
    if not a.pg:
        event.listen(db, "connect", a.integrity)
    a.init()
    yield db
    if a.pg:
        assert db.url.database.endswith("_test")
        with db.begin() as c:
            a.sql(
                c,
                "truncate policy_chunks,policy_documents,po_lines,po_orders,posting_receipts,opening_confirmations,po_openings,review_actions,item_allocations,settings,procurement,jobs,outbox,files,cache,members,organisations cascade",
            )
            a.sql(c, "insert into organisations values('local')")
            a.sql(c, "insert into members values('local','demo','demo',0)")
    db.dispose()
