"""Apply one invoice decision inside the caller's locked transaction.

Automatic checks and authorised manual review share this path. The ledger,
audit, evidence and outbox must either all be written or all roll back.
"""

import json
import time
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from decimal import localcontext
from time import perf_counter_ns

import operations
import order_lookup
import po_lines
import policy
import reconciliation
from access import current
from evidence import check_candidate
from intelligence import insights
from rules import capacity, num


def record_action(c, r, sql):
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


@dataclass(frozen=True)
class Posting:
    """Bind scoped ledger operations without opening a second transaction."""

    org: Callable[[], str]
    sql: Callable
    put: Callable
    trace: Callable
    locked_register: Callable
    settings: Callable
    decide: Callable
    stamp_checks: Callable

    def final(self, c, r, ex, action=None, *, hints=None):
        selection_started = perf_counter_ns()
        locked = self.locked_register(c)
        records = list(locked.values())
        cfg = self.settings(c)
        past, decisions = reconciliation.posting_history(c, self.org())
        hist = [
            dict(h["ex"]["data"], status=h["status"], vendor_key=h.get("vendor_key"))
            for h in past
            if h["id"] != r["id"] and h["status"] in ["APPROVED", "REVIEW", "REJECTED"]
        ]
        out = self.decide(
            ex,
            records,
            hist,
            cfg["tolerance"],
            r.get("selected", ""),
            r.get("verified", False),
            action == "approve" and current.get().role in {"demo", "manager"},
        )
        r["lookup"] = order_lookup.compare(
            c,
            self.org(),
            locked,
            ex["data"],
            r.get("selected", ""),
            out,
            selection_started,
        )
        copies = sum(
            h["id"] != r["id"]
            and h["digest"] == r["digest"]
            and h["status"] == "APPROVED"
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
            proof = reconciliation.check_claims(
                c, self.org(), locked, r["alloc"], decisions
            )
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
                updated = self.sql(
                    c,
                    "update procurement set body=:b where org=:org and ref=:j",
                    b=json.dumps(new),
                    j=j,
                )
                if updated.rowcount != 1:
                    raise RuntimeError("PO line not posted")
                po_lines.debit(c, self.org(), j, a)
                self.sql(
                    c,
                    """insert into item_allocations(org,job,ref,po,sku,qty,net)
                    values(:org,:job,:ref,:po,:sku,:qty,:net)""",
                    job=r["id"],
                    ref=j,
                    **a,
                )
                self.sql(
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
            record_action(c, r, self.sql)
        self.stamp_checks(r, time.time())
        # Bind quotes to this revision after the posting checks; never feed them back.
        try:
            with c.begin_nested():
                r["policy_evidence"] = policy.cite(c, self.org(), r, hints)
        except Exception:
            r["policy_evidence"] = dict(
                backend="unavailable", citations=[], uncovered=[]
            )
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
        self.trace(r, "Checks completed • " + r["status"])
        r["finished"] = time.time()
        self.put(c, r)
        self.sql(
            c,
            "insert into outbox(id,body,org) values(:i,:b,:org)",
            i=uuid.uuid4().hex,
            b=json.dumps({"id": r["id"], "status": r["status"]}),
        )

        if r["status"] == "APPROVED":
            # A silent write failure is a technical rollback, never a partially held claim.
            reconciliation.assert_posted(c, self.org(), r["id"], proof)
