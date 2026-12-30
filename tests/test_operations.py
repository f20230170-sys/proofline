"""Synthetic AP operations. No provider, current-day assumption or accounting service."""

from copy import deepcopy
from datetime import datetime, timedelta, timezone

import pytest
from ledger_factory import pdf
from test_core import raw
from test_ledger import ledger, run

import app
import operations as ops

NOW = datetime(2026, 12, 22, 18, 29, 59, tzinfo=timezone.utc)
DAY = 86400


def job(key="x", *, age=1, vendor="V006", status="REVIEW", **changes):
    data = dict(
        number=key,
        date="2026-12-12",
        terms="2/10 Net 30",
        total="354000.00",
        currency="INR",
    )
    data.update(changes)
    return dict(
        id=key,
        created=NOW.timestamp() - age,
        priority=10,
        status=status,
        vendor_key=vendor,
        ex={
            "data": data,
            "sources": {k: dict(value=v, raw=v, method="PDF") for k, v in data.items()},
        },
        checks=[
            dict(rule=k, ok=True) for k in ["R01", "R05", "R06", "R08", "R13", "R19"]
        ],
    )


def approved(key, days, **kwargs):
    return job(key, age=days * DAY, status="APPROVED", **kwargs)


def test_vendor_frequency():
    # Oldest baseline edge included, exactly 7 days ago belongs to recent.
    normal = [approved(f"BASE-{k}", 7 + 7 * k) for k in range(1, 9)]
    burst = [approved("a", 7), approved("b", 1)]
    target = job("current", age=0)
    evidence = ops.frequency(target, normal + burst)
    assert evidence["flagged"] and evidence["recent"] == 3
    assert evidence["baseline"] == 8 and evidence["threshold"] == 3
    assert not ops.frequency(target, normal[:-1] + burst)["flagged"]
    assert not ops.frequency(target, normal + [approved("a", 7.0001), burst[1]])[
        "flagged"
    ]
    assert not ops.frequency(target, normal[1:] + burst + [approved("outside", 64)])[
        "flagged"
    ]
    assert not ops.frequency(
        target,
        normal
        + [
            approved("a", 1),
            approved("a", 2),
            approved("current", 1),
            approved("south", 1, vendor="V002"),
            approved("future", -1),
            job("pending"),
            job("denied", status="REJECTED"),
        ],
    )["flagged"]
    # High-throughput supplier: three is not a spike at two per week.
    more = [approved(f"extra-{k}", 8 + k * 7) for k in range(8)]
    assert not ops.frequency(target, normal + more + burst)["flagged"]
    assert not ops.frequency(target, [])["flagged"]
    assert ops.frequency(job(vendor=""), normal + burst) is None


def test_review_deadline():
    overdue = job("overdue", age=48 * 3600, terms="")
    soon = job("soon", age=24 * 3600, date="")
    later = job("later", age=0, terms="Net 30")
    high = job("z", age=0)
    high["priority"] = 90
    tied = job("a", age=0)
    rows = [later, high, tied, overdue, soon, job("closed", status="APPROVED")]
    before = deepcopy(rows)
    view = ops.queue(rows, NOW)
    assert view["order"] == ["overdue", "z", "a", "soon", "later"]
    assert view["overdue"] == 1 and view["soon"] == 3
    assert rows == before
    assert ops.queue(rows[::-1], NOW) == view
    assert ops.project(soon, NOW)["review_clock"]["basis"] == "receipt"
    assert ops.project(high, NOW)["review_clock"]["basis"] == "discount"
    assert (
        ops.project(high, NOW + timedelta(seconds=1))["review_clock"]["basis"]
        == "receipt"
    )
    due = job(terms="Net 10")
    assert ops.project(due, NOW)["review_clock"]["basis"] == "net"
    assert (
        ops.project(due, NOW + timedelta(seconds=1))["review_clock"]["state"]
        == "overdue"
    )
    assert ops.project(later, NOW)["review_clock"]["state"] == "scheduled"


def test_active_terms():
    rows = [
        job(),
        job("other", total="1.25", currency="USD", terms="2%/10, NET 30"),
        job("second", total="1.25", currency="USD"),
        job("j", total="25", currency="JPY"),
    ]
    before = deepcopy(rows)
    terms = ops.project(rows[0], NOW)["terms"]
    assert (terms["due"], terms["deadline"], terms["state"]) == (
        "2027-01-11",
        "2026-12-22",
        "active",
    )
    assert terms["potential"] == "7080.00" and terms["basis"] == "354000.00"
    assert ops.queue(rows, NOW)["active_by_currency"] == {
        "INR": "7080.00",
        "USD": "0.06",
        "JPY": "1",
    }
    assert rows == before
    assert (
        ops.project(job(terms=" 1.5/10 net 45 ", total="1.00"), NOW)["terms"][
            "potential"
        ]
        == "0.02"
    )
    assert ops.project(job(terms="Net 30"), NOW)["terms"]["due"] == "2027-01-11"
    assert (
        ops.project(rows[0], NOW.astimezone(timezone(timedelta(hours=-7))))["terms"]
        == terms
    )


def test_discount_expiry():
    bill = job()
    after = NOW + timedelta(seconds=1)
    terms = ops.project(bill, after)["terms"]
    assert terms["state"] == "expired" and "potential" not in terms
    assert ops.queue([bill], after)["active_by_currency"] == {}
    for field, value in [
        ("terms", "0/10 Net 30"),
        ("terms", "2/31 Net 30"),
        ("terms", "2/10 Net 30 or 5/7"),
        ("terms", "2/0 Net 30"),
        ("terms", "100/2 Net 3"),
        ("terms", "2/10 Net 999999"),
        ("terms", ""),
        ("date", "9999-12-31"),
        ("date", "2026-02-29"),
        ("date", "2026-12-23"),
        ("total", "NaN"),
        ("total", "-300"),
        ("currency", "XXX"),
    ]:
        row = job(**{field: value})
        assert "potential" not in ops.project(row, NOW)["terms"]
        assert not ops.queue([row], NOW)["active_by_currency"]
    for status in ("REJECTED", "APPROVED", "FAILED", "RUNNING"):
        row = job(status=status)
        assert not ops.queue([row], NOW)["active_by_currency"]
        assert ops.project(row, NOW)["review_clock"] is None
    with pytest.raises(ValueError):
        ops.project(bill, NOW.replace(tzinfo=None))


def test_live_projection_never_posts(store, monkeypatch):
    clock = [NOW]
    monkeypatch.setattr(ops, "now", lambda: clock[0])
    before = ledger(store)
    row = run(raw(7))
    assert row["status"] == "REVIEW"
    assert app.overview()["operations"]["active_by_currency"] == {
        "INR": row["terms"]["potential"]
    }
    clock[0] += timedelta(seconds=1)
    detail = app.detail(row["id"])
    assert detail["terms"]["state"] == "expired"
    assert app.overview()["operations"]["active_by_currency"] == {}
    for field in ["alloc", "checks", "status", "events", "priority", "reason"]:
        assert detail[field] == row[field]
    assert ledger(store) == before
    assert app.review(row["id"], "reject", {"note": "Synthetic dispute"}) == "REJECTED"
    assert not app.overview()["operations"]["order"]
    assert ledger(store) == before


def test_no_model_or_edit_can_invent_savings():
    for field, value in [
        ("terms", "5/10 Net 30"),
        ("total", "500000"),
        ("currency", "USD"),
        ("date", "2026-12-21"),
    ]:
        edited = job()
        edited["ex"]["data"][field] = value
        assert not ops.queue([edited], NOW)["active_by_currency"]
    changed = job()
    changed["ex"]["sources"]["terms"]["method"] = "OCR"
    assert not ops.queue([changed], NOW)["active_by_currency"]
    for rule in ["R01", "R05", "R06", "R08", "R13", "R19"]:
        unverified = job()
        next(c for c in unverified["checks"] if c["rule"] == rule)["ok"] = False
        assert not ops.queue([unverified], NOW)["active_by_currency"]


def test_invalid_source_terms_hold(store, monkeypatch):
    monkeypatch.setattr(ops, "now", lambda: NOW)
    row = run(pdf(extra="Terms: 5/5 Net 10"))
    assert row["status"] == "REVIEW"
    assert not app.overview()["operations"]["active_by_currency"]
    assert row["terms"]["state"] == "verify"
    assert not row["alloc"]


def test_queue_changes_at_read_time(store, monkeypatch):
    clock = [NOW]
    monkeypatch.setattr(ops, "now", lambda: clock[0])
    before = ledger(store)
    bill = run(
        pdf(
            no="ACTIVE",
            items=["LAT5440 | Latitude 5440 Notebook | 1 | 52000 | 52000"],
            net=52000,
            terms="1.5%/10, Net 30",
        )
    )
    # Force a price hold outside tolerance, independent of the alert calculation.
    assert bill["status"] == "REVIEW"
    assert bill["terms"]["state"] == "active"
    assert bill["terms"]["rate"] == "1.5"
    other = run(pdf(no="NOTERMS", day="", terms=""))
    summary = app.overview()
    assert summary["operations"]["order"][0] == bill["id"]
    assert summary["operations"]["active_by_currency"] == {
        "INR": bill["terms"]["potential"]
    }
    assert len(summary["operations"]["order"]) == 2
    assert other["terms"]["state"] == "missing"
    assert (
        app.review(bill["id"], "reject", {"note": "Unsupported unit cost"})
        == "REJECTED"
    )
    assert not app.overview()["operations"]["active_by_currency"]
    assert app.overview()["operations"]["order"] == [other["id"]]
    assert ledger(store) == before


def test_queue_boundaries_and_legacy_terms():
    row = job(age=24 * 3600 - 1, terms="Net 30")
    later = NOW + timedelta(seconds=1)
    assert ops.project(row, NOW)["review_clock"]["state"] == "scheduled"
    assert ops.project(row, later)["review_clock"]["state"] == "soon"
    old = job(date="", terms="")
    old["terms"] = {"potential": "99999.00", "due": "0001-01-01"}
    assert ops.project(old, NOW)["terms"] == {"state": "missing"}
    assert ops.project(old, NOW)["review_clock"]["basis"] == "receipt"
    leap = job(date="2024-02-20", terms="1/9 Net 30")
    assert (
        ops.project(leap, datetime(2024, 2, 29, 18, 29, tzinfo=timezone.utc))["terms"][
            "deadline"
        ]
        == "2024-02-29"
    )
    assert (
        ops.project(leap, datetime(2024, 2, 29, 18, 30, tzinfo=timezone.utc))["terms"][
            "state"
        ]
        == "expired"
    )
