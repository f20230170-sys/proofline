"""Find in-scope open orders when no order number was printed."""

from alembic import op

revision = "005_order_lookup"
down_revision = "004_po_lines"


def upgrade():
    op.create_index(
        "ix_po_orders_scope",
        "po_orders",
        ["org", "vendor_id", "currency", "po_status", "po"],
    )


def downgrade():
    op.drop_index("ix_po_orders_scope", table_name="po_orders")
