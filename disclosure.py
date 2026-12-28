"""Outbound projections. Do not filter a serialised job, prompt or arbitrary field dictionary."""

import json
import os
import re

from rapidfuzz.fuzz import token_sort_ratio

# Numeric and date evidence can be compared without sending a company's identity,
# address, references, payment directions, item prose or page image.
LABELS = {
    "invoice date": "date",
    "bill date": "date",
    "date of issue": "date",
    "issued": "date",
    "currency": "currency",
    "subtotal": "subtotal",
    "net amount": "subtotal",
    "tax": "tax",
    "gst amount": "tax",
    "tax rate": "rate",
    "gst rate": "rate",
    "tax inclusive": "inclusive",
    "total": "total",
    "grand total": "total",
    "invoice total": "total",
    "amount due": "total",
}
AMOUNT = re.compile(r"[+-]?[0-9]{1,12}(?:\.[0-9]{1,4})?")
DATE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")
CURRENCIES = frozenset(("INR", "GBP", "USD", "EUR", "JPY", "KWD"))


def printed_values(text):
    """Whole labelled values only. No substring recovery from arbitrary notes."""
    cells = []
    for line in text.splitlines():
        name, colon, value = line.partition(":")
        field = LABELS.get(name.strip().casefold())
        if not field or not colon:
            continue
        value = value.strip()
        if field == "date":
            valid = DATE.fullmatch(value)
        elif field == "currency":
            valid = value in CURRENCIES
        elif field in ("rate", "inclusive"):
            valid = AMOUNT.fullmatch(value.removesuffix("%"))
        else:
            valid = AMOUNT.fullmatch(value)
        if valid:
            cells.append([field, value])
        if len(cells) >= 32:
            break
    return json.dumps(cells, separators=(",", ":"))


def advisory(suggest, data, rows, calls, *, presorted=False):
    """Send only shared product-token aliases. Restore local rows before ranking and rules.

    Preserve the candidate-to-index correspondence of the actual advisory request.
    Never replace names in the signed register, embedding input or invoice evidence.
    """

    if not os.getenv("TYPESAFE_API_KEY"):
        return suggest(data, rows, calls)
    tokens = {}

    def alias(description):
        words = re.findall(r"[a-z0-9]+", description.casefold()[:300])
        return " ".join(
            tokens.setdefault(word, f"t{len(tokens):04d}") for word in words[:32]
        )

    query = {
        "items": [{"description": alias(i["description"])} for i in data["items"][:10]]
    }
    # Select using the original local vocabulary before aliasing. Alias similarity
    # cannot stand in for a fuzzy score or remove a real candidate from the five.
    text = " ".join(i["description"] for i in data["items"]).lower()
    shortlist = sorted(
        [
            dict(
                po=row["po"],
                sku=row["sku"],
                description=row["description"],
                score=round(token_sort_ratio(text, row["description"].lower())),
            )
            for row in rows
        ],
        key=lambda item: -item["score"],
    )[:5]
    if presorted:
        shortlist = rows[:5]
    candidates = [
        {"po": n, "sku": n, "description": alias(row["description"])}
        for n, row in enumerate(shortlist)
    ]
    supplied = suggest(query, candidates, calls)
    return [shortlist[item["po"]] for item in supplied]
