"""Opt-in synthetic writer timing. Use only the disposable pytest store."""

from statistics import median
from time import perf_counter_ns

import pytest
from ledger_factory import header, rows
from test_core import raw

import app


@pytest.mark.parametrize("size", [10, 500])
def test_writer_window(store, size):
    orders = [rows[0]]
    for pos in range(1, size):
        row = rows[1].copy()
        row[header.index("po")] = f"SYN-ORDER-{pos}"
        orders.append(row)
    with store.begin() as c:
        app.lock(c)
        app.register(c, orders)
    job = app.submit(raw(1), "sample.pdf")
    claim = app.claim()
    assert claim.id == job
    state = {"id": job, "attempt": claim.attempt}
    state.update(app.parse(state))
    state.update(app.match(state))
    samples = []
    for repeat in range(17):
        with store.connect() as c, c.begin() as txn:
            app.lock(c)
            start = perf_counter_ns()
            record = app.owned(c, state)
            app.final(c, record, state["ex"])
            elapsed = (perf_counter_ns() - start) / 1_000_000
            proof = record["lookup"]
            assert record["status"] == "APPROVED" and proof["status"] == "MATCH"
            assert proof["register_rows"] == size and proof["sql_rows"] == 1
            if repeat >= 2:
                samples.append(
                    (
                        proof["lock_to_selection_us"] / 1000,
                        proof["sql_us"] / 1000,
                        elapsed,
                    )
                )
            # Restore the same opening ledger with no history for the next sample.
            txn.rollback()
    print(
        "PO costs ms",
        store.dialect.name,
        size,
        [round(median(col), 3) for col in zip(*samples, strict=True)],
    )
