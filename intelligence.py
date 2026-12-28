"""Advisory retrieval and reporting. Never changes financial authority."""

import os
import statistics

from sqlalchemy import text

from rules import eligible, norm, num
from semantic import scores, worker


def encoder():
    return worker


def rank(c, pg, d, options, org):
    """Compare the full eligible vocabulary, never just the fuzzy top five."""
    if not options or os.getenv("EMBEDDINGS") != "1":
        return options
    query = " ".join(i["description"] for i in d["items"])
    similarity, backend = scores(
        c, org, "po", query, [r["description"] for r in options], encoder()
    )
    return [
        dict(o, cosine=similarity[o["description"]], backend=backend)
        if o["description"] in similarity
        else o
        for o in options
    ]


def pool(c, org, vendor, d, options):
    """Intersect the scoped SQL projection with the live register, including text."""
    query = text("""select l.po,l.sku,l.description,l.qty_left
        from po_orders h join po_lines l on l.po=h.po and l.org=h.org
        where h.org=:org and h.vendor_id=:vendor and h.currency=:currency
        and h.po_status='Open' and h.status='Approved' order by l.ref""")
    from rules import capacity

    keys = {
        (po, sku, body)
        for po, sku, body, left in c.execute(
            query, dict(org=org, vendor=vendor, currency=d["currency"])
        )
        if capacity(left) > 0
    }
    return [p for p in options if (p["po"], p["sku"], p["description"]) in keys]


def fuse(d, rows):
    """Reciprocal rank fusion, with deterministic identity ahead of any score."""

    def identity(row):
        return row["po"], row["sku"]

    def positions(key):
        ordered = sorted(
            (row for row in rows if key in row), key=lambda r: (-r[key], identity(r))
        )
        # Equal evidence gets equal credit even if SQL order changes.
        return {r[key]: i for i, r in reversed(list(enumerate(ordered, 1)))}

    lexical = positions("score")
    dense = positions("cosine")
    result = []
    for row in rows:
        score = 1 / (60 + lexical[row["score"]])
        if "cosine" in row:
            score += 1 / (60 + dense[row["cosine"]])
        result.append(
            dict(
                row,
                exact=any(eligible(i, row) for i in d["items"]),
                fusion=round(score, 8),
            )
        )
    ordered = sorted(
        result,
        key=lambda r: (
            not r["exact"],
            -r["fusion"],
            -r.get("cosine", -2),
            -r["score"],
            identity(r),
        ),
    )
    shortlist = ordered[:5]
    # A high-cosine synonym can rank last lexically, especially with repeated
    # fuzzy ties. Reserve one non-exact slot without removing a literal match.
    if dense and not shortlist[-1]["exact"]:
        top = max(dense)
        leaders = [row for row in ordered if row.get("cosine") == top]
        if top >= 0.70 and len(leaders) == 1 and leaders[0] not in shortlist:
            shortlist[-1] = leaders[0]
    return shortlist


def promote(rows, advice):
    """Promote only within the same exact tier; interpret indices before display sorting."""

    def key(row):
        chosen = bool(
            advice and (row["po"], row["sku"]) == (advice["po"], advice["sku"])
        )
        return not row["exact"], not chosen

    return sorted(rows, key=key)


def insights(ex, decision, hist):
    d = ex["data"]
    alerts = []
    guidance = []
    previous = [
        num(h["total"])
        for h in hist
        if (
            h["vendor_key"] == decision["vendor_key"]
            if h.get("vendor_key") and decision.get("vendor_key")
            else norm(h["name"]) == norm(d["name"])
        )
        and h["status"] == "APPROVED"
        and h["currency"] == d["currency"]
    ]
    baseline = dict(samples=len(previous))
    if len(previous) >= 5:
        median = statistics.median(previous)
        mad = statistics.median(abs(v - median) for v in previous)
        bound = max(4 * mad, median / 2)
        baseline.update(median=str(median), mad=str(mad), deviation_limit=str(bound))
        baseline["flagged"] = abs(num(d["total"]) - median) > bound
        if baseline["flagged"]:
            alerts.append("Amount outside historical range")
    if not d["po"] and not any(i.get("po") for i in d.get("items", [])):
        alerts.append("Missing explicit PO")
    if any(
        "duplicate" in c["label"].lower() and not c["ok"] for c in decision["checks"]
    ):
        alerts.append("Duplicate or revision")
    if ex["errors"]:
        alerts.append("Verify extraction")
    return dict(
        alerts=alerts,
        amount_baseline=baseline,
        priority=min(
            100, len(alerts) * 20 + 10 * sum(not c["ok"] for c in decision["checks"])
        ),
        guidance=guidance,
    )
