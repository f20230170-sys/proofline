"""Read-only comparison of imported capacity, invoice evidence, postings and live balances."""

import json
from collections import Counter, defaultdict
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation, localcontext

from sqlalchemy import text
from sqlalchemy.engine import RootTransaction

import po_lines

FACTS = ("quantity", "price", "prior_qty", "prior_net")
IDENTITY = ("po", "sku", "vendor_id", "currency")


def capture(c, org, register, start=0):
    """Only called on a validated import, in its existing transaction."""
    c.execute(
        text("""insert into po_openings
            (org,ref,po,sku,vendor_id,currency,quantity,price,prior_qty,prior_net,origin)
            values (:org,:ref,:po,:sku,:vendor_id,:currency,:quantity,:price,:prior_qty,:prior_net,'import')"""),
        [
            dict(org=org, ref=n, **{k: r[k] for k in (*IDENTITY, *FACTS)})
            for n, r in enumerate(register, start)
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


def same_facts(left, right):
    return all(left.get(k) == right[k] for k in IDENTITY) and all(
        number(left.get(k)) is not None and number(left.get(k)) == number(right[k])
        for k in FACTS
    )


def confirm(c, org, register, actor, when):
    """Match a manager's independently supplied original register, never a closing balance."""
    params = {"org": org}
    old = {
        key(row): row
        for row in c.execute(
            text("select * from po_openings where org=:org and origin='legacy'"), params
        ).mappings()
    }
    eligible = {line["ref"]: line["issues"] for line in snapshot(c, org)["lines"]}
    proofs = []
    for item in register:
        opening = old.get(key(item))
        if (
            not opening
            or not same_facts(item, opening)
            or eligible[opening["ref"]] not in ([], ["UNCONFIRMED_LEGACY"])
        ):
            raise ValueError("Unverified register or history")
        proofs.append(
            dict(
                org=org,
                ref=opening["ref"],
                actor=actor,
                confirmed=when,
                facts=json.dumps(
                    {k: item[k] for k in (*IDENTITY, *FACTS)}, sort_keys=True
                ),
            )
        )
    c.execute(
        text("""insert into opening_confirmations(org,ref,facts,actor,confirmed)
        values (:org,:ref,:facts,:actor,:confirmed) on conflict(org,ref) do nothing"""),
        proofs,
    )
    return len(proofs)


@dataclass(frozen=True, slots=True, repr=False)
class Evidence:
    """Raw, scoped inputs. Never persist these maps, pool them or share across attempts."""

    org: str
    register: dict[int, str]
    openings: dict[int, dict]
    confirmations: dict[int, dict]
    lines: dict
    jobs: dict[str, tuple[str, str]]
    receipts: dict[tuple[str, int], dict]
    journal: dict[tuple[str, int], dict]


def read_evidence(c, org):
    params = {"org": org}

    def select(sql):
        return c.execute(text(sql), params)

    def by_ref(sql):
        return {row["ref"]: dict(row) for row in select(sql).mappings()}

    def by_posting(sql):
        return {(r["job"], r["ref"]): dict(r) for r in select(sql).mappings()}

    return Evidence(
        org=org,
        register={
            ref: body
            for ref, body in select("select ref,body from procurement where org=:org")
        },
        openings=by_ref("""select ref,po,sku,vendor_id,currency,quantity,price,prior_qty,prior_net,origin
                from po_openings where org=:org"""),
        confirmations=by_ref(
            "select ref,facts,actor,confirmed from opening_confirmations where org=:org"
        ),
        lines=po_lines.inspect_lines(c, org),
        jobs={
            job: (status, body)
            for job, status, body in select(
                "select id,status,body from jobs where org=:org"
            )
        },
        receipts=by_posting(
            "select job,ref,po,sku,qty,net,origin from posting_receipts where org=:org"
        ),
        journal=by_posting("""select job,ref,po,sku,qty,net from item_allocations
                       where org=:org order by ref,job"""),
    )


def posting_history(c, org):
    """The worker needs parsed history for duplicates. Retain just the decision
    fields from that same read, keyed by the exact source only for this attempt.
    The guard still rereads SQL, including the independent status column.
    """
    history = []
    decisions = {}
    for body in c.execute(
        text("select body from jobs where org=:org order by created desc"), {"org": org}
    ).scalars():
        row = json.loads(body)
        history.append(row)
        claims = row.get("alloc", [])
        # Normal postings have strings. Legacy JSON numbers may have lost
        # digits under json.loads; leave them to the original Decimal reader.
        if isinstance(claims, list) and all(
            isinstance(line, dict)
            and all(
                isinstance(line.get(key), str) for key in ("po", "sku", "qty", "net")
            )
            for line in claims
        ):
            decisions[body] = {
                "id": row.get("id"),
                "status": row.get("status"),
                "alloc": [dict(line) for line in claims],
            }
    return history, decisions


def read_postings(facts, issues, index, by_ref, decisions):
    """Compare each posting with its committed invoice, even when aggregate sums agree."""
    approved = {}
    inconsistent = set()
    unresolved = Counter()
    for job, (status, body) in facts.jobs.items():
        record = decisions.get(body) if decisions is not None else None
        if record is None:
            record = document(body)
        if status != record.get("status") or job != record.get("id"):
            unresolved["DECISION_MISMATCH"] += 1
            inconsistent.add(job)
        if status != "APPROVED" and record.get("status") != "APPROVED":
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
            if job in inconsistent:
                issues[ref].add("DECISION_MISMATCH")
            if status != "APPROVED":
                continue
            if (job, ref) in approved:
                issues[ref].add("DUPLICATE_TARGET")
            approved[job, ref] = (number(item.get("qty")), number(item.get("net")))

    # Compare each posting, not only totals. A damaged register and decision
    # can agree with a rewritten allocation but cannot rewrite the receipt.
    receipts = {}
    for row in facts.receipts.values():
        ref = row["ref"]
        if ref not in by_ref:
            unresolved["ORPHAN_RECEIPT"] += 1
            continue
        if key(row) != by_ref[ref]:
            issues[ref].add("WRONG_RECEIPT_LINE")
        receipts[row["job"], ref] = (key(row), number(row["qty"]), number(row["net"]))

    paid = defaultdict(lambda: [Decimal(0), Decimal(0)])
    count = 0
    for row in facts.journal.values():
        count += 1
        ref = row["ref"]
        if ref not in by_ref:
            unresolved["ORPHAN_POSTING"] += 1
            continue
        if key(row) != by_ref[ref]:
            issues[ref].add("WRONG_LINE")
        stated = approved.pop((row["job"], ref), None)
        if row["job"] in inconsistent:
            issues[ref].add("DECISION_MISMATCH")
        if facts.jobs.get(row["job"], (None, None))[0] != "APPROVED":
            issues[ref].add("UNAPPROVED_POSTING")
        elif stated is None:
            issues[ref].add("UNEXPECTED_POSTING")
        q, n = number(row["qty"]), number(row["net"])
        receipt = receipts.pop((row["job"], ref), None)
        if receipt is None:
            issues[ref].add("MISSING_RECEIPT")
        elif receipt != (key(row), q, n):
            issues[ref].add("RECEIPT_MISMATCH")
        if q is None or n is None or min(q, n) <= 0:
            issues[ref].add("INVALID_POSTING")
            continue
        if stated is not None and stated != (q, n):
            issues[ref].add("AMOUNT_MISMATCH")
        paid[ref][0] += q
        paid[ref][1] += n
    for _, ref in receipts:
        issues[ref].add("MISSING_POSTING")
    for _, ref in approved:
        issues[ref].add("MISSING_POSTING")
    return paid, count, unresolved


def compare(row, entry, posted, issues, confirmation, shadow):
    """Amounts are pre-tax, posted at actual invoice prices, not ordered prices."""
    po, sku, currency = (row.get(k) or entry.get(k) for k in ("po", "sku", "currency"))
    stored_q, stored_n = number(entry.get("qty_left")), number(entry.get("net_left"))
    if entry and (stored_q is None or stored_n is None):
        issues.add("INVALID_REGISTER")
    if not row["origin"]:
        issues.add("MISSING_OPENING")
    elif row["origin"] == "incomplete":
        issues.add("INCOMPLETE_LEGACY")
    elif row["origin"] == "legacy" and confirmation is None:
        issues.add("UNCONFIRMED_LEGACY")
    if confirmation is not None and not same_facts(document(confirmation), row):
        issues.add("CONFIRMATION_MISMATCH")
    q, p, u, v = (number(row.get(k)) for k in FACTS)
    expected_q = expected_n = dq = dn = None
    if row["origin"] in ("legacy", "import"):
        if not same_facts(entry, row):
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
    parity = po_lines.compare(entry, shadow, number, issues)
    status = (
        "BALANCED"
        if not issues
        else "UNVERIFIED"
        if issues <= {"INCOMPLETE_LEGACY", "UNCONFIRMED_LEGACY"}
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
        parity=parity,
        sql_balance=pair(number(shadow["qty_left"]), number(shadow["net_left"]))
        if shadow
        else pair(None, None),
        ordered=pair(q, q * p if q is not None and p is not None else None),
        prior=pair(u, v),
        posted=pair(*posted) if "INVALID_POSTING" not in issues else pair(None, None),
        expected=pair(expected_q, expected_n),
        recorded=pair(stored_q, stored_n),
        difference=pair(dq, dn),
    )


def snapshot(c, org):
    """All reads use the caller's single consistent database snapshot."""
    return evaluate(read_evidence(c, org))


def evaluate(facts, *, previous=None, decisions=None):
    """Full workspace, or the proven posting delta with its verified opening spend."""
    entries = {ref: document(body) for ref, body in facts.register.items()}
    openings = facts.openings
    confirmations = {ref: r["facts"] for ref, r in facts.confirmations.items()}
    shadows = facts.lines
    issues = defaultdict(set)
    index = {}
    by_ref = {}
    for ref in sorted(entries.keys() | openings.keys() | shadows.keys()):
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
    paid, count, gaps = read_postings(facts, issues, index, by_ref, decisions)
    if previous is not None:
        for ref, (q, n) in previous.items():
            paid[ref][0] += q
            paid[ref][1] += n
    if not by_ref:
        gaps["EMPTY_REGISTER"] += 1
    lines = [
        compare(
            openings.get(ref, {"ref": ref, "origin": None}),
            entries.get(ref, {}),
            paid[ref],
            issues[ref],
            confirmations.get(ref),
            shadows.get(ref),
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


@dataclass(frozen=True, slots=True, repr=False)
class PostingProof:
    transaction: RootTransaction
    before: Evidence
    checks: list[dict]
    spent: dict[int, tuple[Decimal, Decimal]]


def check_claims(c, org, locked, claims, decisions):
    """Check the whole ledger; carry proven spend only for the requested lines."""
    with localcontext() as ctx:
        ctx.prec = 64
        facts = read_evidence(c, org)
        evidence = {r["ref"]: r for r in evaluate(facts, decisions=decisions)["lines"]}
        checks = list(_claims(locked, claims, evidence))
        spent = {}
        for check in checks:
            if check["ok"]:
                ref = check["ref"]
                previous = evidence[ref]["posted"]
                spent[ref] = (number(previous["qty"]), number(previous["net"]))
    transaction = c.get_transaction()
    if transaction is None:
        raise RuntimeError("Posting requires a transaction")
    return PostingProof(transaction, facts, checks, spent)


def _claims(locked, claims, evidence):
    """In the caller's writer transaction, prove the entire bundle before any debit.

    Only receipts and discrepancies attributable to a requested line can stop it.
    Never turn the workspace summary into an organisation-wide posting switch.
    """
    refs = defaultdict(list)
    for ref, record in locked.items():
        refs[key(record)].append(ref)
    seen = set()
    for claim in sorted(claims, key=key):
        po, sku = target = key(claim)
        matches = refs[target]
        row = evidence[matches[0]] if len(matches) == 1 else None
        issues = set(row["issues"]) if row else {"AMBIGUOUS_TARGET"}
        if target in seen:
            issues.add("DUPLICATE_TARGET")
        seen.add(target)
        if row and key(row) != target:
            issues.add("WRONG_LINE")
        expected = row["expected"] if row else pair(None, None)
        actual = row["recorded"] if row else pair(None, None)
        for unit in ("qty", "net"):
            amount, limit = number(claim[unit]), number(expected[unit])
            if amount is None or amount <= 0 or (limit is not None and amount > limit):
                issues.add("UNSUPPORTED_CLAIM")
        detail = f"{po} / {sku}: "
        if issues:
            detail += (
                "Posting held. Reconcile this PO line before retrying: "
                + ", ".join(sorted(issues)).lower().replace("_", " ")
            )
        else:
            detail += "The register and SQL line match the opening less prior use and posted invoices."
        yield dict(
            label="Posting reconciliation",
            rule="R30",
            ok=not issues,
            detail=detail,
            source="PO opening / decision / posting receipt / current register / SQL line",
            control_version="posting-v3",
            parity=row["parity"] if row else None,
            sql_balance=row["sql_balance"] if row else pair(None, None),
            po=po,
            sku=sku,
            ref=row["ref"] if row else None,
            expected=expected,
            actual=actual,
            units="quantity and pre-tax net",
            currency=row["currency"] if row else None,
            issues=sorted(issues),
            claim=pair(number(claim["qty"]), number(claim["net"])),
        )


def changed(before, after, keys, *, append=False):
    """Only the named keys may change. Counts alone miss equal-and-opposite drift."""
    if append:
        if not keys.isdisjoint(before):
            raise RuntimeError("Posting already exists")
    elif not keys <= before.keys():
        raise RuntimeError("Missing prior evidence")
    if (
        not keys <= after.keys()
        or after.keys() - keys != before.keys() - keys
        or any(after[k] != v for k, v in before.items() if k not in keys)
    ):
        raise RuntimeError("Unexpected change to posting evidence")
    return {k: after[k] for k in keys}


def staged(before, after, job, refs):
    """Prove the exact write set, then return actual staged rows, not predicted writes."""
    if (
        before.org != after.org
        or before.openings != after.openings
        or before.confirmations != after.confirmations
    ):
        raise RuntimeError("Opening evidence changed during posting")
    if (
        after.jobs.get(job, (None, None))[0] != "APPROVED"
        or before.jobs.get(job, (None, None))[0] == "APPROVED"
    ):
        raise RuntimeError("Expected one new approval")
    targets = {(job, ref) for ref in refs}

    def check_facts(left, right):
        if left.keys() != right.keys() or any(
            left[k] != right[k] for k in left if k not in po_lines.BALANCES
        ):
            raise RuntimeError("Order facts changed during posting")

    # On claimed rows the worker may change only the remaining units and net.
    # Comparing the two copies with each other cannot detect a coordinated rewrite.
    register = changed(before.register, after.register, refs)
    lines = changed(before.lines, after.lines, refs)
    for ref in refs:
        check_facts(document(before.register[ref]), document(register[ref]))
        check_facts(before.lines[ref], lines[ref])
    return Evidence(
        org=after.org,
        register=register,
        openings={ref: after.openings[ref] for ref in refs},
        confirmations={
            ref: after.confirmations[ref] for ref in refs if ref in after.confirmations
        },
        lines=lines,
        jobs=changed(before.jobs, after.jobs, {job}),
        receipts=changed(before.receipts, after.receipts, targets, append=True),
        journal=changed(before.journal, after.journal, targets, append=True),
    )


def assert_posted(c, org, job, proof):
    """Reread all evidence; only unchanged history can avoid another calculation."""
    if (
        not proof.transaction.is_active
        or c.get_transaction() is not proof.transaction
        or org != proof.before.org
    ):
        raise RuntimeError("Posting transaction changed")
    checks = proof.checks
    refs = {check["ref"] for check in checks}
    if not refs or len(refs) != len(checks) or not all(check["ok"] for check in checks):
        raise RuntimeError("Unproved posting")
    delta = staged(proof.before, read_evidence(c, org), job, refs)
    with localcontext() as ctx:
        ctx.prec = 64
        result = evaluate(delta, previous={ref: proof.spent[ref] for ref in refs})
        if result["exceptions"] or result["postings"] != len(refs):
            raise RuntimeError("Inconsistent posting evidence")
        after = {row["ref"]: row for row in result["lines"]}
        for check in checks:
            ref = check["ref"]
            row = after[ref]
            receipt = delta.receipts[job, ref]
            if receipt["origin"] != "decision" or key(receipt) != key(check):
                raise RuntimeError("Inconsistent posting evidence")
            for unit in ("qty", "net"):
                amount = number(check["claim"][unit])
                if (
                    number(receipt[unit]) != amount
                    or number(row["recorded"][unit])
                    != number(check["expected"][unit]) - amount
                ):
                    raise RuntimeError("Posting does not match decision")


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
