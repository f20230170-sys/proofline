"""T-number parametrisation is intentional: each assertion maps to one test-plan row."""

from decimal import Decimal

import pytest
from ledger_factory import header, rows
from test_core import process, raw

import app
from extract import extract
from rules import cash, decide


def evaluate(store, ex, history=None):
    with store.begin() as c:
        return decide(ex, app.lines(c), history or [], "2")


@pytest.mark.parametrize(
    "scenario", ["T001", "T025", "T042", "T044", "T053", "T054", "T061"]
)
def test_proof(store, scenario):
    n = 4 if scenario in ("T053", "T061") else 1
    ex = extract(raw(n))
    d = ex["data"]
    if scenario == "T001":
        assert d["vendor"] == "V001" and d["po"] == "PO-101"
        assert d["number"] and d["name"] and d["date"] and d["currency"] == "INR"
        assert {"number", "date", "name", "total", "po"}.issubset(ex["evidence"])
        assert d["items"][0]["qty"] == "6" and d["items"][0]["price"] == "50000"
        assert (
            Decimal(d["subtotal"]) == 300000
            and Decimal(d["tax"]) == 54000
            and Decimal(d["total"]) == 354000
        )
    elif scenario == "T025":
        # Isolate vendor normalisation after OCR without relying on a random OCR error.
        from unittest.mock import patch

        pages = [
            dict(
                ex["pages"][0],
                method="OCR",
                text=ex["pages"][0]["text"].replace("V001", "VO01"),
            )
        ]
        with patch("extract.read_pdf", return_value=(pages, [])):
            ex = extract(raw(n))
        assert ex["data"]["vendor"] == "V001"
    elif scenario == "T042":
        d["items"][0]["description"] = d["items"][0]["description"].replace(
            "Notebook", "Laptop"
        )
        assert d["items"][0]["description"].endswith("Laptop")
    out = evaluate(store, ex)
    assert out["status"] == "APPROVED"
    if n == 4:
        assert Decimal(d["inclusive"]) == 18 and Decimal(d["total"]) == 73160
        assert sorted(Decimal(a["net"]) for a in out["alloc"]) == [2000, 10000, 50000]
        assert evaluate(store, extract(raw(5)))["status"] == "REVIEW"
    else:
        assert len(out["alloc"]) == 1 and Decimal(out["alloc"][0]["net"]) == 300000
        assert out["po"] == "PO-101" and Decimal(out["alloc"][0]["qty"]) == 6


@pytest.mark.parametrize("scenario", ["T041", "T049", "T050", "T062", "T063"])
def test_hold_item(store, scenario):
    ex = extract(raw(1))
    d = ex["data"]
    line = d["items"][0]
    if scenario == "T041":
        line.update(description="Latitude 5430 Notebook")
    elif scenario == "T049":
        line.update(qty="7", net="350000")
        d.update(subtotal="350000", tax="63000", total="413000")
    elif scenario == "T050":
        line.update(qty="5")
    elif scenario == "T062":
        line.update(qty="4", net="200000")
        d["items"].append(line.copy())
        d.update(subtotal="400000", tax="72000", total="472000")
    else:
        line.update(sku="UNKNOWN")
    out = evaluate(store, ex)
    assert out["status"] == "REVIEW" and not out["alloc"]
    assert any(not c["ok"] for c in out["checks"])


def test_rejection_and_hold(store):
    with store.begin() as c:
        before = app.lines(c)
    job = process(7)
    assert job["status"] == "REVIEW" and not job["alloc"]
    with store.begin() as c:
        assert app.lines(c) == before
    assert app.review(job["id"], "reject", {"note": "Pricing disputed"}) == "REJECTED"
    with store.begin() as c:
        assert app.lines(c) == before


def test_invalid_register_vendor(store):
    book = [r.copy() for r in rows]
    for row in book:
        if row[0] == "V001":
            row[header.index("status")] = "Suspended"
    with store.begin() as c:
        app.register(c, book)
    d = process(1)
    assert d["status"] == "REVIEW" and not d["alloc"]


def test_currency_rounding():
    assert cash(Decimal("10.005")) == Decimal("10.01")
    assert cash(Decimal("10.0049")) == Decimal("10.00")


def test_duplicate_keys(store):
    ex = extract(raw(1))
    hist = [dict(ex["data"], status="APPROVED")]
    ex["data"]["number"] = " inv - 5 0 5 "
    assert evaluate(store, ex, hist)["status"] == "REJECTED"
    ex["data"]["number"] = "INV-5O5"
    assert evaluate(store, ex, hist)["status"] == "REVIEW"
    other = extract(raw(7))
    other["data"]["number"] = hist[0]["number"]
    with store.begin() as c:
        assert decide(other, app.lines(c), hist, "5")["status"] == "APPROVED"


def test_simulation_preserves_store(store):
    process(7)
    with store.begin() as c:
        prior = (
            app.lines(c),
            app.jobs(c),
            app.settings(c),
            app.allrows(c, "select * from outbox"),
        )
    app.simulate("5")
    with store.begin() as c:
        assert prior == (
            app.lines(c),
            app.jobs(c),
            app.settings(c),
            app.allrows(c, "select * from outbox"),
        )


def test_replay_after_commit(store):
    submit = app.submit(raw(1), "invoice.pdf", "msg:7:att:1")
    owned = app.claim()
    app.process(owned)
    assert app.detail(submit)["status"] == "APPROVED"
    assert app.submit(raw(1), "renamed.pdf", "msg:7:att:1") == submit
    app.process(owned)
    with store.begin() as c:
        assert len(app.jobs(c)) == 1
        assert Decimal(app.lines(c)[0]["net_left"]) == 0
        assert app.sql(c, "select count(*) from outbox").scalar() == 1


def test_transaction_rollback(store, monkeypatch):
    job = app.submit(raw(1), "crash.pdf")
    sql = app.sql

    def fail_outbox(c, q, **p):
        if q.startswith("insert into outbox"):
            raise ConnectionError("synthetic write failure")
        return sql(c, q, **p)

    with monkeypatch.context() as m:
        m.setattr(app, "sql", fail_outbox)
        app.process(app.claim())
    assert app.detail(job)["status"] == "FAILED"
    with store.begin() as c:
        assert int(app.lines(c)[0]["qty_left"]) == 6
        assert app.sql(c, "select count(*) from outbox").scalar() == 0
