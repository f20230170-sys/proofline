"""Opt-in wall times on an isolated synthetic test ledger, not a CI latency gate."""

from datetime import date, timedelta
from functools import wraps
from inspect import isgenerator
from statistics import median
from time import perf_counter_ns

import pytest
from ledger_factory import header, pdf, rows
from test_core import raw
from test_ledger import run

import app
import reconciliation


@pytest.mark.parametrize(("lines", "prior"), [(10, 0), (500, 0), (10, 20), (10, 80)])
def test_posting_passes(store, monkeypatch, lines, prior):
    orders = [r.copy() for r in rows]
    for pos in range(len(orders), lines):
        row = rows[1].copy()
        row[header.index("po")] = f"SYN-ORDER-{pos}"
        orders.append(row)
    with store.begin() as c:
        app.lock(c)
        app.register(c, orders)
    for k in range(prior):
        previous = run(
            pdf(
                v="V006",
                no=f"PRIOR-{k:03d}",
                po="PO-606",
                items=["BOX | Shipping box | 1 | 100 | 100"],
                net=100,
                day=(date(2026, 8, 1) + timedelta(days=k)).isoformat(),
            )
        )
        assert previous["status"] == "APPROVED", (k, previous["reason"])
    job = app.submit(raw(1), "sample.pdf")
    claim = app.claim()
    assert claim.id == job
    state = {"id": job, "attempt": claim.attempt}
    state.update(app.parse(state))
    state.update(app.match(state))
    times = {}

    def instrument(name):
        fn = getattr(reconciliation, name)

        @wraps(fn)
        def measured(*args, **kwargs):
            start = perf_counter_ns()
            result = fn(*args, **kwargs)
            if isgenerator(result):
                result = list(result)
            times[name] = (perf_counter_ns() - start) / 1e6
            return result

        monkeypatch.setattr(reconciliation, name, measured)

    instrument("check_claims")
    instrument("assert_posted")
    samples = []
    for i in range(11):
        with store.connect() as c, c.begin() as tx:
            app.lock(c)
            times.clear()
            start = perf_counter_ns()
            r = app.owned(c, state)
            app.final(c, r, state["ex"])
            elapsed = (perf_counter_ns() - start) / 1e6
            assert r["status"] == "APPROVED" and r["lookup"]["register_rows"] == lines
            if i >= 2:
                samples.append((times["check_claims"], times["assert_posted"], elapsed))
            tx.rollback()
    assert reconciliation.reconcile(store, app.org())["postings"] == prior
    print(
        "Posting ms",
        store.dialect.name,
        lines,
        prior,
        [round(median(group), 3) for group in zip(*samples, strict=True)],
    )
