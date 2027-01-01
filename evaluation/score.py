"""Quality is relative to the same cases *and* absolute floors. Averages cannot buy safety."""

from decimal import Decimal, InvalidOperation
from math import ceil, isfinite
from statistics import median

from .corpus import HEADER, LINE, digest

DECISIONS = {"APPROVED", "REVIEW", "REJECTED"}


def equal(name, actual, expected):
    if name in {"total", "qty", "price", "net"}:
        try:
            return Decimal(str(actual)) == Decimal(expected)
        except InvalidOperation:
            return False
    return actual == expected


def fields(invoice):
    values = {field: invoice[field] for field in HEADER}
    for i, item in enumerate(invoice["items"].split()):
        for key, value in zip(LINE, item.split(":")):
            values[f"{i}.{key}"] = value
    return values


def missed_fields(invoice, data):
    wanted = fields(invoice)
    observed = {field: data.get(field) for field in HEADER}
    items = data.get("items", [])
    for i, item in enumerate(items):
        for field in LINE:
            observed[f"{i}.{field}"] = item.get(field)
    # Count an invented row or invented per-line order even when all gold cells survived.
    misses = [
        k for k, v in wanted.items() if not equal(k.split(".")[-1], observed.get(k), v)
    ]
    if len(items) > len(invoice["items"].split()) or any(
        k.endswith(".po") and v and k not in wanted for k, v in observed.items()
    ):
        misses.append("extra")
    return misses


def linked_orders(checks):
    # A printed reference or retrieval suggestion is not a supplier-validated link.
    def passing(rule):
        return {
            c["po"] for c in checks if c.get("rule") == rule and c["ok"] and c.get("po")
        }

    return sorted(passing("R10") & passing("R12"))


def observation(row, invoice):
    decision = row["decision"]
    return {
        "case": invoice["case"],
        "decision": decision,
        "missed": missed_fields(invoice, row["data"]),
        "po_correct": linked_orders(row["checks"]) == invoice["orders"].split(),
    }


def ratio(hits, total):
    if total <= 0 or not 0 <= hits <= total:
        raise ValueError("Missing denominator or invalid count")
    return {"hits": hits, "total": total}


def score(rows, gold, policy, reference, mode):
    if len(rows) != len(gold) or len(reference) != len(gold):
        raise ValueError("Incomplete arm")
    n = len(rows)
    cases = []
    blocks = set()
    losses = {}
    for row, label, prior in zip(rows, gold, reference, strict=True):
        case = observation(row, label)
        if (
            prior["case"] != label["case"]
            or prior["decision"] not in DECISIONS
            or type(prior["po_correct"]) is not bool
            or not isinstance(prior["missed"], list)
            or not set(prior["missed"]) <= set(fields(label)) | {"extra"}
        ):
            raise ValueError("Incompatible reference")
        actual, expected = case["decision"], label["decision"]
        lost = set(case["missed"]) - set(prior["missed"])
        if lost:
            blocks.add("fields")
        if prior["po_correct"] and not case["po_correct"]:
            blocks.add("orders")
            lost.add("orders")
        if prior["decision"] == expected != actual:
            blocks.add("decisions")
            lost.add("decision")
        if lost:
            losses[label["case"]] = sorted(lost)
        case["expected"] = expected
        cases.append(case)

    approvals = sum(c["expected"] == "APPROVED" for c in cases)
    count = sum(len(fields(label)) for label in gold)
    correct = sum(c["decision"] == c["expected"] for c in cases)
    hits = sum(c["decision"] == c["expected"] == "APPROVED" for c in cases)
    false = sum(c["decision"] == "APPROVED" != c["expected"] for c in cases)
    failed = sum(c["decision"] not in DECISIONS for c in cases)
    metrics = {
        "decisions": ratio(correct, n),
        "approved_recall": ratio(hits, approvals),
        "false_approvals": ratio(false, n - approvals),
        "fields": ratio(
            count - sum(len(set(c["missed"]) - {"extra"}) for c in cases), count
        ),
        "orders": ratio(sum(c["po_correct"] for c in cases), n),
        "review": ratio(sum(c["decision"] == "REVIEW" for c in cases), n),
        "cache_hits": ratio(sum(r["hit"] for r in rows), n),
        "failed_jobs": ratio(failed, n),
    }
    for name, minimum in policy["floors_percent"].items():
        r = metrics[name]
        if 100 * r["hits"] < minimum * r["total"]:
            blocks.add(name)
    calls = sum(r["calls"] for r in rows)
    values = dict(provider_calls=calls, failed_jobs=failed, false_approvals=false)
    for name, limit in policy["limits"].items():
        if values[name] > limit:
            blocks.add(name)
    if mode == "warm" and not metrics["cache_hits"]["hits"]:
        blocks.add("no_warm_hits")
    if mode == "cold" and metrics["cache_hits"]["hits"]:
        raise ValueError("Contaminated cold ledger")
    times = sorted(r["ms"] for r in rows)
    if not all(isfinite(t) and t >= 0 for t in times):
        raise ValueError("Invalid latency")
    return dict(
        metrics=metrics,
        blocks=sorted(blocks),
        losses=losses,
        cases=cases,
        provider_calls=calls,
        calls_avoided_vs_live=None,
        provider_usd_per_invoice=0 if calls == 0 else None,
        latency_ms={
            "median": round(median(times), 2),
            "p95": round(times[ceil(0.95 * n) - 1], 2),
        },
    )


def compare(measured, reference, suite):
    key, policy, gold, pdfs, _ = suite
    modes = set(policy["modes"])
    if (
        measured["manifest"] != key
        or reference["manifest"] != key
        or set(measured["runs"]) != modes
        or set(reference["runs"]) != modes
        or reference["candidate"] != "local"
        or policy["allow_lost_correct_answers"] is not False
    ):
        raise ValueError("Evaluation inputs, policy or reference changed")
    runs = {}
    for mode, rows in measured["runs"].items():
        if [row["digest"] for row in rows] != [digest(raw) for raw in pdfs]:
            raise ValueError("Missing, substituted or reordered PDFs")
        runs[mode] = score(rows, gold, policy, reference["runs"][mode], mode)
    return {
        "suite": policy["suite"],
        "manifest": key,
        "candidate": measured["candidate"],
        "scope": "offline-local-only",
        "promotable": all(not run["blocks"] for run in runs.values()),
        "runs": runs,
    }
