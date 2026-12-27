# Proofline
**Every decision backed by evidence.** A local accounts payable demonstration for Zamp PS-1. Start with the sample button on Overview. No external API credentials are needed for the included cases. The demo never makes a payment.

![Overview from the running app](docs/overview.png)

## Run on a Mac

Unzip Proofline.zip. Open Terminal in the extracted proofline directory. Use Python 3.12 with venv and Tesseract with English data. If using Homebrew, install prerequisites with `brew install python@3.12 tesseract`. From the extracted folder run

```bash
python3.12 -m venv .venv
bash run.sh
```

The first run downloads Python dependencies. The archive includes the built React UI. Open http://127.0.0.1:8000 and use http://127.0.0.1:8000/docs for API documentation. The default database is proofline.db in the current directory. Ctrl+C stops the application. Use a different DATABASE_URL to start with an independent ledger, e.g. `DATABASE_URL=sqlite:///second-demo.db bash run.sh`. The app seeds procurement data automatically. Stop the previous server first. Use synthetic files on localhost only.

## Alternative Docker path

With Docker Desktop running, execute `docker compose up --build` from this directory. This builds the UI and starts PostgreSQL, FastAPI and an external worker. Open the same local URL. Run `docker compose down` to stop and retain data. For a new Docker ledger use a different Compose project name after stopping the old instance. The Compose definition was prepared but Docker was unavailable in the build environment.

For the source tree without web/dist or after editing web/src use Node 24 and `cd web && npm ci && npm run build && cd ..` before starting the server. Production assets are served by FastAPI. The Vite dev server alone does not run the API.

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

## What is implemented

- Python and FastAPI API, SQLAlchemy with PostgreSQL or SQLite, three LangGraph stages (parse, match, final), durable job records and an outbox. Document bytes are deduplicated by SHA-256. Decisions use a fresh procurement snapshot taken under a transaction lock. SQLite uses BEGIN IMMEDIATE. PostgreSQL takes a transaction-scoped advisory lock for the whole workspace so every writer follows the same order. This is a small-volume design.
- Digital text extraction via PyMuPDF, image OCR via Tesseract, template recognition, cache, Pydantic data shape, optional provider adapters. Page-level text is inspectable. Clicking evidence highlights searchable digital text. Raster pages do not have a selectable text layer.
- Exact supplier / order / product constraints, RapidFuzz suggestions, price tolerance, arithmetic, invoice identity, tax reconciliation, exact component bundles and split PO balances. The configured tolerance applies to unit price, never cumulative quantity or order budget. Example tax rates are synthetic.
- Eight React pages, status updates via polling and SSE, review with a required reason, versioned tolerance, business history, candidate list and evidence. Simulation recomputes basic rules against original snapshots for unreviewed runs. It excludes reviewer actions and historical anomaly overrides.
- Real APIs for uploading, import, review, preview, events, rules, simulations and metrics. A file upload accepts Idempotency-Key. Reusing the same key with different bytes returns 409. Rechecking runs all rules again. The UI has no control to bypass insufficient balance.
- Test register in samples/procurement.xlsx and its CSV equivalent. Import replaces the register before the first approval only. Use exact column order and the example statuses. Prices and prior values are net. Enter ungrouped decimal amounts and ISO dates.

## Integrations and limits

Environment variables are optional. Compose reads .env. For run.sh export variables through your shell. Never commit keys or enable third-party providers on confidential documents. The local default is unauthenticated. WORKSPACE_KEY and MANAGER_KEY add shared-key checks on API and privileged operations. They do not provide individual accounts, role management, customer isolation or production access control. Use only on a trusted machine.

- OPENAI_API_KEY enables paid external calls for incomplete local extraction. The Nano adapter sends extracted text. Mini can receive up to four scanned page images. All generated fields require human verification. Arbitrary layouts and missing identifiers may require editing the JSON before rechecking. No provider call is necessary for the 16-document offline run.
- TYPESAFE_API_KEY enables an advisory Jev call for implicit orders. Inspect recorded answers under decision evidence. The application uses deterministic matches for approval. EMBEDDINGS=1 optionally enables candidate reranking after separately installing sentence-transformers and downloading the model. PostgreSQL requires vector extension privileges. This optional path is unverified. No vendor cost or accuracy advantage is claimed.
- NOTIFY_URL causes the worker to POST pending outcome events, including old events. Use only a local test endpoint. Receivers must deduplicate event_id. The inactive automation/invoice.json is an unverified n8n import template. Start the optional service with `docker compose --profile automation up --build` and configure a synthetic mailbox, stable message identifiers and any required header credentials before testing. No mailbox was accessed.
- /metrics exposes process metrics. When running the external worker the API process does not aggregate worker counters. The AI page shows recorded requests and approximate example pricing, not a provider bill. No live benchmark or data redaction guarantee is provided.
- Use only synthetic files. This is a working prototype, not an audited production AP service. See docs/PROGRESS.md for outstanding scope and verification limits.

## Verify

Activate the virtual environment, then run

```bash
python -m pip install -r requirements-dev.txt
python -m pytest -q
ruff check *.py tests
python benchmark.py
```

benchmark.py uses a fresh temporary ledger and disables external calls. It measures offline scenarios only. docs/local-run.json records the observed run. To exercise PostgreSQL supply TEST_DATABASE_URL with a dedicated disposable database ending in _test. The test suite truncates that database's Proofline tables between tests. Never target a working ledger. Run the browser test with a fresh ledger on port 8301, using `python -m playwright install chromium` then `python tests/browser.py` in another terminal. CHROMIUM can point to an existing compatible binary.

The test-plan CSV contains 116 planned scenarios, with selected test references. Blank references do not imply execution. See docs/PROGRESS.md for the measured test scope. Run python generate.py to reproduce the sample PDFs and procurement workbooks.
