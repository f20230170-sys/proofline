"""Workflow failures must not become business rejections or spend the PO twice."""

import pytest
from fastapi.testclient import TestClient
from ledger_factory import pdf

import app as a


@pytest.fixture
def client(store, monkeypatch):
    monkeypatch.setenv("EXTERNAL_WORKER", "1")
    with TestClient(a.app) as http:
        yield http


def expire(store, job):
    with store.begin() as c:
        a.sql(c, "update jobs set modified=0 where id=:i", i=job)


def test_reclaim_in_flight(store, monkeypatch):
    job = a.submit(pdf(), "stale.pdf")
    older = a.claim()
    extract = a.extract
    second = []

    def slow(raw):
        expire(store, job)
        second.append(a.claim())
        return extract(raw)

    monkeypatch.setattr(a, "extract", slow)
    a.process(older)
    assert second[0].id == job and second[0].attempt == older.attempt + 1
    state = a.detail(job)
    assert state["status"] == "RUNNING" and "ex" not in state
    monkeypatch.setattr(a, "extract", extract)
    a.process(second[0])
    assert a.detail(job)["status"] == "APPROVED"
    a.process(older)
    assert a.detail(job)["status"] == "APPROVED"
    with store.begin() as c:
        assert a.sql(c, "select count(*) from outbox").scalar() == 1
        assert float(a.lines(c)[0]["qty_left"]) == 0


def test_stale_error(store, monkeypatch):
    job = a.submit(pdf(), "offline.pdf")
    older = a.claim()

    def unavailable(raw):
        expire(store, job)
        assert a.claim().id == job
        raise TimeoutError("mocked outage")

    monkeypatch.setattr(a, "extract", unavailable)
    a.process(older)
    assert a.detail(job)["status"] == "RUNNING"
    assert a.detail(job)["attempt"] == 2


def test_retry_failed_job(store, client, monkeypatch):
    raw = pdf()
    job = a.submit(raw, "retry.pdf", "email:001:part1")
    path = f"/api/v1/invoices/{job}"

    def broken(raw):
        raise TimeoutError("synthetic confidential data")

    with monkeypatch.context() as m:
        m.setattr(a, "extract", broken)
        a.process(a.claim())
    failed = a.detail(job)
    assert (
        failed["status"] == "FAILED"
        and "synthetic confidential data" not in failed["reason"]
    )
    with store.begin() as c:
        assert float(a.lines(c)[0]["qty_left"]) == 6
        assert a.sql(c, "select count(*) from outbox").scalar() == 0
    monkeypatch.setenv("WORKSPACE_KEY", "demo")
    monkeypatch.setenv("MANAGER_KEY", "reviewer")
    assert client.post(path + "/reprocess").status_code == 401
    client.headers.update({"X-Workspace-Key": "demo"})
    assert client.post(path + "/reprocess").status_code == 403
    client.headers.update({"X-Manager-Key": "reviewer"})
    response = client.post(path + "/reprocess")
    assert response.status_code == 202 and response.json() == {
        "id": job,
        "status": "QUEUED",
    }
    assert client.post(path + "/reprocess").status_code == 409
    assert a.submit(raw, "again.pdf", "email:001:part1") == job
    claim = a.claim()
    assert client.post(path + "/reprocess").status_code == 409
    a.process(claim)
    done = a.detail(job)
    assert done["status"] == "APPROVED" and done["attempt"] == 2
    assert done["events"][: len(failed["events"])] == failed["events"]
    assert client.post(path + "/reprocess").status_code == 409
    with store.begin() as c:
        assert float(a.lines(c)[0]["qty_left"]) == 0
        assert a.sql(c, "select count(*) from outbox").scalar() == 1


@pytest.mark.parametrize("n", [2, 6])
def test_retry_is_not_review(store, client, n):
    def sample(k):
        job = a.submit(next(a.root.glob(f"{k:02}-*.pdf")).read_bytes(), "layout.pdf")
        a.process(a.claim())
        return job

    sample(1)
    job = sample(n)
    assert a.detail(job)["status"] in ("REVIEW", "REJECTED")
    assert client.post(f"/api/v1/invoices/{job}/reprocess").status_code == 409


def test_timeline_resume(store, client):
    job = a.submit(pdf(), "events.pdf")
    a.process(a.claim())
    path = f"/api/v1/invoices/{job}/events"
    cursor = str(len(a.detail(job)["events"]))
    first = client.get(path)
    assert first.status_code == 200 and first.text.startswith("id: " + cursor + "\n")
    assert "event: complete\ndata: APPROVED" in first.text
    resumed = client.get(path, headers={"Last-Event-ID": cursor})
    assert resumed.text == "event: complete\ndata: APPROVED\n\n"
    assert client.get(path, headers={"Last-Event-ID": "1"}).text == first.text
    assert client.get("/api/v1/invoices/no-such-id/events").status_code == 404
    assert client.get(path, headers={"Last-Event-ID": "-1"}).status_code == 422


def test_delivery_retry(store, monkeypatch, caplog):
    for n in (1, 2):
        job = a.submit(next(a.root.glob(f"{n:02}-*.pdf")).read_bytes(), "synthetic.pdf")
        a.process(a.claim())
        assert a.detail(job)["status"] in {"APPROVED", "REVIEW"}
    seen = []

    def sink(url, *, headers, json, timeout):
        event = headers["Idempotency-Key"]
        assert event == json["event_id"]
        seen.append(event)
        if len(seen) == 1:
            raise a.httpx.ConnectTimeout("private-synthetic-value")
        return a.httpx.Response(204, request=a.httpx.Request("POST", url))

    monkeypatch.setattr(a.httpx, "post", sink)
    a.dispatch("http://example.invalid")
    with store.begin() as c:
        assert a.sql(c, "select id from outbox where sent=0").scalars().all() == [
            seen[0]
        ]
        assert a.sql(c, "select count(*) from outbox where sent=1").scalar() == 1
    a.dispatch("http://example.invalid")
    a.dispatch("http://example.invalid")
    assert len(seen) == 3 and seen[0] == seen[2] != seen[1]
    assert "private-synthetic-value" not in caplog.text
    with store.begin() as c:
        assert a.sql(c, "select count(*) from outbox where sent=1").scalar() == 2


def test_metrics_outage(store, monkeypatch):
    class Offline:
        def labels(self, status):
            raise RuntimeError("metrics unavailable")

    monkeypatch.setattr(a, "count", Offline())
    job = a.submit(pdf(), "metrics.pdf")
    a.process(a.claim())
    assert a.detail(job)["status"] == "APPROVED"
    with store.begin() as c:
        assert a.sql(c, "select count(*) from outbox").scalar() == 1
        assert int(a.lines(c)[0]["qty_left"]) == 0
        assert a.detail(job)["checks"]
