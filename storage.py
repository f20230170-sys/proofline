"""Upgrade the application DB under the same startup lock as register seeding."""

from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import text


def migrate(c):
    cfg = Config()
    cfg.set_main_option("script_location", str(Path(__file__).parent / "migrations"))
    cfg.attributes["connection"] = c
    command.upgrade(cfg, "head")


def provision(c, members):
    """Register identities for audit FKs. A DB row alone never grants API access."""
    orgs = {m.org for m in members}
    if (
        not members
        and c.execute(
            text("select 1 from organisations where id!='local' limit 1")
        ).scalar()
    ):
        raise RuntimeError(
            "Named companies require PROOFLINE_ACCESS_FILE. Use a fresh demo ledger."
        )
    for org in sorted(orgs):
        c.execute(
            text("insert into organisations(id) values(:org) on conflict do nothing"),
            {"org": org},
        )
    for m in members:
        c.execute(
            text("""insert into members(org,username,role,limit_inr)
        values(:org,:name,:role,:amount) on conflict(org,username)
        do update set role=excluded.role,limit_inr=excluded.limit_inr"""),
            {"org": m.org, "name": m.user, "role": m.role, "amount": m.limit_inr},
        )
