"""Local end-to-end replay, one architecture per disposable ledger."""

import json
import os
import sys
from tempfile import TemporaryDirectory
from time import perf_counter

from evaluation.corpus import digest

from .corpus import inputs


def run(arm, path):
    if arm not in ("rules", "hybrid") or "app" in sys.modules:
        raise ValueError("Use a fresh worker")
    hybrid = arm == "hybrid"
    # Drop credentials, workspace routes, tracing, optional transports and readers.
    for key in list(os.environ):
        if key not in {"PATH", "LANG", "LC_ALL", "TMPDIR", "OMP_THREAD_LIMIT"} and not (
            hybrid and key in {"PROOFLINE_DECIDE_DIR", "PROOFLINE_BGE_DIR"}
        ):
            del os.environ[key]
    os.environ.update(
        DATABASE_URL=f"sqlite:///{path}/harbor.db",
        PROOFLINE_READER="off",
        EMBEDDINGS="1" if hybrid else "0",
        HF_HUB_OFFLINE="1",
        TRANSFORMERS_OFFLINE="1",
        LANGSMITH_TRACING="false",
    )
    import app

    if hybrid:
        from select import select
        from types import SimpleNamespace
        from unittest.mock import patch

        import semantic
        import system_one

        # Exclude one-time CPU checkpoint loading. These words are not scored.
        semantic.worker.encode("sample", ["paper", "pencil"])
        # Only the neutral startup probe gets a longer wait for cold disk I/O.
        # Use the real model, subprocess and select; default deadlines on all PDFs.
        startup = SimpleNamespace(
            select=lambda read, write, err, _: select(read, write, err, 180)
        )
        with patch.object(system_one, "select", startup):
            system_one.reader.predict(
                os.environ["PROOFLINE_DECIDE_DIR"], "sample", ["paper", "pencil"]
            )
    docs, orders = inputs()
    app.init()
    with app.db.begin() as conn:
        app.lock(conn)
        app.register(conn, orders[1:], orders[0])
    for raw in docs:
        start = perf_counter()
        job = app.submit(raw, "invoice.pdf")
        claim = app.claim()
        if not claim or claim.id != job:
            raise RuntimeError("Unexpected claim")
        app.process(claim)
        row = app.detail(job)
        ms = round((perf_counter() - start) * 1000, 2)
        ex = row.get("ex") or {}
        info = ex.get("routing", {}).get("matching", {})
        if row["digest"] != digest(raw) or ex.get("cached"):
            raise ValueError("Different PDF or cache hit")
        print(
            json.dumps(
                dict(
                    digest=row["digest"],
                    ms=ms,
                    status=row["status"],
                    description=ex["data"]["items"][0]["description"],
                    backend=info.get("backend"),
                    pool=info.get("eligible"),
                    calls=[(x["model"], x["status"]) for x in ex["calls"]],
                    shown=[r["po"] for r in ex.get("candidates", [])],
                )
            ),
            flush=True,
        )
    app.db.dispose()


if __name__ == "__main__":
    with TemporaryDirectory() as tmp:
        run(sys.argv[1], tmp)
