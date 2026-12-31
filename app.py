import asyncio
import csv
import hashlib
import io
import json
import logging
import os
import threading
import time
import uuid
from contextlib import asynccontextmanager, contextmanager
from datetime import datetime, timezone
from decimal import localcontext
from pathlib import Path
from time import perf_counter_ns
from typing import NamedTuple

import httpx
import pymupdf as fitz
from fastapi import APIRouter, Depends, FastAPI, Header, HTTPException, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from langsmith import tracing_context
from openpyxl import load_workbook
from prometheus_client import Counter, generate_latest
from sqlalchemy import bindparam, create_engine, event, text
from sqlalchemy.exc import SQLAlchemyError
from starlette.exceptions import HTTPException as StarletteError

import automation_local
import deployment
import diagnostics
import guided
import intake
import operations
import order_lookup
import po_lines
import policy
import reconciliation
import workflow
from access import LOCAL, authenticate, current, load_directory
from evidence import CATALOG, check_candidate, stamp_checks
from extract import InvalidDocument, Invoice, cache_key, extract, reader_chain
from generate import header, root
from intelligence import fuse, insights, pool, promote, rank
from rules import capacity, decide, iso, matching_evidence, num, suggest, valid_on
from storage import migrate, provision
from supplier import resolve, tax_token
from system_one import compare

base = Path(__file__).parent
db = create_engine(
    os.getenv("DATABASE_URL", "sqlite:///proofline.db"),
    pool_pre_ping=True,
    hide_parameters=True,
)
pg = db.dialect.name == "postgresql"
count = Counter("proofline_results", "Decisions", ["status"])


directory = ()
diagnostics.protect_logs()


def org():
    return current.get().org


@contextmanager
def acting_as(actor):
    token = current.set(actor)
    try:
        yield
    finally:
        current.reset(token)


@event.listens_for(db, "connect")
def integrity(connection, _record):
    if not pg:
        connection.execute("PRAGMA foreign_keys=ON")


def sql(c, q, **p):
    if ":org" in q:
        p["org"] = org()
    return c.execute(text(q), p)


def allrows(c, q, **p):
    return [dict(i) for i in sql(c, q, **p).mappings()]


def lock(c):
    if pg:
        sql(c, "SELECT pg_advisory_xact_lock(60512)")
    else:
        sql(c, "BEGIN IMMEDIATE")


def read(c, i):
    raw = sql(c, "select body from jobs where org=:org and id=:i", i=i).scalar()
    if not raw:
        raise HTTPException(404, "Unknown processing ID")
    job = json.loads(raw)
    job.setdefault("submitted_by", "demo")
    job.setdefault("makers", [job["submitted_by"]])
    return job


def put(c, r):
    sql(
        c,
        "update jobs set body=:b,status=:s,modified=:t where org=:org and id=:i",
        b=json.dumps(r),
        s=r["status"],
        i=r["id"],
        t=time.time(),
    )


def trace(r, label):
    r["events"].append({"label": label, "time": time.time()})


def settings(c):
    return json.loads(
        sql(c, "select body from settings where org=:org and id=1").scalar()
    )


def lines(c):
    return [
        json.loads(i)
        for i in sql(
            c, "select body from procurement where org=:org order by ref"
        ).scalars()
    ]


def locked_register(c):
    # The imported reference is not a list position. Take every tenant lock
    # in the same stable order regardless of invoice line order.
    query = "select ref,body from procurement where org=:org order by ref"
    if pg:
        query += " for update"
    return {ref: json.loads(body) for ref, body in sql(c, query)}


def jobs(c):
    return [
        json.loads(i)
        for i in sql(
            c, "select body from jobs where org=:org order by created desc"
        ).scalars()
    ]


def validated_register(records, columns=None):
    columns = header if columns is None else columns
    windows = ["valid_from", "valid_until"]
    if columns not in (
        header,
        [*header, "tax_id"],
        [*header, *windows],
        [*header, *windows, "tax_id"],
    ):
        raise ValueError(
            "Use the sample header, optional valid_from and valid_until then optional tax_id"
        )
    tax_owners = {}
    parsed = []
    seen = set()
    vendors = {}
    orders = {}
    for row in records:
        if len(row) != len(columns):
            raise ValueError("Incorrect column count")
        d = dict(zip(columns, [str(x).strip() if x is not None else "" for x in row]))
        if not all(d[col] for col in header):
            raise ValueError("Missing values")
        key = (d["po"], d["sku"])
        link = (d["vendor_id"], d["currency"], d["po_status"])
        if "valid_from" in d:
            if (
                not iso(d["valid_from"])
                or not iso(d["valid_until"])
                or d["valid_from"] >= d["valid_until"]
            ):
                raise ValueError("Invalid order dates")
            link += d["valid_from"], d["valid_until"]
        tax = d.get("tax_id", "")
        if tax:
            if not isinstance(row[-1], str) or not tax_token(tax):
                raise ValueError(
                    "Use a text tax ID with letters or digits and optional hyphens"
                )
            tax = d["tax_id"] = tax_token(tax)
            if tax_owners.setdefault(tax, d["vendor_id"]) != d["vendor_id"]:
                raise ValueError("One tax ID cannot identify different vendors")
        vendor = (d["vendor"], d["status"], tax)
        if (
            key in seen
            or orders.setdefault(d["po"], link) != link
            or vendors.setdefault(d["vendor_id"], vendor) != vendor
        ):
            raise ValueError("Conflicting vendor, order or SKU")
        seen.add(key)
        q, p, prev, net = [
            num(d[k]) for k in ["quantity", "price", "prior_qty", "prior_net"]
        ]
        # A product of two 12.4 source values can need 32 significant digits.
        with localcontext() as ctx:
            ctx.prec = 64
            ceiling = q * p
            if min(q, p) <= 0 or not 0 <= prev <= q or not 0 <= net <= ceiling:
                raise ValueError("Invalid quantity or value")
            d.update(qty_left=str(q - prev), net_left=str(ceiling - net))
        parsed.append(d)
    if not parsed:
        raise ValueError("No purchase orders")
    return parsed


def register(c, records, columns=None):
    parsed = validated_register(records, columns)
    existing = lines(c)
    if (
        existing
        and sql(
            c, "select count(*) from jobs where org=:org and status='APPROVED'"
        ).scalar()
    ):
        raise ValueError("Import before the first approval to preserve allocations")
    sql(c, "delete from po_openings where org=:org")
    sql(c, "delete from procurement where org=:org")
    insert_register(c, parsed)
    po_lines.replace(c, org(), parsed)


def insert_register(c, parsed, start=0):
    for k, d in enumerate(parsed, start):
        sql(
            c,
            "insert into procurement(ref,body,org) values(:k,:b,:org)",
            k=k,
            b=json.dumps(d),
        )
    reconciliation.capture(c, org(), parsed, start)


def append_register(c, records, columns):
    """Called with the same posting lock as approvals. Only add new orders."""
    parsed = validated_register(records, columns)
    register = locked_register(c)
    existing = {(line["po"], line["sku"]): line for line in register.values()}
    orders = {line["po"] for line in register.values()}
    extra = []
    for line in parsed:
        if line["po"] not in orders:
            extra.append(line)
            continue
        saved = existing.get((line["po"], line["sku"]))
        if not saved:
            raise ValueError("Cannot extend an existing order. Use a new PO number.")
        for field in [*header, "tax_id", "valid_from", "valid_until"]:
            left, right = saved.get(field, ""), line.get(field, "")
            if field in reconciliation.FACTS:
                left, right = num(left), num(right)
            if left != right:
                raise ValueError(
                    "An existing PO line has different details. Check the PO and SKU."
                )
    if extra:
        # Check vendor and tax identity across the entire workspace, but never
        # re-import opening values as current capacity for a partially posted PO.
        combined = [*register.values(), *extra]
        # Validate common fields together; individual validity windows have
        # already been checked and no order is shared between the batches.
        validated_register(
            [[r[k] for k in header] + [r.get("tax_id", "")] for r in combined],
            [*header, "tax_id"],
        )
        start = max(register, default=-1) + 1
        insert_register(c, extra, start)
        po_lines.project(c, ((org(), ref, r) for ref, r in enumerate(extra, start)))
    return {"added": len(extra), "unchanged": len(parsed) - len(extra)}


def init():
    global directory
    order_lookup.mode()
    records = load_directory()
    deployment.validate(records, db.dialect.name)
    if records and os.getenv("NOTIFY_URL"):
        raise RuntimeError("Shared notification URL disabled in named workspaces")
    with db.begin() as c:
        lock(c)
        migrate(c)
        provision(c, records)
        for company in sorted({user.org for user in records} or {LOCAL.org}):
            with acting_as(LOCAL.model_copy(update={"org": company})):
                policy.seed(c, org())
                if sql(c, "select count(*) from settings where org=:org").scalar():
                    continue
                sql(
                    c,
                    "insert into settings(id,body,org) values(1,:b,:org)",
                    b=json.dumps({"tolerance": "2", "version": 1, "changes": []}),
                )
                register(
                    c,
                    list(
                        csv.reader((root / "procurement.csv").read_text().splitlines())
                    )[1:],
                )
    directory = records


def submit(raw, name, key=None, source="Upload"):
    return enqueue(raw, name, key, source)[0]


def enqueue(raw, name, key, source, *, intake_ref=None):
    if intake_ref is None and key and key.startswith(intake.PREFIX):
        raise HTTPException(422, "Reserved request key")
    if len(raw) > intake.MAX_FILE or not raw.startswith(b"%PDF-"):
        raise HTTPException(422, "Expected PDF up to 12 MB")
    digest = hashlib.sha256(raw).hexdigest()
    i = uuid.uuid4().hex[:16]
    t = time.time()
    r = dict(
        id=i,
        file=name,
        submitted_by=current.get().user,
        makers=[current.get().user],
        digest=digest,
        source=source,
        status="QUEUED",
        created=t,
        events=[],
        reviews=[],
        checks=[],
        reason="Waiting for worker",
    )
    if intake_ref is not None:
        r["intake"] = intake_ref
    trace(r, "PDF received")
    with db.begin() as c:
        lock(c)
        if key:
            old = sql(
                c, "select id from jobs where org=:org and request_key=:k", k=key
            ).scalar()
            if old:
                if read(c, old)["digest"] != digest:
                    raise HTTPException(409, "Request key reused for another PDF")
                return old, True
        sql(
            c,
            "insert into files(digest,raw,org) values(:d,:raw,:org) on conflict do nothing",
            d=digest,
            raw=raw,
        )
        sql(
            c,
            "insert into jobs(id,request_key,status,created,modified,body,org) values(:i,:k,:s,:t,:t,:b,:org)",
            i=i,
            k=key or i,
            s="QUEUED",
            t=t,
            b=json.dumps(r),
        )
    return i, False


class Claim(NamedTuple):
    id: str
    attempt: int
    org: str


class Superseded(Exception):
    """A reclaimed job belongs to a different attempt; abandon this one."""


def owned(c, state):
    r = read(c, state["id"])
    if r["status"] != "RUNNING" or r.get("attempt") != state["attempt"]:
        raise Superseded
    return r


def claim():
    with db.begin() as c:
        lock(c)
        # A worker may serve the configured companies, never a dormant ledger.
        allowed = sorted({member.org for member in directory} or {LOCAL.org})
        job = c.execute(
            text("""select id,org from jobs where org in :allowed and
            (status='QUEUED' or (status='RUNNING' and modified<:cut))
            order by created,id limit 1""").bindparams(
                bindparam("allowed", expanding=True)
            ),
            {"allowed": allowed, "cut": time.time() - 900},
        ).first()
        if not job:
            return None
        i, company = job
        with acting_as(LOCAL.model_copy(update={"org": company})):
            r = read(c, i)
            if r["status"] == "RUNNING":
                r["lease_losses"] = r.get("lease_losses", 0) + 1
                if r["lease_losses"] >= workflow.MAX_LOSSES:
                    r.update(
                        status="FAILED",
                        reason="Worker recovery limit reached. Check worker health before retrying.",
                    )
                    trace(r, r["reason"])
                    put(c, r)
                    return None
                trace(r, "Stale worker lease reclaimed")
            r["attempt"] = r.get("attempt", 0) + 1
            r["status"] = "RUNNING"
            r["reason"] = "Reading document"
            trace(r, "Reading document")
            put(c, r)
            return Claim(i, r["attempt"], company)


def parse(s):
    with db.begin() as c:
        r = owned(c, s)
        d = r["digest"]
        key = cache_key(d)
        cached = sql(
            c, "select body from cache where org=:org and key_id=:k", k=key
        ).scalar()
        raw = bytes(
            sql(c, "select raw from files where org=:org and digest=:d", d=d).scalar()
        )
    ex = json.loads(cached) if cached else extract(raw)
    if cached:
        ex.update(calls=[], cached=True)

    def commit(c, r):
        if not cached and not ex["errors"]:
            sql(
                c,
                "insert into cache(key_id,body,org) values(:k,:b,:org) on conflict do nothing",
                k=key,
                b=json.dumps(ex),
            )
        trace(
            r,
            "Cached extraction"
            if cached
            else " + ".join(set(p["method"] for p in ex["pages"]))
            + " • "
            + ex["method"],
        )
        r["ex"] = ex

    if s.get("defer"):
        s["commit"] = commit
    else:
        with db.begin() as c:
            lock(c)
            r = owned(c, s)
            commit(c, r)
            put(c, r)
    return {"ex": ex}


def match(s):
    ex = s["ex"]
    d = ex["data"]
    with db.begin() as c:
        register_rows = lines(c)
        identity = resolve(ex, register_rows)
        opts = [
            p
            for p in register_rows
            if identity.valid
            and p["vendor_id"] == identity.vendor_id
            and p["currency"] == d["currency"]
            and p["po_status"] == "Open"
            and p["status"] == "Approved"
            and capacity(p["qty_left"]) > 0
        ]
    hints = ({}, "lexical")
    if os.getenv("EMBEDDINGS") == "1" and iso(d["date"]):
        query = (
            "Invoice checks: " + (" ".join(i["description"] for i in d["items"]))[:260]
        )
        if not d["po"]:
            query += " missing purchase order"
        try:
            hints = policy.retrieve(
                db,
                org(),
                d["date"],
                identity.vendor_id if identity.valid else "",
                query,
            )
        except Exception:
            hints = ({}, "lexical-fallback")
    named_order = d["po"] or any(item.get("po") for item in d["items"])
    routing = ex.setdefault("routing", {})
    if not named_order and identity.valid and not ex.get("errors"):
        # The separate, complete opts list remains the tie detector. Retrieval is never authority.
        scoped = [p for p in opts if valid_on(p, d["date"])]
        try:
            if order_lookup.mode() != "register":
                with db.begin() as c:
                    scoped = pool(c, org(), identity.vendor_id, d, scoped)
        except Exception:
            ex["calls"].append({"model": "sql_shortlist", "status": "unavailable"})
        ranked = suggest(d, scoped, ex["calls"], limit=None)
        try:
            with db.begin() as c:
                ranked = rank(c, pg, d, [r.copy() for r in ranked], org())
        except Exception:
            ex["calls"].append({"model": "embeddings", "status": "unavailable"})
        shortlist = fuse(d, ranked)
        offered = compare(lambda *_: shortlist, d, scoped, ex["calls"])
        match_info = matching_evidence(d, opts, offered, ranked, ex["calls"])
        pick = next(
            (r for r in match_info["choices"] if r["model"] != "embeddings"), None
        )
        ex["candidates"] = promote(offered, pick)
        match_info.update(
            eligible=len(scoped),
            shortlist=[dict(po=o["po"], sku=o["sku"]) for o in offered],
            backend=next((r["backend"] for r in ranked if "backend" in r), "fuzzy"),
        )
        routing["matching"] = match_info
    else:
        routing["matching"] = dict(
            outcome="unresolved_supplier"
            if not identity.valid
            else "explicit"
            if named_order
            else "verify_source",
            choices=[],
        )

    def commit(c, r):
        trace(
            r,
            "PO lookup"
            if named_order and identity.valid
            else "PO suggestions • " + routing["matching"]["outcome"].replace("_", " "),
        )
        r["ex"] = ex

    if s.get("defer"):
        s["commit"] = commit
    else:
        with db.begin() as c:
            lock(c)
            r = owned(c, s)
            commit(c, r)
            put(c, r)
    return {"ex": ex, "policy_hints": hints}


def record_action(c, r):
    entry = r["reviews"][-1]
    sql(
        c,
        """insert into review_actions(org,job,sequence_no,actor,role,limit_inr,action,result,occurred)
        values(:org,:job,:seq,:actor,:role,:limit_inr,:action,:result,:occurred)""",
        job=r["id"],
        seq=len(r["reviews"]),
        actor=entry["actor"],
        role=entry["role"],
        limit_inr=entry["limit_inr"],
        action=entry["action"],
        result=r["status"],
        occurred=entry["time"],
    )


def final(c, r, ex, action=None, *, hints=None):
    selection_started = perf_counter_ns()
    locked = locked_register(c)
    records = list(locked.values())
    cfg = settings(c)
    past, decisions = reconciliation.posting_history(c, org())
    hist = [
        dict(h["ex"]["data"], status=h["status"], vendor_key=h.get("vendor_key"))
        for h in past
        if h["id"] != r["id"] and h["status"] in ["APPROVED", "REVIEW", "REJECTED"]
    ]
    out = decide(
        ex,
        records,
        hist,
        cfg["tolerance"],
        r.get("selected", ""),
        r.get("verified", False),
        action == "approve" and current.get().role in {"demo", "manager"},
    )
    r["lookup"] = order_lookup.compare(
        c, org(), locked, ex["data"], r.get("selected", ""), out, selection_started
    )
    copies = sum(
        h["id"] != r["id"] and h["digest"] == r["digest"] and h["status"] == "APPROVED"
        for h in past
    )
    out["checks"].append(
        dict(
            label="Exact duplicate",
            ok=not copies,
            detail="This PDF has already been approved"
            if copies
            else "No approved PDF with the same digest",
            actual=copies,
            expected=0,
            units="matches",
        )
    )
    if copies:
        out.update(
            status="REJECTED", alloc=[], reason="This PDF has already been approved"
        )
    info = insights(ex, out, hist)
    baseline = info["amount_baseline"]
    if not out["vendor_key"]:
        out["skips"] = {"R26": "No verified supplier for amount comparison (R05)"}
    elif baseline["samples"] < 5:
        out["skips"] = {
            "R26": f"Fewer than 5 approved invoices for this supplier and currency ({baseline['samples']} available)"
        }
    else:
        flagged = baseline["flagged"]
        confirmed = flagged and action == "approve"
        explanation = (
            "Reviewer confirmed historical deviation"
            if confirmed
            else "Confirm unusually large deviation from previous invoices"
            if flagged
            else "Within historical amount range"
        )
        out["checks"].append(
            dict(
                label="Historical amount",
                ok=not flagged or confirmed,
                detail=explanation,
                actual=ex["data"]["total"],
                expected=baseline,
                units=ex["data"]["currency"] or "currency not stated",
                flagged=flagged,
                confirmed=confirmed,
            )
        )
        if flagged and not confirmed and out["status"] == "APPROVED":
            out.update(status="REVIEW", alloc=[], reason=explanation)
    r.pop("skips", None)
    r.update(info)
    r.update(out, ex=ex, version=cfg["version"], snapshot=records, history=hist)
    if (
        action == "correct"
        and current.get().role != "demo"
        and r["status"] == "APPROVED"
    ):
        r.update(
            status="REVIEW",
            alloc=[],
            reason="Correction saved. Independent approval required",
        )
        r["checks"].append(
            dict(
                label="Independent approval",
                rule="R27",
                ok=False,
                detail=r["reason"],
                source="Reviewer history",
            )
        )
    if action == "reject":
        r.update(status="REJECTED", reason=r["reviews"][-1]["note"], alloc=[])
    check_candidate(r)
    checks = []
    if r["status"] == "APPROVED":
        proof = reconciliation.check_claims(c, org(), locked, r["alloc"], decisions)
        checks = proof.checks
        r["checks"].extend(checks)
        failures = [check["detail"] for check in checks if not check["ok"]]
        if failures:
            r.update(status="REVIEW", alloc=[], reason=" · ".join(failures))
    # A different alternative can make an implied PO ambiguous even when
    # the selected line itself reconciles. SQL can only withhold a posting.
    if r["lookup"]["status"] == "DRIFT" and r["status"] != "REJECTED":
        detail = "Order selections disagree. Verify candidate lines before posting."
        r["checks"].append(
            dict(
                label="PO selection comparison",
                rule="R10",
                ok=False,
                blocking=True,
                detail=detail,
                source="Locked register and scoped SQL lookup",
                control_version="lookup-v1",
                issues=r["lookup"]["issues"],
            )
        )
        if r["status"] == "APPROVED":
            r.update(status="REVIEW", reason=detail)
        elif detail not in r["reason"]:
            r["reason"] += " · " + detail
    if r["status"] != "APPROVED":
        r["alloc"] = []
    else:
        posted = 0
        for a, check in zip(
            sorted(r["alloc"], key=reconciliation.key), checks, strict=True
        ):
            j = check["ref"]
            p = locked[j]
            with localcontext() as ctx:
                ctx.prec = 64
                new = dict(
                    p,
                    qty_left=str(capacity(p["qty_left"]) - num(a["qty"])),
                    net_left=str(capacity(p["net_left"]) - num(a["net"])),
                )
            if min(capacity(new["qty_left"]), capacity(new["net_left"])) < 0:
                raise RuntimeError("Negative PO balance; abort allocation")
            updated = sql(
                c,
                "update procurement set body=:b where org=:org and ref=:j",
                b=json.dumps(new),
                j=j,
            )
            if updated.rowcount != 1:
                raise RuntimeError("PO line not posted")
            po_lines.debit(c, org(), j, a)
            sql(
                c,
                """insert into item_allocations(org,job,ref,po,sku,qty,net)
                values(:org,:job,:ref,:po,:sku,:qty,:net)""",
                job=r["id"],
                ref=j,
                **a,
            )
            sql(
                c,
                """insert into posting_receipts(org,job,ref,po,sku,qty,net,origin)
                values(:org,:job,:ref,:po,:sku,:qty,:net,'decision')""",
                job=r["id"],
                ref=j,
                **a,
            )
            posted += updated.rowcount
        if not posted or posted != len(r["alloc"]):
            raise RuntimeError("Not all allocations posted; abort decision")
        r["checks"].append(
            dict(
                label="Transactional recheck",
                ok=True,
                detail="Rechecked current PO balances and recorded allocations under the ledger lock",
                actual=posted,
                expected=len(r["alloc"]),
                units="allocations",
            )
        )
    if action:
        record_action(c, r)
    stamp_checks(r, time.time())
    # Bind quotes to this revision after the posting checks; never feed them back.
    try:
        with c.begin_nested():
            r["policy_evidence"] = policy.cite(c, org(), r, hints)
    except Exception:
        r["policy_evidence"] = dict(backend="unavailable", citations=[], uncovered=[])
    r["guidance"] = [
        [f"{row['document']} {row['section']}", row["title"], row["passage"]]
        for row in r["policy_evidence"]["citations"]
    ]
    # Advisory only, after all posting and reviewer controls. Persist the
    # supplier comparison, not a financial exception or a time-sensitive sum.
    r["frequency"] = operations.frequency(r, past)
    if r["frequency"] and r["frequency"]["flagged"]:
        r["alerts"].append("Unusual invoice frequency")
        r["priority"] = min(100, r["priority"] + 20)
    trace(r, "Checks completed • " + r["status"])
    r["finished"] = time.time()
    put(c, r)
    sql(
        c,
        "insert into outbox(id,body,org) values(:i,:b,:org)",
        i=uuid.uuid4().hex,
        b=json.dumps({"id": r["id"], "status": r["status"]}),
    )

    if r["status"] == "APPROVED":
        # A silent write failure is a technical rollback, never a partially held claim.
        reconciliation.assert_posted(c, org(), r["id"], proof)


def record_committed_decision(r):
    """Count acknowledged commits only. The durable audit remains authoritative."""
    try:
        count.labels(r["status"]).inc()
    except Exception:
        # Observability is best-effort, unlike the decision and transactional outbox.
        logging.warning("Decision counter unavailable")


def observe(record, started):
    # Use the commit snapshot. A fresh read could already see a human decision.
    if os.getenv("PROOFLINE_SAFE_TRACING") == "1":
        try:
            diagnostics.emit(record, started)
        except Exception:
            logging.warning("Diagnostic summary unavailable")


def finish(s):
    with db.begin() as c:
        lock(c)
        r = owned(c, s)
        final(c, r, s["ex"], hints=s.get("policy_hints"))
    record_committed_decision(r)
    observe(r, s["started"])
    return {}


def advance_claim(state):
    with db.begin() as c:
        r = owned(c, state)
        previous = workflow.head(c, org(), r)
    if previous:
        state["ex"] = r["ex"]
    while not previous or previous["stage"] == "match":
        node = match if previous else parse
        state["defer"] = True

        def run_node():
            state.update(node(state))

        # Providers run outside the writer fence. Persist only if the lease
        # still belongs to us. Document, cache and cursor move together.
        result = workflow.advance(org(), r, previous, run_node)
        with db.begin() as c:
            lock(c)
            r = owned(c, state)
            state.pop("commit")(c, r)
            workflow.save(c, org(), r, result)
            put(c, r)
            previous = workflow.head(c, org(), r)

    with db.begin() as c:
        lock(c)
        r = owned(c, state)
        previous = workflow.head(c, org(), r)
        result = workflow.advance(
            org(),
            r,
            previous,
            lambda: final(c, r, r["ex"], hints=state.get("policy_hints")),
        )
        workflow.save(c, org(), r, result)
        put(c, r)
    record_committed_decision(r)
    observe(r, state["started"])


def process(claimed: Claim):
    # HTTP contexts end before work runs. Each claim carries its own verified scope.
    with acting_as(LOCAL.model_copy(update={"org": claimed.org})):
        _process(claimed)


def _process(claimed: Claim):
    started = datetime.now(timezone.utc)
    state = {"id": claimed.id, "attempt": claimed.attempt, "started": started}
    try:
        # Do not export internal workflow IDs or intermediate node activity.
        # A parent callback must not inherit any of it, even if shell tracing is on.
        with tracing_context(enabled=False, parent=False):
            advance_claim(state)
    except Superseded:
        return
    except Exception as e:
        with db.begin() as c:
            lock(c)
            try:
                r = owned(c, state)
            except Superseded:
                return
            logging.error("Processing error; check worker health")
            if isinstance(e, InvalidDocument):
                r.update(
                    retryable=False,
                    reason="Invalid document. Request a readable copy from the supplier.",
                )
            else:
                r.update(
                    reason="Processing failed. Retry or contact the administrator."
                )
            r["status"] = "FAILED"
            trace(r, r["reason"])
            put(c, r)
        observe(r, started)


def dispatch(url):
    """Deliver pending outcomes at least once; receivers deduplicate the stable ID."""
    if directory:
        raise RuntimeError("No shared notification sink in company mode")
    with db.begin() as c:
        events = allrows(
            c,
            """select id,body from outbox where org=:org and sent=0
            and attempts<6 and retry_at<=:stamp order by retry_at,id limit 10""",
            stamp=time.time(),
        )
    for e in events:
        # Short delivery lease. No writer fence across HTTP. A lost acknowledgement
        # always reuses the same ID, even if a different worker takes over.
        with db.begin() as c:
            stamp = time.time()
            attempt = sql(
                c,
                """update outbox set attempts=attempts+1,retry_at=:until
                 where org=:org and id=:i and sent=0 and attempts<6 and retry_at<=:stamp
                 returning attempts""",
                until=stamp + 60,
                stamp=stamp,
                i=e["id"],
            ).scalar()
        if not attempt:
            continue
        try:
            httpx.post(
                url,
                headers={"Idempotency-Key": e["id"]},
                json={
                    "event_id": e["id"],
                    "status": diagnostics.category(
                        json.loads(e["body"]).get("status"), diagnostics.STATES
                    ),
                },
                timeout=5,
            ).raise_for_status()
        except httpx.HTTPError:
            logging.warning("Notification pending")
            delay = 0 if attempt == 1 else min(900, 5 * 2 ** (attempt - 2))
            with db.begin() as c:
                sql(
                    c,
                    """update outbox set retry_at=:next where org=:org
                        and id=:i and sent=0 and attempts=:attempt""",
                    i=e["id"],
                    attempt=attempt,
                    next=time.time() + delay,
                )
            continue
        with db.begin() as c:
            sql(c, "update outbox set sent=1 where org=:org and id=:i", i=e["id"])


def pulse():
    with db.begin() as c:
        lock(c)
        for company in sorted({member.org for member in directory} or {LOCAL.org}):
            automation_local.heartbeat(c, company, time.time())


def worker(stop):
    nextbeat = nextsend = 0
    while not stop.is_set():
        try:
            if time.monotonic() >= nextbeat:
                pulse()
                nextbeat = time.monotonic() + 15
            i = claim()
            if i:
                process(i)
            if os.getenv("NOTIFY_URL") and time.time() > nextsend:
                nextsend = time.time() + 3
                dispatch(os.environ["NOTIFY_URL"])
        except Exception:
            logging.warning("Worker will retry pending jobs")
            stop.wait(2)
        stop.wait(0.22)


@asynccontextmanager
async def lifespan(app):
    init()
    stop = threading.Event()
    if os.getenv("EXTERNAL_WORKER") != "1":
        threading.Thread(target=worker, args=(stop,), daemon=True).start()
    yield
    stop.set()


app = FastAPI(title="Proofline", lifespan=lifespan)


@app.exception_handler(RequestValidationError)
async def invalid_input(request, exc):
    # Pydantic validation failures can contain the full submitted value and aliases.
    return JSONResponse(
        {"detail": "Check the request fields and headers"}, status_code=422
    )


@app.exception_handler(StarletteError)
async def http_problem(request, exc):
    # Multipart parser errors can include arbitrary boundary bytes.
    detail = "Malformed request" if exc.status_code == 400 else exc.detail
    return JSONResponse(
        {"detail": detail}, status_code=exc.status_code, headers=exc.headers
    )


@app.middleware("http")
async def protect_response(request, call_next):
    try:
        response = await call_next(request)
    except Exception:
        # Do not let the ASGI server stringify a database exception or graph state.
        logging.error("Request failed; check service health")
        response = JSONResponse(
            {"detail": "Request could not be completed"}, status_code=500
        )
    if request.scope["path"].startswith("/api/") or response.status_code >= 400:
        response.headers["Cache-Control"] = "private, no-store"
    return response


async def auth(x_workspace_key: str = Header("")):
    # The async dependency binds context before FastAPI dispatches sync handlers.
    user = authenticate(x_workspace_key, directory)
    with acting_as(user):
        yield user


api = APIRouter(prefix="/api/v1", dependencies=[Depends(auth)])


@app.get("/health")
def health():
    with db.begin() as c:
        sql(c, "select 1")
    return {"database": db.dialect.name, "status": "ok"}


@app.get("/ready")
def ready():
    # Deliberately disclose no queue, workspace, host or provider information.
    companies = {member.org for member in directory} or {LOCAL.org}
    try:
        with db.begin() as c:
            available = automation_local.workers_ready(c, companies, time.time())
    except SQLAlchemyError:
        available = False
    return JSONResponse(
        {"status": "ready" if available else "unavailable"},
        status_code=200 if available else 503,
        headers={"Cache-Control": "no-store"},
    )


@app.get("/metrics", dependencies=[Depends(auth)])
def metrics():
    if directory:
        raise HTTPException(404, "Global metrics disabled in company mode")
    return Response(generate_latest(), media_type="text/plain")


@api.get("/automation/health")
def worker_status():
    with db.begin() as c:
        return automation_local.summary(c, org(), time.time())


@api.post("/automation/redrive")
def redrive_notifications(x_manager_key: str = Header("")):
    current.get().require_manager(x_manager_key)
    with db.begin() as c:
        lock(c)
        count = sql(
            c,
            """update outbox set attempts=0,retry_at=0 where org=:org
            and attempts>=6 and sent=0 and retry_at<=:stamp""",
            stamp=time.time(),
        ).rowcount
    return {"requeued": count}


@api.post("/automation/tick")
def local_cycle():
    # A workspace can schedule its own deterministic local simulation. No
    # manager credential is ever given to a mailbox or scheduler.
    with db.begin() as c:
        lock(c)
        return automation_local.tick(c, org(), jobs(c), operations.now())


@api.get("/automation/receipts")
def local_receipts(
    category: str = "", limit: int = 50, x_manager_key: str = Header("")
):
    current.get().require_manager(x_manager_key)
    if not 1 <= limit <= 200:
        raise HTTPException(422, "Choose between 1 and 200 receipts")
    with db.begin() as c:
        return automation_local.inbox(c, org(), category, limit)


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


@api.get("/overview")
def overview(insights: bool = False):
    """Optional workspace projections avoid one full evidence fetch per row."""
    with db.begin() as c:
        items = []
        scoped = jobs(c)
        summary = operations.queue(scoped, operations.now())
        projected = summary.pop("by_job")
        for r in scoped:
            e = r.get("ex", {})
            d = e.get("data", {})
            items.append(
                dict(
                    {
                        k: r.get(k)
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
                    name=d.get("name"),
                    number=d.get("number"),
                    total=d.get("total"),
                    currency=d.get("currency"),
                    calls=e.get("calls", []),
                    method=e.get("method"),
                    cached=e.get("cached", False),
                    priority=r.get("priority", 0),
                    frequency=r.get("frequency"),
                    **projected[r["id"]],
                    fails=[a["label"] for a in r["checks"] if not a["ok"]],
                )
            )
            if insights:
                rows = r.get("validation") or []
                route = e.get("routing") or {}
                match = route.get("matching") or {}
                policy_result = r.get("policy_evidence") or {}
                citations = policy_result.get("citations", [])
                items[-1]["insights"] = dict(
                    policy_backend=policy_result.get("backend"),
                    citations=len(citations),
                    semantic_citations=sum(
                        c.get("cosine") is not None for c in citations
                    ),
                    ocr=any(p.get("method") == "OCR" for p in e.get("pages", [])),
                    reviewed=bool(r.get("reviews")),
                    duplicate=any(
                        x["rule"] in {"R07", "R08"} and x["outcome"] == "FAIL"
                        for x in rows
                    ),
                    controls={x["rule"]: x["outcome"] for x in rows},
                    match=match.get("outcome"),
                    retrieval=match.get("backend"),
                    route=route.get("outcome"),
                    warnings=sum(
                        len(p.get("warnings", [])) for p in e.get("pages", [])
                    ),
                    # Source word confidence is not model accuracy.
                    confidence=[
                        s["confidence"]
                        for s in (e.get("sources") or {}).values()
                        if isinstance(s.get("confidence"), (int, float))
                    ],
                    decision_ms=first_decision_ms(r["events"]),
                )
        return dict(
            **(
                {"controls": {k: v._asdict() for k, v in CATALOG.items()}}
                if insights
                else {}
            ),
            access=current.get().model_dump(),
            jobs=items,
            operations=summary,
            pos=lines(c),
            rules=settings(c),
            guides=guided.catalogue(),
            samples=sorted(p.name for p in root.glob("*.pdf")),
            db=db.dialect.name,
            ai=bool(reader_chain()),
        )


@app.get("/guided-documents/{name}")
def guided_document(name: str):
    if name not in guided.CASES:
        raise HTTPException(404)
    return Response(guided.render(name), media_type="application/pdf")


@api.post("/samples/{name}", status_code=202)
def sample(name: str):
    if name in guided.CASES:
        return {"id": submit(guided.render(name), name, source="Sample")}
    if name not in [p.name for p in root.glob("*.pdf")]:
        raise HTTPException(404)
    return {"id": submit((root / name).read_bytes(), name, source="Sample")}


api.include_router(intake.routes(enqueue))


@api.post("/invoices", status_code=202)
async def upload(
    file: UploadFile,
    idempotency_key: str = Header(""),
    x_source: str = Header("Upload"),
):
    return {
        "id": submit(
            await file.read(intake.MAX_FILE + 1),
            file.filename,
            idempotency_key,
            x_source,
        )
    }


@api.get("/invoices/{i}")
def detail(i: str):
    with db.begin() as c:
        r = read(c, i)
    fields = r.get("ex", {}).get("data") or {}
    return dict(
        {k: v for k, v in r.items() if k not in ("history", "snapshot", "terms")},
        **operations.project(r, operations.now()),
        review_revision=len(r["reviews"]),
        within_limit=current.get().within_limit(
            num(fields.get("total")), fields.get("currency")
        ),
        can_sign=current.get().can_sign(r),
    )


@api.get("/invoices/{i}/document")
def original_document(i: str):
    """Return the immutable submitted PDF, not a generated preview or edited fields."""
    with db.begin() as c:
        job = read(c, i)
        payload = sql(
            c, "select raw from files where org=:org and digest=:d", d=job["digest"]
        ).scalar()
    return Response(
        bytes(payload),
        media_type="application/pdf",
        headers={
            "Cache-Control": "private, no-store",
            "Content-Disposition": 'attachment; filename="invoice.pdf"',
            "X-Content-Type-Options": "nosniff",
        },
    )


@api.get("/invoices/{i}/trace")
def diagnostic_trace(i: str):
    """Support projection only. Never include free text, identifiers or amounts."""
    with db.begin() as c:
        row = read(c, i)
    return diagnostics.summary(row)


@api.get("/invoices/{i}/evidence")
def decision_trace(i: str):
    """Only persisted decisions. Never replay against today's balances on a read."""
    row = detail(i)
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
        id=i,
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


@api.post("/invoices/{i}/reprocess", status_code=202)
def reprocess(i: str, x_manager_key: str = Header("")):
    """Only retry technical failures. Review and financial decisions are separate."""
    current.get().require_manager(x_manager_key)
    with db.begin() as c:
        lock(c)
        r = read(c, i)
        if r["status"] != "FAILED":
            raise HTTPException(409, "Only failed processing jobs can be retried")
        if not r.get("retryable", True):
            raise HTTPException(409, "A new readable copy is required")
        r.update(status="QUEUED", lease_losses=0, reason="Waiting for retry")
        trace(r, "Retry requested")
        put(c, r)
    return {"id": i, "status": "QUEUED"}


@api.get("/invoices/{i}/workflow")
def workflow_history(i: str):
    with db.begin() as c:
        read(c, i)
        return allrows(
            c,
            """select seq,stage,revision,attempt,occurred from workflow_events
                            where org=:org and job=:i order by seq""",
            i=i,
        )


@api.get("/invoices/{i}/events")
async def events(i: str, last_event_id: int = Header(0, ge=0)):
    # The stored timeline is append-only. Its length is a stable per-job cursor
    # even for jobs created before SSE IDs were added.
    first = await asyncio.to_thread(detail, i)

    async def stream():
        last = last_event_id
        r = first
        for _ in range(720):
            cursor = len(r["events"])
            if cursor != last:
                yield f"id: {cursor}\ndata: " + json.dumps(r["events"]) + "\n\n"
                last = cursor
            if r["status"] not in ("RUNNING", "QUEUED"):
                yield "event: complete\ndata: " + r["status"] + "\n\n"
                return
            await asyncio.sleep(0.5)
            r = await asyncio.to_thread(detail, i)

    return StreamingResponse(
        stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@api.get("/invoices/{i}/page/{page}")
def preview(i: str, page: int, field: str = ""):
    with db.begin() as c:
        r = read(c, i)
        raw = bytes(
            sql(
                c, "select raw from files where org=:org and digest=:d", d=r["digest"]
            ).scalar()
        )
    try:
        doc = fitz.open(stream=raw, filetype="pdf")
        if not 1 <= page <= len(doc):
            raise ValueError()
        p = doc[page - 1]
        if p.rect.get_area() > 2000000:
            raise ValueError()
        ex = r.get("ex", {})
        source = ex.get("sources", {}).get(field)
        original = ex.get("evidence", {}).get(field)
        if source and source["page"] == page and source.get("box"):
            # New records use the submitted page frame, even after OCR rotation.
            # PDF annotations are in unrotated points, not preview coordinates.
            unit = fitz.Rect(0, 0, 1, 1)
            rect = fitz.Rect(source["box"]) * unit.torect(p.rect) * p.derotation_matrix
            if not rect.is_empty:
                mark = p.add_rect_annot(rect)
                mark.set_colors(stroke=(0.8, 0.44, 0), fill=(1, 0.85, 0.12))
                mark.set_opacity(0.38)
                mark.update()
        elif original and original[0] == page:
            for rect in p.search_for(original[1]):
                p.add_highlight_annot(rect)
        return Response(p.get_pixmap(dpi=110).tobytes(), media_type="image/png")
    except Exception:
        raise HTTPException(422, "Preview unavailable")


@api.post("/reviews/{i}/{action}")
def review(i: str, action: str, body: dict, x_manager_key: str = Header("")):
    actor = current.get()
    if actor.role == "demo":
        actor.require_manager(x_manager_key)
    if (
        action not in ["approve", "reject", "correct", "clarify"]
        or not isinstance(body.get("note"), str)
        or not body["note"].strip()
    ):
        raise HTTPException(422, "Provide a review justification")
    with db.begin() as c:
        lock(c)
        r = read(c, i)
        if r["status"] != "REVIEW":
            raise HTTPException(409, "Task already resolved")
        if actor.role != "demo":
            if action in ("approve", "reject") and not actor.can_sign(r):
                raise HTTPException(
                    403, "An independent reviewer must decide this invoice"
                )
            if type(body.get("revision")) is not int or body["revision"] != len(
                r["reviews"]
            ):
                raise HTTPException(
                    409,
                    "Review changed or revision missing. Reopen the invoice before deciding.",
                )
            if action != "correct" and (body.get("data") is not None or body.get("po")):
                raise HTTPException(
                    422, "Save corrections separately before an independent decision"
                )
            if action == "approve":
                fields = r["ex"]["data"]
                actor.check_limit(num(fields["total"]), fields["currency"])
            if action == "correct" and actor.user not in r["makers"]:
                r["makers"].append(actor.user)
        previous = workflow.head(c, org(), r)
        with tracing_context(enabled=False, parent=False):
            result = workflow.advance(
                org(),
                r,
                previous,
                lambda: _apply_review(c, r, actor, action, body),
                review=True,
            )
        workflow.save(c, org(), r, result)
        put(c, r)
    if action != "clarify":
        record_committed_decision(r)
    return r["status"]


def _apply_review(c, r, actor, action, body):
    # Keep the evaluation the reviewer actually saw, even when the live
    # tolerance and remaining balances change before the transaction.
    r["reviews"].append(
        dict(
            version=r.get("version"),
            tolerance=r.get("tolerance"),
            checks=r["checks"],
            validation=r.get("validation"),
            actor=actor.user,
            role=actor.role,
            limit_inr=actor.limit_inr,
            prior_po=r.get("po"),
            prior_lookup=r.get("lookup"),
            policy_evidence=r.get("policy_evidence"),
            action=action,
            note=body["note"],
            original=r["ex"]["data"].copy(),
            reason=r["reason"],
            time=time.time(),
        )
    )
    if action == "clarify":
        record_action(c, r)
        trace(r, "Clarification requested")
        return r["status"]
    if action in ["correct", "approve"]:
        if body.get("data"):
            try:
                r["ex"]["data"] = Invoice.model_validate(body["data"]).model_dump()
            except Exception:
                raise HTTPException(422, "Invalid invoice fields")
        r["selected"] = body.get("po", r.get("selected", ""))
        if (
            r["selected"]
            and r["ex"]["data"]["po"]
            and r["selected"] != r["ex"]["data"]["po"]
        ):
            raise HTTPException(
                422, "Correct conflicting PO evidence before rechecking"
            )
        r["verified"] = True
    r["reviews"][-1]["corrected"] = r["ex"]["data"].copy()
    final(c, r, r["ex"], action)


@api.get("/procurement/reconciliation")
def balance_report(x_manager_key: str = Header("")):
    """Compare a single workspace snapshot; no repair, approval or change of read source."""
    current.get().require_manager(x_manager_key)
    return reconciliation.reconcile(db, org())


@api.post("/procurement/confirm-openings")
def confirm_openings(file: UploadFile, x_manager_key: str = Header("")):
    """Attest original order evidence without changing a balance or approving a claim."""
    current.get().require_manager(x_manager_key)
    return load_register(file, confirm=True)


@api.post("/procurement/import")
def import_sheet(file: UploadFile, x_manager_key: str = Header("")):
    current.get().require_manager(x_manager_key)
    return load_register(file, confirm=False)


@api.post("/procurement/append")
def append_sheet(file: UploadFile, x_manager_key: str = Header("")):
    current.get().require_manager(x_manager_key)
    return load_register(file, confirm=False, append=True)


def load_register(file, *, confirm, append=False):
    try:
        data = file.file.read(3000001)
        if len(data) > 3000000:
            raise ValueError("Register too large")
        records = (
            list(
                load_workbook(
                    io.BytesIO(data), read_only=True, data_only=False
                ).active.values
            )
            if file.filename.lower().endswith(".xlsx")
            else list(csv.reader(io.StringIO(data.decode("utf-8-sig"))))
        )
        if not records:
            raise ValueError("The purchase register is empty")
        with db.begin() as c:
            lock(c)
            if append:
                return append_register(c, records[1:], list(records[0]))
            if confirm:
                evidence = validated_register(records[1:], list(records[0]))
                return reconciliation.confirm(
                    c, org(), evidence, current.get().user, time.time()
                )
            register(c, records[1:], list(records[0]))
        return len(records) - 1
    except ValueError as exc:
        detail = "Check procurement header, values and row consistency"
        if append and str(exc) in {
            "An existing PO line has different details. Check the PO and SKU.",
            "Cannot extend an existing order. Use a new PO number.",
            "Conflicting vendor, order or SKU",
            "One tax ID cannot identify different vendors",
            "Invalid order dates",
            "Invalid quantity or value",
            "No purchase orders",
        }:
            detail = str(exc)
        raise HTTPException(422, detail) from None
    except Exception:
        raise HTTPException(422, "Check workbook format")


@api.post("/policies", status_code=201)
def publish_policy(body: policy.Edition, x_manager_key: str = Header("")):
    actor = current.get()
    actor.require_manager(x_manager_key)
    with db.begin() as c:
        lock(c)
        if body.vendor and not any(r["vendor_id"] == body.vendor for r in lines(c)):
            raise HTTPException(422, "Unknown supplier in this workspace")
        try:
            return policy.publish(c, org(), actor.user, body)
        except ValueError:
            raise HTTPException(
                409, "Expected next edition in the same scope with a later start"
            ) from None


@api.post("/policies/search")
def search_policies(body: policy.Search):
    return policy.answer(db, org(), body)


@api.get("/policies/{document}/{version}")
def read_policy(document: str, version: int):
    with db.begin() as c:
        doc = (
            sql(
                c,
                "select * from policy_documents where org=:org and document=:d and version=:v",
                d=document,
                v=version,
            )
            .mappings()
            .first()
        )
        if not doc:
            raise HTTPException(404, "Unknown policy edition")
        parts = allrows(
            c,
            "select part,page,section,rule,passage from policy_chunks where org=:org and document=:d and version=:v order by part",
            d=document,
            v=version,
        )
        return dict(doc, chunks=parts)


@api.put("/rules")
def rules(body: dict, x_manager_key: str = Header("")):
    current.get().require_manager(x_manager_key)
    tol = num(body.get("tolerance"))
    if not 0 <= tol <= 10:
        raise HTTPException(422, "Choose 0–10%")
    with db.begin() as c:
        lock(c)
        cfg = settings(c)
        cfg["version"] += 1
        cfg["changes"].append(
            [time.time(), cfg["tolerance"], str(tol), current.get().user]
        )
        cfg["tolerance"] = str(tol)
        sql(c, "update settings set body=:b where org=:org and id=1", b=json.dumps(cfg))
        return cfg


@api.get("/simulations")
def simulate(tolerance: str):
    if not 0 <= num(tolerance) <= 10:
        raise HTTPException(422, "Choose 0–10%")
    with db.begin() as c:
        return [
            dict(
                id=r["id"],
                before=r["status"],
                # A tolerance replay cannot resolve a hold on the recorded ledger.
                after="REVIEW"
                if any(
                    x.get("control_version")
                    in ("posting-v1", "posting-v2", "posting-v3", "lookup-v1")
                    and not x.get("ok")
                    for x in r.get("checks", [])
                )
                else decide(r["ex"], r["snapshot"], r["history"], tolerance)["status"],
            )
            for r in jobs(c)
            if "snapshot" in r and not r["reviews"]
        ]


app.include_router(api)
app.mount("/samples", StaticFiles(directory=root))
if (base / "web/dist").exists():
    app.mount("/", StaticFiles(directory=base / "web/dist", html=True))
if __name__ == "__main__":
    init()
    worker(threading.Event())
