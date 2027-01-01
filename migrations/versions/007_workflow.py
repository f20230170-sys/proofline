"""Same-database workflow cursors, liveness and local business receipts."""

import sqlalchemy as sa
from alembic import op

revision = "007_workflow"
down_revision = "006_retrieval"


def upgrade():
    op.add_column(
        "outbox",
        sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"),
    )
    op.add_column(
        "outbox", sa.Column("retry_at", sa.Float(), nullable=False, server_default="0")
    )
    op.create_index("ix_outbox_due", "outbox", ["org", "sent", "retry_at", "id"])
    op.execute("""create table workflow_runs (
        org text not null, job text not null, seq integer not null,
        stage text not null, revision int not null, snapshot text not null,
        primary key(org,job),
        foreign key(org,job) references jobs(org,id) on delete cascade)""")
    op.execute("""create table workflow_events (
        org text not null, job text not null, seq integer not null, stage text not null,
        revision int not null, attempt int not null, occurred double precision not null,
        primary key(org,job,seq),
        foreign key(org,job) references workflow_runs(org,job) on delete cascade)""")
    op.execute("""create table worker_heartbeat (
        org text primary key references organisations(id) on delete cascade,
        observed double precision not null)""")
    op.execute("""create table local_receipts (
        org text not null references organisations(id) on delete cascade,
        category text not null, event_key text not null, body text not null,
        occurred double precision not null, primary key(org,category,event_key))""")


def downgrade():
    op.drop_index("ix_outbox_due", table_name="outbox")
    op.drop_column("outbox", "retry_at")
    op.drop_column("outbox", "attempts")
    for table in (
        "local_receipts",
        "worker_heartbeat",
        "workflow_events",
        "workflow_runs",
    ):
        op.drop_table(table)
