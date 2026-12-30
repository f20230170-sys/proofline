"""The second proof must use staged rows, not an assumed successful debit."""

import json
from collections import Counter
from decimal import Decimal, localcontext

import pytest
from ledger_factory import rows, split_invoice
from sqlalchemy import event, text
from test_core import process
from test_ledger import ledger, run, shadow
from test_reconciliation import change, report

import app
import reconciliation


def test_recompute_only_the_split_after_writes(store, monkeypatch):
    prior = process(12)
    assert prior["status"] == "APPROVED"
    original = reconciliation.compare
    called = []

    def observe(row, *args):
        called.append(row["ref"])
        return original(row, *args)

    with monkeypatch.context() as patch:
        patch.setattr(reconciliation, "compare", observe)
        job = run(split_invoice(reverse=True))
    assert job["status"] == "APPROVED"
    assert Counter(called) == Counter(range(len(rows))) + Counter([0, 1])
    guards = [
        check for check in job["checks"] if check.get("control_version") == "posting-v3"
    ]
    assert len(guards) == 2 and all(check["ok"] for check in guards)
    assert shadow(store) == ledger(store)
    full = report(store)
    assert full["status"] == "BALANCED" and full["postings"] == 3


@pytest.mark.parametrize(
    "damage",
    [
        "update item_allocations set net=123 where ref=:ref",
        "update jobs set body='{}' where id=:old",
        """insert into posting_receipts(org,job,ref,po,sku,qty,net,origin)
        select org,(select id from jobs where status='APPROVED' and id<>:old),
               ref,po,sku,qty,net,'decision' from posting_receipts where job=:old""",
        "delete from po_lines where ref=1",
        "update po_orders set po_status='Closed' where po='PO-101'",
        "update po_openings set origin='legacy' where ref=:ref",
        "update procurement set body='{}' where ref=:ref",
        "update jobs set body='{}' where status='APPROVED' and id<>:old",
        "delete from item_allocations where ref=:ref",
        "update jobs set status='REVIEW' where status='APPROVED' and id=:old",
        "delete from po_openings where ref=:ref",
        "update po_lines set qty_left=99 where ref=:ref",
        "update po_openings set price=49999 where ref=1",
        "update item_allocations set net=49999 where ref=1",
    ],
)
def test_changed_proof_rolls_back_both_lines(store, monkeypatch, damage):
    old = process(12)
    assert old["status"] == "APPROVED" and old["alloc"][0]["po"] == "PO-202"
    balances = ledger(store)
    with store.connect() as c:
        ref = c.execute(text("select ref from posting_receipts")).scalar_one()
    seen = []

    def drift(c, cursor, stmt, params, ctx, many):
        if stmt.strip().lower().startswith("insert into outbox") and not seen:
            before = c.execute(
                text("select count(*) from posting_receipts")
            ).scalar_one()
            result = c.execute(text(damage), {"old": old["id"], "ref": ref})
            # Fail the test (not just the worker) if the fixture changed no row.
            seen.append((before, result.rowcount))

    event.listen(store, "after_cursor_execute", drift)
    try:
        attempt = run(split_invoice(reverse=True))
    finally:
        event.remove(store, "after_cursor_execute", drift)
    assert seen == [(3, 1)]
    assert attempt["status"] == "FAILED"
    assert ledger(store) == shadow(store) == balances
    assert app.detail(old["id"])["status"] == "APPROVED"
    assert report(store)["postings"] == 1 and report(store)["status"] == "BALANCED"
    with store.connect() as c:
        for table in ("item_allocations", "posting_receipts", "outbox"):
            assert c.execute(text("select count(*) from " + table)).scalar_one() == 1
    app.reprocess(attempt["id"])
    app.process(app.claim())
    assert app.detail(attempt["id"])["status"] == "APPROVED"
    assert report(store)["postings"] == 3
    assert report(store)["status"] == "BALANCED"


def test_older_unrelated_hold_is_preserved_not_global(store):
    old = process(12)
    with store.begin() as c:
        c.execute(
            text("update jobs set body=:bad where id=:id"),
            dict(id=old["id"], bad=json.dumps(dict(old, status="REVIEW"))),
        )
        change(c, "PO-707", qty_left="1")
    original = report(store)
    assert original["status"] == "DRIFT"
    assert run(split_invoice(reverse=True))["status"] == "APPROVED"
    current = report(store)
    assert current["exceptions"] == original["exceptions"]
    assert current["postings"] == 3
    assert process(13)["status"] == "REVIEW"
    assert report(store)["postings"] == 3


def test_proof_cannot_leave_org_or_writer_attempt(store, monkeypatch):
    saved = []
    original = reconciliation.assert_posted

    def verify(c, org, job, proof):
        with pytest.raises(RuntimeError, match="transaction"):
            original(c, "other-synthetic", job, proof)
        original(c, org, job, proof)
        saved.append((org, job, proof))

    monkeypatch.setattr(reconciliation, "assert_posted", verify)
    assert process(1)["status"] == "APPROVED"
    (args,) = saved
    with store.begin() as c:
        app.lock(c)
        with pytest.raises(RuntimeError, match="transaction"):
            original(c, *args)
    assert report(store)["postings"] == 1


def test_prior_spend_is_local_to_locked_attempt(store, monkeypatch):
    original = reconciliation.assert_posted
    count = 0

    def check(c, org, job, proof):
        nonlocal count
        original(c, org, job, proof)
        # Independent full pass over all history in this same uncommitted transaction.
        with localcontext() as ctx:
            ctx.prec = 64
            full = reconciliation.snapshot(c, org)
            assert full["status"] == "BALANCED"
            assert full["postings"] == count + 1
            for control in proof.checks:
                ref = control["ref"]
                row = next(line for line in full["lines"] if line["ref"] == ref)
                for unit in ("qty", "net"):
                    assert Decimal(row["expected"][unit]) == Decimal(
                        control["expected"][unit]
                    ) - Decimal(control["claim"][unit])
            count += 1

    monkeypatch.setattr(reconciliation, "assert_posted", check)
    assert process(12)["status"] == "APPROVED"
    assert process(13)["status"] == "APPROVED"
    assert process(14)["status"] == "REVIEW"
    assert count == 2 and report(store)["postings"] == 2
    assert shadow(store) == ledger(store)


def test_non_balance_facts_are_not_part_of_debit(store, monkeypatch):
    real = reconciliation.assert_posted

    def altered(c, org, job, proof):
        # Both views agree on the replacement. It was not one of our approved writes.
        c.execute(
            text("update po_orders set po_status='Closed' where org=:org and po=:po"),
            dict(org=org, po=proof.checks[0]["po"]),
        )
        change(c, proof.checks[0]["po"], po_status="Closed")
        real(c, org, job, proof)

    monkeypatch.setattr(reconciliation, "assert_posted", altered)
    before = ledger(store)
    assert process(1)["status"] == "FAILED"
    assert ledger(store) == shadow(store) == before and report(store)["postings"] == 0


def test_unchanged_history_needs_no_extra_financial_decode(store, monkeypatch):
    previous = process(12)
    assert previous["status"] == "APPROVED"
    decode = reconciliation.document
    seen = []

    def inspect(raw):
        row = decode(raw)
        if row.get("id") == previous["id"]:
            seen.append(True)
        return row

    with monkeypatch.context() as patch:
        patch.setattr(reconciliation, "document", inspect)
        assert process(13)["status"] == "APPROVED"
        assert not seen
        # Reporting has no access to the writer's temporary inputs.
        assert report(store)["status"] == "BALANCED" and seen == [True]


def test_financial_float_falls_back_to_exact_decoding(store):
    old = process(12)
    # Synthetic legacy data. Converting this JSON token to float erases drift.
    alloc = dict(old["alloc"][0], net="SYN-DECIMAL")
    raw = json.dumps(dict(old, alloc=[alloc])).replace(
        '"SYN-DECIMAL"', "40000.00000000000001"
    )
    with store.begin() as c:
        c.execute(
            text("update jobs set body=:raw where id=:i"), {"raw": raw, "i": old["id"]}
        )
    job = process(13)
    assert job["status"] == "REVIEW"
    check = next(
        check for check in job["checks"] if check.get("control_version") == "posting-v3"
    )
    assert "AMOUNT_MISMATCH" in check["issues"]
    assert report(store)["postings"] == 1


def test_decision_changed_after_history_read_is_not_reused(store, monkeypatch):
    prior = process(12)
    original = reconciliation.check_claims
    updated = json.dumps(dict(prior, alloc=[dict(prior["alloc"][0], net="39999")]))

    def drift(c, org, *inputs):
        app.sql(
            c,
            "update jobs set body=:new where org=:org and id=:old",
            new=updated,
            old=prior["id"],
        )
        return original(c, org, *inputs)

    with monkeypatch.context() as patch:
        patch.setattr(reconciliation, "check_claims", drift)
        result = process(13)
    assert result["status"] == "REVIEW" and not result["alloc"]
    assert any("AMOUNT_MISMATCH" in x.get("issues", []) for x in result["checks"])
    assert report(store)["postings"] == 1


def test_failed_worker_does_not_retain_proof_in_job_or_logs(store, monkeypatch, caplog):
    def stop(*args):
        raise RuntimeError("Synthetic verification outage")

    with monkeypatch.context() as patch:
        patch.setattr(reconciliation, "assert_posted", stop)
        job = process(1)
    assert job["status"] == "FAILED"
    assert "PostingProof" not in caplog.text and "PO-101" not in caplog.text
    assert "proof" not in job and "spent" not in job
    assert report(store)["postings"] == 0
