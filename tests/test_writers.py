"""Contend at the real posting boundary after a non-empty history, without sleeps."""

from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
from threading import Barrier

import pytest
from ledger_factory import pdf
from test_core import raw
from test_ledger import ledger, run, shadow
from test_procurement import split

import app
from reconciliation import reconcile


@pytest.mark.parametrize("prior", [20, 80])
@pytest.mark.parametrize("scenario", ["same", "different", "reverse"])
def test_competing_writers(store, prior, scenario):
    for k in range(prior):
        old = run(
            pdf(
                v="V006",
                no=f"PRIOR-{k:03d}",
                po="PO-606",
                items=["BOX | Shipping box | 1 | 100 | 100"],
                net=100,
                day=(date(2026, 8, 1) + timedelta(days=k)).isoformat(),
            )
        )
        assert old["status"] == "APPROVED", old["reason"]
    if scenario == "same":
        docs = [raw(15), raw(16)]
    elif scenario == "different":
        docs = [raw(1), raw(12)]
    else:
        docs = [split(no=f"RACE-X{k}", qty=6, reverse=bool(k)) for k in range(2)]

    ids = {app.submit(d, "synthetic.pdf") for d in docs}
    claims = [app.claim(), app.claim()]
    assert {claim.id for claim in claims} == ids
    gate = Barrier(2, timeout=20)

    def worker(claim):
        state = dict(
            id=claim.id, attempt=claim.attempt, started=datetime.now(timezone.utc)
        )
        state.update(app.parse(state))
        state.update(app.match(state))
        gate.wait()
        app.finish(state)

    with ThreadPoolExecutor(2) as pool:
        list(pool.map(worker, claims))
    jobs = [app.detail(i) for i in ids]
    assert sorted(r["status"] for r in jobs) == (
        ["APPROVED", "APPROVED"] if scenario == "different" else ["APPROVED", "REVIEW"]
    )
    count = prior + (1 if scenario == "same" else 2)
    assert sum(len(r["alloc"]) for r in jobs) == count - prior
    assert all(not r["alloc"] for r in jobs if r["status"] == "REVIEW")
    balances = ledger(store)
    assert balances == shadow(store)
    if scenario == "same":
        assert balances["PO-404", "INK"] == (4, 10000)
    elif scenario == "reverse":
        assert balances["PO-101", "LAT5440"] == (5, 250000)
        assert balances["PO-102", "LAT5430"] == (4, 200000)
    else:
        assert balances["PO-101", "LAT5440"] == (0, 0)
    assert balances["PO-606", "BOX"] == (100 - prior, (100 - prior) * 100)
    report = reconcile(store, app.org())
    assert report["status"] == "BALANCED" and report["postings"] == count
    with store.connect() as c:
        assert (
            app.sql(
                c, "select count(*) from posting_receipts where org=:org"
            ).scalar_one()
            == count
        )
