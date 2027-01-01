"""Parallel PO storage. Never use the shadow to select a PO or grant capacity."""

from decimal import Decimal, localcontext

from sqlalchemy import text

from migrations.po_projection_v1 import BALANCES, FACTS, ORDER_FIELDS, project


def replace(c, org, register):
    c.execute(text("delete from po_orders where org=:org"), dict(org=org))
    project(c, ((org, ref, row) for ref, row in enumerate(register)))


def inspect_lines(c, org):
    return {
        r["ref"]: r
        for r in c.execute(
            text("""
            select l.*,h.vendor_id,h.vendor,h.status,h.currency,h.po_status,h.tax_id
            from po_lines l left join po_orders h on (h.org=l.org and h.po=l.po)
            where l.org=:org"""),
            dict(org=org),
        ).mappings()
    }


def compare(entry, row, number, issues):
    """A matching copy can still have unverified legacy origins or bad receipts."""
    if row is None:
        issues.add("MISSING_SQL_LINE")
        return "MISMATCH"
    errors = set()
    if any(
        entry.get(k) != row[k] for k in ("po", "sku", "description", *ORDER_FIELDS)
    ) or any(number(entry.get(k)) != number(row[k]) for k in FACTS):
        errors.add("SQL_FACT_DRIFT")
    if any(
        number(row[k]) is None or number(row[k]) != number(entry.get(k))
        for k in BALANCES
    ):
        errors.add("SQL_BALANCE_DRIFT")
    if errors:
        issues.update(errors)
        return "MISMATCH"
    if (
        any(number(row[k]) is None for k in FACTS)
        or not row["vendor_id"]
        or not row["currency"]
    ):
        return "INCOMPLETE"
    return "MATCH"


def debit(c, org, ref, allocation):
    """Spend from SQL's own pre-write capacity, never overwrite it from the JSON."""
    params = dict(org=org, ref=ref, po=allocation["po"], sku=allocation["sku"])
    target = "where org=:org and po=:po and sku=:sku and ref=:ref"
    lock = " for update" if c.dialect.name == "postgresql" else ""
    q, n = c.execute(
        text("select qty_left,net_left from po_lines " + target + lock), params
    ).one()
    with localcontext() as ctx:
        ctx.prec = 64
        left_q = Decimal(q) - Decimal(str(allocation["qty"]))
        left_n = Decimal(n) - Decimal(str(allocation["net"]))
    if min(left_q, left_n) < 0:
        raise RuntimeError("Negative parallel PO balance")
    result = c.execute(
        text("update po_lines set qty_left=:q,net_left=:n " + target),
        dict(**params, q=format(left_q, "f"), n=format(left_n, "f")),
    )
    if result.rowcount != 1:
        raise RuntimeError("Parallel PO debit failed")
