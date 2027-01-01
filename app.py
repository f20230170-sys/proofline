import asyncio
import csv
import hashlib
import json
import logging
import os
import threading
import time
import uuid
from contextlib import asynccontextmanager, contextmanager
from functools import partial
from pathlib import Path

import httpx
import pymupdf as fitz
from fastapi import (
    APIRouter,
    Body,
    Depends,
    FastAPI,
    Header,
    HTTPException,
    Request,
    Response,
    UploadFile,
)
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from langsmith import tracing_context
from prometheus_client import Counter, generate_latest
from sqlalchemy import bindparam, create_engine, event, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import SQLAlchemyError
from starlette.datastructures import UploadFile as PostedFile
from starlette.exceptions import HTTPException as StarletteError

import automation_local
import deployment
import diagnostics
import guided
import intake
import invoice_views
import operations
import order_lookup
import po_lines
import policy
import reconciliation
import visitor_demo
import workflow
from access import LOCAL, authenticate, current, load_directory
from evidence import CATALOG, stamp_checks
from extract import Invoice, extract, reader_chain
from generate import header, root
from intelligence import rank
from invoice_pipeline import Claim, InvoicePipeline
from invoice_posting import Posting, record_action
from invoice_views import first_decision_ms as first_decision_ms
from register_input import read_register, validated_register
from rules import decide, matching_evidence, num
from rules import suggest as suggest
from storage import active_demo, create_demo, migrate, provision

base = Path(__file__).parent


def database_url():
    # Accept conventional hosting URLs without relying on a second psycopg driver.
    url = make_url(
        os.getenv("DATABASE_URL", "postgresql+psycopg://localhost/proofline")
    )
    if url.drivername in ("postgres", "postgresql"):
        return url.set(drivername="postgresql+psycopg")
    return url


db = create_engine(
    database_url(),
    pool_pre_ping=True,
    hide_parameters=True,
)
pg = db.dialect.name == "postgresql"
count = Counter("proofline_results", "Decisions", ["status"])


directory = ()
PUBLIC_DEMO = os.getenv("PROOFLINE_PUBLIC_DEMO") == "1"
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


def lock(c, *, system=False):
    if pg:
        sql(c, "SELECT pg_advisory_xact_lock(60512)")
    else:
        sql(c, "BEGIN IMMEDIATE")
    # A request that waited behind a reset must not write to the archived run.
    if (
        not system
        and current.get().role == "demo"
        and not (
            visitor_demo.live(c, org()) if PUBLIC_DEMO else org() == active_demo(c)
        )
    ):
        raise HTTPException(409, "The demo changed. Refresh and try again.")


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
    if not PUBLIC_DEMO and db.url.database == "proofline_visitors":
        raise RuntimeError("The visitor database is reserved for the public demo")
    if PUBLIC_DEMO:
        visitor_demo.validate(db.url)
    records = load_directory()
    if PUBLIC_DEMO and records:
        raise RuntimeError("The public demo never accepts individual accounts")
    deployment.validate(records, db.dialect.name)
    if records and os.getenv("NOTIFY_URL"):
        raise RuntimeError("Shared notification URL disabled in named workspaces")
    with db.begin() as c:
        lock(c, system=True)
        migrate(c)
        provision(c, records)
        if PUBLIC_DEMO:
            visitor_demo.prepare(c)
        default = visitor_demo.SEED if PUBLIC_DEMO else active_demo(c)
        for company in sorted({user.org for user in records} or {default}):
            with acting_as(LOCAL.model_copy(update={"org": company})):
                seed_workspace(c)
    directory = records


def seed_guest(c, company):
    with acting_as(LOCAL.model_copy(update={"org": company})):
        seed_workspace(c)


def seed_workspace(c):
    policy.seed(c, org())
    if sql(c, "select count(*) from settings where org=:org").scalar():
        return
    sql(
        c,
        "insert into settings(id,body,org) values(1,:b,:org)",
        b=json.dumps({"tolerance": "2", "version": 1, "changes": []}),
    )
    register(
        c,
        list(csv.reader((root / "procurement.csv").read_text().splitlines()))[1:],
    )


def submit(raw, name, key=None, source="Upload"):
    return enqueue(raw, name, key, source)[0]


def enqueue(raw, name, key, source, *, intake_ref=None, visitor_reader=None):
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
    if PUBLIC_DEMO:
        # This flag is persisted on the job: retrying it cannot grant new consent.
        r["demo_reader"] = (
            "groq" if source == "Sample" or visitor_reader == "groq" else "local"
        )
    if intake_ref is not None:
        r["intake"] = intake_ref
    trace(r, "PDF received")
    with db.begin() as c:
        lock(c)
        if PUBLIC_DEMO:
            visitor_demo.check_capacity(c, org())
        if key:
            old = sql(
                c, "select id from jobs where org=:org and request_key=:k", k=key
            ).scalar()
            if old:
                if read(c, old)["digest"] != digest:
                    raise HTTPException(409, "Request key reused for another PDF")
                return old, True
        if (
            PUBLIC_DEMO
            and not sql(
                c, "select 1 from files where org=:org and digest=:d", d=digest
            ).scalar()
        ):
            visitor_demo.check_storage(c, org(), len(raw))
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


def active_companies(c):
    if PUBLIC_DEMO:
        return visitor_demo.active(c)
    return {member.org for member in directory} or {active_demo(c)}


def claim():
    with db.begin() as c:
        lock(c, system=True)
        # A worker may serve the configured companies, never a dormant ledger.
        allowed = sorted(active_companies(c))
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


def pipeline():
    """Bind the active engine and providers without retaining a tenant or connection."""
    return InvoicePipeline(
        db=db,
        org=org,
        sql=sql,
        lock=lock,
        read=read,
        put=put,
        trace=trace,
        lines=lines,
        pg=pg,
        final=final,
        record_committed_decision=record_committed_decision,
        observe=observe,
    )


def owned(c, state):
    return pipeline().owned(c, state)


def parse(s):
    return pipeline().parse(s, extract)


def match(s):
    return pipeline().match(s, rank, matching_evidence)


def final(c, r, ex, action=None, *, hints=None):
    posting = Posting(
        org=org,
        sql=sql,
        put=put,
        trace=trace,
        locked_register=locked_register,
        settings=settings,
        decide=decide,
        stamp_checks=stamp_checks,
    )
    posting.final(c, r, ex, action, hints=hints)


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
    return pipeline().finish(s)


def process(claimed: Claim):
    # HTTP contexts end before work runs. Each claim carries its own verified scope.
    with acting_as(LOCAL.model_copy(update={"org": claimed.org})):
        pipeline().process(claimed, parse, match)


def dispatch(url):
    """Deliver pending outcomes at least once; receivers deduplicate the stable ID."""
    if directory:
        raise RuntimeError("No shared notification sink in company mode")
    with acting_as(demo_actor()):
        deliver_events(url)


def deliver_events(url):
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
        lock(c, system=True)
        for company in sorted(active_companies(c)):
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
    if PUBLIC_DEMO:
        denied = visitor_demo.guard(request, api.prefix)
        if denied is not None:
            return denied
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


def demo_actor():
    with db.connect() as c:
        return LOCAL.model_copy(update={"org": active_demo(c)})


async def auth(request: Request, response: Response, x_workspace_key: str = Header("")):
    # The async dependency binds context before FastAPI dispatches sync handlers.
    if PUBLIC_DEMO:
        digest = visitor_demo.entry(request, response, api.prefix)
        start = request.method == "PUT" and request.url.path == api.prefix + "/rules"
        if request.method == "POST" and request.url.path.startswith(
            api.prefix + "/samples/"
        ):
            name = request.path_params.get("name")
            if name not in guided.CASES and name not in {
                p.name for p in root.glob("*.pdf")
            }:
                raise HTTPException(404)
            start = True
        company = await asyncio.to_thread(
            visitor_demo.resolve, db, digest, start, lock, create_demo, seed_guest
        )
        user = LOCAL.model_copy(update={"org": company})
    else:
        user = authenticate(x_workspace_key, directory)
        if not directory:
            user = await asyncio.to_thread(demo_actor)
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
    try:
        with db.begin() as c:
            available = automation_local.workers_ready(
                c, active_companies(c), time.time()
            )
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


@api.get("/overview")
def overview(insights: bool = False):
    """Optional workspace projections avoid one full evidence fetch per row."""
    with db.begin() as c:
        items, summary = invoice_views.queue_view(
            jobs(c), operations.now(), insights=insights
        )
        return dict(
            **(
                {"controls": {k: v._asdict() for k, v in CATALOG.items()}}
                if insights
                else {}
            ),
            **(
                {
                    "publicDemo": True,
                    "pdfUploads": True,
                    "groqReader": bool(reader_chain()),
                }
                if PUBLIC_DEMO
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


@api.post("/demo/reset")
def reset_demo(workspace: str = Body(embed=True), x_manager_key: str = Header("")):
    actor = current.get()
    if directory or actor.role != "demo":
        raise HTTPException(403, "Reset is only available in the local demo.")
    actor.require_manager(x_manager_key)
    with db.begin() as c:
        lock(c)
        if workspace != org():
            raise HTTPException(
                409, "This demo has already been reset. Refresh the page."
            )
        rows = jobs(c)
        if not rows or (
            not PUBLIC_DEMO and any(row.get("source") != "Sample" for row in rows)
        ):
            raise HTTPException(409, "Only a sample-only demo can be reset.")
        if any(row["status"] in ("QUEUED", "RUNNING") for row in rows):
            raise HTTPException(409, "Wait for processing to finish before resetting.")
        # Receipts and approvals are immutable. Open a new ledger, never truncate.
        if PUBLIC_DEMO:
            visitor_demo.reset(c, org(), create_demo, seed_guest)
        else:
            seed_guest(c, create_demo(c))
    return {"reset": True}


@api.post("/samples/{name}", status_code=202)
def sample(name: str):
    if name in guided.CASES:
        return {"id": submit(guided.render(name), name, source="Sample")}
    if name not in [p.name for p in root.glob("*.pdf")]:
        raise HTTPException(404)
    return {"id": submit((root / name).read_bytes(), name, source="Sample")}


api.include_router(intake.routes(enqueue))

# No other multipart routes are reachable via the public proxy guard.
demo_files = APIRouter(route_class=intake.LimitedMultipart)
upload_slots = asyncio.Semaphore(2)


@demo_files.post("/demo/upload", status_code=202)
async def visitor_upload(
    request: Request, response: Response, idempotency_key: str = Header()
):
    if not PUBLIC_DEMO:
        raise HTTPException(404)
    intake.identifier(idempotency_key)
    token = visitor_demo.entry(request, response, api.prefix)
    if upload_slots.locked():
        raise HTTPException(429, "Uploads are busy. Please retry shortly.")
    async with upload_slots:
        async with request.form(max_files=intake.MAX_PARTS, max_fields=1) as data:
            files = data.getlist("files")
            choice = data.get("reader", "local")
            if choice not in ("local", "groq") or (
                choice == "groq" and not reader_chain()
            ):
                raise HTTPException(422, "Reader unavailable. Submit without Groq.")
            if not files or any(field not in ("files", "reader") for field in data):
                raise HTTPException(422, "Choose invoice PDFs only.")
            for f in files:
                if (
                    not isinstance(f, PostedFile)
                    or not (f.filename or "").lower().endswith(".pdf")
                    or not f.size
                    or f.size > intake.MAX_FILE
                    or await f.read(5) != b"%PDF-"
                ):
                    raise HTTPException(
                        422, "Choose valid PDF invoices up to 12 MB each."
                    )
                await f.seek(0)

            def save():
                company = visitor_demo.resolve(
                    db, token, True, lock, create_demo, seed_guest
                )
                with acting_as(LOCAL.model_copy(update={"org": company})):
                    return intake.deliver(
                        partial(enqueue, visitor_reader=choice),
                        files,
                        "Upload",
                        idempotency_key,
                        [str(n) for n in range(len(files))],
                    )

            return await asyncio.to_thread(save)


api.include_router(demo_files)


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
    return invoice_views.invoice_detail(r, current.get(), operations.now())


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
    return invoice_views.decision_evidence(i, detail(i))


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
        if PUBLIC_DEMO and r.get("source") != "Sample":
            if page < 1:
                raise ValueError()
            import demo_pdf

            source = r.get("ex", {}).get("sources", {}).get(field)
            original = r.get("ex", {}).get("evidence", {}).get(field)
            return Response(
                demo_pdf.run(raw, page, source, original), media_type="image/png"
            )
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
        record_action(c, r, sql)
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
        columns, records = read_register(file.file, file.filename)
        with db.begin() as c:
            lock(c)
            if append:
                return append_register(c, records, columns)
            if confirm:
                evidence = validated_register(records, columns)
                return reconciliation.confirm(
                    c, org(), evidence, current.get().user, time.time()
                )
            register(c, records, columns)
        return len(records)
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
