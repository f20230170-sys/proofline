"""Keep an append-only posting witness and separately attested legacy openings."""

from alembic import op

revision = "003_posting_evidence"
down_revision = "002_order_openings"


def upgrade():
    pg = op.get_bind().dialect.name == "postgresql"
    # A ref may be replaced only before the first approval, together with its evidence.
    op.execute("""create table opening_confirmations (
        org text not null, ref int not null, facts text not null, actor text not null,
        confirmed double precision not null, primary key(org,ref),
        foreign key(org,ref) references po_openings(org,ref) on delete cascade,
        foreign key(org,actor) references members(org,username))""")
    # Use the same storage type as the numeric journal. Snapshot history once,
    # not on restart: the migration neither spends nor certifies legacy capacity.
    op.execute("""create table posting_receipts (
        org text not null, job text not null, ref int not null, po text not null,
        sku text not null, qty numeric not null, net numeric not null,
        origin text not null check(origin in ('backfill','decision')),
        primary key(org,job,ref), foreign key(org,job) references jobs(org,id),
        foreign key(org,ref) references procurement(org,ref))""")
    op.execute("""insert into posting_receipts(org,job,ref,po,sku,qty,net,origin)
        select org,job,ref,po,sku,qty,net,'backfill' from item_allocations""")
    # Protect receipts against ordinary SQL changes, not the database owner.
    if pg:
        op.execute("""create function deny_receipt_change() returns trigger
        language plpgsql as $$ begin
          raise exception 'Posting receipts are append-only';
        end; $$""")
        op.execute("""create trigger immutable_receipts before update or delete
            on posting_receipts for each row execute function deny_receipt_change()""")
    else:
        # SQLite REPLACE would otherwise bypass DELETE triggers with default pragmas.
        op.execute("""create trigger deny_receipt_replace before insert on posting_receipts
            when exists(select 1 from posting_receipts
                where org=new.org and job=new.job and ref=new.ref)
            begin select raise(abort,'Posting receipts are append-only'); end""")
        for action in ("update", "delete"):
            op.execute(f"""create trigger no_receipt_{action} before {action} on posting_receipts
                begin select raise(abort,'Posting receipts are append-only'); end""")


def downgrade():
    raise RuntimeError("Restore a backup rather than discarding posting evidence.")
