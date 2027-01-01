"""Retain each completed demo workspace; the newest one is active."""

from alembic import op

revision = "008_demo_runs"
down_revision = "007_workflow"


def upgrade():
    op.execute("""create table demo_runs(
        generation bigint primary key,
        org text unique not null references organisations(id) on delete cascade)""")


def downgrade():
    op.drop_table("demo_runs")
