"""Shadow the register once. No balance recalculation or posting history changes."""

import json
from decimal import Decimal

from alembic import op
from sqlalchemy import text

from migrations.po_projection_v1 import project

revision = "004_po_lines"
down_revision = "003_posting_evidence"


def existing(c):
    for org, ref, raw in c.execute(
        text("select org,ref,body from procurement order by org,ref")
    ):
        try:
            body = json.loads(raw, parse_float=Decimal)
        except (TypeError, ValueError, RecursionError):
            continue
        if isinstance(body, dict):
            yield org, ref, body


def upgrade():
    c = op.get_bind()
    # A header is the supplier snapshot on this PO, not a mutable vendor directory.
    op.execute("""create table po_orders (
        org text not null references organisations(id), po text not null,
        vendor_id text, vendor text, status text, currency text, po_status text, tax_id text,
        primary key(org,po))""")
    # SQLite's NUMERIC affinity can silently convert a decimal into binary floating point.
    amount = "numeric" if c.dialect.name == "postgresql" else "text"
    op.execute(f"""create table po_lines (
        org text not null, po text not null, sku text not null, ref int not null,
        description text, quantity {amount}, price {amount}, prior_qty {amount}, prior_net {amount},
        qty_left {amount}, net_left {amount},
        primary key(org,po,sku), unique(org,ref),
        foreign key(org,po) references po_orders(org,po) on delete cascade,
        foreign key(org,ref) references procurement(org,ref) on delete cascade)""")
    project(c, existing(c))


def downgrade():
    # Safe ONLY while the original register receives every write. Preserve 001–003.
    op.drop_table("po_lines")
    op.drop_table("po_orders")
