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


def active_demo(c):
    return c.scalar(text("select org from demo_runs order by generation desc limit 1")) or "local"


def create_demo(c):
    """Called only under the application writer lock, in the seed transaction."""
    generation = c.scalar(text("select coalesce(max(generation),0)+1 from demo_runs"))
    org = f"local-run-{generation}"
    c.execute(text("insert into organisations(id) values(:org)"), {"org": org})
    c.execute(
        text("insert into members values(:org,'demo','demo',0)"), {"org": org}
    )
    c.execute(
        text("insert into demo_runs(generation,org) values(:n,:org)"),
        {"n": generation, "org": org},
    )
    return org


def provision(c, members):
    """Register identities for audit FKs. A DB row alone never grants API access."""
    orgs = {m.org for m in members}
    if (
        not members
        and c.execute(
            text("""select 1 from organisations where id!='local'
                 and id not in (select org from demo_runs) limit 1""")
        ).scalar()
    ):
        raise RuntimeError(
            "Named companies require PROOFLINE_ACCESS_FILE. Use a fresh demo ledger."
        )
    if orgs and orgs.intersection(c.scalars(text("select org from demo_runs"))):
        raise RuntimeError("A demo ledger cannot become a named workspace")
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
