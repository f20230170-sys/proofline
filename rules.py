import os
import re
import time
from collections import defaultdict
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


CURRENCY_PLACES = {"INR": 2, "USD": 2, "EUR": 2, "GBP": 2, "JPY": 0, "KWD": 3}


def cash(n, currency="INR"):
    return n.quantize(
        D(1).scaleb(-CURRENCY_PLACES.get(currency, 2)), rounding=ROUND_HALF_UP
    )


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
    currency = d["currency"]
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
        (not unresolved or verified) and bool(ex.get("pages") or "holds" not in ex),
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
            actual=1,
            expected=0,
            units="source flags",
            blocking=True,
        )
    # A quiet screen is an observation only after reading the original pages.
    # Do not invent a pass for a control whose scan was not performed.
    for code, label, what in [
        ("R20", "Discount", "invoice-level discount"),
        ("R21", "Other charges", "unallocated shipping or other charges"),
        ("R28", "Payment detail change", "change to payment instructions"),
    ]:
        if ex.get("pages") and not any(h["rule"] == code for h in holds):
            check(
                label,
                True,
                "No flagged " + what + " in the source scan",
                rule=code,
                actual=0,
                expected=0,
                units="source flags",
            )
    if not ex.get("pages") and "holds" in ex:
        check(
            "Missing source pages",
            False,
            "Re-ingest the original to run source controls",
            rule="R01",
            blocking=True,
        )
    check(
        "Invoice number",
        bool(norm(d["number"])),
        actual=d["number"],
        why="Invoice " + d["number"] if norm(d["number"]) else "Invoice number missing",
    )
    check(
        "Invoice date",
        iso(d["date"]),
        d["date"] if iso(d["date"]) else "Missing or invalid date",
        actual=d["date"],
    )
    check(
        "Payable total",
        num(d["total"]) > 0 and currency in CURRENCY_PLACES,
        f"Payable {d['total'] or 'missing'} {d['currency']}".strip(),
        actual=d["total"],
        expected="> 0 in supported currency",
        units=currency or "currency not stated",
    )
    check(
        "Vendor identity",
        supplier.valid or bool(supplier.conflict),
        (
            "Approved vendor " + supplier.vendor_id
            if supplier.valid
            else "Name found; verify the conflicting identifiers"
            if supplier.conflict
            else supplier.reason or "Supplier identifiers disagree"
        ),
        actual=supplier.vendor_id or d["name"],
    )
    if (supplier.valid or supplier.conflict) and not any(
        h.get("rule") == "R06" for h in holds
    ):
        check(
            "Supplier identifiers",
            supplier.valid,
            supplier.conflict or supplier.reason or "Supplier identifiers verified",
            actual=dict(
                source_vendor=ex.get("sources", {}).get("vendor", {}).get("raw"),
                vendor=d["vendor"],
                tax_present=bool(d.get("tax_id")),
            ),
            blocking=bool(supplier.conflict),
        )
    if (
        not supplier.valid
        or any(h.get("rule") == "R06" for h in holds)
        or not norm(d["number"])
    ):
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
        not active,
        "Confirmed duplicate of an approved invoice"
        if rejected
        else "Existing invoice or unverified revision"
        if active
        else "No live invoice with this vendor and number",
        actual=len(active),
        expected=0,
        units="matches",
    )
    replacement = norm(d["replaces"])
    linked = bool(replacement) and any(
        h["status"] == "REJECTED" and norm(h["number"]) == replacement for h in past
    )
    # A replacement must identify the rejected version of this same business key.
    # An unrelated revision pointer cannot be used to bypass a prior approval.
    valid_revision = not active and (linked or (not past and not d["replaces"]))
    check(
        "Revision consistency",
        valid_revision,
        "Prior rejected version linked"
        if valid_revision and linked
        else "Original issue; no prior version"
        if valid_revision
        else "Existing invoice or unverified revision",
        rule="R29",
        actual=dict(
            prior=len(past),
            active=len(active),
            linked=linked,
            reported=bool(d["replaces"]),
        ),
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
    check(
        "Potential duplicate",
        not near,
        "Lookalike identifiers on same vendor, date and total"
        if near
        else "No lookalike invoice in approved history",
        actual=len(near),
        expected=0,
        units="matches",
    )
    items = d["items"]
    check(
        "Item detail",
        items,
        "Item rows: " + str(len(items)),
        rule="R14",
        actual=len(items),
        expected=">= 1",
        units="lines",
    )
    if not items:
        return result()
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
        check(
            "Purchase order",
            True,
            f"{how} {order}",
            po=order,
            actual=order,
            expected="Unique matched order",
        )
        check(
            "PO status",
            first["po_status"] == "Open",
            f"{order} • {first['po_status']}",
            actual=first["po_status"],
            expected="Open",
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
            actual=first["vendor_id"],
            expected=supplier.vendor_id,
            po=order,
        )
        check(
            "Currency",
            currency == first["currency"] and currency in CURRENCY_PLACES,
            f"{order} • {d['currency'] or 'Missing'} vs {first['currency']}",
            actual=currency,
            expected=first["currency"],
            po=order,
        )
    if not all_linked or not all(by_po.values()):
        return result()
    requested_units = defaultdict(lambda: D(0))
    unmatched = False
    authorised_units = {}
    subtotal = D(0)
    for index, (order, i) in enumerate(zip(refs, items, strict=True)):
        lines = by_po[order]
        q, price, n = map(num, [i["qty"], i["price"], i["net"]])
        subtotal += n
        check(
            "Line arithmetic",
            q > 0 and price > 0 and n > 0 and cash(q * price, currency) == n,
            f"{q} × {price} → {n}",
            line=index,
            actual=str(n),
            expected=str(cash(q * price, currency)),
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
            line=index,
            po=order,
            actual=i["sku"],
            expected=[r["sku"] for r in matches],
        )
        if not valid:
            unmatched = True
            continue
        expected = sum(num(r["price"]) for r in matches)
        diff = abs(price - expected) * 100 / expected
        check(
            "Unit price",
            price == expected if bundle else diff <= num(tol),
            f"{price} vs {expected} • {diff:.3f}% variance • limit {0 if bundle else tol}%",
            line=index,
            po=order,
            variance_percent=str(diff),
            tolerance_percent=str(0 if bundle else tol),
            actual=str(price),
            expected=str(expected),
            units=d["currency"] + " per unit",
        )
        for r in matches:
            key = r["sku"]
            ref = (order, key)
            amount = n if not bundle else q * num(r["price"])
            requested_units[ref] += q
            authorised_units[ref] = r
            check(
                "Available quantity",
                0 < q and requested_units[ref] <= capacity(r["qty_left"]),
                f"{order} / {key} • {requested_units[ref]} requested / {r['qty_left']} left",
                line=index,
                actual=str(requested_units[ref]),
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
            alloc.append(dict(po=order, sku=key, qty=str(q), net=str(amount)))
    for (order, sku), qty in requested_units.items():
        r = authorised_units[order, sku]
        left = capacity(r["qty_left"])
        approved = num(r.get("quantity", r["qty_left"]))
        prior = approved - left
        check(
            "Cumulative quantity",
            0 <= prior and 0 < qty and prior + qty <= approved,
            f"{order} / {sku} • {prior} used + {qty} requested / {approved} authorised",
            actual=str(prior + qty),
            expected=str(approved),
            prior=str(prior),
            requested=str(qty),
            sku=sku,
            po=order,
            rule="R24",
        )
    rate = num(d["inclusive"] or d["rate"])
    gross = num(d["total"])
    inc = bool(d["inclusive"])
    net = (
        (cash(gross * 100 / (100 + rate), currency) if 0 <= rate <= 100 else D(-1))
        if inc
        else num(d["subtotal"])
    )
    tax = gross - net if inc else num(d["tax"])
    check(
        "Net subtotal",
        net == subtotal and net > 0 and all(num(item["net"]) > 0 for item in items),
        f"Lines {subtotal} vs declared or derived {net}",
        actual=str(subtotal),
        expected=str(net),
        units=currency,
    )
    check(
        "Tax and gross",
        0 <= rate <= 100
        and tax == cash(net * rate / 100, currency)
        and gross == net + tax
        and gross > 0
        and not (inc and (d["rate"] or d["tax"] or d["subtotal"])),
        f"Net {net} + tax {tax} ({rate}%) → {gross}",
        basis="inclusive" if inc else "separate",
        stated_gross=str(gross),
        calculated_gross=str(net + tax),
        actual=str(tax),
        expected=str(cash(net * rate / 100, currency)),
        units=d["currency"],
    )
    expected_gross = net + cash(net * rate / 100, currency)
    check(
        "Gross reconciliation",
        gross > 0 and gross == net + tax == expected_gross,
        f"Payable {gross} vs net plus tax {expected_gross}",
        rule="R22",
        actual=str(gross),
        expected=str(expected_gross),
        units=currency,
    )
    allocated = sum((num(a["net"]) for a in alloc), D(0))
    check(
        "Allocation reconciliation",
        0 < allocated == net and not unmatched and len(alloc) == len(requested_units),
        f"Allocated {allocated} vs invoice net {net}",
        actual=str(allocated),
        expected=str(net),
        units=currency,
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
    check(
        "Approval authority",
        0 < gross and ((currency == "INR" and gross < 1000000) or authorised),
        "Manager confirmed high value"
        if authorised and (gross >= 1000000 or currency != "INR")
        else "Currency outside the INR approval schedule • manager review required"
        if currency != "INR"
        else "Manager approval required for high value"
        if gross >= 1000000
        else "Gross amount below automatic review threshold"
        if gross > 0
        else "No valid amount to authorise",
        actual=str(gross),
        expected="Below 1000000 INR or manager confirmation",
        units=currency or "currency not stated",
        authorised=authorised,
    )
    return result()
