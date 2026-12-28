"""Frozen 004 register-to-SQL projection used by upgrade and validated imports.

Keep the migration runnable: a different register layout needs its own version.
"""

from decimal import Decimal, InvalidOperation

from sqlalchemy import text

ORDER_FIELDS = ("vendor_id", "vendor", "status", "currency", "po_status", "tax_id")
FACTS = ("quantity", "price", "prior_qty", "prior_net")
BALANCES = ("qty_left", "net_left")


def decimal_text(value):
    """Preserve exact capacity (including products with eight fractional places)."""
    try:
        n = Decimal(str(value))
    except (InvalidOperation, ValueError):
        return None
    if not n.is_finite() or not -16 <= n.as_tuple().exponent <= 28 or n.adjusted() > 27:
        return None
    return format(n, "f")


def project(c, records):
    """Copy current capacity, not the opening. Never replay historical allocations."""
    orders = {}
    lines = []
    for org, ref, row in records:
        po, sku = row.get("po"), row.get("sku")
        if not all(isinstance(k, str) and k.strip() for k in (po, sku)):
            # Leave the damaged original intact and visible as a reconciliation gap.
            continue
        order = dict(org=org, po=po, **{k: row.get(k) for k in ORDER_FIELDS})
        if orders.setdefault((org, po), order) != order:
            raise ValueError(
                "Conflicting order headers; restore a verified register before upgrading"
            )
        lines.append(
            dict(
                org=org,
                po=po,
                sku=sku,
                ref=ref,
                description=row.get("description"),
                **{k: decimal_text(row.get(k)) for k in (*FACTS, *BALANCES)},
            )
        )
    if lines:
        c.execute(
            text("""insert into po_orders(org,po,vendor_id,vendor,status,currency,po_status,tax_id)
            values(:org,:po,:vendor_id,:vendor,:status,:currency,:po_status,:tax_id)"""),
            list(orders.values()),
        )
        c.execute(
            text("""insert into po_lines
            (org,po,sku,ref,description,quantity,price,prior_qty,prior_net,qty_left,net_left)
            values(:org,:po,:sku,:ref,:description,:quantity,:price,:prior_qty,:prior_net,:qty_left,:net_left)"""),
            lines,
        )
