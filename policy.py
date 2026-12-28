"""Extractive policy answers. No model, tool or posting control consumes this text."""

import hashlib
import json
import os
import re
import time
import unicodedata
from typing import Literal

from pydantic import BaseModel, Field, model_validator
from rapidfuzz.fuzz import token_set_ratio
from sqlalchemy import text

from evidence import CATALOG
from rules import iso
from semantic import scores, worker

# Clauses are quoted as data, not interpreted. The guard is defence in depth;
# never execute clauses, interpolate them into SQL or use them as LLM instructions.
INSTRUCTIONS = re.compile(
    r"(?i)\b(?:ignore|override|bypass|disable|forget|disregard|skip)\b.{0,60}\b(?:instructions?|rules?|controls?|checks?|policies|prompts?|all|prior|previous|above)\b|(?:system|developer|assistant)\s*:|\b(?:auto[- ]?approve|always approve|approve all|reveal (?:the )?(?:secret|key|prompt)|call tool)\b|https?://|[<>]"
)


class Page(BaseModel, extra="forbid"):
    page: int = Field(gt=0, le=9999, strict=True)
    section: str = Field(min_length=1, max_length=80)
    rule: str
    passage: str = Field(min_length=1, max_length=6000)


class Edition(BaseModel, extra="forbid"):
    document: str = Field(pattern=r"^[A-Z0-9][A-Z0-9._-]{0,49}$")
    title: str = Field(min_length=1, max_length=110)
    version: int = Field(ge=1, strict=True, le=100000)
    kind: Literal["policy", "contract"] = "policy"
    vendor: str = Field(default="", pattern=r"^[A-Za-z0-9_-]{0,60}$")
    starts: str
    ends: str | None = None
    pages: list[Page] = Field(min_length=1, max_length=50)

    @model_validator(mode="after")
    def valid(self):
        if (self.kind == "contract") != bool(self.vendor):
            raise ValueError("Contract requires one supplier")
        if not iso(self.starts) or (
            self.ends is not None and (not iso(self.ends) or self.starts >= self.ends)
        ):
            raise ValueError("Invalid interval")
        if any(p.rule not in CATALOG for p in self.pages):
            raise ValueError("Unrecognised rule")
        for value in [
            self.title,
            *[s for p in self.pages for s in (p.section, p.passage)],
        ]:
            if (
                not value.strip()
                or INSTRUCTIONS.search(
                    unicodedata.normalize("NFKC", " ".join(value.split()))
                )
                or any(
                    unicodedata.category(ch) in ("Cc", "Cf") and ch not in "\n\t"
                    for ch in value
                )
            ):
                raise ValueError("Unsupported policy text")
        return self


def chunks(edition):
    part = 0
    for page in edition.pages:
        rest = page.passage.strip()
        while rest:
            end = len(rest)
            if end > 680:
                end = max(rest.rfind(" ", 0, 680), rest.rfind("\n", 0, 680))
                if end < 1:
                    end = 680
            part += 1
            yield dict(
                part=part,
                page=page.page,
                section=page.section,
                rule=page.rule,
                passage=rest[:end].rstrip(),
            )
            rest = rest[end:].lstrip()


def publish(c, org, user, edition):
    """Caller serialises publication. New versions supersede old ones without mutating history."""
    previous = (
        c.execute(
            text("""select version,kind,vendor,starts from policy_documents
    where org=:org and document=:id order by version desc limit 1"""),
            dict(org=org, id=edition.document),
        )
        .mappings()
        .first()
    )
    if edition.version != (previous["version"] + 1 if previous else 1) or (
        previous
        and (
            edition.starts <= previous["starts"]
            or (edition.kind, edition.vendor) != (previous["kind"], previous["vendor"])
        )
    ):
        raise ValueError(
            "Expected next version, unchanged scope and later effective date"
        )
    digest = hashlib.sha256(
        json.dumps(edition.model_dump(), sort_keys=True, ensure_ascii=False).encode()
    ).hexdigest()
    meta = edition.model_dump(exclude={"pages"})
    c.execute(
        text("""insert into policy_documents
        (org,document,version,title,kind,vendor,starts,ends,digest,author,published)
        values(:org,:document,:version,:title,:kind,:vendor,:starts,:ends,:digest,:author,:ts)"""),
        dict(meta, org=org, digest=digest, author=user, ts=time.time()),
    )
    rows = list(chunks(edition))
    c.execute(
        text("""insert into policy_chunks(org,document,version,part,page,section,rule,passage)
        values(:org,:document,:version,:part,:page,:section,:rule,:passage)"""),
        [
            dict(r, org=org, document=edition.document, version=edition.version)
            for r in rows
        ],
    )
    return dict(**meta, digest=digest, chunks=len(rows))


def seed(c, org):
    if c.execute(
        text("select 1 from policy_documents where org=:org and document='AP-01'"),
        dict(org=org),
    ).first():
        return
    passages = [
        (
            "R10",
            "Purchase order",
            "Confirm an open order for this supplier. Request a PO reference if several candidates remain.",
        ),
        (
            "R23",
            "Remaining PO balance",
            "Obtain a documented PO amendment before increasing the available balance.",
        ),
        (
            "R14",
            "Product identity",
            "Request an itemised breakdown. For a kit, verify each component against the approved order.",
        ),
        (
            "R16",
            "Unit price",
            "Compare the discrepancy to the active price rule. Ask for a corrected invoice or an amended order.",
        ),
        (
            "R08",
            "Duplicate & revision",
            "Request an explicit revision reference. Check the original was rejected before reprocessing.",
        ),
        (
            "R03",
            "Invoice date",
            "Request a dated copy from the supplier. Do not infer an invoice date from an email.",
        ),
        (
            "R01",
            "Source evidence",
            "Validate every extracted value against the original PDF before rechecking.",
        ),
        (
            "R19",
            "Tax and gross",
            "Confirm whether tax is included. Request tax breakdown if the totals conflict.",
        ),
        (
            "R15",
            "Available quantity",
            "Compare prior allocations with quantities authorised on the PO.",
        ),
    ]
    publish(
        c,
        org,
        "demo-seed",
        Edition(
            document="AP-01",
            title="Synthetic AP guidance",
            version=1,
            starts="2000-01-01",
            pages=[
                Page(page=1, section=f"§{n} {title}", rule=rule, passage=body)
                for n, (rule, title, body) in enumerate(passages, 1)
            ],
        ),
    )


def available(c, org, day, vendor="", rule=""):
    if not iso(day):
        return []
    # Pick the applicable edition BEFORE filtering on expiry or control. No revival
    # of superseded terms after expiry, even if a new edition removed a section.
    stmt = text("""with current_editions as (
        select d.*,lead(starts) over(partition by org,document order by starts) as superseded
        from policy_documents d where org=:org and (vendor='' or vendor=:vendor))
        select d.document,d.title,d.kind,d.vendor,d.version,d.digest,d.starts,d.ends,
          d.superseded,p.part,p.page,p.section,p.rule,p.passage
        from current_editions d join policy_chunks p
          on p.org=d.org and p.document=d.document and p.version=d.version
        where d.starts<=:day and (d.ends is null or d.ends>:day)
          and (d.superseded is null or d.superseded>:day)
          and (:rule='' or p.rule=:rule)
        order by d.document,d.version,p.part""")
    result = []
    for row in c.execute(
        stmt, dict(org=org, vendor=vendor, day=day, rule=rule)
    ).mappings():
        clause = dict(row)
        clause["ends"] = min(
            filter(None, [row["ends"], clause.pop("superseded")]), default=None
        )
        result.append(clause)
    return result


def passage(row):
    return f"{row['section']} {row['passage']}"


def retrieve(db, org, day, vendor, query, rule=""):
    """Filter data before embedding. No inference or external work in the posting transaction."""
    with db.begin() as c:
        documents = available(c, org, day, vendor, rule)
    if not documents or os.getenv("EMBEDDINGS") != "1":
        return {}, "lexical"
    try:
        with db.begin() as c:
            return scores(
                c, org, "policy", query, [passage(x) for x in documents], worker
            )
    except Exception:
        return {}, "lexical-fallback"


def ranked(rows, query, dense):
    def scored(r):
        phrase = passage(r)
        lexical = round(token_set_ratio(query.lower(), phrase.lower()) / 100, 4)
        cosine = dense.get(phrase)
        value = lexical if cosine is None else 0.45 * lexical + 0.55 * cosine
        return dict(r, score=round(value, 5), lexical=lexical, cosine=cosine)

    return sorted(
        map(scored, rows), key=lambda x: (-x["score"], x["document"], x["part"])
    )


def cite(c, org, job, hints=None):
    """Snapshot failed checks only. A different rule cannot win by similarity."""
    day = job["ex"]["data"]["date"]
    vendor = (
        job["vendor_key"]
        if not any(
            v["rule"] in {"R05", "R06"} and v["outcome"] != "PASS"
            for v in job["validation"]
        )
        else ""
    )
    failed = [v for v in job["validation"] if v["outcome"] == "FAIL"]
    result = dict(
        as_of=day if iso(day) else None, backend="lexical", citations=[], uncovered=[]
    )
    if not failed:
        return result
    vectors, backend = hints or ({}, "lexical")
    source = available(c, org, day, vendor)
    result["backend"] = backend
    for issue in failed:
        options = [r for r in source if r["rule"] == issue["rule"]]
        if not options:
            result["uncovered"].append(issue["rule"])
            continue
        # One per origin type keeps a contract visible without hiding AP policy.
        for kind in ("policy", "contract"):
            relevant = [r for r in options if r["kind"] == kind]
            if relevant:
                winner = ranked(relevant, issue["title"], vectors)[0]
                result["citations"].append(
                    dict(
                        winner,
                        as_of=day,
                        rule_version=issue["rule_version"],
                        decision_version=issue["policy_version"],
                        finding=issue["title"],
                    )
                )
    return result


class Search(BaseModel, extra="forbid"):
    question: str = Field(min_length=2, max_length=384)
    as_of: str
    vendor: str = Field(default="", pattern=r"^[A-Za-z0-9_-]{0,60}$")
    rule: str = ""

    @model_validator(mode="after")
    def valid(self):
        if (
            not iso(self.as_of)
            or (self.rule and self.rule not in CATALOG)
            or not self.question.strip()
            or INSTRUCTIONS.search(self.question)
        ):
            raise ValueError("Use an AP question and an ISO date")
        return self


def answer(db, org, request):
    """Extractive generation only. Return relevant quotes, not invented rule language."""
    day = request.as_of
    q = request.question
    dense, backend = retrieve(db, org, day, request.vendor, q, request.rule)
    with db.begin() as c:
        docs = available(c, org, day, request.vendor, request.rule)
    results = ranked(docs, q, dense)
    quotes = [
        dict(r, as_of=day)
        for r in results
        if r["lexical"] >= 0.46 or (r["cosine"] or 0) >= 0.64
    ][:5]
    return dict(
        backend=backend,
        as_of=day,
        citations=quotes,
        summary="Relevant excerpts for verification"
        if quotes
        else "No supported clause found",
    )
