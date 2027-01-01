"""Locked differential PO selection. SQL can veto a mismatch, never grant a debit."""

import os
from collections import defaultdict
from dataclasses import dataclass
from decimal import Decimal
from time import perf_counter_ns

from sqlalchemy import bindparam, text

from rules import capacity, eligible, exact_orders, num

SETTING = "PROOFLINE_ORDER_LOOKUP"


def mode():
    switch = os.getenv(SETTING, "compare")
    if switch not in ("compare", "register"):
        raise ValueError("Order lookup must be compare or register")
    return switch


@dataclass(frozen=True)
class Scope:
    org: str
    path: str
    orders: tuple[str, ...]
    vendor: str
    currency: str

    def accepts(self, row):
        if self.path != "inferred":
            return row["po"] in self.orders
        return (
            row["vendor_id"] == self.vendor
            and row["currency"] == self.currency
            and row["po_status"] == "Open"
            and capacity(row["qty_left"]) > 0
        )


def scope(org, invoice, selected, vendor):
    """Never fall back to supplier-wide inference for a missing split-line PO."""
    items = invoice["items"]
    if any(i.get("po") for i in items):
        keys = tuple(sorted({i["po"].strip() for i in items if i.get("po")}))
        path = "split"
    elif selected or invoice["po"]:
        keys = (selected or invoice["po"],)
        path = "selected" if selected else "explicit"
    else:
        keys = ()
        path = "inferred"
    return Scope(org, path, keys, vendor, invoice["currency"])


def query(c, target):
    # Explicit: (org,PO) and (org,PO,SKU) keys. Inferred: scoped eligibility
    # index on orders. Keep SQLite quantity tests in Decimal, not a float CAST.
    sql = """/* po-candidates */
        select l.ref,l.po,l.sku,coalesce(l.description,'') as description,l.price,l.qty_left,l.net_left,
               h.vendor_id,h.po_status,h.currency
        from po_orders h join po_lines l on (l.org=h.org and l.po=h.po)
        where h.org=:org and """
    params = {"org": target.org}
    if target.path == "inferred":
        stmt = text(
            sql
            + "h.vendor_id=:vendor and h.currency=:currency and h.po_status='Open' order by l.ref"
        )
        params.update(vendor=target.vendor, currency=target.currency)
    else:
        stmt = text(sql + "h.po in :orders order by l.ref").bindparams(
            bindparam("orders", expanding=True)
        )
        params["orders"] = target.orders
    return [(r["ref"], r) for r in c.execute(stmt, params).mappings()]


@dataclass(frozen=True)
class Choice:
    # Source-line sequence, component order and stable import reference all matter.
    identity: tuple
    requested: tuple
    remaining: tuple
    facts: tuple


def candidates(target, items, records):
    """Observe all exact alternatives, including ties. Never rank, select or reserve."""
    scoped = [(ref, r) for ref, r in records if target.accepts(r)]
    if target.path == "inferred":
        # Keep the original matcher, but avoid rescanning other orders per PO.
        groups = defaultdict(list)
        for _, row in scoped:
            groups[row["po"]].append(row)
        orders = {po for po, group in groups.items() if exact_orders(items, group)}
        scoped = [(ref, r) for ref, r in scoped if r["po"] in orders]
    result = []
    for position, item in enumerate(items):
        parts = item["sku"].upper().split("+")
        bundle = len(parts) > 1
        qty = num(item["qty"])
        for ref, row in scoped:
            if target.path == "split" and item.get("po", "").strip() != row["po"]:
                continue
            if not (row["sku"].upper() in parts if bundle else eligible(item, row)):
                continue
            unit = num(row["price"]) if row["price"] is not None else None
            # Normal lines use actual invoice net, not the price on the order.
            net = (
                (qty * unit if unit is not None else None)
                if bundle
                else num(item["net"])
            )
            result.append(
                Choice(
                    (position, row["po"], row["sku"], ref),
                    (qty, net),
                    (capacity(row["qty_left"]), capacity(row["net_left"])),
                    (row["vendor_id"], row["po_status"], row["currency"], unit),
                )
            )
    return result


def differences(left, right, out):
    issues = []
    if [x.identity for x in left] != [x.identity for x in right]:
        issues.append("CANDIDATE_DRIFT")
    else:
        for attribute, code in (
            ("requested", "CLAIM_DRIFT"),
            ("remaining", "BALANCE_DRIFT"),
            ("facts", "ORDER_DRIFT"),
        ):
            if any(
                getattr(a, attribute) != getattr(b, attribute)
                for a, b in zip(left, right, strict=True)
            ):
                issues.append(code)
    if out["status"] == "APPROVED":
        claims = [
            (a["po"], a["sku"], Decimal(a["qty"]), Decimal(a["net"]))
            for a in out["alloc"]
        ]
        if claims != [(*x.identity[1:3], *x.requested) for x in left]:
            issues.append("ALLOCATION_DRIFT")
    return issues


def compare(c, org, locked, invoice, selected, decision, started):
    """Use the decision's scoped supplier, never an advisory/model suggestion."""
    target = scope(org, invoice, selected, decision["vendor_key"])
    result = dict(
        authority="register", path=target.path, register_rows=len(locked), issues=[]
    )
    if mode() == "register":
        result.update(status="BYPASSED")
    elif not target.vendor and target.path == "inferred":
        result.update(status="UNRESOLVED")
    else:
        items = invoice["items"]
        before = perf_counter_ns()
        left = candidates(target, items, locked.items())
        mid = perf_counter_ns()
        projected = query(c, target)
        right = candidates(target, items, projected)
        end = perf_counter_ns()
        issues = differences(left, right, decision)
        result.update(
            status="DRIFT" if issues else "MATCH",
            issues=issues,
            register_count=len(left),
            sql_count=len(right),
            sql_rows=len(projected),
            register_match_us=(mid - before) // 1000,
            sql_us=(end - mid) // 1000,
        )
    result["lock_to_selection_us"] = (perf_counter_ns() - started) // 1000
    return result
