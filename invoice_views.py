"""Read-only projections of scoped invoices. No database access or decision replay."""

import operations
from access import Member
from rules import num


def first_decision_ms(events):
    """Time the attempt that reached the first decision, excluding queue and reviewer waits."""
    start = None
    for step in events:
        label = step["label"]
        if label == "Reading document":
            start = step["time"]  # A new attempt supersedes any abandoned work.
        elif label.startswith("Checks completed"):
            if start is None or step["time"] < start:
                return None
            return round((step["time"] - start) * 1000)
    return None


def queue_view(jobs, instant, *, insights=False):
    """Compute deadlines at one instant; keep optional analytics out of normal queue reads."""
    summary = operations.queue(jobs, instant)
    by_job = summary.pop("by_job")
    return [_summary(row, by_job[row["id"]], insights) for row in jobs], summary


def _summary(row, projection, insights):
    extraction = row.get("ex", {})
    fields = extraction.get("data", {})
    item = dict(
        {
            k: row.get(k)
            for k in [
                "id",
                "created",
                "finished",
                "file",
                "status",
                "po",
                "reason",
                "source",
            ]
        },
        name=fields.get("name"),
        number=fields.get("number"),
        total=fields.get("total"),
        currency=fields.get("currency"),
        calls=extraction.get("calls", []),
        method=extraction.get("method"),
        cached=extraction.get("cached", False),
        priority=row.get("priority", 0),
        frequency=row.get("frequency"),
        **projection,
        fails=[check["label"] for check in row["checks"] if not check["ok"]],
    )
    if insights:
        item["insights"] = _insights(row, extraction)
    return item


def _insights(row, extraction):
    rows = row.get("validation") or []
    route = extraction.get("routing") or {}
    match = route.get("matching") or {}
    policy_result = row.get("policy_evidence") or {}
    citations = policy_result.get("citations", [])
    return dict(
        policy_backend=policy_result.get("backend"),
        citations=len(citations),
        semantic_citations=sum(
            citation.get("cosine") is not None for citation in citations
        ),
        ocr=any(page.get("method") == "OCR" for page in extraction.get("pages", [])),
        reviewed=bool(row.get("reviews")),
        duplicate=any(
            control["rule"] in {"R07", "R08"} and control["outcome"] == "FAIL"
            for control in rows
        ),
        controls={control["rule"]: control["outcome"] for control in rows},
        match=match.get("outcome"),
        retrieval=match.get("backend"),
        route=route.get("outcome"),
        warnings=sum(
            len(page.get("warnings", [])) for page in extraction.get("pages", [])
        ),
        # Source word confidence is not model accuracy.
        confidence=[
            source["confidence"]
            for source in (extraction.get("sources") or {}).values()
            if isinstance(source.get("confidence"), (int, float))
        ],
        decision_ms=first_decision_ms(row["events"]),
    )


def invoice_detail(row, actor: Member, instant):
    fields = row.get("ex", {}).get("data") or {}
    return dict(
        {k: v for k, v in row.items() if k not in ("history", "snapshot", "terms")},
        **operations.project(row, instant),
        review_revision=len(row["reviews"]),
        within_limit=actor.within_limit(
            num(fields.get("total")), fields.get("currency")
        ),
        can_sign=actor.can_sign(row),
    )


def decision_evidence(invoice_id: str, row):
    """Allowlist historical evidence without exposing private review snapshots."""
    revisions = [
        {
            key: rev.get(key)
            for key in (
                "actor",
                "role",
                "limit_inr",
                "action",
                "version",
                "time",
                "checks",
                "validation",
                "prior_po",
                "policy_evidence",
                "tolerance",
            )
        }
        for rev in row.get("reviews", [])
    ]
    return dict(
        id=invoice_id,
        status=row["status"],
        version=row.get("version"),
        events=row["events"],
        checks=row["checks"],
        validation=row.get("validation"),
        prior_reviews=revisions,
        policy_evidence=row.get("policy_evidence"),
        alloc=row.get("alloc", []),
        extraction={
            k: row.get("ex", {}).get(k) for k in ("method", "cached", "routing")
        },
    )
