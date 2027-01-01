"""Provider boundaries and ledger invariants. Real weights: tests/live_decide.py."""

import json

import httpx
import pytest
from test_core import process
from test_intake import send
from test_ledger import ledger
from test_routing import dated, providers, truth

import app
import extract
import system_one as engine


def local(monkeypatch, index=0, score=0.96):
    monkeypatch.setenv("PROOFLINE_DECIDE_DIR", "local-fixture")
    seen = []

    def predict(folder, text, products):
        seen.append((text, products))
        return {"index": index, "score": score}

    monkeypatch.setattr(engine.reader, "predict", predict)
    return seen


def remote(monkeypatch, index="0", confidence=0.93):
    seen = []
    monkeypatch.setenv("PROOFLINE_ENABLE_JEV", "1")
    monkeypatch.setenv("TYPESAFE_API_KEY", "synthetic-only")

    def request(url, **kwargs):
        body = kwargs["json"]
        seen.append(body)
        labels = body["questions"]["match"]["criteria"]
        weights = {
            k: (0.96 if k == index else 0.04 / (len(labels) - 1)) for k in labels
        }
        return httpx.Response(
            200,
            json={
                "answers": {
                    "match": {
                        "type": "choice",
                        "choice": index,
                        "confidence": confidence,
                        "probabilities": weights,
                        "comment": "private-note",
                    }
                }
            },
        )

    monkeypatch.setattr(httpx, "post", request)
    return seen


def route(job):
    return job["ex"]["routing"]["matching"]


def test_local_first_and_cache_rechecks(store, monkeypatch):
    seen = local(monkeypatch)
    outside = remote(monkeypatch)
    process(12)
    assert not seen and not outside  # Printed PO, no comparison.
    job = process(3)
    assert job["status"] == "APPROVED" and job["po"] == "PO-102"
    match = route(job)
    assert match["choices"] == [
        dict(model=engine.LOCAL, po="PO-102", sku=job["alloc"][0]["sku"])
    ]
    assert match["attempts"][0]["score"] == 0.96 and not outside
    assert "Notebook" in seen[0][0] and len(seen[0][1]) == 2
    before = ledger(store)
    same = process(3)
    assert same["ex"]["cached"] and len(seen) == 2 and not outside
    assert same["status"] == "REJECTED" and ledger(store) == before


def test_local_wrong_order_blocks_exact_match(store, monkeypatch):
    local(monkeypatch, 1, 0.999)
    outside = remote(monkeypatch)
    before = ledger(store)
    job = process(3)
    assert route(job)["outcome"] == "disagreement" and not outside
    assert job["status"] == "REVIEW" and not job["alloc"] and ledger(store) == before
    assert app.review(job["id"], "approve", {"note": "Model confident"}) == "REVIEW"
    assert ledger(store) == before


def test_confident_advice_cannot_resolve_ambiguity(store, monkeypatch):
    local(monkeypatch, 0, 1)
    before = ledger(store)
    job = process(2)
    assert route(job)["outcome"] == "no_exact_match" and route(job)["choices"]
    assert job["status"] == "REVIEW" and not job["alloc"] and ledger(store) == before


def test_weak_local_uses_only_aliased_fallback(store, monkeypatch):
    local(monkeypatch, 1, 0.51)
    requests = remote(monkeypatch)
    job = process(3)
    result = route(job)
    assert [a["status"] for a in result["attempts"]] == ["low_confidence", "suggested"]
    assert len(requests) == 1 and "t0000" in str(requests[0]["state"])
    assert not any(
        word in str(requests) for word in ("Latitude", "PO-", "5430", "Dell", "INR")
    )
    assert result["choices"] == [
        dict(model="jev", po="PO-102", sku=job["alloc"][0]["sku"])
    ]
    assert "private-note" not in str(job)


def test_missing_local_and_jev_outage_do_not_break_tie(store, monkeypatch, tmp_path):
    monkeypatch.setenv("PROOFLINE_DECIDE_DIR", str(tmp_path / "absent"))
    monkeypatch.setenv("PROOFLINE_ENABLE_JEV", "1")
    monkeypatch.setenv("TYPESAFE_API_KEY", "fixture")

    def fail(*args, **kwargs):
        raise TimeoutError("private-note")

    monkeypatch.setattr(httpx, "post", fail)
    before = ledger(store)
    job = process(2)
    assert [a["status"] for a in route(job)["attempts"]] == [
        "unavailable",
        "unavailable",
    ]
    assert job["status"] == "REVIEW" and not route(job)["choices"]
    assert ledger(store) == before and "private-note" not in str(job)


@pytest.mark.parametrize(
    ("index", "score", "expected"),
    [
        (0, 0.85, "suggested"),
        (1, 0.8499, "low_confidence"),
        (2, 0.95, "abstained"),
        (0, True, "unavailable"),
        (-1, 1, "unavailable"),
        (False, 0.98, "unavailable"),
        (0, float("nan"), "unavailable"),
        (5, 0.99, "unavailable"),
    ],
)
def test_typed_local_answer(store, monkeypatch, index, score, expected):
    local(monkeypatch, index, score)
    result = route(process(3))
    assert result["attempts"][0]["status"] == expected
    assert bool(result["choices"]) == (expected == "suggested")
    json.dumps(result, allow_nan=False)


def test_none_is_terminal_even_if_jev_is_enabled(store, monkeypatch):
    local(monkeypatch, 2, 0.99)
    outside = remote(monkeypatch)
    job = process(2)
    assert route(job)["attempts"][0]["status"] == "abstained"
    assert not outside and job["status"] == "REVIEW"


@pytest.mark.parametrize(
    "key,certainty,status",
    [
        ("0", 0.2, "low_confidence"),
        ("1", 0.96, "suggested"),
        ("none", 1, "abstained"),
        ("untrusted-text", 1, "unavailable"),
    ],
)
def test_jev_bounded_answer(store, monkeypatch, key, certainty, status):
    requests = remote(monkeypatch, key, certainty)
    job = process(2)
    result = route(job)
    assert len(requests) == 1 and result["attempts"][0]["status"] == status
    assert "untrusted-text" not in str(job)
    assert bool(result["choices"]) == (status == "suggested")
    assert job["status"] == "REVIEW" and not job["alloc"]


def test_duplicates_and_bundles_are_not_classification_labels(store, monkeypatch):
    seen = local(monkeypatch)
    remote_calls = remote(monkeypatch)
    with store.begin() as c:
        from ledger_factory import rows

        app.register(c, [*rows, [*rows[1][:3], "PO-NEW", *rows[1][4:]]])
    job = process(3)
    assert job["status"] == "REVIEW" and route(job)["outcome"] == "ambiguous"
    assert route(job)["attempts"][0]["status"] == "ambiguous"
    assert not remote_calls and not seen
    data = job["ex"]["data"]
    data["items"] *= 2
    assert (
        engine.compare(app.suggest, data, job["ex"]["candidates"], [])
        and not seen
        and not remote_calls
    )


def test_reader_budget_and_strict_contract(store, monkeypatch):
    seen = providers(monkeypatch, TimeoutError("sensitive"), truth())
    monkeypatch.setenv("PROOFLINE_READER_BUDGET", "0")
    key = extract.cache_key("job")
    assert extract.extract(dated())["routing"]["outcome"] == "review" and not seen
    monkeypatch.setenv("PROOFLINE_READER_BUDGET", "1")
    assert key != extract.cache_key("job")
    assert extract.extract(dated())["routing"]["outcome"] == "review"
    assert seen == [extract.MODEL_CHAIN[0]]
    schema = extract.response_contract()["json_schema"]
    assert schema["strict"]
    root = schema["schema"]
    for obj in (root, root["$defs"]["Item"]):
        assert (
            set(obj["required"]) == set(obj["properties"])
            and obj["additionalProperties"] is False
        )
        for name, item in obj["properties"].items():
            if name != "items":
                assert item["type"] == ["string", "null"] and "default" not in item


@pytest.mark.parametrize("failure", ["length", "refused"])
def test_incomplete_or_refused_read_never_posts(store, monkeypatch, failure):
    seen = providers(monkeypatch, truth(), truth())
    fake = httpx.post

    def damage(url, **kwargs):
        assert kwargs["json"]["store"] is False
        assert kwargs["json"]["response_format"] == extract.response_contract()
        response = fake(url, **kwargs)
        obj = response.json()
        result = obj["choices"][0]
        if failure == "length":
            result["finish_reason"] = "length"
        else:
            result["message"]["refusal"] = "private-note"
        return httpx.Response(200, json=obj, request=response.request)

    monkeypatch.setattr(httpx, "post", damage)
    before = ledger(store)

    job = send(dated())
    assert seen == [extract.MODEL_CHAIN[0]]
    assert all(step.get("failed") for step in job["ex"]["routing"]["steps"][1:])
    assert not job["ex"]["data"]["date"] and "private-note" not in str(job)
    assert job["status"] == "REVIEW" and not job["alloc"] and ledger(store) == before


def test_timeout_discards_child_and_suppresses_reload(store, monkeypatch, tmp_path):
    target = tmp_path / "decide"
    target.mkdir()
    monkeypatch.setenv("PROOFLINE_DECIDE_DIR", str(target))
    spawned = []

    class Sink:
        def write(self, data):
            assert len(data) < 4096

        def flush(self):
            pass

        def close(self):
            pass

    class Child:
        def __init__(self, *args, **kwargs):
            assert "OPENAI_API_KEY" not in kwargs["env"]
            assert (
                "DATABASE_URL" not in kwargs["env"]
                and kwargs["env"]["HF_HUB_OFFLINE"] == "1"
            )
            self.stdin = self.stdout = Sink()
            self.killed = False
            spawned.append(self)

        def kill(self):
            self.killed = True

        def wait(self):
            assert self.killed

    monkeypatch.setattr(engine, "reader", engine.LocalReader())
    monkeypatch.setattr(engine.subprocess, "Popen", Child)
    monkeypatch.setattr(engine.select, "select", lambda *_: ([], [], []))
    for n in [2, 3]:
        assert route(process(n))["attempts"][0]["status"] == "unavailable"
    assert len(spawned) == 1 and spawned[0].killed


def test_missing_register_never_invokes_provider(store, monkeypatch):
    seen = local(monkeypatch)
    other = remote(monkeypatch)
    data = {"items": [{"description": "synthetic"}]}
    assert not engine.compare(app.suggest, data, [], [])
    assert not seen and not other


def test_advice_after_corrupt_native_output(store, monkeypatch):
    local(monkeypatch)
    requests = remote(monkeypatch, "none")

    def corrupt(*args):
        raise RuntimeError("untrusted-product-name")

    monkeypatch.setattr(engine.reader, "predict", corrupt)
    before = ledger(store)
    job = process(2)
    assert [a["status"] for a in route(job)["attempts"]] == ["unavailable", "abstained"]
    assert job["status"] == "REVIEW" and len(requests) == 1
    assert "untrusted-product-name" not in str(job) and ledger(store) == before
