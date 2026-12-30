"""Stable, dependency-aware AP evidence through the real worker and reviewer path."""

from decimal import Decimal

import pytest
from ledger_factory import header, pdf, rows
from test_core import process, raw
from test_ledger import boxes, ledger, run
from test_reconciliation import change

import app
from rules import cash


def controls(job):
    output = job["validation"]
    assert [r["rule"] for r in output] == [f"R{n:02}" for n in range(1, 31)]
    rows = {r["rule"]: r for r in output}
    observations = []
    for r in output:
        assert r["policy_version"] == job["version"]
        assert r["evaluated_at"] and r["rule_version"] and r["source"] and r["reason"]
        assert r["units"] and r["expected"] is not None
        assert all(dep in rows and dep < r["rule"] for dep in r["depends_on"])
        if r["outcome"] == "SKIPPED":
            assert r["actual"] is None and r["skip_reason"]
            observations.extend(r["observations"])
            continue
        checks = [job["checks"][i] for i in r["observations"]]
        observations.extend(r["observations"])
        assert checks and all(c["rule"] == r["rule"] for c in checks)
        assert all(
            c["detail"]
            and c["source"]
            and c["units"]
            and "actual" in c
            and "expected" in c
            for c in checks
        )
        assert r["outcome"] == ("PASS" if all(c["ok"] for c in checks) else "FAIL")
    assert sorted(observations) == list(range(len(job["checks"])))
    if job["status"] == "APPROVED":
        assert all(r["outcome"] == "PASS" for key, r in rows.items() if key != "R26")
    return rows


def test_standard_decision(store):
    job = process(1)
    assert job["status"] == "APPROVED"
    rules = controls(job)
    assert all(x["outcome"] == "PASS" for x in job["validation"] if x["mandatory"])
    assert rules["R26"]["outcome"] == "SKIPPED" and "5" in rules["R26"]["skip_reason"]
    assert rules["R22"]["actual"] == "354000.00"
    assert rules["R22"]["units"] == "INR"
    assert rules["R24"]["outcome"] == "PASS"
    assert rules["R30"]["outcome"] == "PASS"
    assert any(
        f["field"] == "items.0.price" and f["page"] == 1 and f.get("box")
        for f in rules["R16"]["evidence"]
    )
    assert app.decision_trace(job["id"])["validation"] == job["validation"]


def test_dependency_and_replay(store):
    job = run(pdf(vendor_name="Unknown organisation"))
    before = ledger(store)
    rules = controls(job)
    assert rules["R05"]["outcome"] == "FAIL"
    assert rules["R10"]["outcome"] == "SKIPPED" and "R05" in rules["R10"]["skip_reason"]
    assert rules["R30"]["outcome"] == "SKIPPED" and not job["alloc"]
    assert (
        app.review(job["id"], "reject", {"note": "Cannot establish identity"})
        == "REJECTED"
    )
    trace = app.decision_trace(job["id"])
    assert trace["prior_reviews"][0]["validation"] == job["validation"]
    assert trace["validation"][-1]["outcome"] == "SKIPPED" and ledger(store) == before


def test_revision_duplicates(store):
    first = process(7)
    assert (
        app.review(first["id"], "reject", {"note": "Request a corrected version"})
        == "REJECTED"
    )
    revised = process(8)
    assert revised["status"] == "APPROVED"
    assert controls(revised)["R29"]["outcome"] == "PASS"
    before = ledger(store)
    repeat = run(raw(8))
    assert (
        repeat["status"] == "REJECTED" and controls(repeat)["R07"]["outcome"] == "FAIL"
    )
    assert controls(repeat)["R30"]["outcome"] == "SKIPPED" and ledger(store) == before


def test_cumulative_line_limit(store):
    before = ledger(store)
    job = run(
        pdf(
            items=["LAT5440 | Latitude 5440 Notebook | 4 | 50000 | 200000"] * 2,
            net=400000,
        )
    )
    assert job["status"] == "REVIEW" and before == ledger(store)
    results = controls(job)
    assert results["R24"]["outcome"] == "FAIL"
    assert results["R24"]["actual"] == "12" and results["R24"]["expected"] == "10"
    assert results["R30"]["outcome"] == "SKIPPED"


@pytest.mark.parametrize(
    ("extra", "rule"),
    [
        ("Bank account changed", "R28"),
        ("Discount: 100", "R20"),
        ("Shipping: 500", "R21"),
    ],
)
def test_non_waivable(store, extra, rule):
    before = ledger(store)
    job = run(pdf(extra=extra))
    assert controls(job)[rule]["outcome"] == "FAIL"
    assert app.review(job["id"], "approve", {"note": "Original reviewed"}) == "REVIEW"
    assert controls(app.detail(job["id"]))[rule]["outcome"] == "FAIL"
    assert ledger(store) == before


def test_partial_failure_does_not_hide_remaining_lines(store):
    job = run(
        pdf(
            items=[
                "LAT5440 | Latitude 5440 Notebook | 1 | 50000 | 50000",
                "OTHER | Unknown product | 1 | 10 | 10",
            ],
            net=50010,
        )
    )
    rules = controls(job)
    assert rules["R14"]["outcome"] == "FAIL"
    assert rules["R16"]["outcome"] == "SKIPPED"
    assert "R14" in rules["R16"]["skip_reason"]
    assert rules["R25"]["outcome"] == "FAIL"
    assert not job["alloc"]


def test_tax_and_gross_are_independent(store):
    before = ledger(store)
    job = run(pdf(total=354001))
    rules = controls(job)
    assert {key for key, rule in rules.items() if rule["outcome"] == "FAIL"} == {
        "R19",
        "R22",
    }
    assert (
        Decimal(rules["R22"]["actual"]) == 354001
        and Decimal(rules["R22"]["expected"]) == 354000
    )
    assert rules["R30"]["outcome"] == "SKIPPED"
    assert not job["alloc"] and ledger(store) == before


def test_missing_mandatory_control_cannot_authorise(store, monkeypatch):
    real = app.decide

    def missing(*args, **kwargs):
        decision = real(*args, **kwargs)
        assert decision["status"] == "APPROVED"
        decision["checks"] = [c for c in decision["checks"] if c.get("rule") != "R22"]
        return decision

    before = ledger(store)
    monkeypatch.setattr(app, "decide", missing)
    job = process(1)
    rules = controls(job)
    assert job["status"] == "REVIEW" and "R22" in job["reason"]
    assert rules["R22"]["outcome"] == rules["R30"]["outcome"] == "SKIPPED"
    assert not job["alloc"] and ledger(store) == before


def test_reconciliation_failure_is_not_a_skip(store):
    with store.begin() as c:
        change(c, "PO-101", qty_left="7", net_left="350000")
    before = ledger(store)
    job = process(1)
    result = controls(job)["R30"]
    assert result["outcome"] == "FAIL" and result["skip_reason"] is None
    fact = job["checks"][result["observations"][0]]
    assert (
        "QUANTITY_DRIFT" in fact["issues"]
        and fact["control_version"] == result["rule_version"]
    )
    assert not job["alloc"] and ledger(store) == before


@pytest.mark.parametrize(
    ("currency", "amount", "expected"),
    [("INR", "1.005", "1.01"), ("JPY", "2.5", "3"), ("KWD", "0.0005", "0.001")],
)
def test_currency_precision(currency, amount, expected):
    assert cash(Decimal(amount), currency) == Decimal(expected)


def test_prior_policy_is_not_rebuilt(store):
    first = process(7)
    updated = app.rules({"tolerance": "6"})
    assert updated["version"] > first["version"]
    assert (
        app.review(
            first["id"], "approve", {"note": "Compared against the updated order"}
        )
        == "APPROVED"
    )
    saved = app.detail(first["id"])
    assert controls(saved)["R16"]["policy_version"] == updated["version"]
    assert (
        app.decision_trace(first["id"])["prior_reviews"][0]["validation"]
        == first["validation"]
    )
    assert controls(first)["R16"]["outcome"] == "FAIL"


def test_unlinked_replacement_never_allocates(store):
    before = ledger(store)
    job = run(pdf(revision="NO-ORIGINAL"))
    rows = controls(job)
    assert job["status"] == "REVIEW" and rows["R29"]["outcome"] == "FAIL"
    assert (
        rows["R08"]["outcome"] == "PASS"
        and not job["alloc"]
        and ledger(store) == before
    )


@pytest.mark.parametrize(
    ("number", "rule"), [(2, "R10"), (5, "R14"), (7, "R16"), (10, "R03")]
)
def test_held_demo_cases(store, number, rule):
    before = ledger(store)
    job = process(number)
    rows = controls(job)
    assert rows[rule]["outcome"] == "FAIL"
    assert job["status"] == "REVIEW" and ledger(store) == before and not job["alloc"]
    assert rows["R30"]["outcome"] == "SKIPPED"


def test_unusual_amount_screen_and_recheck(store):
    book = [row.copy() for row in rows]
    for row in book:
        if row[header.index("po")] == "PO-606":
            row[header.index("price")] = 1000
    with store.begin() as c:
        app.register(c, book)
    for k in range(5):
        assert run(boxes(f"NORMAL-{k}", 1))["status"] == "APPROVED"
    held = run(boxes("CHECK", 95))
    history = controls(held)["R26"]
    assert history["outcome"] == "FAIL" and history["expected"]["samples"] == 5
    assert held["status"] == "REVIEW" and not held["alloc"]
    assert (
        app.review(
            held["id"],
            "approve",
            {"note": "Verified against original and prior invoices"},
        )
        == "APPROVED"
    )
    after = app.detail(held["id"])
    assert controls(after)["R26"]["outcome"] == "PASS"
    assert after["reviews"][0]["validation"] == held["validation"]
    assert ledger(store)["PO-606", "BOX"] == (0, 0)


def test_amount_limit_requires_authority(store):
    book = [row.copy() for row in rows]
    for row in book:
        if row[header.index("po")] == "PO-101":
            row[header.index("quantity")] = 50
    with store.begin() as c:
        app.register(c, book)
    before = ledger(store)
    job = run(
        pdf(
            items=["LAT5440 | Latitude 5440 Notebook | 20 | 50000 | 1000000"],
            net=1000000,
        )
    )
    assert controls(job)["R27"]["outcome"] == "FAIL"
    assert job["status"] == "REVIEW" and ledger(store) == before
    assert (
        app.review(
            job["id"], "approve", {"note": "Demo manager checked the purchase order"}
        )
        == "APPROVED"
    )
    after = app.detail(job["id"])
    assert controls(after)["R27"]["outcome"] == "PASS"
    assert controls(after)["R30"]["outcome"] == "PASS"


@pytest.mark.parametrize(
    ("extra", "rule"),
    [
        ("Discount 50", "R20"),
        ("Discount amount INR 100", "R20"),
        ("Shipping charges USD 100", "R21"),
        ("Freight charge = 50", "R21"),
        ("New bank details", "R28"),
    ],
)
def test_additional_source_phrases(store, extra, rule):
    job = run(pdf(extra=extra))
    entry = controls(job)[rule]
    assert job["status"] == "REVIEW" and entry["outcome"] == "FAIL"
    assert entry["scanned_pages"] == [1]
    assert not job["alloc"]


def test_missing_posting_observation_aborts_transaction(store, monkeypatch):
    before = ledger(store)
    real = app.stamp_checks

    def remove_proof(record, evaluated_at):
        assert record["status"] == "APPROVED"
        record["checks"] = [
            c for c in record["checks"] if c["label"] != "Transactional recheck"
        ]
        real(record, evaluated_at)

    monkeypatch.setattr(app, "stamp_checks", remove_proof)
    job = process(1)
    assert job["status"] == "FAILED" and not job.get("validation")
    assert ledger(store) == before
    with store.connect() as c:
        for table in ("posting_receipts", "item_allocations", "outbox"):
            assert not app.sql(c, f"select 1 from {table}").first()


def test_no_fx_approval_from_a_local_threshold(store):
    book = [r.copy() for r in rows]
    for row in book:
        if row[header.index("po")] == "PO-101":
            row[header.index("currency")] = "USD"
    with store.begin() as c:
        app.register(c, book)
    before = ledger(store)
    job = app.submit(raw(1), "other_currency.pdf")
    claim = app.claim()
    state = dict(id=job, attempt=claim.attempt)
    state.update(app.parse(state))
    state["ex"]["data"]["currency"] = "USD"
    state.update(app.match(state))
    with store.begin() as c:
        app.lock(c)
        r = app.owned(c, state)
        app.final(c, r, state["ex"])
    result = app.detail(job)
    rules = controls(result)
    assert rules["R13"]["outcome"] == "PASS" and rules["R27"]["outcome"] == "FAIL"
    assert result["status"] == "REVIEW" and ledger(store) == before


def test_charge_detail_and_protected_original(store):
    job = run(pdf(extra="Handling fee: 200"))
    charge = controls(job)["R21"]
    assert charge["actual"] == 1 and charge["expected"] == 0
    assert job["status"] == "REVIEW" and not job["alloc"]
    assert charge["scanned_pages"] == [1]
    assert job["checks"][charge["observations"][0]]["blocking"]
    assert not charge["evidence"]


def test_failed_invoice_number_still_checks_exact_pdf(store):
    job = run(pdf(no=""))
    rules = controls(job)
    assert rules["R02"]["outcome"] == "FAIL" and rules["R07"]["outcome"] == "PASS"
    assert rules["R08"]["outcome"] == "SKIPPED" and "R02" in rules["R08"]["skip_reason"]
    assert rules["R29"]["outcome"] == "SKIPPED" and not job["alloc"]


def test_policy_and_posting_evidence_are_consistent(store):
    from test_procurement import split

    job = run(split(reverse=True))
    rows = controls(job)
    assert job["status"] == "APPROVED"
    assert rows["R23"]["outcome"] == "PASS"
    assert len(rows["R23"]["observations"]) == 4
    assert len(rows["R30"]["observations"]) == 3
    for line in ("items.0.po", "items.1.po"):
        assert any(
            v["field"] == line and v["page"] == 1 for v in rows["R10"]["evidence"]
        )
    receipt = job["checks"][rows["R30"]["observations"][-1]]
    assert receipt["actual"] == receipt["expected"] == 2


def test_lookup_veto_cannot_be_presented_as_posted(store, monkeypatch):
    real = app.order_lookup.compare

    def veto(*args):
        check = real(*args)
        return dict(check, status="DRIFT", issues=["BALANCE_DRIFT"])

    monkeypatch.setattr(app.order_lookup, "compare", veto)
    before = ledger(store)
    job = process(1)
    rules = controls(job)
    assert rules["R10"]["outcome"] == "FAIL"
    assert rules["R30"]["outcome"] == "SKIPPED" and "R10" in rules["R30"]["skip_reason"]
    assert ledger(store) == before and not job["alloc"]
