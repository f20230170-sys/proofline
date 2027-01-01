"""Isolate extraction cache effects from ledger state and optional provider loading."""

import argparse
import json
import os
import sys
from statistics import median
from tempfile import TemporaryDirectory

from sqlalchemy import create_engine, event

from evaluation.worker import replay

from .report import suite
from .worker import SUITES, inputs


def paired(dataset="marlin"):
    if "app" in sys.modules:
        raise RuntimeError("Use a fresh process")
    for name in list(os.environ):
        if name not in {
            "PATH",
            "LANG",
            "LC_ALL",
            "TMPDIR",
            "TESSDATA_PREFIX",
            "OMP_THREAD_LIMIT",
        }:
            del os.environ[name]
    with TemporaryDirectory() as tmp:
        os.environ.update(
            DATABASE_URL="sqlite:///" + tmp + "/first.db",
            LANGSMITH_TRACING="false",
            LANGCHAIN_TRACING_V2="false",
        )
        import app

        key, labels, hashes = suite(dataset)
        pdfs, orders = inputs(dataset)
        cold, seed = replay(app, pdfs, orders, [])
        app.db.dispose()
        app.db = create_engine("sqlite:///" + tmp + "/second.db")
        event.listen(app.db, "connect", app.integrity)
        try:
            warm, _ = replay(app, pdfs, orders, seed)
        finally:
            app.db.dispose()
        if any(x["hit"] for x in cold) or any(x["calls"] for x in cold + warm):
            raise ValueError("Invalid control")
        if any(
            x["digest"] != h
            or y["digest"] != h
            or x["decision"] != y["decision"]
            or x["data"] != y["data"]
            for h, x, y in zip(hashes, cold, warm, strict=True)
        ):
            raise ValueError("Cache parity lost")

        def timing(rows):
            times = sorted(r["ms"] for r in rows)
            return dict(medianMs=round(median(times), 2), p95Ms=round(times[-1], 2))

        hits = [i for i, x in enumerate(warm) if x["hit"]]
        return dict(
            manifest=key,
            n=len(labels),
            hits=[labels[i]["case"] for i in hits],
            empty=timing(cold),
            seeded=timing(warm),
            sameDecisions=True,
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--suite", choices=SUITES, default="marlin")
    print(json.dumps(paired(parser.parse_args().suite), indent=2, allow_nan=False))
