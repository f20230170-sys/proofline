"""Prove shadow line parity without switching procurement reads or replaying debits."""

from decimal import Decimal

import pytest
from alembic import command
from alembic.config import Config
from ledger_factory import header, pdf, rows, split_invoice
from sqlalchemy import event, inspect, text
from test_core import process
from test_ledger import ledger, run, shadow
from test_posting_guard import held
from test_reconciliation import line, report

import app
import reconciliation
import storage
from rules import capacity, num


def test_reordered_import_and_fractional_siblings(store):
    first = rows[0].copy()
    first[header.index("sku")] = "SPARE"
    for k, v in dict(
        quantity="99999999.9999",
        price="1234.5678",
        prior_qty="0.0001",
        prior_net="2.0001",
    ).items():
        first[header.index(k)] = v
    expected = (
        Decimal("99999999.9998"),
        Decimal("99999999.9999") * Decimal("1234.5678") - Decimal("2.0001"),
    )
    for book in ([first, rows[0]], [rows[0], first]):
        with store.begin() as c:
            app.register(c, book)
            assert (
                app.sql(c, "select count(*) from po_orders where org=:org").scalar_one()
                == 1
            )
            assert app.sql(
                c, "select ref from po_lines where org=:org and sku='SPARE'"
            ).scalar_one() == book.index(first)
        assert shadow(store) == ledger(store)
        assert shadow(store)["PO-101", "SPARE"] == expected
    result = run(
        pdf(items=["LAT5440 | Latitude 5440 Notebook | 2 | 50000 | 100000"], net=100000)
    )
    assert result["status"] == "APPROVED", result["reason"]
    assert (
        shadow(store)
        == ledger(store)
        == {("PO-101", "SPARE"): expected, ("PO-101", "LAT5440"): (4, 200000)}
    )
    with pytest.raises(ValueError, match="first approval"), store.begin() as c:
        app.register(c, rows)
    assert shadow(store) == ledger(store)


def remove_projection(store):
    with store.begin() as c:
        app.lock(c)
        cfg = Config()
        cfg.set_main_option("script_location", "migrations")
        cfg.attributes["connection"] = c
        command.downgrade(cfg, "003_posting_evidence")


def test_upgrade_partial_rehearsal(store):
    assert run(split_invoice(reverse=True))["status"] == "APPROVED"
    original = ledger(store)
    assert original["PO-101", "LAT5440"] == (5, 250000)
    remove_projection(store)
    with store.begin() as c:
        app.lock(c)
        assert (
            c.execute(text("select count(*) from posting_receipts")).scalar_one() == 2
        )
        for _ in range(2):
            storage.migrate(c)
            assert all(
                x["parity"] == "MATCH"
                for x in reconciliation.snapshot(c, app.org())["lines"]
            )
    app.init()
    assert shadow(store) == ledger(store) == original
    assert report(store)["postings"] == 2


@pytest.mark.parametrize(
    "damage,issue",
    [
        ("delete from po_lines where ref=1", "MISSING_SQL_LINE"),
        ("update po_lines set net_left='499999.99' where ref=1", "SQL_BALANCE_DRIFT"),
        (
            "update po_lines set description='Other product' where ref=1",
            "SQL_FACT_DRIFT",
        ),
        ("update po_orders set currency='USD' where po='PO-102'", "SQL_FACT_DRIFT"),
    ],
)
def test_parallel_drift_stays_local(store, damage, issue):
    before = ledger(store)
    with store.begin() as c:
        c.execute(text(damage))
    original_shadow = shadow(store)
    app.init()
    audit = report(store)
    assert audit["exceptions"] == 1
    assert line(audit, "PO-102")["parity"] == "MISMATCH"
    job = run(split_invoice())
    evidence = held(job, issue)
    assert evidence["po"] == "PO-102" and evidence["parity"] == "MISMATCH"
    assert app.simulate("10") == [dict(id=job["id"], before="REVIEW", after="REVIEW")]
    if issue == "SQL_BALANCE_DRIFT":
        assert evidence["sql_balance"]["net"] == "499999.99"
    assert app.review(job["id"], "approve", {"note": "Do not bypass"}) == "REVIEW"
    assert (
        shadow(store) == original_shadow
        and ledger(store) == before
        and report(store)["postings"] == 0
    )
    assert process(12)["status"] == "APPROVED"
    assert line(report(store), "PO-606")["parity"] == "MATCH"


def test_second_shadow_debit_rolls_back_both_orders(store):
    before = ledger(store)

    def fail_last(c, cursor, stmt, params, ctx, many):
        if stmt.strip().lower().startswith("update po_lines"):
            updates.append(stmt)
            if len(updates) == 2:
                raise RuntimeError("Synthetic second write failure")

    updates = []
    event.listen(store, "after_cursor_execute", fail_last)
    try:
        job = run(split_invoice())
    finally:
        event.remove(store, "after_cursor_execute", fail_last)
    assert len(updates) == 2 and job["status"] == "FAILED"
    assert shadow(store) == ledger(store) == before and report(store)["postings"] == 0
    with store.connect() as c:
        for table in ("posting_receipts", "item_allocations", "outbox"):
            assert c.execute(text("select count(*) from " + table)).scalar_one() == 0
    app.reprocess(job["id"])
    app.process(app.claim())
    assert app.detail(job["id"])["status"] == "APPROVED"
    assert shadow(store) == ledger(store) and report(store)["postings"] == 2


def test_replacement_rollback(store):
    old = ledger(store)
    with pytest.raises(RuntimeError, match="cancelled"), store.begin() as c:
        app.register(c, [rows[-1]])
        assert (
            app.sql(c, "select count(*) from po_lines where org=:org").scalar_one() == 1
        )
        raise RuntimeError("cancelled")
    assert shadow(store) == ledger(store) == old
    assert report(store)["status"] == "BALANCED"


def test_product_precision_survives_actual_spend(store):
    # Both source values satisfy the four-place import contract. Their product has eight.
    row = rows[0].copy()
    for field, value in dict(
        quantity="6.0001", price="50000.0001", prior_qty=0, prior_net=0
    ).items():
        row[header.index(field)] = value
    with store.begin() as c:
        app.register(c, [row])
    assert shadow(store) == ledger(store)
    result = process(1)
    assert result["status"] == "APPROVED", result["reason"]
    assert shadow(store) == ledger(store)
    assert shadow(store)["PO-101", "LAT5440"] == (
        Decimal("0.0001"),
        Decimal("5.00060001"),
    )
    # This precision belongs to the ledger, never the invoice input.
    assert num("5.00060001") == -1
    assert report(store)["status"] == "BALANCED"


def test_upgrade_failure_leaves_003_intact(store):
    def abort(c, cursor, stmt, params, ctx, many):
        if stmt.strip().lower().startswith("insert into po_lines"):
            raise RuntimeError("Synthetic interrupted backfill")

    original = ledger(store)
    remove_projection(store)
    event.listen(store, "after_cursor_execute", abort)
    try:
        with pytest.raises(RuntimeError, match="interrupted backfill"):
            app.init()
    finally:
        event.remove(store, "after_cursor_execute", abort)
    with store.connect() as c:
        assert (
            c.execute(text("select version_num from alembic_version")).scalar_one()
            == "003_posting_evidence"
        )
        assert not {"po_orders", "po_lines"}.intersection(inspect(c).get_table_names())
    assert ledger(store) == original
    app.init()
    assert shadow(store) == ledger(store) == original


def test_staged_shadow_drift_is_technical_rollback(store):
    before = ledger(store)

    def drift(c, cursor, stmt, params, ctx, many):
        if stmt.strip().lower().startswith("insert into posting_receipts"):
            c.execute(text("update po_lines set qty_left='6' where ref=0"))

    event.listen(store, "after_cursor_execute", drift)
    try:
        job = process(1)
    finally:
        event.remove(store, "after_cursor_execute", drift)
    assert job["status"] == "FAILED"
    assert shadow(store) == ledger(store) == before and report(store)["postings"] == 0


def test_capacity_keeps_all_product_digits_and_small_residuals(store):
    row = rows[0].copy()
    for column in ("quantity", "price"):
        row[header.index(column)] = "999999999999.9999"
    for column in ("prior_qty", "prior_net"):
        row[header.index(column)] = 0
    with store.begin() as c:
        app.register(c, [row])
    expected = Decimal("999999999999999800000000.00000001")
    assert shadow(store) == ledger(store)
    assert next(iter(shadow(store).values()))[1] == expected
    assert report(store)["status"] == "BALANCED"
    assert capacity("1E-8") == Decimal("0.00000001")
    for invalid in ("1E-9", "1e3000", "Infinity", "-4", "NaN", "10.000000001"):
        assert capacity(invalid) == -1


def test_all_demo_decisions_conserve_both_ledgers(store):
    for n in range(1, 17):
        before = ledger(store)
        job = process(n)
        assert job["status"] in ("APPROVED", "REVIEW", "REJECTED")
        current = ledger(store)
        assert shadow(store) == current
        audit = report(store)
        assert audit["status"] == "BALANCED"
        assert all(
            item["parity"] == "MATCH"
            and item["sql_balance"] == item["recorded"] == item["expected"]
            for item in audit["lines"]
        )
        if job["status"] != "APPROVED":
            assert current == before and not job["alloc"]
