"""AP desk simulator. No connectors, addresses, payments or mutations of decisions."""

import json
from collections import Counter

from sqlalchemy import text

import diagnostics
import operations
import reconciliation


def heartbeat(c, org, stamp):
    c.execute(
        text("""insert into worker_heartbeat(org,observed) values(:org,:stamp)
            on conflict(org) do update set observed=:stamp"""),
        dict(org=org, stamp=stamp),
    )


def fresh(observed, stamp):
    return observed is not None and 0 <= stamp - observed <= 90


def workers_ready(c, companies, stamp):
    beats = dict(c.execute(text("select org, observed from worker_heartbeat")).all())
    return bool(companies) and all(fresh(beats.get(org), stamp) for org in companies)


def summary(c, org, stamp):
    row = c.execute(
        text("""select observed from worker_heartbeat where org=:org"""), dict(org=org)
    ).scalar()
    exhausted = c.execute(
        text("""select count(*) from outbox where org=:org and sent=0
         and attempts>=6 and retry_at<=:stamp"""),
        dict(org=org, stamp=stamp),
    ).scalar_one()
    counts = dict(
        c.execute(
            text("""select status,count(*) from jobs where org=:org
        group by status"""),
            dict(org=org),
        ).all()
    )
    stale = c.execute(
        text("""select count(*) from jobs where org=:org and status='RUNNING'
                                and modified<:cut"""),
        dict(org=org, cut=stamp - 900),
    ).scalar_one()
    return dict(
        worker="not_seen" if row is None else "alive" if fresh(row, stamp) else "stale",
        exhausted_deliveries=exhausted,
        queued=counts.get("QUEUED", 0),
        running=counts.get("RUNNING", 0),
        stale_leases=stale,
        failed=counts.get("FAILED", 0),
    )


def tick(c, org, rows, instant):
    """Deterministic schedule with a unique local receipt per business effect.

    The coordinator may crash or resend the entire batch. No acknowledge until
    commit; a local simulation never acknowledges the optional HTTP transport.
    """
    stamp = instant.timestamp()
    day = instant.astimezone(operations.IST).date().isoformat()
    created = Counter()

    def emit(kind, key, **body):
        written = c.execute(
            text("""insert into local_receipts(org,category,event_key,body,occurred)
                values(:org,:kind,:key,:body,:stamp) on conflict do nothing"""),
            dict(
                org=org,
                kind=kind,
                key=key,
                body=json.dumps(body, sort_keys=True),
                stamp=stamp,
            ),
        )
        created[kind] += written.rowcount

    # Only a stable event token and a closed status enum enter notification text.
    pending = c.execute(
        text("""select o.id,o.body from outbox o where o.org=:org
        and not exists (select 1 from local_receipts a where a.org=o.org and
           a.category='notification' and a.event_key=o.id) order by o.id limit 100"""),
        dict(org=org),
    ).all()
    for event, body in pending:
        status = diagnostics.category(
            json.loads(body).get("status"), diagnostics.STATES
        )
        emit(
            "notification",
            event,
            status=status,
            subject="Invoice processing update",
            text=f"Result: {status}. Open Proofline for the decision evidence.",
            delivery="UNSENT",
        )

    queue = operations.queue(rows, instant)
    # Review requests are versioned independently of financial outcomes.
    needs_export = [r for r in rows if r["status"] == "APPROVED"]
    exceptions = reconciliation.snapshot(c, org)["exceptions"] if needs_export else 0
    blocked = bool(exceptions)
    for r in rows:
        job = r["id"]
        if r["status"] == "FAILED":
            emit(
                "failure",
                f"{job}:{r.get('attempt', 0)}",
                job=job,
                audience="manager",
                delivery="UNSENT",
                text="Processing stopped. Check the source and worker before an authorised retry.",
            )
        if r["status"] == "APPROVED" and not exceptions:
            data = r.get("ex", {}).get("data", {})
            if not data.get("currency") or not data.get("total") or not r.get("alloc"):
                blocked = True
                continue
            emit(
                "accounting",
                job,
                reference=job,
                currency=data["currency"],
                gross=str(data["total"]),
                lines=[
                    {k: a[k] for k in ("po", "sku", "qty", "net")} for a in r["alloc"]
                ],
                state="SIMULATED",
            )
        if r["status"] != "REVIEW":
            continue
        view = queue["by_job"][job]
        clock = view["review_clock"]
        if clock["state"] in ("soon", "overdue"):
            # At most one warning per deadline and one escalation per local day.
            slot = day if clock["state"] == "overdue" else clock["at"]
            emit(
                "reminder",
                f"{job}:{clock['state']}:{slot}",
                job=job,
                **clock,
                audience="manager" if clock["state"] == "overdue" else "reviewer",
                delivery="UNSENT",
            )
        for index, action in enumerate(r["reviews"], 1):
            if action["action"] == "clarify":
                emit(
                    "clarification",
                    f"{job}:{index}",
                    job=job,
                    revision=index,
                    delivery="UNSENT",
                    subject="Clarification required before invoice processing",
                    text="Please supply supporting evidence for the disputed invoice details. "
                    "No payment has been scheduled. Use the agreed secure channel.",
                )
    if instant.astimezone(operations.IST).hour >= 18:
        emit(
            "digest",
            day,
            day=day,
            as_of=queue["as_of"],
            open=len(queue["order"]),
            due_soon=queue["soon"],
            overdue=queue["overdue"],
            discounts=queue["active_by_currency"],
            counts=dict(Counter(r["status"] for r in rows)),
            delivery="UNSENT",
        )
    return dict(
        created=dict(created),
        accounting_blocked=blocked,
        backlog_possible=len(pending) == 100,
        **summary(c, org, stamp),
    )


def inbox(c, org, category, limit):
    return [
        dict(category=kind, key=key, occurred=at, body=json.loads(body))
        for kind, key, at, body in c.execute(
            text("""select category,event_key,occurred,body
            from local_receipts where org=:org and (:kind='' or category=:kind)
            order by occurred desc,category,event_key limit :n"""),
            dict(org=org, kind=category, n=limit),
        )
    ]
