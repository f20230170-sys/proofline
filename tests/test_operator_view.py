"""Read-only operator projections must agree with recorded evidence."""

from copy import deepcopy

from test_core import process, raw

import app
import invoice_views
import operations


def test_projection(store):
    approved = process(1)
    rejected = process(6)
    baseline = app.overview()
    result = app.overview(True)
    assert len(result.pop("controls")) == 30
    views = {job["id"]: job.pop("insights") for job in result["jobs"]}
    assert result["jobs"] == baseline["jobs"]
    direct = views[approved["id"]]
    assert direct["route"] == approved["ex"]["routing"]["outcome"]
    assert not direct["duplicate"] and not direct["reviewed"]
    events = approved["events"]
    start = next(e["time"] for e in events if e["label"] == "Reading document")
    assert direct["decision_ms"] == round((events[-1]["time"] - start) * 1000)
    assert views[rejected["id"]]["duplicate"]
    assert views[rejected["id"]]["controls"]["R08"] == "FAIL"
    assert app.detail(approved["id"])["status"] == "APPROVED"


def test_batch_times_each_invoice_from_its_own_worker_start(store, monkeypatch):
    now = app.time.time()

    def advance(seconds):
        nonlocal now
        now += seconds

    original = app.trace

    def trace(record, label):
        if label.startswith("Checks completed"):
            advance(0.4 if record["id"] == first else 2.5)
        original(record, label)

    monkeypatch.setattr(app.time, "time", lambda: now)
    first = app.submit(raw(1), "first.pdf")
    advance(1)
    second = app.submit(raw(6), "second.pdf")
    monkeypatch.setattr(app, "trace", trace)
    advance(15)
    app.process(app.claim())
    advance(25)
    app.process(app.claim())
    measured = {
        j["id"]: j["insights"]["decision_ms"] for j in app.overview(True)["jobs"]
    }
    assert measured == {first: 400, second: 2500}


def test_first_decision_ignores_abandoned_attempts_and_later_reviews():
    events = [
        {"label": "PDF received", "time": 1},
        {"label": "Reading document", "time": 3},
        {"label": "Stale worker lease reclaimed", "time": 960},
        {"label": "Reading document", "time": 961},
        {"label": "Checks completed • REVIEW", "time": 962},
        {"label": "Checks completed • APPROVED", "time": 1400},
    ]
    assert app.first_decision_ms(events) == 1000
    assert app.first_decision_ms(events[:4]) is None
    assert app.first_decision_ms(events[4:]) is None
    assert app.first_decision_ms([events[3], {**events[4], "time": 960}]) is None
    assert app.first_decision_ms([events[3], {**events[4], "time": 961}]) == 0


def test_queue_and_trace_do_not_modify_or_expose_private_records(store):
    row = process(1)
    row.update(history=["private"], snapshot="private", terms="private")
    row["reviews"] = [{"action": "review", "snapshot": "private", "history": "private"}]
    row["policy_evidence"] = {"citations": [{"cosine": 0}, {"cosine": None}]}
    row["ex"]["sources"] = {"empty": {}, "low": {"confidence": 0}}
    before = deepcopy(row)
    instant = operations.now()
    jobs, summary = invoice_views.queue_view([row], instant, insights=True)
    assert "by_job" not in summary and "reviews" not in jobs[0]
    assert jobs[0]["insights"]["confidence"] == [0]
    assert jobs[0]["insights"]["semantic_citations"] == 1
    detail = invoice_views.invoice_detail(row, app.current.get(), instant)
    assert not {"history", "snapshot"} & detail.keys()
    assert detail["terms"] == jobs[0]["terms"] != "private"
    trace = invoice_views.decision_evidence(row["id"], detail)
    (prior,) = trace["prior_reviews"]
    assert prior["action"] == "review"
    assert not {"history", "snapshot"} & prior.keys()
    assert row == before
