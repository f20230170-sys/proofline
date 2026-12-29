"""Synthetic comparison invariants. These tests never load optional checkpoints."""

import json
import os
import subprocess
import sys
from copy import deepcopy

import pytest

from comparison.report import report, suite
from comparison.worker import direct, inputs
from evaluation.corpus import digest


@pytest.fixture
def control():
    _, gold, hashes = suite()
    return dict(
        arm="control",
        peak=None,
        rows=[
            dict(
                case=g["case"],
                digest=h,
                decision="REVIEW",
                data={},
                proposal=None,
                checks=[],
                calls=[],
                routes=["pdf-text"],
                ms=i,
                match=None,
                failed=False,
            )
            for i, (g, h) in enumerate(zip(gold, hashes, strict=True), 1)
        ],
    )


def test_immutable_inputs():
    import pymupdf

    key, _, hashes = suite()
    assert key == suite()[0] and len(set(hashes)) == 15
    for i, pdf in enumerate(inputs()[0], 1):
        assert digest(pdf) == hashes[i - 1]
        with pymupdf.open(stream=pdf, filetype="pdf") as document:
            assert bool(document[0].get_text().strip()) == (i not in (7, 15))


def test_negative_denominator_and_failures(control):
    control["rows"][2]["decision"] = "APPROVED"
    control["rows"][4]["decision"] = "FAILED"
    run = report([control])["runs"][0]
    assert (run["falseApprovals"], run["negative"], run["review"]) == (1, 9, 13)
    assert run["issues"] == ["Processing failure"]
    assert run["medianMs"] == 8 and run["p95Ms"] == 15


def test_prevent_cherry_picking(control):
    with pytest.raises(ValueError):
        report([control, control])
    control["rows"].reverse()
    with pytest.raises(ValueError):
        report([control])
    control["rows"].pop()
    with pytest.raises(ValueError):
        report([control])


def test_missing_usage_and_extra_calls(control):
    control["arm"] = "optimised"
    calls = control["rows"][0]["calls"]
    calls.append({"model": "nuextract3", "status": "unavailable"})
    run = report([control])["runs"][0]
    assert run["tokens"] is None and "Missing GLiNER" in run["issues"]
    assert run["fields"] == 0 and run["possible"] == 135
    calls.append(calls[0])
    with pytest.raises(ValueError):
        report([control])


def test_direct_does_not_replace_evidence():
    from extract import Invoice

    local = Invoice().model_dump()
    proposal = deepcopy(local)
    proposal["total"] = "900"
    result, route = direct(local, {}, [], ["nuextract3"], lambda *_: proposal)
    assert route["outcome"] == "review" and result["total"] == ""


def test_control_end_to_end(tmp_path):
    env = dict(
        os.environ,
        DATABASE_URL="sqlite:///" + str(tmp_path / "existing.db"),
        OPENAI_API_KEY="synthetic-canary",
        PROOFLINE_READER="mini",
        PROOFLINE_ACCESS_FILE="missing.json",
    )
    output = subprocess.check_output(
        [sys.executable, "-m", "comparison"], env=env, text=True, timeout=120
    )
    run = json.loads(output)["runs"][0]
    assert run["calls"] == run["falseApprovals"] == 0
    assert run["n"] == 15 and not run["issues"]
    assert run["cases"][12]["actual"] == "REJECTED"
    assert "synthetic-canary" not in output and not (tmp_path / "existing.db").exists()


def test_snapshot_consistency():
    from comparison.report import source_digest
    from comparison.worker import ROOT

    data = json.loads((ROOT.parent / "web/src/data/comparison.json").read_text())
    assert data["source"] == source_digest()
    assert {r["arm"] for r in data["runs"]} == {
        "control",
        "mobile",
        "optimised",
        "direct",
    }
    for run in data["runs"]:
        assert not run["issues"]
        cases = run["cases"]
        assert len(cases) == run["n"] == 15
        assert [c["case"] for c in cases] == [f"M{i}" for i in range(1, 16)]
        assert run["correct"] == sum(c["expected"] == c["actual"] for c in cases)
        assert run["falseApprovals"] == sum(
            c["actual"] == "APPROVED" and c["expected"] != "APPROVED" for c in cases
        )
        assert run["calls"] == sum(c["calls"] for c in cases)
        assert all(c["calls"] in (0, 1) for c in cases)
        assert run["retained"] == sum(c["retained"] for c in cases)
        assert run["fields"] == sum(c["fields"] for c in cases)
        assert run["tokens"] == sum(c["tokens"] for c in cases)
        assert run["orders"] == sum(c["order"] for c in cases)
        assert run["review"] == sum(c["actual"] == "REVIEW" for c in cases)
        assert run["possible"] == 135
        if run["arm"] == "direct":
            assert run["calls"] == 15
        if run["arm"] == "control":
            assert run["calls"] == 0
        if run["arm"] in ("optimised", "mobile"):
            assert any(c["advice"] for c in cases)
            assert any(c["retrieval"] == "local-cosine" for c in cases)


def test_disposable_cache_replay():
    data = json.loads(
        subprocess.check_output([sys.executable, "-m", "comparison.cache"], timeout=120)
    )
    assert data["n"] == 15 and data["sameDecisions"]
    assert "M10" in data["hits"] and "M9" not in data["hits"]
    assert data["empty"]["p95Ms"] >= data["empty"]["medianMs"] >= 0
    assert data["seeded"]["p95Ms"] >= data["seeded"]["medianMs"] >= 0


def test_disagreement_paths_hide_values():
    from comparison.report import differences

    a = dict(currency="INR", terms="private terms", total="100.00", items=[])
    b = dict(currency="INR", total="100", items=[])
    assert differences(a, b) == ["terms"]
    assert differences(None, b) == []
