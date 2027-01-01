"""Anonymous synthetic sessions for the standalone demo only. Not a login option
for an existing ledger. Never use a visitor-supplied org, identity or role.
"""

import hashlib
import os
import re
import secrets
import time

from fastapi import HTTPException
from fastapi.responses import JSONResponse
from sqlalchemy import text

COOKIE = "proofline_visit"
TTL = 2 * 60 * 60
SEED = "local"
# One process, one dedicated disposable Postgres cluster. Append-only evidence
# stays intact; bound even abandoned sessions and retired ledgers.
MAX_RUNS = 2000
MAX_JOBS = 10000
MAX_PER_RUN = 75
MAX_PENDING = 120
MAX_STORAGE = 2_000_000_000
MAX_SESSION_BYTES = 108_000_000
MAX_UPLOAD_REQUESTS = 12


def reader_allowed():
    mode = os.getenv("VISITOR_GROQ", "0")
    selected = os.getenv("PROOFLINE_READER", "off")
    return (mode == "0" and selected == "off") or (
        mode == "1"
        and selected == "groq"
        and os.getenv("PROOFLINE_PUBLIC_DEMO") == "1"
        and os.getenv("PROOFLINE_READER_BUDGET", "1") == "1"
    )


def validate(url):
    # Fail before migrations. In particular a named stack must never fall back
    # to demo identities simply because a flag was accidentally set.
    if (
        url.database != "proofline_visitors"
        or url.host != "sandbox-db"
        or url.get_backend_name() != "postgresql"
        or url.username != "proof"
        or url.query
        or any(
            os.environ.get(name)
            for name in (
                "PROOFLINE_ACCESS_FILE",
                "PROOFLINE_DEPLOYMENT",
                "WORKSPACE_KEY",
                "MANAGER_KEY",
                "NOTIFY_URL",
                "GROQ_API_KEY",
                "OPENAI_API_KEY",
                "LANGSMITH_API_KEY",
                "LANGCHAIN_API_KEY",
                "TYPESAFE_API_KEY",
                "PROOFLINE_ENABLE_JEV",
            )
        )
        or not reader_allowed()
    ):
        raise RuntimeError(
            "Use a separate, public demo database without application credentials"
        )


def prepare(c):
    if c.scalar(text("select count(*) from jobs where org='local'")):
        raise RuntimeError("A public demo must start with an empty template")
    c.execute(
        text("""create table if not exists visitor_sessions(
        token_hash text primary key,
        org text unique not null references demo_runs(org),
        expires_at double precision not null)""")
    )


def active(c):
    return set(
        c.scalars(
            text("select org from visitor_sessions where expires_at > :now"),
            {"now": time.time()},
        )
    ) or {SEED}


def live(c, org):
    return bool(
        c.scalar(
            text("select 1 from visitor_sessions where org=:org and expires_at > :now"),
            {"org": org, "now": time.time()},
        )
    )


def allocate(c, create, seed):
    if c.scalar(text("select count(*) from demo_runs")) >= MAX_RUNS:
        raise HTTPException(503, "Demo capacity reached. Try again later.")
    org = create(c)
    seed(c, org)
    return org


def resolve(db, digest, start, lock, create, seed):
    # Browsing the sample register is free. A visitor gets a private ledger
    # on the first sample, upload or rule save. Serialise competing first posts.
    with db.begin() as c:
        if start:
            lock(c, system=True)
        org = c.scalar(
            text(
                "select org from visitor_sessions where token_hash=:key and expires_at>:now"
            ),
            {"key": digest, "now": time.time()},
        )
        if not org and start:
            org = allocate(c, create, seed)
            c.execute(
                text("""insert into visitor_sessions(token_hash,org,expires_at)
                values(:key,:org,:expires) on conflict(token_hash) do update
                set org=excluded.org,expires_at=excluded.expires_at"""),
                {"key": digest, "org": org, "expires": time.time() + TTL},
            )
        return org or SEED


def reset(c, old, create, seed):
    new = allocate(c, create, seed)
    if (
        c.execute(
            text("update visitor_sessions set org=:new where org=:old"),
            {"new": new, "old": old},
        ).rowcount
        != 1
    ):
        raise HTTPException(409, "Demo expired. Refresh to try again.")


def check_capacity(c, org):
    # Called under the same writer lock as the insert, not a client-side limit.
    if (
        c.scalar(text("select count(*) from jobs where org=:org"), {"org": org})
        >= MAX_PER_RUN
    ):
        raise HTTPException(
            429, "Demo run full. Wait for processing, then reset your runs."
        )
    if (
        c.scalar(text("select count(*) from jobs where status in ('QUEUED','RUNNING')"))
        >= MAX_PENDING
        or c.scalar(text("select count(*) from jobs")) >= MAX_JOBS
    ):
        raise HTTPException(503, "Demo at capacity. Please try later.")


def check_storage(c, org, size):
    # PostgreSQL length(bytea) measures bytes without fetching the PDFs.
    total, session = c.execute(
        text(
            "select coalesce(sum(length(raw)),0), "
            "coalesce(sum(case when org=:org then length(raw) else 0 end),0) from files"
        ),
        {"org": org},
    ).one()
    if session + size > MAX_SESSION_BYTES:
        raise HTTPException(429, "Demo storage full. Reset your runs before uploading.")
    if total + size > MAX_STORAGE:
        raise HTTPException(503, "Demo storage full. Contact the demo owner.")


def entry(request, response, prefix):
    token = request.cookies.get(COOKIE, "")
    if not re.fullmatch("[a-f0-9]{64}", token):
        if request.method != "GET" or request.url.path != prefix + "/overview":
            raise HTTPException(409, "Refresh the dashboard to start a demo.")
        token = secrets.token_hex(32)
        response.set_cookie(
            COOKIE, token, httponly=True, secure=True, samesite="strict", path="/"
        )
    return hashlib.sha256(token.encode()).hexdigest()


# Single ASGI process in the public profile. The edge overwrites X-Real-IP;
# DB capacity bounds still apply to requests behind different addresses.
_counters = {}


def throttled(request):
    minute = int(time.monotonic() // 60)
    if _counters.get("minute") != minute:
        _counters.clear()
        _counters["minute"] = minute
    addr = request.headers.get("x-real-ip") or (
        request.client.host if request.client else "-"
    )
    key = (addr, request.method in {"GET", "HEAD"})
    if key not in _counters and len(_counters) > 8192:
        return True
    _counters[key] = _counters.get(key, 0) + 1
    if request.scope["path"].endswith("/demo/upload"):
        upload_key = (addr, "upload")
        _counters[upload_key] = _counters.get(upload_key, 0) + 1
        if _counters[upload_key] > MAX_UPLOAD_REQUESTS:
            return True
    return _counters[key] > (600 if key[1] else 100)


def guard(request, prefix):
    path = request.scope["path"]
    method = request.method
    if path in ("/docs", "/redoc", "/openapi.json", "/metrics"):
        return JSONResponse({"detail": "Not found"}, 404)
    if path.startswith(prefix + "/") and throttled(request):
        return JSONResponse({"detail": "Too many requests. Wait a minute."}, 429)
    if method in {"GET", "HEAD"}:
        return None
    # Only this dedicated endpoint accepts multipart; no mailbox or register imports.
    if path == prefix + "/demo/upload" and method == "POST":
        if (
            request.headers.get("sec-fetch-site", "same-origin") != "same-origin"
            or request.headers.get("content-type", "").split(";")[0].strip()
            != "multipart/form-data"
            or not request.headers.get("idempotency-key")
        ):
            return JSONResponse({"detail": "Use the invoice upload form."}, 403)
        return None
    route = path.removeprefix(prefix)
    if not path.startswith(prefix + "/") or not (
        (
            method == "POST"
            and re.fullmatch(
                r"/(?:samples/[^/]+|reviews/[^/]+/(?:approve|reject|correct|clarify)|demo/reset|policies/search|invoices/[^/]+/reprocess)",
                route,
            )
        )
        or (method == "PUT" and route == "/rules")
    ):
        return JSONResponse(
            {"detail": "This action is unavailable in the public demo."}, 403
        )
    if (
        request.headers.get("sec-fetch-site", "same-origin") != "same-origin"
        or request.headers.get("content-type", "").split(";")[0].strip()
        != "application/json"
    ):
        return JSONResponse({"detail": "Use the demo in this browser."}, 403)
    return None
