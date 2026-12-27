"""Read-only AP signals. No settlement state, control overrides or ledger writes."""

import re
from collections import defaultdict
from datetime import date, datetime, time, timedelta, timezone
from decimal import ROUND_HALF_UP, Decimal

from rules import iso, norm, num

IST = timezone(timedelta(hours=5, minutes=30), "IST")
WEEK = 7 * 86400
BASE_WEEKS = 8
MIN_HISTORY = 8
SLA = timedelta(hours=48)
SOON = timedelta(hours=24)
PLACES = {"INR": 2, "USD": 2, "EUR": 2, "GBP": 2, "JPY": 0, "KWD": 3}
TERMS = re.compile(
    r"(?:(?P<pct>[0-9]{1,2}(?:\.[0-9]{1,2})?)\s*%?\s*/\s*(?P<early>[0-9]{1,3})(?:\s*,\s*|\s+))?"
    r"net\s+(?P<net>[0-9]{1,3})",
    re.I | re.ASCII,
)


def now():
    return datetime.now(timezone.utc)


def frequency(row, history):
    """Called once per locked evaluation with ONLY this workspace's register.

    Compare the week ending at receipt with the eight prior weeks. Count
    distinct approved numbers, not attempts. Rechecks keep the same window.
    """
    vendor = row.get("vendor_key")
    number = norm(row["ex"]["data"]["number"])
    if not vendor or not number or row["status"] not in {"APPROVED", "REVIEW"}:
        return None
    if any(
        not check["ok"] and check.get("rule") in {"R05", "R06", "R07", "R08", "R09"}
        for check in row["checks"]
    ):
        return None
    start = row["created"]
    # Most recent receipt wins for any repeated historical business identity.
    ages = {}
    for other in history:
        if (
            other["id"] == row["id"]
            or other.get("vendor_key") != vendor
            or other["status"] != "APPROVED"
        ):
            continue
        age = start - other["created"]
        if not 0 < age <= WEEK * (BASE_WEEKS + 1):
            continue
        key = norm(other["ex"]["data"]["number"])
        if key and key != number:
            ages[key] = min(age, ages.get(key, age))
    recent = 1 + sum(age <= WEEK for age in ages.values())
    baseline = len(ages) + 1 - recent
    # Strictly more than twice normal weekly volume, and at least three.
    threshold = max(3, (2 * baseline) // BASE_WEEKS + 1)
    return dict(
        vendor=vendor,
        anchor=start,
        window_days=7,
        baseline_weeks=BASE_WEEKS,
        baseline=baseline,
        minimum=MIN_HISTORY,
        recent=recent,
        threshold=threshold,
        flagged=baseline >= MIN_HISTORY and recent >= threshold,
    )


def original(ex, key):
    """Only a stable local printed reading, not a model proposal or an edit."""
    source = ex.get("sources", {}).get(key, {})
    value = ex["data"].get(key, "")
    return bool(
        value
        and source.get("method") == "PDF"
        and source.get("raw")
        and source.get("value") == value
    )


def terms(row, today):
    """Invoice day is day zero. The last qualifying day is inclusive, IST."""
    ex = row.get("ex") or {}
    d = ex.get("data") or {}
    text = d.get("terms", "").strip()
    if not text:
        return {"state": "missing"}
    invalid = {"state": "verify"}
    date_text = d.get("date", "")
    if (
        not iso(date_text)
        or not original(ex, "date")
        or not original(ex, "terms")
        or any(
            e.startswith(("Conflicting Terms", "Conflicting Invoice Date"))
            for e in ex.get("errors", [])
        )
    ):
        return invalid
    match = TERMS.fullmatch(text)
    if not match:
        return invalid
    issued = date.fromisoformat(date_text)
    net = int(match["net"])
    if not 1 <= net <= 365 or issued > date.max - timedelta(days=net + 1):
        return invalid
    due = issued + timedelta(days=net)
    schedule = dict(due=str(due), state="net")
    if not match["pct"]:
        return schedule
    pct = Decimal(match["pct"])
    days = int(match["early"])
    if not 0 < pct < 100 or not 1 <= days <= net:
        return invalid
    end = issued + timedelta(days=days)
    schedule.update(rate=str(pct), deadline=str(end))
    if today < issued:
        return dict(schedule, state="future")
    if today > end:
        return dict(schedule, state="expired")
    if row["status"] != "REVIEW":
        return dict(schedule, state="closed")
    # Unresolved prices can need review, but unsupported amounts, identities,
    # duplicates, tax or currency are not reliable savings evidence.
    passed = {c.get("rule") for c in row["checks"] if c["ok"]}
    required = {"R01", "R05", "R06", "R08", "R13", "R19"}
    code = d.get("currency")
    gross = num(d.get("total"))
    if (
        not required <= passed
        or any(
            not c["ok"]
            and (
                c.get("rule") in required | {"R07", "R09", "R20", "R28"}
                or c.get("blocking")
            )
            for c in row["checks"]
        )
        or code not in PLACES
        or gross <= 0
        or not all(original(ex, k) for k in ["currency", "total"])
    ):
        return dict(schedule, state="verify")
    unit = Decimal(1).scaleb(-PLACES[code])
    amount = (gross * pct / 100).quantize(unit, rounding=ROUND_HALF_UP)
    if (
        amount <= 0
        or amount >= gross
        or gross != gross.quantize(unit, rounding=ROUND_HALF_UP)
    ):
        return dict(schedule, state="verify")
    return dict(
        schedule, state="active", currency=code, basis=str(gross), potential=str(amount)
    )


def project(row, instant):
    """One read-time clock for the queue and detail; never persist live eligibility."""
    if instant.utcoffset() is None:
        raise ValueError("An offset-aware clock is required")
    local = instant.astimezone(IST)
    schedule = terms(row, local.date())
    clock = None
    if row["status"] == "REVIEW":
        limit = datetime.fromtimestamp(row["created"], IST) + SLA
        candidates = [(limit, "receipt")]
        for key, kind in [("due", "net"), ("deadline", "discount")]:
            if key not in schedule or (
                key == "deadline" and schedule["state"] != "active"
            ):
                continue
            cutoff = date.fromisoformat(schedule[key]) + timedelta(days=1)
            candidates.append((datetime.combine(cutoff, time.min, IST), kind))
        deadline, basis = min(candidates, key=lambda c: c[0])
        left = deadline - local
        state = (
            "overdue"
            if left <= timedelta(0)
            else "soon"
            if left <= SOON
            else "scheduled"
        )
        clock = dict(
            at=deadline.isoformat(),
            basis=basis,
            state=state,
            received_limit=limit.isoformat(),
        )
    return dict(terms=schedule, review_clock=clock)


def queue(rows, instant):
    by_job = {r["id"]: project(r, instant) for r in rows}
    ranked = []
    counts = {"overdue": 0, "soon": 0}
    totals = defaultdict(Decimal)
    for row in rows:
        view = by_job[row["id"]]
        clock = view["review_clock"]
        if not clock:
            continue
        if clock["state"] in counts:
            counts[clock["state"]] += 1
        ranked.append((clock["at"], -row.get("priority", 0), row["created"], row["id"]))
        schedule = view["terms"]
        if schedule["state"] == "active":
            totals[schedule["currency"]] += Decimal(schedule["potential"])
    return dict(
        by_job=by_job,
        as_of=instant.astimezone(IST).isoformat(),
        timezone="Asia/Kolkata",
        **counts,
        order=[row[-1] for row in sorted(ranked)],
        active_by_currency={code: str(value) for code, value in sorted(totals.items())},
    )
