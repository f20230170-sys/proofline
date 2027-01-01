"""Disposable loopback PostgreSQL for synthetic demos and regression tests. Never accept a server, URL or data directory."""

import os
import secrets
import shutil
import socket
import subprocess
import sysconfig
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory

from sqlalchemy import URL, create_engine


def binaries():
    # Prefer packaged tools when installed. Otherwise use the local PostgreSQL installation.
    candidates = [
        Path(sysconfig.get_path("purelib")) / "pgserver" / "pginstall" / "bin"
    ]
    config = shutil.which("pg_config")
    if config:
        candidates.append(
            Path(subprocess.check_output([config, "--bindir"], text=True).strip())
        )
    if binary := shutil.which("initdb"):
        candidates.append(Path(binary).parent)
    return next(
        (
            p
            for p in candidates
            if all((p / n).is_file() for n in ("postgres", "initdb", "pg_ctl"))
        ),
        None,
    )


class Cluster:
    """One private data directory, only a random loopback port, no existing service."""

    def __init__(self, tools, scratch):
        self.tools = tools
        self.data = scratch / "data"
        self.log = scratch / "server.log"
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
        self.url = URL.create(
            "postgresql+psycopg",
            username="outage",
            password=secrets.token_hex(24),
            host="127.0.0.1",
            port=port,
            database="postgres",
            query={"connect_timeout": "3"},
        )
        auth = scratch / "init"
        auth.write_text(self.url.password + "\n")
        self.run(
            "initdb",
            "-U",
            "outage",
            "--auth=scram-sha-256",
            f"--pwfile={auth}",
            "--no-locale",
            "--encoding=UTF8",
        )
        auth.unlink()

    def run(self, name, *args):
        # Never inherit PGDATA, connection defaults or other application secrets.
        subprocess.run(
            [self.tools / name, "-D", self.data, *args],
            check=True,
            stdout=subprocess.DEVNULL,
            text=True,
            timeout=40,
            env={"PATH": os.defpath, "LC_ALL": "C", "TZ": "UTC"},
        )

    def start(self):
        self.run(
            "pg_ctl",
            "-w",
            "-t",
            "25",
            "-l",
            self.log,
            "-o",
            f"-h 127.0.0.1 -k '' -p {self.url.port} -c fsync=on -c synchronous_commit=on",
            "start",
        )

    def stop(self, mode="fast"):
        self.run("pg_ctl", "-w", "-t", "25", "-m", mode, "stop")


@contextmanager
def disposable_pg(tools):
    with TemporaryDirectory(prefix="proof-outage-") as tmp:
        cluster = Cluster(tools, Path(tmp))
        try:
            cluster.start()
            yield cluster
        finally:
            if (cluster.data / "postmaster.pid").exists():
                cluster.stop()


@contextmanager
def connection_pool(cluster):
    db = create_engine(cluster.url, pool_pre_ping=True)
    try:
        with db.begin() as c:
            if not cluster.data.samefile(
                c.exec_driver_sql("show data_directory").scalar_one()
            ):
                raise RuntimeError("Unexpected database process")
        yield db
    finally:
        db.dispose()
