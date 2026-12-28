# Can we trust the remaining PO balance?

**Read-only comparison.** Procurement → **Check balances** runs once on demand.
A check does not reserve goods, authorise an invoice, journal a payment, fix a
balance or switch the source used by the posting worker. Its result is a snapshot;
run it again after an import or decision. Use synthetic documents only.

## What stops an approval?

The screen is read-only. The worker and reviewer separately run the same R30
posting check inside the transaction. There is no override.

1. Take the existing writer lock. Resolve each PO and SKU to its actual scoped
   database reference, not its position in a list. Keep the original document,
   duplicate, authority, quantity, amount and price checks. A rejection stays a rejection.
   [Compare order selection](#order-selection-005) before spending. A second
   possible PO can make a match ambiguous even with a correct balance.
2. For an otherwise eligible invoice, rebuild available units and net from the
   opening **minus prior consumption minus committed allocations**. Compare
   decisions, allocations and receipts. Verify the recorded capacity, then
   require the requested amount to fit. Use actual pre-tax net, not list price.
3. Check **every target before any debit**. A mismatch on one requested line holds
   the entire invoice for review with no allocation, receipt or balance change.
   The event says REVIEW. Other orders remain usable. Unassigned observations
   stay in the manager report for investigation; they are not attributed to
   arbitrary lines. Neither correction, tolerance replay nor manual retry can
   remove a hold without a fresh check. Rejecting a bad document and submitting
   a properly referenced correction is still valid.
4. Evidence records the order, SKU, expected and recorded amounts, proposed use,
   currency, issue codes, source, control and policy versions and evaluation time.
   The review history preserves the original observations.
5. Stage the register, SQL line, journal, receipt, decision, review history and
   outbox together. Check the full receipt set and both deltas before commit. A technical
   failure rolls everything back, not just the last purchase order.

**Interview example.** A two-order invoice fits both recorded limits. One order
shows INR 500,001 but the evidence supports only INR 500,000. A simple
"can we afford this?" check would pass. R30 instead holds both invoice lines.
Neither the second order's spare capacity nor a reviewer retry resolves the issue.

```bash
python -m pytest -q tests/test_posting_guard.py -k 'two_po_hold or lost_receipt'
```

## Confirming legacy openings

In Procurement, check balances. For a complete but unconfirmed legacy order,
select the **original order register** and press **Confirm matching lines**.
Use synthetic CSV/XLSX in the standard import format. This is not Import.
Do not supply an export of current balances or a later order revision.

- Submit only the relevant historical lines. A manager supplies separate source
  evidence for PO, SKU, vendor ID, currency, ordered quantity, unit price, prior
  quantity and prior net. All eight facts and recorded history must match.
  Validate the entire batch before recording any confirmation. Repeating the
  same match does not replace the original actor, time or facts.
- `POST /api/v1/procurement/confirm-openings` accepts multipart field `file` with
  the same manager authorisation as the report. A 200 response counts matched
  rows including confirmed matches; a 422 makes no change. Missing historical
  fields or separate discrepancies require investigation, not guessed usage.
- Confirmation leaves capacity and approvals untouched. A held invoice still
  needs the normal review process. This is a manager attestation, not an
  authenticated ERP feed. The application cannot establish who authored the
  file. Use named company credentials for accountability; an unconfigured local
  demo is deliberately open.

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
- **UNVERIFIED** — no known discrepancy but old order facts are missing or unconfirmed.
  Unknown values are null, not zero. Check the original register or prior invoices.
- **DRIFT** — at least one inconsistency, missing record, invalid value, unmatched
  posting or overdrawn line. Investigate the source evidence before relying on
  the balance. Do not repair by reprocessing, importing over an approved ledger
  or editing a live database. A discrepancy on a claimed line
  blocks the entire invoice at approval.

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
| sql_balance | SQL line quantity left | SQL line net left |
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

## Parallel order lines (004)

**Example.** PO-101 starts with ten notebooks and four already used. Approving
one more leaves five and INR 250,000 net. On upgrade, the new line starts at
**five**, not ten and not four. We check history against the opening without
debiting again. A copy that matches is not independent proof of what was ordered.

- `po_orders` stores one header per organisation and PO, with the vendor
  snapshot, order status and currency. `po_lines` is keyed by organisation, PO
  and SKU. A separate unique, scoped reference links the current import row.
  Reordering an allowed replacement changes positions, not the SKU to debit.
  Replacement is forbidden after approval. A debit changes only remaining
  quantities and net, never the ordered or prior facts.
- Back up the synthetic ledger, stop old servers and workers, then start the
  new application. Alembic `004_po_lines` copies closing quantities and net once.
  It never changes decisions, allocations, confirmations or receipts. Missing
  identities leave a reconciliation gap; absent numeric facts stay null.
  Duplicate keys or conflicting headers stop migration. Check the revision
  and restore a verified pre-upgrade backup before reverting the application.
  Never mix writer versions.
- In an isolated rehearsal only, downgrading 004 removes the two parallel
  tables while retaining 003. Preserve evidence first: rebuilding a projection
  discards evidence of discrepancies. Do not downgrade, restart, edit balances
  or import over a discrepancy as a repair.
- The application still selects orders from the register. Under the writer
  lock R30 compares header and line facts, quantity and net for each claim.
  It debits each representation from its **own** balance using actual pre-tax
  net. It verifies the staged decision, balances, journal and receipts before
  commit. A missing or inconsistent line before posting holds the entire
  invoice for review, not unrelated orders. A failed staged write rolls back
  both orders and the outbox. Only a technical failure permits technical retry.
- The manager API adds `sql_balance` (decimal strings or null) and `parity`.
  MATCH means the two copies agree; still check the history and report status.
  INCOMPLETE indicates missing facts. MISMATCH can include MISSING_SQL_LINE,
  SQL_FACT_DRIFT or SQL_BALANCE_DRIFT. A matching net does not prove that
  units, supplier, currency or other facts are correct. The report never writes.
- PostgreSQL uses NUMERIC; SQLite uses decimal text for the new facts and
  capacity. Two four-decimal inputs can produce an eight-decimal product.
  Only internal remaining capacity uses the wider parser. Invoice and import
  fields keep the original limits. There is no rounding allowance for drift.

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
- `003_posting_evidence` copies each current journal line to the scoped
  `posting_receipts` table as `backfill` **once**. It is a historical comparison
  point, not independent proof of earlier quantities. New receipts are written
  with each approval. Database triggers reject ordinary updates and deletes;
  SQLite also rejects replacement of a receipt. This does not protect against
  database owners, restoring an old backup or pre-upgrade tampering.
  `opening_confirmations` retains matched facts and who confirmed them, not
  the full uploaded file.
- The report reads the workspace in one snapshot: explicit BEGIN on SQLite,
  repeatable-read/read-only transaction on PostgreSQL. A second connection
  can replace a register between reads without mixing revisions. The SQLite
  concurrency fixture uses WAL to permit the writer to commit during a read.
  No writer lock is requested by the comparison. A long read can still delay
  a writer in rollback-journal mode.

**Limits.** The manager report scans a workspace on demand. The writer now
runs the same workspace comparison before and after staging a candidate posting.
It reads job JSON and indexes order lines and approvals, so writer cost grows
with history. These are demo-scale controls, not a throughput claim.
It cannot establish independent truth if all evidence was altered consistently,
reconstruct missing prior invoices, guarantee journal immutability or certify
old numeric precision. SQLite's existing NUMERIC posting column can coerce
high-precision values. Investigate any discrepancy rather than applying an
epsilon. No automatic repair, signed audit, or switch to normalised balance
reads is enabled. Require source evidence and a separately reviewed control
before that switch.

## Order selection (005)

**Why look twice?** A bill has no printed PO. The register shows one eligible
order but the SQL copy shows two. Checking just the balance on the first order
misses that conflict. R10 now holds this bill for review without posting.
An unrelated explicit order can still proceed. SQL cannot approve a bill.

**Decision boundary.** The worker and reviewer take the current writer lock,
resolve the supplier and run the deterministic rules on the register. Before
posting, they compare exact matches with a second read from scoped SQL headers
and lines on the same connection. This checks the data sources and lookup,
not the correctness of a shared product predicate. An approved allocation must
also agree with the observed register claims.

- Printed, reviewer-selected and split orders use company and PO keys. A split
  invoice retains source-line order. A missing line reference is not permission
  to infer across all orders. For inferred orders 005 indexes organisation,
  supplier, currency, order status and PO. Check remaining units in Decimal.
  Preserve ties rather than picking the first result. No date eligibility yet.
- Compare ordered invoice position, order, SKU and actual import reference.
  Compare requested quantity, net, remaining quantities and amounts,
  supplier, order status, currency and unit price. Components use the order
  price times quantity; ordinary lines use the invoice's net even when price
  tolerance applies. Repeated matches cannot create more capacity.
- Invoice detail JSON: `lookup` records path, authority, status and, when
  compared, row counts, candidate counts, issue codes and microseconds. Counts
  are line matches, not unique orders. `MATCH` can include zero matches or a tie:
  agreement is not eligibility. Unresolved supplier inference skips SQL.
  Reviewer history preserves `prior_lookup` and rechecks the current catalogue.
  Earlier jobs need not have this evidence.
- `DRIFT` prevents a new approval. Inspect the R10 selection check and separate
  R30 posting evidence. A rejection stays rejected. No automatic repairs or
  clearance by tolerance simulation. Query interruption aborts the transaction;
  retry the failed job after recovery. There is no automatic bypass.

**Rollback rehearsal.** Stop all workers and API processes, back up synthetic
data and restart to apply 005 (index only). Default `PROOFLINE_ORDER_LOOKUP=compare`.
Only for a diagnosed lookup issue with a verified register, preserve evidence,
stop the processes and restart all with `PROOFLINE_ORDER_LOOKUP=register`.
Verify `BYPASSED` on a new synthetic case. This disables the new alternative-order
veto but **not** dual writes, R30 balance checks or receipts. It is not a remedy
for unresolved drift. Do not drop tables or release a held invoice simply by
changing the flag. Unset it on all processes, restart and check a fresh `MATCH`.
Unsupported values fail startup. There is no SQL-only mode. See the rollback
test in `tests/test_order_lookup.py`.

### Writer cost rehearsal

Run `python -m pytest -q -s tests/bench_order_lookup.py` on a disposable SQLite
ledger, then repeat with `TEST_DATABASE_URL` pointing at a **private, empty**
PostgreSQL database ending in `_test`. **The fixture clears its tables.**
One synthetic explicit invoice, one matching row, distinct POs, no prior
decisions. Two warmups then 15 samples; independent column medians in ms.
These are local measurements, not performance requirements.

| Engine | Register lines | Register read through selection | SQL lookup and matching | Locked work before rollback |
| --- | ---: | ---: | ---: | ---: |
| SQLite | 10 | 1.377 | 0.256 | 9.020 |
| SQLite | 500 | 5.878 | 0.555 | 161.750 |
| PostgreSQL | 10 | 3.322 | 1.073 | 27.512 |
| PostgreSQL | 500 | 9.142 | 0.989 | 252.114 |

Intervals overlap. The first starts before loading the locked register and
includes history and the decision. The second covers only the alternative SQL
query and matching. The last starts after acquiring the writer lock and includes
the job read, both reconciliation passes, staged postings, receipts, decision
and outbox. Each sample rolls back to the same initial state. No lock wait,
commit, contention or production throughput measured. The narrow lookup does
not remove the full scans. Profile both reconciliation passes and prove the
same controls under competing claims before narrowing the lock.

## Local regression checks

```bash
python -m pytest -q tests/test_order_lookup.py tests/test_po_lines.py tests/test_posting_guard.py tests/test_reconciliation.py tests/test_ledger.py tests/test_workspaces.py tests/test_procurement.py
```

Use an isolated database ending in `_test` for the PostgreSQL variant, as in
[the handoff](PROGRESS.md). Fixtures clear their own tables. The files cover
balanced and damaged records, equal-and-opposite drift, simultaneous register
replacement, legacy backfill twice with and without opening evidence, independent
company policy and permissions, and posted quantities after a concurrent claim.
The teams browser check visits Procurement as both a maker and a manager.
