"""End-to-end public PDF intake. Disposable DB, synthetic documents, no live requests."""

import json

import httpx
import pytest
from fastapi.testclient import TestClient
from test_routing import dated, truth
from test_unfamiliar import form
from test_visitors import API, overview
from test_visitors import sandbox as sandbox

import app
import extract
import groq_bridge as bridge
import visitor_demo


@pytest.fixture(autouse=True)
def separate_limits(monkeypatch):
    monkeypatch.setattr(visitor_demo, "_counters", {})


def upload(client, *pdfs, key="demo-1", reader="local", **headers):
    return client.post(
        API + "/demo/upload",
        headers={"Idempotency-Key": key, **headers},
        data={"reader": reader},
        files=[
            ("files", (f"test{i}.pdf", body, "application/pdf"))
            for i, body in enumerate(pdfs)
        ],
    )


def test_pdf_batch_isolation_and_retry(sandbox):
    alice, bob = sandbox
    raw = form()
    assert upload(alice, raw).status_code == 409
    overview(alice)
    overview(bob)
    other = dated()
    answer = upload(alice, raw, other)
    assert answer.status_code == 202, answer.text
    first, second = answer.json()["results"]
    assert first["receipt"] == second["receipt"] == "ACCEPTED"
    assert [r["id"] for r in upload(alice, raw, other).json()["results"]] == [
        first["id"],
        second["id"],
    ]
    assert len(overview(alice)["jobs"]) == 2 and not overview(bob)["jobs"]
    url = API + "/invoices/" + first["id"]
    assert alice.get(url + "/document").content == raw
    assert bob.get(url).status_code == bob.get(url + "/document").status_code == 404
    assert bob.get(url + "/page/1").status_code == 404
    app.process(app.claim())
    app.process(app.claim())
    assert alice.get(url).json()["status"] == "APPROVED"
    assert alice.get(url + "/page/1").content.startswith(b"\x89PNG")
    assert alice.get(url + "/page/0").status_code == 422
    assert (
        alice.post(
            API + "/demo/reset", json={"workspace": overview(alice)["access"]["org"]}
        ).status_code
        == 200
    )
    assert alice.get(url + "/document").status_code == 404
    assert not overview(alice)["jobs"]


def test_reject_invalid_uploads(sandbox, monkeypatch):
    a, _ = sandbox
    overview(a)
    monkeypatch.setattr(visitor_demo, "MAX_UPLOAD_REQUESTS", 80)
    assert upload(a, b"not an invoice").status_code == 422
    assert upload(a, form(), **{"Sec-Fetch-Site": "cross-site"}).status_code == 403
    assert upload(a, form(), reader="groq").status_code == 422
    assert upload(a, form(), reader="anything").status_code == 422
    assert upload(a, *([form()] * 11)).status_code == 400
    assert upload(a, b"%PDF-" + b"." * 12_000_000).status_code == 422
    for endpoint in (
        "/invoices",
        "/invoices/batch",
        "/intake/email",
        "/procurement/import",
        "/policies",
    ):
        assert (
            a.post(API + endpoint, files={"file": ("test.pdf", form())}).status_code
            == 403
        )
    assert not overview(a)["jobs"]
    monkeypatch.setattr(visitor_demo, "MAX_STORAGE", 3)
    assert upload(a, form()).status_code == 503
    assert not overview(a)["jobs"]


@pytest.fixture
def proxy(monkeypatch, tmp_path):
    secret = tmp_path / "dummy"
    secret.write_text("gsk_" + "x" * 29)
    monkeypatch.setattr(bridge, "SECRET", secret)
    monkeypatch.setattr(bridge, "COUNTERS", tmp_path / "attempts.db")
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    monkeypatch.setenv("PROOFLINE_PUBLIC_DEMO", "1")
    monkeypatch.setenv("VISITOR_GROQ", "1")
    monkeypatch.setenv("PROOFLINE_READER", "groq")
    with TestClient(bridge.bridge) as client:
        yield client


@pytest.mark.parametrize("case", ["ok", "timeout", "quota", "bad"])
def test_reader_consent_and_process(sandbox, proxy, monkeypatch, case):
    alice, _ = sandbox
    calls = []

    def respond(url, **kw):
        if url == "http://groq-reader:8090/read":
            assert "headers" not in kw and "gsk_" not in str(kw)
            return proxy.post("/read", json=kw["json"])
        assert url == bridge.URL
        assert kw["headers"]["Authorization"] == "Bearer " + bridge.credential()
        body = kw["json"]
        assert "Dell" not in str(body) and "AZ-428" not in str(body)
        assert "2026-12-17" in str(body) and "image_url" not in str(body)
        assert body["model"] == extract.GROQ_MODEL
        calls.append(url)
        if case == "timeout":
            raise httpx.ReadTimeout("test")
        return httpx.Response(
            429 if case == "quota" else 200,
            json={
                "choices": [
                    {
                        "finish_reason": "stop",
                        "message": {
                            "content": json.dumps(truth()) if case != "bad" else "{}bad"
                        },
                    }
                ],
                "usage": {"completion_tokens": 11, "raw": "private"},
            },
        )

    monkeypatch.setattr(httpx, "post", respond)
    assert overview(alice)["groqReader"]
    assert not extract.extract(form())["calls"]
    raw = dated()
    for reader in ("local", "groq", "local"):
        res = upload(alice, raw, reader=reader, key=f"case-{reader}-{len(calls)}")
        assert res.status_code == 202, res.text
        job = res.json()["results"][0]["id"]
        app.process(app.claim())
        detail = alice.get(API + "/invoices/" + job).json()
        assert detail["status"] == "REVIEW", detail["reason"]
        if reader == "local":
            assert not detail["ex"]["calls"]
            if len(calls) == 0:
                assert not detail["ex"].get("cached")
            else:
                assert detail["ex"].get("cached") or detail["ex"]["errors"]
        else:
            [attempt] = detail["ex"]["calls"]
            assert attempt["model"] == extract.GROQ_MODEL
            assert attempt["status"] == {"ok": 200, "quota": 429}.get(case, 502)
            if case == "ok":
                assert attempt["usage"] == {"completion_tokens": 11}
            assert "gsk_" not in str(detail)
    assert len(calls) == 1 and extract.visitor_file.get() is None


def test_only_valid_projected_cells_and_global_limit(proxy, monkeypatch):
    monkeypatch.setattr(bridge, "MAX_TOTAL", 1)
    for invalid in (
        [],
        [["name", "secret"]],
        [["total", "not an amount"]],
        [["total", "1"]] * 33,
    ):
        assert proxy.post("/read", json=invalid).status_code == 400

    def offline(*args, **kwargs):
        raise httpx.ReadTimeout("offline")

    monkeypatch.setattr(httpx, "post", offline)
    assert proxy.post("/read", json=[["total", "12.34"]]).status_code == 502
    assert proxy.post("/read", json=[["total", "12.34"]]).status_code == 429


def test_bounded_parser_rejects_invalid_documents():
    import demo_pdf

    with pytest.raises(extract.InvalidDocument):
        demo_pdf.run(b"%PDF-1.7 broken")
