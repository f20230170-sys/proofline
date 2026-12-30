"""Exercise AP controls through independent synthetic PDFs and the real worker."""

from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal

import pytest
from ledger_factory import header, pdf, rows

import app
from reconciliation import reconcile


def boxes(number, quantity):
    # 100 boxes at INR 1000: a synthetic PO with integral quantities.
    return pdf(
        v="V006",
        no=number,
        po="PO-606",
        items=[f"BOX | Shipping box | {quantity} | 1000 | {quantity * 1000}"],
        net=quantity * 1000,
    )


def run(raw):
    job = app.submit(raw, "upload.pdf")
    claim = app.claim()
    assert claim.id == job
    app.process(claim)
    return app.detail(job)


def ledger(store):
    with store.begin() as c:
        return {
            (r["po"], r["sku"]): (Decimal(r["qty_left"]), Decimal(r["net_left"]))
            for r in app.lines(c)
        }


def shadow(store):
    with store.connect() as c:
        return {
            (po, sku): (Decimal(q), Decimal(n))
            for po, sku, q, n in app.sql(
                c, "select po,sku,qty_left,net_left from po_lines where org=:org"
            )
        }


def test_no_cross_subsidy(store):
    # Vary prior spend independently of quantity. Another SKU cannot fund the first.
    book = [row.copy() for row in rows]
    book[0][header.index("prior_net")] = 205000
    extra = book[0].copy()
    extra[header.index("sku")] = "SPARE"
    extra[header.index("description")] = "Spare unit"
    extra[header.index("quantity")] = 1
    extra[header.index("price")] = 5000
    extra[header.index("prior_qty")] = 0
    extra[header.index("prior_net")] = 0
    with store.begin() as c:
        app.register(c, [*book, extra])
    before = ledger(store)
    job = run(pdf())
    assert job["status"] == "REVIEW"
    assert not job["alloc"] and shadow(store) == ledger(store) == before
    assert "295000" in job["reason"]
    assert app.review(job["id"], "approve", {"note": "Evidence rechecked"}) == "REVIEW"
    assert shadow(store) == ledger(store) == before


def test_exact_partial_sequence(store):
    # Demo 3: 40,000 + 45,000 leaves 15,000; a further 20,000 is not authorised.
    book = [row.copy() for row in rows]
    key = ("PO-606", "BOX")
    for row in book:
        if row[header.index("po")] == key[0]:
            row[header.index("price")] = 1000
    with store.begin() as c:
        app.register(c, book)
    for i, (qty, remaining) in enumerate([(40, 60), (45, 15), (20, 15)]):
        job = run(boxes(f"EX-{i}", qty))
        assert job["status"] == ("REVIEW" if i == 2 else "APPROVED")
        assert shadow(store) == ledger(store)
        assert ledger(store)[key] == (remaining, remaining * 1000)
        audit = reconcile(store, app.org())
        assert audit["status"] == "BALANCED" and audit["postings"] == min(i + 1, 2)
        (box,) = [line for line in audit["lines"] if (line["po"], line["sku"]) == key]
        assert Decimal(box["expected"]["net"]) == remaining * 1000
        assert Decimal(box["expected"]["qty"]) == remaining
    assert not job["alloc"]
    assert "15000" in job["reason"]


def test_race_consumes_once(store):
    ids = [
        app.submit(next(app.root.glob(f"{n}-*.pdf")).read_bytes(), "claim.pdf")
        for n in (15, 16)
    ]
    claims = [app.claim(), app.claim()]
    assert {claim.id for claim in claims} == set(ids)
    with ThreadPoolExecutor(2) as pool:
        list(pool.map(app.process, claims))
    decisions = [app.detail(i) for i in ids]
    assert sorted(r["status"] for r in decisions) == ["APPROVED", "REVIEW"]
    assert all(
        r["lookup"]["status"] == "MATCH" and r["lookup"]["sql_rows"] == 1
        for r in decisions
    )
    assert sum(len(r["alloc"]) for r in decisions) == 1
    assert shadow(store) == ledger(store)
    assert ledger(store)["PO-404", "INK"] == (4, 10000)
    held = next(r for r in decisions if r["status"] == "REVIEW")
    assert app.review(held["id"], "approve", {"note": "Recheck balance"}) == "REVIEW"
    assert shadow(store) == ledger(store)
    assert ledger(store)["PO-404", "INK"] == (4, 10000)
    audit = reconcile(store, app.org())
    assert audit["postings"] == 1 and audit["exceptions"] == 0


@pytest.mark.parametrize(
    "extra", ["Shipping: 99", "Discount: 200", "Credit note", "Bank account changed"]
)
def test_hold_preserves_balance(store, extra):
    before = ledger(store)
    job = run(pdf(extra=extra))
    assert job["status"] == "REVIEW" and not job["alloc"]
    assert shadow(store) == ledger(store) == before
