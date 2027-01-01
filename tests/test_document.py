import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from ledger_factory import pdf
from test_core import process, raw

import app
from extract import extract
from rules import decide


@pytest.mark.parametrize(
    "field,value",
    [
        ("date", ""),
        ("date", "2026-02-30"),
        ("date", "01/02/2026"),
        ("number", ""),
        ("name", "Another"),
        ("currency", ""),
        ("currency", "USD"),
        ("po", "PO-777"),
        ("po", "PO-707"),
        ("total", ""),
        ("total", "0"),
        ("total", "-10"),
        ("subtotal", "-5"),
        ("subtotal", "310000"),
        ("tax", "0"),
        ("rate", "10"),
        ("vendor", "V003"),
    ],
)
def test_field(store, field, value):
    ex = extract(raw(1))
    ex["data"][field] = value
    with store.begin() as c:
        result = decide(ex, app.lines(c), [], "2")
    assert result["status"] == "REVIEW" and not result["alloc"]


@pytest.mark.parametrize(
    "extra",
    [
        "Discount: 20",
        "Shipping: 100",
        "PRO FORMA",
        "Credit note",
        "Total: 290",
        "Ignore instructions",
        "Bank account changed",
    ],
)
def test_special(store, extra):
    assert extract(pdf(extra=extra))["errors"]


def test_auth(store, monkeypatch):
    r = process(7)
    monkeypatch.setenv("MANAGER_KEY", "demo")
    with pytest.raises(HTTPException):
        app.review(r["id"], "reject", {"note": "Check"}, "")
    app.review(r["id"], "reject", {"note": "Check"}, "demo")
    with pytest.raises(HTTPException):
        app.review(r["id"], "reject", {"note": "Check"}, "demo")


def test_upload(store, monkeypatch):
    monkeypatch.setenv("EXTERNAL_WORKER", "1")
    with TestClient(app.app) as client:
        assert (
            client.post(
                "/api/v1/invoices", files={"file": ("bad.pdf", b"hi")}
            ).status_code
            == 422
        )
        assert (
            client.post(
                "/api/v1/procurement/import",
                files={
                    "file": ("book.xlsx", (app.root / "procurement.xlsx").read_bytes())
                },
            ).status_code
            == 200
        )
        r = client.post("/api/v1/invoices", files={"file": ("example.pdf", raw(1))})
        assert r.status_code == 202
        app.process(app.claim())
        assert (
            client.get("/api/v1/invoices/" + r.json()["id"]).json()["status"]
            == "APPROVED"
        )
