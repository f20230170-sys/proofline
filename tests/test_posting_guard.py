"""Synthetic approval attempts must prove every affected PO line before posting."""

import csv
import io
import json

import pytest
from fastapi.testclient import TestClient
from ledger_factory import header, pdf, rows, split_invoice
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from test_core import process
from test_ledger import ledger, run
from test_reconciliation import change, report

import app


def held(job, code):
    assert job["status"] == "REVIEW" and job["alloc"] == []
    (check,) = [
        x
        for x in job["checks"]
        if x["label"] == "Posting reconciliation" and not x["ok"]
    ]
    assert check["rule"] == "R30" and check["outcome"] == "FAIL"
    assert code in check["issues"] and check["po"] in job["reason"]
    assert not any(x["label"] == "Transactional recheck" for x in job["checks"])
    return check


def test_stale_after_extraction(store, monkeypatch):
    extract = app.extract

    def stale(raw):
        result = extract(raw)
        with store.begin() as c:
            change(c, "PO-101", qty_left="7", net_left="350000")
        return result

    monkeypatch.setattr(app, "extract", stale)
    job = process(1)
    check = held(job, "QUANTITY_DRIFT")
    assert check["control_version"] == "posting-v3"
    assert check["expected"] == {"qty": "6", "net": "300000"}
    assert check["actual"] == {"qty": "7", "net": "350000"}
    assert app.simulate("10") == [dict(id=job["id"], before="REVIEW", after="REVIEW")]
    assert report(store)["postings"] == 0
    assert ledger(store)["PO-101", "LAT5440"] == (7, 350000)
    with store.connect() as c:
        assert (
            json.loads(c.execute(text("select body from outbox")).scalar_one())[
                "status"
            ]
            == "REVIEW"
        )


@pytest.mark.parametrize("reverse", [False, True])
def test_two_po_hold_is_atomic(store, reverse):
    with store.begin() as c:
        change(c, "PO-102", net_left="500001")
    before = ledger(store)
    job = run(split_invoice(reverse=reverse, no="TWO-PO-11"))
    assert held(job, "NET_DRIFT")["po"] == "PO-102"
    for action in ["approve", "correct"]:
        assert (
            app.review(job["id"], action, {"note": "Rechecked against original"})
            == "REVIEW"
        )
        held(app.detail(job["id"]), "NET_DRIFT")
    assert len(app.detail(job["id"])["reviews"]) == 2
    assert ledger(store) == before and report(store)["postings"] == 0
    with store.connect() as c:
        assert not c.execute(text("select * from posting_receipts")).first()
    # An unrelated invoice must still have authority to post.
    assert process(1)["status"] == "APPROVED"
    assert report(store)["postings"] == 1


def test_drift_after_review_opened(store):
    job = process(7)
    assert job["status"] == "REVIEW"
    with store.begin() as c:
        change(c, "PO-707", net_left="10001")
    before = ledger(store)
    data = job["ex"]["data"]
    data["items"][0].update(price="1000", net="5000")
    data.update(subtotal="5000", tax="900", total="5900")
    assert (
        app.review(job["id"], "approve", {"note": "Rechecked", "data": data})
        == "REVIEW"
    )
    held(app.detail(job["id"]), "NET_DRIFT")
    assert ledger(store) == before


def test_only_affected_claims_stop_even_with_missing_ref(store):
    with store.begin() as c:
        c.execute(text("delete from procurement where ref=0"))
    assert process(9)["status"] == "APPROVED"
    assert report(store)["postings"] == 1
    with store.connect() as c:
        assert c.execute(
            text(
                "select a.ref=p.ref from item_allocations a join po_openings p on a.po=p.po and a.sku=p.sku and a.org=p.org"
            )
        ).scalar_one()


@pytest.mark.parametrize(
    "damage,code",
    [
        ("delete from po_openings where ref=0", "MISSING_OPENING"),
        ("update po_openings set origin='legacy' where ref=0", "UNCONFIRMED_LEGACY"),
        ("update po_openings set origin='incomplete' where ref=0", "INCOMPLETE_LEGACY"),
    ],
)
def test_unsupported_openings_hold(store, damage, code):
    with store.begin() as c:
        c.execute(text(damage))
    before = ledger(store)
    held(process(1), code)
    assert ledger(store) == before and report(store)["postings"] == 0


def register_file(*data):
    buf = io.StringIO()
    csv.writer(buf).writerows([header, *data])
    return {"file": ("original.csv", buf.getvalue().encode(), "text/csv")}


def test_independent_opening_and_recheck(store, monkeypatch):
    monkeypatch.setenv("EXTERNAL_WORKER", "1")
    monkeypatch.setenv("MANAGER_KEY", "synthetic-manager")
    with store.begin() as c:
        c.execute(text("update po_openings set origin='legacy' where ref in(0,1)"))
    job = process(1)
    held(job, "UNCONFIRMED_LEGACY")
    before = ledger(store)
    with TestClient(app.app) as client:
        path = "/api/v1/procurement/confirm-openings"
        assert client.post(path, files=register_file(rows[0])).status_code == 403
        client.headers.update({"X-Manager-Key": "synthetic-manager"})
        wrong = rows[1].copy()
        wrong[header.index("prior_qty")] = 1
        assert client.post(path, files=register_file(rows[0], wrong)).status_code == 422
        with store.connect() as c:
            assert not c.execute(text("select * from opening_confirmations")).first()
        with store.begin() as c:
            change(c, "PO-101", net_left="300001")
        # A matching original is not permission to overlook a separate problem.
        assert client.post(path, files=register_file(rows[0])).status_code == 422
        with store.begin() as c:
            change(c, "PO-101", net_left="300000")
        for _ in range(2):
            resp = client.post(path, files=register_file(rows[0]))
            assert resp.status_code == 200
        assert before == ledger(store)
        assert app.detail(job["id"])["status"] == "REVIEW"
        assert (
            app.review(
                job["id"],
                "approve",
                {"note": "Compared original register"},
                "synthetic-manager",
            )
            == "APPROVED"
        )
        assert ledger(store)["PO-101", "LAT5440"] == (0, 0)
        with store.connect() as c:
            assert c.execute(
                text("select ref,actor from opening_confirmations")
            ).all() == [(0, "demo")]
        assert app.detail(job["id"])["reviews"][-1]["checks"] == job["checks"]
        assert report(store)["status"] == "UNVERIFIED"


def test_receipts_cannot_be_mutated(store):
    assert process(1)["status"] == "APPROVED"
    for q in ("delete from posting_receipts", "update posting_receipts set net=20000"):
        with pytest.raises(DBAPIError, match="append-only"), store.begin() as c:
            c.execute(text(q))
    if not app.pg:
        with pytest.raises(DBAPIError, match="append-only"), store.begin() as c:
            c.execute(
                text(
                    "insert or replace into posting_receipts select * from posting_receipts"
                )
            )
    assert report(store)["status"] == "BALANCED"


def test_matching_journal_decision_and_balance_cannot_rewrite_history(store):
    assert process(12)["status"] == "APPROVED"
    with store.begin() as c:
        job, body = c.execute(text("select id,body from jobs")).one()
        data = json.loads(body)
        data["alloc"][0].update(net="39999")
        c.execute(
            text("update jobs set body=:body where id=:id"),
            dict(body=json.dumps(data), id=job),
        )
        c.execute(text("update item_allocations set net=39999"))
        change(c, "PO-606", net_left="60001")
    before = ledger(store)
    held(process(13), "RECEIPT_MISMATCH")
    assert ledger(store) == before and report(store)["postings"] == 1


def test_deleted_posting_and_stale_decision_cannot_release_capacity(store):
    assert process(12)["status"] == "APPROVED"
    with store.begin() as c:
        c.execute(text("delete from item_allocations"))
        c.execute(text("update jobs set status='REJECTED'"))
        change(c, "PO-606", qty_left="100", net_left="100000")
    before = ledger(store)
    held(process(13), "MISSING_POSTING")
    assert ledger(store) == before and report(store)["postings"] == 0


def test_stale_decision_with_unchanged_balance(store):
    assert process(12)["status"] == "APPROVED"
    with store.begin() as c:
        doc = json.loads(c.execute(text("select body from jobs")).scalar_one())
        c.execute(
            text("update jobs set body=:b"),
            {"b": json.dumps(dict(doc, status="REVIEW"))},
        )
    held(process(13), "DECISION_MISMATCH")


def test_reject_and_corrected_document_are_separate(store):
    job = process(7)
    assert app.review(job["id"], "reject", {"note": "Request correction"}) == "REJECTED"
    corrected = process(8)
    assert corrected["status"] == "APPROVED"
    assert report(store)["postings"] == 1
    assert next(
        check
        for check in corrected["checks"]
        if check["label"] == "Posting reconciliation"
    )["ok"]
    assert ledger(store)["PO-707", "LAMP"] == (5, 5000)


def test_lost_receipt_aborts_decision(store, monkeypatch):
    original = app.sql

    def skip(c, query, **args):
        if query.startswith("insert into posting_receipts") and args["po"] == "PO-102":
            return original(c, "select 1")
        return original(c, query, **args)

    before = ledger(store)
    monkeypatch.setattr(app, "sql", skip)
    assert run(split_invoice())["status"] == "FAILED"
    assert ledger(store) == before
    with store.connect() as c:
        for table in ("item_allocations", "posting_receipts", "outbox"):
            assert c.execute(text("select count(*) from " + table)).scalar_one() == 0


def test_automatic_partial_spend_uses_net_not_list_price(store):
    # 07 is within the synthetic 5% tolerance. Unit price is 1000 on the order.
    with store.begin() as c:
        cfg = app.settings(c)
        cfg["tolerance"] = "5"
        c.execute(text("update settings set body=:body"), dict(body=json.dumps(cfg)))
    job = process(7)
    assert job["status"] == "APPROVED"
    check = next(x for x in job["checks"] if x["label"] == "Posting reconciliation")
    assert check["claim"] == {"qty": "5", "net": "5250"}
    assert job["lookup"]["status"] == "MATCH" and job["lookup"]["register_count"] == 1
    assert ledger(store)["PO-707", "LAMP"] == (5, 4750)
    with store.begin() as c:
        change(c, "PO-707", net_left="5000")
    job = run(
        pdf(
            v="V007",
            no="DIFFERENT-991",
            po="PO-707",
            items=["LAMP | Task lamp | 5 | 1000 | 5000"],
            net=5000,
        )
    )
    check = held(job, "NET_DRIFT")
    assert "UNSUPPORTED_CLAIM" in check["issues"]
    assert report(store)["postings"] == 1
