"""Capture opening facts, not the mutable amount left. Never replay a posting."""

import json
import re
from decimal import Decimal

import sqlalchemy as sa
from alembic import op

revision = "002_order_openings"
down_revision = "001_workspaces"


def upgrade():
    c = op.get_bind()
    # No SQLite NUMERIC affinity for opening facts: it can turn decimal strings into floats.
    amount = "numeric" if c.dialect.name == "postgresql" else "text"
    op.execute(f"""create table po_openings (
        org text not null, ref int not null, po text not null, sku text not null,
        vendor_id text, currency text, quantity {amount}, price {amount},
        prior_qty {amount}, prior_net {amount},
        origin text not null check(origin in ('legacy','import','incomplete')),
        primary key(org,ref),
        foreign key(org) references organisations(id))""")
    # 001 preserved the original JSON. A legacy ledger may only have remaining
    # capacity: never manufacture prior use or an order from a closing balance.
    batch = []
    for org, ref, raw in c.execute(sa.text("select org,ref,body from procurement")):
        try:
            row = json.loads(raw)
        except (TypeError, ValueError):
            row = {}
        if not isinstance(row, dict):
            row = {}
        record = dict(org=org, ref=ref, origin="legacy")
        for k in ("po", "sku", "vendor_id", "currency"):
            value = row.get(k)
            if not isinstance(value, str) or not value.strip():
                value = ""
                record["origin"] = "incomplete"
            record[k] = value
        for k in ("quantity", "price", "prior_qty", "prior_net"):
            value = str(row.get(k, "")).strip()
            if not re.fullmatch(r"-?[0-9]{1,12}(?:\.[0-9]{1,4})?", value):
                value = None
                record["origin"] = "incomplete"
            else:
                value = format(Decimal(value), "f")
            record[k] = value
        batch.append(record)
    if batch:
        c.execute(
            sa.text("""insert into po_openings
            (org,ref,po,sku,vendor_id,currency,quantity,price,prior_qty,prior_net,origin)
            values (:org,:ref,:po,:sku,:vendor_id,:currency,:quantity,:price,:prior_qty,:prior_net,:origin)"""),
            batch,
        )


def downgrade():
    raise RuntimeError("Restore a backup rather than dropping the opening evidence.")
