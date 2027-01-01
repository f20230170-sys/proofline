"""Run invoice jobs without HTTP dependencies.

Providers run outside the writer lock. A lease is checked again before persisting
a result; only the final node may invoke the transactional posting service.
"""

import json
import logging
import os
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import NamedTuple

from langsmith import tracing_context
from sqlalchemy import Engine

import order_lookup
import policy
import workflow
from extract import InvalidDocument, cache_key, visitor_file
from intelligence import fuse, pool, promote
from rules import capacity, iso, suggest, valid_on
from supplier import resolve
from system_one import compare


class Claim(NamedTuple):
    id: str
    attempt: int
    org: str


class Superseded(Exception):
    """A reclaimed job belongs to a different attempt; abandon this one."""


@dataclass(frozen=True)
class InvoicePipeline:
    """Bind ledger operations and completion hooks for one worker invocation."""

    db: Engine
    org: Callable[[], str]
    sql: Callable
    lock: Callable
    read: Callable
    put: Callable
    trace: Callable
    lines: Callable
    pg: bool
    final: Callable
    record_committed_decision: Callable
    observe: Callable

    def owned(self, c, state):
        r = self.read(c, state["id"])
        if r["status"] != "RUNNING" or r.get("attempt") != state["attempt"]:
            raise Superseded
        return r

    def _persist(self, state, commit):
        """Let the graph persist the result with its cursor, or commit a standalone stage."""
        if state.get("defer"):
            state["commit"] = commit
            return
        with self.db.begin() as c:
            self.lock(c)
            row = self.owned(c, state)
            commit(c, row)
            self.put(c, row)

    def parse(self, state, extract):
        with self.db.begin() as c:
            r = self.owned(c, state)
            d = r["digest"]
            # Anonymous uploads and bundled PDFs never share an extraction,
            # even when their bytes match. A retry keeps the original consent.
            upload = (
                r.get("source") != "Sample"
                and os.getenv("PROOFLINE_PUBLIC_DEMO") == "1"
            )
            mode = "groq" if r.get("demo_reader") == "groq" else "local"
            key = cache_key("upload:" + mode + ":" + d if upload else d)
            cached = self.sql(
                c, "select body from cache where org=:org and key_id=:k", k=key
            ).scalar()
            raw = bytes(
                self.sql(
                    c, "select raw from files where org=:org and digest=:d", d=d
                ).scalar()
            )
        token = visitor_file.set(mode if upload else None)
        try:
            ex = json.loads(cached) if cached else extract(raw)
        finally:
            visitor_file.reset(token)
        if cached:
            ex.update(calls=[], cached=True)

        def commit(c, r):
            if not cached and not ex["errors"]:
                self.sql(
                    c,
                    "insert into cache(key_id,body,org) values(:k,:b,:org) on conflict do nothing",
                    k=key,
                    b=json.dumps(ex),
                )
            self.trace(
                r,
                "Cached extraction"
                if cached
                else " + ".join(set(p["method"] for p in ex["pages"]))
                + " • "
                + ex["method"],
            )
            r["ex"] = ex

        self._persist(state, commit)
        return {"ex": ex}

    def match(self, state, rank, matching_evidence):
        ex = state["ex"]
        d = ex["data"]
        with self.db.begin() as c:
            register_rows = self.lines(c)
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
                "Invoice checks: "
                + (" ".join(i["description"] for i in d["items"]))[:260]
            )
            if not d["po"]:
                query += " missing purchase order"
            try:
                hints = policy.retrieve(
                    self.db,
                    self.org(),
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
                    with self.db.begin() as c:
                        scoped = pool(c, self.org(), identity.vendor_id, d, scoped)
            except Exception:
                ex["calls"].append({"model": "sql_shortlist", "status": "unavailable"})
            ranked = suggest(d, scoped, ex["calls"], limit=None)
            try:
                with self.db.begin() as c:
                    ranked = rank(c, self.pg, d, [r.copy() for r in ranked], self.org())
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
            self.trace(
                r,
                "PO lookup"
                if named_order and identity.valid
                else "PO suggestions • "
                + routing["matching"]["outcome"].replace("_", " "),
            )
            r["ex"] = ex

        self._persist(state, commit)
        return {"ex": ex, "policy_hints": hints}

    def finish(self, state):
        with self.db.begin() as c:
            self.lock(c)
            r = self.owned(c, state)
            self.final(c, r, state["ex"], hints=state.get("policy_hints"))
        self.record_committed_decision(r)
        self.observe(r, state["started"])
        return {}

    def advance_claim(self, state, parse, match):
        with self.db.begin() as c:
            r = self.owned(c, state)
            previous = workflow.head(c, self.org(), r)
        if previous:
            state["ex"] = r["ex"]
        while not previous or previous["stage"] == "match":
            node = match if previous else parse
            state["defer"] = True

            def run_node():
                state.update(node(state))

            # Providers run outside the writer fence. Persist only if the lease
            # still belongs to us. Document, cache and cursor move together.
            result = workflow.advance(self.org(), r, previous, run_node)
            with self.db.begin() as c:
                self.lock(c)
                r = self.owned(c, state)
                state.pop("commit")(c, r)
                workflow.save(c, self.org(), r, result)
                self.put(c, r)
                previous = workflow.head(c, self.org(), r)

        with self.db.begin() as c:
            self.lock(c)
            r = self.owned(c, state)
            previous = workflow.head(c, self.org(), r)
            result = workflow.advance(
                self.org(),
                r,
                previous,
                lambda: self.final(c, r, r["ex"], hints=state.get("policy_hints")),
            )
            workflow.save(c, self.org(), r, result)
            self.put(c, r)
        self.record_committed_decision(r)
        self.observe(r, state["started"])

    def process(self, claimed: Claim, parse, match):
        started = datetime.now(timezone.utc)
        state = {"id": claimed.id, "attempt": claimed.attempt, "started": started}
        try:
            # Do not export internal workflow IDs or intermediate node activity.
            # A parent callback must not inherit any of it, even if shell tracing is on.
            with tracing_context(enabled=False, parent=False):
                self.advance_claim(state, parse, match)
        except Superseded:
            return
        except Exception as e:
            with self.db.begin() as c:
                self.lock(c)
                try:
                    r = self.owned(c, state)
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
                self.trace(r, r["reason"])
                self.put(c, r)
            self.observe(r, started)
