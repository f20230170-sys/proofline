# Can we trust the remaining PO balance?

**Read-only comparison.** Procurement → **Check balances** runs once on demand.
A check does not reserve goods, authorise an invoice, journal a payment, fix a
balance or switch the source used by the posting worker. Its result is a snapshot;
run it again after an import or decision. Use synthetic documents only.

## Demo in under a minute

1. Start a fresh local demo and open Procurement. Run the check. Expand
   **Balance breakdown**. PO-101 starts with 10 units × INR 50,000 = INR 500,000
   before tax. Four units and INR 200,000 were already used before onboarding.
   The expected remainder is six units and INR 300,000.
2. Process 01 once. Run the check again. One posting consumes those six units and
   INR 300,000. Nothing remains. The INR 54,000 tax is not PO spend.
3. Process 06 and 11. The duplicate and the excess claim do not spend more.
   The report still counts one posting and shows zero left. A balance match
   is **not** an invoice decision.
4. For a discrepancy demo, run the isolated test below, not an UPDATE on the demo
   or a shared ledger. The fixture increases one balance by one rupee and decreases
   a second by one rupee. The total looks right, but both exceptions remain visible.

## Read contract

`GET /api/v1/procurement/reconciliation` takes no request body and no company
selector. Named workspaces require an individual manager key. For a local demo,
the existing optional manager-key check applies. Without keys, the loopback
demo is deliberately open. Never publish a demo or copy keys into tickets.

```bash
# Local demo only, no keys configured. Show the first line of this snapshot.
curl -fsS http://127.0.0.1:8000/api/v1/procurement/reconciliation |
  python -c 'import json,sys; r=json.load(sys.stdin); print(r["status"],r["postings"],r["lines"][0])'
```

A successful read returns **200**, even when records disagree.
Authentication failures are 401/403, not a zero-exception report. A failed read
is not evidence of balance. Responses are private and not cacheable. Do not share
order details as a public trace.

- **BALANCED** — every checked line agrees and no unresolved job or posting issue
  was found. This measures internal consistency, not supplier truth or approval eligibility.
- **UNVERIFIED** — no known discrepancy but some older order facts are missing.
  Unknown values are null, not zero. Check the original register or prior invoices.
- **DRIFT** — at least one inconsistency, missing record, invalid value, unmatched
  posting or overdrawn line. Investigate the source evidence before relying on
  the balance. Do not repair by reprocessing, importing over an approved ledger
  or editing a live database. A mismatch is informational at this stage, not a
  new block on the existing approval path.

`postings` counts journal lines, not invoices. `exceptions` counts affected
register lines once each plus the observations in `unassigned`, not the number
of error strings. A job-level problem such as missing evidence may have no line
to display. The header can therefore require investigation even if individual
lines match. `lines` is ordered by the register reference within this workspace.
The UI puts the exceptions first.

### Independent calculation

For each scoped PO and SKU, use quantity and **net** independently. Under the
existing import convention the quantity times the original unit price is the
net ceiling. Do not convert currencies or substitute tax-inclusive totals.

| Pair in a line | Quantity | Net |
| --- | --- | --- |
| ordered | Original quantity | Original quantity × original unit price |
| prior | Imported prior quantity | Imported prior net, **not** quantity × price |
| posted | Sum of journal quantities | Sum of journal net at actual posted prices |
| expected | Ordered − prior − posted | Ordered − prior − posted |
| recorded | Register quantity left | Register net left |
| difference | Recorded − expected | Recorded − expected |

A positive difference overstates capacity. A negative one understates it. Use
the decimal strings without rounding to a display precision. Example: a PO
with 10 units at INR 1,000 and a five-unit posting of INR 5,250 should show
**5 units and INR 4,750**, not INR 5,000. Quantity and money must pass separately.
No line, currency or workspace can cancel a different line's shortfall.

Read approved allocation evidence from the committed job, compare each job,
register reference, PO, SKU, quantity and actual net against the numeric
journal, then subtract journal entries exactly once. A missing posting, a
posting for an unapproved job, wrong target or changed value remains an exception
even if the register agrees with the changed journal. An invalid posting is
not treated as a free zero. No AP decisions are rerun. No reviewer notes, files
or model prompts are included in the response.

## What is stored and what is not changed

- Back up a synthetic ledger before upgrading and stop old writers. Normal startup
  upgrades via Alembic, under the existing startup lock. **The migration writes a
  new table. The report does not.** Restore the prior backup to roll back; the
  migration refuses to discard opening evidence on downgrade.
- `002_order_openings` stores one `po_openings` record per organisation and
  register position, including order and SKU, vendor ID, currency, ordered
  quantity, unit price, prior quantity, prior net and provenance. PostgreSQL
  uses NUMERIC. SQLite opening facts use text to preserve decimal input.
  The mutable register and transactional journal stay in place.
- On a validated import, both sets are replaced atomically subject to the
  original pre-approval restriction. A failed replacement rolls back both.
  A normal posting never updates the opening. Register deletion alone cannot
  erase the comparison record.
- For an old database, 001 first recovers scoped posting evidence. 002 reads
  **only original fields**, never `qty_left` or `net_left`, when capturing
  opening capacity. Provenance is `legacy`, `incomplete` or `import`.
  Repeated upgrades do not re-baseline drift or replay a historical debit.
  Legacy facts are a one-time copy, not independent supplier attestation.
- The report reads the workspace in one snapshot: explicit BEGIN on SQLite,
  repeatable-read/read-only transaction on PostgreSQL. A second connection
  can replace a register between reads without mixing revisions. The SQLite
  concurrency fixture uses WAL to permit the writer to commit during a read.
  No writer lock is requested by the comparison. A long read can still delay
  a writer in rollback-journal mode.

**Limits.** This is an on-demand workspace scan, not a continuously running
control. It reads job JSON and retains indexes of order lines and approvals.
It cannot establish independent truth if all evidence was altered consistently,
reconstruct missing prior invoices, guarantee journal immutability or certify
old numeric precision. SQLite's existing NUMERIC posting column can coerce
high-precision values. Investigate any discrepancy rather than applying an
epsilon. No automatic repair, signed audit, or switch to normalised balance
reads is enabled. Require source evidence and a separately reviewed control
before that switch.

## Local regression checks

```bash
python -m pytest -q tests/test_reconciliation.py tests/test_ledger.py tests/test_workspaces.py tests/test_procurement.py
```

Use an isolated database ending in `_test` for the PostgreSQL variant, as in
[the handoff](PROGRESS.md). Fixtures clear their own tables. The four files cover
balanced and damaged records, equal-and-opposite drift, simultaneous register
replacement, legacy backfill twice with and without opening evidence, independent
company policy and permissions, and posted quantities after a concurrent claim.
The teams browser check visits Procurement as both a maker and a manager.
