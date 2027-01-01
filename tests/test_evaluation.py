"""T114: exercise both the actual reader and an actual extraction regression offline."""

import json
import sys
from copy import deepcopy

import pytest

from evaluation import __main__ as cli
from evaluation import assess
from evaluation.corpus import ROOT, corpus, digest
from evaluation.score import compare, linked_orders, missed_fields, score


def test_reader_regression_blocks_promotion(monkeypatch, capsys):
    # Going to review for everything is not a successful release, even with zero false positives.
    monkeypatch.setattr(sys, "argv", ["evaluation", "--candidate", "drop-total"])
    assert cli.main() == 1
    candidate = json.loads(capsys.readouterr().out)
    assert not candidate["promotable"]
    for mode in ("cold", "warm"):
        run = candidate["runs"][mode]
        assert (
            run["metrics"]["fields"]["hits"] <= 118 < run["metrics"]["fields"]["total"]
        )
        assert run["metrics"]["review"] == {"hits": 14, "total": 14}
        assert run["metrics"]["false_approvals"] == {"hits": 0, "total": 8}
        assert run["metrics"]["approved_recall"] == {"hits": 0, "total": 6}
        assert set(run["blocks"]) >= {"fields", "decisions", "approved_recall"}
        assert all("total" in run["losses"][f"H{i:02}"] for i in range(1, 15))


def test_current_reader_meets_reference_in_both_arms(monkeypatch, tmp_path):
    # In particular do not reuse TEST_DATABASE_URL during the PostgreSQL suite.
    for key in (
        "DATABASE_URL",
        "TEST_DATABASE_URL",
        "PROOFLINE_ACCESS_FILE",
        "OPENAI_API_KEY",
        "GROQ_API_KEY",
        "TYPESAFE_API_KEY",
        "NOTIFY_URL",
        "LANGSMITH_API_KEY",
    ):
        monkeypatch.setenv(key, "invalid-synthetic-canary")
    monkeypatch.setenv("EMBEDDINGS", "1")
    monkeypatch.setenv("LANGSMITH_TRACING", "true")
    fake = tmp_path / "must-not-open.db"
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{fake}")
    result = assess()
    assert result["promotable"] and not fake.exists()
    assert "invalid-synthetic-canary" not in json.dumps(result)
    assert set(result["runs"]) == {"cold", "warm"}
    for mode, run in result["runs"].items():
        assert run["provider_calls"] == 0 and run["provider_usd_per_invoice"] == 0
        assert run["calls_avoided_vs_live"] is None
        assert run["metrics"]["decisions"] == {"hits": 14, "total": 14}
        assert run["metrics"]["false_approvals"] == {"hits": 0, "total": 8}
        assert run["metrics"]["orders"] == {"hits": 14, "total": 14}
        assert run["metrics"]["fields"]["hits"] >= 131
        assert (
            run["metrics"]["cache_hits"]["hits"] == 0
            if mode == "cold"
            else run["metrics"]["cache_hits"]["hits"] > 0
        )
        assert run["latency_ms"]["p95"] >= run["latency_ms"]["median"] >= 0
        assert [c["decision"] for c in run["cases"]][3:6] == [
            "REJECTED",
            "APPROVED",
            "REVIEW",
        ]


@pytest.fixture
def arm():
    suite = corpus()
    _, policy, gold, docs, _ = suite
    reference = json.loads((ROOT / "reference.json").read_text())
    rows = []
    for label, raw in zip(gold, docs, strict=True):
        data = {
            **label,
            "items": [
                dict(zip(("sku", "qty", "price", "net", "po"), spec.split(":")))
                for spec in label["items"].split()
            ],
        }
        checks = [
            dict(rule=rule, po=po, ok=True)
            for po in label["orders"].split()
            for rule in ("R10", "R12")
        ]
        rows.append(
            dict(
                digest=digest(raw),
                decision=label["decision"],
                data=data,
                checks=checks,
                hit=False,
                calls=0,
                ms=5,
            )
        )
    return suite, reference, rows


@pytest.mark.parametrize(
    "problem,block",
    [
        ("approve_hold", "false_approvals"),
        ("failed", "failed_jobs"),
        ("extra_call", "provider_calls"),
        ("lose_po", "orders"),
        ("swap_equal_score", "fields"),
        ("extra_row", "fields"),
    ],
)
def test_one_loss_cannot_hide_in_a_passing_average(arm, problem, block):
    suite, reference, rows = arm
    _, policy, gold, _, _ = suite
    if problem == "approve_hold":
        rows[10]["decision"] = "APPROVED"
    elif problem == "failed":
        rows[5]["decision"] = "FAILED"
    elif problem == "extra_call":
        rows[1]["calls"] = 1
    elif problem == "lose_po":
        rows[4]["checks"].pop()
    elif problem == "swap_equal_score":
        # Gold date from H10 recovered, but a different invoice's date was lost.
        rows[0]["data"]["date"] = ""
    else:
        rows[0]["data"]["items"] *= 2
    run = score(rows, gold, policy, reference["runs"]["cold"], "cold")
    assert block in run["blocks"]
    if problem == "approve_hold":
        assert run["metrics"]["false_approvals"] == dict(hits=1, total=8)
    if problem == "swap_equal_score":
        assert run["metrics"]["fields"] == dict(hits=131, total=132)
        assert run["losses"] == {"H01": ["date"]}


@pytest.mark.parametrize(
    "defect", ["missing", "reordered", "policy", "reference", "arm", "contaminated"]
)
def test_refuse_incomparable_predictions(arm, defect):
    suite, reference, rows = arm
    measured = dict(
        manifest=suite[0],
        candidate="local",
        runs={"cold": rows, "warm": deepcopy(rows)},
    )
    if defect == "missing":
        rows.pop()
    elif defect == "reordered":
        rows.reverse()
    elif defect == "policy":
        measured["manifest"] = "different-arm"
    elif defect == "reference":
        reference["runs"]["cold"][0]["case"] = "H11"
    elif defect == "arm":
        measured["runs"].pop("warm")
    else:
        rows[0]["hit"] = True
    with pytest.raises(ValueError):
        compare(measured, reference, suite)


def test_po_suggestion_and_currency_rounding_do_not_buy_credit(arm):
    suite, _, rows = arm
    assert not linked_orders([dict(rule="R10", po="PO-761", ok=True)])
    label = suite[2][0]
    data = rows[0]["data"]
    data.update(total="708.00", number="PQ327")
    data["items"][0].update(price="200.001", po="PO-731")
    assert set(missed_fields(label, data)) == {"number", "0.price", "extra"}


def test_invalid_evaluation_has_distinct_nonzero_exit(monkeypatch, capsys):
    def invalid(_):
        raise ValueError("synthetic secret not for stderr")

    monkeypatch.setattr(cli, "assess", invalid)
    monkeypatch.setattr(sys, "argv", ["evaluation"])
    assert cli.main() == 2
    output = capsys.readouterr()
    assert not output.out and "synthetic secret" not in output.err


def test_holdout_worker_on_suite_engine(store):
    """Also exercise the fresh arm against the suite engine, including real PG locks."""
    import app
    from evaluation.worker import replay

    _, policy, gold, pdfs, orders = corpus()
    reference = json.loads((ROOT / "reference.json").read_text())
    rows, cache = replay(app, pdfs, orders, [])
    run = score(rows, gold, policy, reference["runs"]["cold"], "cold")
    assert not run["blocks"] and run["metrics"]["decisions"] == dict(hits=14, total=14)
    assert 0 < len(cache) < len(pdfs)
    # Not merely a correct status for the wrong reason.
    for index, rule in [
        (3, "R08"),
        (5, "R15"),
        (6, "R11"),
        (7, "R16"),
        (10, "R19"),
        (12, "R12"),
    ]:
        assert any(c.get("rule") == rule and not c["ok"] for c in rows[index]["checks"])
