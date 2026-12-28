"""Immutable policy editions and clauses. The vector extension is DBA-owned."""

from alembic import op

revision = "006_retrieval"
down_revision = "005_order_lookup"


def upgrade():
    op.execute("""create table policy_documents (
        org text not null references organisations(id) on delete cascade,
        document text not null, version int not null, title text not null,
        kind text not null, vendor text not null, starts text not null, ends text,
        digest text not null, author text not null, published float not null,
        primary key(org, document, version), unique(org,document,starts))""")
    op.execute("""create table policy_chunks (
        org text not null, document text not null, version int not null, part int not null,
        page int not null, section text not null, rule text not null, passage text not null,
        primary key(org,document,version,part),
        foreign key(org,document,version) references policy_documents(org,document,version)
        on delete cascade)""")
    op.create_index(
        "ix_effective_policy", "policy_documents", ["org", "vendor", "starts", "ends"]
    )
    op.create_index(
        "ix_policy_rule", "policy_chunks", ["org", "rule", "document", "version"]
    )
    if op.get_bind().dialect.name == "postgresql":
        # Allow upgrades on plain PostgreSQL without installing privileged extensions.
        op.execute("""DO $$
        BEGIN
          IF to_regtype('vector') IS NOT NULL AND EXISTS (SELECT 1 FROM pg_extension WHERE extname='vector') THEN
            CREATE TABLE retrieval_vectors (
              org text not null references organisations(id) on delete cascade,
              corpus text not null, model text not null, fingerprint text not null,
              embedding vector(384) not null,
              primary key(org,corpus,model,fingerprint));
            CREATE INDEX ix_retrieval_cosine ON retrieval_vectors USING hnsw (embedding vector_cosine_ops);
          END IF;
        END $$""")


def downgrade():
    if op.get_bind().dialect.name == "postgresql":
        op.execute("drop table if exists retrieval_vectors")
    op.drop_table("policy_chunks")
    op.drop_table("policy_documents")
