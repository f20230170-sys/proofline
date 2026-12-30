"""Compare synthetic PO choices at the decision boundary, never at graph intake."""

from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal

import pytest
from ledger_factory import header, pdf, rows, split_invoice
from sqlalchemy import event, text
from test_core import process
from test_ledger import ledger, run, shadow
from test_reconciliation import report

import app


def matched(r, path, size):
    proof = r["lookup"]
    assert proof["authority"] == "register" and proof["status"] == "MATCH"
    assert proof["path"] == path and not proof["issues"]
    assert proof["register_count"] == proof["sql_count"] == size
    assert proof["lock_to_selection_us"] >= proof["sql_us"] >= 0
    assert proof["register_rows"] >= proof["sql_rows"]
    return proof


def test_sparse_split_lookup(store):
    with store.begin() as c:
        app.register(c, [rows[2], rows[1], rows[3], rows[0]])
        c.execute(text("delete from procurement where ref in (0,2)"))
    job = run(split_invoice(reverse=True))
    assert job["status"] == "APPROVED"
    found = matched(job, "split", 2)
    assert found["sql_rows"] == 2
    assert [
        (a["po"], a["sku"], Decimal(a["qty"]), Decimal(a["net"])) for a in job["alloc"]
    ] == [
        (rows[j][header.index("po")], rows[j][header.index("sku")], 1, 50000)
        for j in (1, 0)
    ]
    with store.begin() as c:
        assert c.execute(
            text("select ref from posting_receipts order by ref")
        ).scalars().all() == [1, 3]
    assert shadow(store) == ledger(store)


def test_component_order_repeated_and_unknown(store):
    with store.begin() as c:
        app.register(c, list(reversed(rows)))
    job = process(4)
    assert job["status"] == "APPROVED"
    matched(job, "explicit", 3)
    assert (
        len(job["alloc"]) == 3 and sum(Decimal(a["net"]) for a in job["alloc"]) == 62000
    )
    old = ledger(store)
    for n, sku in enumerate(["NOT-A-PRODUCT", "EXTRA+EXTRA"]):
        result = run(
            pdf(
                no=f"SYN-MISS-{n}",
                items=[f"{sku} | Unknown product | 1 | 50000 | 50000"],
                net=50000,
            )
        )
        assert result["status"] == "REVIEW"
        matched(result, "explicit", 0)
    assert old == ledger(store) == shadow(store)


def test_ambiguous_and_unique_are_distinct(store):
    matched(process(2), "inferred", 0)
    job = process(3)
    assert job["status"] == "APPROVED"
    matched(job, "inferred", 1)


def test_missing_alternative_blocks_inferred_not_explicit(store):
    # Only the SQL projection has a second exact eligible model; the original on
    # the claimed PO is healthy, so line-only reconciliation cannot catch this.
    with store.begin() as c:
        c.execute(
            text(
                "update po_lines set description=(select description from po_lines where ref=1),sku='ALTERNATE' where ref=0"
            )
        )
    before = ledger(store)
    job = process(3)
    assert job["status"] == "REVIEW" and not job["alloc"]
    proof = job["lookup"]
    assert proof["status"] == "DRIFT" and "CANDIDATE_DRIFT" in proof["issues"]
    assert proof["register_count"] == 1 and proof["sql_count"] == 2
    assert ledger(store) == before and report(store)["postings"] == 0
    assert app.simulate("10")[0]["after"] == "REVIEW"
    assert app.review(job["id"], "approve", {"note": "Recheck original"}) == "REVIEW"
    assert app.detail(job["id"])["reviews"][-1]["prior_lookup"] == proof
    assert ledger(store) == before
    matched(process(9), "explicit", 1)


def test_drift_between_lookup_and_locked_decision(store, monkeypatch):
    evidence = app.matching_evidence

    def stale(*args):
        result = evidence(*args)
        with store.begin() as c:
            c.execute(text("update po_lines set net_left='499999' where ref=1"))
        return result

    monkeypatch.setattr(app, "matching_evidence", stale)
    job = process(3)
    assert job["status"] == "REVIEW" and "BALANCE_DRIFT" in job["lookup"]["issues"]
    assert not job["alloc"] and report(store)["postings"] == 0


def test_rollback_mode_keeps_dual_write_and_guard(store, monkeypatch):
    monkeypatch.setenv("PROOFLINE_ORDER_LOOKUP", "register")

    def forbidden(*args):
        raise AssertionError("SQL candidate path should be off")

    query = app.order_lookup.query
    monkeypatch.setattr(app.order_lookup, "query", forbidden)
    first = process(12)
    assert first["lookup"]["status"] == "BYPASSED" and first["status"] == "APPROVED"
    assert shadow(store) == ledger(store)
    with store.begin() as c:
        assert (
            c.execute(
                text("update po_lines set net_left='60001' where po=:po"),
                {"po": first["alloc"][0]["po"]},
            ).rowcount
            == 1
        )
    second = process(13)
    assert second["status"] == "REVIEW" and "SQL_BALANCE_DRIFT" in [
        code for ch in second["checks"] for code in ch.get("issues", [])
    ]
    assert report(store)["postings"] == 1
    monkeypatch.delenv(app.order_lookup.SETTING)
    monkeypatch.setattr(app.order_lookup, "query", query)
    matched(process(1), "explicit", 1)
    assert report(store)["postings"] == 2


def test_disjoint_writers_agree(store):
    jobs = [
        app.submit(next(app.root.glob(f"{n:02}-*.pdf")).read_bytes(), "claim.pdf")
        for n in (1, 12)
    ]
    claims = [app.claim(), app.claim()]
    with ThreadPoolExecutor(2) as pool:
        list(pool.map(app.process, claims))
    for job in jobs:
        r = app.detail(job)
        assert r["status"] == "APPROVED"
        matched(r, "explicit", 1)
    assert shadow(store) == ledger(store) and report(store)["postings"] == 2


def test_lookup_failure_before_debit_is_retryable(store):
    before = ledger(store)
    errors = []

    def fail(conn, cursor, stmt, params, ctx, many):
        if "/* po-candidates */" in stmt:
            errors.append(True)
            raise RuntimeError("Synthetic query interrupted")

    event.listen(store, "before_cursor_execute", fail)
    try:
        job = run(split_invoice())
    finally:
        event.remove(store, "before_cursor_execute", fail)
    assert errors and job["status"] == "FAILED"
    assert shadow(store) == ledger(store) == before and not report(store)["postings"]
    app.reprocess(job["id"])
    app.process(app.claim())
    r = app.detail(job["id"])
    matched(r, "split", 2)
    assert r["status"] == "APPROVED" and report(store)["postings"] == 2


def test_tied_orders_then_selection(store):
    other = rows[1].copy()
    other[header.index("po")] = "PO-109"
    with store.begin() as c:
        app.register(c, [rows[1], other])
    job = process(3)
    assert job["status"] == "REVIEW" and not job["alloc"]
    matched(job, "inferred", 2)
    assert (
        app.review(
            job["id"], "approve", {"po": "PO-102", "note": "Reviewed supplier order"}
        )
        == "APPROVED"
    )
    current = app.detail(job["id"])
    assert matched(current, "selected", 1)["sql_rows"] == 1
    assert current["reviews"][-1]["prior_lookup"] == job["lookup"]
    assert report(store)["postings"] == 1


def test_changed_order_while_in_review(store):
    job = process(7)
    matched(job, "explicit", 1)
    closed = next(r.copy() for r in rows if r[header.index("po")] == "PO-707")
    closed[header.index("po_status")] = "Closed"
    with store.begin() as c:
        app.register(c, [closed])
    assert (
        app.review(job["id"], "approve", {"note": "Recheck against latest order"})
        == "REVIEW"
    )
    current = app.detail(job["id"])
    assert matched(current, "explicit", 1)["register_rows"] == 1
    assert current["reviews"][-1]["prior_lookup"] == job["lookup"]
    assert not current["alloc"] and not report(store)["postings"]


def test_repeated_line_is_not_an_extra_allocation(store):
    job = run(
        pdf(
            no="TWO-ROWS",
            items=["LAT5440 | Latitude 5440 Notebook | 1 | 50000 | 50000"] * 2,
            net=100000,
        )
    )
    assert job["status"] == "REVIEW" and not job["alloc"]
    matched(job, "explicit", 2)
    assert not report(store)["postings"]


def test_invalid_read_source_is_refused(store, monkeypatch):
    monkeypatch.setenv(app.order_lookup.SETTING, "sql")
    with pytest.raises(ValueError, match="Order lookup"):
        app.init()


@pytest.mark.parametrize(
    ("fault", "issue"), [("reverse", "CANDIDATE_DRIFT"), ("price", "CLAIM_DRIFT")]
)
def test_component_comparison_is_ordered_and_uses_actual_net(
    store, monkeypatch, fault, issue
):
    query = app.order_lookup.query

    def damaged(c, target):
        data = query(c, target)
        if fault == "reverse":
            return data[::-1]
        ref, first = data[0]
        return [(ref, dict(first, price="1")), *data[1:]]

    monkeypatch.setattr(app.order_lookup, "query", damaged)
    before = ledger(store)
    job = process(4)
    assert job["status"] == "REVIEW" and not job["alloc"]
    assert issue in job["lookup"]["issues"]
    assert ledger(store) == before == shadow(store) and not report(store)["postings"]


def test_inferred_ignores_closed_and_other_currency_orders(store):
    other = rows[1].copy()
    other[header.index("po")] = "PO-109"
    other[header.index("currency")] = "USD"
    closed = rows[1].copy()
    closed[header.index("po")] = "PO-110"
    closed[header.index("po_status")] = "Closed"
    with store.begin() as c:
        app.register(c, [other, rows[1], closed, *rows[2:]])
    job = process(3)
    assert matched(job, "inferred", 1)["sql_rows"] == 1
    assert job["status"] == "APPROVED" and job["po"] == "PO-102"
