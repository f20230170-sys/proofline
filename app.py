import asyncio
import csv
import hashlib
import io
import json
import logging
import os
import secrets
import threading
import time
import uuid
from contextlib import asynccontextmanager
from pathlib import Path
from typing import TypedDict

import httpx
import pymupdf as fitz
from fastapi import APIRouter, Depends, FastAPI, Header, HTTPException, UploadFile
from fastapi.responses import Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from langgraph.graph import END, START, StateGraph
from openpyxl import load_workbook
from prometheus_client import Counter, generate_latest
from sqlalchemy import create_engine, text

from extract import Invoice, extract
from generate import header, root
from intelligence import insights, rank
from rules import decide, num, suggest

base = Path(__file__).parent
db = create_engine(
    os.getenv("DATABASE_URL", "sqlite:///proofline.db"), pool_pre_ping=True
)
pg = db.dialect.name == "postgresql"
count = Counter("proofline_results", "Decisions", ["status"])


def sql(c, q, **p):
    return c.execute(text(q), p)


def allrows(c, q, **p):
    return [dict(i) for i in sql(c, q, **p).mappings()]


def lock(c):
    if pg:
        sql(c, "SELECT pg_advisory_xact_lock(60512)")
    else:
        sql(c, "BEGIN IMMEDIATE")


def read(c, i):
    raw = sql(c, "select body from jobs where id=:i", i=i).scalar()
    if not raw:
        raise HTTPException(404, "Unknown processing ID")
    return json.loads(raw)


def put(c, r):
    sql(
        c,
        "update jobs set body=:b,status=:s,modified=:t where id=:i",
        b=json.dumps(r),
        s=r["status"],
        i=r["id"],
        t=time.time(),
    )


def trace(r, label):
    r["events"].append({"label": label, "time": time.time()})


def settings(c):
    return json.loads(sql(c, "select body from settings where id=1").scalar())


def lines(c):
    return [
        json.loads(i)
        for i in sql(c, "select body from procurement order by ref").scalars()
    ]


def jobs(c):
    return [
        json.loads(i)
        for i in sql(c, "select body from jobs order by created desc").scalars()
    ]


def register(c, records):
    parsed = []
    seen = set()
    vendors = {}
    orders = {}
    existing = lines(c)
    for row in records:
        if len(row) != len(header):
            raise ValueError("Incorrect column count")
        d = dict(zip(header, [str(x).strip() if x is not None else "" for x in row]))
        if not all(d.values()):
            raise ValueError("Missing values")
        key = (d["po"], d["sku"])
        link = (d["vendor_id"], d["currency"], d["po_status"])
        vendor = (d["vendor"], d["status"])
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
        if min(q, p) <= 0 or not 0 <= prev <= q or not 0 <= net <= q * p:
            raise ValueError("Invalid quantity or value")
        d.update(qty_left=str(q - prev), net_left=str(q * p - net))
        parsed.append(d)
    if not parsed:
        raise ValueError("No purchase orders")
    if (
        existing
        and sql(c, "select count(*) from jobs where status='APPROVED'").scalar()
    ):
        raise ValueError("Import before the first approval to preserve allocations")
    sql(c, "delete from procurement")
    for k, d in enumerate(parsed):
        sql(c, "insert into procurement values(:k,:b)", k=k, b=json.dumps(d))


def init():
    with db.begin() as c:
        for q in [
            "create table if not exists settings(id int primary key,body text)",
            "create table if not exists procurement(ref int primary key,body text)",
            "create table if not exists jobs(id text primary key,request_key text unique,status text,created double precision,modified double precision,body text)",
            "create table if not exists cache(key_id text primary key,body text)",
            "create table if not exists outbox(id text primary key,body text,sent int default 0)",
            "create table if not exists files(digest text primary key,raw "
            + ("bytea" if pg else "blob")
            + ")",
        ]:
            sql(c, q)
    with db.begin() as c:
        lock(c)
        if not sql(c, "select count(*) from settings").scalar():
            sql(
                c,
                "insert into settings values(1,:b)",
                b=json.dumps({"tolerance": "2", "version": 1, "changes": []}),
            )
            register(
                c,
                list(csv.reader((root / "procurement.csv").read_text().splitlines()))[
                    1:
                ],
            )


def submit(raw, name, key=None, source="Upload"):
    if len(raw) > 12000000 or not raw.startswith(b"%PDF-"):
        raise HTTPException(422, "Expected PDF up to 12 MB")
    digest = hashlib.sha256(raw).hexdigest()
    i = uuid.uuid4().hex[:16]
    t = time.time()
    r = dict(
        id=i,
        file=name,
        digest=digest,
        source=source,
        status="QUEUED",
        created=t,
        events=[],
        reviews=[],
        checks=[],
        reason="Waiting for worker",
    )
    trace(r, "PDF received")
    with db.begin() as c:
        lock(c)
        if key:
            old = sql(c, "select id from jobs where request_key=:k", k=key).scalar()
            if old:
                if read(c, old)["digest"] != digest:
                    raise HTTPException(409, "Request key reused for another PDF")
                return old
        sql(
            c,
            "insert into files values(:d,:raw) on conflict do nothing",
            d=digest,
            raw=raw,
        )
        sql(
            c,
            "insert into jobs values(:i,:k,:s,:t,:t,:b)",
            i=i,
            k=key or i,
            s="QUEUED",
            t=t,
            b=json.dumps(r),
        )
    return i


def claim():
    with db.begin() as c:
        lock(c)
        i = sql(
            c,
            "select id from jobs where status='QUEUED' or (status='RUNNING' and modified<:cut) order by created limit 1",
            cut=time.time() - 900,
        ).scalar()
        if i:
            r = read(c, i)
            r["status"] = "RUNNING"
            trace(r, "Reading document")
            put(c, r)
            return i


class State(TypedDict):
    id: str
    ex: dict


def parse(s):
    i = s["id"]
    with db.begin() as c:
        r = read(c, i)
        d = r["digest"]
        key = d + "-v3-" + str(bool(os.getenv("OPENAI_API_KEY")))
        cached = sql(c, "select body from cache where key_id=:k", k=key).scalar()
        raw = bytes(sql(c, "select raw from files where digest=:d", d=d).scalar())
    ex = json.loads(cached) if cached else extract(raw)
    if cached:
        ex.update(calls=[], cached=True)
    with db.begin() as c:
        lock(c)
        if read(c, i)["status"] != "RUNNING":
            raise ValueError("Job already complete")
        if not cached and not ex["errors"]:
            sql(
                c,
                "insert into cache values(:k,:b) on conflict do nothing",
                k=key,
                b=json.dumps(ex),
            )
        r = read(c, i)
        trace(
            r,
            "Cached extraction"
            if cached
            else " + ".join(set(p["method"] for p in ex["pages"]))
            + " • "
            + ex["method"],
        )
        r["ex"] = ex
        put(c, r)
    return {"ex": ex}


def match(s):
    ex = s["ex"]
    d = ex["data"]
    with db.begin() as c:
        opts = [
            p
            for p in lines(c)
            if p["vendor_id"] == d["vendor"]
            and p["currency"] == d["currency"]
            and p["po_status"] == "Open"
            and num(p["qty_left"]) > 0
        ]
    if not d["po"]:
        ex["candidates"] = suggest(d, opts, ex["calls"])
        try:
            with db.begin() as c:
                ex["candidates"] = rank(c, pg, d, ex["candidates"])
        except Exception:
            ex["calls"].append({"model": "embeddings", "status": "unavailable"})
    with db.begin() as c:
        lock(c)
        r = read(c, s["id"])
        trace(r, "PO lookup" if d["po"] else "Ranked open purchase orders")
        put(c, r)
    return {"ex": ex}


def final(c, r, ex, action=None):
    records = lines(c)
    cfg = settings(c)
    past = jobs(c)
    hist = [
        dict(h["ex"]["data"], status=h["status"])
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
        action == "approve",
    )
    if any(
        h["id"] != r["id"] and h["digest"] == r["digest"] and h["status"] == "APPROVED"
        for h in past
    ):
        out["checks"].append(
            dict(
                label="Exact duplicate",
                ok=False,
                detail="This PDF has already been approved",
            )
        )
        out.update(
            status="REJECTED", alloc=[], reason="This PDF has already been approved"
        )
    info = insights(ex, out, hist)
    if (
        "Amount outside historical range" in info["alerts"]
        and out["status"] == "APPROVED"
        and action != "approve"
    ):
        out.update(
            status="REVIEW",
            alloc=[],
            reason="Confirm unusually large deviation from previous invoices",
        )
    r.update(info)
    r.update(out, ex=ex, version=cfg["version"], snapshot=records, history=hist)
    if action == "reject":
        r.update(status="REJECTED", reason=r["reviews"][-1]["note"], alloc=[])
    if r["status"] == "APPROVED":
        for a in r["alloc"]:
            for j, p in enumerate(records):
                if (p["sku"], p["po"]) == (a["sku"], a["po"]):
                    new = dict(
                        p,
                        qty_left=str(num(p["qty_left"]) - num(a["qty"])),
                        net_left=str(num(p["net_left"]) - num(a["net"])),
                    )
                    sql(
                        c,
                        "update procurement set body=:b where ref=:j",
                        b=json.dumps(new),
                        j=j,
                    )
    trace(r, "Checks completed • " + r["status"])
    r["finished"] = time.time()
    put(c, r)
    sql(
        c,
        "insert into outbox(id,body) values(:i,:b)",
        i=uuid.uuid4().hex,
        b=json.dumps({k: r[k] for k in ["id", "status", "po", "reason"]}),
    )
    count.labels(r["status"]).inc()


def finish(s):
    with db.begin() as c:
        lock(c)
        r = read(c, s["id"])
        if r["status"] == "RUNNING":
            final(c, r, s["ex"])
    return {}


g = StateGraph(State)
g.add_sequence([parse, match, finish])
g.add_edge(START, "parse")
g.add_edge("finish", END)
graph = g.compile()


def process(i):
    try:
        graph.invoke({"id": i})
    except Exception as e:
        logging.error("Processing error %s %s", i, type(e).__name__)
        with db.begin() as c:
            lock(c)
            r = read(c, i)
            if r["status"] == "RUNNING":
                r.update(
                    status="FAILED", reason="Processing failed • " + type(e).__name__
                )
                trace(r, r["reason"])
                put(c, r)


def worker(stop):
    nextsend = 0
    while not stop.is_set():
        try:
            i = claim()
            if i:
                process(i)
            if os.getenv("NOTIFY_URL") and time.time() > nextsend:
                nextsend = time.time() + 3
                with db.begin() as c:
                    events = allrows(c, "select * from outbox where sent=0 limit 10")
                for e in events:
                    httpx.post(
                        os.environ["NOTIFY_URL"],
                        json=dict(json.loads(e["body"]), event_id=e["id"]),
                        timeout=5,
                    ).raise_for_status()
                    with db.begin() as c:
                        sql(c, "update outbox set sent=1 where id=:i", i=e["id"])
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


def auth(x_workspace_key: str = Header("")):
    if os.getenv("WORKSPACE_KEY") and not secrets.compare_digest(
        x_workspace_key, os.environ["WORKSPACE_KEY"]
    ):
        raise HTTPException(401, "Workspace key required")


api = APIRouter(prefix="/api/v1", dependencies=[Depends(auth)])


@app.get("/health")
def health():
    with db.begin() as c:
        sql(c, "select 1")
    return {"database": db.dialect.name, "status": "ok"}


@app.get("/metrics", dependencies=[Depends(auth)])
def metrics():
    return Response(generate_latest(), media_type="text/plain")


@api.get("/overview")
def overview():
    with db.begin() as c:
        items = []
        for r in jobs(c):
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
                    fails=[a["label"] for a in r["checks"] if not a["ok"]],
                )
            )
        return dict(
            jobs=items,
            pos=lines(c),
            rules=settings(c),
            samples=sorted(p.name for p in root.glob("*.pdf")),
            db=db.dialect.name,
            ai=bool(os.getenv("OPENAI_API_KEY")),
        )


@api.post("/samples/{name}", status_code=202)
def sample(name: str):
    if name not in [p.name for p in root.glob("*.pdf")]:
        raise HTTPException(404)
    return {"id": submit((root / name).read_bytes(), name, source="Sample")}


@api.post("/invoices", status_code=202)
async def upload(
    file: UploadFile,
    idempotency_key: str = Header(""),
    x_source: str = Header("Upload"),
):
    return {
        "id": submit(
            await file.read(12000001), file.filename, idempotency_key, x_source
        )
    }


@api.get("/invoices/{i}")
def detail(i: str):
    with db.begin() as c:
        r = read(c, i)
    return {k: v for k, v in r.items() if k not in ("history", "snapshot")}


@api.get("/invoices/{i}/events")
async def events(i: str):
    async def stream():
        last = -1
        for _ in range(720):
            r = detail(i)
            if len(r["events"]) != last:
                yield "data: " + json.dumps(r["events"]) + "\n\n"
                last = len(r["events"])
            if r["status"] not in ("RUNNING", "QUEUED"):
                return
            await asyncio.sleep(0.5)

    return StreamingResponse(stream(), media_type="text/event-stream")


@api.get("/invoices/{i}/page/{page}")
def preview(i: str, page: int, field: str = ""):
    with db.begin() as c:
        r = read(c, i)
        raw = bytes(
            sql(c, "select raw from files where digest=:d", d=r["digest"]).scalar()
        )
    try:
        doc = fitz.open(stream=raw, filetype="pdf")
        p = doc[page - 1]
        if p.rect.get_area() > 2000000:
            raise ValueError()
        v = r.get("ex", {}).get("evidence", {}).get(field)
        if v and v[0] == page:
            for rect in p.search_for(v[1]):
                p.add_highlight_annot(rect)
        return Response(p.get_pixmap(dpi=110).tobytes(), media_type="image/png")
    except Exception:
        raise HTTPException(422, "Preview unavailable")


@api.post("/reviews/{i}/{action}")
def review(i: str, action: str, body: dict, x_manager_key: str = Header("")):
    if os.getenv("MANAGER_KEY") and x_manager_key != os.environ["MANAGER_KEY"]:
        raise HTTPException(403, "Manager key required")
    if (
        action not in ["approve", "reject", "correct", "clarify"]
        or not body.get("note", "").strip()
    ):
        raise HTTPException(422, "Provide a review justification")
    with db.begin() as c:
        lock(c)
        r = read(c, i)
        if r["status"] != "REVIEW":
            raise HTTPException(409, "Task already resolved")
        r["reviews"].append(
            dict(
                action=action,
                note=body["note"],
                original=r["ex"]["data"].copy(),
                reason=r["reason"],
                time=time.time(),
            )
        )
        if action == "clarify":
            trace(r, "Clarification requested")
            put(c, r)
            return r["status"]
        if action in ["correct", "approve"]:
            if body.get("data"):
                try:
                    r["ex"]["data"] = Invoice.model_validate(body["data"]).model_dump()
                except Exception:
                    raise HTTPException(422, "Invalid invoice fields")
            r["selected"] = body.get("po", "")
            if (
                r["selected"]
                and r["ex"]["data"]["po"]
                and r["selected"] != r["ex"]["data"]["po"]
            ):
                raise HTTPException(
                    422, "Correct conflicting PO evidence before rechecking"
                )
            r["verified"] = True
        final(c, r, r["ex"], action)
        return r["status"]


@api.post("/procurement/import")
def import_sheet(file: UploadFile, x_manager_key: str = Header("")):
    if os.getenv("MANAGER_KEY") and x_manager_key != os.environ["MANAGER_KEY"]:
        raise HTTPException(403, "Manager key required")
    try:
        data = file.file.read(3000000)
        records = (
            list(
                load_workbook(
                    io.BytesIO(data), read_only=True, data_only=True
                ).active.values
            )
            if file.filename.endswith(".xlsx")
            else list(csv.reader(io.StringIO(data.decode("utf-8-sig"))))
        )
        if list(records[0]) != header:
            raise ValueError("Use the sample header")
        with db.begin() as c:
            lock(c)
            register(c, records[1:])
        return len(records) - 1
    except ValueError as e:
        raise HTTPException(422, str(e))
    except Exception:
        raise HTTPException(422, "Check workbook format")


@api.put("/rules")
def rules(body: dict, x_manager_key: str = Header("")):
    if os.getenv("MANAGER_KEY") and x_manager_key != os.environ["MANAGER_KEY"]:
        raise HTTPException(403, "Manager key required")
    tol = num(body.get("tolerance"))
    if not 0 <= tol <= 10:
        raise HTTPException(422, "Choose 0–10%")
    with db.begin() as c:
        lock(c)
        cfg = settings(c)
        cfg["version"] += 1
        cfg["changes"].append([time.time(), cfg["tolerance"], str(tol)])
        cfg["tolerance"] = str(tol)
        sql(c, "update settings set body=:b", b=json.dumps(cfg))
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
                after=decide(r["ex"], r["snapshot"], r["history"], tolerance)["status"],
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
