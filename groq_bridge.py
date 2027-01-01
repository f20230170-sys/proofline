"""Optional private edge for demo samples and opted-in uploads. No DB URL or account here.

The app can request a structured reading of at most 32 typed cells. It cannot
choose a URL, instructions, model, tool, or quota, or retrieve the key.
"""

import json
import os
import sqlite3
import time
from contextlib import asynccontextmanager, closing
from pathlib import Path

import httpx
from fastapi import FastAPI, HTTPException
from fastapi.responses import JSONResponse

from disclosure import LABELS, printed_values
from extract import GROQ_MODEL, MODEL_PROMPT, response_contract, validate_reading

SECRET = Path("/run/secrets/groq_key")
COUNTERS = Path("/quota/requests.sqlite")
URL = "https://api.groq.com/openai/v1/chat/completions"
MAX_MINUTE = 2
MAX_DAY = 30
MAX_TOTAL = 100
NAMES = {field: label for label, field in LABELS.items()}


def credential():
    token = SECRET.read_text(encoding="ascii").strip()
    if not (
        token.startswith("gsk_")
        and len(token) >= 24
        and token.isprintable()
        and " " not in token
    ):
        raise RuntimeError("Invalid demo reader secret format")
    return token


def projection(cells):
    # Re-validate on the egress side; the API does not supply prompt text.
    if not 1 <= len(cells) <= 32:
        raise HTTPException(400, "Invalid field count")
    rows = []
    for name, value in cells:
        if name not in NAMES or not 1 <= len(value) <= 24 or not value.isprintable():
            raise HTTPException(400, "Invalid field")
        rows.append(f"{NAMES[name]}: {value}")
    safe = printed_values("\n".join(rows))
    if json.loads(safe) != [list(cell) for cell in cells]:
        raise HTTPException(400, "Not a printed field")
    return safe


def reserve():
    # Single shared deployment budget, persisted BEFORE I/O including failures.
    # The volume survives visitor resets, new cookies and container replacement.
    with closing(sqlite3.connect(COUNTERS, timeout=3)) as c, c:
        c.execute("begin immediate")
        now = time.time()
        count, day, minute = c.execute(
            "select count(*),sum(at>=?),sum(at>=?) from attempts",
            (now - 86400, now - 60),
        ).fetchone()
        if count >= MAX_TOTAL or (day or 0) >= MAX_DAY or (minute or 0) >= MAX_MINUTE:
            raise HTTPException(429, "Sample reader limit reached")
        return c.execute("insert into attempts(at) values(?)", (now,)).lastrowid


@asynccontextmanager
async def lifespan(app):
    if os.environ.get("GROQ_API_KEY"):
        raise RuntimeError("Use the mounted reader secret only")
    credential()
    with closing(sqlite3.connect(COUNTERS)) as c, c:
        c.execute(
            "create table if not exists attempts(id integer primary key, at real not null, status integer)"
        )
    yield


bridge = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)


@bridge.get("/health")
def health():
    return {"ready": True}


@bridge.post("/read")
def read(cells: list[tuple[str, str]]):
    evidence = projection(cells)
    key = credential()
    ticket = reserve()
    status = 502
    try:
        response = httpx.post(
            URL,
            headers={"Authorization": "Bearer " + key},
            json=dict(
                model=GROQ_MODEL,
                messages=[
                    {
                        "role": "user",
                        "content": [{"type": "text", "text": MODEL_PROMPT + evidence}],
                    }
                ],
                response_format=response_contract(),
                max_completion_tokens=1500,
                reasoning_effort="low",
            ),
            timeout=45,
            follow_redirects=False,
            trust_env=False,
        )
        if response.status_code != 200:
            status = response.status_code if 400 <= response.status_code < 600 else 502
            raise HTTPException(status, "Reader unavailable")
        data = response.json()
        first = data["choices"][0]
        message = first["message"]
        if message.get("refusal") or first.get("finish_reason") != "stop":
            raise ValueError("Incomplete reading")
        validate_reading(json.loads(message["content"]))
        usage = data.get("usage") or {}
        clean = {
            "choices": [
                {"finish_reason": "stop", "message": {"content": message["content"]}}
            ],
            "usage": {
                k: usage[k]
                for k in ("prompt_tokens", "completion_tokens", "total_tokens")
                if type(usage.get(k)) is int and usage[k] >= 0
            },
        }
        result = JSONResponse(clean)
        if key.encode() in result.body:
            raise ValueError("Invalid response")
        status = 200
        return result
    except (
        httpx.HTTPError,
        KeyError,
        ValueError,
        TypeError,
        IndexError,
        AttributeError,
    ):
        raise HTTPException(502, "Reader unavailable") from None
    finally:
        with closing(sqlite3.connect(COUNTERS)) as c, c:
            c.execute("update attempts set status=? where id=?", (status, ticket))


if __name__ == "__main__":
    with closing(sqlite3.connect(COUNTERS)) as con:
        print("Groq reader:", GROQ_MODEL, "· HTTP status, attempts (newest first)")
        print(
            con.execute(
                "select status,count(*) from attempts group by status order by max(id) desc"
            ).fetchall()
        )
