"""Offline transport, advice-only routing and database configuration."""

import json

import httpx
import pytest
from test_intake import send
from test_ledger import ledger
from test_routing import dated, truth
from test_unfamiliar import form, unchanged

import app
import extract


def test_groq_requires_opt_in_and_separate_key(store, monkeypatch):
    default = extract.cache_key("same")
    monkeypatch.setenv("GROQ_API_KEY", "synthetic")
    assert extract.reader_chain() == ()
    monkeypatch.setenv("OPENAI_API_KEY", "not-for-groq")
    monkeypatch.setenv("PROOFLINE_READER", "groq")
    assert extract.reader_chain() == (extract.GROQ_MODEL,)
    assert extract.cache_key("same") != default
    for key in ("", "  "):
        monkeypatch.setenv("GROQ_API_KEY", key)
        assert not extract.reader_chain()
    monkeypatch.setenv("GROQ_API_KEY", "synthetic")
    monkeypatch.setenv("PROOFLINE_READER_BUDGET", "0")
    assert not extract.reader_chain()


@pytest.mark.parametrize(
    "case", ["valid", "timeout", "quota", "invalid", "conflict", "cutoff"]
)
def test_groq_one_projection_no_posting(store, monkeypatch, case):
    requests = []
    monkeypatch.setenv("PROOFLINE_READER", "groq")
    monkeypatch.setenv("GROQ_API_KEY", "private-test-value")
    monkeypatch.setenv("OPENAI_API_KEY", "other-secret")
    monkeypatch.setenv("PROOFLINE_READER_BUDGET", "2")

    def respond(url, **kwargs):
        requests.append((url, kwargs))
        if case == "timeout":
            raise httpx.ReadTimeout("raw-error-do-not-log")
        obj = truth()
        if case == "conflict":
            obj["date"] = "2025-01-03"
        return httpx.Response(
            429 if case == "quota" else 200,
            request=httpx.Request("POST", url),
            json={
                "choices": [
                    {
                        "finish_reason": "length" if case == "cutoff" else "stop",
                        "message": {
                            "content": "bad-json"
                            if case == "invalid"
                            else json.dumps(obj)
                        },
                    }
                ],
                "usage": {
                    "prompt_tokens": 55,
                    "completion_tokens": 24,
                    "raw": "private",
                },
            },
        )

    monkeypatch.setattr(extract.httpx, "post", respond)
    assert not extract.extract(form())["calls"]
    before = ledger(store)
    result = send(dated())
    unchanged(store, before, result)
    [(url, req)] = requests
    assert url == "https://api.groq.com/openai/v1/chat/completions"
    assert req["headers"]["Authorization"] == "Bearer private-test-value"
    body = req["json"]
    assert body["model"] == "openai/gpt-oss-20b"
    assert body["response_format"] == extract.response_contract()
    assert "store" not in body
    assert "2026-12-17" in str(body) and "Dell" not in str(body)
    assert "AZ-428" not in str(body) and "image_url" not in str(body)
    ex = result["ex"]
    [call] = ex["calls"]
    assert call["model"] == extract.GROQ_MODEL
    assert "private-test-value" not in str(ex) and "raw-error" not in str(ex)
    assert ex["routing"]["outcome"] == "review" and not ex.get("cached")
    step = ex["routing"]["steps"][-1]
    if case == "valid":
        assert step["outcome"] == "corroborated"
        assert call["usage"] == {"prompt_tokens": 55, "completion_tokens": 24}
    elif case == "conflict":
        assert step["outcome"] == "review" and not ex["data"]["date"]
    else:
        assert step["failed"] and not ex["data"]["date"]


def test_default_database_and_hosted_urls(monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    assert app.database_url().drivername == "postgresql+psycopg"
    for scheme in ("postgres", "postgresql", "postgresql+psycopg"):
        monkeypatch.setenv(
            "DATABASE_URL", scheme + "://example.invalid/proof?sslmode=require"
        )
        url = app.database_url()
        assert url.drivername == "postgresql+psycopg"
        assert url.query["sslmode"] == "require"
