"""Rebuild availability from opening facts and postings; never repair in a read."""

import json
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from ledger_factory import header, rows, split_invoice
from sqlalchemy import event, text
from test_core import process
from test_ledger import run

import app
from reconciliation import reconcile


def report(store):
    return reconcile(store, app.org())


def line(result, po, sku=None):
    (row,) = [
        r for r in result["lines"] if r["po"] == po and (sku is None or r["sku"] == sku)
    ]
    return row


def values(pair):
    return Decimal(pair["qty"]), Decimal(pair["net"])


def change(c, po, **fields):
    ref, body = app.sql(
        c,
        "select ref,body from procurement where org=:org and body like :name",
        name=f'%"{po}"%',
    ).one()
    app.sql(
        c,
        "update procurement set body=:body where org=:org and ref=:ref",
        body=json.dumps(dict(json.loads(body), **fields)),
        ref=ref,
    )


def test_opening_and_exact_exhaustion(store):
    app.init()  # a second startup of a fresh store is a no-op
    before = report(store)
    assert before["status"] == "BALANCED" and len(before["lines"]) == len(rows)
    first = line(before, "PO-101")
    assert values(first["prior"]) == (4, 200000)
    assert values(first["expected"]) == (6, 300000)
    assert process(1)["status"] == "APPROVED"
    for n in (6, 11):
        assert process(n)["status"] != "APPROVED"
    app.init()
    after = report(store)
    assert after["status"] == "BALANCED" and after["postings"] == 1
    spent = line(after, "PO-101")
    assert values(spent["posted"]) == (6, 300000)
    assert values(spent["expected"]) == values(spent["recorded"]) == (0, 0)
    assert values(spent["difference"]) == (0, 0)


def test_reimport_replaces_openings_without_rounding(store):
    row = rows[0].copy()
    for key, v in dict(
        quantity="2.375", price="10.40", prior_qty="0.25", prior_net="2.59"
    ).items():
        row[header.index(key)] = v
    with store.begin() as c:
        app.register(c, [row])
    result = report(store)
    assert result["status"] == "BALANCED" and len(result["lines"]) == 1
    item = result["lines"][0]
    assert values(item["expected"]) == (Decimal("2.125"), Decimal("22.11"))
    with store.begin() as c:
        change(c, item["po"], prior_net="2.60", net_left="22.10")
    changed = report(store)["lines"][0]
    assert "OPENING_CHANGED" in changed["issues"]
    assert Decimal(changed["difference"]["net"]) == Decimal("-0.01")


def test_mismatch_cannot_cancel_or_repair(store):
    assert run(split_invoice())["status"] == "APPROVED"
    with store.begin() as c:
        change(c, "PO-101", net_left="250001")
        change(c, "PO-102", net_left="449999", qty_left="10")
    statements = []

    def capture(c, cursor, stmt, params, ctx, many):
        statements.append(stmt.split()[0].upper())

    event.listen(store, "before_cursor_execute", capture)
    try:
        result = report(store)
        assert report(store) == result
    finally:
        event.remove(store, "before_cursor_execute", capture)
    assert set(statements) <= {"SELECT", "BEGIN", "SET"}
    assert result["status"] == "DRIFT" and result["postings"] == 2
    assert result["exceptions"] == 2
    assert values(line(result, "PO-101")["difference"]) == (0, 1)
    assert values(line(result, "PO-102")["difference"]) == (1, -1)
    assert "NET_DRIFT" in line(result, "PO-101")["issues"]
    assert "QUANTITY_DRIFT" in line(result, "PO-102")["issues"]


@pytest.mark.parametrize(
    ("damage", "code"),
    [
        ("delete from procurement where ref=1", "MISSING_REGISTER"),
        ("delete from item_allocations", "MISSING_POSTING"),
        ("update item_allocations set net=299999", "AMOUNT_MISMATCH"),
        ("update item_allocations set sku='UNRELATED'", "WRONG_LINE"),
        ("update jobs set status='REVIEW'", "UNAPPROVED_POSTING"),
        ("delete from po_openings where ref=0", "MISSING_OPENING"),
        ("update procurement set body='invalid' where ref=0", "INVALID_REGISTER"),
    ],
)
def test_damaged_ledger_never_reports_clean(store, damage, code):
    assert process(1)["status"] == "APPROVED"
    with store.begin() as c:
        c.execute(text(damage))
    result = report(store)
    assert result["status"] == "DRIFT"
    assert any(code in item["issues"] for item in result["lines"])
    assert report(store) == result


def test_drift_authorised_read_only(store, monkeypatch):
    monkeypatch.setenv("EXTERNAL_WORKER", "1")
    monkeypatch.setenv("MANAGER_KEY", "synthetic-manager")
    with TestClient(app.app) as client:
        url = "/api/v1/procurement/reconciliation"
        assert client.get(url).status_code == 403
        headers = {"X-Manager-Key": "synthetic-manager"}
        with store.begin() as c:
            change(c, "PO-101", net_left="not an amount")
        response = client.get(url, headers=headers)
        assert response.status_code == 200 and response.json()["status"] == "DRIFT"
        assert "no-store" in response.headers["Cache-Control"]
        assert client.post(url, headers=headers).status_code == 405
        assert "not an amount" not in response.text
        with store.begin() as c:
            assert app.lines(c)[0]["net_left"] == "not an amount"


def test_import_during_read_cannot_mix_snapshots(store):
    if not app.pg:
        # Permit a writer to commit before a SQLite reader releases its snapshot.
        with store.connect() as c:
            assert c.exec_driver_sql("pragma journal_mode=wal").scalar_one() == "wal"
    before = report(store)
    writes = []

    def replace_after_first_read(c, cursor, statement, params, context, multiple):
        if not writes and statement.strip().lower().startswith("select"):
            writes.append(True)
            with store.begin() as writer:
                app.register(writer, [rows[-1]])

    event.listen(store, "after_cursor_execute", replace_after_first_read)
    try:
        assert report(store) == before
    finally:
        event.remove(store, "after_cursor_execute", replace_after_first_read)
    after = report(store)
    assert writes and after["status"] == "BALANCED" and len(after["lines"]) == 1


def test_equal_tampering_still_fails_evidence(store):
    assert process(1)["status"] == "APPROVED"
    with store.begin() as c:
        c.execute(text("update item_allocations set net=299999"))
        change(c, "PO-101", net_left="1")
    row = line(report(store), "PO-101")
    assert values(row["difference"]) == (0, 0)
    assert (
        row["issues"] == ["AMOUNT_MISMATCH", "RECEIPT_MISMATCH", "SQL_BALANCE_DRIFT"]
        and row["status"] == "DRIFT"
    )


def test_corrupt_posting_ref_never_counts_as_other_line(store):
    assert process(1)["status"] == "APPROVED"
    with store.begin() as c:
        c.execute(text("update item_allocations set ref=1"))
    result = report(store)
    first, second = result["lines"][:2]
    assert "MISSING_POSTING" in first["issues"]
    assert {"WRONG_LINE", "UNEXPECTED_POSTING"} <= set(second["issues"])
    assert result["exceptions"] == 2


def test_register_and_opening_rollback_together(store, monkeypatch):
    import reconciliation
    from reconciliation import capture

    old = report(store)

    def fault(*a):
        capture(*a)
        raise RuntimeError("injected error")

    monkeypatch.setattr(reconciliation, "capture", fault)
    with pytest.raises(RuntimeError, match="injected"):
        with store.begin() as c:
            app.register(c, [rows[-1]])
    assert report(store) == old
