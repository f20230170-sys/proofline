import os
import re
import time
from datetime import date
from decimal import ROUND_HALF_UP, InvalidOperation
from decimal import Decimal as D

import httpx
from rapidfuzz.fuzz import token_sort_ratio

from extract import source_holds
from supplier import resolve, same_supplier


def num(x):
    try:
        s = str(x).strip()
        if not re.fullmatch(r"-?\d{1,12}(?:\.\d{1,4})?", s):
            return D(-1)
        return D(s)
    except InvalidOperation:
        return D(-1)


def capacity(value):
    """Internal remaining amounts may be a product of two 12.4 inputs.

    Never use this wider parser for document fields or imported source facts.
    Decimal may also have emitted a small remainder such as 1E-8.
    """
    raw = str(value)
    if not re.fullmatch(r"[0-9]{1,24}(?:\.[0-9]{1,8})?(?:E-[1-8])?", raw):
        return D(-1)
    amount = D(raw)
    return amount if amount.as_tuple().exponent >= -8 else D(-1)


def cash(n):
    return n.quantize(D(".01"), rounding=ROUND_HALF_UP)


def norm(x):
    return re.sub(r"[^a-z0-9]", "", x.lower())


def iso(s):
    try:
        return date.fromisoformat(s).isoformat() == s
    except ValueError:
        return False


def desc(s):
    return norm(s.lower().replace("notebook", "laptop"))


def eligible(i, p):
    sku = i["sku"].strip().upper()
    return (sku in ("", "?") or sku == p["sku"].upper()) and desc(
        i["description"]
    ) == desc(p["description"])


def suggest(d, rows, calls):
    query = " ".join(i["description"] for i in d["items"])
    options = sorted(
        [
            dict(
                po=p["po"],
                sku=p["sku"],
                description=p["description"],
                score=round(token_sort_ratio(query.lower(), p["description"].lower())),
            )
            for p in rows
        ],
        key=lambda c: -c["score"],
    )[:5]
    if options and os.getenv("TYPESAFE_API_KEY") and query:
        try:
            t = time.monotonic()
            resp = httpx.post(
                "https://api.typesafe.ai/v1/systemone",
                headers={"Authorization": "Bearer " + os.environ["TYPESAFE_API_KEY"]},
                json={
                    "model": "jev-latest",
                    "state": query,
                    "questions": {
                        "match": {
                            "type": "choice",
                            "instructions": "Which exact product matches? Respect model numbers. Choose none if ambiguous.",
                            "criteria": {
                                **{
                                    str(j): p["description"]
                                    for j, p in enumerate(options)
                                },
                                "none": "Ambiguous or no match",
                            },
                        }
                    },
                },
                timeout=10,
            )
            # Persist only a bounded choice. The index belongs to the prompt's
            # order, NOT the later semantic sort. Never store arbitrary free text.
            choice = resp.json()["answers"]["match"] if resp.is_success else None
            if not isinstance(choice, str) or choice not in {
                "none",
                *(str(n) for n in range(len(options))),
            }:
                choice = None
            calls.append(
                dict(
                    model="jev",
                    ms=round(1000 * (time.monotonic() - t)),
                    status=resp.status_code if choice else "invalid",
                    answers={"match": choice} if choice else {},
                )
            )
        except Exception:
            calls.append({"model": "jev", "status": "unavailable"})
    return options


def exact_orders(items, rows):
    """Only compare in-scope, available register rows; no model scores here."""
    orders = {r["po"] for r in rows}
    return sorted(
        po
        for po in orders
        if items
        and all(any(eligible(i, r) for r in rows if r["po"] == po) for i in items)
    )


def matching_evidence(data, rows, offered, ranked, calls):
    """Compare advice by stable order and SKU. Never select or modify a PO."""
    exact = exact_orders(data["items"], rows)
    choices = []

    def record(who, row):
        choices.append(dict(model=who, po=row["po"], sku=row["sku"]))

    advice = next((c for c in calls if c.get("model") == "jev"), {})
    pick = advice.get("answers", {}).get("match")
    if pick not in (None, "none"):
        if pick in {str(i) for i in range(len(offered))}:
            record("jev", offered[int(pick)])
        else:
            pick = None
    if ranked and all("cosine" in r for r in ranked):
        high = max(r["cosine"] for r in ranked)
        best = [r for r in ranked if r["cosine"] == high]
        if len(best) == 1:
            record("embeddings", best[0])

    # An order can only be inferred under the same deterministic gate used
    # under the posting lock. A suggestion is not a tie-break vote.
    clash = len({(c["po"], c["sku"]) for c in choices}) > 1
    if len(exact) == 1:
        clash |= any(
            c["po"] != exact[0]
            or not any(
                r["po"] == c["po"]
                and r["sku"] == c["sku"]
                and any(eligible(i, r) for i in data["items"])
                for r in rows
            )
            for c in choices
        )
    if clash:
        outcome = "disagreement"
    elif len(exact) != 1:
        outcome = "ambiguous" if exact else "no_exact_match"
    elif pick == "none" or (advice and not pick):
        outcome = "abstained" if pick else "unavailable"
    else:
        outcome = "consistent" if choices else "deterministic"
    return dict(outcome=outcome, choices=choices, exact=exact)


def decide(ex, rows, history, tol, selected="", verified=False, authorised=False):
    d = ex["data"]
    checks = []
    alloc = []
    candidates = ex.get("candidates", [])

    def check(label, ok, why, **facts):
        checks.append(dict(label=label, ok=bool(ok), detail=why, **facts))

    po = selected or d["po"]
    rejected = False
    supplier = resolve(ex, rows)

    def result():
        fails = [c for c in checks if not c["ok"]]
        status = "REJECTED" if rejected else ("REVIEW" if fails else "APPROVED")
        return dict(
            status=status,
            vendor_key=supplier.vendor_id,
            checks=checks,
            po=po,
            alloc=alloc if status == "APPROVED" else [],
            candidates=candidates,
            tolerance=str(tol),
            reason=" · ".join(c["detail"] for c in fails)
            or "All checks passed. Ready for AP processing.",
        )

    # Old in-flight jobs may predate the separate hold list; derive it from
    # the saved source rather than the reviewer-editable data.
    holds = ex.get("holds")
    if holds is None:
        holds = source_holds(
            "\n".join(p["text"] for p in ex.get("pages", [])), ex["errors"]
        )
    unresolved = [e for e in ex["errors"] if e not in {h["detail"] for h in holds}]
    check(
        "Source evidence",
        not unresolved or verified,
        "Reviewer confirmed source"
        if verified
        else ", ".join(unresolved) or ex["method"],
    )
    route = ex.get("routing", {})
    if route.get("conflicts"):
        check(
            "Conflicting readings",
            False,
            "Readings disagree • compare the original or request a consistent replacement",
            rule="R01",
            source="Extraction comparison",
            blocking=True,
        )
    if route.get("unsupported"):
        check(
            "Unverified suggestion",
            False,
            "No printed source for the proposed "
            + ", ".join(route["unsupported"])
            + " • request a complete invoice",
            rule="R01",
            source="Extraction comparison",
            blocking=True,
        )
    matching = route.get("matching", {})
    if matching.get("outcome") == "disagreement":
        confirmed = (
            verified
            and bool(selected or d["po"])
            and (selected or d["po"]) in matching["exact"]
        )
        check(
            "Conflicting PO advice",
            confirmed,
            "Reviewer checked the original against the order"
            if confirmed
            else "PO suggestions disagree • verify the original line and supplier",
            rule="R10",
            source="Advisory comparison",
        )
    for hold in holds:
        check(
            hold["label"],
            False,
            hold["detail"],
            rule=hold["rule"],
            source="PDF",
            blocking=True,
        )
    check(
        "Invoice number",
        norm(d["number"]),
        "Invoice " + d["number"] if norm(d["number"]) else "Invoice number missing",
    )
    check(
        "Invoice date",
        iso(d["date"]),
        d["date"] if iso(d["date"]) else "Missing or invalid date",
    )
    check(
        "Payable total",
        num(d["total"]) > 0,
        f"Payable {d['total'] or 'missing'} {d['currency']}".strip(),
    )
    check(
        "Vendor identity",
        supplier.valid,
        (
            "Approved vendor " + supplier.vendor_id
            if supplier.valid
            else supplier.reason or "Supplier identifiers disagree"
        ),
    )
    if not any(h.get("rule") == "R06" for h in holds):
        check(
            "Supplier identifiers",
            supplier.valid,
            supplier.conflict or supplier.reason,
            blocking=bool(supplier.conflict),
        )
    if not supplier.valid:
        return result()
    same = [r for r in rows if r["vendor_id"] == supplier.vendor_id]

    def same_account(h):
        return same_supplier(h, supplier.vendor_id, same[0]["vendor"])

    past = [
        h
        for h in history
        if same_account(h)
        and norm(h["number"]) == norm(d["number"])
        and norm(d["number"])
    ]
    active = [h for h in past if h["status"] in ("APPROVED", "REVIEW")]
    rejected = (
        any(
            h["status"] == "APPROVED"
            and num(h["total"]) == num(d["total"])
            and h["date"] == d["date"]
            and h["currency"] == d["currency"]
            for h in active
        )
        and not d["replaces"]
    )
    check(
        "Duplicate & revision",
        not active
        and (
            not past
            and not d["replaces"]
            or any(
                h["status"] == "REJECTED" and norm(h["number"]) == norm(d["replaces"])
                for h in past
            )
        ),
        "Confirmed duplicate of an approved invoice"
        if rejected
        else "Prior rejected version linked"
        if not active and past and d["replaces"]
        else "Existing invoice or unverified revision"
        if active or past or d["replaces"]
        else "No existing invoice with this vendor and number",
    )
    if active:
        return result()
    near = [
        h
        for h in history
        if h["status"] == "APPROVED"
        and same_account(h)
        and h["date"] == d["date"]
        and h["currency"] == d["currency"]
        and num(h["total"]) == num(d["total"])
        and norm(h["number"]) != norm(d["number"])
        and norm(h["number"]).replace("o", "0") == norm(d["number"]).replace("o", "0")
    ]
    if near:
        check(
            "Potential duplicate",
            False,
            "Lookalike identifiers on same vendor, date and total",
        )
    items = d["items"]
    check("Item detail", items, "Item rows: " + str(len(items)))
    # Any explicit per-line reference disables single-order inference. A
    # register with enough money is not evidence of where a line belongs.
    sources = ex.get("sources", {})
    source_header = sources.get("po", {}).get("raw", "")
    source_refs = {
        k: v["raw"]
        for k, v in sources.items()
        if k.startswith("items.") and k.endswith(".po")
    }
    split = bool(source_refs) or any(i.get("po") for i in items)
    # A recheck must not reassign a printed line or collapse a header list
    # to a single PO. Read the PDF evidence, not just the edited JSON.
    if split or "," in source_header or "," in po:
        unchanged = (
            len(items) == len(source_refs) > 0
            and source_header == d["po"]
            and all(
                source_refs.get(f"items.{n}.po") == line.get("po")
                for n, line in enumerate(items)
            )
        )
        if not unchanged:
            check(
                "Purchase order",
                False,
                "Cannot replace source PO references • request a consistent invoice",
                source="PDF",
                blocking=True,
            )
            return result()
    if split:
        refs = [i.get("po", "").strip() for i in items]
        if not refs or not all(refs):
            check(
                "Purchase order",
                False,
                "Each invoice line needs one explicit PO reference",
                blocking=True,
            )
            return result()
        keys = sorted(set(refs))
        po = ", ".join(keys)
        declared = [s.strip() for s in d["po"].split(",")] if d["po"] else []
        if (declared and sorted(declared) != keys) or (selected and selected != po):
            check(
                "Purchase order",
                False,
                "Conflicting header and line PO references • check the original",
                blocking=True,
            )
            return result()
    else:
        if not po:
            order_rows = [
                r
                for r in same
                if r["currency"] == d["currency"]
                and r["po_status"] == "Open"
                and capacity(r["qty_left"]) > 0
            ]
            hits = exact_orders(items, order_rows)
            if len(hits) == 1:
                po = hits[0]
                if any(choice["po"] != po for choice in matching.get("choices", [])):
                    check(
                        "Inferred order changed",
                        False,
                        "Advisory evidence does not support the current order • select it explicitly after verification",
                        rule="R10",
                        source="Current register",
                    )
        keys = [po]
        refs = [po] * len(items)
    by_po = {key: [] for key in keys}
    for r in rows:
        if r["po"] in by_po:
            by_po[r["po"]].append(r)
    all_linked = True
    for order, lines in by_po.items():
        if not lines:
            check(
                "Purchase order",
                False,
                f"{order or 'Missing'} • no unique PO for this supplier",
                po=order,
            )
            continue
        first = lines[0]
        how = (
            "Line reference"
            if split
            else "Reviewer selected"
            if selected
            else "Explicit"
            if d["po"]
            else "Inferred"
        )
        check("Purchase order", True, f"{how} {order}", po=order)
        check(
            "PO status",
            first["po_status"] == "Open",
            f"{order} • {first['po_status']}",
            po=order,
        )
        belongs = first["vendor_id"] == supplier.vendor_id
        all_linked &= belongs
        check(
            "Order supplier",
            belongs,
            f"{order} • vendor {supplier.vendor_id}"
            if belongs
            else f"{order} • supplier mismatch",
            po=order,
        )
        check(
            "Currency",
            d["currency"] == first["currency"] and d["currency"] != "",
            f"{order} • {d['currency'] or 'Missing'} vs {first['currency']}",
            po=order,
        )
    if not all_linked or not all(by_po.values()):
        return result()
    used = set()
    subtotal = D(0)
    for order, i in zip(refs, items, strict=True):
        lines = by_po[order]
        q, price, n = map(num, [i["qty"], i["price"], i["net"]])
        subtotal += n
        check(
            "Line arithmetic",
            q > 0 and price > 0 and n > 0 and cash(q * price) == n,
            f"{q} × {price} → {n}",
            actual=str(n),
            expected=str(cash(q * price)),
            units=d["currency"],
        )
        parts = i["sku"].upper().split("+")
        bundle = len(parts) > 1
        matches = [
            r
            for r in lines
            if (r["sku"].upper() in parts if bundle else eligible(i, r))
        ]
        valid = len(matches) == len(parts) and len(set(parts)) == len(parts)
        check(
            "Product identity",
            valid,
            order
            + " / "
            + i["description"]
            + " • "
            + (
                "components verified"
                if valid
                else "missing or conflicting SKU / description"
            ),
        )
        if not valid:
            continue
        expected = sum(num(r["price"]) for r in matches)
        diff = abs(price - expected) * 100 / expected
        check(
            "Unit price",
            price == expected if bundle else diff <= num(tol),
            f"{price} vs {expected} • {diff:.3f}% variance • limit {0 if bundle else tol}%",
            actual=str(price),
            expected=str(expected),
            units=d["currency"] + " per unit",
        )
        for r in matches:
            key = r["sku"]
            ref = (order, key)
            amount = n if not bundle else q * num(r["price"])
            check(
                "Available quantity",
                ref not in used and q <= capacity(r["qty_left"]),
                f"{order} / {key} • {q} requested / {r['qty_left']} left",
                actual=str(q),
                expected=r["qty_left"],
                units="units",
                sku=key,
                po=order,
            )
            available = capacity(r["net_left"])
            check(
                "Remaining line balance",
                0 < amount <= available,
                f"{order} / {key} • {amount} requested / {available} available • projected {available - amount}",
                actual=str(amount),
                expected=str(available),
                units=d["currency"],
                sku=key,
                po=order,
            )
            used.add(ref)
            alloc.append(dict(po=order, sku=key, qty=str(q), net=str(amount)))
    rate = num(d["inclusive"] or d["rate"])
    gross = num(d["total"])
    inc = bool(d["inclusive"])
    net = (
        (cash(gross * 100 / (100 + rate)) if 0 <= rate <= 100 else D(-1))
        if inc
        else num(d["subtotal"])
    )
    tax = gross - net if inc else num(d["tax"])
    check(
        "Net subtotal",
        net == subtotal and net > 0 and all(num(item["net"]) > 0 for item in items),
        f"Lines {subtotal} vs declared or derived {net}",
    )
    check(
        "Tax and gross",
        0 <= rate <= 100
        and tax == cash(net * rate / 100)
        and gross == net + tax
        and gross > 0
        and not (inc and (d["rate"] or d["tax"] or d["subtotal"])),
        f"Net {net} + tax {tax} ({rate}%) → {gross}",
        basis="inclusive" if inc else "separate",
        actual=str(tax),
        expected=str(cash(net * rate / 100)),
        units=d["currency"],
    )
    allocated = sum((num(a["net"]) for a in alloc), D(0))
    check(
        "Allocation reconciliation",
        allocated == net,
        f"Allocated {allocated} vs invoice net {net}",
    )
    # Reconcile each header independently. Never borrow a surplus from a
    # different order. Invoice-wide tax, duplicates and authority stay global.
    for order, lines in by_po.items():
        requested = sum((num(a["net"]) for a in alloc if a["po"] == order), D(0))
        left = sum(capacity(r["net_left"]) for r in lines)
        check(
            "Remaining PO balance",
            0 < requested <= left,
            f"{order} • {requested} requested / {left} available • projected {left - requested}",
            actual=str(requested),
            expected=str(left),
            units=d["currency"],
            po=order,
        )
    if gross >= 1000000:
        check(
            "Approval authority",
            authorised,
            "Manager confirmed high value"
            if authorised
            else "Manager approval required for high value",
        )
    return result()
