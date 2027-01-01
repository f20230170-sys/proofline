# Proofline — Every decision backed by evidence

## Phase 2 · invoice processing and UI

Keep FastAPI and worker identity setup in `app.py`. Bind the current engine and callables per invocation, not at module import. `invoice_pipeline.py` manages provider and checkpoint boundaries. `invoice_posting.py` owns posting inside the caller's transaction. Never open an independent transaction for posting, evidence or the outbox. Keep both modules in the model regression manifest.

The workspace and invoice pages compose hooks and components. Keep batch retry keys and file order in `useIntake`, and revision checks in `ReviewDecision`.

## Phase 2 · module boundaries

Keep invoice views read-only: pass scoped rows, actor and clock into `invoice_views.py`. Decode and validate procurement files in `register_input.py`; keep locks, permissions and transaction ownership in the application. Preserve the source list in `evaluation/corpus.py` when moving pinned logic.

## Phase 1 · regression scope

Keep the offline reader and retrieval comparisons separate from pytest. Preserve the saved reports for replay, the model regression gate (T114), and the live invoice and ledger checks. Do not change business decisions to reproduce a recorded benchmark.

## Live metrics

Keep synthetic evaluations off AI performance and Metrics. Time each invoice from its own worker start to the first decision, never from batch receipt or through a later review.

## Register and operator display

Keep additions separate from replacement. The manager-only append endpoint must not reset existing opening balances, purchase order identities, postings or SQL projections. Test exact retries, conflicting lines, role boundaries and rollback. Record observed activity on AI performance, use Metrics for decisions, projections and separate synthetic benchmarks, and never treat an illustrative paid-token rate as an actual bill. Preserve historical provider records and comparison arms even when they do not appear as default workflow steps.

## [Harbor 48](docs/HARBOR.md) · missing PO numbers

Keep this synthetic search challenge separate from Dock 60, operational metrics and the release gate. Preserve misses, model responses, review decisions and latency. Do not tune to the recorded outcomes or promote suggestions into approvals.

## Dock 60 · active synthetic set

The active invoices and register now use [Dock 60](docs/WORKFLOW_LAB.md). Preserve the pinned register, PDFs and intended decisions together. Earlier examples below and previous comparison suites are historical regression evidence, not active demonstration data.

## Phase 7 · evidence boundaries

Keep [Inlet](docs/INLET.md) and Marlin snapshots separate from the mutable 60-document demo and the release gate. Never retune a measured label or remove failed providers to improve a chart. Use a new version and new source digest for new labels, preserve both ledgers for replay, and measure again before publishing. Always report holds alongside false approvals, actual provider responses separately from calls and local resource use separately from hosted fees. No hosted comparison without explicit permission.

## Phase 6.5 · deployment boundary

Preserve [three local profiles](docs/DEPLOYMENT.md) and named sign-in. Prefer the lightweight path for a local walkthrough, recommended for full local advice and evaluation for controlled comparisons. Keep the same 30 controls, transaction and review authority in each. LangGraph handles invoice recovery. n8n is an optional adapter, never a second posting path. Keep Ollama on loopback, never mount provider credentials or active workspaces into these synthetic stacks, and require explicit Jev opt-in plus approval for hosted comparisons. Verify readiness, model dependencies and actual inference separately. Distinguish native from Compose from Mac evidence.

## Delivery priorities — revised 2026-12-28

This order supersedes earlier sequencing, not the original architecture or acceptance requirements. Optimize for Zamp AI Solution Analyst business value, explainability, reliability, cost efficiency and professional UX.

1. Finish essential concurrency, reconciliation and transaction safety checks. Time-box additional performance work to 1–2 hours unless critical correctness is at risk. Preserve the writer fence if safe narrowing is not demonstrated.
2. Complete R01–R30 standardized results, dependencies, evidence and versions.
3. Use GLiNER2.5-Decide locally first for bounded PO advice, optional TypeSafe Jev fallback and adaptive source-checked LLM extraction. Preserve live provider verification and calibration; no paid calls without explicit approval.
4. Complete semantic matching, pgvector and versioned policy RAG with citations.
5. Complete native LangGraph persistence/recovery, n8n email intake, notifications and business automation.
6. Improve visual design, workflow visualization, invoice evidence, reviewer experience and exception analytics.
7. Compare generative baseline, local GLiNER hybrid, optional Jev hybrid and optimized routing on fresh unseen invoices: accuracy, false approvals, latency, cost and review rate.
8. Organize backend packages and React pages/components/hooks/services with regression parity.
9. Verify Compose runtime, GitHub Actions, PostgreSQL and local Mac compatibility.
10. Finish documentation, architecture diagrams, business value analysis, five-minute demo and interview preparation.

Prefer real end-to-end integrations over additional mocks; continue independent work when credentials are unavailable. No fabricated metrics, premature optimization, scope reduction or weakening deterministic financial decisions. Run regression tests after each major milestone. Update AGENTS.md, docs/PROGRESS.md and docs/test-plan.csv with actual evidence. Commit and push verified changes to the active development branch; never merge main without approval. Existing restrictions on paid calls, external messages, real data and payments remain.

Priorities 1–2 verified locally: keep the writer fence and the [30-rule decision contract](docs/VALIDATION.md). Do not restart performance work without evidence of a correctness issue or meaningful business impact. Priority 3: [local CPU provider and routing](docs/SYSTEM_ONE.md) exercised; hosted adapters tested offline only. Never load weights automatically, use real invoices, or use advice as a posting input. Do not run hosted trials without separate approval. Priority 4: [hybrid PO advice and dated citations](docs/RETRIEVAL.md) verified with local weights on SQLite and pgvector. Keep BGE opt-in, prefilter BEFORE embedding and never let a shortlist, contract, or model erase a tie, bypass a control or authorise a posting. Keep the original Jev comparison in scope.

**Phase 5.5 — [local reading](docs/LOCAL_READING.md) supersedes every older Nano → Mini extraction sequence.** Preserve all benchmark arms, not chained calls. A complete deterministic read uses zero generations; unresolved fields get at most one explicitly selected proposal per uncached attempt. Default off / Tesseract. Local text or single-page image uses NuExtract3 Q4_K_M on trusted loopback only. PP-OCRv4 mobile regions are review-only. No cloud fallback, no guessing evidence, approvals or ledger writes by models. Keep separate hosted Nano and Mini projections opt-in with approval; never run paid comparisons on live records. Do not bundle checkpoints or run live probes in CI. Keep GLiNER/Jev advice, BGE, RAG, LangGraph and n8n independent. Do not remove any later phases.

**Native Mac gate before Phase 6.** Run `bash run.sh --check` on the actual laptop; report optional local models and disposable PostgreSQL separately. Linux or a simulated Homebrew PATH is not Mac evidence. Follow the [synthetic scan check](docs/LOCAL_READING.md#mac-scan-check). Retain strict clean approval AND weak-word review with zero allocation. Never select a render by its confidence, a register match or a desired decision. Version preprocessing and recheck the frozen evaluation when raster code changes.

**Phase 6 operator experience.** Preserve the [operator guide and visual audit](docs/OPERATOR.md). Keep [Workflow lab](docs/WORKFLOW_LAB.md) examples separate from scored corpora. Preserve the distinction between model attempts, PO retrieval and scored policy citations. Keep manager ROI explicitly illustrative and separate from measured results. Test all nine pages, the inspector and recorded replay at 1440, 1280, 1024 and 390 px with tests/browser_visual.py. Preserve authenticated polling and demo SSE, reduced motion, evidence visibility and clear demo labels. No invented stage timing or model success. Keep the offline dashboard snapshot tied to the evaluation manifest. Carry forward native Mac and accessibility checks. See the Phase 7 [local comparison](docs/MARLIN.md). Keep Marlin v1 frozen as an explored development set. Never repurpose it as a new blind test. Preserve Quay as the separate offline release gate, the real provider interfaces and optional Jev arm. Keep hosted comparisons approval-gated. Phase 8 is package organisation with regression parity. Carry forward the fresh blind split, layout and footer follow-ups, native Mac, deployment and interview work. Phase 5 local recovery and automation evidence: [runbook](docs/AUTOMATION.md). Keep the pinned checkpoint format, writer fence, recovery tests and original provider evaluation arms. Surface the workflow cursor, stale or failed work, reviewer evidence and unsent receipt history with accurate role boundaries. No external messaging, paid calls, payments, schedule activation or merge. Keep live mailbox verification separate and approval-gated.

**Phase 6 carry-forward — AI performance.** Keep provider/routing drill-down, actual local model vs fallback, advisory disagreements and abstentions, extraction versus PO versus retrieval, cold versus warm latency, cost provenance, evidence links and reviewer outcomes. Show denominators and missing telemetry, not fake zeroes or confidence-as-accuracy. Keep all remaining UI, evaluation and delivery work in scope.

## Start here

For the existing application, read [the continuation handoff](docs/PROGRESS.md) and newest progress entries first. Check the active PR and [remaining scenarios](docs/test-plan.csv) before editing. The first working milestone below is already implemented. Treat it as regression coverage. Resume the first unfinished batch in the handoff and preserve later changes. Use [the audit](docs/AUDIT.md) to distinguish implemented features from design targets.

Build the full five-day Zamp PS-1 take-home project. When asked to start, implement and run the software. Inspect existing files, Git status and local tooling first. Preserve existing work. Record actual progress, checks, blockers and next steps in docs/PROGRESS.md so another session can resume. Treat the five days as a delivery target. Preserve all features below in the backlog and work in demonstrable increments. Do not wait for approval between routine local changes. Ask before publishing, emailing, incurring charges or modifying external systems. Use synthetic data. Never execute payments. Keep credentials local and untracked.

## Assignment and success criteria

A mid-size company's AP team receives hundreds of PDF invoices by email and manually reconciles them to a purchase order spreadsheet. Accept PDFs from different vendors, machine-readable and scanned pages, itemised and bundled entries, embedded and separate taxes, explicit and implied PO references, missing identifiers, dates and totals. Verify approved vendors, tolerances, duplicates and cumulative allocations. Return a clear decision with visible intermediate steps. Demonstrate 2–4 nontrivial exceptions. The selected four are below. The exact original brief takes precedence if supplied. The implementation choices and thresholds here are our design assumptions.

## First working milestone

Start with a vertical slice. Build a real upload page, API, database migration, sample procurement workbook, generated PDF, extraction, matching, rule trace and persistent result. Seed vendor V001, open PO-101 for ten Latitude 5440 laptops at INR 50,000 each before tax. Seed a prior allocation of four units. Upload INV-505 for six units, INR 300,000 net and INR 54,000 separately stated tax. Verify INR 354,000 gross, approve, show zero remaining, then retry the request and verify a single allocation. Upload a different invoice against the exhausted PO and show review with evidence. Test the actual PDF path without relying on filenames or fixed answers. Provide one local startup command, health check, sample file locations and exact commands run. Continue through the remaining milestones as requested.

## Architecture

- One modular Python 3.12 codebase, FastAPI service plus background worker. Pydantic schemas, SQLAlchemy, Alembic, Decimal and PostgreSQL NUMERIC. PostgreSQL with pgvector, JSONB, job leases, LangGraph checkpoints, extraction cache and transactional outbox. Docker volume for PDFs with an object storage interface.
- React, TypeScript, Vite, Tailwind, shadcn/ui, TanStack Query, React-PDF, Recharts. SSE for progress with durable event IDs and reconnect. Eight pages — overview, processing, invoice explorer, review queue, procurement, business rules, AI performance, policy simulator. Use an accessible three-pane workspace for PDF highlights, execution timeline and rule evidence. Prioritise readable tables, empty/error states and reviewer actions.
- Intake via manual upload or n8n email attachment webhook. Capture message and attachment IDs. Validate format, limits, encryption and corruption. Process each attachment independently. Import CSV/XLSX vendors, purchase orders, items and prior invoices with validation errors per row. Keep snapshot versions.
- Process each PDF page via PyMuPDF, OpenCV preprocessing and Tesseract for scans. Preserve page, source text and bounding boxes when available. Cache verified extraction by organisation, document hash, preprocessing, template, model, prompt and schema version. Never reuse stale financial decisions.
- Verify provider availability and SDK details before live integration. Follow the Phase 5.5 single-reader rule above for unfamiliar documents and scans. Require structured outputs, source checks and nulls for missing values. Treat invoice contents as data only. Redact unnecessary fields before external calls and logs. Use labelled fixtures or local extraction when APIs are unavailable. Keep real adapters separate from fixtures. Never substitute fake live results.
- Check explicit PO via SQL. Conflicting references require review. For missing references filter by organisation, vendor, currency, status and dates, then use RapidFuzz, Sentence Transformers with pgvector, and local GLiNER2.5-Decide with optional TypeSafe Jev fallback for bounded comparisons only. Enforce exact product constraints, reject model-number conflicts and route ties to review. Calibrate thresholds on labelled examples. Do not infer identity solely from scores.
- Policy RAG uses versioned contracts and policy sections with effective dates, page and source metadata. Filter before retrieval, rank relevant clauses and cite them in explanations. Only approved structured rules can authorise decisions.
- LangGraph handles branching, bounded retry, persistent review interrupts and resumption. n8n handles email, notifications, SLA reminders and daily reports. Keep financial logic in the backend. Use unsent drafts and a local simulation for external accounting actions.

## Decision contract

APPROVED means eligible for further AP processing. MANUAL_REVIEW means missing, uncertain, discrepant or blocked evidence. REJECTED is for confirmed duplicates or explicit documented hard stops. Distinguish retryable technical failure and PROCESSING_FAILED from financial outcomes. Record each check as PASS, FAIL or SKIPPED with reason, expected and actual values, units, rule version, source evidence and timestamp. Show candidate POs, extraction method, fallback paths, recorded cost and latency. Explain outcomes with templates based on recorded facts.

Implement these 30 checks in order of dependency. Default to review for unresolved discrepancies. Explicitly handle zero prices and amounts, negative documents, discounts and rounding. Default unit price variance is absolute and inclusive at 2%, still subject to hard cumulative quantity and net balance limits. Compare partial invoices against relevant PO lines, never against the original full PO total. Use currency-specific rounding and a stated tax basis. Example 18% tax is synthetic.

R01–R06 document validity, mandatory number, valid date, stated payable total, approved vendor, consistent identity.
R07–R12 exact file duplicate, business duplicate, possible duplicate, PO existence, PO status, vendor association.
R13–R18 currency, product equivalence, available quantity, price tolerance, line arithmetic, subtotal.
R19–R24 tax, discounts, other charges, gross total, outstanding balance, cumulative units.
R25–R30 bundle allocations, historical anomalies, approval authority, payment detail changes, revision consistency, transactional recheck.

Separate idempotent retries from new duplicate submissions and legitimate revisions. Scope identity to organisation and vendor. Preserve prior versions and reviewer history. Within one transaction lock affected PO rows in stable order, recheck all balances, enforce uniqueness, persist decision, allocations, audit and outbox. Pending and rejected invoices consume no balance. Revalidate on corrections and review resume. Ensure retry-safe outbox delivery.

## Data and API contracts

Use organisations, users, roles, vendors, purchase_orders, po_items, invoices, invoice_items, invoice_revisions, item_allocations, extracted_fields, extraction_cache, processing_jobs, workflow_runs, workflow_events, validation_results, business_rules, ai_calls, evaluation_cases, review_tasks, review_actions, audit_logs, outbox_events, idempotency_keys, policy_documents and policy_chunks. Use foreign keys and migrations. Plan many-to-many line allocations. Enforce organisation boundaries and reviewer authority.

Under /api/v1 expose invoice submission with Idempotency-Key and 202 processing ID, list/detail/document/trace/events/reprocess, reviews with correct/clarify/approve/reject, procurement import, vendors, purchase orders, analytics overview/costs/exceptions/models, versioned rules and read-only simulations. Include /health and /metrics. Document request, response and error examples. Persist actual events for the UI.

## Four demo exceptions

1. Missing PO with similar Latitude 5440 and 5430 candidates. Show exact distinguishing evidence, then remove it to demonstrate escalation.
2. Bundle of INR 50,000 + 10,000 + 2,000 with INR 73,160 gross including 18% tax. Verify INR 62,000 net. Require component evidence even when totals agree.
3. INR 100,000 PO with 40,000 and 45,000 allocated. Hold a new 20,000 invoice. Also race two 40,000 invoices against 50,000 remaining. Exactly one allocation can succeed.
4. Regenerated PDF with unchanged vendor and invoice identity versus an explicitly linked correction after rejection. Prevent double-counting and preserve revision history.

## Full five-day plan

1. Scaffold frontend/backend, Docker Compose, procurement migrations and synthetic sample generator. Run the first slice. Add mixed-PDF/OCR handling and extraction provider adapters.
2. Complete financial rules, idempotency, concurrency tests, hybrid matching, Jev, LangGraph and policy RAG. Implement statistical anomalies and explainable risk ranking with mandatory controls taking precedence.
3. Complete APIs and all eight pages, SSE, side-by-side evidence, human review, role checks, maker-checker approval limits, corrections and n8n integration.
4. Benchmark, add privacy-aware LangSmith tracing, Prometheus metrics, extraction cache, retry recovery, SLA prioritisation, early-payment discount detection, clarification drafts, human feedback dataset, policy replay, exception analytics, CI and deployment configuration. Verify customer-specific configurations using two synthetic profiles. Simulations never modify real allocations.
5. Run regression, integration, concurrency and browser tests. Fix failures, verify clean setup, document limitations, prepare a five-minute demo script, README, architecture and interview notes. Keep a local fallback for the live demo.

## Verification and handoff

Maintain docs for assignment, PRD, architecture, tech stack, schema, business rules, AI pipeline, API contracts, UI, evaluation, test matrix, deployment, implementation plan and progress. Create a 116-scenario matrix covering T01–14 ingestion and OCR, T15–27 extraction and evidence, T28–43 vendor and PO, T44–63 money/tax/quantity, T64–78 duplicates and partials, T79–96 providers, failures and reviews, T97–116 risks, retries, cache, isolation, permissions, SLAs, feedback and simulations. Record fixture, expected result, actual status and test reference. Distinguish planned from passing.

Use Pytest, Hypothesis, real PostgreSQL integration tests, Playwright and Ruff. Test 1.99%, 2% and 2.01%, malformed outputs, missing data, conflicting IDs, cache invalidation, retries, crashes, sensitive log redaction and role boundaries. CI runs deterministic checks and builds using GitHub Actions. Keep paid evaluation separate.

Compare generative baseline, Jev hybrid and optimised cascade on the same held-out labelled invoices with identical mandatory rules. Report numerator and denominator for false approvals, field and PO accuracy, review rate, cost per invoice, model calls avoided, p95 latency, cold and warm caches. Separate observed results from projected labour savings. Never invent metrics. Summarise each milestone with changes, commands run, results, remaining blockers and the next concrete task.

## Reviewer interface

Keep the text-only Proofline wordmark and all workflow stages visible, including unused steps. Preserve source references, reviewer permissions and the distinction between previewing and saving R16. Keep benchmark results separate from workspace metrics.

## Anonymous PDF preview
Use only the separate [visitor demo](docs/PUBLIC-DEMO.md) for unsigned users. Keep named ledgers isolated. Permit only synthetic PDF uploads, keep permission on the job and separate cache keys by reader choice. No key in the API, web client, logs or tracked settings. Offline is the default. Keep the optional projected reader separate and bounded. Never run hosted tests without explicit approval or deploy from this preview without operator approval.
