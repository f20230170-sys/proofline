# Recovery and local accounts payable operations

[Named local stacks](DEPLOYMENT.md) use /ready for all configured worker heartbeats. Use /health for database liveness only. The optional automation profile remains off. Do not supply a shared webhook to a named workspace.

**Boundary:** the graph coordinates work. It cannot supply a reviewer identity, waive a failed control, edit a PO balance directly or make a payment. The scheduler can ask for an operational snapshot, not a financial decision. All examples use the synthetic register.

## Demo (no mail server, hosted model, mailbox or n8n required)

Stop the old API and workers together before upgrading. Back up any local demo you want to keep. Install the pinned workflow dependencies from requirements.txt using the existing Python 3.12 environment. Start the usual demo; startup runs migration 007. Use a fresh demo database for predictable quantities. Leave NOTIFY_URL and hosted keys unset.

1. Process samples 01 and 07. Open the latter in the review queue. The first uses the remaining six units once. The second is held, not rejected for a technical fault.
2. GET /api/v1/invoices/{id}/workflow. The next-stage sequence for 07 is match → post → wait. Stop and restart with **the same database**, not a new demo/reset. Clarify with a note. A new wait revision appears. Reject the unsupported invoice with justification. The final cursor is done. A repeated terminal action returns 409. Reviewers still need independent signing authority and the current revision in company mode.
3. In another terminal, use the local synthetic demo (default API port 8000). In keyed mode supply the configured workspace header; sensitive reads and redrive also require manager authority. Never paste a key into committed workflow JSON.

```sh
api=http://127.0.0.1:8000/api/v1
curl -fsS "$api/automation/health"
curl -fsS -X POST "$api/automation/tick"
curl -fsS -X POST "$api/automation/tick"
curl -fsS "$api/automation/receipts?category=accounting"
```

The second tick must not re-create a receipt for the same fact. A deadline crossing, a new decision or draining another batch can create new effects. Receipts are historical: always reopen the current task before acting on a reminder. GET /automation/receipts accepts category and limit 1–200 (default 50), newest first. It is a manager-only history, **not** a list of messages safe to send.

## Crash contract

- One SQL head per workspace + job; the thread binding includes workspace, job and file digest. workflow.py compiles the pinned LangGraph with a fresh scratch saver per step, rehydrates its native checkpoint, metadata, channel versions and pending interrupt writes, and resumes rather than re-running completed nodes. The database is the only durable saver. Version 1 stores a JSON control cursor, not PDF bytes, extracted fields, free text or a serialized function. No arbitrary object deserialization. Event history exposes only sequence, next stage, review revision, lease attempt and time. Do not change checkpoint library versions without migration/replay tests on a held job.
- Parse and match execute outside the writer lock. Extraction/cache or PO advice and the corresponding graph step commit together after ownership is rechecked. A worker may repeat an *uncommitted* provider attempt; this is not exactly-once model billing. A recovered post uses current SQL controls; optional in-flight policy vectors can fall back to lexical citations. No financial authority is cached in the cursor.
- Posting and review run inside the existing writer transaction. Job, checks, approval, line allocations, audit, outbox and cursor either commit or roll back together. A held decision uses a native interrupt. Authorised review resumes via a validated command; corrections and clarification can interrupt again. Approval still rechecks current capacity, duplicate history and rules. A pre-007 held job with no workflow sequence can start directly at the review gate. A missing, foreign, stale or unsupported marked cursor stops processing; do not delete the marker to force replay. Restore a consistent backup or investigate. Pre-upgrade terminal jobs are never reposted to backfill graph history.
- Three attempts maximum per retryable connection failure on read stages. Not a retry of a financial hold, uncertain commit or invalid PDF. An abandoned 15-minute lease can be recovered twice. The third loss parks the job as FAILED for explicit manager retry on the same ID. The old owner cannot commit. A technical failure is not a rejection.
- GET /automation/health reports scoped counts and the last worker signal (not_seen, alive or stale after 90 seconds). A worker pulses every 15 seconds between jobs; a long blocking OCR or provider call can look stale. This is a warning, not permission to bypass the lease or resubmit.
- Optional single-workspace HTTP delivery remains disabled by default. Use only an authorised loopback simulator. A conditional 60-second claim prevents concurrent owners from racing the same event; a lost ack still means **at least once**. Deduplicate the Idempotency-Key/event_id. Six attempts, first retry eligible on the next poll, then increasing backoff. Exhausted rows remain pending. After checking the receiver, a manager may POST /automation/redrive to release expired exhausted events without replacing IDs. Shared transport is prohibited in company mode. No network is needed for the local desk.

## What a tick does

Time comes from the backend, not the caller. The transaction uses a workspace-scoped inbox with unique (workspace, category, event key) receipts. A repeated or concurrent trigger cannot create a second copy. The simulator has no email addresses, send method, ERP credentials or payment path.

| Category | Trigger and result |
| --- | --- |
| notification | Up to 100 unseen outbox event IDs per call. Closed status enum only in the unsent message. A local receipt never marks the optional transport sent. |
| failure | A processing failure goes to an unsent operator draft once per failed attempt observed. |
| clarification | One unsent supplier draft per clarification revision while still held. Review notes never become outbound text. |
| reminder | Reuses the queue's deadline, including due and discount cutoffs. One warning per deadline, then at most one overdue escalation per IST day while held. No backfilled reminders after resolution. |
| digest | First tick at or after 18:00 IST each day. Immutable snapshot of queue, exceptions and potential discounts by currency, not booked savings. No historical reconstruction if the schedule misses the window. |
| accounting | Local **simulation** of an approved invoice with currency, gross and matched PO lines, keyed by job. Reconciliation drift blocks new exports. No debit, settlement, approval action or second allocation. |

The demo scans workspace history and reconciles under the writer fence for consistency. Keep it off high-frequency production schedules until scaled and load-tested. The n8n HTTP response contains counts and flags, not attachment data or reviewer notes. Receipt details stay in the scoped database. Unsent drafts and accounting entries are independent of the optional notification HTTP queue.

## n8n: reproducible offline execution

Both exports under automation/ are **inactive**. No credentials in either file. Do not connect a real mailbox, publish a scheduled workflow or connect a sending node. The Compose API service hostname is api:8000. With a separately installed n8n CLI on PATH and the development environment activated, run from the repository root:

```sh
PYTHONPATH=. python tests/local_n8n.py
```

Tested with n8n CLI 2.50.20. The harness creates a fresh home, temporary credentials, temporary SQLite database and loopback-only API. The manual trigger supplies the resolved MIME structure from a synthetic multipart message in place of IMAP, and manual invocation replaces the scheduler clock. It runs the exported attachment mapper, multipart HTTP nodes, receipt checks and desk automation in the actual n8n CLI. It verifies two accepted PDFs with identical names plus one invalid attachment, then two reused receipts on replay. The second schedule execution must not duplicate either notification or the simulated posting. No browser login, IMAP connection or external account. The CLI is intentionally not a default test dependency.

- **Intake:** use a stable Message-ID plus original attachment slots. The trigger is configured not to mark mail as read. Retain the source message. Counts distinguish invalid or conflicting parts from accepted or reused parts. On transport failure, bounded retries lead to an operator error; replay the original with identical slots after checking storage. Resolve invalid/conflicting parts with the supplier rather than changing the bytes under an existing key. Missing Message-ID requires intervention. Keeping mail unread is not a durable acknowledgment or an automatic mailbox replay guarantee. Do not rely on filenames or AP status as a receipt.
- **Schedule:** automation/operations.json uses a 15-minute interval, requests a local tick and checks worker, delivery and reconciliation warnings. Backend transactions own all eligibility logic. Scheduled operations need only the appropriate workspace header credential, never a manager key. Bind a separate Header Auth credential (X-Workspace-Key) to each HTTP node in an isolated test installation. For email, also bind a disposable synthetic IMAP source only in a separately approved exercise. No secrets in exports. Execution saves are disabled; keep logs and binary storage private.
- Real mailbox authentication, hosted schedules, transport outages inside n8n, external delivery and production failover have **not** been verified. Helpers never issue financial instructions. Simulation is not an accounting interface certification.

## Regression evidence

Run pytest on tests/test_workflow.py, tests/test_workspaces.py, tests/test_recovery.py, tests/test_batch.py and tests/test_outage.py as described in README. They cover crash boundaries, interrupted human review, old held jobs, stale attempts, synthetic transport receipts, time boundaries, concurrent replay, inconsistent posting evidence, two companies and a disposable PostgreSQL shutdown. Run both full suites as well. A traceback or warning is not permission to bypass a blocked job. Never use an existing ledger as a pytest target.
