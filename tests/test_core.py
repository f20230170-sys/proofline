import csv
from concurrent.futures import ThreadPoolExecutor

import pytest
from hypothesis import given
from hypothesis import strategies as st
from ledger_factory import cases, pdf

import app as a
from extract import extract
from generate import root
from rules import decide


def raw(n):
    return pdf(**next(v for k, v in cases.items() if k.startswith(f"{n:02}-")))


def process(n):
    i = a.submit(raw(n), str(n))
    a.process(a.claim())
    return a.detail(i)


def run(n):
    return process(n)["status"]


def test_happy(store):
    r = process(1)
    assert r["status"] == "APPROVED"
    assert r["ex"]["evidence"]["total"][0] == 1
    assert run(6) == "REJECTED"
    assert run(1) == "REJECTED"
    assert run(11) == "REVIEW"
    with store.begin() as c:
        assert float(a.lines(c)[0]["qty_left"]) == 0


def test_match(store):
    assert run(2) == "REVIEW"
    assert process(3)["po"] == "PO-102"
    assert run(5) == "REVIEW"
    assert run(4) == "APPROVED"


def test_revision(store):
    r = process(7)
    assert r["status"] == "REVIEW"
    assert (
        a.review(r["id"], "reject", {"note": "Vendor issuing replacement"})
        == "REJECTED"
    )
    assert run(8) == "APPROVED"


def test_pending(store):
    assert run(7) == run(8) == "REVIEW"


def test_tax(store):
    i = a.submit(pdf(total=353999), "tax")
    a.process(a.claim())
    assert a.detail(i)["status"] == "REVIEW"


def test_scan(store):
    r = process(9)
    assert r["ex"]["pages"][0]["method"] == "OCR"
    vendor = r["ex"]["sources"]["vendor"]
    assert vendor["value"] == "V006" and vendor["confidence"] >= 50, vendor
    assert not vendor["soft"] and not r["ex"]["calls"]
    assert r["status"] == "APPROVED", r["reason"]
    assert len(r["alloc"]) == 1


def test_partial(store):
    assert [run(n) for n in [12, 13, 14]] == ["APPROVED", "APPROVED", "REVIEW"]


def test_parallel(store):
    ids = [a.submit(raw(k), str(k)) for k in [15, 16]]
    claims = [a.claim(), a.claim()]
    with ThreadPoolExecutor(2) as pool:
        list(pool.map(a.process, claims))
    assert sorted(a.detail(i)["status"] for i in ids) == ["APPROVED", "REVIEW"]


def test_idempotency(store):
    i = a.submit(raw(1), "abc", "abc")
    assert i == a.submit(raw(1), "other", "abc")
    with pytest.raises(a.HTTPException):
        a.submit(raw(2), "abc", "abc")


def test_simulate(store):
    r = process(7)
    assert a.simulate("5")[0]["after"] == "APPROVED"
    assert a.detail(r["id"])["status"] == "REVIEW"


def test_incomplete(store):
    assert run(10) == "REVIEW"


def test_register(store):
    with store.begin() as c:
        data = list(csv.reader((root / "procurement.csv").read_text().splitlines()))[1:]
        with pytest.raises(ValueError):
            a.register(c, data * 2)


@pytest.mark.parametrize("price", [1000, 1019.9, 1020, 1020.1, 979, 980])
def test_boundary(store, price):
    ex = extract(raw(7))
    inv = ex["data"]
    inv["items"][0].update(price=str(price), net=str(price * 5))
    inv.update(subtotal=str(price * 5), tax="0", rate="0", total=str(price * 5))
    with store.begin() as c:
        r = decide(ex, a.lines(c), [], "2")
    assert (r["status"] == "APPROVED") == (980 <= price <= 1020)


@given(st.integers(1, 1000), st.integers(1, 1000))
def test_never_exceed(q, price):
    ex = {
        "data": a.Invoice(
            name="A",
            number="123",
            date="2026-06-20",
            po="1",
            currency="INR",
            subtotal=str(q * price),
            tax="0",
            rate="0",
            total=str(q * price),
            items=[
                dict(
                    sku="A",
                    description="lamp",
                    qty=str(q),
                    price=str(price),
                    net=str(q * price),
                )
            ],
        ).model_dump(),
        "errors": [],
        "method": "test",
    }
    row = dict(
        vendor="A",
        vendor_id="A",
        status="Approved",
        po="1",
        po_status="Open",
        currency="INR",
        description="lamp",
        sku="A",
        qty_left="30",
        price=str(price),
        net_left="1000",
    )
    r = decide(ex, [row], [], "2")
    assert (r["status"] == "APPROVED") == (q <= 30 and q * price <= 1000)
