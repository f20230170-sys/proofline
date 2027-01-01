"""Dedicated, offline worker process. Do not load the API in the caller's environment."""

import json
import os
import socket
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter_ns
from unittest.mock import patch

from sqlalchemy import create_engine, event

from .corpus import corpus, digest


def replay(app, pdfs, orders, seed):
    """Populate a new ledger with only the register and optional extraction evidence."""
    app.init()
    with app.db.begin() as c:
        app.lock(c)
        settings = app.settings(c)
        if settings["tolerance"] != "2" or settings["version"] != 1:
            raise ValueError("Cannot compare different financial policies")
        app.register(c, orders[1:], orders[0])
        for key, body in seed:
            app.sql(
                c,
                "insert into cache(key_id,body,org) values(:k,:b,:org)",
                k=key,
                b=body,
            )
    results = []
    for raw in pdfs:
        start = perf_counter_ns()
        job = app.submit(raw, "invoice.pdf")
        claim = app.claim()
        if not claim or claim.id != job:
            raise RuntimeError("Unexpected ledger state")
        app.process(claim)
        row = app.detail(job)
        elapsed = perf_counter_ns() - start
        if row["digest"] != digest(raw):
            raise RuntimeError("Submitted document changed")
        ex = row.get("ex") or {}
        results.append(
            dict(
                digest=row["digest"],
                decision=row["status"],
                data=ex.get("data") or {},
                checks=row["checks"],
                calls=len(ex.get("calls", [])),
                hit=bool(ex.get("cached")),
                ms=elapsed / 1_000_000,
            )
        )
    with app.db.begin() as c:
        cache = list(app.sql(c, "select key_id,body from cache where org=:org"))
    return results, cache


def drop_total(reader):
    """Negative control at extraction, *before* caching and deterministic validation."""

    def read(raw):
        result = reader(raw)
        result["data"]["total"] = ""
        return result

    return read


def isolated(candidate):
    # Standalone worker only: never reconfigure a running server or test fixture.
    if "app" in sys.modules or candidate not in ("local", "drop-total"):
        raise RuntimeError("Expected a fresh offline evaluation process")
    for key in list(os.environ):
        if key not in {
            "PATH",
            "SYSTEMROOT",
            "LANG",
            "LC_ALL",
            "TMPDIR",
            "TESSDATA_PREFIX",
        }:
            del os.environ[key]
    os.environ.update(LANGSMITH_TRACING="false", LANGCHAIN_TRACING_V2="false")
    if "langgraph" in sys.modules:
        raise RuntimeError("Tracing must be disabled before loading the graph")
    blocked = []

    def offline(*args, **kwargs):
        blocked.append(True)
        raise RuntimeError("Offline evaluation forbids network calls")

    with (
        TemporaryDirectory() as tmp,
        patch.object(socket.socket, "connect", offline),
        patch.object(socket.socket, "connect_ex", offline),
    ):
        os.environ["DATABASE_URL"] = "sqlite:///" + str(Path(tmp) / "cold.db")
        import app

        key, policy, _, pdfs, orders = corpus()
        if (
            app.pg
            or Path(app.db.url.database).resolve() != Path(tmp, "cold.db").resolve()
        ):
            raise RuntimeError("Expected disposable SQLite ledger")
        if candidate == "drop-total":
            app.extract = drop_total(app.extract)
        runs = {}
        cache = []
        for mode in policy["modes"]:
            if mode == "warm":
                app.db = create_engine("sqlite:///" + str(Path(tmp) / "warm.db"))
                event.listen(app.db, "connect", app.integrity)
            try:
                runs[mode], cache = replay(app, pdfs, orders, cache)
            finally:
                app.db.dispose()
        if blocked:
            raise RuntimeError("Unexpected outbound request")
        return dict(manifest=key, candidate=candidate, runs=runs)


if __name__ == "__main__":
    print(json.dumps(isolated(sys.argv[1]), allow_nan=False))
