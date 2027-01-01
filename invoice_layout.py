"""Deterministic source reading. A plausible column order is not a verified template."""

import re
from decimal import Decimal

from page_reader import MAX_TEXT, source_for

# Decimal point and comma grouping are contractual for these currencies only.
# Neither decimal commas nor space grouping are silently converted.
GROUPED = re.compile(
    r"[+-]?(?:[1-9][0-9]{0,2}(?:,[0-9]{3})+|[1-9][0-9]?(?:,[0-9]{2})+,[0-9]{3})(?:\.[0-9]{1,4})?"
)
PLAIN = re.compile(r"[+-]?[0-9]{1,12}(?:\.[0-9]{1,4})?")
AMOUNTS = {"subtotal", "total", "tax", "price", "net", "qty"}
ALIASES = {
    "supplier id": "vendor",
    "vendor tax id": "tax_id",
    "supplier tax id": "tax_id",
    "tax id": "tax_id",
    "gstin": "tax_id",
    "vendor gstin": "tax_id",
    "supplier gstin": "tax_id",
    "supplier": "name",
    "invoice reference": "number",
    "invoice number": "number",
    "issued": "date",
    "date of issue": "date",
    "purchase order": "po",
    "po number": "po",
    "net amount": "subtotal",
    "gst rate": "rate",
    "gst amount": "tax",
    "grand total": "total",
    "amount due": "total",
    "invoice total": "total",
}
COLUMNS = {
    "po": "po",
    "purchase order": "po",
    "po number": "po",
    "sku": "sku",
    "product code": "sku",
    "description": "description",
    "qty": "qty",
    "quantity": "qty",
    "unit price": "price",
    "unitprice": "price",
    "net": "net",
    "line net": "net",
    "net amount": "net",
}
USUAL = ["sku", "description", "qty", "price", "net"]


def amount(raw, currency):
    """Validate grouping *before* removing separators. Keep the full decimal scale."""
    raw = raw.strip()
    if "," in raw:
        if currency not in {"INR", "USD", "GBP"} or not GROUPED.fullmatch(raw):
            raise ValueError("Ambiguous digit grouping")
        if currency != "INR" and any(
            len(g) != 3 for g in raw.split(".")[0].split(",")[1:]
        ):
            raise ValueError("Unsupported digit grouping for currency")
        raw = raw.replace(",", "")
    if not PLAIN.fullmatch(raw):
        raise ValueError("Unsupported sign, scale or separator")
    return Decimal(raw)


def _cells(line, offset):
    for m in re.finditer(r"[^|]+", line[offset:]):
        raw = m[0].strip()
        yield raw, offset + m.start() + len(m[0]) - len(m[0].lstrip())


def layout(pages, labels):
    """Read labelled headers and delimited items; unknown layouts never auto-post."""
    lookup = {label.casefold(): field for field, label in labels.items()}
    data = dict.fromkeys(labels, "")
    data["items"] = []
    sources = {}
    issues = []
    varied = False
    table = False
    seen = set()
    for page in pages:
        columns = None
        written = 0
        rows = page.pop("_rows", None)
        if rows is None:
            rows = ({"line": s} for s in page["text"].splitlines())
        for row in rows:
            line = row["line"]
            written += len(line) + 1
            if written > MAX_TEXT + 1:
                break
            label, sep, value = line.partition(":")
            norm = label.strip().casefold()
            key = lookup.get(norm) or ALIASES.get(norm)
            if sep and key:
                # These are recognised identity labels, not an inferred new layout.
                varied |= norm not in lookup and key != "tax_id"
                raw = value.strip()
                if key in seen and sources.get(key, {}).get("raw", "") != raw:
                    issues.append("Conflicting " + labels[key])
                if key not in seen or (raw and not data[key]):
                    data[key] = raw
                    sources[key] = source_for(
                        page, row, raw, len(line) - len(value.lstrip())
                    )
                seen.add(key)
                continue
            # Unknown payable or banking labels are not harmless decoration.
            if sep and re.search(
                r"\b(?:total|amount|due|payable|balance|bank)\b", norm
            ):
                varied = True
                issues.append("Unknown amount or payment label • verify the original")
            # Map by explicit column labels. Never zip against a stale order
            # after seeing an invalid header or crossing a page boundary.
            if "/" in line or "|" in line:
                header = [
                    COLUMNS.get(s.strip().casefold()) for s in re.split(r"[/|]", line)
                ]
                if norm != "item" and len(set(header) - {None}) >= 2:
                    columns = (
                        header
                        if len(header) == len(set(header))
                        and set(header) in (set(USUAL), {*USUAL, "po"})
                        else None
                    )
                    table = True
                    if not columns:
                        issues.append("Unrecognised item columns; verify layout")
                    varied |= columns not in (USUAL, ["po", *USUAL])
                    continue
            prefix = sep and norm == "item"
            if not prefix and "|" not in line:
                continue
            cells = list(_cells(line, line.find(":") + 1 if prefix else 0))
            if (
                not columns
                or len(cells) != len(columns)
                or line.count("|") != len(columns) - 1
            ):
                issues.append("Unreadable item or missing column labels")
                continue
            varied |= not prefix
            item = {}
            for column, (raw, start) in zip(columns, cells):
                path = f"items.{len(data['items'])}.{column}"
                sources[path] = source_for(page, row, raw, start)
                item[column] = raw
            data["items"].append(item)

    text = "\n".join(p["text"] for p in pages)
    if (
        varied
        or not table
        or not re.search(r"\bsupplier\b", text, re.I)
        or not re.search(r"\binvoice\b", text, re.I)
    ):
        issues.append("Unrecognised layout • verify labels and column order")
        varied = True
    for key in ("number", "date", "total", "name"):
        if not data[key]:
            issues.append("Missing " + labels[key])
    for path, source in sources.items():
        raw = source["raw"]
        name = path.split(".")[-1]
        obj = (
            data["items"][int(path.split(".")[1])]
            if path.startswith("items.")
            else data
        )
        if name in ("inclusive", "rate"):
            obj[name] = raw.removesuffix("%").strip()
        if name in AMOUNTS and not raw:
            issues.append("Missing " + path)
        if name in AMOUNTS and raw:
            try:
                obj[name] = format(amount(raw, data["currency"]), "f")
                if obj[name].startswith("-"):
                    issues.append("Negative " + path + " • verify source sign")
            except ValueError:
                obj[name] = ""
                issues.append(
                    "Ambiguous or malformed " + path + " • verify separators and scale"
                )
        source["value"] = obj[name]
    return data, sources, list(dict.fromkeys(issues)), varied


def uncertain(path, source):
    """The verifier and model gate must agree on which OCR fields need a check."""
    if source["method"] != "OCR" or path == "terms":
        return False
    score = source.get("confidence")
    # A supplier code has a separate register/name check. A blurred token is
    # never reliable, including when the engine omitted its word scores.
    floor = 50 if path == "vendor" else 75
    return source.get("soft", False) or (score is not None and score < floor)


def scan_warnings(pages, sources, fields):
    """Only trust local OCR with readable identity and payment evidence."""
    for page in pages:
        if page["method"] != "OCR":
            continue
        warnings = page.setdefault("warnings", [])
        if len(pages) == 1:
            for k in ("number", "total"):
                if not sources.get(k, {}).get("raw"):
                    warnings.append(
                        "OCR missing "
                        + ("invoice number" if k == "number" else "total amount")
                    )
            if not any(k.startswith("items.") for k in sources):
                warnings.append("OCR item table unclear")
        for k, src in sources.items():
            if src["page"] != page["page"] or k == "terms":
                continue
            if uncertain(k, src):
                field = {"number": "invoice number", "total": "total amount"}.get(
                    k, fields.get(k, k)
                )
                reason = "blurred digits" if src["soft"] else "low word confidence"
                warnings.append(f"OCR {field} • {reason}; check the original")
