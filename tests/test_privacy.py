"""T116: exercise actual boundaries with fictional canaries, never a real transport."""

import json

import httpx
import pytest
import requests
from fastapi.testclient import TestClient
from langsmith import tracing_context
from ledger_factory import pdf

import app
import diagnostics
import extract

MARK = "SYNTHETIC-CANARY-830"
PREFIX = "/api/v1"


def clean(*values):
    for value in values:
        assert MARK not in str(value)


@pytest.fixture
def web(store, monkeypatch):
    monkeypatch.setenv("EXTERNAL_WORKER", "1")
    monkeypatch.setenv("WORKSPACE_KEY", MARK + "-key")
    with TestClient(app.app, raise_server_exceptions=False) as http:
        http.headers.update({"X-Workspace-Key": MARK + "-key"})
        yield http


def test_private_evidence_and_safe_trace(web, caplog):
    raw = pdf(no=MARK + "-bill", extra="Memo: " + MARK + "-page", total=354001)
    response = web.post(
        PREFIX + "/invoices",
        files={"file": (MARK + ".pdf", raw)},
        headers={"X-Source": MARK + "-header", "Idempotency-Key": MARK + "-retry"},
    )
    assert response.status_code == 202
    job = response.json()["id"]
    app.process(app.claim())
    assert app.review(job, "clarify", {"note": MARK + "-note"}) == "REVIEW"
    path = PREFIX + "/invoices/" + job
    # Positive control: evidence remains unaltered for AP, behind the workspace key.
    details = web.get(path).json()
    assert MARK + "-page" in str(details["ex"]["pages"])
    assert details["reviews"][0]["note"] == MARK + "-note"
    assert web.get(path + "/document").content == raw
    summary = web.get(path + "/trace")
    assert summary.status_code == 200
    clean(summary.text, caplog.text, web.get("/metrics").text)
    assert job not in summary.text and "354001" not in summary.text
    report = summary.json()
    assert report["status"] == "REVIEW"
    assert any(c["rule"] == "R19" and not c["ok"] for c in report["checks"])
    assert report["prior_reviews"][0]["action"] == "clarify"
    evidence = web.get(path + "/evidence")
    assert evidence.json()["checks"] == details["checks"]
    assert "no-store" in evidence.headers["cache-control"]
    assert MARK + "-note" not in evidence.text
    for suffix in ("/trace", "/evidence", "/document", ""):
        denied = web.get(path + suffix, headers={"X-Workspace-Key": MARK + "-wrong"})
        assert denied.status_code == 401
        clean(denied.text)


def test_rejected_inputs_never_echo(web, monkeypatch, caplog):
    bad = web.post(PREFIX + "/reviews/missing/correct", json=[MARK + "-note"])
    assert bad.status_code == 422
    cursor = web.get(
        PREFIX + "/invoices/none/events", headers={"Last-Event-ID": MARK + "-header"}
    )
    assert cursor.status_code == 422
    failed = web.post(
        PREFIX + "/procurement/import", files={"file": ("bad.csv", b"bad-\xff")}
    )
    assert failed.status_code == 422
    assert "0xff" not in failed.text and "decode" not in failed.text
    clean(cursor.text, bad.text, caplog.text)

    def broken(*args, **kwargs):
        raise RuntimeError(MARK + "-driver")

    with monkeypatch.context() as scoped:
        scoped.setattr(app, "sql", broken)
        response = web.get("/health")
    assert response.status_code == 500 and response.headers["content-type"].startswith(
        "application/json"
    )
    clean(response.text, caplog.text)


def test_model_boundary_drops_source_blobs_and_unrelated_text(
    store, monkeypatch, caplog
):
    requests = []

    def capture(url, **kwargs):
        requests.append(kwargs["json"])
        raise httpx.ReadTimeout(MARK + "-failure")

    monkeypatch.setenv("PROOFLINE_READER", "nano")
    monkeypatch.setenv("OPENAI_API_KEY", MARK + "-credential")
    monkeypatch.setattr(extract.httpx, "post", capture)
    job = app.submit(
        pdf(
            no=MARK + "-id",
            day="",
            extra="Bill date: 2026-10-12\nAccount: "
            + MARK
            + "-account\nPay "
            + MARK
            + "@example.invalid",
        ),
        MARK + ".pdf",
    )
    app.process(app.claim())
    body = app.detail(job)
    assert body["status"] == "REVIEW" and not body["alloc"]
    assert len(requests) == 1
    assert "2026-10-12" in str(requests[0])
    clean(requests, body["ex"]["calls"], body["ex"]["routing"], caplog.text)
    assert "data:image" not in str(requests)
    assert "PO-101" not in str(requests) and "V001" not in str(requests)
    assert "Dell" not in str(requests) and "Latitude" not in str(requests)
    assert MARK + "-account" in str(body["ex"]["pages"])


def test_ambient_graph_and_log_errors_do_not_escape(web, monkeypatch, caplog):
    job = app.submit(pdf(), MARK + "-log.pdf")
    error = type("Provider" + MARK, (Exception,), {})

    def fail(*args, **kwargs):
        raise error(MARK + "-fault")

    monkeypatch.setattr(app, "extract", fail)
    app.process(app.claim())
    item = app.detail(job)
    assert item["status"] == "FAILED" and item.get("retryable", True)
    assert "Processing" in caplog.text
    clean(
        item["reason"],
        item["events"],
        caplog.text,
        web.get(PREFIX + "/invoices/" + job + "/trace").text,
    )
    assert job not in caplog.text


def test_sensitive_trace_boundaries(web, monkeypatch, caplog):
    """Intercept the installed SDK's final wire body, not a mock of the projection."""
    from langchain_core.tracers.langchain import LangChainTracer

    exported = []
    implicit = []

    def capture(session, request, **kwargs):
        exported.append((request.method, request.path_url, request.body))
        reply = requests.Response()
        reply.status_code = 200
        reply.request = request
        reply._content = b"{}"
        return reply

    def accidental(*args, **kwargs):
        implicit.append(True)
        raise RuntimeError("Graph state must not enter a callback")

    monkeypatch.setattr(requests.Session, "send", capture)
    monkeypatch.setattr(LangChainTracer, "on_chain_start", accidental)
    monkeypatch.setenv("LANGSMITH_API_KEY", "synthetic-transport-only")
    monkeypatch.setenv("LANGSMITH_TRACING", "true")
    monkeypatch.setenv("LANGCHAIN_TRACING_V2", "true")
    monkeypatch.setenv("LANGSMITH_PROJECT", MARK + "-project")
    monkeypatch.setenv("LANGCHAIN_REVISION_ID", MARK + "-revision")
    monkeypatch.delenv("PROOFLINE_SAFE_TRACING", raising=False)
    raw = pdf(no=MARK + "-identifier", extra="Audit text: " + MARK + "-secret")
    job = app.submit(raw, MARK + ".pdf", MARK + "-request", MARK + "-header")
    with tracing_context(enabled=True, tags=[MARK + "-tag"], metadata={"org": MARK}):
        app.process(app.claim())
    assert app.detail(job)["status"] == "APPROVED"
    assert not exported and not implicit
    monkeypatch.setenv("PROOFLINE_SAFE_TRACING", "1")
    again = app.submit(raw, MARK + "-duplicate.pdf")
    with tracing_context(enabled=True, tags=[MARK], metadata={"org": MARK}):
        app.process(app.claim())
    assert app.detail(again)["status"] == "REJECTED"
    assert len(exported) == 1 and not implicit
    method, path, body = exported[0]
    assert (method, path) == ("POST", "/runs")
    doc = json.loads(body)
    assert doc["inputs"] == {"schema": "operations-v1"}
    assert set(doc["outputs"]) == {
        "status",
        "cached",
        "scanned",
        "attempted",
        "checked",
        "failed",
    }
    assert doc["outputs"]["status"] == "REJECTED" and doc["outputs"]["cached"]
    assert doc["outputs"]["failed"] >= 1 and doc["outputs"]["checked"] >= 1
    clean(body, caplog.text)
    assert all(
        s not in str(body)
        for s in (
            job,
            again,
            "PO-101",
            "LAT5440",
            "354000",
            "V001",
            "synthetic-transport-only",
        )
    )
    assert "extra" not in doc and "user" not in doc and "tags" not in doc


def test_dirty_legacy_rows_are_projected_not_scrubbed(monkeypatch):
    check = {
        "ok": MARK,
        "rule": MARK,
        "detail": MARK,
        "expected": MARK,
        "actor": MARK,
        "xyz": {"text": MARK},
    }
    row = dict(
        id=MARK,
        checks=[check],
        reviews=[{"action": MARK, "checks": [check]}],
        events=[{"label": MARK}],
        status=MARK,
        ex={"pages": [{"method": MARK}], "cached": MARK, "routing": {"steps": [MARK]}},
    )
    report = diagnostics.summary(row)
    assert report["status"] == "unknown" and report["checks"] == [
        {"rule": "unknown", "ok": False}
    ]
    clean(report)
    assert MARK in str(row) and "events" in report


def test_diagnostic_uses_the_commit_not_a_later_review(store, monkeypatch):
    job = app.submit(pdf(total=354999), MARK + ".pdf")
    seen = []
    count_after_commit = app.record_committed_decision

    def reviewer_arrives(row):
        count_after_commit(row)
        if row["status"] == "REVIEW":
            assert app.review(job, "reject", {"note": MARK}) == "REJECTED"

    monkeypatch.setenv("PROOFLINE_SAFE_TRACING", "1")
    monkeypatch.setattr(app, "record_committed_decision", reviewer_arrives)
    monkeypatch.setattr(
        diagnostics, "emit", lambda row, start: seen.append(diagnostics.summary(row))
    )
    app.process(app.claim())
    assert app.detail(job)["status"] == "REJECTED"
    assert len(seen) == 1 and seen[0]["status"] == "REVIEW"
    clean(seen)


def test_trace_outage_after_commit_preserves_posting(store, monkeypatch, caplog):
    def offline(key):
        raise TimeoutError(MARK + "-backend")

    monkeypatch.setenv("PROOFLINE_SAFE_TRACING", "1")
    monkeypatch.setenv("LANGSMITH_API_KEY", "synthetic-only")
    monkeypatch.setattr(diagnostics, "transport", offline)
    job = app.submit(pdf(), MARK + ".pdf")
    app.process(app.claim())
    assert "Diagnostic export unavailable" in caplog.text
    clean(caplog.text)
    assert app.detail(job)["status"] == "APPROVED" and not app.claim()
    with store.begin() as c:
        assert int(app.lines(c)[0]["qty_left"]) == 0
        assert app.sql(c, "select count(*) from outbox").scalar_one() == 1
        assert app.sql(c, "select count(*) from item_allocations").scalar_one() == 1


def test_queued_and_legacy_notifications_exclude_reason_and_identifiers(
    store, monkeypatch, caplog
):
    job = app.submit(pdf(extra="Memo: " + MARK, total=354999), MARK + ".pdf")
    app.process(app.claim())
    assert app.review(job, "reject", {"note": MARK + "-rejection"}) == "REJECTED"
    with store.begin() as c:
        bodies = app.allrows(c, "select id,body from outbox")
        assert len(bodies) == 2
        clean(bodies)
        # Simulate a pending row from before payload minimisation.
        app.sql(
            c,
            "update outbox set body=:b",
            b=json.dumps(dict(id=job, status="REVIEW", po=MARK, reason=MARK)),
        )
    deliveries = []

    def receive(url, **kwargs):
        deliveries.append((kwargs["json"], kwargs["headers"]))
        return httpx.Response(204, request=httpx.Request("POST", url))

    monkeypatch.setattr(app.httpx, "post", receive)
    app.dispatch("https://synthetic.invalid")
    clean(deliveries, caplog.text)
    assert len(deliveries) == 2 and job not in str(deliveries)
    for message, headers in deliveries:
        assert message == dict(event_id=headers["Idempotency-Key"], status="REVIEW")


def test_advice_receives_only_local_aliases(store, monkeypatch):
    from test_core import raw

    requests = []

    def capture(url, **kwargs):
        requests.append(kwargs["json"])
        criteria = kwargs["json"]["questions"]["match"]["criteria"]
        return httpx.Response(
            200,
            json={
                "answers": {
                    "match": {
                        "type": "choice",
                        "choice": "0",
                        "confidence": 1,
                        "probabilities": {k: float(k == "0") for k in criteria},
                    },
                    "note": MARK,
                }
            },
        )

    monkeypatch.setenv("PROOFLINE_ENABLE_JEV", "1")
    monkeypatch.setenv("TYPESAFE_API_KEY", "fixture")
    monkeypatch.setattr(extract.httpx, "post", capture)
    original = app.extract(raw(3))
    item = original["data"]["items"][0]
    product = item["description"]
    item["description"] += " " + MARK + "@example.invalid"
    monkeypatch.setattr(app, "extract", lambda raw: original)
    job = app.submit(raw(3), MARK + ".pdf")
    app.process(app.claim())
    evidence = app.detail(job)["ex"]
    assert requests and "t0000" in str(requests[0]["state"])
    clean(requests, evidence["calls"])
    assert product not in str(requests) and "PO-10" not in str(requests)
    assert MARK in str(evidence["data"]["items"])
    assert all("t0000" not in c["description"] for c in evidence["candidates"])


def test_scan_stays_local_for_hosted_benchmark(store, monkeypatch):
    from test_core import raw

    pages, preview = extract.read_pdf(raw(9))
    assert pages[0]["method"] == "OCR"
    monkeypatch.setenv("PROOFLINE_READER", "nano")
    monkeypatch.setenv("OPENAI_API_KEY", "fixture")
    import page_reader

    launch = page_reader.subprocess.run
    environments = []

    def local_ocr(*args, **kwargs):
        environments.append(kwargs["env"])
        return launch(*args, **kwargs)

    monkeypatch.setenv("LANGSMITH_API_KEY", MARK)
    monkeypatch.setattr(page_reader.subprocess, "run", local_ocr)
    pages, preview = extract.read_pdf(raw(9))
    assert environments and all("OPENAI_API_KEY" not in env for env in environments)
    clean(environments)
    assert not preview

    def capture(url, **kwargs):
        encoded.append(json.dumps(kwargs["json"]))
        raise httpx.ConnectError(MARK + "-network")

    encoded = []
    monkeypatch.setattr(extract.httpx, "post", capture)
    with pytest.raises(httpx.ConnectError):
        extract.model(
            "Statement: " + MARK + "-pdf\nTotal: 204.00",
            [MARK + "-pixels"],
            extract.MODEL_CHAIN[-1],
            [],
        )
    assert "204.00" in encoded[0] and "data:image" not in encoded[0]
    clean(encoded)


def test_label_values_cannot_carry_notes():
    from disclosure import printed_values

    lines = [
        "Memo: Invoice date: 2026-12-17",
        "Invoice date: 2026-12-17 " + MARK,
        "Total: 25.90 / " + MARK,
        "Total: 1234567891234567",
        "Currency: inr " + MARK,
        "Name: 625.19",
        "Subtotal: 000.90",
        "Total: -58.71",
        "Currency: INR",
    ]
    values = json.loads(printed_values("\n".join(lines)))
    assert values == [["subtotal", "000.90"], ["total", "-58.71"], ["currency", "INR"]]
    assert len(json.loads(printed_values("Total: 10\n" * 50))) == 32


def test_aliases_cannot_displace_the_local_shortlist(monkeypatch):
    from disclosure import advisory

    rows = [
        dict(po=MARK, sku=f"sku-{n}", description=word)
        for n, word in enumerate(
            ["abacus", "pen", "paper", "folder", "clip", "staples", "notebooks"]
        )
    ]
    data = {"items": [{"description": "notebook"}]}
    expected = app.suggest(data, rows, [])
    assert expected[0]["description"] == "notebooks"

    def capture(query, options, calls):
        clean(query, options)
        assert "notebook" not in str(options) and len(options) == 5
        # A choice index is relative to the posted order, not the later local sort.
        return [dict(r, score=0) for r in reversed(options)]

    monkeypatch.setenv("PROOFLINE_ENABLE_JEV", "1")
    monkeypatch.setenv("TYPESAFE_API_KEY", "offline-only")
    assert advisory(capture, data, rows, []) == expected[::-1]
