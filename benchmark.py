"""Run the local demo in a private temporary store. Explicitly disable external inference."""

import json
import math
import os
import statistics
import tempfile
import time

for k in [
    "PROOFLINE_DEPLOYMENT",
    "PROOFLINE_ACCESS_FILE",
    "PROOFLINE_READER",
    "PROOFLINE_OCR",
    "OPENAI_API_KEY",
    "TYPESAFE_API_KEY",
    "EMBEDDINGS",
    "NOTIFY_URL",
    "LANGSMITH_TRACING",
    "LANGCHAIN_TRACING_V2",
]:
    os.environ.pop(k, None)
with tempfile.TemporaryDirectory() as t:
    os.environ["DATABASE_URL"] = "sqlite:///" + t + "/test.db"
    import app

    app.init()
    expected = "ARA A R X R R A R R A A R A R".replace(" ", "")
    results = []
    for n, code in enumerate(expected, 1):
        path = next(app.root.glob(f"{n:02}*.pdf"))
        start = time.monotonic()
        job = app.submit(path.read_bytes(), path.name)
        app.process(app.claim())
        r = app.detail(job)
        results.append(
            dict(
                document=path.name,
                expected={"A": "APPROVED", "X": "REJECTED", "R": "REVIEW"}[code],
                actual=r["status"],
                ms=round((time.monotonic() - start) * 1000),
            )
        )
    app.db.dispose()
    # Known outcomes only; the denominator excludes cases where approval was intended.
    unsafe = [r for r in results if r["expected"] != "APPROVED"]
    elapsed = sorted(r["ms"] for r in results)
    print(
        json.dumps(
            dict(
                mode="local templates + OCR, sequential 01 through 16, no human edits",
                cases=results,
                correct=sum(r["actual"] == r["expected"] for r in results),
                false_approvals=sum(r["actual"] == "APPROVED" for r in unsafe),
                expected_non_approvals=len(unsafe),
                review_count=sum(r["actual"] == "REVIEW" for r in results),
                case_count=len(results),
                p95_ms=elapsed[math.ceil(0.95 * len(elapsed)) - 1],
                median_ms=statistics.median(r["ms"] for r in results),
            ),
            indent=2,
        )
    )
    if any(r["expected"] != r["actual"] for r in results):
        raise SystemExit(1)
