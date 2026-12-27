"""Add stable AP control references to evidence inside the decision transaction.

A check is an observation, not a claim that a whole control has been implemented.
Multiple lines can trigger the same control; some controls need several observations.
"""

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


def stamp_checks(record, evaluated_at):
    """Stamp once at decision time, before persisting the invoice and outbox."""
    for check in record["checks"]:
        rule, origin = RULES.get(check["label"], (None, "Invoice"))
        if rule:
            check.setdefault("rule", rule)
        check.setdefault("source", origin)
        check.update(
            outcome="PASS" if check["ok"] else "FAIL",
            policy_version=record["version"],
            evaluated_at=evaluated_at,
        )
