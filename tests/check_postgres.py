"""Full local regression on a disposable PostgreSQL instance, never a supplied URL."""

import os
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from sqlalchemy import create_engine
from temporary_pg import binaries, connection_pool, disposable_pg


def verify():
    if (
        os.environ.get("TEST_DATABASE_URL")
        or os.environ.get("DATABASE_URL") != "sqlite:///:memory:"
    ):
        sys.exit("Use bash run.sh --check-postgres for an isolated environment.")
    tools = binaries()
    if not tools:
        sys.exit(
            "PostgreSQL tools missing. Put the matching pg_config on PATH; see README.md."
        )
    with disposable_pg(tools) as cluster, TemporaryDirectory() as tmp:
        # The helper verifies data_directory before any database is created.
        with (
            connection_pool(cluster) as db,
            db.connect().execution_options(isolation_level="AUTOCOMMIT") as c,
        ):
            c.exec_driver_sql("CREATE DATABASE proof_test")
        url = cluster.url.set(database="proof_test", query={})
        engine = create_engine(url)
        try:
            with engine.begin() as c:
                if not c.exec_driver_sql(
                    "SELECT 1 FROM pg_available_extensions WHERE name='vector'"
                ).scalar():
                    sys.exit(
                        "This PostgreSQL installation lacks pgvector. See README.md."
                    )
                c.exec_driver_sql("CREATE EXTENSION vector")
                print(
                    "PostgreSQL",
                    c.exec_driver_sql("SHOW server_version").scalar(),
                    "with vector in temporary cluster",
                    flush=True,
                )
        finally:
            engine.dispose()
        report = Path(tmp) / "tests.xml"
        env = dict(
            os.environ, TEST_DATABASE_URL=url.render_as_string(hide_password=False)
        )
        subprocess.run(
            [
                sys.executable,
                "-m",
                "pytest",
                "-q",
                "--tb=short",
                f"--junitxml={report}",
            ],
            env=env,
            check=True,
        )
        subprocess.run([sys.executable, "tests/check_plan.py", str(report)], check=True)


if __name__ == "__main__":
    verify()
