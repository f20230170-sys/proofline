"""Score the same immutable sequence for each arm. Export only aggregate and case-level metrics."""

import csv
import json
import math
from statistics import median

from evaluation.corpus import digest
from evaluation.score import fields, linked_orders, missed_fields

from .worker import ARMS, SUITES, folder, inputs


def source_digest(dataset="marlin"):
    if dataset == "dock":
        pdfs, _ = inputs(dataset)
        return digest(
            b"\0".join(
                [
                    (folder(dataset) / "gold.csv").read_bytes(),
                    (
                        folder(dataset).parent.parent / "samples" / "procurement.csv"
                    ).read_bytes(),
                    *pdfs,
                ]
            )
        )
    return digest(
        b"\0".join(
            (folder(dataset) / p).read_bytes()
            for p in ("gold.csv", "orders.csv", "invoices.txt")
        )
    )


SOURCES = {
    "dock": "93acde56547e7825814a3b5f7dff98f49c6e66780fbaf08b3e6392f475b7edc0",
    "marlin": "cb8ba69f492abb12ccd704673fbac5336db8c381df948094d607bafe0c5f11b4",
    "inlet": "574595cc9fb782683dc2f4a0fb76508d63f70d49ee0b87431d102dcc57a1ee1f",
}


def suite(dataset="marlin"):
    root = folder(dataset)
    title, prefix, n, _ = SUITES[dataset]
    if source_digest(dataset) != SOURCES[dataset]:
        raise ValueError(f"Version the {title} inputs before changing them")
    gold = list(csv.DictReader((root / "gold.csv").read_text().splitlines()))
    pdfs, orders = inputs(dataset)
    hashes = list(map(digest, pdfs))
    if (
        len(set(hashes)) != n
        or len(hashes) != n
        or [r["case"] for r in gold] != [f"{prefix}{i}" for i in range(1, n + 1)]
    ):
        raise ValueError(f"Incomplete {title} set")
    key = digest(json.dumps([gold, orders, hashes], sort_keys=True).encode())
    return key, gold, hashes


def differences(proposal, retained):
    """Expose disagreement paths, never document values."""
    if not proposal:
        return []
    from routing import canonical, flatten

    def normalise(item):
        return {
            k: canonical(k, v, item["currency"])
            for k, v in flatten(item).items()
            if v.strip()
        }

    a, b = normalise(proposal), normalise(retained)
    return sorted(k for k in a.keys() | b.keys() if a.get(k) != b.get(k))


def score(run, gold, hashes, dataset="marlin"):
    arm = run["arm"]
    rows = run["rows"]
    if arm not in ARMS or [r["digest"] for r in rows] != hashes:
        raise ValueError("Arm or PDF sequence mismatch")
    cases = []
    problems = set()
    for number, (row, label) in enumerate(zip(rows, gold, strict=True), 1):
        if (
            row["case"] != label["case"]
            or not math.isfinite(row["ms"])
            or row["ms"] < 0
        ):
            raise ValueError("Case or latency mismatch")
        calls = row["calls"]
        if any(
            c.get("model")
            not in {"GLiNER2.5-Decide", "nuextract3", "sql_shortlist", "embeddings"}
            for c in calls
        ):
            raise ValueError("Unexpected provider")
        readers = [c for c in calls if c["model"] == "nuextract3"]
        if len(readers) > 1 or (arm == "control" and readers):
            raise ValueError("Unexpected generation budget")
        if arm == "direct" and not readers:
            problems.add("Direct reader bypassed")
        if any(c.get("status") == "unavailable" for c in calls) or row["failed"]:
            problems.add("Provider unavailable or invalid response")
        if (
            arm == "mobile"
            and number in SUITES[dataset][3]
            and row["routes"] != ["pp-ocrv4-mobile"]
        ):
            problems.add("Missing mobile OCR")
        if any(c.get("status") != 200 for c in readers):
            problems.add("Reader request failed")
        decision = row["decision"]
        if decision not in ("APPROVED", "REVIEW", "REJECTED"):
            problems.add("Processing failure")
        raw = row["proposal"]
        if readers and raw is None:
            problems.add("Missing proposal")
        # Direct extraction is scored on the actual model response. In the
        # hybrid arms the document output can retain independently sourced values.
        data = (raw or {}) if arm == "direct" else row["data"]
        missed = missed_fields(label, data)
        retained = missed_fields(label, row["data"])
        proposed = missed_fields(label, raw or {}) if readers else []
        count = len(fields(label))
        usage = [
            c.get("usage", {}).get(k)
            for c in readers
            for k in ("prompt_eval_count", "eval_count")
        ]
        tokens = sum(usage) if all(type(v) is int and v >= 0 for v in usage) else None
        if tokens is None:
            problems.add("Token usage incomplete")
        cases.append(
            dict(
                case=label["case"],
                expected=label["decision"],
                actual=decision,
                **({"search": row["search"]} if dataset == "dock" else {}),
                correct=decision == label["decision"],
                falseApproval=decision == "APPROVED"
                and label["decision"] != "APPROVED",
                fields=count - len(set(missed) - {"extra"}),
                possible=count,
                retained=count - len(set(retained) - {"extra"}),
                proposed=count - len(set(proposed) - {"extra"}) if readers else 0,
                proposalCells=count if readers else 0,
                extra="extra" in missed,
                missed=missed,
                differences=differences(raw, row["data"]),
                loadMs=next(
                    (
                        round(c["usage"]["load_duration"] / 1e6, 2)
                        for c in readers
                        if isinstance(c.get("usage", {}).get("load_duration"), int)
                    ),
                    None,
                ),
                order=linked_orders(row["checks"]) == label["orders"].split(),
                ms=row["ms"],
                calls=len(readers),
                tokens=tokens,
                advice=[
                    c["status"]
                    for c in calls
                    if c.get("task") == "po_comparison"
                    and c["model"] == "GLiNER2.5-Decide"
                ],
                retrieval=row["match"],
                route=row["routes"][0] if row["routes"] else None,
                failed=sorted({c["rule"] for c in row["checks"] if not c["ok"]}),
            )
        )
    if arm in ("optimised", "mobile"):
        if not any(c["advice"] for c in cases):
            problems.add("Missing GLiNER")
        if not any(c["retrieval"] == "local-cosine" for c in cases):
            problems.add("Missing local BGE")
    times = sorted(c["ms"] for c in cases)

    def total(k):
        return sum(c[k] for c in cases)

    return dict(
        arm=arm,
        issues=sorted(problems),
        cases=cases,
        n=len(cases),
        correct=total("correct"),
        fields=total("fields"),
        possible=total("possible"),
        retained=total("retained"),
        proposed=total("proposed"),
        proposalCells=total("proposalCells"),
        extra=total("extra"),
        orders=total("order"),
        review=sum(c["actual"] == "REVIEW" for c in cases),
        negative=sum(c["expected"] != "APPROVED" for c in cases),
        falseApprovals=total("falseApproval"),
        calls=total("calls"),
        tokens=total("tokens") if all(c["tokens"] is not None for c in cases) else None,
        medianMs=median(times),
        p95Ms=times[math.ceil(0.95 * len(times)) - 1],
        totalMs=round(sum(times), 2),
        peakMiB=round(run["peak"] / 1048576) if run["peak"] else None,
        apiUsd=0,
    )


def report(runs, dataset="marlin"):
    key, gold, hashes = suite(dataset)
    if not runs or len({r["arm"] for r in runs}) != len(runs):
        raise ValueError("Missing or repeated arm")
    return dict(
        suite=SUITES[dataset][0],
        manifest=key,
        source=source_digest(dataset),
        runs=[score(r, gold, hashes, dataset) for r in runs],
    )
