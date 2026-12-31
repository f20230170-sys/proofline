"""Recovery around the real SQL commit, not merely returning a graph result."""

import json
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta

import pytest
from fastapi import HTTPException
from test_core import process, raw
from test_recovery import expire

import app
import operations
import workflow
from invoice_pipeline import Superseded


@pytest.mark.parametrize("stage", ["parse", "match"])
def test_standalone_stage_cannot_write_after_lease_transfer(store, monkeypatch, stage):
    job = app.submit(raw(1), "expired-lease.pdf")
    claim = app.claim()
    state = {"id": job, "attempt": claim.attempt}
    if stage == "match":
        state.update(app.parse(state))
    before = app.detail(job)
    # A second worker reclaims the invoice between provider work and persistence.
    pipeline = app.pipeline()
    persist = type(pipeline)._persist

    def reclaim(worker, state, commit):
        expire(store, job)
        replacement = app.claim()
        assert replacement.id == job and replacement.attempt > claim.attempt
        persist(worker, state, commit)

    monkeypatch.setattr(type(pipeline), "_persist", reclaim)
    with pytest.raises(Superseded):
        getattr(app, stage)(state)
    latest = app.detail(job)
    assert latest["status"] == "RUNNING"
    assert latest["attempt"] > claim.attempt
    assert latest.get("ex") == before.get("ex")
    assert latest["events"][-1]["label"] == "Reading document"


class PowerOff(BaseException):
    pass


@pytest.mark.parametrize("next_step", ["match", "post"])
def test_resume_steps(store, monkeypatch, next_step):
    job = app.submit(raw(1), "private-synthetic-invoice.pdf")
    stale = app.claim()
    original = workflow.save

    def crash(c, org, r, result):
        original(c, org, r, result)
        if result[0] == next_step:
            raise PowerOff()

    with monkeypatch.context() as m:
        m.setattr(workflow, "save", crash)
        with pytest.raises(PowerOff):
            app.process(stale)
    # No stage effects or native pending writes from the interrupted transaction.
    history = app.workflow_history(job)
    assert [e["stage"] for e in history] == ([] if next_step == "match" else ["match"])
    with store.begin() as c:
        assert app.sql(c, "select count(*) from outbox").scalar() == 0
        assert app.sql(c, "select count(*) from posting_receipts").scalar() == 0
    expire(store, job)
    fresh = app.claim()

    def forbidden(*_):
        pytest.fail("Committed extraction must not run again")

    if next_step == "post":
        monkeypatch.setattr(app, "parse", forbidden)
        monkeypatch.setattr(app, "extract", forbidden)
    app.process(fresh)
    app.process(stale)
    assert app.detail(job)["status"] == "APPROVED"
    assert [e["stage"] for e in app.workflow_history(job)] == ["match", "post", "done"]


def test_atomic_post_and_interrupt(store, monkeypatch):
    job = app.submit(raw(1), "happy.pdf")
    first = app.claim()
    original = workflow.save

    def crash(c, org, r, result):
        original(c, org, r, result)
        if result[0] == "done":
            raise PowerOff()

    with monkeypatch.context() as m:
        m.setattr(workflow, "save", crash)
        with pytest.raises(PowerOff):
            app.process(first)
    assert app.workflow_history(job)[-1]["stage"] == "post"
    with store.begin() as c:
        assert app.sql(c, "select count(*) from outbox").scalar() == 0
        assert app.sql(c, "select count(*) from item_allocations").scalar() == 0
        assert int(app.lines(c)[0]["qty_left"]) == 6
    expire(store, job)
    monkeypatch.setattr(app, "match", lambda *_: pytest.fail("No matching on replay"))
    app.process(app.claim())
    app.process(first)
    assert app.detail(job)["status"] == "APPROVED"
    with store.begin() as c:
        assert app.sql(c, "select count(*) from outbox").scalar() == 1
        assert app.sql(c, "select count(*) from posting_receipts").scalar() == 1
        assert int(app.lines(c)[0]["qty_left"]) == 0


def test_interrupt_revision_and_atomic_review(store, monkeypatch):
    job = process(7)["id"]
    original = workflow.save
    note = {"note": "private-synthetic-note"}

    def failure(*args):
        original(*args)
        raise PowerOff()

    with monkeypatch.context() as m:
        m.setattr(workflow, "save", failure)
        with pytest.raises(PowerOff):
            app.review(job, "reject", note)
    assert app.detail(job)["reviews"] == []
    for step in range(2):
        assert app.review(job, "clarify", note) == "REVIEW"
        with store.begin() as c:
            row = workflow.head(c, app.org(), app.read(c, job))
            assert row["stage"] == "wait" and row["revision"] == step + 1
            assert "__interrupt__" in row["snapshot"]
            assert all(
                v not in row["snapshot"]
                for v in [note["note"], job, "OW-88", "extraction", "Olive Works"]
            )

    def sign(_):
        try:
            return app.review(job, "reject", note)
        except HTTPException as exc:
            return str(exc.status_code)

    with ThreadPoolExecutor(2) as pool:
        assert sorted(pool.map(sign, range(2))) == ["409", "REJECTED"]
    assert [r["stage"] for r in app.workflow_history(job)] == [
        "match",
        "post",
        "wait",
        "wait",
        "wait",
        "done",
    ]
    with store.begin() as c:
        assert app.sql(c, "select count(*) from review_actions").scalar() == 3
        assert app.sql(c, "select count(*) from outbox").scalar() == 2


def test_missing_or_foreign_checkpoint_blocks_decision(store):
    job = process(2)["id"]
    other = process(7)["id"]
    with store.begin() as c:
        row = workflow.head(c, app.org(), app.read(c, other))
        app.sql(
            c,
            "update workflow_runs set snapshot=:s where job=:i",
            s=row["snapshot"],
            i=job,
        )
    with pytest.raises(ValueError):
        app.review(job, "reject", {"note": "cross thread"})
    assert app.detail(job)["reviews"] == []
    with store.begin() as c:
        app.sql(c, "delete from workflow_runs where job=:i", i=job)
    with pytest.raises(ValueError):
        app.review(job, "approve", {"note": "missing cursor"})
    assert app.detail(job)["status"] == "REVIEW"


def test_lease_limit_and_retry(store, monkeypatch):
    job = app.submit(raw(1), "synthetic.pdf")
    for _ in range(3):
        stale = app.claim()
        assert stale.id == job
        expire(store, job)
    assert app.claim() is None
    app.process(stale)
    assert app.detail(job)["status"] == "FAILED"
    assert app.reprocess(job)["status"] == "QUEUED"
    original = app.extract
    attempts = []

    def transient(raw):
        attempts.append(1)
        if len(attempts) < 3:
            raise ConnectionError()
        return original(raw)

    monkeypatch.setattr(app, "extract", transient)
    app.process(app.claim())
    assert len(attempts) == 3 and app.detail(job)["status"] == "APPROVED"


def test_worker_health(store, monkeypatch):
    assert app.worker_status()["worker"] == "not_seen"
    app.pulse()
    assert app.worker_status()["worker"] == "alive"
    with store.begin() as c:
        app.sql(c, "update worker_heartbeat set observed=0")
    assert app.worker_status()["worker"] == "stale"


def test_local_schedule(store, monkeypatch):
    first = process(1)
    held = process(7)
    job = held["id"]
    assert app.review(job, "clarify", {"note": "synthetic-private-review"}) == "REVIEW"
    at = datetime.fromtimestamp(held["created"], operations.IST)
    # Use the same projected deadline as the reviewer. No UI-only estimate.
    clock = operations.project(held, at)["review_clock"]
    deadline = datetime.fromisoformat(clock["at"])
    monkeypatch.setattr(operations, "now", lambda: deadline - timedelta(hours=1))
    with ThreadPoolExecutor(2) as pool:
        calls = list(pool.map(lambda _: app.local_cycle(), range(2)))
    assert sum(r["created"].get("reminder", 0) for r in calls) == 1
    assert sum(r["created"].get("accounting", 0) for r in calls) == 1
    assert app.local_receipts("accounting")[0]["body"]["reference"] == first["id"]
    assert len(app.local_receipts("notification")) == 2
    assert app.local_receipts("reminder")[0]["body"]["audience"] == "reviewer"
    late = deadline.replace(hour=19, minute=5) + timedelta(days=1)
    monkeypatch.setattr(operations, "now", lambda: late)
    assert app.local_cycle()["created"]["reminder"] == 1
    assert not any(app.local_cycle()["created"].values())
    digest = app.local_receipts("digest")[0]["body"]
    assert digest["overdue"] == 1
    assert app.local_receipts("reminder")[0]["body"]["audience"] == "manager"
    assert len(app.local_receipts("clarification")) == 1
    assert "synthetic-private-review" not in json.dumps(app.local_receipts())
    app.review(job, "reject", {"note": "invalid total"})
    monkeypatch.setattr(operations, "now", lambda: late + timedelta(days=1))
    app.local_cycle()
    assert len(app.local_receipts("reminder")) == 2
    assert len(app.local_receipts("notification")) == 3
    assert len(app.local_receipts("accounting")) == 1
    with store.begin() as c:
        assert app.sql(c, "select count(*) from outbox where sent=1").scalar() == 0
        assert app.sql(c, "select count(*) from posting_receipts").scalar() == 1


def test_delivery_budget_and_redrive(store, monkeypatch):
    process(1)
    attempts = []

    def lost(url, *, headers, json, timeout):
        attempts.append(headers["Idempotency-Key"])
        raise app.httpx.ReadTimeout("synthetic lost acknowledgement")

    monkeypatch.setattr(app.httpx, "post", lost)
    url = "http://loopback.invalid"
    for _ in range(8):
        with store.begin() as c:
            app.sql(c, "update outbox set retry_at=0")
        app.dispatch(url)
    assert len(attempts) == 6 and len(set(attempts)) == 1
    assert app.worker_status()["exhausted_deliveries"] == 1
    monkeypatch.setenv("MANAGER_KEY", "local-key")
    with pytest.raises(HTTPException):
        app.redrive_notifications("wrong")
    assert app.redrive_notifications("local-key") == {"requeued": 1}
    assert app.redrive_notifications("local-key") == {"requeued": 0}
    app.dispatch(url)
    assert attempts[6] == attempts[0]
    with store.begin() as c:
        assert app.sql(c, "select count(*) from outbox where sent=0").scalar() == 1


def test_export_blocked_by_drift(store):
    process(1)
    with store.begin() as c:
        app.sql(c, "delete from item_allocations")
    result = app.local_cycle()
    assert result["accounting_blocked"] and not app.local_receipts("accounting")
    assert len(app.local_receipts("notification")) == 1


def test_existing_held_job_before_migration(store):
    job = process(7)["id"]
    with store.begin() as c:
        app.sql(c, "delete from workflow_runs where job=:job", job=job)
        r = app.read(c, job)
        del r["workflow_seq"]
        app.put(c, r)
    assert app.review(job, "clarify", {"note": "Pre-upgrade review"}) == "REVIEW"
    assert app.workflow_history(job)[0]["revision"] == 1
    assert app.review(job, "reject", {"note": "Not authorised"}) == "REJECTED"
