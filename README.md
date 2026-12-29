# Proofline

[100-document workflow lab, manager KPIs and ROI calculator](docs/WORKFLOW_LAB.md)

[Operator guide, screenshots and synthetic workflow recording](docs/OPERATOR.md)

[Local architecture comparison, measured outcomes and reproduction steps](docs/MARLIN.md)

**Every decision backed by evidence.** A local accounts payable demonstration for Zamp PS-1. Start with the sample button on Overview. No external API credentials are needed for the included cases. The demo never makes a payment.

![Overview from the running app](docs/screens/overview.webp)

**Local PO matching and policy search:** [Enable verified BGE + GLiNER, configure pgvector and inspect citations](docs/RETRIEVAL.md). No keys needed. Without checkpoints, matching and policy search still run locally with lexical evidence.

## Run on a Mac

Open the existing checkout in VS Code → **Terminal → New Terminal**. Stay in the
folder containing `AGENTS.md`, `app.py`, `web/` and `run.sh`. No ZIP, external AI
credentials or database service is needed. Use Python 3.12 and Node 24 (CI versions).
Tesseract with English data reads the scanned sample. With Homebrew, if needed:

```bash
brew install python@3.12 tesseract node@24
export PATH="$(brew --prefix node@24)/bin:$PATH"
```

**Verify the local setup before starting the demo:**

```bash
bash run.sh --check
```

Use the existing checkout. The launcher prefers Homebrew Node 24 on macOS,
including a fresh VS Code terminal with a broken older Node. It changes PATH for
this command only. No activation, Docker, API keys or production database needed.
It installs the development dependencies in .venv, checks English OCR, builds
the UI and exercises the API, worker, clean scan and review/ledger controls.
Package installation may use the package registries. No model pull or hosted
inference. Expect **9 passed**. If 09 is held, keep the hold and see the
[scan diagnostics](docs/LOCAL_READING.md#mac-scan-check). Do not reset a ledger.

Optional checks, run **one at a time** after the core check:

- `bash run.sh --check-models`: opt in to real synthetic PP-OCR in .venv-ocr,
  then the already-installed Ollama [text and image reader](docs/LOCAL_READING.md)
  on loopback. Start the trusted local Ollama service first. Also tests installed
  [GLiNER](docs/SYSTEM_ONE.md) and [BGE](docs/RETRIEVAL.md) checkpoints in the
  documented locations, or the directories explicitly exported there. Read
  “Not checked” as missing verification, not a pass. No model installation.
- `bash run.sh --check-postgres`: optional full regression with locally installed
  PostgreSQL tools and matching pgvector. Put their pg_config on PATH first.
  The helper starts a temporary cluster on a random loopback port, checks its
  data directory, creates a test database and extension there and checks all
  planned scenarios. Never pass an existing database URL. No running service
  required. The demo uses SQLite even if this optional check is unavailable.

**First run or clean demo** (starts a new, synthetic local SQLite ledger):

```bash
bash run.sh --demo
```

The first launch installs Python dependencies into `.venv` and builds the React app
with npm if the build is missing or the UI entry point or styles are newer. Git does not include built assets.
The demo disables external providers, automatic model downloads, tracing and notifications
in the app process. It ignores inherited database and external-worker settings.
It retains workspace/manager key checks if configured. Never use private documents.
Each demo directory under `.demo/` is ignored by Git. To continue an existing ledger,
use `bash run.sh` without the flag and set `DATABASE_URL` to the printed SQLite path
(`sqlite:///...`); without a URL this instead opens the default `proofline.db`.
Stop the previous server first with Ctrl+C. Running without the flag respects
any integration settings already exported in the terminal.

In a second terminal:

```bash
curl -fsS http://127.0.0.1:8000/health
```

Expect `{"database":"sqlite","status":"ok"}`. Open [Overview](http://127.0.0.1:8000)
or [API docs](http://127.0.0.1:8000/docs). Processing 01 consumes the last six
units of PO-101. Try 06 for a duplicate rejection, then 11 for a distinct invoice
held for insufficient balance. The purchase register is in `samples/procurement.xlsx`
and `samples/procurement.csv`; the 16 PDFs live alongside it. The app seeds
the register itself. Do not regenerate or import it to start the demo.

### Mac setup troubleshooting

If the app already works, keep your working environment. Check it before recreating anything:

```bash
export PATH="$(brew --prefix node@24)/bin:$PATH"
node -v && npm -v && .venv/bin/python -m pip --version
```

A loader error from a different Node binary means the terminal hasn't selected
Node 24. A missing activation script or a failing pip check means the environment
is incomplete. Only in that case, stop the server, open a new terminal at the
repository root and move the existing environment aside rather than deleting it.
With uv and a managed Python 3.12 already installed:

```bash
if [ -d .venv ]; then mv .venv "../proofline-venv-backup-$(date +%s)"; fi
uv venv --python 3.12 --managed-python --seed .venv &&
  .venv/bin/python -m pip --version
```

After switching branches, run `bash run.sh --check` to rebuild and verify the UI. Then run `bash run.sh --demo`.
No database reset is required. Keep the newly printed path for this session.

## Multiple invoices and offline email intake

In **Process invoice**, choose or drop multiple files at once. For a fresh demo,
copy `samples/12-partial.pdf` to a second name **outside** the samples folder,
then upload both copies and a short text file renamed `bad.pdf`. Expect one approval,
one duplicate rejection and one file not accepted. You can inspect both jobs.
**Retry same batch** resends the original selection and key if the response is
lost. This retry is available in the current tab until dismissed, replaced or
reloaded. A *new* selection starts a new submission, not a transport retry.
An accepted upload is not an approval: parsing and deterministic checks still run.

**Offline message demo** (development environment, Node 24 on PATH): run
`python -m pytest -q tests/test_batch.py tests/test_workspaces.py::test_email_scope`.
It builds a synthetic MIME message, checks the n8n attachment mapping with Node
and exercises the real FastAPI handlers locally. No mailbox credentials, model
keys, email delivery or live automation server are needed.

**Phase 5 offline automation:** [recovery, local AP drafts, reminders and replay](docs/AUTOMATION.md).
For an opt-in test with an installed n8n CLI, run `PYTHONPATH=. python tests/local_n8n.py`.
Both exported workflows remain inactive. No mailbox or real delivery is required.

### Multipart API

Under `/api/v1`, use the existing `X-Workspace-Key` when configured. Repeat the
`files` field for each document. Up to 10 files per request, 36 MB including
multipart overhead, 12 MB per file. The worker retains its 16-page check.

| POST | Required delivery identity | Safe replay |
| --- | --- | --- |
| `/invoices/batch` | `Idempotency-Key` header | Same group and original file order. Each slot is independent. |
| `/intake/email` | One `message_id` and repeated `attachment_ids` form fields paired with files in order | Preserve message ID and original part IDs; a subset or different order is fine if pairs stay together. |

Use stable printable identifiers (1–512 characters; surrounding whitespace trimmed).
The workspace comes from authentication, never the sender. A missing or ambiguous
identifier returns 422 before enqueue; request count or byte overflow returns 413.
Never use the filename, worker run or clock as the email identity. Keep binary
slots stable across deliveries. The job stores hashed references, not the message
body. This is not anonymisation: filenames, submitted PDFs and invoice evidence
are still retained.

A 202 response has one entry per file. Check every receipt, not just the HTTP code:

```json
{"results":[
  {"index":0,"file":"bill.pdf","receipt":"ACCEPTED","id":"<job-id>"},
  {"index":1,"file":"memo.txt","receipt":"INVALID","error":"Expected PDF up to 12 MB"}
]}
```

An exact repeat returns `REUSED` and the original ID. Different PDF bytes at
an occupied slot return `CONFLICT`; neither invalid nor conflicting items receive
a new job. For accepted IDs read `GET /api/v1/invoices/{id}` for the decision.
If an outage interrupts the request, retry unchanged: successful siblings commit
independently. Never repurpose a batch ID for a different selection.

## Two purchase orders on one invoice (optional, offline)

Use a **fresh demo** without processing sample 01: it consumes the last units on one of the orders.
In a second terminal at the repository root:

~~~bash
.venv/bin/python -c 'from generate import procurement_demo; print(procurement_demo())'
open .demo/procurement
~~~

1. In **Procurement**, import **register.csv** before the first approval. It adds a synthetic tax identifier. Standard CSV and XLSX files still work.
2. Upload **conflict.pdf** through **Process invoice**. The short name and vendor code suggest one supplier but the tax ID disagrees. Compare R06 with the original. Expect **Review**, no change to either balance. Editing the ID cannot clear the source conflict.
3. Upload **split.pdf**. The supplier identifiers agree and each item references a different purchase order. Expect **Approved** with two posted allocations of ₹50,000 net each (₹1,00,000 net, ₹18,000 tax, ₹1,18,000 gross). PO-101 goes from 6 units to 5 and PO-102 from 10 to 9. Upload it again: no second debit.

The generator replaces only these three files in the ignored demo directory. It does not import them, contact a service or change the 16 benchmark inputs. Approval never sends a payment.

### Supported register and invoice fields

- Optionally append a final CSV/XLSX column **tax_id**. Use text (6–32 characters including any internal hyphens; ASCII letters/digits only otherwise); preserve leading zeroes. Case is ignored, hyphens are not. Use one value consistently on all rows for a supplier. Blank means unknown. The same ID cannot belong to two suppliers within one company. This is a comparison to synthetic master data, not government verification.
- The local reader recognises Vendor tax ID, Supplier tax ID and GSTIN labels. A printed ID that is missing from the register or conflicts with it prevents approval. A unique abbreviation still needs the original vendor code or verified tax ID. Neither an item match nor a model score substitutes for it.
- Keep the five-column item format for single orders. For several orders, prepend **PO** to the item headings and put one reference at the start of each row. A header may be empty or list the same distinct orders separated by commas. Every PO must be open and match the organisation, approved supplier and currency. No guessing how to divide a line or using another order's surplus. Request a consistent replacement for conflicting references.

### Check a purchase order balance

In **Procurement**, select **Check balances** (manager in named workspaces).
Open **Balance breakdown**. Each row compares the recorded units and net with the
order minus prior use and actual postings, not tax-inclusive invoice totals.
In a fresh demo, sample 01 takes PO-101 from six units and INR 300,000 net
to zero. The duplicate and the excess claim must not use the order again.
Old lines without original quantities or spend show **Opening evidence needed**.

**What happens on approval?** The screen is read-only. At decision time the
worker checks the affected lines again, inside the posting transaction.
If one requested SKU is out by INR 1, the entire invoice goes to Review without
using either order. Unrelated invoices can still pass. Open **Decision evidence**
and look for **R30** to compare expected and recorded quantities and net amounts.
A reviewer cannot override the hold. On complete legacy orders, a manager can
verify original CSV/XLSX evidence without changing a balance or approving a job.

If an older posting changes while the worker records a new invoice, Proofline
rolls back the entire attempt. The invoice can be retried after investigation.
[How the worker verifies a split across orders](docs/RECONCILIATION.md#transaction-scoped-posting-evidence).

Before upgrading an existing synthetic demo, back it up and stop old servers
and workers. Startup captures openings and adds posting receipts once, without
debiting approvals again. Use a fresh demo if history is unnecessary.
[Example, API contract, upgrade behaviour and discrepancy drill](docs/RECONCILIATION.md).

## Alternative Docker path

With Docker Desktop running, execute `docker compose up --build` from this directory. This builds the UI and starts PostgreSQL, FastAPI and an external worker. Open the same local URL. Run `docker compose down` to stop and retain data. For a new Docker ledger use a different Compose project name after stopping the old instance. The Compose definition was prepared but Docker was unavailable in the build environment.

After editing web/src use Node 24 and `cd web && npm ci && npm run build && cd ..` before starting the server. Production assets are served by FastAPI. The Vite dev server alone does not run the API.

## Two-company review exercise (optional, local only)

Keep the existing `--demo` mode for the original single-user walkthrough.
To rehearse independent decisions, stop that server first, then from the checkout:

```bash
export PATH="$(brew --prefix node@24)/bin:$PATH"  # Mac Homebrew only
bash run.sh --teams
```

This creates a **new** ledger with two copies of the synthetic register. It does
not change a previous demo. Open the printed `.demo/session.…/people.json` **locally**.
Use the matching person's key in the sign-in form. Switch user signs out of this tab.
The file is created with owner-only permissions and excluded from Git and Docker.
Do not share it or put keys in a command line, screenshot, issue or chat.

1. In **north**, sign in as **maya** (maker) and process sample 07. It needs review.
   Select **Switch user**. Sign in as **ravi** (reviewer) and open the task from
   Review queue. His ₹5,000 limit applies to the tax-inclusive amount. He cannot
   approve the discrepancy, but may reject it with a reason. The PO remains untouched.
2. Return as **maya** and run sample 08 once. The clean linked revision qualifies
   under automated rules. Five units and ₹5,000 net remain on PO-707. Run it
   again as a new request: rejected, same remaining balance.
3. Sign in as **maya** in **south**. There are no jobs; PO-707 has all ten units.
   Run 07 here to create a pending invoice. Save a correction separately; an
   independent person must decide it. **asha** is the manager, with a ₹1,000,000 gross ceiling.
   Only managers can import registers, change tolerance or retry a failed job.
   A clean automatic match and a human decision are different paths.

This is a local control demonstration, not production authentication. All demo
keys live together in a temporary local directory and the web tab uses session
storage. Anyone with that file can play every role. The server derives scope,
role and limit from the individual key, never from an upload, header override
or correction. Double-check the displayed organisation after switching.

**Ledger upgrade:** prefer a fresh demo. Back up any existing ledger and stop all
old servers and workers before a normal startup. Alembic upgrades a complete
pre-workspace database into `local` in place. It rebuilds allocation records from
stored approvals, not a second debit. Alembic 004 copies the **remaining**
quantity and net to SQL order lines. **Procurement → Check balances** compares
them with the register and invoice history. A mismatch holds the affected
invoice. Alembic 005 adds an order lookup index. At posting time Proofline also
compares the register with SQL. For example, if only SQL finds a second matching
order for an invoice without a PO number, Proofline asks for review rather than
choosing one. [Comparison evidence and rollback](docs/RECONCILIATION.md#order-selection-005).
Restart does not repair a discrepancy. See the
[upgrade and recovery notes](docs/RECONCILIATION.md#parallel-order-lines-004).
The workspace migration cannot merge tenants on downgrade.
Restore the backup for rollback. Never attach the demo to production.

## Five-minute demo

Use a fresh ledger. All named samples appear under Process invoice. Clicking the filename opens the source. Run submits the PDF through the same processing engine as upload. No invoice decisions are hardcoded by filename.

| Time | Action | What to point out |
| --- | --- | --- |
| 0:00–0:45 | Overview → Process sample (01) | Six laptops consume the remaining six units on PO-101. Show the PDF, evidence, timeline and gross versus net amounts. |
| 0:45–1:25 | Run 02, then 03 | Missing PO plus an unspecified model goes to review. The explicit 5430 product identifies PO-102. The candidate score is advisory. |
| 1:25–2:05 | Run 05 before 04 | Both show 73,160 gross. The opaque bundle lacks proof. The three explicit component identifiers and tax calculation support 62,000 net. |
| 2:05–2:55 | Run 12, 13 and 14 in order | Two 40,000 allocations leave 20,000. The third request for 30,000 stays in review. Show Procurement. The concurrent version uses the automated race test. |
| 2:55–4:05 | Run 06, then 07. Reject 07 with a reason before running 08. | A changed layout is a duplicate of invoice 01. The price exception on 07 requires investigation. A new linked correction can proceed once the first version is rejected. |
| 4:05–4:50 | Run 09, then show AI performance and policy replay | Image-only OCR, actual recorded routes and a read-only simulation. Use another fresh 07 without rejection to show a change at 5%. |
| 4:50–5:00 | Close | Summarise the controls and mention that live model performance remains unmeasured. |

If 08 is submitted while 07 is pending, it stays in review. Reject 07 and recheck 08 with evidence. The demo is stateful. Replaying approved invoices will trigger duplicate protection.

### Which review should I open first?

Open **Review queue**. The first row has the earliest review deadline. Inspect it
to see the reason, original evidence, deadline and any supplier alert. A deadline
tells the reviewer when to investigate, never whether the invoice should pass.

- **Clock.** The demo sets a 48-hour target from receipt, including weekends.
  Net due dates and active discounts can shorten that target. The last calendar
  day counts through midnight in India (IST, UTC+05:30); the first instant of
  the next day is outside the window. Without reliable terms the original
  target remains. Ties use higher risk, then older receipt, then job ID.
- **Supplier volume.** Compare the supplier's recent seven days with the previous
  eight weeks in this company. For example, eight historical invoices imply one
  a week. Two recent approvals and a third new invoice trigger an alert. The
  reviewer sees the counts and threshold. Cold starts don't trigger an alert.
- **Discounts.** Supported examples: `Net 30`, `2/10 Net 30` and
  `1.5%/10, Net 30`. The day printed on the invoice is day zero. The estimate
  uses the printed gross total, including tax, with a half-up round on each
  invoice. Eligible amounts are grouped by currency, never converted or combined.
  The total covers **open reviews**, before search, and refreshes on the next poll.
  A price dispute may still have a potential discount. A displayed amount is
  not a confirmed saving, a payment instruction or a reason to release a hold.

Use case 07 on a fresh demo to see a price hold alongside terms. Its fixed date
can legitimately show an expired window. To reproduce the last eligible second
and the first expired second independent of the demo date, run
`python -m pytest -q tests/test_operations.py tests/test_workspaces.py::test_frequency_scope tests/test_workspaces.py::test_queue_tenant_totals`.
The demo rules, supported formats and read-only API fields are in the
[operations audit](docs/AUDIT.md#review-queue-policy).

## Why did this invoice stop?

Open **Validation results** on an invoice. Failures come first, followed by
skipped checks and passes. Expand a rule to compare the evidence with the policy.
On a fresh demo, 01 has 29 passes and one skip: there is not enough history for
the unusual-amount check. R30 still proves that the allocation was recorded.
Run 07 to see why a price discrepancy prevents posting instead.

[Rule guide and API contract](docs/VALIDATION.md) · [Posting evidence](docs/RECONCILIATION.md)

## What is implemented

- Python and FastAPI API, SQLAlchemy with PostgreSQL or SQLite, LangGraph parsing, matching, posting and interrupted review with SQL checkpoints, durable job records and an outbox. Document bytes are deduplicated by SHA-256. Decisions use a fresh procurement snapshot taken under a transaction lock. SQLite uses BEGIN IMMEDIATE. PostgreSQL takes a transaction-scoped advisory lock for the whole workspace so every writer follows the same order. This is a small-volume design.
- Digital text via PyMuPDF, raster evidence via OpenCV + Tesseract English, versioned extraction cache, Pydantic records and optional model adapters. Click a field under **Source evidence** to highlight the submitted page. Digital boxes cover a text line; OCR boxes cover the words, even on sideways or upside-down scans. The original PDF is never replaced.
- For a scan, Proofline tries up to four right-angle corrections within a shared time budget. It uses invoice labels, not a matching PO total, to choose an orientation. Weak word confidence, soft digits or lost identifiers and totals can cause review. A clean scan can still be misread. These are caution signals, not a calibrated probability.
- The local reader uses labelled fields and explicit five-column headers. It maps recognised reordered columns by name, but sends a changed layout to review instead of trusting old positions. It does not infer a missing date or reconstruct an unreadable amount from PO balances. Arbitrary layouts still need verification.
- An INR invoice can show the same net as `3,00,000.00` or `300,000.00`. The reader verifies grouping and scale before converting to Decimal, keeping the source for inspection. Unsupported or malformed punctuation such as `300,00` requires review. This does not change the import format for procurement registers.
- Exact supplier / order / product constraints, RapidFuzz suggestions, price tolerance, arithmetic, invoice identity, tax reconciliation, exact component bundles and split PO balances. The configured tolerance applies to unit price, never cumulative quantity or order budget. Example tax rates are synthetic.
- Eight React pages, status updates via polling and SSE, review with a required reason, versioned tolerance, business history, candidate list and evidence. Simulation recomputes basic rules against original snapshots for unreviewed runs. It excludes reviewer actions and historical anomaly overrides.
- Real APIs for uploading, import, review, preview, events, rules, simulations and metrics. A file upload accepts Idempotency-Key. Reusing the same key with different bytes returns 409. Rechecking runs all rules again. The UI has no control to bypass insufficient balance.
- Test register in samples/procurement.xlsx and its CSV equivalent. Import replaces the register before the first approval only. Use exact column order and the example statuses. Prices and prior values are net. Enter ungrouped decimal amounts and ISO dates.

### When one field is uncertain (T082 and T083)

In the invoice detail view, expand **Extraction evidence** inside Decision evidence. The count is how many required fields the original document supports at the right label or line, not an AI probability. A register match (R05) checks whether the supplier exists. It cannot repair a blurry ID on the scan (R01). Compare the highlighted ID with the original before deciding.

- With no keys, an incomplete reading stays local and goes to review. A complete local reading still has to pass every applicable financial rule.
- The [Phase 5.5 reader](docs/LOCAL_READING.md) makes zero generative calls for complete printed evidence. Otherwise it can ask **one** configured model once. An unsupported answer, conflict or timeout stays in review; even a matching answer is **not approval**. A date suggestion cannot replace missing evidence.
- For an inferred order, a score cannot settle a tie or replace the exact SKU. Conflicting suggestions require review. Amounts, supplier identity and remaining limits are always rechecked without model authority.

Offline reproduction: `python -m pytest -q tests/test_routing.py` uses synthetic provider responses. Inspect the OCR vendor case and the conflicting supplier case. The tests check for **no allocation**, not just a yellow badge.

### Decision evidence and recovery

- Extra charges, bank-change language, conflicting source totals and non-invoice
  documents can trigger a **source hold**. Reviewers can request clarification or
  reject the submission. Editing extracted data cannot remove these holds. This
  is a conservative text detector, not reconciliation of charges or bank verification.
- A price correction triggers fresh checks. A reviewer cannot spend a stale balance.
  Only an approval with successful line postings changes the PO. A technical failure
  is not a rejection and must not be treated as an invoice correction.
- With a processing ID, read the original PDF, decision trace or recorded events.
  Retry a transient failure using the same ID, not a new upload. See the
  [API examples and limitations](docs/AUDIT.md#api-examples).

### What happens if the database goes offline?

If you lose the result of an upload, retry with the **same request key and identical PDF**. Check the original processing ID rather than creating another invoice. If a worker lost its connection before it could record a failure, the job may remain RUNNING until its 15-minute lease expires. Let the worker reclaim it. Do not change the status or balance in SQL. Reprocessing a job marked FAILED is a different operation.

To reproduce the two restart checks, run `python -m pytest -q -rs tests/test_outage.py` in the development environment as a non-root Linux or macOS user. Install local PostgreSQL server tools first (e.g. add the directory containing `pg_config`, `postgres`, `initdb` and `pg_ctl` to PATH). The test recognises installed pgserver binaries too. It starts and stops **only a newly created temporary cluster**, not a database specified by a URL. No Docker, API key or notification target is required. The process test skips without these prerequisites; a skipped test is not proof of recovery. The matrix checker will reject that report.

The test interrupts an approval spanning two purchase orders. Before commit, neither order can lose capacity. After commit, replay must find one approval, two line allocations and one pending notification with the original event ID. The decision counter updates only after commit; it is not a substitute for checking the durable ledger.

## Support and accounting evidence (T116)

For an invoice in your workspace, use **`GET /api/v1/invoices/{id}/trace`** to
check rule IDs and outcomes without copying the invoice into a support ticket.
**API change:** readers that relied on the old detailed trace should now use
`GET /api/v1/invoices/{id}/evidence` for recorded decisions, revisions and allocations.
The detail view still shows the source and review notes. Those screens, PDFs,
events, API URLs and keys are private. This is not a new permission tier.

Run `python -m pytest -q tests/test_privacy.py` offline. The tests intercept the
trace SDK before network delivery. [What leaves the app, what stays local and
what was not assessed](docs/PRIVACY.md).

## Try local AI with no API key

For a [local invoice reader and scan setup](docs/LOCAL_READING.md), try
`PROOFLINE_READER=nuextract3 bash run.sh --demo` after installing the pinned
Ollama tag. Select `nuextract3-image` instead for a single-page preview, or
`PROOFLINE_OCR=mobile` for optional local PP-OCRv4. Tesseract remains the
default. Use `PYTHONPATH=.:tests .venv/bin/python tests/live_readers.py ollama`
for the synthetic zero-call, text and image probes, not an already complete
sample as a test of whether the model loads. These are **document** readers.
The following local model advises on **order matching**, independently.


[Install GLiNER2.5-Decide in its own Python environment](docs/SYSTEM_ONE.md).
This optional download is about 2 GB plus the runtime. No checkpoint is bundled
or downloaded during invoice processing. Set `PROOFLINE_DECIDE_DIR` and use
`bash run.sh --demo`. Open **02** first, then **03**. Compare the advice in the
reading path with the exact purchase order evidence. An ambiguous invoice stays
on hold even when a model has a favourite. Explicit orders skip the classifier.

## Integrations and limits

Environment variables are optional. Compose reads .env. For run.sh export variables through your shell. Never commit keys or enable third-party providers on confidential documents. The local default is unauthenticated. WORKSPACE_KEY and MANAGER_KEY add shared-key checks on API and privileged operations. Shared keys alone do not distinguish reviewers. Use the optional isolated rehearsal above to test individual decisions. Use only on a trusted machine.

- `PROOFLINE_READER` is off by default. Use the local arms below or, **only with cost and data approval**, choose the separate `nano` or `mini` benchmark arm plus OPENAI_API_KEY. Hosted readers never receive invoice text or pixels wholesale. A key by itself no longer activates a paid reader. No retries or second extraction provider within an attempt.
- TYPESAFE_API_KEY enables optional external Jev advice when GLiNER is not configured, unavailable or below threshold. Explicit abstention does not escalate. Product descriptions use per-request token aliases. Local evidence retains the originals. Inspect recorded answers under decision evidence. The application uses deterministic matches for approval. [Phase 4](docs/RETRIEVAL.md) uses explicitly installed BGE for candidate retrieval and evidence. Enable the vector extension before migration 006 for the PostgreSQL index; otherwise use local cosine. No vendor cost or accuracy advantage is claimed.
- Optional NOTIFY_URL is for an approved local event receiver only. Keep it unset for the demo. Receivers must deduplicate event_id. Use [the local automation guide](docs/AUTOMATION.md) for bounded delivery, recovery and the two inactive n8n templates. No external mail or payments.
- Tracing is off by default. PROOFLINE_SAFE_TRACING=1 and LANGSMITH_API_KEY together enable optional processing summaries. Never enable automatic graph tracing. Demo and teams startup discard these settings. No hosted service was tested.
- /metrics exposes process metrics. When running the external worker the API process does not aggregate worker counters. The AI page shows recorded requests and approximate example pricing, not a provider bill. No live benchmark or data redaction guarantee is provided.
- Use only synthetic files. This is a working prototype, not an audited production AP service. See docs/PROGRESS.md for outstanding scope and verification limits.

## Verify

In another terminal from the checkout, run

```bash
source .venv/bin/activate
unset TEST_DATABASE_URL LANGSMITH_TRACING LANGCHAIN_TRACING_V2
python -m pip install -r requirements-dev.txt
python -m pytest -q
ruff check *.py evaluation tests
python benchmark.py
python -m evaluation
```

benchmark.py uses a fresh temporary ledger and disables external calls. It measures offline scenarios only. docs/local-run.json records the observed run. To exercise PostgreSQL supply TEST_DATABASE_URL with a dedicated disposable database ending in _test. The test suite truncates that database's Proofline tables between tests. Never target a working ledger. Run the browser test with a fresh ledger on port 8301, using `python -m playwright install chromium` then `python tests/browser.py` in another terminal. CHROMIUM can point to an existing compatible binary.

**Would a worse invoice reader pass?** [Run the offline gate](docs/EVALUATION.md) with `python -m evaluation`. On 14 additional synthetic invoices, the local reader got all 14 decisions right but missed one printed date. Try `python -m evaluation --candidate drop-total` to see why zero false approvals is not enough: all six eligible invoices go to review. Exit 1 is expected for that negative control. No provider keys, Node, running server or business ledger needed. These are not live-model results.

The [116-scenario matrix](docs/test-plan.csv) distinguishes complete, partial and planned
evidence. To validate its test references, run the full suite with
`python -m pytest -q --junitxml=/tmp/proofline-sqlite.xml`, then
`python tests/check_plan.py /tmp/proofline-sqlite.xml`. Pass a second XML file from
a disposable PostgreSQL run to require matching evidence there too.
See the [audit](docs/AUDIT.md) and [handoff](docs/PROGRESS.md) before extending the demo.
Run `python generate.py` only if you intend to regenerate the samples and procurement workbooks.
