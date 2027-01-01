"""Diagnostics are built from constants and counts; the worker state is never a trace input."""

import logging
import os
from datetime import datetime, timezone

from langsmith import Client

STATES = frozenset({"QUEUED", "RUNNING", "APPROVED", "REJECTED", "REVIEW", "FAILED"})
ACTIONS = frozenset({"approve", "correct", "clarify", "reject"})
RULES = frozenset(f"R{n:02d}" for n in range(1, 31))
log = logging.getLogger("proofline.operations")


def category(value, allowed):
    return value if type(value) is str and value in allowed else "unknown"


def checks(entries):
    return [
        {"rule": category(c.get("rule"), RULES), "ok": c.get("ok") is True}
        for c in entries
    ]


def summary(record):
    """Allowlist for support. Free text also occurs in evidence, labels and old snapshots."""
    ex = record.get("ex") or {}
    return dict(
        status=category(record.get("status"), STATES),
        checks=checks(record.get("checks", [])),
        prior_reviews=[
            {
                "action": category(rev.get("action"), ACTIONS),
                "checks": checks(rev.get("checks", [])),
            }
            for rev in record.get("reviews", [])
        ],
        extraction=dict(
            cached=ex.get("cached") is True,
            scanned=any(p.get("method") == "OCR" for p in ex.get("pages", [])),
            attempted=bool(ex.get("calls")),
        ),
        events=len(record.get("events", [])),
    )


def transport(key):
    # Do not collect host metadata, environment tags or implicit batched traces.
    return Client(
        api_key=key,
        omit_traced_runtime_info=True,
        auto_batch_tracing=False,
        timeout_ms=1500,
        tracing_mode="langsmith",
    )


def emit(record, started):
    """One terminal summary, never prompts, graph states, business IDs or exceptions."""
    key = os.getenv("LANGSMITH_API_KEY")
    if os.getenv("PROOFLINE_SAFE_TRACING") != "1" or not key:
        return
    try:
        safe = summary(record)
        outputs = dict(
            status=safe["status"],
            **safe["extraction"],
            checked=len(safe["checks"]),
            failed=sum(not c["ok"] for c in safe["checks"]),
        )
        client = transport(key)
        try:
            client.create_run(
                name="invoice-processing",
                run_type="chain",
                project_name="proofline-summary",
                inputs={"schema": "operations-v1"},
                outputs=outputs,
                start_time=started,
                end_time=datetime.now(timezone.utc),
            )
        finally:
            client.close()
    except Exception:
        log.warning("Diagnostic export unavailable")


def protect_logs():
    # These libraries can log complete URLs, snippets of malformed multipart
    # data and failed requests at DEBUG/INFO or in exception handlers.
    for name in (
        "uvicorn.access",
        "httpx",
        "httpcore",
        "langsmith",
        "langchain",
        "langgraph",
        "python_multipart",
        "multipart",
        "sqlalchemy.engine",
        "urllib3.connectionpool",
    ):
        logging.getLogger(name).setLevel(logging.CRITICAL + 1)
