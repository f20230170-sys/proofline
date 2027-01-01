"""Public sample access must not open a named ledger or mix visitor runs."""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.engine import make_url

import app
import visitor_demo

API = app.api.prefix
SITE = "https://demo.example"


@pytest.fixture
def sandbox(store, monkeypatch):
    # The suite owns this disposable engine; production refuses other URLs.
    monkeypatch.setattr(app, "PUBLIC_DEMO", True)
    monkeypatch.setattr(visitor_demo, "validate", lambda url: None)
    monkeypatch.setenv("EXTERNAL_WORKER", "1")
    with TestClient(app.app, base_url=SITE) as alice:
        yield alice, TestClient(app.app, base_url=SITE)


def overview(client):
    res = client.get(API + "/overview?insights=true")
    assert res.status_code == 200, res.text[:180]
    assert res.json()["publicDemo"] and res.json()["access"]["role"] == "demo"
    return res.json()


def test_direct_dashboard_without_keys(sandbox):
    a, b = sandbox
    assert not overview(a)["jobs"]
    assert not overview(b)["jobs"]
    assert a.cookies[visitor_demo.COOKIE] != b.cookies[visitor_demo.COOKIE]
    assert a.get("/metrics").status_code == 404
    assert a.get(API + "/automation/receipts").status_code == 200
    for path in (
        "/invoices",
        "/invoices/batch",
        "/procurement/import",
        "/procurement/append",
        "/automation/tick",
        "/policies",
    ):
        assert a.post(API + path, json={}).status_code == 403
    assert a.post(API + "/samples/missing.pdf", json={}).status_code == 404
    assert (
        a.post(
            API + "/samples/a.pdf", json={}, headers={"Sec-Fetch-Site": "cross-site"}
        ).status_code
        == 403
    )
    assert overview(a)["access"]["org"] == "local"


def test_independent_visitors_and_reset(sandbox):
    a, b = sandbox
    url = API + "/samples/" + overview(a)["samples"][0]
    assert b.post(url, json={}).status_code == 409
    overview(b)
    res = a.post(url, json={})
    assert res.status_code == 202, res.text[:200]
    i = res.json()["id"]
    assert b.post(url, json={}).status_code == 202
    first, second = overview(a), overview(b)
    assert first["access"]["org"] != second["access"]["org"]
    assert b.get(API + "/invoices/" + i).status_code == 404
    assert (
        a.post(
            API + "/demo/reset", json={"workspace": second["access"]["org"]}
        ).status_code
        == 409
    )
    app.process(app.claim())
    app.process(app.claim())
    assert a.get(API + "/invoices/" + i).json()["status"] == "APPROVED"
    assert (
        a.post(
            API + "/demo/reset", json={"workspace": first["access"]["org"]}
        ).status_code
        == 200
    )
    assert not overview(a)["jobs"]
    assert len(overview(b)["jobs"]) == 1
    assert a.get(API + "/invoices/" + i).status_code == 404


def test_visitors_only_on_separate_database(store, monkeypatch):
    with pytest.raises(RuntimeError):
        visitor_demo.validate(store.url)
    url = make_url("postgresql+psycopg://proof@sandbox-db/proofline_visitors")
    visitor_demo.validate(url)
    for key in ("PROOFLINE_ACCESS_FILE", "MANAGER_KEY", "NOTIFY_URL", "GROQ_API_KEY"):
        with monkeypatch.context() as m:
            m.setenv(key, "blocked")
            with pytest.raises(RuntimeError):
                visitor_demo.validate(url)


def test_expired_session_cannot_view_or_update_prior_jobs(sandbox, monkeypatch):
    a, _ = sandbox
    sample = API + "/samples/" + overview(a)["samples"][0]
    post = a.post(sample, json={})
    assert post.status_code == 202
    before = overview(a)["access"]["org"]
    with app.db.begin() as c:
        app.sql(c, "update visitor_sessions set expires_at=0")
    assert not overview(a)["jobs"]
    assert a.get(API + "/invoices/" + post.json()["id"]).status_code == 404
    monkeypatch.setattr(visitor_demo, "MAX_RUNS", 1)
    assert a.post(sample, json={}).status_code == 503
    assert overview(a)["access"]["org"] != before


def test_only_public_mode_opts_in(store, monkeypatch):
    monkeypatch.setenv("WORKSPACE_KEY", "private-test-only")
    monkeypatch.setenv("EXTERNAL_WORKER", "1")
    with TestClient(app.app, base_url=SITE) as c:
        assert c.get(API + "/overview").status_code == 401
        normal = c.get(
            API + "/overview", headers={"X-Workspace-Key": "private-test-only"}
        )
        assert normal.status_code == 200 and "publicDemo" not in normal.json()
        assert visitor_demo.COOKIE not in c.cookies
