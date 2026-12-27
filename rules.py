import os
import re
import time
from datetime import date
from decimal import ROUND_HALF_UP, InvalidOperation
from decimal import Decimal as D

import httpx
from rapidfuzz.fuzz import token_sort_ratio

from extract import source_holds


def num(x):
    try:
        s = str(x).strip()
        if not re.fullmatch(r"-?\d{1,12}(?:\.\d{1,4})?", s):
            return D(-1)
        return D(s)
    except InvalidOperation:
        return D(-1)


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
            calls.append(
                {
                    "model": "jev",
                    "ms": round(1000 * (time.monotonic() - t)),
                    "status": resp.status_code,
                    "answers": resp.json().get("answers", {}),
                }
            )
        except Exception:
            calls.append({"model": "jev", "status": "unavailable"})
    return options


def decide(ex, rows, history, tol, selected="", verified=False, authorised=False):
    d = ex["data"]
    checks = []
    alloc = []
    candidates = ex.get("candidates", [])

    def check(label, ok, why, **facts):
        checks.append(dict(label=label, ok=bool(ok), detail=why, **facts))

    po = selected or d["po"]
    rejected = False

    def result():
        fails = [c for c in checks if not c["ok"]]
        status = "REJECTED" if rejected else ("REVIEW" if fails else "APPROVED")
        return dict(
            status=status,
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
    same = [
        r
        for r in rows
        if norm(r["vendor"]) == norm(d["name"])
        and (not d["vendor"] or d["vendor"] == r["vendor_id"])
    ]
    check(
        "Vendor identity",
        len({r["vendor_id"] for r in same}) == 1 and same[0]["status"] == "Approved"
        if same
        else False,
        "Approved vendor " + same[0]["vendor_id"]
        if same and same[0]["status"] == "Approved"
        else "Vendor unknown, conflicting or suspended",
    )
    if not same:
        return result()
    past = [
        h
        for h in history
        if norm(h["name"]) == norm(d["name"])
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
        and norm(h["name"]) == norm(d["name"])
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
    if not po:
        possible = {
            r["po"]
            for r in same
            if r["currency"] == d["currency"]
            and r["po_status"] == "Open"
            and num(r["qty_left"]) > 0
        }
        hits = [
            k
            for k in possible
            if items
            and all(any(eligible(i, r) for r in same if r["po"] == k) for i in items)
        ]
        if len(hits) == 1:
            po = hits[0]
    lines = [r for r in same if r["po"] == po]
    check(
        "Purchase order",
        lines and lines[0]["po_status"] == "Open",
        ("Reviewer selected " if selected else "Explicit " if d["po"] else "Inferred ")
        + po
        if lines and lines[0]["po_status"] == "Open"
        else "No unique open PO for this vendor",
    )
    if not lines:
        return result()
    check(
        "Currency",
        d["currency"] == lines[0]["currency"] and d["currency"] != "",
        f"{d['currency'] or 'Missing'} vs {lines[0]['currency']}",
    )
    used = set()
    subtotal = D(0)
    for i in items:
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
            i["description"]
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
            amount = n if not bundle else q * num(r["price"])
            check(
                "Available quantity",
                key not in used and q <= num(r["qty_left"]),
                f"{key} • {q} requested / {r['qty_left']} left",
                actual=str(q),
                expected=r["qty_left"],
                units="units",
                sku=key,
            )
            available = num(r["net_left"])
            check(
                "Remaining line balance",
                0 < amount <= available,
                f"{po} / {key} • {amount} requested / {available} available • projected {available - amount}",
                actual=str(amount),
                expected=str(available),
                units=d["currency"],
                sku=key,
            )
            used.add(key)
            alloc.append(dict(po=po, sku=key, qty=str(q), net=str(amount)))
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
    left = sum(num(r["net_left"]) for r in lines)
    check(
        "Remaining PO balance",
        0 < net <= left,
        f"{net} requested / {left} available • projected {left - net}",
        actual=str(net),
        expected=str(left),
        units=d["currency"],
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
