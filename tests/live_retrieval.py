"""Opt-in offline integration test with two real checkpoints and synthetic invoices."""

import os

from test_core import process
from test_ledger import ledger

import policy
from system_one import LOCAL


def test_offline_hybrid(store, monkeypatch):
    monkeypatch.setenv("PROOFLINE_DECIDE_DIR", os.environ["PROOFLINE_VERIFY_DECIDE"])
    monkeypatch.setenv("PROOFLINE_BGE_DIR", os.environ["PROOFLINE_VERIFY_BGE"])
    monkeypatch.setenv("EMBEDDINGS", "1")
    target = "pgvector" if store.dialect.name == "postgresql" else "local-cosine"
    before = ledger(store)
    for n in (2, 3):
        job = process(n)
        result = job["ex"]["routing"]["matching"]
        print(n, job["status"], result, job["policy_evidence"]["backend"], flush=True)
        assert result["backend"] == target
        assert result["attempts"][0]["model"] == LOCAL
        assert result["attempts"][0]["status"] in {
            "suggested",
            "low_confidence",
            "abstained",
        }
        assert all("cosine" in o for o in job["ex"]["candidates"])
        if n == 2:
            assert job["status"] == "REVIEW" and ledger(store) == before
            assert job["policy_evidence"]["citations"][0]["rule"] == "R10"
            assert job["policy_evidence"]["backend"] == target
        else:
            assert job["status"] == "APPROVED" and job["po"] == "PO-102"
    answer = policy.answer(
        store, "local", policy.Search(question="unit price", as_of="2026-12-12")
    )
    print(answer["backend"], [(p["rule"], p["cosine"]) for p in answer["citations"]])
    assert answer["backend"] == target and answer["citations"][0]["rule"] == "R16"

    # Authored smoke questions, not a calibrated or independent quality estimate.
    checks = [
        ("purchase order reference", "R10"),
        ("requested unit price", "R16"),
        ("invoice date", "R03"),
        ("duplicate invoice revision", "R08"),
        ("tax and gross", "R19"),
        ("available quantity", "R15"),
    ]
    hits = 0
    for question, rule in checks:
        result = policy.answer(
            store, "local", policy.Search(question=question, as_of="2026-12-12")
        )
        first = result["citations"][:1]
        print(question, [(q["rule"], q["page"]) for q in first])
        assert result["backend"] == target
        hits += bool(first and first[0]["rule"] == rule)
    print("top-one synthetic queries", hits, "of", len(checks))
    assert hits >= 5
