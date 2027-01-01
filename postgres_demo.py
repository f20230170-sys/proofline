"""Isolated native walkthrough. Never use the operator's configured database."""

import os
import sys

import uvicorn

from temporary_pg import binaries, connection_pool, disposable_pg


def serve(mode):
    if mode not in ("--demo", "--teams"):
        raise SystemExit("Use bash run.sh --demo or --teams.")
    tools = binaries()
    if not tools:
        raise SystemExit(
            "PostgreSQL tools missing. Add pg_config or initdb to PATH; see README.md."
        )
    with disposable_pg(tools) as cluster, connection_pool(cluster) as db:
        with db.begin() as c:
            # Only this private cluster can be provisioned automatically.
            if c.exec_driver_sql(
                "SELECT 1 FROM pg_available_extensions WHERE name='vector'"
            ).scalar():
                c.exec_driver_sql("CREATE EXTENSION vector")
            elif os.getenv("EMBEDDINGS") == "1":
                raise SystemExit("Install pgvector to run with embeddings enabled.")
        os.environ["DATABASE_URL"] = cluster.url.render_as_string(hide_password=False)
        print("Temporary PostgreSQL ledger. Stopping the demo discards this session.")
        if mode == "--demo" and os.getenv("PROOFLINE_PORTFOLIO") == "1":
            import portfolio_demo

            portfolio_demo.main(cluster)
        uvicorn.run(
            "app:app",
            host="127.0.0.1",
            port=8000,
            access_log=False,
            proxy_headers=False,
        )


if __name__ == "__main__":
    serve(sys.argv[1] if len(sys.argv) == 2 else "")
