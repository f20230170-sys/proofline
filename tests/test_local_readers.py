"""Single-reader boundary: offline synthetic invoices, real validation and worker, no live network."""

import base64
import json
import subprocess
from types import SimpleNamespace

import cv2
import httpx
import numpy as np
import pytest
from test_intake import join, send
from test_ledger import ledger
from test_routing import dated, providers, truth
from test_unfamiliar import form, scan, unchanged

import extract
import local_readers as readers
import page_reader


def proposal(**overrides):
    invoice = truth() | overrides
    return {label: invoice[key] or None for key, label in extract.fields.items()} | {
        "items": [
            {label: row[key] for key, label in readers.LABELS.items()}
            for row in invoice["items"]
        ]
    }


def install(monkeypatch, mode, response):
    """Intercept the native socket boundary, including wrong-URL/egress checks."""
    seen = []
    monkeypatch.setenv("PROOFLINE_READER", mode)
    monkeypatch.setenv("OPENAI_API_KEY", "never-send")
    monkeypatch.setenv("PROOFLINE_READER_BUDGET", "2")

    def dispatch(self, request, **kwargs):
        assert not self.trust_env and not self.follow_redirects
        assert request.method == "POST" and str(request.url) == readers.CHAT
        assert "authorization" not in request.headers
        seen.append(json.loads(request.content))
        if isinstance(response, Exception):
            raise response
        body = dict(
            model=readers.NUEXTRACT,
            done=True,
            done_reason="stop",
            message={"role": "assistant", "content": json.dumps(proposal())},
            eval_count=7,
            eval_duration="never-save",
            private="never-save",
        )
        return httpx.Response(200, request=request, json=body | response)

    def reject(*a, **kw):
        seen.append("paid")
        raise AssertionError("Unexpected external call")

    monkeypatch.setattr(httpx.Client, "send", dispatch)
    monkeypatch.setattr(httpx, "post", reject)
    return seen


@pytest.mark.parametrize("mode", [readers.TEXT, readers.VISION])
def test_local_boundary_and_one_read(store, monkeypatch, mode):
    seen = install(monkeypatch, mode, {})
    assert not extract.extract(form())["calls"] and not seen
    assert not extract.extract(form(moved=True))["calls"] and not seen
    before = ledger(store)
    job = send(dated())
    unchanged(store, before, job)
    ex = job["ex"]
    assert len(seen) == len(ex["calls"]) == 1 and ex["data"] == truth()
    assert ex["calls"][0]["usage"] == {"eval_count": 7}
    assert ex["routing"]["steps"][-1]["outcome"] == "corroborated"
    assert "never-save" not in str(ex) and not ex.get("cached")
    body = seen[0]
    assert (
        body["model"] == readers.NUEXTRACT
        and body["stream"] is False
        and body["think"] is False
    )
    schema, source = body["messages"]
    assert schema["role"] == "template" and json.loads(
        schema["content"]
    ) == readers.template(extract.fields)
    if mode == readers.VISION:
        assert source["content"] == "" and len(source["images"]) == 1
        frame = cv2.imdecode(
            np.frombuffer(base64.b64decode(source["images"][0]), np.uint8),
            cv2.IMREAD_COLOR,
        )
        assert frame.size <= 3 * (readers.PIXELS + 5000)
    else:
        assert "Bill date:" in source["content"] and "images" not in source
    assert "never-send" not in str(body)


@pytest.mark.parametrize(
    "reply",
    [
        httpx.ReadTimeout("never-save"),
        {"done_reason": "length"},
        {"model": "wrong"},
        {"message": {"role": "assistant", "content": "private message"}},
        {"message": {"role": "assistant", "content": '{"items":[],"items":[]}'}},
        {
            "message": {
                "role": "assistant",
                "content": json.dumps(proposal() | {"approve": True}),
            }
        },
        {
            "message": {
                "role": "assistant",
                "content": json.dumps(proposal() | {"Total": 354000}),
            }
        },
        {"message": {"role": "assistant", "content": "x" * readers.MAX_REPLY}},
    ],
)
def test_bad_local_read_never_retries_or_posts(store, monkeypatch, reply):
    seen = install(monkeypatch, readers.TEXT, reply)
    before = ledger(store)
    job = send(dated())
    unchanged(store, before, job)
    ex = job["ex"]
    assert len(seen) == len(ex["calls"]) == 1 and ex["routing"]["steps"][-1]["failed"]
    assert (
        not ex["data"]["date"]
        and "never-save" not in str(job)
        and "private message" not in str(job)
    )


def test_local_money_and_identity_are_not_authority(store, monkeypatch):
    wrong = proposal(vendor="V999", total="0.01", po="PO-102")
    seen = install(
        monkeypatch,
        readers.TEXT,
        {"message": {"role": "assistant", "content": json.dumps(wrong)}},
    )
    before = ledger(store)
    job = send(dated())
    unchanged(store, before, job)
    ex = job["ex"]
    assert set(ex["routing"]["conflicts"]) == {"vendor", "po", "total"}
    assert ex["data"] == truth() and len(seen) == 1


def test_bad_configuration_and_cache_partition(store, monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "not-consent")
    keys = {extract.cache_key("same")}
    assert not extract.reader_chain()
    for mode in ("off", "invalid", "mini,nano", "mini:cloud"):
        monkeypatch.setenv("PROOFLINE_READER", mode)
        assert not extract.reader_chain() and not extract.extract(dated())["calls"]
    for mode in (readers.TEXT, readers.VISION, "nano", "mini"):
        monkeypatch.setenv("PROOFLINE_READER", mode)
        keys.add(extract.cache_key("same"))
    monkeypatch.setenv("PROOFLINE_OCR", "mobile")
    keys.add(extract.cache_key("same"))
    assert len(keys) == 6
    monkeypatch.setenv("PROOFLINE_READER_BUDGET", "0")
    assert not extract.reader_chain()
    monkeypatch.setenv("PROOFLINE_READER_BUDGET", "invalid")
    assert not extract.reader_chain()


@pytest.mark.parametrize("choice", ["nano", "mini"])
def test_selectable_benchmark_no_chaining(store, monkeypatch, choice):
    seen = providers(monkeypatch, TimeoutError("not logged"), truth())
    monkeypatch.setenv("PROOFLINE_READER", choice)
    monkeypatch.setenv("PROOFLINE_READER_BUDGET", "2")
    assert not extract.extract(form())["calls"]
    assert extract.extract(dated())["routing"]["outcome"] == "review"
    assert seen == [extract.MODEL_CHAIN[int(choice == "mini")]]


def test_no_multi_page_image_or_oversize_text(store, monkeypatch):
    seen = install(monkeypatch, readers.VISION, {})
    assert not extract.extract(join(dated(), dated()))["calls"]
    monkeypatch.setenv("PROOFLINE_READER", readers.TEXT)
    pages, images = extract.read_pdf(dated())
    pages[0]["text"] += "a" * 2048
    monkeypatch.setattr(extract, "read_pdf", lambda _: (pages, images))
    assert not extract.extract(dated())["calls"] and not seen


def test_mobile_review_evidence_without_secret_inheritance(store, monkeypatch):
    monkeypatch.setenv("PROOFLINE_OCR", "mobile")
    monkeypatch.setenv("OPENAI_API_KEY", "must-not-cross")
    seen = []

    def worker(command, **kwargs):
        seen.append((command, kwargs))
        return SimpleNamespace(
            stdout=json.dumps(
                [[[[10, 10], [100, 10], [100, 30], [10, 30]], "Vendor ID: V001", 0.91]]
            ).encode()
        )

    monkeypatch.setattr(readers.subprocess, "run", worker)
    page = extract.read_pdf(scan())[0][0]
    assert (
        page["route"] == readers.MOBILE
        and "Vendor ID" in page["text"]
        and page["warnings"]
    )
    assert all(
        "-I" in cmd
        and "OPENAI_API_KEY" not in options["env"]
        and 0 < options["timeout"] <= 25
        for cmd, options in seen
    )
    word = page["_rows"][0]["words"][0]
    assert word[3] == pytest.approx(91) and all(0 <= x <= 1 for x in word[2])


@pytest.mark.parametrize(
    "broken",
    [
        FileNotFoundError(),
        subprocess.TimeoutExpired("ocr", 1),
        b"not-json",
        b'[[[], "fake", 1.2]]',
    ],
)
def test_mobile_does_not_silently_switch_engines(store, monkeypatch, broken):
    monkeypatch.setenv("PROOFLINE_OCR", "mobile")

    def worker(*args, **kwargs):
        if isinstance(broken, Exception):
            raise broken
        return SimpleNamespace(stdout=broken)

    monkeypatch.setattr(readers.subprocess, "run", worker)
    monkeypatch.setattr(
        page_reader, "ocr_rows", lambda *_: pytest.fail("Unexpected Tesseract")
    )
    ex = extract.extract(scan())
    assert ex["errors"] and not ex["calls"] and not ex["pages"][0]["text"]
    assert ex["routing"]["outcome"] == "review"
