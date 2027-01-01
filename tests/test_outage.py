"""T085: stop only our own temporary PostgreSQL server, never the fixture database."""

import json
import os
from decimal import Decimal

import pytest
from ledger_factory import split_invoice
from prometheus_client import CollectorRegistry, Counter
from sqlalchemy import event
from sqlalchemy.exc import OperationalError
from temporary_pg import binaries, connection_pool, disposable_pg
from test_core import process
from test_ledger import ledger, shadow
from test_procurement import allocations
from test_recovery import expire

import app


@pytest.fixture
def outcomes(monkeypatch):
    registry = CollectorRegistry()
    series = Counter(
        "test_decisions", "Committed outcomes", ["status"], registry=registry
    )
    monkeypatch.setattr(app, "count", series)
    return lambda status: (
        registry.get_sample_value("test_decisions_total", {"status": status}) or 0
    )


def test_counter_ignores_aborted_commit(store, outcomes):
    """Portable regression: fail AFTER the outbox write but before COMMIT."""
    job = app.submit(split_invoice(), "counter.pdf")
    claim = app.claim()

    def fail_if_posting(c):
        if app.sql(c, "select count(*) from outbox").scalar_one():
            raise RuntimeError("commit prevented")

    event.listen(store, "commit", fail_if_posting)
    try:
        app.process(claim)
    finally:
        event.remove(store, "commit", fail_if_posting)
    assert app.detail(job)["status"] == "FAILED"
    with store.begin() as c:
        assert not app.sql(c, "select count(*) from outbox").scalar_one()
    assert not allocations(store)
    assert outcomes("APPROVED") == 0


def test_failed_review_commit_not_counted(store, outcomes):
    job = process(7)
    assert job["status"] == "REVIEW" and outcomes("REVIEW") == 1

    def fail(c):
        raise RuntimeError("review commit aborted")

    note = {"note": "Synthetic incorrect amount"}
    event.listen(store, "commit", fail)
    try:
        with pytest.raises(RuntimeError, match="review commit aborted"):
            app.review(job["id"], "reject", note)
    finally:
        event.remove(store, "commit", fail)
    assert outcomes("REJECTED") == 0
    assert app.detail(job["id"])["status"] == "REVIEW"
    assert app.review(job["id"], "reject", note) == "REJECTED"
    assert outcomes("REJECTED") == 1 and not allocations(store)


def state(cluster, job):
    # Independent pool, not the worker's graph return, a stale cache or an ORM object.
    with connection_pool(cluster) as observer:
        with observer.connect() as c:
            jobs = app.jobs(c)
            assert [j["id"] for j in jobs] == [job]
            pending = app.allrows(c, "select id,body,sent from outbox where org=:org")
        assert shadow(observer) == ledger(observer)
        return jobs[0], ledger(observer), allocations(observer), pending


def test_postgres_outage(monkeypatch, outcomes, reference_ledger):
    monkeypatch.setattr(app, "root", reference_ledger)
    # This test must not depend on a SQLite fixture, a developer's URL or a
    # CI service. initdb refuses root. Never try to stop a provisioned server.
    tools = binaries() if os.name == "posix" and os.geteuid() != 0 else None
    if not tools:
        pytest.skip(
            "T085 requires local initdb/pg_ctl/postgres and a non-root POSIX runner"
        )
    for name in (
        "OPENAI_API_KEY",
        "TYPESAFE_API_KEY",
        "EMBEDDINGS",
        "NOTIFY_URL",
        "PROOFLINE_ACCESS_FILE",
    ):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(app, "load_directory", lambda: ())
    with disposable_pg(tools) as cluster, connection_pool(cluster) as writer:
        monkeypatch.setattr(app, "db", writer)
        monkeypatch.setattr(app, "pg", True)
        monkeypatch.setattr(app, "directory", ())
        app.init()
        before = ledger(writer)
        raw = split_invoice(no="SYN-OUTAGE")
        key = "mail:outage:attachment1"
        job = app.submit(raw, "a.pdf", key)
        first = app.claim()
        assert first.id == job
        observed = []

        def interrupt_posting(c, cursor, statement, args, ctx, many):
            # The statements ran successfully on the server. Interrupt the
            # transaction only once all line and outcome writes are staged.
            if statement.strip().lower().startswith("insert into outbox"):
                assert app.read(c, job)["status"] == "APPROVED"
                assert (
                    app.sql(c, "select count(*) from item_allocations").scalar_one()
                    == 2
                )
                assert app.sql(c, "select count(*) from outbox").scalar_one() == 1
                observed.append("before commit")
                cluster.stop("immediate")

        event.listen(writer, "after_cursor_execute", interrupt_posting)
        try:
            with pytest.raises(OperationalError):
                app.process(first)
        finally:
            event.remove(writer, "after_cursor_execute", interrupt_posting)
        assert observed == ["before commit"]
        # The service is really offline, not just one terminated connection.
        with pytest.raises(OperationalError), connection_pool(cluster):
            pytest.fail("PostgreSQL should still be down")

        cluster.start()
        record, balances, posted, outbox = state(cluster, job)
        assert record["status"] == "RUNNING" and not record.get("alloc")
        assert balances == before and not posted and not outbox
        assert outcomes("APPROVED") == 0
        assert app.submit(raw, "redelivered.pdf", key) == job
        assert app.claim() is None
        expire(writer, job)  # Only the lease clock is advanced; no 15-minute sleep.
        retry = app.claim()
        assert retry.id == job and retry.attempt == first.attempt + 1
        app.process(first)
        assert state(cluster, job)[1:] == (before, [], [])
        app.process(retry)
        committed = state(cluster, job)
        # Crash after the real commit. A retried request must recover the same
        # result even if the caller has not yet seen it.
        cluster.stop("immediate")
        cluster.start()
        assert app.submit(raw, "lost-reply.pdf", key) == job
        assert app.claim() is None
        app.process(first)
        app.process(retry)
        done, balances, posted, outbox = state(cluster, job)
        assert (done, balances, posted, outbox) == committed
        assert done["status"] == "APPROVED" and done["attempt"] == 2
        assert done["lookup"]["status"] == "MATCH" and done["lookup"]["path"] == "split"
        assert sum(e["label"].endswith("APPROVED") for e in done["events"]) == 1
        assert len(done["alloc"]) == len(posted) == 2
        assert len(outbox) == 1 and not outbox[0]["sent"]
        message = json.loads(outbox[0]["body"])
        assert message["id"] == job and message["status"] == "APPROVED"
        assert outcomes("APPROVED") == 1
        expected = before.copy()
        for row in posted:
            line = row["po"], row["sku"]
            q, net = expected[line]
            assert (row["qty"], row["net"]) == (1, Decimal("50000"))
            expected[line] = q - 1, net - Decimal("50000")
        assert {r["po"] for r in posted} == {"PO-101", "PO-102"}
        assert balances == expected and sum(n for _, n in before.values()) - sum(
            n for _, n in balances.values()
        ) == Decimal("100000")
