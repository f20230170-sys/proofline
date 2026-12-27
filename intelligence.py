"""Advisory retrieval and reporting. Never changes financial authority."""

import os
import statistics
from datetime import date, timedelta
from decimal import Decimal
from functools import lru_cache

from rapidfuzz.fuzz import token_set_ratio

from rules import norm, num

POLICIES = [
    (
        "AP-01 §1",
        "Purchase order",
        "Confirm an open order for this supplier. Request a PO reference if several candidates remain.",
    ),
    (
        "AP-01 §2",
        "Remaining PO balance",
        "Obtain a documented PO amendment before increasing the available balance.",
    ),
    (
        "AP-01 §3",
        "Product identity",
        "Request an itemised breakdown. For a kit, verify each component against the approved order.",
    ),
    (
        "AP-01 §4",
        "Unit price",
        "Compare the discrepancy to the active price rule. Ask for a corrected invoice or an amended order.",
    ),
    (
        "AP-01 §5",
        "Duplicate & revision",
        "Request an explicit revision reference. Check the original was rejected before reprocessing.",
    ),
    (
        "AP-01 §6",
        "Invoice date",
        "Request a dated copy from the supplier. Do not infer an invoice date from an email.",
    ),
    (
        "AP-01 §7",
        "Source evidence",
        "Validate every extracted value against the original PDF before rechecking.",
    ),
    (
        "AP-01 §8",
        "Tax and gross",
        "Confirm whether tax is included. Request tax breakdown if the totals conflict.",
    ),
    (
        "AP-01 §9",
        "Available quantity",
        "Compare prior allocations with quantities authorised on the PO.",
    ),
]


@lru_cache(maxsize=1)
def encoder():
    from sentence_transformers import SentenceTransformer

    return SentenceTransformer(
        os.getenv("EMBED_MODEL", "sentence-transformers/all-MiniLM-L6-v2"), device="cpu"
    )


def rank(c, pg, d, candidates, org):
    if not candidates or os.getenv("EMBEDDINGS") != "1":
        return candidates
    query = " ".join(i["description"] for i in d["items"])
    vectors = encoder().encode(
        [query] + [r["description"] for r in candidates], normalize_embeddings=True
    )
    if pg:
        from sqlalchemy import text

        c.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
        c.execute(
            text(
                "CREATE TABLE IF NOT EXISTS company_vectors (org text not null references organisations(id), label text not null, embedding vector, primary key(org,label))"
            )
        )
        for k, r in enumerate(candidates):
            c.execute(
                text(
                    "INSERT INTO company_vectors values (:org,:n,cast(:v as vector)) ON CONFLICT(org,label) DO UPDATE SET embedding=excluded.embedding"
                ),
                {"org": org, "n": r["description"], "v": str(vectors[k + 1].tolist())},
            )
            r["cosine"] = round(
                c.execute(
                    text(
                        "SELECT 1 - (embedding <=> cast(:v as vector)) FROM company_vectors where org=:org and label=:n"
                    ),
                    {"org": org, "n": r["description"], "v": str(vectors[0].tolist())},
                ).scalar(),
                4,
            )
    else:
        for k, r in enumerate(candidates):
            r["cosine"] = round(float(vectors[k + 1] @ vectors[0]), 4)
    return sorted(candidates, key=lambda r: -r["cosine"])


def insights(ex, decision, hist):
    d = ex["data"]
    alerts = []
    guidance = []
    terms = {}
    previous = [
        float(num(h["total"]))
        for h in hist
        if (
            h["vendor_key"] == decision["vendor_key"]
            if h.get("vendor_key") and decision.get("vendor_key")
            else norm(h["name"]) == norm(d["name"])
        )
        and h["status"] == "APPROVED"
        and h["currency"] == d["currency"]
    ]
    if len(previous) >= 5:
        median = statistics.median(previous)
        mad = statistics.median(abs(v - median) for v in previous)
        if abs(float(num(d["total"])) - median) > max(4 * mad, median * 0.5):
            alerts.append("Amount outside historical range")
    if not d["po"] and not any(i.get("po") for i in d.get("items", [])):
        alerts.append("Missing explicit PO")
    if any(
        "duplicate" in c["label"].lower() and not c["ok"] for c in decision["checks"]
    ):
        alerts.append("Duplicate or revision")
    if ex["errors"]:
        alerts.append("Verify extraction")
    for ch in decision["checks"]:
        if not ch["ok"]:
            best = max(POLICIES, key=lambda p: token_set_ratio(ch["label"], p[1]))
            if best[1] == ch["label"] and best not in guidance:
                guidance.append(best)
    if d["terms"] == "2/10 Net 30":
        try:
            day = date.fromisoformat(d["date"])
            terms = {
                "due": str(day + timedelta(days=30)),
                "deadline": str(day + timedelta(days=10)),
                "potential": str(round(num(d["total"]) * Decimal(".02"), 2)),
            }
        except ValueError:
            pass
    return dict(
        alerts=alerts,
        priority=min(
            100, len(alerts) * 20 + 10 * sum(not c["ok"] for c in decision["checks"])
        ),
        guidance=guidance,
        terms=terms,
    )
