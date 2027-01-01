"""Synthetic deployment, worker readiness and provider boundaries."""

from types import SimpleNamespace

import httpx
import pytest
from fastapi.testclient import TestClient
from test_core import process

import app
import automation_local
import demo_access
import deployment
import local_readers


def test_ready_requires_every_configured_company(store, monkeypatch):
    monkeypatch.setenv("EXTERNAL_WORKER", "1")
    with TestClient(app.app) as client:
        assert client.get("/health").status_code == 200
        with store.begin() as c:
            app.sql(c, "delete from worker_heartbeat")
        assert client.get("/ready").status_code == 503
        app.pulse()
        assert client.get("/ready").status_code == 200
        with store.begin() as c:
            app.sql(c, "update worker_heartbeat set observed=1")
        assert client.get("/ready").status_code == 503
        app.pulse()
        other = SimpleNamespace(org="synthetic")
        monkeypatch.setattr(app, "directory", (app.LOCAL, other))
        assert client.get("/ready").status_code == 503
        with store.begin() as c:
            app.sql(c, "insert into organisations values('synthetic')")
            automation_local.heartbeat(c, other.org, 1)
        result = client.get("/ready")
        assert result.status_code == 503 and result.json() == {"status": "unavailable"}
        app.pulse()
        assert client.get("/ready").status_code == 200
        assert "synthetic" not in client.get("/ready").text

        def interrupted(*args):
            raise app.SQLAlchemyError("synthetic")

        monkeypatch.setattr(automation_local, "workers_ready", interrupted)
        assert client.get("/ready").status_code == 503


def test_profiles_require_identity_and_no_providers_by_default(store, monkeypatch):
    monkeypatch.setenv("PROOFLINE_DEPLOYMENT", "lightweight")
    monkeypatch.setenv("EXTERNAL_WORKER", "0")
    with pytest.raises(RuntimeError, match="sign-in"):
        app.init()
    deployment.validate([app.LOCAL], "sqlite")
    with pytest.raises(RuntimeError):
        deployment.validate([app.LOCAL], "postgresql")
    with monkeypatch.context() as patch:
        patch.setenv("GROQ_API_KEY", "synthetic")
        with pytest.raises(RuntimeError, match="external"):
            deployment.validate([app.LOCAL], "sqlite")
    monkeypatch.setenv("OPENAI_API_KEY", "synthetic")
    with pytest.raises(RuntimeError, match="external"):
        deployment.validate([app.LOCAL], "sqlite")


@pytest.mark.parametrize("profile", ["recommended", "evaluation"])
def test_local_profile(store, monkeypatch, profile):
    for key, value in {
        "PROOFLINE_DEPLOYMENT": profile,
        "PROOFLINE_READER": local_readers.TEXT,
        "EXTERNAL_WORKER": "1",
        "EMBEDDINGS": "1",
        "PROOFLINE_BGE_DIR": "bge",
        "PROOFLINE_DECIDE_DIR": "decide",
        "PROOFLINE_OCR": "mobile" if profile == "evaluation" else "tesseract",
    }.items():
        monkeypatch.setenv(key, value)
    deployment.validate([app.LOCAL], "postgresql")
    for k, v in (
        ("PROOFLINE_READER", "nano"),
        ("EXTERNAL_WORKER", "0"),
        ("PROOFLINE_READER_BUDGET", "2"),
        ("EMBEDDINGS", "0"),
    ):
        with monkeypatch.context() as patch:
            patch.setenv(k, v)
            with pytest.raises(RuntimeError):
                deployment.validate([app.LOCAL], "postgresql")


def test_reader_probe_never_generates_or_follows_redirects(monkeypatch):
    monkeypatch.setenv("PROOFLINE_READER", local_readers.VISION)
    monkeypatch.setattr(deployment, "tesseract", lambda: True)
    calls = []

    def request(url, **kwargs):
        calls.append((url, kwargs))
        return httpx.Response(
            200, request=httpx.Request("GET", url), json={"models": [{"name": "other"}]}
        )

    monkeypatch.setattr(httpx, "get", request)
    assert deployment.inspect_models() == {
        "tesseract": "available",
        "ollama": "missing",
    }
    assert calls == [
        (
            "http://127.0.0.1:11434/api/tags",
            dict(timeout=3, trust_env=False, follow_redirects=False),
        )
    ]

    def offline():
        raise httpx.ConnectError("synthetic")

    monkeypatch.setattr(deployment, "ollama", offline)
    assert deployment.inspect_models()["ollama"] == "unavailable"


def test_credential_alone_cannot_enable_remote_matching(store, monkeypatch):
    monkeypatch.setenv("TYPESAFE_API_KEY", "fixture")
    seen = []
    monkeypatch.setattr(httpx, "post", lambda *a, **kw: seen.append(True))
    assert process(2)["status"] == "REVIEW"
    assert not seen


def test_one_click_only_for_native_lightweight(store, tmp_path, monkeypatch):
    path = tmp_path / "people.json"
    demo_access.generate(path)
    monkeypatch.setenv("PROOFLINE_ACCESS_FILE", str(path))
    monkeypatch.setenv("PROOFLINE_DEPLOYMENT", "lightweight")
    monkeypatch.setenv("EXTERNAL_WORKER", "0")
    if store.dialect.name == "postgresql":
        # Even with the local profile and directory, a shared ledger must
        # never expose the one-click login wrapper.
        with pytest.raises(RuntimeError, match="disposable lightweight ledger"):
            demo_access.walkthrough()
        return
    origin = "http://127.0.0.1:8000"
    opts = dict(base_url=origin, client=("127.0.0.1", 51001))
    login = "/api/demo/login"
    route = "/api/v1/overview"
    with TestClient(app.app, **opts) as client:
        assert client.post(login, headers={"origin": origin}).status_code in (404, 405)
        assert "x-proofline-login" not in client.get(route).headers
    demo = demo_access.walkthrough()
    with TestClient(demo, **opts) as client:
        denied = client.get(route)
        assert (
            denied.status_code == 401 and denied.headers["x-proofline-login"] == "demo"
        )
        assert (
            client.post(login, headers={"origin": "https://other.invalid"}).status_code
            == 403
        )
        assert (
            client.post(
                login,
                headers={"host": "other.invalid", "origin": "http://other.invalid"},
            ).status_code
            == 403
        )
        response = client.post(login, headers={"origin": origin})
        assert "no-store" in response.headers["cache-control"]
        token = response.json()["session"]
        assert token not in path.read_text()
        headers = {"X-Workspace-Key": token}
        member = client.get(route, headers=headers).json()["access"]
        assert (member["org"], member["user"], member["role"]) == (
            "north",
            "asha",
            "manager",
        )
        assert client.get(route).status_code == 401
        with TestClient(demo, base_url=origin, client=("192.0.2.1", 51002)) as remote:
            assert remote.post(login, headers={"origin": origin}).status_code == 403
            assert remote.get(route, headers=headers).status_code == 401
