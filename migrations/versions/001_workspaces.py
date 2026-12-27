"""Scope pre-migration ledgers to local without resetting any balances."""

import json

import sqlalchemy as sa
from alembic import op

revision = "001_workspaces"
down_revision = None

# Keep the old bodies and bytes byte-for-byte. Scope natural keys, never the
# public job ID alone. New constraints are installed before swapping any table.
TABLES = {
    "settings": ("id,body", "id int,body text", "primary key(org,id)"),
    "procurement": ("ref,body", "ref int,body text", "primary key(org,ref)"),
    "files": ("digest,raw", "digest text,raw {binary}", "primary key(org,digest)"),
    "cache": ("key_id,body", "key_id text,body text", "primary key(org,key_id)"),
    "jobs": (
        "id,request_key,status,created,modified,body",
        "id text,request_key text,status text,created double precision,modified double precision,body text",
        "primary key(org,id),unique(org,request_key)",
    ),
    "outbox": (
        "id,body,sent",
        "id text,body text,sent int default 0",
        "primary key(org,id)",
    ),
}


def upgrade():
    c = op.get_bind()
    pg = c.dialect.name == "postgresql"
    existing = set(sa.inspect(c).get_table_names()) & TABLES.keys()
    if existing and existing != set(TABLES):
        raise RuntimeError(
            "Incomplete legacy ledger; restore from backup before upgrading"
        )
    op.execute("create table organisations(id text primary key)")
    op.execute("insert into organisations values('local')")
    op.execute("""create table members(
        org text not null references organisations(id), username text not null,
        role text not null check(role in ('maker','reviewer','manager','demo')),
        limit_inr bigint not null check(limit_inr>=0),
        primary key(org,username))""")
    op.execute("insert into members values('local','demo','demo',0)")
    for name, (cols, definition, pk) in TABLES.items():
        definition = definition.format(binary="bytea" if pg else "blob")
        op.execute(
            f"create table scoped_{name}({definition},org text not null references organisations(id),{pk})"
        )
        if name in existing:
            op.execute(
                f"insert into scoped_{name}({cols},org) select {cols},'local' from {name}"
            )
            op.drop_table(name)
        op.rename_table("scoped_" + name, name)
    op.execute("CREATE INDEX work_queue ON jobs(status,created)")
    op.execute("CREATE INDEX company_jobs ON jobs(org,created)")
    op.execute("""create table review_actions(
        org text not null,job text not null,sequence_no int not null,actor text not null,
        role text not null,limit_inr bigint not null,action text not null,result text not null,
        occurred double precision not null, primary key(org,job,sequence_no),
        foreign key(org,job) references jobs(org,id),
        foreign key(org,actor) references members(org,username))""")
    # PO register rows carry a stable import ordinal in the legacy schema.
    # Preserve it; live imports cannot replace a register after its first approval.
    op.execute("""create table item_allocations(
        org text not null, job text not null, ref int not null,
        po text not null,sku text not null,qty numeric not null,net numeric not null,
        primary key(org,job,ref), unique(org,job,po,sku),
        foreign key(org,job) references jobs(org,id),
        foreign key(org,ref) references procurement(org,ref),
        check(qty>0 and net>0))""")
    if existing:
        refs = {}
        for ref, body in c.execute(sa.text("select ref,body from procurement")):
            row = json.loads(body)
            refs[row["po"], row["sku"]] = ref
        # Rebuild evidence, not spending. Never subtract historical approval twice.
        for job, body in c.execute(
            sa.text("select id,body from jobs where status='APPROVED'")
        ):
            for a in json.loads(body).get("alloc", []):
                c.execute(
                    sa.text("""insert into item_allocations(org,job,ref,po,sku,qty,net)
                    values('local',:job,:ref,:po,:sku,:qty,:net)"""),
                    dict(
                        job=job,
                        ref=refs[a["po"], a["sku"]],
                        po=a["po"],
                        sku=a["sku"],
                        qty=a["qty"],
                        net=a["net"],
                    ),
                )


def downgrade():
    raise RuntimeError(
        "Cannot collapse distinct company ledgers. Restore the pre-upgrade backup."
    )
