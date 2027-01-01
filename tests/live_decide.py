"""Opt-in CPU checkpoint smoke test, not a held-out quality benchmark."""

import os

from test_core import process
from test_ledger import ledger

from system_one import LOCAL


def test_real_model_on_implicit_orders(store, monkeypatch):
    monkeypatch.setenv("PROOFLINE_DECIDE_DIR", os.environ["PROOFLINE_VERIFY_DECIDE"])
    before = ledger(store)
    for case in (2, 3):
        job = process(case)
        evidence = job["ex"]["routing"]["matching"]
        calls = job["ex"]["calls"]
        print(case, job["status"], evidence["attempts"], evidence["choices"])
        assert len(calls) == 1 and calls[0]["model"] == LOCAL
        assert calls[0]["status"] in ("suggested", "abstained", "low_confidence")
        assert 0 <= calls[0]["score"] <= 1
        if case == 2:
            assert job["status"] == "REVIEW" and not job["alloc"]
            assert ledger(store) == before
        else:
            assert evidence["exact"] == ["PO-102"]
            assert evidence["choices"] and evidence["choices"][0]["po"] == "PO-102"
            assert job["status"] == "APPROVED"
            assert job["po"] == "PO-102" and len(job["alloc"]) == 1
            assert job["validation"][-1]["outcome"] == "PASS"
