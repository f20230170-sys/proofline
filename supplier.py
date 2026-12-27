"""Supplier resolution is workspace-local and independent of PO fit and model scores."""

import re
from dataclasses import dataclass


def tax_token(raw):
    """Opaque synthetic register key. Keep hyphens and leading zeroes significant."""
    if raw.isascii() and re.fullmatch(
        r"(?=.{6,32}$)[A-Za-z0-9]+(?:-[A-Za-z0-9]+)*", raw
    ):
        return raw.upper()
    return ""


def words(name):
    return re.findall(r"[^\W_]+", name.casefold())


def abbreviated(short, full):
    """Ordered whole tokens or substantial prefixes. Never drop a model/number."""
    if not short or len(short) != len(full) or short[0] != full[0] or len(short) < 2:
        return False
    return all(
        a == b or (a.isalpha() and b.isalpha() and len(a) >= 3 and b.startswith(a))
        for a, b in zip(short[1:], full[1:])
    )


@dataclass(frozen=True)
class Identity:
    vendor_id: str = ""
    reason: str = ""
    conflict: str = ""

    @property
    def valid(self):
        return bool(self.vendor_id) and not self.conflict


def resolve(ex, rows):
    data = ex["data"]
    sources = ex.get("sources", {})
    vendors = {r["vendor_id"]: r for r in rows}
    submitted = words(data["name"])
    exact = [
        v for v, r in vendors.items() if submitted and words(r["vendor"]) == submitted
    ]
    candidates = exact or [
        v for v, r in vendors.items() if abbreviated(submitted, words(r["vendor"]))
    ]
    if len(candidates) != 1:
        return Identity(
            reason="Ambiguous supplier name" if candidates else "Unknown supplier"
        )
    key = candidates[0]
    entry = vendors[key]
    if entry["status"] != "Approved":
        return Identity(reason="Supplier is not approved")
    tax = entry.get("tax_id", "")
    original_tax = sources.get("tax_id", {}).get("raw", "")
    source_code = sources.get("vendor", {}).get("raw", "")

    claimed = data.get("tax_id", "")
    # Both readings must agree with the live register. Do not trust a corrected
    # or suggested tax ID in place of a contradictory token on the source.
    if original_tax or claimed:
        if not tax:
            return Identity(
                conflict="Supplier tax ID cannot be verified • missing in register"
            )
        if (
            not original_tax
            or tax_token(original_tax) != tax
            or tax_token(claimed) != tax
        ):
            return Identity(
                conflict="Supplier tax ID conflict • compare original PDF with register"
            )
        if source_code and source_code != key:
            return Identity(
                conflict="Source vendor code conflicts with supplier tax ID"
            )
    if data["vendor"] and data["vendor"] != key:
        return Identity(reason="Supplier name and vendor ID disagree")
    # Corrections cannot turn an unsupported short name into a supported one by
    # copying the supplier's legal name and code from the chosen order.
    source_name = words(sources.get("name", {}).get("raw", ""))
    registered = words(entry["vendor"])
    source_short = source_name != registered and abbreviated(source_name, registered)
    if source_code in vendors and source_code != key:
        return Identity(conflict="Source vendor ID belongs to another supplier")
    if not exact or source_short:
        # A reviewer/model cannot supply the sole missing corroborator.
        id_match = source_code == data["vendor"] == key
        if not (id_match or original_tax):
            return Identity(
                reason="Abbreviated supplier requires a matching vendor or tax ID"
            )
        return Identity(
            key,
            "Unique abbreviation + verified " + ("vendor ID" if id_match else "tax ID"),
        )
    return Identity(
        key, "Exact registered name" + (" + verified tax ID" if claimed else "")
    )


def same_supplier(history, vendor_key, registered_name):
    # Old jobs predate vendor_key. Keep their business-key protection on upgrade.
    if history.get("vendor_key"):
        return history["vendor_key"] == vendor_key
    return history.get("vendor") == vendor_key or words(history["name"]) == words(
        registered_name
    )
