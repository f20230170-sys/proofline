"""Independent intake and review cases. No network, accounts or production data."""

from copy import deepcopy

import pymupdf as fitz
import pytest
from fastapi import HTTPException
from test_core import process, raw

import app
import extract
from rules import decide


def send(data):
    job = app.submit(data, "synthetic.pdf")
    app.process(app.claim())
    return app.detail(job)


def join(*documents):
    with fitz.open() as target:
        for body in documents:
            with fitz.open(stream=body, filetype="pdf") as doc:
                target.insert_pdf(doc)
        return target.tobytes()


@pytest.mark.parametrize("second,method", [(9, "OCR"), (1, "PDF"), (4, "PDF")])
def test_multiple_pages(store, second, method):
    r = send(join(raw(1), raw(second)))
    assert r["status"] == "REVIEW" and not r["alloc"]
    assert [p["method"] for p in r["ex"]["pages"]] == ["PDF", method]
    assert r["ex"]["data"]["total"] == "354000.00"
    assert any("pages" in message for message in r["ex"]["errors"])
    with store.begin() as c:
        assert int(app.lines(c)[0]["qty_left"]) == 6


def test_damaged_file(store):
    r = send(b"%PDF-1.7\ntruncated")
    assert r["status"] == "FAILED" and not r["retryable"]
    assert "readable" in r["reason"]
    with store.begin() as c:
        assert app.sql(c, "select count(*) from outbox").scalar() == 0
        assert int(app.lines(c)[0]["qty_left"]) == 6


def test_protected_file(store):
    with fitz.open(stream=raw(1), filetype="pdf") as doc:
        protected = doc.tobytes(
            encryption=fitz.PDF_ENCRYPT_AES_256,
            user_pw="test-invoice",
            owner_pw="test-copy",
        )
    r = send(protected)
    assert r["status"] == "FAILED" and r["retryable"] is False
    assert "readable copy" in r["reason"]
    with pytest.raises(HTTPException) as error:
        app.reprocess(r["id"])
    assert error.value.status_code == 409
    with store.begin() as c:
        assert int(app.lines(c)[0]["qty_left"]) == 6


def test_blank_page(store):
    with fitz.open() as doc:
        doc.new_page()
        r = send(doc.tobytes())
    assert r["status"] == "REVIEW" and not r["alloc"]


def test_cache_version(store, monkeypatch):
    raw_bytes = raw(1)
    first = send(raw_bytes)
    second = send(raw_bytes)
    assert second["ex"]["cached"] and second["status"] == "REJECTED"
    monkeypatch.setattr(extract, "TEMPLATE_VERSION", "demo-new-template")
    third = send(raw_bytes)
    assert not third["ex"].get("cached") and third["status"] == "REJECTED"
    assert first["status"] == "APPROVED"
    with store.begin() as c:
        assert app.sql(c, "select count(*) from cache").scalar() == 2
        assert float(app.lines(c)[0]["net_left"]) == 0


def test_policy_and_correction(store):
    r = process(7)
    assert r["status"] == "REVIEW"
    original = deepcopy(r["ex"]["data"])
    corrected = deepcopy(original)
    corrected["items"][0].update(price="1000", net="5000")
    corrected.update(subtotal="5000", tax="900", total="5900")
    current = app.rules({"tolerance": "1.5"})
    assert (
        app.review(
            r["id"],
            "correct",
            {"data": corrected, "note": "Checked item price against source"},
        )
        == "APPROVED"
    )
    row = app.detail(r["id"])
    review = row["reviews"][-1]
    assert review["original"] == original and review["corrected"] == corrected
    assert review["checks"] == r["checks"]
    assert review["policy_evidence"] == r["policy_evidence"]
    assert review["policy_evidence"]["citations"][0]["decision_version"] == r["version"]
    assert not row["policy_evidence"]["citations"]
    assert review["version"] == r["version"] and review["tolerance"] == r["tolerance"]
    assert row["version"] == current["version"] and row["version"] != r["version"]
    assert float(row["alloc"][0]["net"]) == 5000


def test_failed_provider(store, monkeypatch):
    def unreachable(*args, **kwargs):
        raise TimeoutError("synthetic value not for storage")

    monkeypatch.setenv("PROOFLINE_READER", "nano")
    monkeypatch.setenv("OPENAI_API_KEY", "fixture-only")
    monkeypatch.setattr(extract.httpx, "post", unreachable)
    r = send(raw(10))
    assert r["status"] == "REVIEW" and not r["alloc"]
    assert any("Provider failed" in err for err in r["ex"]["errors"])
    assert "synthetic value" not in str(r)


def test_provider_bad_json(store, monkeypatch):
    def invalid(*args, **kwargs):
        return extract.httpx.Response(
            200,
            request=extract.httpx.Request("POST", "http://example.invalid"),
            json={
                "choices": [
                    {"finish_reason": "stop", "message": {"content": "{bad-json"}}
                ]
            },
        )

    monkeypatch.setenv("PROOFLINE_READER", "nano")
    monkeypatch.setenv("OPENAI_API_KEY", "fixture-only")
    monkeypatch.setattr(extract.httpx, "post", invalid)
    r = send(raw(10))
    assert r["status"] == "REVIEW" and not r["alloc"]
    assert len(r["ex"]["calls"]) == 1
    assert any("invalid JSON" in err for err in r["ex"]["errors"])


@pytest.mark.parametrize("state", ["Closed", "Cancelled"])
def test_order_status(store, state):
    ex = extract.extract(raw(1))
    with store.begin() as c:
        rows = app.lines(c)
    rows[0]["po_status"] = state
    result = decide(ex, rows, [], "2")
    assert result["status"] == "REVIEW" and not result["alloc"]


def test_zero_price_register(store):
    from ledger_factory import header, rows

    book = [row.copy() for row in rows]
    book[0][header.index("price")] = 0
    book[0][header.index("prior_net")] = 0
    with store.begin() as c:
        before = app.lines(c)
        with pytest.raises(ValueError):
            app.register(c, book)
        assert before == app.lines(c)


def test_duplicate_allocations(store):
    ex = extract.extract(raw(1))
    first = send(raw(1))
    assert first["status"] == "APPROVED"
    with store.begin() as c:
        before = app.lines(c)
    r = app.submit(raw(1), "renamed.pdf")
    app.process(app.claim())
    assert app.detail(r)["status"] == "REJECTED"
    assert app.detail(r)["digest"] == first["digest"]
    assert not app.detail(r)["alloc"]
    variant = send(raw(6))
    assert variant["digest"] != first["digest"] and variant["status"] == "REJECTED"
    with store.begin() as c:
        assert app.lines(c) == before
    assert variant["ex"]["data"]["number"] == ex["data"]["number"]
