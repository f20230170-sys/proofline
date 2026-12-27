"""Read-only comparison of imported capacity, invoice evidence, postings and live balances."""

import json
from collections import Counter, defaultdict
from decimal import Decimal, InvalidOperation, localcontext

from sqlalchemy import text

FACTS = ("quantity", "price", "prior_qty", "prior_net")
IDENTITY = ("po", "sku", "vendor_id", "currency")


def capture(c, org, register):
    """Only called on a validated import, in its existing transaction."""
    c.execute(
        text("""insert into po_openings
            (org,ref,po,sku,vendor_id,currency,quantity,price,prior_qty,prior_net,origin)
            values (:org,:ref,:po,:sku,:vendor_id,:currency,:quantity,:price,:prior_qty,:prior_net,'import')"""),
        [
            dict(org=org, ref=n, **{k: r[k] for k in (*IDENTITY, *FACTS)})
            for n, r in enumerate(register)
        ],
    )


def number(raw):
    """No float arithmetic, epsilon comparisons or silent substitution of zero."""
    try:
        v = Decimal(str(raw))
    except (ValueError, InvalidOperation):
        return None
    # Bound computation and rendered output even when stored data is damaged.
    if (
        not v.is_finite()
        or len(v.as_tuple().digits) > 44
        or not -16 <= v.as_tuple().exponent <= 28
        or v.adjusted() > 27
    ):
        return None
    return v


def pair(q, n):
    return {
        k: format(v, "f") if v is not None else None
        for k, v in (("qty", q), ("net", n))
    }


def document(raw):
    try:
        d = json.loads(raw, parse_float=Decimal)
    except (TypeError, ValueError, RecursionError):
        return {}
    return d if isinstance(d, dict) else {}


def key(row):
    return (row["po"], row["sku"])


def read_postings(c, params, issues, index, by_ref):
    """Compare each posting with its committed invoice, even when aggregate sums agree."""
    approved = {}
    unresolved = Counter()
    for job, status, body in c.execute(
        text("select id,status,body from jobs where org=:org"), params
    ):
        record = document(body)
        if status != record.get("status") or job != record.get("id"):
            unresolved["DECISION_MISMATCH"] += 1
        if status != "APPROVED":
            continue
        alloc = record.get("alloc")
        if not isinstance(alloc, list) or not alloc:
            unresolved["MISSING_EVIDENCE"] += 1
            continue
        for item in alloc:
            if not isinstance(item, dict) or not all(
                isinstance(item.get(k), str) for k in ("po", "sku")
            ):
                unresolved["INVALID_EVIDENCE"] += 1
                continue
            ref = index.get(key(item))
            if ref is None:
                unresolved["UNKNOWN_TARGET"] += 1
                continue
            if (job, ref) in approved:
                issues[ref].add("DUPLICATE_TARGET")
            approved[job, ref] = (number(item.get("qty")), number(item.get("net")))

    paid = defaultdict(lambda: [Decimal(0), Decimal(0)])
    count = 0
    for row in c.execute(
        text("""select a.ref,a.po,a.sku,a.qty,a.net,a.job,j.status
        from item_allocations a left join jobs j on a.org=j.org and a.job=j.id
        where a.org=:org order by a.ref,a.job"""),
        params,
    ).mappings():
        count += 1
        ref = row["ref"]
        if ref not in by_ref:
            unresolved["ORPHAN_POSTING"] += 1
            continue
        if key(row) != by_ref[ref]:
            issues[ref].add("WRONG_LINE")
        stated = approved.pop((row["job"], ref), None)
        if row["status"] != "APPROVED":
            issues[ref].add("UNAPPROVED_POSTING")
        elif stated is None:
            issues[ref].add("UNEXPECTED_POSTING")
        q, n = number(row["qty"]), number(row["net"])
        if q is None or n is None or min(q, n) <= 0:
            issues[ref].add("INVALID_POSTING")
            continue
        if stated is not None and stated != (q, n):
            issues[ref].add("AMOUNT_MISMATCH")
        paid[ref][0] += q
        paid[ref][1] += n
    for _, ref in approved:
        issues[ref].add("MISSING_POSTING")
    return paid, count, unresolved


def compare(row, entry, posted, issues):
    """Amounts are pre-tax, posted at actual invoice prices, not ordered prices."""
    po, sku, currency = (row.get(k) or entry.get(k) for k in ("po", "sku", "currency"))
    stored_q, stored_n = number(entry.get("qty_left")), number(entry.get("net_left"))
    if entry and (stored_q is None or stored_n is None):
        issues.add("INVALID_REGISTER")
    if not row["origin"]:
        issues.add("MISSING_OPENING")
    elif row["origin"] == "incomplete":
        issues.add("INCOMPLETE_LEGACY")
    q, p, u, v = (number(row.get(k)) for k in FACTS)
    expected_q = expected_n = dq = dn = None
    if row["origin"] in ("legacy", "import"):
        if any(row[k] != entry.get(k) for k in IDENTITY) or any(
            number(entry.get(k)) != number(row.get(k)) for k in FACTS
        ):
            issues.add("OPENING_CHANGED")
        if (
            None in (q, p, u, v)
            or min(q, p) <= 0
            or not 0 <= u <= q
            or not 0 <= v <= q * p
        ):
            issues.add("INVALID_OPENING")
        elif "INVALID_POSTING" not in issues:
            expected_q = q - u - posted[0]
            expected_n = q * p - v - posted[1]
            if min(expected_q, expected_n) < 0:
                issues.add("OVERDRAWN")
            if stored_q is not None:
                dq = stored_q - expected_q
                if dq:
                    issues.add("QUANTITY_DRIFT")
            if stored_n is not None:
                dn = stored_n - expected_n
                if dn:
                    issues.add("NET_DRIFT")
    status = (
        "BALANCED"
        if not issues
        else "UNVERIFIED"
        if issues == {"INCOMPLETE_LEGACY"}
        else "DRIFT"
    )
    return dict(
        ref=row["ref"],
        po=po,
        sku=sku,
        currency=currency,
        origin=row["origin"],
        status=status,
        issues=sorted(issues),
        ordered=pair(q, q * p if q is not None and p is not None else None),
        prior=pair(u, v),
        posted=pair(*posted) if "INVALID_POSTING" not in issues else pair(None, None),
        expected=pair(expected_q, expected_n),
        recorded=pair(stored_q, stored_n),
        difference=pair(dq, dn),
    )


def snapshot(c, org):
    """All reads use the caller's single consistent database snapshot."""
    params = {"org": org}
    # Keep the opening if a faulty writer deletes a register line.
    entries = {
        ref: document(raw)
        for ref, raw in c.execute(
            text("select ref,body from procurement where org=:org"), params
        )
    }
    openings = {
        r["ref"]: r
        for r in c.execute(
            text("""select ref,po,sku,vendor_id,currency,quantity,price,prior_qty,prior_net,origin
                from po_openings where org=:org"""),
            params,
        ).mappings()
    }
    issues = defaultdict(set)
    index = {}
    by_ref = {}
    for ref in sorted(entries.keys() | openings.keys()):
        entry = entries.get(ref, {})
        if ref not in entries:
            issues[ref].add("MISSING_REGISTER")
        elif not all(isinstance(entry.get(k), str) and entry[k] for k in ("po", "sku")):
            issues[ref].add("INVALID_REGISTER")
        source = openings.get(ref, entry)
        identity = (source.get("po"), source.get("sku"))
        if all(isinstance(v, str) and v for v in identity):
            if identity in index:
                issues[ref].add("DUPLICATE_LINE")
                issues[index[identity]].add("DUPLICATE_LINE")
            index[identity] = ref
        by_ref[ref] = identity
    paid, count, gaps = read_postings(c, params, issues, index, by_ref)
    if not by_ref:
        gaps["EMPTY_REGISTER"] += 1
    lines = [
        compare(
            openings.get(ref, {"ref": ref, "origin": None}),
            entries.get(ref, {}),
            paid[ref],
            issues[ref],
        )
        for ref in by_ref
    ]
    totals = Counter(item["status"] for item in lines)
    status = (
        "DRIFT"
        if gaps or totals["DRIFT"]
        else ("UNVERIFIED" if totals["UNVERIFIED"] else "BALANCED")
    )
    return dict(
        status=status,
        postings=count,
        exceptions=totals["DRIFT"] + totals["UNVERIFIED"] + sum(gaps.values()),
        unassigned=dict(gaps),
        lines=lines,
    )


def reconcile(engine, org):
    # SQLAlchemy's default transaction does not pin successive SELECTs on either
    # engine. Never grab the posting lock or upgrade the ledger for this report.
    with engine.connect() as c, localcontext() as ctx:
        ctx.prec = 64
        if c.dialect.name == "postgresql":
            c.exec_driver_sql(
                "SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY"
            )
        else:
            c.exec_driver_sql("BEGIN")
        return snapshot(c, org)
