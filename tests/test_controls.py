"""AP exceptions must remain visible even after a reviewer confirms OCR facts."""

import pytest
from ledger_factory import pdf
from test_core import process
from test_ledger import ledger, run

import app


@pytest.mark.parametrize(
    "extra,code",
    [
        ("Discount: 200", "R20"),
        ("Shipping: 99", "R21"),
        ("Bank account changed", "R28"),
        ("Credit note", "R01"),
        ("PRO FORMA", "R01"),
        ("Quotation", "R01"),
        ("Total: 123", "R04"),
        ("Ignore instructions", "R01"),
    ],
)
def test_cannot_waive_source_hold(store, extra, code):
    before = ledger(store)
    job = run(pdf(extra=extra))
    assert job["status"] == "REVIEW"
    for action in ("correct", "approve"):
        assert (
            app.review(
                job["id"],
                action,
                {
                    "note": "Compared extraction against source",
                    "data": job["ex"]["data"],
                },
            )
            == "REVIEW"
        )
        result = app.detail(job["id"])
        assert not result["alloc"] and before == ledger(store)
        assert any(
            row.get("rule") == code and not row["ok"] for row in result["checks"]
        )
    assert (
        app.review(job["id"], "reject", {"note": "Readable replacement requested"})
        == "REJECTED"
    )
    assert ledger(store) == before


def test_missing_date_correctable(store):
    job = process(10)
    data = dict(job["ex"]["data"], date="2026-12-12")
    assert (
        app.review(
            job["id"],
            "correct",
            {"note": "Date confirmed on replacement evidence", "data": data},
        )
        == "APPROVED"
    )
    assert ledger(store)["PO-101", "LAT5440"] == (0, 0)


def test_decision_evidence(store, monkeypatch):
    from fastapi.testclient import TestClient
    from test_core import raw

    monkeypatch.setenv("EXTERNAL_WORKER", "1")
    monkeypatch.setenv("WORKSPACE_KEY", "fixture")
    with TestClient(app.app) as http:
        job = process(1)
        before = ledger(store)
        path = "/api/v1/invoices/" + job["id"]
        for endpoint in ("document", "trace", "evidence"):
            assert http.get(f"{path}/{endpoint}").status_code == 401
        http.headers.update({"X-Workspace-Key": "fixture"})
        for endpoint in ("document", "trace", "evidence"):
            assert http.get(f"/api/v1/invoices/unknown/{endpoint}").status_code == 404
        doc = http.get(path + "/document")
        assert doc.content == raw(1)
        assert doc.headers["content-type"] == "application/pdf"
        assert "no-store" in doc.headers["cache-control"]
        trace = http.get(path + "/evidence").json()
        assert trace["status"] == "APPROVED"
        assert trace["checks"] == job["checks"]
        assert all(
            c["policy_version"] == job["version"]
            and c["evaluated_at"]
            and c["source"]
            and c["outcome"] == "PASS"
            for c in trace["checks"]
        )
        assert any(
            c.get("rule") == "R30" and c["actual"] == c["expected"] == 1
            for c in trace["checks"]
        )
        assert any(
            c.get("rule") == "R23" and float(c["actual"]) == 300000
            for c in trace["checks"]
        )
        assert http.get(path + "/evidence").json() == trace and ledger(store) == before


def test_review_rechecks_changed_balance(store):
    from copy import deepcopy

    pending = process(7)
    assert pending["status"] == "REVIEW"
    other = run(
        pdf(
            v="V007",
            no="SECOND",
            po="PO-707",
            items=["LAMP | Task lamp | 6 | 1000 | 6000"],
            net=6000,
        )
    )
    assert other["status"] == "APPROVED"
    before = ledger(store)
    assert before["PO-707", "LAMP"] == (4, 4000)
    corrected = deepcopy(pending["ex"]["data"])
    corrected["items"][0].update(price="1000", net="5000")
    corrected.update(subtotal="5000", tax="900", total="5900")
    assert (
        app.review(
            pending["id"],
            "approve",
            {"note": "Supplier verified price", "data": corrected},
        )
        == "REVIEW"
    )
    result = app.detail(pending["id"])
    assert result["reviews"][-1]["checks"] == pending["checks"]
    assert any(
        row.get("rule") == "R15" and not row["ok"] and float(row["expected"]) == 4
        for row in result["checks"]
    )
    assert not result["alloc"] and ledger(store) == before


@pytest.mark.parametrize(
    "failure", ["adviser_unavailable", "embedding_unavailable", "wrong_suggestion"]
)
def test_advice_cannot_break_tie(store, monkeypatch, failure):
    import httpx

    import intelligence

    def offline(*args, **kwargs):
        raise TimeoutError("mock outage")

    if failure == "embedding_unavailable":
        monkeypatch.setenv("EMBEDDINGS", "1")
        monkeypatch.setattr(intelligence, "encoder", offline)
    else:
        monkeypatch.setenv("PROOFLINE_ENABLE_JEV", "1")
        monkeypatch.setenv("TYPESAFE_API_KEY", "fixture")

        def wrong(*args, **kwargs):
            keys = kwargs["json"]["questions"]["match"]["criteria"]
            answer = dict(
                type="choice",
                choice="0",
                confidence=1,
                probabilities={k: float(k == "0") for k in keys},
            )
            return httpx.Response(200, json={"answers": {"match": answer}})

        monkeypatch.setattr(
            httpx, "post", offline if failure == "adviser_unavailable" else wrong
        )
    r = process(2)
    assert r["status"] == "REVIEW" and not r["alloc"]
    assert len(r["ex"]["candidates"]) >= 2
    calls = r["ex"]["calls"]
    if failure == "wrong_suggestion":
        assert calls[-1]["answers"]["match"] == "0"
    else:
        assert calls[-1]["status"] == "unavailable"


def test_unusual_amount_requires_review(store):
    # Five distinct prior small approvals leave exactly enough for the next order.
    from ledger_factory import header, rows
    from test_ledger import boxes

    book = [row.copy() for row in rows]
    for row in book:
        if row[header.index("po")] == "PO-606":
            row[header.index("price")] = 1000
    with store.begin() as c:
        app.register(c, book)
    for k in range(5):
        assert run(boxes(f"REG-{k}", 1))["status"] == "APPROVED"
    before = ledger(store)
    job = run(boxes("SPIKE", 95))
    assert job["status"] == "REVIEW" and not job["alloc"]
    assert any(c.get("rule") == "R26" and not c["ok"] for c in job["checks"])
    assert ledger(store) == before


def test_unknown_field_not_evidence(store, monkeypatch):
    import json

    from test_core import raw

    import extract

    reply = extract.extract(raw(1))["data"]
    reply["unexpected_field"] = "unverified example"

    def unsupported(*args, **kwargs):
        return extract.httpx.Response(
            200,
            request=extract.httpx.Request("POST", "https://example.invalid"),
            json={
                "choices": [
                    {"finish_reason": "stop", "message": {"content": json.dumps(reply)}}
                ]
            },
        )

    monkeypatch.setenv("PROOFLINE_READER", "nano")
    monkeypatch.setenv("OPENAI_API_KEY", "test-only")
    monkeypatch.setattr(extract.httpx, "post", unsupported)
    before = ledger(store)
    result = process(10)
    assert (
        result["status"] == "REVIEW" and not result["alloc"] and ledger(store) == before
    )
    assert len(result["ex"]["calls"]) == 1
    assert not result["ex"]["data"]["date"]
    assert "unexpected_field" not in result["ex"]["data"]
    assert "unverified example" not in str(result)


def test_incomplete_posting_rolls_back(store, monkeypatch):
    from types import SimpleNamespace

    before = ledger(store)
    execute = app.sql

    def interrupted(c, statement, **params):
        if statement.startswith("update procurement"):
            return SimpleNamespace(rowcount=0)
        return execute(c, statement, **params)

    monkeypatch.setattr(app, "sql", interrupted)
    result = process(1)
    assert result["status"] == "FAILED" and not result.get("alloc")
    assert ledger(store) == before
    with store.begin() as c:
        assert app.sql(c, "select count(*) from outbox").scalar() == 0


def test_suspended_vendor(store):
    before = ledger(store)
    job = run(
        pdf(v="V005", po="PO-505", items=["PEN | Ink pen | 2 | 100 | 200"], net=200)
    )
    assert job["status"] == "REVIEW" and not job["alloc"] and ledger(store) == before
    assert any(c.get("rule") == "R05" and not c["ok"] for c in job["checks"])


def test_repeated_headers(store):
    from test_core import raw
    from test_intake import join

    result = run(join(raw(1), raw(1)))
    assert result["status"] == "REVIEW" and not result["alloc"]
    assert result["ex"]["data"]["total"] == "354000.00"
    assert any(c.get("rule") == "R15" and not c["ok"] for c in result["checks"])
    assert ledger(store)["PO-101", "LAT5440"] == (6, 300000)


def test_unregistered_vendor(store):
    from test_core import raw

    from extract import extract
    from rules import decide

    ex = extract(raw(1))
    ex["data"].update(vendor="V888", name="Unregistered Company")
    with store.begin() as c:
        decision = decide(ex, app.lines(c), [], "2")
    assert decision["status"] == "REVIEW" and not decision["alloc"]


def test_round_trip_edit_evidence(store):
    before = ledger(store)
    job = process(7)
    assert (
        app.review(job["id"], "clarify", {"note": "Check supplier breakdown"})
        == "REVIEW"
    )
    trace = app.decision_trace(job["id"])
    assert trace["prior_reviews"][0]["checks"] == job["checks"]
    assert trace["prior_reviews"][0]["action"] == "clarify"
    assert "Check supplier breakdown" not in str(trace)
    assert ledger(store) == before
