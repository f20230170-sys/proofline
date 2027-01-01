"""Add stable AP control references to evidence inside the decision transaction.

Preserve line-level observations and persist one result per deterministic rule.
Multiple lines can trigger the same control; some controls need several observations.
"""

from collections import defaultdict
from typing import NamedTuple

RULES = {
    "Source evidence": ("R01", "PDF / extraction"),
    "Invoice number": ("R02", "Invoice • number"),
    "Invoice date": ("R03", "Invoice • date"),
    "Payable total": ("R04", "Invoice • total"),
    "Supplier identifiers": ("R06", "Invoice vendor / tax ID and supplier register"),
    "Vendor identity": ("R05", "Approved supplier register"),
    "Exact duplicate": ("R07", "Previously approved PDFs"),
    "Duplicate & revision": ("R08", "Supplier invoice history"),
    "Potential duplicate": ("R09", "Approved business identifiers"),
    "PO status": ("R11", "PO register • order status"),
    "Order supplier": ("R12", "Order and approved vendor register"),
    "Purchase order": ("R10", "Procurement register"),
    "Currency": ("R13", "Invoice and purchase order"),
    "Product identity": ("R14", "Invoice items and PO lines"),
    "Available quantity": ("R15", "Live PO line"),
    "Unit price": ("R16", "Invoice, PO and tolerance policy"),
    "Line arithmetic": ("R17", "Invoice items"),
    "Net subtotal": ("R18", "Line totals and tax basis"),
    "Tax and gross": ("R19", "Invoice tax summary"),
    "Remaining line balance": ("R23", "Live PO line"),
    "Remaining PO balance": ("R23", "Live PO balance"),
    "Allocation reconciliation": ("R25", "Matched components and invoice net"),
    "Historical amount": ("R26", "Previously approved amounts"),
    "Approval authority": ("R27", "Demo authority threshold"),
    "Transactional recheck": ("R30", "Allocation transaction"),
}


class Rule(NamedTuple):
    title: str
    source: str
    expected: str
    fields: str = ""
    prerequisites: str = ""
    units: str = "condition"
    version: str = "1.0"


# Prerequisites describe which missing facts prevent a *complete* evaluation.
# A known failure on one line is never hidden by a hold on another.
CATALOG = {
    "R01": Rule(
        "Document validity",
        "PDF / extraction",
        "Readable invoice with supported source evidence",
    ),
    "R02": Rule(
        "Invoice number",
        "Invoice header",
        "Non-empty normalized business key",
        "number",
    ),
    "R03": Rule(
        "Invoice date",
        "Invoice header",
        "Valid ISO calendar date",
        "date",
        units="date",
    ),
    "R04": Rule(
        "Payable amount",
        "Invoice header",
        "Positive payable in declared currency",
        "total currency",
    ),
    "R05": Rule(
        "Approved vendor", "Supplier register", "One approved supplier", "name vendor"
    ),
    "R06": Rule(
        "Supplier identifiers",
        "Source and supplier register",
        "Printed and submitted identifiers corroborate the supplier",
        "vendor name tax_id",
        "R05",
    ),
    "R07": Rule(
        "Exact PDF duplicate",
        "Workspace approved files",
        "No approved file with the same digest",
        units="matches",
    ),
    "R08": Rule(
        "Business duplicate",
        "Supplier invoice history",
        "No live invoice with this normalized key",
        "number vendor",
        "R02 R05",
        "matches",
    ),
    "R09": Rule(
        "Lookalike number",
        "Approved supplier history",
        "No lookalike number for the same date, currency and total",
        "number date currency total",
        "R08",
        "matches",
    ),
    "R10": Rule(
        "Order selection",
        "Source, register and locked lookup",
        "One supported order per line",
        "po items.*.po",
        "R02 R05 R06 R08",
    ),
    "R11": Rule(
        "Order status", "Locked PO register", "Open orders only", "po items.*.po", "R10"
    ),
    "R12": Rule(
        "Order supplier",
        "Locked PO register",
        "Same supplier on every order",
        "vendor po items.*.po",
        "R05 R10",
    ),
    "R13": Rule(
        "Currency",
        "Invoice and order register",
        "Supported currency shared by every order",
        "currency",
        "R10",
    ),
    "R14": Rule(
        "Product identity",
        "Items and order register",
        "Unique supported products or explicit components",
        "items.*.sku items.*.description",
        "R10 R12",
    ),
    "R15": Rule(
        "Available quantity",
        "Live PO lines",
        "One positive claim within available units",
        "items.*.qty",
        "R14",
        "units",
    ),
    "R16": Rule(
        "Price variance",
        "PO prices and policy",
        "Within tolerance; exact component sum for bundles",
        "items.*.price",
        "R14",
    ),
    "R17": Rule(
        "Line arithmetic",
        "Invoice lines",
        "Positive quantity times price equals net",
        "items.*.qty items.*.price items.*.net",
    ),
    "R18": Rule(
        "Subtotal",
        "Invoice lines and tax basis",
        "Sum of positive line amounts equals net",
        "items.*.net subtotal inclusive total",
    ),
    "R19": Rule(
        "Tax",
        "Invoice tax summary",
        "Declared tax equals tax on net under a single basis",
        "inclusive rate tax subtotal total",
    ),
    "R20": Rule("Discount", "Original document", "No unreconciled invoice discount"),
    "R21": Rule("Other charges", "Original document", "No unallocated extra charges"),
    "R22": Rule(
        "Gross total",
        "Invoice totals",
        "Payable equals net plus reconciled tax",
        "total tax subtotal inclusive",
    ),
    "R23": Rule(
        "Outstanding net",
        "PO and line balances",
        "Positive net within each line and order limit",
        "items.*.net po",
        "R10 R12 R14",
    ),
    "R24": Rule(
        "Cumulative units",
        "Authorised units and remaining quantity",
        "Prior usage plus all requested units within order quantity",
        "items.*.qty items.*.sku",
        "R14",
        "units",
    ),
    "R25": Rule(
        "Bundle allocation",
        "Matched components and invoice net",
        "Each component matched and allocated exactly once",
        "items.*.sku items.*.net subtotal",
        "R14 R18",
    ),
    "R26": Rule(
        "Historical anomaly",
        "Approved supplier amounts in invoice currency",
        "Within historical range or independently confirmed",
        "total currency",
        "R05",
    ),
    "R27": Rule(
        "Approval authority",
        "Gross amount and reviewer permissions",
        "Automatic threshold or independent authorised sign-off",
        "total currency",
        "R04",
    ),
    "R28": Rule(
        "Payment change", "Original document", "No unresolved payment-detail change"
    ),
    "R29": Rule(
        "Revision consistency",
        "Supplier and decision history",
        "New key or explicit link to a rejected predecessor with no active version",
        "number replaces vendor",
        "R02 R05",
    ),
    "R30": Rule(
        "Transactional recheck",
        "Locked ledger, claims and receipts",
        "Every allocation reconciles and posts atomically",
        "po items.*.po items.*.sku",
        " ".join(f"R{i:02}" for i in range(1, 30)),
        version="posting-v3",
    ),
}
# A line match can succeed on a subset. Those observations are evidence, but
# never a pass for the full invoice if another product could not be resolved.
REQUIRES_ALL_LINES = {"R15", "R16", "R23", "R24"}
REQUIRES_ALL_ORDERS = {"R11", "R12", "R13"}


def complete_coverage(code, blocked):
    if code in REQUIRES_ALL_LINES:
        return "R14" not in blocked
    if code in REQUIRES_ALL_ORDERS:
        return "R10" not in blocked
    return True


def locations(spec, sources):
    """Pointers to original pages, never duplicate raw lines or attach a guessed box."""
    for pattern in spec.fields.split():
        prefix, _, suffix = pattern.partition("*")
        for field, source in sources.items():
            if field == pattern or (
                suffix and field.startswith(prefix) and field.endswith(suffix)
            ):
                yield dict(
                    field=field,
                    page=source.get("page"),
                    box=source.get("box"),
                    method=source.get("method"),
                )


def rule_id(check):
    return check.get("rule") or RULES[check["label"]][0]


def prerequisites_for_posting(record):
    """Only the cold-start history screen can be inapplicable on an approval."""
    required = set(CATALOG) - {"R30"}
    count = record["amount_baseline"]["samples"]
    if 0 <= count < 5 and record.get("vendor_key"):
        required.remove("R26")
    return required


def check_candidate(record):
    """Before debiting, fail closed on missing observations or any failed veto."""
    if record["status"] != "APPROVED":
        return
    facts = record["checks"]
    missing = prerequisites_for_posting(record) - {rule_id(c) for c in facts}
    if missing or not all(c["ok"] for c in facts):
        record.update(
            status="REVIEW",
            alloc=[],
            reason="Validation incomplete • verify mandatory evidence"
            + (": " + ", ".join(sorted(missing)) if missing else ""),
        )


def stamp_checks(record, evaluated_at):
    """Persist the actual locked evaluation. Never reconstruct old evidence on reads."""
    groups = defaultdict(list)
    for index, check in enumerate(record["checks"]):
        rule, origin = RULES.get(check["label"], (None, None))
        code = check.setdefault("rule", rule)
        spec = CATALOG[code]  # Unregistered control? Abort the transaction.
        check.setdefault("source", origin or spec.source)
        check.setdefault("expected", spec.expected)
        check.setdefault("actual", check["detail"])
        check["units"] = check.get("units") or spec.units
        check.update(
            outcome="PASS" if check["ok"] else "FAIL",
            policy_version=record["version"],
            rule_version=spec.version,
            evaluated_at=evaluated_at,
        )
        groups[code].append(index)

    mandatory = prerequisites_for_posting(record) | {"R30"}
    results = {}
    sources = record["ex"].get("sources", {})
    # The OCR/PDF pointers always refer to the submitted document. A correction
    # is a separate fact, not text or coordinates invented for the original.
    evidence = {k: list(locations(spec, sources)) for k, spec in CATALOG.items()}
    data = record["ex"]["data"]
    for refs in evidence.values():
        for pointer in refs:
            path = pointer["field"]
            value = data
            for part in path.split("."):
                if isinstance(value, dict):
                    value = value.get(part)
                elif (
                    isinstance(value, list)
                    and part.isdigit()
                    and int(part) < len(value)
                ):
                    value = value[int(part)]
                else:
                    value = None
                    break
            if "value" in sources[path]:
                pointer["differs_from_reading"] = value != sources[path]["value"]
    pages = [p.get("page") for p in record["ex"].get("pages", []) if p.get("page")]
    for code, spec in CATALOG.items():
        indices = groups[code]
        facts = [record["checks"][i] for i in indices]
        failed = [c for c in facts if not c["ok"]]
        deps = spec.prerequisites.split()
        blocked = [
            k
            for k in deps
            if results[k]["outcome"] != "PASS"
            and not (k not in mandatory and results[k]["outcome"] == "SKIPPED")
        ]
        reason = None
        if failed:
            outcome = "FAIL"
            detail = " · ".join(dict.fromkeys(c["detail"] for c in failed))
        elif code == "R30" and record["status"] != "APPROVED":
            # A clean balance comparison alone is not proof of a committed debit.
            outcome = "SKIPPED"
            reason = (
                "No posting attempted: "
                + record["status"]
                + (". Held by " + ", ".join(blocked) if blocked else "")
            )
            detail = reason
        elif facts and complete_coverage(code, blocked):
            outcome = "PASS"
            detail = " · ".join(dict.fromkeys(c["detail"] for c in facts))
        else:
            outcome = "SKIPPED"
            reason = record.get("skips", {}).get(code)
            if not reason:
                reason = (
                    "Prerequisite not met: " + ", ".join(blocked)
                    if blocked
                    else "Evaluation stopped before this check: " + record["status"]
                )
            detail = reason

        def values(key, default):
            if outcome == "SKIPPED":
                return default
            return facts[0][key] if len(facts) == 1 else [c[key] for c in facts]

        units = {c["units"] for c in facts if c["units"]}
        results[code] = dict(
            rule=code,
            title=spec.title,
            rule_version=spec.version,
            policy_version=record["version"],
            evaluated_at=evaluated_at,
            depends_on=deps,
            outcome=outcome,
            reason=detail,
            skip_reason=reason,
            mandatory=code in mandatory,
            unmet_dependencies=blocked,
            source=spec.source,
            sources=list(dict.fromkeys(c["source"] for c in facts)) or [spec.source],
            actual=values("actual", None),
            expected=values("expected", spec.expected),
            units=next(iter(units))
            if len(units) == 1
            else "per observation"
            if units
            else spec.units,
            evidence=evidence[code],
            scanned_pages=pages if code in {"R01", "R20", "R21", "R28"} else [],
            observations=indices,
        )
    record["validation"] = list(results.values())
    if record["status"] == "APPROVED":
        if not any(
            c["label"] == "Transactional recheck"
            and c.get("rule") == "R30"
            and c["ok"]
            and c.get("actual") == c.get("expected") == len(record["alloc"]) > 0
            for c in record["checks"]
        ):
            raise ValueError("Missing posting confirmation; roll back approval")
        required = mandatory
        if any(results[k]["outcome"] != "PASS" for k in required) or any(
            r["outcome"] == "FAIL" for r in results.values()
        ):
            raise ValueError("Incomplete approval evidence; roll back posting")
