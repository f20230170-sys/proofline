# Proofline requirement audit

Read with [AGENTS.md](../AGENTS.md), the [test plan](test-plan.csv) and
[verification record](PROGRESS.md). This is a local, synthetic AP exercise.
APPROVED means eligible for further processing, never payment. REVIEW maps to
MANUAL_REVIEW in the brief. A technical FAILED job has no financial outcome.
The original brief, if supplied later, supersedes the demo's assumptions.

## What a reviewer can prove

| Business question | Evidence to show | Scope boundary |
| --- | --- | --- |
| Can we bill the last six units once? | 01: INR 27,600 net, 54,000 tax, 354,000 payable. 06 changes the layout but not the business key. 11 asks for another unit. See test_happy, test_duplicate_allocations, test_replay_after_commit and the trace. | Duplicate keys, retries and business duplicates are different cases. A pending review is not an allocation. |
| Can two confident readers be wrong? | See Extraction evidence on a degraded scan, then tests/test_routing.py. Even two identical guesses about an unprinted invoice date cannot clear a hold. Independent order checks are repeated at posting. | The count measures document support, not statistical accuracy. The development examples are not the held-out evaluation. |
| Can we infer a missing order? | 02 has competing models. 03 identifies the other model. See test_match and test_advice_cannot_break_tie. | Suggestions are advisory. No inference about quality on new suppliers or a live model. |
| Can we split a kit using its total alone? | 04 reconciles 50,000 + 10,000 + 2,000 net to 73,160 gross. 05 lacks component evidence. See T061. | Explicit SKU components only; not arbitrary bundles or service milestones. See T043 for explicit line references. |
| How do we distinguish similar names? | T031–032: short name with and without a printed code, a name collision and a conflicting synthetic tax ID in CSV and XLSX. Rechecking edited fields does not clear a source conflict. | A corroborated prefix is not a general alias registry. No external tax validation. |
| Can an invoice use two orders? | T043: race workers in opposite input order, fail the second allocation and verify rollback, then retry once. Repeat with an order available only in the other company. | One PO per printed line. No inferred split, pooling balances or cross-vendor billing. |
| What happens if the database disappears during approval? | T085: `tests/test_outage.py` restarts a real private PostgreSQL process. A new connection checks both PO balances, the journal and the outbox across pre-commit rollback, expired lease, retry and post-commit replay. Technical rollback and reviewer rollback also leave approval and rejection counts unchanged. | Single-node crash recovery. This does not test replication failover, a lost server acknowledgement during COMMIT, or delivery to a live destination. |
| Can two incorrect balances hide behind the right total? | [Manager reconciliation](RECONCILIATION.md) checks the opening, prior spend, committed decision, numeric journal and recorded capacity per company, PO and SKU. Synthetic +1 and −1 remain two exceptions. T071–075 and T107 now assert actual reconstructed outcomes. | An otherwise valid invoice goes to review on any affected discrepancy. All claimed lines pass together or none post. Unrelated orders remain usable. No automatic repair. |
| Can partials or concurrent workers exceed approval? | Exact partial test: 100,000 − 40,000 − 45,000 leaves 15,000, so 20,000 is held. The numbered demo instead uses 40,000 + 40,000, then 30,000. T075 starts 15 and 16 concurrently against 50,000. One posts 40,000. | The benchmark is sequential. Transaction tests, not the benchmark, establish the tested race result. A global lock trades throughput for consistency. |
| Is a corrected invoice a duplicate? | Reject 07 with a reason, then process 08. Run 08 while 07 is pending in a separate fresh demo to see the distinction. Compare original and corrected evidence using T093 and T113. | Shared identity in single-user mode; individual local identities in --teams. No general revision chain across arbitrary invoice numbers. |
| Can rechecking quietly bypass a warning? | Add a shipping amount to an otherwise acceptable PDF. Confirmation and correction must leave it on hold, with zero spend. A missing date can instead be corrected. T092 covers a price correction after a competing allocation. | Pattern-based flags are not bank verification, full arithmetic reconciliation of charges or fraud detection. An unrecognised phrase may be missed. |

## Implementation vs target

**Working** means there is an exercised local path. **Partial** means some behaviour
exists but the stated architecture or assurance is missing. **Unverified** is not
a claim of failure. No part of the target is dropped.

| Area | Current path and evidence | Remaining acceptance work |
| --- | --- | --- |
| Intake and source evidence | Single and batch FastAPI uploads, per-attachment receipts and replay in each workspace, PDF validation, immutable file digest, page text, field and line highlights, versioned extraction cache. T005/T006 exercise quarter-turn recovery and holds for blurred readings. T026/T100 exercise grouped decimals and labelled column drift. Damaged or protected PDFs require replacement. | OCR thresholds are synthetic guardrails, not calibrated probabilities. Unknown layouts or mixed documents can require human review. Validate broader layouts, multilingual or skewed scans and unseen accuracy. Separate multiple invoices inside one PDF and split storage behind a versioned interface. |
| Procurement and tenancy | CSV/XLSX register, prior spend, validation, import before first approval, per-company tolerance and register, invoice-time snapshot, supplier corroboration, optional synthetic tax_id and explicit line-to-PO posting under one lock. | Per-row import report; separate vendor, order, prior-invoice and item endpoints. Dated eligibility, external tax verification, profiles, managed aliases and splitting one line across several orders. |
| Financial controls | [R01–R30](VALIDATION.md): one versioned result per control, with line evidence, dependencies and explicit skips. The real worker and reviewer run the posting guard. See tests/test_validation.py for split orders, missing proof, rollback, conflicting readings, history and authority. | Discounts and unallocated charges are holds, not automatic allocations. Source flags are not a bank-master lookup. Extend document coverage, currency schedules, negative-document handling and reviewer permissions before production. No retroactive evidence. |
| Durability and recovery | Alembic 002 stores opening facts; 003 adds manager confirmation and append-only receipts for the locked R30 check. 004 stores scoped order headers and lines alongside the register and checks both before and after posting. 005 compares SQL alternatives with register choices under the same lock, including competitor POs on inferred matches. T071–075 and T107 compare balances on both engines. SQLAlchemy transactions, database jobs/cache/outbox, stale-attempt fence, manual retry for technical errors, recorded event cursor, locked recheck and rollback. Outbox retries retain the event ID. T085 covers a real process outage. The best-effort decision counter runs outside both posting transactions. | Jobs and authoritative register reads still use JSON in SQL. PDFs are blobs. Alembic scopes legacy rows, members and numeric allocations. Normalise the remaining line, field, policy and task bodies. Verify register provenance externally. Prove a reversible change of authority before switching reads. Receipts protect against ordinary rewrites, not a privileged owner. [R30 v3](RECONCILIATION.md#transaction-scoped-posting-evidence) checks the workspace once and verifies the exact changes before commit. Both reads still cover all workspace evidence. Replace coarse writer and ordered register locks with fine-grained line locks. See [007: scoped interrupt recovery, heartbeat and retry limits](AUTOMATION.md). Extend local process tests to failover and lost commit acknowledgements. Delivery is at-least-once, not exactly-once. |
| AI and retrieval | Template + Tesseract; [local GLiNER CPU smoke test](SYSTEM_ONE.md) through the invoice worker; optional Jev choice fallback and strict Nano/Mini extraction with offline provider contracts; candidate ranking and local policy advice. Cache keys include extractor configuration. T082–T083: source checks before escalation, protected PDF readings, bounded PO choices and visible reasons. Offline doubles cover gaps, conflicts, timeout, malformed output and agreeing on the wrong SKU. | Verify account-specific Jev and GPT requests with separate approval. Calibrate the local comparison threshold independently. Mac runtime unverified. Unknown layouts, strict source grounding, redaction, calibration on new vendors, and broader vendor resolution still need evaluation. [BGE hybrid and dated contracts](RETRIEVAL.md) verified on synthetic cases on both engines. Source pages are submitted as structured data; real contract provenance, scale and unseen-policy quality remain unverified. No model may authorise an allocation. |
| API, access and operator UI | Eight React views, PDF previews, evidence, events, policy replay, queue, review notes, corrected fields, metrics, scoped documents, events, caches, outbox and per-person correction history. Browser exercised independent review and a company switch. | List/filter/detail and analytics resource contracts, error examples and pagination; identity enrolment, revocation and rotation, finer read permissions, database-enforced scope and tamper-resistant audit. Complete accessible three-pane UI, keyboard and mobile checks and requested component/PDF stack. Demo auth is not production identity. |
| Operations and analytics | Status-only notifications and [T116 support summaries](PRIVACY.md) with an offline SDK capture. Real n8n CLI on synthetic attachments and replay; [local desk](AUTOMATION.md) with reminders, digest, drafts and simulated accounting. Historical amount check, workspace-local supplier frequency, deadline queue, draft clarification, per-currency active estimates, counters and read-only policy replay. | Private test mailbox trigger and published schedule recovery subject to approval, configurable SLA policies, verified settlement state, feedback dataset, exception analytics, hosted trace governance and metric aggregation. Never send or execute payments. |
| Evaluation and delivery | Pytest, Hypothesis, two engines, Chromium, Ruff, production frontend build, local 16-document regression and [T114 offline reader gate](EVALUATION.md). Fourteen separate labelled PDFs, frozen outcomes, cold/warm evidence and a blocked negative control. | T116 passed at offline boundaries only. Hosted tracing, infrastructure logs and retention remain unverified. Verify hosted CI and Compose, clean install, profiles and demo. No live comparison, spend, calls avoided or representative scan population measured. Separate future projections from observations. |

### Attachment acceptance (T010 / T087 / T094)

- `tests/test_batch.py`: build and parse a synthetic MIME message. Exercise the actual Code node under Node.js and submit the template's multipart fields through FastAPI. A text file never becomes a job. Two different PDFs named alike produce separate decisions. No n8n server or inbox was involved.
- Interrupt the response after acceptance, deliver attachments in reverse order and compare IDs and remaining balances. Race two submissions, stop between commits and reuse the same identifier with different bytes. `tests/test_workspaces.py::test_email_scope` repeats the same message in two companies.
- `tests/browser.py`: lose the first HTTP response, retry the original batch, check duplicate and invalid-file outcomes, resize the batch panel and inspect the first decision. A receipt is not a financial decision. See [the multipart contract](../README.md#multiple-invoices-and-offline-email-intake).

### Company review contract (T106–T109)

In the optional `--teams` exercise, every API request needs the individual
`X-Workspace-Key`. The server derives the organisation from that key. The overview
returns the current user, role and INR gross ceiling, never a key. Document bytes,
previews, event streams, evidence and trace reads check the same scope as invoice detail.
A foreign processing ID behaves like a missing one (404). Global counters and a
shared notification URL are not exposed in this mode. Each organisation starts
with a separate 2% policy; the T107 fixture changes only North to 5%.

1. GET invoice detail. Examine `can_sign`, `within_limit` and `review_revision`.
2. POST to `/api/v1/reviews/{id}/correct` with a note, revision and corrected
   data or PO. Staff cannot change and approve in a single request. Save and
   recheck without posting. The submitter and every editor are excluded from
   signing. A clarification logs a question, not an edit or a sent email.
3. An independent reviewer reopens the task and submits a fresh note and the
   revision they read to `approve` or `reject`. An approval also checks the
   stored gross amount in INR and all mandatory controls. Non-INR, missing or
   over-limit amounts cannot be manually approved in this synthetic profile.
   The high-value rule still requires a manager. Rejection does not spend.
4. Example named decision body: `{"note":"Matched corrected count to the original PDF","revision":1}`.
   The response is a JSON status string. A missing or stale revision gives 409:
   read the new evidence before resubmitting. 403 means no authority. 422 means
   invalid input; it is not a financial rejection. Inspect `prior_reviews` in
   the private evidence view (/evidence) to see actor, role, ceiling and policy at decision time.

The startup directory is a local simulation, not enterprise SSO. Access is
application-enforced, not database row-level security. Each company shares
read visibility internally. Manager rule changes and auto-approval are not a
second review of every invoice. The audit journal is not protected from a DB admin.

### Review queue policy

These are explicit demonstration defaults, not inferred company contracts.
`operations.py` receives a workspace-filtered register. The current financial
decision, its line postings and R01–R30 evidence are settled by the existing
transaction before the advisory frequency signal. It can add 20 points to the
displayed score (maximum 100), never a failed rule or an authorisation. The
historical **amount** hold remains distinct. The review clock and terms are
computed on reads; no background timer rewrites a decision, review, PO or outbox.

| Signal | Evidence and boundaries | What it does not prove |
| --- | --- | --- |
| T098 | At locked evaluation, anchor on the current receipt time t. The current invoice counts as one. Prior distinct approvals received in [t−7 days, t) join it. Use [t−63 days, t−7 days) for history. Require at least 8 baseline invoices. Alert at 3 or more current-week invoices and strictly over twice the eight-week average. Most recent earlier receipt wins per normalised number. | Exact workspace and resolved vendor ID only. No filename or supplier-name grouping. Do not count pending siblings, rejections, other companies, self or duplicate attempts. Sparse or seasonal histories can mislead. No inference of misconduct. |
| T110 | Earliest of received + 48 hours, start of day after the reliable net due date, or start of day after an active discount cutoff. IST throughout. At cutoff, overdue; within 24 hours inclusive, soon; otherwise scheduled. When a discount expires it drops out, leaving the net or original target. Ties: risk descending, original receipt ascending, job ID ascending. | No holiday calendar, negotiated SLA or automatic reminders. Receipt never resets on corrections. No date-based override of a mandatory check. |
| T111 / T112 | Parse only a complete printed Net term (1–365 calendar days) with optional percentage and days (positive, less than 100%, at most 2 fractional places; days 1 through net). Count from issue day zero through the end of the last qualifying date. Require matching local PDF readings of date and terms. Estimates also need original gross and currency, positive amounts, and source, vendor, duplicate, currency and tax checks. | No inferred, unsupported or edited terms. Only unresolved reviews count, not closed, rejected, failed, not-yet-open or expired windows. Not a settlement ledger. A correction cannot invent savings; an amount dispute still needs resolution. |
| Rounding | Decimal on printed tax-inclusive gross, half-up to currency scale per job before aggregation. INR, USD, GBP and EUR: 2; JPY: 0; KWD: 3. Other currencies or excess precision require verification. | This is not a multi-currency posting implementation. No FX assumptions, realised benefit or PO deduction. |

`GET /api/v1/overview` returns the existing job list plus `operations`:
`as_of`, `timezone`, `order` (review IDs), `overdue`, `soon`, and
`active_by_currency` (decimal strings). Each job and `GET /api/v1/invoices/{id}`
expose `frequency`, `review_clock` and `terms`. On an active review, `basis` is
gross and `potential` is an estimate. Other states omit `potential`. Stored legacy
term snippets do not contribute. Invoice inspection polls open reviews every 30 seconds,
the queue every three. Reopen after a time boundary if polling was interrupted.
No new schema or external credentials are needed.

## API examples

Use only synthetic invoices on loopback. These examples assume keys are unset.
If shared keys are configured, use the workspace header on API calls and the manager
header for privileged operations. Do not put credentials in a URL. Interactive schemas
are at /docs. The original PDF and decision evidence contain private business data even
when the reviewer note is omitted.

```bash
api=http://127.0.0.1:8000/api/v1
curl -fsS -H 'Idempotency-Key: synthetic:1' -F "file=@samples/01-closing-delivery.pdf" "$api/invoices"
# 202 {"id":"..."}; use the returned ID, not the filename.
id=REPLACE_WITH_ID
curl -fsS "$api/invoices/$id"
curl -fsS "$api/invoices/$id/trace"  # support summary
curl -fsS "$api/invoices/$id/evidence"  # private finance record
curl -fsS "$api/invoices/$id/document" -o /tmp/proofline-source.pdf
curl -N -H 'Last-Event-ID: 1' "$api/invoices/$id/events"
```

Use a fresh demo for this sequence: processing 01 again after approval is a
duplicate, not a new test of the happy path. No idempotency key means a new
submission. A conflicting payload under an existing key returns 409.
The support trace omits identifiers and explanations. The evidence endpoint reads stored checks; it does not authorise or recompute. Older records
may lack rule IDs. The original-document response returns the uploaded bytes,
not a sanitised PDF. Only open trusted synthetic samples.

For a job marked FAILED and eligible for retry only:

```bash
curl -i -X POST "$api/invoices/$id/reprocess"
```

Expect 202 with the same ID and QUEUED. Expect 409 for an invoice already
approved, in review, rejected, still processing or needing a replacement file.
An unknown ID returns 404. A configured missing workspace key yields 401;
an invalid shared manager key on retry yields 403 in demo mode. An amount discrepancy is a review,
not a retry. A review requires a note, e.g. on a held synthetic document:

```bash
curl -i -H 'Content-Type: application/json' -d '{"note":"Requested an itemised replacement"}' "$api/reviews/$id/clarify"
```

This records a request, not a supplier email. Rejection and prior approval are
not reopened through the technical retry button.

## Further acceptance work

Follow [the revised priorities](../AGENTS.md) rather than the original five-day sequence.

1. **Ledger and identities.** Two-worker races on populated ledgers now pass on both stores. Keep the existing writer lock. Before changing authority, require independent register provenance, equivalent holds and rollback. Preserve T106–T109 isolation and replace demo credentials with managed identities before production.
2. **Documents and decisions.** Extend routing evaluation and OCR evidence, complete remaining financial
   controls and product/date filters. Preserve checkpointed graph resumption and
   policy citations. Exercise disagreements, degraded scans and cross-PO cases.
3. **Operator workflow.** Complete role-aware APIs, accessibility, reminder evidence,
   exception handling and oversight of automation receipts. Keep local recovery tests.
4. **Evaluation.** Exercise both synthetic profiles, redacted traces,
   monitoring calibration, correction feedback and model regression beyond the offline T114 gate.
   Compare baseline, advisory hybrid and cascade on the same held-out labels.
   Keep credentials and billing behind separate approval. No live integrations here.
5. **Release rehearsal.** Complete dual-store and browser regressions, Docker
   verification, CI checks, clean Mac walkthrough, demo recording and interview
   notes. Keep the offline fallback. Do not mark missing infrastructure complete
   solely because the demonstration works.
