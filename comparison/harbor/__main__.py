"""Offline replay, scoring and export for the Harbor 48 order search challenge."""

import csv
import json
import subprocess
import sys
from io import StringIO
from math import isfinite
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

from evaluation.corpus import digest

from .corpus import ROOT, cases, inputs

DATA = ROOT.parents[1] / "web" / "src" / "data" / "harbor.json"
BUNDLE = ROOT.parents[1] / "web" / "public" / "harbor-48.zip"
PIN = "606c7651baef9268538590decbba5875619baa3e88471a859a73947291238c4c"
ARMS = ("rules", "hybrid")


def evidence(arm, observation, case, orders, sha):
    """The first suggestion is the displayed PO, not an intermediate model vote."""
    pos = orders[0].index("vendor")
    eligible = {r[3] for r in orders[1:] if r[pos] == case["vendor"]}
    shown = observation["shown"]
    if (
        observation["digest"] != sha
        or observation["description"] != case["billed"]
        or observation["pool"] != len(eligible)
        or len(set(shown)) != len(shown)
        or len(shown) != 5
        or not set(shown) <= eligible
        or observation["status"] not in {"APPROVED", "REVIEW", "REJECTED"}
        or not isfinite(observation["ms"])
        or observation["ms"] <= 0
    ):
        raise ValueError("Incomplete or misaligned invoice evidence")
    calls = observation["calls"]
    if arm == "hybrid":
        if (
            observation["backend"] != "local-cosine"
            or len(calls) != 1
            or calls[0][0] != "GLiNER2.5-Decide"
            or calls[0][1] not in {"suggested", "low_confidence", "abstained"}
        ):
            raise ValueError("Missing local provider response")
    elif calls or observation["backend"] != "fuzzy":
        raise ValueError("Unexpected rules path")
    return {
        k: observation[k] for k in ("shown", "status", "ms", "backend", "pool", "calls")
    }


def score(runs):
    # Score only after both isolated runs, never pass intended PO to the matcher.
    labels = cases()
    docs, register = inputs()
    hashes = list(map(digest, docs))
    manifest = digest(json.dumps([register, labels, hashes], sort_keys=True).encode())
    if manifest != PIN or len(set(hashes)) != 48 or set(runs) != set(ARMS):
        raise ValueError("Expected the pinned Harbor 48 suite and both arms")
    results = []
    for i, (case, order, sha, baseline, hybrid) in enumerate(
        zip(labels, register[1:], hashes, runs["rules"], runs["hybrid"], strict=True), 1
    ):
        results.append(
            dict(
                id=f"HB-{i:03}",
                **case,
                target=order[3],
                expected="APPROVED" if case["billed"] == case["product"] else "REVIEW",
                digest=sha,
                rules=evidence("rules", baseline, case, register, sha),
                hybrid=evidence("hybrid", hybrid, case, register, sha),
            )
        )
    return dict(manifest=manifest, cases=results)


def validate(snapshot):
    # Rehydrate the two projections and apply the same gates used for fresh runs.
    runs = {name: [] for name in ARMS}
    for case in snapshot["cases"]:
        for name in ARMS:
            row = case[name]
            runs[name].append(
                {
                    **row,
                    "description": case["billed"],
                    "digest": case["digest"],
                }
            )
    if score(runs) != snapshot:
        raise ValueError("Snapshot does not match the pinned labels")


def export(snapshot, path):
    """Deterministic offline review packet. Synthetic inputs only."""
    validate(snapshot)
    docs, orders = inputs()
    rows = [
        [
            "invoice",
            "vendor",
            "billed",
            "intended",
            "target",
            "expected_decision",
            "rules_top5",
            "hybrid_top5",
            "rules_decision",
            "hybrid_decision",
            "rules_ms",
            "hybrid_ms",
            "advice",
        ]
    ]
    with ZipFile(path, "w") as archive:

        def add(name, content):
            archive.writestr(ZipInfo(name), content, compress_type=ZIP_DEFLATED)

        def sheet(name, values):
            stream = StringIO()
            csv.writer(stream).writerows(values)
            add(name, stream.getvalue())

        for case, raw in zip(snapshot["cases"], docs, strict=True):
            add(f"invoices/{case['id']}.pdf", raw)
            a, b = case["rules"], case["hybrid"]
            rows.append(
                [
                    case["id"],
                    case["vendor"],
                    case["billed"],
                    case["product"],
                    case["target"],
                    case["expected"],
                    " ".join(a["shown"]),
                    " ".join(b["shown"]),
                    a["status"],
                    b["status"],
                    a["ms"],
                    b["ms"],
                    b["calls"][0][1],
                ]
            )
        sheet("orders.csv", orders)
        sheet("results.csv", rows)
        add(
            "README.txt",
            "Harbor 48 v1 - synthetic PO retrieval challenge, not payable.\n"
            "Use a disposable ledger only. Both arms saw identical PDFs and orders.\n"
            "Rules: RapidFuzz. Hybrid adds local BGE and GLiNER advice.\n"
            "Rank displayed suggestions against target. Missing from five is a miss.\n"
            "The target is for scoring only. Never replace the Dock register.\n",
        )


def main():
    if sys.argv[1:] == ["--bundle"]:
        BUNDLE.parent.mkdir(exist_ok=True)
        export(json.loads(DATA.read_text()), BUNDLE)
        return
    if sys.argv[1:]:
        raise SystemExit("Usage: python -m comparison.harbor [--bundle]")
    runs = {}
    for arm in ARMS:
        log = subprocess.check_output(
            [sys.executable, "-m", "comparison.harbor.worker", arm], text=True
        )
        runs[arm] = [json.loads(line) for line in log.splitlines()]
    print(json.dumps(score(runs), separators=(",", ":")))


if __name__ == "__main__":
    main()
