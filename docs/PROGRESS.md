# Engineering handoff

## Phase 3 · hosted reader and PostgreSQL default

- Normal startup now uses PostgreSQL (psycopg 3). Native demo and team flags use private temporary PostgreSQL. Existing SQLite data is neither moved nor deleted. The legacy lightweight profile stays isolated.
- [Groq GPT-OSS 20B](LOCAL_READING.md#groq) is an optional replacement for NuExtract on the projected text route. No provider chaining, automatic access from a credential, or approval authority. The local-only profiles still disable hosted readers.
- Verified on Linux: 508 passing tests on PostgreSQL 16 with pgvector; 116 scenarios mapped. Offline control replay matched every saved row in both modes before updating only the pinned source fingerprint. The production web build passed. The disposable PostgreSQL demo reached health and readiness and seeded all 60 synthetic invoices (35 approved, 20 review, 5 rejected).
- No live hosted call or deployment. Remaining: live synthetic Groq smoke with operator consent, container build and on-host memory check with the GLiNER weights loaded. No secrets in frontend, images or version control.

## Phase 2 · modularization complete

- The API and worker still establish the company scope and inject the live engine. Parsing, matching, checkpoint recovery and the lease fence moved to `invoice_pipeline.py`. Both standalone stages now use the same persistence guard. Posting and the review audit live in `invoice_posting.py`; the caller owns the transaction. No route, policy, schema or approval changes.
- The web entry point composes the frame, workspace and intake hooks. The invoice page composes the live event subscription, PDF preview, decision evidence and reviewer form. Preserve the request key for an interrupted batch and clear the old timeline on a new attempt.
- Linux: 500 tests on SQLite and 500 on PostgreSQL with vector, including both new stale-worker cases. The JUnit plan checker verified 116/116 on both. The API schema matched the parent; see EVALUATION.md for the reader replay. Ruff, TypeScript, production build, Chromium upload/review, individual sign-in and 53 responsive checks passed.
- Next: submission handoff, fresh Mac demo and final verification of the draft PR. No merge, deployment or change to the live ledger.

## Phase 2 · first module split

- `invoice_views.py`: queue summaries, optional insights, processing duration, detail and evidence. `app.py` still selects the workspace and owns the routes.
- `register_input.py`: CSV/XLSX input and row validation. Ledger mutations, reconciliation and locking stay together. No changes to approval policy or schema.
- `ReadingEvidence.tsx` and `ReviewTiming.tsx`: typed presentation components shared by the queue and inspector. The inspector no longer imports the register page.
- Linux verification: 498 tests on SQLite and 498 on PostgreSQL (vector 0.8.1); 116/116 scenarios on both. Identical OpenAPI, web build, browser intake/review, individual sign-in and 53 layout checks passed. T114 replay recorded in EVALUATION.md.
- Next: separate request handling from invoice processing, then split the remaining inspector and workspace state. Keep each change independently testable.

## Phase 1 · application regression tests

Before retiring the offline comparison tests, we reproduced both CI failures on the parent commit: the Marlin and Inlet input files matched, but rendering pages as scans yielded different PDF fingerprints under the two dependency sets (PyMuPDF / ReportLab 1.26.6 / 4.4.10 versus 1.28.2 / 4.5.1). No historical scores, invoice rules or CI filters changed.

The offline comparisons, stored chart checks and opt-in SQL timing scripts are no longer part of the test suite. Comparison commands and past results remain available. Pytest still covers all 60 Dock invoice workflows, appending Harbor orders without resetting the ledger, and blocking reader regressions (T114). The intake smoke test waits up to 60 seconds for OCR on the rotated scan and 12 seconds on the text PDF. Both require their original labels.

The first Linux run passed 496 SQLite tests and 495 PostgreSQL tests with one skip (the native SQLite login). The strict two-report checker rejects any skip. The deployment test now verifies both sides: SQLite checks the full local sign-in flow; PostgreSQL must reject the walkthrough even when the demo directory and local profile are present. Both targeted cases passed. The plan checker still rejects skips, missing tests and failures.

All 116 evidence rows matched the SQLite JUnit report. Web build, Ruff, Chromium intake/review, roles and responsive checks passed (1440, 1280, 1024 and 390 px). The development branch workflow runs both databases and the lightweight Compose smoke test.

## Live dashboards and per-invoice timing

AI performance and Metrics omit offline test results and synthetic comparisons. The median and chart use each invoice’s reading start through its first decision, excluding the queue and later review. Historical rows use their existing audit events. The timed batch regression checks 400 ms and 2.5 s after separate queue waits. See [quay-v15](EVALUATION.md) for the unchanged decision checks.

Linux SQLite: 518 passed. Production web build and Chromium workflow passed at 1440, 1280, 1024 and 390 px. PostgreSQL and macOS not rerun for this change.

## Operator screens and additive order imports

Managers can add a new purchase order or append a CSV/XLSX after posting. Replays are idempotent, conflicts roll back and full replacement retains its approval lock. Browser tests cover manual entry, a workbook retry, reconciliation, terminology and ROI with an injected usage fixture (not an observed cost). Validation controls, the workflow and the AI dashboard were reworked. Metrics compares ranking with final decisions without duplicating the processing coverage chart. The hypothetical reader rate is editable.

Native Linux: SQLite 516 passed; disposable PostgreSQL with vector 514 passed, two environment-specific skips. Web build, Chromium intake/review smoke and responsive checks at 1440, 1280, 1024 and 390 px passed. quay-v14 paired replay is recorded in [Evaluation](EVALUATION.md). The data, saved provider comparisons and 116-scenario mapping are unchanged. This is not native Mac, Compose, hosted model or user acceptance evidence.

## [Harbor 48](HARBOR.md) · missing PO numbers

Linux CPU, SQLite, local models: 35 vs 14 correct first orders and 48 vs 31 in five. Both approved the same 8 and held 40. Median time rose from 235 ms to 4.48 s. This new targeted suite is not a recovery of a prior result. Metrics exposes every case and the download. No change to posting authority or the active register.

## Dock 60 · active synthetic set

The active invoices and register now use [Dock 60](WORKFLOW_LAB.md). Preserve the pinned register, PDFs and intended decisions together. Earlier examples below and previous comparison suites are historical regression evidence, not active demonstration data.

Synthetic Linux SQLite replay: both control and local hybrid 35 approvals / 20 reviews / 5 rejections. One more correct first PO suggestion, no field or decision uplift. Web build, Chromium and team checks; SQLite 498 passed, PostgreSQL 497 passed with one SQLite-only skip, then additional snapshot check separately. Native Mac OCR remains to verify. No hosted runs.

## Phase 7 · selective versus always-on reading

[Inlet v2](INLET.md) adds 16 newly authored labelled synthetic cases outside the lab and release gate. Metrics defaults to this set and preserves Marlin, including separate cache, per-arm field, decision and supplier-order evidence, denominator-aware false approvals and review tradeoffs. No change to extraction, controls, thresholds, authority or deployment defaults. One pass each on Linux CPU SQLite, local models only. No hosted providers, email or payments.

- Rules and Tesseract hybrid each matched 13/16 decisions and 144/144 source cells. Direct matched 5/16 decisions and held all 16. Hybrid made 1 generation versus 16 but did not beat rules alone. The mobile path held both scans. All four arms recorded 0/7 false approvals with no missing-provider flags. Do not promote. Investigate source holds and OCR on separate fixtures, then use a new sealed version. Preserve I1 → I9 history and the immutable comparison snapshots.
- [100-document run and limitations](WORKFLOW_LAB.md#local-portfolio-with-optional-readers): 58/32/10. The repeat recorded nine HTTP successes from 11 local reader attempts and two unavailable; inspect actual outcomes and fallback separately. This is not a labelled accuracy estimate. Prioritize a resource-isolated repeat and new examples that exercise both order advice and missing-field extraction, without forcing a model route.
- The initial SQLite regression exposed an existing disallowed-host login response mismatch (405 vs 403). The synthetic native wrapper now rejects nonlocal login requests explicitly before delegation. A nonlocal client test was added. Normal sign-in, keys, membership and financial decisions are unchanged.
- Final Linux regression: SQLite 498 passed; PostgreSQL 16.2 + vector 497 passed, one native SQLite-only skip. One pytest plugin deprecation warning each. The strict scenario checker accepted all 116 on the complete SQLite XML. It correctly refuses the PostgreSQL report because it contains a skip. Ruff on changed Python, web production build and Chromium visual walkthrough (1440, 1280, 1024 and 390 px, both datasets, filters and reset) passed. Mac, hosted providers and Compose not rerun. CLI and snapshot checks in tests/test_comparison.py (retired).

## Native lightweight sign-in

The local assignment walkthrough opens north / asha with **Log in** only. Teams and Compose retain individual keys. Chromium verified login, reload and re-entry on a disposable local ledger. The production frontend build passed. The new API test expected 404 on an unmounted POST; the static handler returned 405. Both are accepted for the unmounted route. The later complete run separately fixed rejection by the mounted wrapper; see Phase 7 above.

## 2026-12-30 · Phase 6.5 · Deployment profiles

[Operator runbook and limited resource observations](DEPLOYMENT.md). Run `bash run.sh --lightweight` on the Mac first. Three isolated synthetic layouts, mandatory named users in those profiles, worker-aware readiness, offline model inventory, local-only Ollama namespace, pgvector bootstrap with restricted app role. No posting rule, reviewer override, lease or email side effect added. Jev now requires `PROOFLINE_ENABLE_JEV=1` as well as a key outside profiles. LangGraph keeps state and review resumes. n8n remains an optional intake/delivery adapter.

Verification on Linux with synthetic inputs

- SQLite and disposable PostgreSQL with vector each passed 494 tests including 116 mapped scenarios. T114 first blocked the changed fingerprint, then the paired replay matched the parent in all 56 observations. Only the reference fingerprint moved. See [quay-v14](EVALUATION.md).
- Local-process API checks in three fresh ledgers, four submissions per ledger. Two approvals, one hold and one duplicate rejection per run. Anonymous and cross-company checks passed. Local PostgreSQL used the restricted bootstrap SQL. The native lightweight launcher served UI, SQL health and readiness and returned 401 on anonymous overview.
- Real offline GLiNER, BGE, local tag, Tesseract and mobile runtime preflight. Real loopback text/image probes each returned review after one call. A clean PDF used zero generations. See [model notes](LOCAL_READING.md) for a separate synthetic OCR check. No paid services, mail, benchmark claims or public hosting.
- Docker not installed here. Next verify actual Compose build, startup, model availability, smoke, restart and stats on the laptop, particularly ARM wheel support and Docker CPU/RAM. Keep all optional architecture paths and the native Mac gate. Verify CI separately on an eligible run. Do not merge.

## 2026-12-29 · Reviewer workspace

Top navigation, responsive wordmark, all 17 workflow steps, consolidated PDF evidence, readable citations, decision notes, rules preview and AI outcome summaries. Production build, browser.py, browser_teams.py and browser_visual.py passed on local synthetic workspaces. No changes to financial authority. See [operator guide](OPERATOR.md).

## 2026-12-29 · Metrics and 100-invoice demo

See [the portfolio instructions](WORKFLOW_LAB.md#100-invoice-presentation). Actual Linux SQLite results with optional models off were 58 approved, 32 review and 10 rejected. Cases 15 and 16 ran concurrently. Tested the demo, build and Metrics page at desktop and mobile widths only. Full regression and Mac runs deferred by request. The benchmark stays separate.

## 2026-12-29 · Damaged scans

Workflow lab includes five fixed degraded PDFs plus a separately submitted clear copy. On Linux with Tesseract, 43–47 each recorded one local NuExtract3 HTTP 200 response and stayed in review. Case 47 had a scored policy citation. On a copy of the ledger with 47 under review, 48 reached local cosine search and GLiNER and was approved against PO-102. Targeted scan test, frontend build and browser preview checks only. See [demo notes](WORKFLOW_LAB.md#damaged-scans).

## 2026-12-29 · Workflow lab and manager reporting

[Demo route, measurements and screenshots](WORKFLOW_LAB.md). Added 26 on-demand synthetic documents alongside the original 16. New manager view separates operational counts and adjustable assumptions. AI performance now distinguishes scored policy citations from PO retrieval and charts the frozen Marlin comparison. No financial decision logic changed.

Linux verification covered 487 tests on SQLite and 487 on disposable PostgreSQL 16.2 with vector, 116 mapped scenarios, Ruff, TypeScript, production build, browser workflow and nine-page screenshot checks at four widths including ROI sign and zero-cost handling. Local model exercise across 17–42 included five successful NuExtract3 responses, six semantic PO searches with GLiNER and ten invoices with scored policy citations. Mac reproduction, independent blind assessment and external integrations remain separate. Continue the existing package and deployment work.


## 2026-12-29 · Phase 7 local measurements

[Marlin v1 results and reproduction](MARLIN.md) cover 15 synthetic invoices × four isolated architectures with real CPU inference. The first nine layouts were piloted. Six recognised-format cases were added before freezing the final run. Treat the suite as explored. The next independent evaluation needs a new blind set. The Quay reference, application and financial authority remain unchanged.

- Rules-only and the Tesseract hybrid each got 11/15 decisions right. PP-OCR hybrid got 10/15. The direct path got 7/15 and held every invoice. Each had zero false approvals among nine negative cases. Hybrid Tesseract used 1,119 reported tokens vs 8,364 direct. There is no measured labour saving.
- Run `python -m comparison` for the control or select explicit local arms. Run `python -m comparison.cache` for the separate paired control. All 15 decisions and extracted records matched with six cache hits. The dashboard shows a versioned snapshot and the fields where proposals disagreed.
- Verified with `python -m pytest -q`, disposable `python tests/check_postgres.py`, JUnit mapping, Ruff, TypeScript, production build and `python tests/browser_visual.py`. SQLite and PostgreSQL 16.2 with vector each passed 485 tests and 116/116 mapped scenarios. Chromium captured 50 workspace images at four widths and exercised the new architecture selector and exception filter.
- Next, preserve these measurements during Phase 8 package organisation. Track the literal supplier label, nonpayment footer confusion and extra line PO claims separately. No hosted calls, live Jev measurement, production data, external mail or merge. Native Mac timing and paired provider cold/warm repeats remain open.


## 2026-12-29 · Phase 6 operator workspace

See the [design system, browser captures, scan recording and presentation guide](OPERATOR.md). The revised React workspace uses a shared shell, client services, evidence components and individual pages. The optional overview projection adds control, routing and event summaries. Decisions, posting and access checks stay server-side.

- SQLite and disposable PostgreSQL 16.2 with vector each passed 476 tests and mapped 116 of 116 original scenarios. Both browser suites passed against isolated demo and named workspaces.
- Chromium 158 captured 46 workspace images plus sign-in. All four widths passed the visual script. Production JS was 111.70 kB gzip and CSS 6.27 kB gzip. The local font is 48.25 kB. The Vite build emitted dependency directive warnings.
- The [quay-v12 gate](EVALUATION.md) retained all 56 paired observations. The fault candidate stayed blocked. All demo data is synthetic.
- Next work includes independent provider benchmarking, native Mac verification, assistive technology testing, package organisation, deployment and interview preparation. No paid calls, mail delivery, payment, production traffic or merge. The recording demonstrates existing event granularity. A separate timestamp for every field or rule is unavailable.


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

**Priorities 1–5 and 5.5 exercised locally. Next: Phase 6 — reviewer experience and AI performance. Hosted trials and mailbox connections need approval.**
Use the current PR head, not the older commit links. Keep the full ten-part
delivery order above. Later dated sections are a record, not a new work queue.

## 2026-12-29 — Mac launcher and second scan correction (before Phase 6)

- **Reopened.** Native 2× interpolation alone did **not** fix the Mac: normalized
  V006 was 46.86. Raw word not reported. Apply a single Otsu threshold to the
  enlarged Tesseract input only; check blur on the unthresholded grayscale crop.
  No change to word floors, native scan bounds, policy, allocation or call cap.
  New cache version. Scan 09 on Linux Tesseract 5.5.0: raw V006 65.50, approved
  with one allocation and zero generations. Replayed both a weak O/0 read and a
  correct-but-weak digit string: review only, no ledger change. Synthetic only.
- **Launcher.** Read [Mac setup](../README.md#run-on-a-mac). Node 24 keg is
  preferred on Darwin for the child only. No profile edits or venv deletion.
  `bash run.sh --check` passed nine checks including the UI assets, live ASGI
  worker and API on temporary SQLite. Repeated with broken first Node and a
  simulated Homebrew prefix. Both demo and team flows passed in Chromium against
  real loopback servers. These are Linux checks, not native macOS results.
- **Opt-in probes.** `bash run.sh --check-models`: isolated mobile OCR, local
  Ollama text and image routes, verified GLiNER/BGE hybrid (6/6 smoke queries).
  Generative calls clean/text/image 0/1/1. Mobile and generated cases stayed
  in review. No provider charges, external messages or automatic model downloads.
- **Regression.** SQLite 475 passed, `bash run.sh --check-postgres` 475 passed
  on disposable PostgreSQL + vector; 116/116 scenarios per engine. Ruff and web
  build passed. 16/16 demo decisions (0/9 false approvals). Frozen local gate
  passed, drop-total blocked; 56 scored observations unchanged. See EVALUATION.md.
- **Next:** collect native Apple Silicon output before Phase 6. Verify optional
  model and database paths separately. Compose, production integration, held-out
  comparison and all later priorities remain in scope.

## 2026-12-29 — Pre-Phase 6: Mac Tesseract vendor regression

- **Problem.** On the Mac, 09 returned `VO06` at 46.69 at 216 DPI. The correct
  response to *that evidence* was REVIEW, even after O/0 normalization. Changing
  the global DPI or cherry-picking the highest score is unsafe: the reported
  300 DPI read had the wrong letter at 75.51.
- **Change.** Use a single integer enlargement for bounded low-resolution
  full-page scans (144 → 288 on 09), with exact linear grayscale interpolation
  from the native raster. Keep the 216 path for partial images, rotated-in-image
  transforms, text overlays, dense or oversized sources, and mobile. No second
  pass, no change to the confidence floors, independent register checks, blur,
  routing or financial rules. Versioned extraction cache; no data migration.
- **Evidence.** Linux Tesseract 5.5.0: old `VO06` 57.81 → new `V006` 55.88.
  Better literal transcription here, **not** a confidence increase. Clean 09
  approved once with no model calls. Mac low-score replay held with unchanged
  ledger. Original blur, rotation and source-box regressions passed. A replay
  is not a native Apple Silicon run; [run these two Mac checks](LOCAL_READING.md#mac-scan-check)
  before treating portability as confirmed. No production scans or paid calls.
- **Checks.** `python -m pytest -q` with JUnit: SQLite 473/473, isolated
  PostgreSQL + vector 473/473. `python tests/check_plan.py` on both: 116/116.
  `python benchmark.py`: 16/16, zero false approvals in nine negative cases.
  `python -m evaluation` cold and warm: 14/14 decisions, 131/132 fields,
  0/8 false approvals per mode. Drop-total control blocked (7/14).
  [All 56 scored observations unchanged](EVALUATION.md#native-scan-scaling-quay-v10).
  Ruff, diff checks and web production build passed. Browser and Compose
  checks not rerun in this patch.
- **Next.** Confirm the two native Mac checks, then resume Phase 6 reviewer
  experience and AI dashboard work. Preserve every later milestone.

## 2026-12-29 — Phase 5.5: one uncertain invoice, one optional reading

- **Delivery and setup.** [Local readers, Mac commands, limits, licensing and measurements](LOCAL_READING.md). Tesseract + deterministic templates remain the default. Opt into PP-OCRv4 mobile in a separate CPU environment. NuExtract3 text and direct raster are alternative proposals, never chained. Both GPT comparison arms retained separately; credentials alone no longer trigger hosted reading. A complete reading with just document warnings goes straight to a person.
- **Safety.** A document and a model are not two equally authoritative voters. A proposed date conflicting with an alternate printed label now stays blank. All generative reads remain in review, as do mobile scans. Provider failure never tries another reader. GLiNER, optional Jev, BGE, policy retrieval, allocation, graph checkpoints, n8n and action receipts keep their separate responsibilities. Cache separation includes OCR route, reader, template and policy. No paid requests, external email or production data.
- **Live CPU evidence.** Real NuExtract3 via Ollama, clean/text/image: 0/1/1 generations. Text and raster suggested the printed date but misattributed the header order to a line; the evidence check flagged it. Real PP-OCRv4 mobile found number and gross but did not substantiate every line. All uncertain probes held. Linux only; optional Mac setup not exercised. Not a model accuracy or speed comparison.
- **Verification.** SQLite 467/467 and disposable PostgreSQL with vector 467/467. Both JUnit reports cover 116/116 plan rows. No paid-provider measurements. Ruff, web production build, individual and team browser workflows passed. Demo 16/16, zero false approvals among nine negative cases. [Offline gate v9](EVALUATION.md) passed cold/warm; negative control blocked. No frozen labels changed.
- **Next: Phase 6.** Show the source region beside reviewer actions, OCR vs local generation, actual arm and timings, unsupported line-level claims and holds. Keep routing and BGE/GLiNER/PO drill-down, automation and exception dashboard scope. Carry hardware profiling on macOS and independent model comparisons into 7–9; no automatic promotion based on these probes. The older routing histories below are historical, not active configuration.

## 2026-12-29 — Phase 5: durable decisions and local AP operations

- **Why it matters.** A crashed worker can finish an invoice without re-reading a committed extraction or spending a PO twice. A clarification stays on hold. Approval still requires current deterministic evidence. Approvals, ledger effects, staged events and the SQL-backed LangGraph cursor commit together. [Runbook, API, replay and limitations](AUTOMATION.md). Migration 007 adds thread heads, control history, bounded transport attempts, workspace heartbeat and local receipts. Stop old workers before upgrading the pinned runtime.
- **Recovery.** Separate OS processes on one temporary SQLite file: sample 07 held → clarify after restart → reject after another restart. History ended in done; two review actions, two outcomes, zero allocations. Automated faults before step commits and between posting and cursor save; disposable PostgreSQL outage and replay; concurrent decisions; legacy held jobs; bounded worker losses, transport retries and manager recovery. No exactly-once network guarantee.
- **Operations.** Real local n8n 2.50.20 CLI (two executions per inactive template), temporary credentials, loopback API and synthetic MIME in place of IMAP. Two valid same-name invoices and one invalid part, then two reused IDs and one invalid part. Schedule replay produced two unsent notifications and one accounting simulation in total. No live mailbox, external mail, payment, hosted/tracing trial or credentialed deployment. Synthetic clock checks cover concurrent reminders, escalation, unsent clarification and daily summaries. No export on drift.
- **Verification.** 447/447 pytest passes per database (SQLite; disposable PostgreSQL + vector). Both JUnit reports map all 116 existing scenarios. Additional recovery and scheduler evidence is not an expansion of that denominator. Frontend production build, local Chromium demo and company flows passed. Offline benchmark 16/16 decisions, 0/9 false approvals. Reader gate v8: 14/14 decisions, 131/132 fields, 0/8 false approvals per mode; negative control blocked. No paid calls. These are published regression cases, not proof of generalisation.
- **Next: Phase 6.** Reviewer-first layout and keyboard access, side-by-side PDF proof and controls, live graph stages and holds, draft and SLA history, exception drill-down and a company-aware AI performance view. Keep the routing breakdown and measurement requirements in AGENTS.md. Continue held-out evaluation, provider comparison, package split, Compose and Mac startup, delivery, five-minute demo and interview notes. No reduction of scope.

## 2026-12-28 — Phase 4: purchase-order retrieval and cited terms

- [Setup, data boundary, API, demonstration and limitations](RETRIEVAL.md).
  Offline remains the default. Two real CPU checkpoints on Linux, SQLite and
  disposable PostgreSQL 16.2 + pgvector 0.8.1. No paid calls, external messages,
  payment actions or real documents. Local PostgreSQL extension built separately.
- **Business impact.** Show why a candidate made the list and why it was held.
  A semantic synonym below the fuzzy top five now has a path to a reviewer.
  Scoped SQL and order validity prefilter, fuzzy+BGE fusion over the eligible
  vocabulary, then GLiNER promotion among up to five. Contradictions can hold;
  exact ties remain visible to locked deterministic checks. Two optional PO
  window columns use invoice date, inclusive start and exclusive end (R11).
- **Explainability.** Manager-published pages and clauses, workspace/vendor
  filtering, sequential immutable editions, time filtering before inference,
  extractive responses, decision-time evidence preserved on correction. See
  Business rules and sample 02 → Policy citations → View source edition.
  No local generator fabricates legal language. Uncovered checks remain explicit.
- **Model verification.** Opt-in tests/live_retrieval.py passed once per DB:
  02 held, no ledger change; 03 a single verified PO-102 approval. All six
  authored questions returned the intended rule first per DB. This is a smoke
  test, not calibration or a held-out quality estimate. The Mac, real vendor
  documents, hosted providers, production-scale retrieval and Compose remain
  separate verification items.
- **Local regression.** 435 passed on SQLite and 435 on disposable PostgreSQL
  with vector, one dependency warning each. 48 focused cases on plain PostgreSQL
  without vector. Migration now checks type visibility as well as installation;
  private schemas without access upgrade without vector DDL. T036, T038, T081
  and T093 now include date, tie, local outage and frozen citation evidence.
  All 116 scenarios mapped in both reports. Chromium exercised clause search
  and opening the historical source, and the production build and Ruff passed.
  16/16 synthetic decisions; 0/9 false approvals. [Offline reader gate](EVALUATION.md):
  cold and warm 14/14 decisions each; negative control blocked. No trial of paid
  providers or comparison against new vendors is implied.
- **Phase 4 handoff (addressed above).** Start with checkpointed review interrupt → worker restart
  → resume. Inject interruption before and after posting and outbox staging;
  prove one scoped allocation and one durable event, plus bounded retry. Continue
  with local n8n attachments, notifications, SLA reminders and accounting drafts.
  **Phase 6:** retain the AI performance upgrade: separate extraction, BGE,
  GLiNER, Jev and hosted routing with attempts, actual fallback reasons,
  confidence, latency, cost basis, denominator and links to reviewer evidence.
  Keep explicit unknowns, fresh calibration, the complete provider comparison,
  analytics, deployment and the demo in scope.

## 2026-12-28 — Local System 1 and bounded reader escalation

- [Reproduction, boundaries and provider status](SYSTEM_ONE.md). Local GLiNER is
  first when enabled for single-line invoices without a PO. Only conflicts can
  add a hold. No model can allocate, pay or resolve a tie. A missing checkpoint
  or a provider error preserves the exact checks. Added reviewer-visible attempt
  status, score and latency. Jev remains optional and uses aliases only.
- Installed and verified six pinned public artifacts. The isolated Linux CPU
  smoke test (`tests/live_decide.py`) ran real weights through two synthetic
  PDFs: 02 low confidence → REVIEW, no ledger change; 03 agreed with PO-102,
  deterministic approval and one allocation. Not a calibration or benchmark.
  Checked Jev's published choice schema and strict structured extraction.
  Hosted adapters exercised with offline doubles only. No paid model requests,
  notifications or production data. Mac hardware not exercised.
- SQLite and disposable PostgreSQL: **418 passed per engine**, one upstream
  deprecation warning each. `python tests/check_plan.py` confirmed all 116 on
  both JUnit reports. Updated T080 and T084 evidence, no additional scenario IDs.
  Ruff, changed Python formatting, frontend production build and Chromium flow
  passed. See [quay-v6](EVALUATION.md) for pre/post comparison, blocked negative
  control and separate 14-case offline regression. `python benchmark.py` 16/16
  with 0/9 false approvals. These suites ran without advisory models or API keys.
- **Next:** preserve original comparison arms. Hosted verification, new-vendor
  threshold calibration and Mac rehearsal remain open; do not incur charges.
  Proceed independently with scoped semantic retrieval, pgvector and approved
  versioned policy citations. Never let retrieved text authorise an allocation.

## 2026-12-28 — Thirty validation results for every new AP decision

- **Reviewer value:** distinguish a failed rule from an unperformed check.
  [R01–R30](VALIDATION.md) have separate results for approval, review and
  rejection. The invoice page puts exceptions first. The stored evidence API
  preserves original observations, versions and prior evaluations on review.
  No backfill of unobserved decisions. A technical failure is not an approval.
- **Controls:** the worker and reviewer enforce mandatory evidence before
  spending, recheck allocations under the existing lock and roll back on
  missing final proof. Separate exact/business duplicates and replacement
  linkage, repeated SKU consumption, gross reconciliation, source flags and
  authority. Five same-supplier, same-currency approvals activate the amount
  screen. A cold start is an explicit skip rather than a fabricated pass.
  Charges and discounts without a supported breakdown remain on hold. Payment
  text flags are not independent verification. No model can authorise posting.
- **Regression:** `python -m pytest -q` with JUnit XML, first on SQLite and
  separately on disposable PostgreSQL, passed **393 per engine** (one upstream
  pytest deprecation warning per run). `python tests/check_plan.py` checked
  both reports: **116/116**. Updated seven existing scenario links rather than
  adding scenarios to inflate coverage. The 33 new validation tests include
  dependency skips, policy changes, split orders and injected rollback.
  Ruff checks, changed Python formatting checks, `cd web && npm run build`
  and the offline Chromium flow (`python tests/browser.py`) passed.
- **Regression invoices:** `python benchmark.py`: 16/16; 0/9 false approvals.
  `python -m evaluation`: 14/14 decisions and 0/8 false approvals in each
  cache mode. The missing-total reader was blocked. [Comparison and manifest
  record](EVALUATION.md). No new blind study, paid calls or live delivery.
- **Next:** verify current structured extraction and TypeSafe Jev contracts.
  Exercise source-grounded routing, confidence and bounded retries on unfamiliar
  synthetic documents, including disagreements, timeouts and an offline path.
  Keep approval deterministic. Record a live run only with the required
  access and permission. Preserve AI, retrieval, recovery, UI, evaluation,
  code organisation, deployment and demo scope.

## 2026-12-28 — Competing writers after 20 and 80 prior approvals

- T075: six repeatable cases per engine in `tests/test_writers.py`. Two independent claims finish extraction and matching, rendezvous before the real posting transaction and contend without sleeps. On the same line, one posts and one waits for review. Independent orders both post. Reversed two-order requests post one complete pair and no partial claim. Both balances, receipt counts and full reconciliation agree. Existing tests still exercise stale rechecks, duplicate handling, retries, rollback and process recovery.
- Ran `python -m pytest -q tests/test_writers.py` and the full suite against SQLite and disposable PostgreSQL. **360 passed per engine**, one pytest dependency warning each. `python tests/check_plan.py` verified 116/116 on both reports. The parent offline gate passed (`python -m evaluation`).
- Stop here: keep the writer fence and register as authority. The short two-worker rehearsal is not a throughput or memory benchmark. No narrower locking, SQL cutover or performance target claimed. Only reopen optimisation for a correctness issue or measured business need.

## Continue here — implementation handoff for the next session

Read this section first, then [AGENTS.md](../AGENTS.md), [the audit](AUDIT.md), [the scenario matrix](test-plan.csv) and [setup instructions](../README.md). The older entries below are historical. Keep the full target scope. Start implementing the first unfinished milestone immediately when asked to continue. Do not rebuild Proofline from scratch.

### Find the correct code

- Repository [f20230170-sys/proofline](https://github.com/f20230170-sys/proofline). At handoff, [PR #1](https://github.com/f20230170-sys/proofline/pull/1) was open and draft on `feature/ledger-guardrails`. [Verified R30 v3](https://github.com/f20230170-sys/proofline/commit/fbfd700bd8a377607e134bdf4eb577d600eab074). Verified [transaction guard](https://github.com/f20230170-sys/proofline/commit/59b85f0742a35026f2e655f79469f530215514c4). Earlier [ledger implementation](https://github.com/f20230170-sys/proofline/commit/5754d8e2926877fb80dacbb29ff3d5fd3475954a). T116 [code](https://github.com/f20230170-sys/proofline/commit/10e03d96b258daee220d791ea3fd8749d45d58ea). Tested offline gate: [f2eb6654](https://github.com/f20230170-sys/proofline/commit/f2eb66544aab177291b8219716831a7f5f38f312). Tested [parallel line storage](https://github.com/f20230170-sys/proofline/commit/b0110b1f507687066fe33a485ce82648162c2f81). Tested [order selection comparison](https://github.com/f20230170-sys/proofline/commit/18153449820424a217f8aacb3e6c504125fba099). Check the current remote head, including this documentation-only child. Never assume the old main is up to date.
- Check the PR state and latest SHA on GitHub first. While open, use its current head. If merged, start from updated main. Preserve uncommitted changes and never reset a user's working tree. When a connector is the only access, fetch files at the resolved SHA. Do not assume a previous chat's temporary directories still exist.
- Latest local verification: **447 passes on SQLite and 447 on disposable PostgreSQL**. **116/116 scenarios passed** in both XML reports. This is not a percentage of total architecture delivery. See the first dated entry for verification and limitations.
- Offline checks: 16/16 familiar demos and, separately, [14/14 new synthetic decisions](EVALUATION.md), 131/132 critical cells, 0/8 false approvals. The new split is now a regression suite. No live provider or generalisation claim. New Mac verification is pending.
- The user has a short deadline and wants the full architecture. Prefer working vertical changes, tests, concise updates and a runnable demo after each milestone. Continue unblocked tasks if an integration is unavailable. Do not invent benchmark numbers, silently remove requirements or claim that mocks prove production behaviour.

### Unfamiliar PDFs — implemented; see verification entry below

T005, T006, T026 and T100 now have regression coverage. T031, T032 and T043 are implemented in the next dated increment. T082 and T083 are verified with offline doubles. T085 now reads the register and SQL capacity after actual process recovery. T010, T087 and T094 now have local attachment and browser evidence. T098 and T110–112 now have offline evidence on both databases and in the queue. T114 now blocks an offline reader regression. T116 is verified [offline](PRIVACY.md). [Line-level reconciliation](RECONCILIATION.md) now holds affected posting attempts under the writer lock; see the first entry below. [Parallel SQL order lines](RECONCILIATION.md#parallel-order-lines-004) now receive all imports and approvals. [R30 now verifies staged writes](RECONCILIATION.md#transaction-scoped-posting-evidence) without repeating the full calculation. **Writer verification and the [rule contract](VALIDATION.md) are complete locally. Next: AI integration.** Keep outstanding controls and all other work in scope. For extraction regressions: Inspect `extract.py` (read_pdf, source_holds, cache_key, extract), `page_reader.py`, `invoice_layout.py`, `evidence.py`, `rules.py`, `app.py`, `generate.py`, `tests/test_intake.py` and `tests/test_evidence.py`. Write failing tests first. Build new synthetic PDFs with independent layouts and known labels. Avoid branching on filenames, fixture IDs or vendor-specific totals. Keep an untouched evaluation split separate from development fixtures.

| ID | Acceptance evidence |
| --- | --- |
| T005 | Rotate raster-only pages 90, 180 and 270 degrees. Assert correct critical fields and page references after recovery, or explicit review if uncertain. Do not rely only on PDF rotation metadata. |
| T006 | Degrade a scanned amount and identifier. Verify uncertain readings produce a reasoned hold with no allocation. Test both readable OCR and severe degradation. |
| T026 | Parse unambiguous Indian and Western grouping using Decimal, preserve the original string and test sign, scale and malformed separators. Route ambiguous values to review. Never strip punctuation blindly. |
| T100 | Move columns and labels, change totals and remove one mandatory field on a familiar layout. Invalidate stale templates and cached output. Prove fallback or review without guessing. |

For all four, retain source page, raw text, extraction route, warnings and available coordinates. Increment extraction cache version when semantics change. A fallback may resolve an OCR reading but must never clear a conflicting financial or bank-change hold. Verify the reviewer sees the cause and the ledger remains unchanged on failure.

### Scenario matrix — local acceptance evidence

Complete batches in order where practical. Keep a scenario partial if any material behaviour remains unverified. T114 is exercised locally. T116 now passes offline; no partial or planned rows remain. T010/T087/T094 cover the local boundary, not mailbox deployment.

| Batch | ID | Acceptance evidence |
| --- | --- | --- |
| Identity (verified) | T031 | Passed: original vendor or tax identifier required for a unique abbreviation. Name collision, unrelated company, OCR substitution and edited corroborator exercised. |
| Identity (verified) | T032 | Passed: compatible legacy and extended CSV/XLSX, tax token conflict and evidence through recheck. No tax authority lookup. |
| Allocation (verified) | T043 | Passed: explicit PO per item, two orders in one transaction, reversed race, second posting failure, retry, cross-company separation and no partial spend. |
| AI routing (verified offline) | T082 | Passed: field-by-field evidence boundary, OCR floors, explicit reasons, early stop, timeout, bounded fallback and no-key review. See tests/test_routing.py. |
| AI routing (verified offline) | T083 | Passed: document and provider conflicts, supplier identity, exact PO ties, advisory contradiction and locked recheck. No model-only posting. |
| Recovery (verified locally) | T085 | Passed: PostgreSQL 16.2 interrupted after staging the outbox, plus a second crash after commit. Recovered balances, two line postings, one outcome and one pending event independently inspected. |
| Intake (verified locally) | T010 | Passed: Synthetic MIME with two same-named bills and a text part; independent decisions and explicit file failure. Code node exercised offline. |
| Intake (verified locally) | T087 | Passed: Lost acceptance response, parallel retry, same name, reordered mapping, two companies and immutable PDF conflict. No second allocation. |
| Intake (verified locally) | T094 | Passed: Valid, invalid, duplicate and damaged uploads isolated. Playwright verified lost-response retry, narrow viewport and inspection. |
| Operations (verified locally) | T098 | Passed: Distinct scoped supplier numbers; rolling week versus eight baseline weeks. Cold start, exact edges, retry, separate organisations and unchanged approvals. |
| Operations (verified locally) | T110 | Passed: Receipt target plus net and discount cutoffs, offset-aware time, ties, missing dates, open-only order and read-only ledger proof. |
| Operations (verified locally) | T111 | Passed: Verified printed terms, gross basis, Decimal rounding by currency, expiry-inclusive estimates and isolated workspace totals. |
| Operations (verified locally) | T112 | Passed: First expired second, malformed and conflicted terms, zero active totals on expiry, review resolution and no ledger or event drift. |
| Evaluation (offline) | T114 | Passed: independent labels, pinned inputs and controls, 14 new PDFs through the real worker. One lost correct cell, an inappropriate approval or a degraded reader blocks promotion. See [metrics and limits](EVALUATION.md). Provider arms not run. |
| Privacy (verified locally) | T116 | Passed: synthetic markers, captured application logs and SDK request, provider projections and notification replay. Detailed reviewer evidence retained. See [limits](PRIVACY.md). |

### Work beyond the 116 scenarios

1. **Ledger and controls.** Keep the validated writer fence, authoritative register, reconciliation, recovery, duplicate, workspace and maker/checker controls. Do not change read authority without independent provenance and equivalence. Preserve the [decision contract](VALIDATION.md) when adding providers. Broader currency and credit support, adjustment allocation, bank-master integration and managed reviewer limits need separate acceptance; unsupported cases stay held.
2. **AI and retrieval.** Preserve the local CPU and SQL paths plus versioned policy and contract evidence. Independently calibrate provider choices, thresholds and citation relevance on unseen vendor layouts. Verify paid adapters only with specific approval. Extend contract coverage beyond the synthetic examples. Keep scores and quotes out of the financial decision.
3. **Recovery and integrations.** Preserve the [Phase 5 transactional thread, accounting simulation and offline automation smoke](AUTOMATION.md). Exercise an isolated mailbox and deployment-trigger recovery only with approval. Prove failover before promising production recovery. Keep all communications unsent and accounting simulated. Retain broader monitoring and privacy controls.
4. **Operator experience.** Complete role-aware endpoints, traceability of corrections, filters, API errors, accessible side-by-side document evidence, configurable deadlines and reminders, policy replay and exception analytics. Verify two company profiles, keyboard navigation and mobile layout. See the audit table for further acceptance gaps.
5. **Evaluation and release.** Compare generative baseline, Jev hybrid and optimised routing on a fresh common blind split (not the published regression set) with identical financial rules. Report critical-field and PO accuracy, false approvals with denominators, review rate, provider calls, cold/warm latency and measured or explicitly estimated cost. Rehearse clean startup, both browser flows and Compose. Prepare the five-minute demo, four edge cases, limitations and interview notes. Preserve the offline path.

### Verification loop and update contract

Use Python 3.12, Node 24 and Tesseract English. Follow README setup. From the repository root, with a development virtual environment activated, run the relevant tests first, then the full suite.

```bash
unset OPENAI_API_KEY TYPESAFE_API_KEY EMBEDDINGS NOTIFY_URL EXTERNAL_WORKER
unset WORKSPACE_KEY MANAGER_KEY PROOFLINE_ACCESS_FILE TEST_DATABASE_URL DATABASE_URL
unset LANGSMITH_API_KEY LANGCHAIN_API_KEY PROOFLINE_SAFE_TRACING
export LANGSMITH_TRACING=false LANGCHAIN_TRACING_V2=false
python -m pip install -r requirements-dev.txt
python -m pytest -q --junitxml=/tmp/proof-sql.xml
python tests/check_plan.py /tmp/proof-sql.xml
python benchmark.py
python -m evaluation
ruff check *.py migrations evaluation tests
(cd web && npm ci && npm run build)
```

For PostgreSQL use a newly created disposable database ending in `_test`. Fixtures truncate tables. Never point the tests at a personal or shared ledger.

```bash
TEST_DATABASE_URL="${PROOF_DISPOSABLE_TEST_URL:?set a disposable PostgreSQL URL}" python -m pytest -q --junitxml=/tmp/proof-pg.xml
python tests/check_plan.py /tmp/proof-sql.xml /tmp/proof-pg.xml
```

For browser checks run `bash run.sh --demo` on a fresh ledger. From another terminal with the venv active run `BASE_URL=http://127.0.0.1:8000 python tests/browser.py`. Stop the server before `bash run.sh --teams`. Use the printed access-file path with the teams test described below. Never print credentials. Verify the API, worker and persistent ledger together before claiming Compose runtime success.

After each working increment, update docs/test-plan.csv with real fixture names, test node IDs and honest statuses. check_plan.py verifies evidence links, not assertion quality. Inspect the actual assertions. Add a dated progress entry directly below this handoff with tested commit, code changes, run counts, remaining blockers and next task. Keep regression failures visible. The latest dated entry and current code take precedence over the historical baseline. Respect the user's GitHub authorisation and keep the draft unmerged unless asked. Avoid changing unrelated code or overwriting later commits.

---

## 2026-12-28 — Verify the debit without recalculating unchanged orders (R30 v3)

[Verified implementation and scenario evidence](https://github.com/f20230170-sys/proofline/commit/fbfd700bd8a377607e134bdf4eb577d600eab074). This handoff is a documentation-only child. See [the control, rollback notes and timing table](RECONCILIATION.md#transaction-scoped-posting-evidence) and [offline comparison](EVALUATION.md).

- **Business change.** A known discrepancy on a different order does not stop a clean invoice. An unexpected change to an older posting **during** a new approval is different: roll back the whole attempt, including both orders and the notification. Retry must post once. A second check should spend time on the new claim, not recalculate unchanged invoices.
- **Implementation.** The original implementation failed six of the first nine scope fixtures, including an unexpected change to an unrelated allocation. Another fixture caught a coordinated change to order status. The worker now reconciles the entire workspace before spending, rereads all evidence after staging and proves the permitted changes before checking actual debits against verified prior spend. Exact source text can reuse decision fields already decoded for the duplicate check; numeric legacy amounts take the Decimal path. No cached authorisations, migration, change to register authority or narrower writer lock. The manager report remains an independent full calculation. Replay and invoice inspection recognise v1–v3 evidence.
- **Verification.** 14 split-write fault variants, cleanup and retry, independent full comparison, scoping by transaction and organisation, legacy precision, stale decisions, concurrent and disjoint claims, reviewer holds and process recovery. Full local runs: **354 passed on SQLite and 354 on disposable PostgreSQL**, one pytest dependency warning each. Both JUnit reports passed `python tests/check_plan.py`: **116/116** linked scenarios. T072 and T106 now link to stronger fixtures. Ruff checks, formatting of changed Python and web sources, production frontend build and both local Chromium flows passed. Vite still warns about bundle size and dependency directives.
- **Offline checks.** `python benchmark.py`: 16/16 decisions, 0/9 false approvals. The old manifest stopped the changed controls. Parent and proposed trees matched across the four paired cold/warm reader runs before updating the reference fingerprint. `python -m evaluation` v4 passed at 14/14 decisions and PO sets, 131/132 critical cells, 0/8 false approvals in each mode. Removing the total correctly failed at 7/14 decisions (exit 1). No provider calls, external email, payment, deployment or merge. No live-model, new blind split, hosted CI, Compose or fresh Mac result is claimed by this entry.
- **Limits.** `python -m pytest -q -s tests/bench_posting.py (retired)` compared parent and proposal separately on both databases. At 500 lines the median measured section under lock fell from 143.81 to 107.54 ms (SQLite) and 232.05 to 149.65 ms (PostgreSQL). The after-write check was faster throughout, but SQLite total time rose with 20 and 80 earlier approvals. Still two full reads. Not a throughput claim.

### Original writer rehearsal plan — verified above; no lock change

Start with reproducible concurrent same-line, disjoint and reversed split claims on both engines. Record lock wait separately from time under lock and temporary memory as history grows. Verify duplicate, revision and cumulative limits, no cross-workspace effects, no partial spend, one receipt per debit and safe recovery after a worker interruption. Investigate the slower SQLite history cases before altering locks or switching reads. Keep the live register, writer fence and full report in place. Preserve the remaining rules, retrieval, orchestration, release and independent evaluation backlog above.

## 2026-12-28 — Compare order selection before posting (005)

[Verified implementation and scenario evidence](https://github.com/f20230170-sys/proofline/commit/18153449820424a217f8aacb3e6c504125fba099). The following handoff commit only changes this file. [Operator notes and local timing](RECONCILIATION.md#order-selection-005) · [Offline evaluation](EVALUATION.md).

- **Business change.** A bill can now be held even if its proposed debit fits. Example: only the SQL copy shows a second eligible order on a bill without a printed PO. Do not spend against the first match. Preserve earlier review evidence, compare again under lock and never let SQL, a model, or a tolerance replay independently authorise a posting.
- **Implementation.** Test-first: all eight initial cases failed before the observer. Added an index on scoped open-order search, compare locked line sequences, invoice quantities, actual net, capacity and order facts. Detect conflicting alternatives and mismatched allocations before debiting. Reviewer, explicit, inferred, component and split decisions use the live scoped register as authority. Query interruption rolls back. An invalid read switch is rejected. Rehearsed register fallback and return to comparison with the original guard and both writers enabled.
- **Evidence.** Non-contiguous references, ties and unknown products, multiple organisations, price tolerance, competing and disjoint attempts, stale review, source changes after matching, technical retry and a PostgreSQL process outage. First complete runs found one failure per engine: a calendar-clock double could not provide the timer. Separated monotonic timing from invoice dates. Final reruns: **330 passed on SQLite; 330 passed on isolated PostgreSQL**, one pytest/AnyIO warning per engine. Both JUnit reports pass `python tests/check_plan.py` (116/116 linked scenarios, not the whole architecture). Updated T033, T035, T036, T043, T075, T085, T092 and T106. Ruff checks, changed Python formatting, diff check, web Prettier, production build and both packaged-Chromium flows passed locally.
- **Evaluation.** The old check blocked the changed control fingerprint. Compared local reader and missing-total control on parent and proposed trees before moving the manifest to v3. No changed individual observations or thresholds. Cold and warm: 14/14 decisions and PO sets, 131/132 fields, zero false approvals out of eight negatives. Damaged reader blocked at 7/14 decisions. Demo 16/16; zero false approvals among nine negatives. No paid requests, external mail, payments, merge, independent blind evaluation, hosted CI result, Compose runtime or Mac verification claimed here.
- **Limit.** The alternate lookup retrieved one line for a 500-line explicit test. The remaining work under the lock still took about 162 ms SQLite and 252 ms PostgreSQL (local medians before rollback). Not a capacity estimate. No read cutover or narrower fence.

### Next: reduce full-register work without weakening posting evidence

Start with failing fixtures that compare transaction-scoped evidence reuse with the existing pre/post checks. Measure the two passes separately at several history sizes. Preserve missing, modified and unrelated receipt, job, balance and opening detection, manager holds, tenant boundaries, stable lock ordering, disjoint and competing split claims, outage retry and rollback. Do not reuse prior decisions or cache approvals. Keep the existing writer fence and register authority until rollback, provenance and concurrent equivalence are proven separately. Maintain the complete controls, independent evaluation, integration and release backlog above.

## 2026-12-28 — Compare SQL order lines with the current register (004)

[Verified implementation and scenario evidence](https://github.com/f20230170-sys/proofline/commit/b0110b1f507687066fe33a485ce82648162c2f81). Draft PR #1 remained open on its feature branch. This companion commit only changes the handoff. See [upgrade and recovery](RECONCILIATION.md#parallel-order-lines-004) and [the offline suite change](EVALUATION.md).

- **Business result.** A partially used order keeps its actual remaining quantity and net through an upgrade. Drift on any claimed SKU holds the entire invoice, including on manual retry or policy replay, without blocking clean unrelated orders. A failed second debit rolls back both POs, the allocation journal, receipts and outbox. A technical retry can then post once. No automatic repair or model authority.
- **Implementation.** 004 backfills scoped supplier/order headers and per-SKU rows once, keeping old references for journal links and preserving incomplete history. Register replacement and deterministic posting update both representations in one transaction. R30 posting-v2 and the manager report check facts and independent deltas, with remaining SQL amounts visible in Procurement. Matching still reads the existing register. Stop old writers and back up before starting the upgrade. Downgrade rehearsal only removes the derived tables; do not discard drift evidence.
- **Test first.** Fresh and old schema, per-SKU, reordered import, partial and concurrent fixtures failed before 004. A focused run also caught a tolerance replay treating a v2 hold as cleared. Fixed replay and rendering for both control versions. Added independent rollback and retry after a second write or staged mismatch, interrupted backfill with schema rollback, re-upgrade after a split, scoped drift, multi-tenant spend, race and real PostgreSQL outage checks. Every one of the 16 synthetic decisions is compared against both stores and journal-derived capacity on both engines.
- **Exactness.** The internal four-place parser treated a legitimate eight-place product as invalid. A separate boundary fixture exposed rounding of the last product digits under the default Decimal context. Preserve up to 24 integer and eight decimal places for remaining capacity, without widening supplier or import facts. The first full runs (311 passes and two failures each) correctly blocked the changed control fingerprint. Compared both workers and cache arms with the previous GitHub tree before versioning the suite. All frozen case outcomes stayed unchanged; no reference label or threshold changed.
- **Verification.** 315 passed on SQLite and 315 passed on private disposable PostgreSQL 16, with one AnyIO/pytest deprecation warning each. Both final JUnit files passed `python tests/check_plan.py`: 116/116 scenarios, not 116/116 architecture tasks. Expanded T071, T072, T074, T075, T085 and T107; no scenario count inflation. Ruff lint, changed Python formatting, diff check, React formatting, TypeScript/Vite build and both Playwright flows passed locally. The system Chromium launcher lacked its binary; both flows used the local packaged Chromium with new temporary ledgers. Browser coverage includes the SQL balance cell and narrow table view; tamper and interrupted upgrade checks use the backend.
- **Offline only.** Demo 16/16, zero false approvals among nine non-approval cases. Published regression set, cold and warm: 14/14 decisions, 14/14 PO sets, 131/132 critical fields (one date missed), zero false approvals among eight negative cases. Dropped-total control 7/14 and blocked (exit 1). No paid providers, mail, payments or merge. No new independent holdout, production assurance, Compose validation or Mac verification claimed. Check the latest GitHub Actions run separately.

### Next: verify order selection before switching the live read source

Start with failing tests for reordered non-contiguous references, per-company identical keys, unknown or repeated products, split and component claims, stale review and transaction-time catalogue changes. Compare ordered candidate identities, quantities and actual net from indexed SQL keys with current register results on both engines. Include concurrent competing and disjoint attempts, crash/retry and a rehearsed return to the existing read path. Report differences without auto-repair. Keep the current register authoritative and the writer fence until a separate, reversible cutover is justified. Measure the remaining organisation-wide lock cost before relaxing it. Keep the 30 controls, independent evaluation, integrations and release work above in scope.

```bash
python -m pytest -q tests/test_po_lines.py tests/test_ledger.py tests/test_posting_guard.py tests/test_reconciliation.py tests/test_workspaces.py tests/test_outage.py
python -m pytest -q tests/test_evaluation.py
```

## 2026-12-28 — Verify every claimed PO line before approval (R30)

[Tested implementation and matrix](https://github.com/f20230170-sys/proofline/commit/59b85f0742a35026f2e655f79469f530215514c4). Draft PR #1 was open and its branch tree matched the clean checkout before editing. This companion commit is documentation only. See [operator guide, API and limitations](RECONCILIATION.md).

- **Business result.** An amount can fit a stale balance but still spend more than the evidence supports. The old manager report could detect this after the fact. The worker, corrections and reviewer approval now share a writer-transaction check. A one-rupee discrepancy in the second order holds both lines, not a different invoice that uses only the clean order. No AI or manual override. A preflight exception saves review evidence without a posting; a staged-write failure rolls everything back.
- **Implementation.** Recheck the entire bundle before debiting. Resolve locked register references by PO and SKU instead of assuming contiguous ordinals. Compare actual pre-tax spend and quantity independently, including historical decision, allocation and receipt. Persist line-level R30 observations before the transactional result. Check the exact staged deltas and receipts before commit. Failed ledger evidence stays a hold in tolerance replay. Keep existing identity, approval limits, stale decision fencing, retry and correction workflow.
- **Upgrade.** Alembic 003 backfills scoped receipts once, with provenance, without debiting again. Ordinary UPDATE/DELETE of receipts is denied on both engines. Backfill is not historical certification. Complete migrated facts are unverified until a manager matches original CSV/XLSX evidence in Procurement. Scoped confirmations are idempotent and never adjust capacity or decide an invoice; incomplete or otherwise inconsistent lines still require investigation. Make a backup and stop old writers before migration.
- **Regression evidence.** Initial stale and split-order fixtures reproduced wrongful approvals. T043, T073 and T092 now reference the new evidence; older tests still run. Additional cases include both split orders, concurrent claims, a missing earlier register reference, corrected resubmission, drift between review and decision, repeated attempts, actual net rather than ordered price, altered job plus journal plus recorded amount, failed second receipt, exact re-upgrade and workspace-bound permissions. The append-only receipt is not an externally signed log; the manager confirms source facts, not source authenticity.
- **Verification.** Final full suites: **302 passed each** on SQLite and disposable PostgreSQL 16. One AnyIO/pytest deprecation warning per run. Both JUnit reports passed `python tests/check_plan.py`: **116/116** linked scenarios, no new scenario IDs. Ruff lint and changed-file format, diff check, frontend formatting, production TypeScript/Vite build and both Chromium Playwright flows passed locally. Browser tests used temporary local services and a temporary Chromium binary. The teams flow injects an unconfirmed historical report to exercise the conditional action and real invalid upload; both DB suites exercise actual confirmation. Build warnings are not test failures.
- **No change to benchmark labels.** Offline 16/16 synthetic demos with 0/9 false approvals. Published regression corpus, cold and warm: 14/14 decisions, 131/132 critical fields (one missed date), 0/8 false approvals. Dropped-total control: 7/14 decisions and blocked. No new blind sample, hosted CI result for this head, Mac verification, Compose validation, live provider or external message claimed. No payments.
- **Next: normalise PO line storage, in parallel with the current register.** Write failing fresh/legacy, changed register, per-SKU and competing-writer fixtures first. Plan stable org/order/line references, exact decimal facts, migration idempotence and rollback. Compare both representations after each synthetic decision on both engines, including partial and split approvals. Do not change the authoritative read source until parity, drift isolation, exact capacity and recovery are proven. No automatic repairs. Preserve every further milestone in the handoff.

```bash
python -m pytest -q tests/test_posting_guard.py tests/test_reconciliation.py tests/test_workspaces.py tests/test_procurement.py
python -m pytest -q tests/test_ledger.py tests/test_recovery.py tests/test_controls.py tests/test_outage.py
```

## 2026-12-28 — Read-only PO reconciliation after the 116 scenarios

[Verified code and matrix](https://github.com/f20230170-sys/proofline/commit/5754d8e2926877fb80dacbb29ff3d5fd3475954a). This entry is documentation only. Draft PR #1 was verified open on its feature head before editing; the checkout matched the remote tree. Prior T116 push checks subsequently returned success. New hosted checks are separate from the local results below.

- **Why.** A register total can be right while line-level spending authority is wrong. Reconstruct units and net separately, including independent opening usage and the actual approved amount. A five-unit post of INR 5,250 on a ten-unit PO priced at INR 1,000 leaves **5 units and INR 4,750**. No tolerance on the resulting balance comparison. A missing prior use on a legacy PO must not be guessed from the answer being checked.
- **Implementation.** Alembic 002 adds scoped decimal order facts and provenance. Capture them atomically at register import; backfill available original fields only at upgrade. No existing journal or remaining amount rewritten. New [comparison contract and walkthrough](RECONCILIATION.md) joins register position to PO and SKU, rechecks stored approvals against the numeric journal and compares expected with recorded capacity on a consistent read. The manager GET and Procurement breakdown are separate from dashboard polling, decisions and policy simulation. No payment, balance repair or authority change.
- **Test-first.** The new module was missing at first collection. Tested opposing one-rupee shifts, altered prior use, a missing decision posting, malformed register, missing original, wrong journal reference, and simultaneous change to posting and balance despite matching totals. Verified transaction rollback, only read statements during comparison and a committed replacement in the middle of a read without mixing versions. Existing migration checks now upgrade both complete and incomplete legacy ledgers twice, replay after a deliberately changed closing balance and prove no re-baselining. Fresh re-start, two-company policy, multi-PO and concurrent tests remain exercised. Extended T071/T072/T074/T075/T107 in place; no renumbering or new denominator.
- **Observed locally.** 71 focused passes then **285 passes per full suite** on SQLite and disposable PostgreSQL 16, no skips, one AnyIO pytest deprecation warning in each report. Matrix checker confirmed **116/116 passed** on both XML files. Python 3.12, Node 24. Ruff, changed Python formatting, diff check, frontend formatting and production TypeScript/Vite build passed with dependency/chunk warnings. Chromium Playwright demo and teams passed against distinct fresh stores and the final build, including no manager control for a maker, both remaining amounts after the manager signs in, and a 390 px viewport. Used a temporary Chromium shell, not a repository dependency. No Mac, hosted result for this change, Compose or live integration claimed.
- **Control comparison.** Known synthetic run 16/16, no false approvals on nine expected non-approvals. Published T114 cases: 14/14 decisions, 131/132 critical fields, no false approvals amongst eight non-approvals. Deliberate missing-total reader failed the gate (7/14 correct decisions). Pinned rules and labels unchanged. No paid calls, messages or payment actions.

Run the full verification loop above including the two independent XML files, then:

```bash
python -m pytest -q tests/test_reconciliation.py tests/test_ledger.py tests/test_workspaces.py tests/test_procurement.py
ruff check *.py migrations tests evaluation
(cd web && node_modules/.bin/prettier --check src/main.tsx src/style.css && npm run build)
python benchmark.py
python -m evaluation
python -m evaluation --candidate drop-total  # expect exit 1
```

**Next: enforce the reconciliation result at the posting boundary before switching reads.** Start with failing stale and two-PO cases where a ledger changes after document extraction or review. Inside the existing writer transaction check current, independently supported opening facts, immutable history and allocations in scope. Reject neither a legitimate pending correction nor the entire organisation on an unrelated line discrepancy. Route affected claims to review with explicit rule evidence, no allocations, no balance mutation and no bypass on manual retry. Confirm historical baselines with trusted register evidence; never infer them from remaining capacity. Extend per-line controls and journal protection before switching reads. Preserve all original architecture work above.

## 2026-12-28 — Support diagnostics without invoice contents (T116)

[Tested implementation](https://github.com/f20230170-sys/proofline/commit/10e03d96b258daee220d791ea3fd8749d45d58ea). PR #1 open and draft on the same branch at verification. Code and scenario evidence precede this documentation-only handoff. Local execution is separate from hosted CI.

- **Business case.** A support engineer needs to know which checks failed, not the supplier bank memo or reviewer identity. Read the reduced `/trace` body. For amounts, attributions and recorded allocations use private `/evidence` instead. This changes the old trace contract. Job detail still holds the full notes. Both projections share existing workspace checks; no separate help-desk role.
- **Boundary.** Block inherited graph tracing. Export only opt-in summaries of the processing commit, not a later human decision. A sink failure cannot reverse a posting. Return fixed request/worker errors and suppress diagnostic URLs. Reduce queued and replayed notifications to status and event ID. OCR stays local; restrict paid reader inputs to selected labelled scalar facts and matching input to per-request product token aliases. No financial rule changes. [Projection details, adapter trade-offs and limits](PRIVACY.md).
- **Test-first findings.** The original paths exposed invoice evidence, decoder details and exception metadata. New tests pair canary exclusions with retained source and review evidence, including requests rejected before processing. A retry test expected a driver exception to escape; it now checks a generic 500 **and** reuses the first committed receipt. A race test distinguishes the just-committed worker result from a later reviewer action. The grading fixture captures the installed SDK request before transport, not a live destination.
- **Local verification.** Python 3.12. 13 focused privacy tests. **269 passed on SQLite, 269 passed on isolated PostgreSQL**, no skips and one pytest plugin deprecation warning each. Both XML reports checked against all **116 passed** plan rows. Ruff lint and changed-file format, diff check, TypeScript/Vite production build, Chromium demo and two-company Playwright flows passed. System Chromium launcher had no binary and the Playwright download failed; both flows used a temporary Chromium 149 shell from the npm package, not a new app dependency.
- **Financial regression.** Original synthetic cases: 16/16 expected, 0/9 false approvals. Separate T114 local reader passed cold and warm; 14/14 decisions, 6/6 eligible approvals, 0/8 false approvals, 131/132 fields. The dropped-total negative control was blocked (exit 1). These are offline regression sets, not model performance estimates.
- **Limits.** The matrix now has evidence for every row; this is not architecture completion. No live tracing, paid AI, email, Compose, hosted run or fresh Mac check claimed. No tests of remote log retention or gateways. Keep visual fallback on the backlog until crops can be independently minimised and verified. No change to authority, allocation logic, rule versions or T114 labels.

Reproduce with the verification loop above, Pytest XML for both engines and:

```bash
python -m pytest -q tests/test_privacy.py tests/test_batch.py
python benchmark.py
python -m evaluation
python -m evaluation --candidate drop-total  # expect 1
ruff check *.py migrations tests evaluation
(cd web && npm run build)
```

**Next: reconcile the ledger before switching balance reads.** Compare opening quantities and net spend with recorded prior use, posted allocations and current remaining capacity per workspace, PO and SKU. Use decimal arithmetic and test both fresh and legacy databases twice, including drift and repeated upgrades. Prove detection is read-only before any repair or switch. Do not silently rewrite balances or change pinned regression outcomes. Continue the rest of the architecture queue above.

## 2026-12-27 — Holdout and offline promotion decision (T114)

[Fixed inputs and limits](https://github.com/f20230170-sys/proofline/commit/3e190092c77fdb7b507b4d94e5bef9fe7aa9c512) → [verified runner, gate, tests and matrix](https://github.com/f20230170-sys/proofline/commit/f2eb66544aab177291b8219716831a7f5f38f312) → this evidence-only handoff. PR #1 was confirmed open and draft on the matching branch and tree. No main change or merge. Hosted runs for the new tip are separate from this local evidence.

- **Why this matters.** A reader can show zero unsafe approvals simply by sending every invoice to a person. Require both safety and useful throughput. Before the first reader pass, seal the manually labelled supplier PDFs, line-level amounts, decisions, approved register, opening usage and limits. No rule or reader tuning on the split. Preserve the original 16 demos separately. [Method, case meanings and denominators](EVALUATION.md) · [observed report](holdout-run.json).
- **Implementation.** Print 14 new digital supplier PDFs from their own text, replay real submissions, claims, graph executions and transactional decisions in order. Do not share extraction caches between readers or decision history between cache modes. Only synthetic data and disposable ledgers; strip external settings, disable tracing and block outbound worker connections. Pin reference outcomes, control code and policy. JSON results carry missing field names and case IDs, not full readings. The gate fails on any new incorrect cell, link or decision, absolute limit violation, or invalid comparison. It cannot merge, deploy or approve. T114 is passed for the offline release check, not vendor efficacy.
- **Observed.** Local reader: 14/14 decisions, 6/6 eligible approvals, 0/8 false approvals, 7/14 reviews, 14/14 order sets, 131/132 scored cells. H10's bill date remained unread and the case stayed in review. The deliberately broken extraction lost the payable before rules, 7/14 decisions and 0/6 eligible approvals; blocked in both modes. No provider calls. CLI runs use isolated SQLite; the cold worker additionally ran on both actual suite engines. No independent live model trial, external delivery, settlement or billable request. This is now a regression set, not a reusable blind split.
- **Verification.** Test-first import failed on the missing gate. The first cross-engine assertion assumed every observation was rule-coded; fixed the assertion to select stamped failures safely and confirmed the actual duplicate, quantity, closed-order, price, tax and supplier rules. 17 focused tests per engine, then **256 passed on SQLite and 256 on disposable PostgreSQL** with one AnyIO/pytest deprecation warning each. Both JUnit files resolve **115 passed / 1 partial / 0 planned**; this is scenario coverage only. Ruff, production frontend build (nonfatal toolchain warnings), Chromium demo and named reviewer flows passed on fresh ledgers. Offline regression unchanged: 16/16 known, 8 holds, 0 false approvals among 9 expected non-approvals. No container or Mac smoke claimed.

~~~bash
python -m pytest -q tests/test_evaluation.py
python -m pytest -q --junitxml=/tmp/gate-full-sql.xml
TEST_DATABASE_URL="${PROOF_DISPOSABLE_TEST_URL:?fresh disposable PostgreSQL only}" python -m pytest -q --junitxml=/tmp/gate-full-pg.xml
python tests/check_plan.py /tmp/gate-full-sql.xml /tmp/gate-full-pg.xml
python benchmark.py
python -m evaluation
python -m evaluation --candidate drop-total  # expected exit 1; inspect JSON
ruff check *.py migrations tests evaluation
ruff format --check evaluation tests/test_evaluation.py operations.py app.py generate.py intelligence.py tests/test_operations.py tests/test_workspaces.py tests/browser.py
(cd web && npm run build)
~~~

Use the offline setup, disposable database wrapper and separate browser profiles above. The observed CLI timing is not a target. The plan does not measure the whole assignment. Authorised provider comparisons, additional control work, integrations, recovery, release and interview preparation remain in the backlog.

**Next: T116.** Begin with failing canary assertions at the PDF, reviewer note, header, identifier and provider-error boundaries. Capture logs, public responses, fake transport input and trace exports offline. Minimise or redact before export without destroying original reviewer evidence. Keep optional external tracing and notifications off; do not send a synthetic PDF to a live service. Re-run the matrix and update the audit, including the limitations of any offline sink. Maintain comparable financial rules; if controls change, version rather than silently overwrite T114 evidence.

## 2026-12-27 — Supplier history and live review queue (T098 / T110 / T111 / T112)

[Verified application and tests at 0cf3144b](https://github.com/f20230170-sys/proofline/commit/0cf3144b70d2c59cf0929eee1ec8f2d04c9aa107). Continued on draft PR #1 after checking the matching GitHub tree. Both GitHub runs on the prior intake handoff succeeded. Hosted verification of this child is separate.

- **T098.** Count different invoice numbers from the same supplier ID within the company. Use the current receipt and earlier approvals in the trailing seven days. Compare against eight preceding weeks, at least eight historical approvals. The alert shows the observation and threshold and only affects displayed risk. A high-volume supplier stayed approved under the same financial checks and allocation; the other company's identical submission had no history. Cold start, edge timestamps, duplicate attempts, a high normal volume and unrelated suppliers are covered.
- **T110.** Sort the open review queue on the server. Use the first of the original 48-hour receipt target, end of net due day and end of active discount window, with deterministic ties. Fixed-clock tests exercise the overdue transition, 24-hour boundary, missing dates and India midnight regardless of client timezone. An advancing clock never writes an invoice, control, event, allocation or PO balance.
- **T111 / T112.** Removed the fixed 2% client assumption. Read supported printed terms, verify source and eligibility, round on gross per invoice, total per currency and drop estimates on expiry or closure. Check ambiguous data, leap day, altered values, minimum amounts, mixed currency and separate company views. One browser fixture exercises a price hold with alternative printed terms; a potential saving never clears the hold. See [policy and API](AUDIT.md#review-queue-policy) for the assumptions and [synthetic exercise](../README.md#which-review-should-i-open-first).
- **Verification.** Test-first discovery failed on absent operations module. An initial fixture used the wrong unit cost; the real price rule held it, so the test was corrected to use the register price. Full offline runs: **239 passed on SQLite and 239 on disposable PostgreSQL 16.2**, no skips, a pytest plugin deprecation warning each. Both JUnit reports resolve the matrix: **114 passed / 1 partial / 1 planned** of 116. Chromium passed demo and named reviewer scripts against different clean ledgers; checked the amount in inspection and queue at 390 px. Production build passed with existing non-fatal npm/bundler warnings. Ruff passed. Offline known-template regression: **16/16**, 8 reviews, **0 false approvals among 9 non-approvals**. See `docs/local-run.json`. Timings are one local observation, not an SLA.

~~~bash
python -m pytest -q tests/test_operations.py tests/test_workspaces.py::test_frequency_scope tests/test_workspaces.py::test_queue_tenant_totals
python -m pytest -q --junitxml=/tmp/ops-full-sql.xml
TEST_DATABASE_URL="${PROOF_DISPOSABLE_TEST_URL:?fresh disposable PostgreSQL only}" python -m pytest -q --junitxml=/tmp/ops-full-pg.xml
python tests/check_plan.py /tmp/ops-full-sql.xml /tmp/ops-full-pg.xml
python benchmark.py
ruff check *.py migrations tests
ruff format --check operations.py app.py generate.py intelligence.py tests/test_operations.py tests/test_workspaces.py tests/browser.py
(cd web && npm run build)
~~~

Use the offline and browser setup above. No live provider, accounting action, messaging, external scheduler or paid call. No Mac rehearsal or container startup claimed. These are documented demo defaults, not calibrated vendor thresholds or verified contract clauses. No payment or settlement data exists. Reminders, contractual calendar overrides, held-out comparisons and production telemetry remain separate.

**Next:** T114. Create a reproducible, independently labelled, synthetic holdout and explicit promotion guard. Require a deliberately degraded candidate to fail. Report denominators and label offline doubles as such; never substitute known bootstrap samples or a mock score for a held-out provider result. T116 stays partial. Keep the remaining register, controls, model/retrieval, accessibility, deployment and interview deliverables in scope.

## 2026-12-27 — Independent email attachments and manual batches (T010 / T087 / T094)

[Verified application and tests at 2fd82f80](https://github.com/f20230170-sys/proofline/commit/2fd82f80c73d2c525df69977d7b10b1d5c9fdf1a). Draft PR #1, not main. Compared GitHub head and tree before edits. Both hosted runs on the previous handoff completed successfully. Initial focused run: five failures with both delivery routes absent. Baseline UI picked file zero and the IMAP adapter fell back to a different execution ID on retry.

- **Delivery vs invoice identity.** `intake.py` authenticates via the existing router. One persistent request key per workspace, channel, group and part; reuse the same transaction, content digest and worker as single uploads. No schema change. Identical bytes in another slot get their own business checks. Acknowledgement is not a decision. Only existing deterministic posting checks affect balances.
- **Email.** Synthetic MIME, two same-named PDFs and one text part: approval, review, per-part invalid receipt. Real Code node JavaScript and HTTP field mapping tested against the local API. Hash the stable IDs, never fall back to an execution ID. The inactive workflow uses one request per attachment and a credential reference type, not embedded keys. Reversed replay after simulated loss of the first response byte returned original IDs. Covered concurrent retries, changed bytes, partial commit, size limits, missing IDs, access checks and separate ledgers for identical message/part IDs.
- **UI.** True multi-file picker and drop, ordered outcomes, persistent job links and worker status in this tab. On network failure, retry the same key and file sequence. Chromium deliberately lost a response after 202, reused both jobs, isolated invalid content, observed one approval and one duplicate rejection and inspected the first job at 390px. Single upload and register import retain their own contracts.
- **Verification.** Offline environment above, Python 3.12, Node 24, PostgreSQL 16.2 in a temporary private cluster. Ten focused tests per engine. Full runs **228 passed each**, no skips, one pytest plugin deprecation warning per run. Both XML reports verify **110 passed / 1 partial / 5 planned**. Ruff, production build and separate demo and named-workspace Chromium runs passed on fresh ledgers. The build reported non-fatal npm configuration and bundle-size warnings. Known local regression: **16/16**, 8 reviews, **0 false approvals out of 9** expected non-approvals. See `docs/local-run.json`. Not held-out evidence.

~~~bash
python -m pytest -q tests/test_batch.py tests/test_workspaces.py::test_email_scope
python -m pytest -q --junitxml=/tmp/intake-sql.xml
TEST_DATABASE_URL="${PROOF_DISPOSABLE_TEST_URL:?fresh disposable PostgreSQL only}" python -m pytest -q --junitxml=/tmp/intake-pg.xml
python tests/check_plan.py /tmp/intake-sql.xml /tmp/intake-pg.xml
python benchmark.py
ruff check *.py migrations tests
ruff format --check app.py intake.py tests/test_batch.py tests/test_workspaces.py tests/browser.py
(cd web && npm run build)
~~~

Browser scripts: `tests/browser.py` against a fresh local demo; `tests/browser_teams.py` against another SQLite file with demo identities (see setup above). No live mailbox, running n8n server, Docker, real email, real invoice, webhook or paid AI. No verification on the user's Mac yet. Still rehearse workflow import, IMAP trigger, stable slots across mailbox redelivery, HTTP credentials, controlled failures and error reporting in a separate authorised sandbox. A synthetic boundary pass does not prove that deployment.

**Next:** T098, T110–112. Measure supplier invoice frequency in a defined historical window, deadline prioritisation and early-payment eligibility/expiry with a fixed clock. Evidence may inform review order, never bypass a mandatory hold. Preserve remaining architecture, reconciliation work, evaluation and privacy requirements.

## 2026-12-27 — Database interruption and committed outcomes (T085)

[Verified code and three new tests at 0da3b569](https://github.com/f20230170-sys/proofline/commit/0da3b56960586faa58424efd8fd08ff69153109f). Continued on draft PR #1 after both GitHub checks passed for the previous handoff. The next commit records evidence. No email, paid model, payment, external notification, merge or changes to an existing database.

- **Reproduced first:** a forced pre-commit rollback and an immediate PostgreSQL halt both left zero committed allocations but incremented APPROVED once. The counter ran inside `final` before commit. Move it outside the transaction in both `finish` and `review`. Failed review commit followed by successful rejection counts only the latter. A metric failure still cannot reverse a decision. Metrics can undercount on a process exit after commit; consult the durable audit.
- **Real interruption:** the T085 fixture initialises a private cluster in a new temporary directory. It ignores external connection targets, uses generated credentials, loopback only, and verifies the running server's data directory. Trigger immediate shutdown after two line allocations, the APPROVED job update and the outbox row exist inside the open transaction. Confirm new connections fail. Restart the same cluster and read through a separate pool: the last committed job remains RUNNING, both PO balances are untouched and no allocations or messages exist. No automatic financial rejection or premature lease theft.
- **Recovery:** reuse the original request key, advance only the synthetic lease timestamp and reclaim attempt 2 under the existing lock. Replay attempt 1 before and after retry. After commit, stop and restart again and resubmit the identical bytes and key. A fresh reader sees one job, one approval, two numeric allocations of one unit and 50,000 net each, one unchanged pending event ID and 100,000 net total debited. No delivery attempted. No 15-minute sleep, lease length reduction or balancing entry.
- **Run:** use the offline environment above. Local server tools from the installed pgserver package (PostgreSQL 16.2). The restart test always uses its own isolated server, even if the other tests use SQLite or a differently configured PostgreSQL. See README for installation and the skip condition. An initial PostgreSQL harness URL failed the suffix guard because of its query string; the corrected disposable target ends in `_test`. No guard bypassed.

~~~bash
python -m pytest -q tests/test_outage.py tests/test_recovery.py tests/test_evidence.py tests/test_procurement.py
python -m pytest -q --junitxml=/tmp/recover-sql.xml
TEST_DATABASE_URL="${PROOF_DISPOSABLE_TEST_URL:?fresh disposable database only}" python -m pytest -q --junitxml=/tmp/recover-pg.xml
python tests/check_plan.py /tmp/recover-sql.xml /tmp/recover-pg.xml
python benchmark.py
ruff check *.py migrations tests
ruff format --check app.py tests/test_outage.py tests/temporary_pg.py
(cd web && npm run build)
~~~

- **Results:** 63 focused passes per engine. **218 tests passed per suite**, no skips, one pytest plugin warning each. XML plan check **107 passed / 2 partial / 7 planned** of 116. Local known regression 16/16 correct, 8 reviews, zero false approvals among 9 expected non-approvals. Ruff and frontend build passed (existing bundle warning). Local Chromium demo and company switch / independent reviewer scripts passed with fresh ledgers. Not verified on macOS or with Compose here.
- **Limits:** single-server crash before commit and replay after confirmed commit. No replication or actual lost-ack network test. This tests stale job reclamation, not native LangGraph checkpoint recovery. One pending outcome is not exactly-once receiver delivery. Keep idempotent receivers, opening-balance reconciliation, full normalisation and retry budgets on the roadmap.
- **Next:** T010 / T087 / T094. Build local attachment intake that isolates a bad file, deduplicates retries when acceptance times out, distinguishes same-named attachments and fences companies. Then test batch UI outcomes. Use only synthetic payloads and no real mail. Keep invoice privacy T116, controls, AI/retrieval, operations, held-out evaluation and demo work in scope.


## 2026-12-27 — Evidence-based escalation and conflicting advice (T082, T083)

[Verified application and tests at 470af9e2](https://github.com/f20230170-sys/proofline/commit/470af9e2a32c22ddc636b7b17c44dbaf63b91a7e). Draft PR #1 only. Development invoices, a seeded supplier register and offline doubles at the HTTP/reranking boundaries. No provider charges, outbound email, notification delivery or merge.

- **T082.** `routing.py` compares the local reading and each proposal with labelled fields and line positions, not substrings. Decimal equivalents may agree; supplier IDs, reference numbers and SKUs do not fuzzy-match. A missing or weak field, layout warning or failed response costs at most one attempt per enabled stage. A complete, uncontested proposal stops further calls but never clears the human check. If credentials are absent, record the offline reason. Cache identity includes the policy. The trace and Extraction evidence panel show support counts, uncertain fields, stage outcomes and disagreements.
- **Why all required fields?** In `test_labelled_threshold_sweep`, two acceptable readings (including equivalent grouping) stopped after the first double. All twelve labelled perturbations escalated. A count allowing a single unsupported field would stop 10/12, including a subtotal copied into the payable total. These are variants of **one development form**, not model accuracy. Existing OCR floors of 50 for separately checked vendor ID and 75 for other checked fields were boundary-tested, not fitted; a blur flag still holds. Do not tune them to rescue a Mac scan.
- **T083.** Keep original money, identity and item rows. Neither fallback nor an approval note removes a reading conflict. A proposed date is only tentative; the independent comparison recognises a unique digital Bill date, not a delivery date. An unprinted suggestion blocks posting. No synthetic source geometry. Bounded order choices retain their original indices across reranking. Contradiction with the sole exact result, or between advisers, triggers review. A score cannot settle multiple eligible orders. Recheck live order evidence under lock. The ledger tests inspect remaining balances and allocations as well as status.
- **Regression findings.** Tests exposed premature exit on incomplete output, model substitution for source facts, conflating an unrelated date with invoice date, and dependence on candidate sort order. Remaining constraints: no arbitrary-layout solver or calibrated live probability, no live contract or latency evidence, no general page-level grounding for missing values. Readings in conflict require a consistent replacement; uncertain OCR still requires the original. Keep the independent evaluation documents untouched.

**Reproduction** (offline environment above; fresh isolated PostgreSQL 16.2, never an existing database):

~~~bash
python -m pytest -q tests/test_routing.py
python -m pytest -q --junitxml=/tmp/route-sql.xml
TEST_DATABASE_URL="${PROOF_DISPOSABLE_TEST_URL:?disposable database only}" python -m pytest -q --junitxml=/tmp/route-pg.xml
python tests/check_plan.py /tmp/route-sql.xml /tmp/route-pg.xml
python benchmark.py
ruff check *.py migrations tests
ruff format --check app.py extract.py invoice_layout.py rules.py routing.py tests/browser.py tests/test_routing.py
(cd web && npm run build)
~~~

- **Verification:** 22 new routing tests. Python 3.12: **215 passed on SQLite and 215 on PostgreSQL** (one pytest plugin deprecation warning each). Both XML files validated **106 passed / 3 partial / 7 planned**. Offline regression **16/16**, 8 reviews, **0 false approvals out of 9 negative cases**. Ruff and frontend build passed with installed modules (large bundle warning). Local Chromium demo and team scripts passed on separate fresh databases, including the new reading explanation. Initial system launcher had no binary; used the installed headless Chromium via CHROMIUM. Mac, hosted CI, container build and paid integrations are not claimed here.
- **Next:** T085. Stop an isolated disposable PostgreSQL process during a real posting attempt and restore it. From an independent connection inspect status, allocations, balances and outbox, reclaim the same request and verify exactly one result. Keep opening-balance reconciliation, model/provider verification, intake, SLA, monitoring, evaluation and demo work in scope.


## 2026-12-27 — Supplier identity and multi-order posting (T031, T032, T043)

[Verified application, plan and tests at 6b6132b8](https://github.com/f20230170-sys/proofline/commit/6b6132b8bda01f9823f6d7c4921d97adfca824eb). Draft PR #1 only. No merge. The follow-up handoff is documentation only.

- **T031:** resolve within the selected company's register before suggestions and again in the decision transaction. Require an exact first word, ordered tokens and meaningful alphabetic prefixes. Short forms need one unique candidate and an independently printed matching vendor code or tax ID. A reviewer expanding the name or supplying a missing corroborator cannot bypass that check. A resolved supplier key ties abbreviated and full-name submissions to the same duplicate and history checks. Keep the fallback for older records.
- **T032:** optional final tax_id text column; retain the old CSV/XLSX shape. Reject inconsistent, repeated-owner and malformed IDs atomically. Compare raw invoice evidence and current reading with the approved register. Keep contradictions on hold across corrections; do not copy tokens into the decision reason. Evidence remains visible to authorised reviewers. Incremented the extraction cache version. This is opaque synthetic ID matching, not validation with a tax authority.
- **T043:** accept explicit printed references per item rather than selecting a single convenient PO. Each order independently passes supplier, currency, open status, product, quantity and net checks. Reconcile the net against the invoice and evaluate tax and limits once. Recheck locked rows in stable register order; write in PO/SKU order. A rollback removes both allocations and the outbox entry. The invoice detail lists both posted amounts. See README for a two-PDF demo generated outside the benchmark.
- **Regression findings:** initial supplier/split cases exposed unsupported abbreviations, ignored tax evidence and missing cross-order posting. New negative tests then reproduced reviewer reassignment, collapsing a header list, inventing line POs and expanding an uncorroborated short name. Rechecks now use the saved PDF readings. The first held-browser fixture accidentally reused the clean sample's invoice number and hit duplicate review; gave it a distinct business key to exercise the intended control. No known failing test in final runs.

**Verification on the runner** (offline environment as above; a newly initialised PostgreSQL 16.2 instance only):

~~~bash
python -m pytest -q --junitxml=/tmp/prfinal-sql.xml
TEST_DATABASE_URL="${PROOF_DISPOSABLE_TEST_URL:?disposable database only}" python -m pytest -q --junitxml=/tmp/prfinal-pg.xml
python tests/check_plan.py /tmp/prfinal-sql.xml /tmp/prfinal-pg.xml
python benchmark.py
ruff check *.py migrations tests
(cd web && npm run build)
~~~

- Python 3.12: **193 passed on each database** (one pytest plugin deprecation warning each), including 33 procurement cases and an extra company-isolation case. Both XML reports: **104 passed / 3 partial / 9 planned** of 116. Ruff, changed-file formatting and web production build passed with installed modules. Both Chromium/Playwright flows passed on separate fresh SQLite ledgers via local Uvicorn (single and teams). The benchmark matched **16/16**, eight reviews and **0 false approvals among nine expected non-approvals**. These are known synthetic cases, not a held-out comparison. No AI provider or mailbox calls, payments or notification delivery. Mac, Compose runtime and production concurrency remain unverified for this commit.
- **Boundary:** the writer lock is still coarse. Explicit orders only; a conflicting list, missing line reference, repeated PO/SKU target or insufficient order balance routes to review, never partial posting. No pooling across companies, vendors or orders. Opening-balance reconciliation, fully normalised reads, effective dates and the complete 30-control contract remain in the backlog.
- **Next:** T082/T083 offline routing tests: justify thresholds on labelled development evidence, record escalation and failure reasons and prove high model confidence cannot override a supplier conflict. Preserve the untouched evaluation split. Continue the reconciliation work in parallel where independent; do not switch balance reads without repeat migration checks. Keep paid providers and external messages off pending explicit approval.

## 2026-12-27 — Unfamiliar invoice evidence (T005, T006, T026, T100)

[Verified application and tests at 2dfe541a](https://github.com/f20230170-sys/proofline/commit/2dfe541accb00f1caf3ef0bd1842c422ed278033). The follow-up commit is documentation only. Work remains on draft PR #1, not merged. This replaces the **97/116** application baseline above, not the full design.

- The first 21 new cases failed on the prior reader. After implementation, two long rows in the independent development PDFs were clipped and reusing an invoice ID correctly stopped checks at the duplicate rule. Widened the fixture and separated the changed-total case so tax arithmetic is exercised. A moderate-blur control also exposed unclear wording for the invoice number. Fixed the reviewer message. No known failures in the final local runs.
- `page_reader.py`: rasterise at 216 DPI in grayscale, choose among quarter-turns by distinct heading matches, read word boxes and confidence from Tesseract, measure local digit sharpness with OpenCV. Keep the original page orientation for previews; the API maps the selected word back to the uploaded image. Unclear digits, missing fields, uncertain orientation and OCR timeouts require review. Thresholds are heuristics on synthetic examples, not calibrated error probabilities.
- `invoice_layout.py` and `extract.py`: validate comma grouping and decimal precision before conversion; retain raw token, local reading, page, line, method, warnings and available boxes. Bind items by explicit column names or hold. Changed layouts are review-only on intake even when the arithmetic fits. New OCR and parser versions participate in the cache key, and error cases are not cached. A stubbed fallback that supplies the missing date still cannot erase a contradictory gross or a bank-change hold. Test cases check the unchanged PO balances and allocation rows. No model received authorisation rights.
- Reviewers can see OCR correction, warnings, raw/normalised values and item evidence. The preview draws on a temporary PDF, not the original. Regression evidence: `tests/test_unfamiliar.py` (34 cases), `tests/browser.py` and the four new matrix entries. The development PDFs use a separate authoring engine and raster damage. They are **not** held-out labels.

**Checks on this runner:** Python 3.12, Tesseract 5.5.0, SQLite **159 passed** and disposable PostgreSQL 16.2 **159 passed**. One pytest plugin deprecation warning per run. Exact commands after environment cleanup as above:

```bash
python -m pytest -q --junitxml=/tmp/docs-sql.xml
TEST_DATABASE_URL="${PROOF_DISPOSABLE_TEST_URL:?disposable database only}" python -m pytest -q --junitxml=/tmp/docs-pg.xml
python tests/check_plan.py /tmp/docs-sql.xml /tmp/docs-pg.xml
python benchmark.py
ruff check *.py migrations tests
(cd web && npm run build)
```

- Both XML reports: **101 passed / 3 partial / 12 planned** of 116 scenarios. Known offline regression: **16/16**, 8 reviews, **0 false approvals / 9 expected non-approvals**. No model accuracy claim or change to the evaluation split. Ruff, changed-file formatting, TypeScript/Vite production build (installed modules) and both Playwright scripts passed on isolated local demo and team ledgers with Chromium. Browser tests ran directly against Uvicorn. This does not prove Compose startup, a fresh Mac install, live email, paid APIs or broad OCR accuracy.
- **Next**: T031/T032 independent identity corroboration and conflicting synthetic tax IDs, then T043 multiple-PO handling under the existing ledger controls. Keep the full backlog and migration reconciliation notes. Verify historical allocations twice before changing balance reads. No live provider, mailbox, external webhook or payment was used. No claim of unseen-document accuracy; the labelled comparison still has to be built and run.

## Company workspaces and independent review — second local increment

**Verified on this development runner:** Python 3.12, SQLite and disposable
PostgreSQL 16.2 each passed 125 tests, including 11 workspace tests. The runner
reported one pytest plugin deprecation warning per suite. Both JUnit reports
satisfy `python tests/check_plan.py /tmp/proof2-sql.xml /tmp/proof2-pg.xml`.
[116 scenarios](test-plan.csv): 97 passed, 3 partial, 16 planned. A scenario
is not the same as a test function. The sequential offline regression still
matched 16/16, 0 false approvals out of 9 expected non-approvals, 8 reviews.
These are known templates, not an estimate for unseen vendors.

- In the user's existing Mac session 114 tests passed with five warnings, 16/16
  expected decisions, no false approvals, median 6 ms and p95 373 ms. Their
  screenshot shows 08 approved with 5 of 10 units and ₹5,000 left on PO-707.
  No Mac run of this second increment is claimed.
- T106/T107: per-company files, extraction cache, register, jobs, policy, history,
  same request key, allocations and outbox. Worker claims restore their company.
  A 5% price tolerance in one organisation does not change the other one's 2%.
- T108/T109: local individual keys, maker/reviewer/manager permissions, server-side
  gross ceilings, independent maker and editor exclusion, required revision check,
  recorded reviewer/role/limit/action/prior checks and transaction-level recheck.
  The server refuses missing or stale named review revisions. Gross INR authority
  is not the same as the net value allocated. This does not require human review
  for every automatic match. The existing single-user mode keeps its old behaviour.
- Alembic upgrades fresh or complete legacy ledgers on startup. The migration
  test upgrades twice on each engine and checks net/quantity remaining, job
  identity and body, evidence bytes, settings, cache, sent state and a single
  historical allocation. The independent 07 → 08 → 08 regression posts exactly
  five units once; South still has all ten. Use a fresh demo or offline backup.
- Local Ruff, bash syntax, production TypeScript/Vite build (dependency warnings),
  Chromium original demo and Chromium teams smoke test passed. The two browser
  servers use the same port; stop the first fully before starting the next.
  No hosted checks, Docker build, external AI, messages or payment actions claimed.

**Reproduce:** use the commands in the first handoff below with current sources.
Include `unset PROOFLINE_ACCESS_FILE` and `ruff check *.py migrations tests`.
For a separate browser run, start `bash run.sh --teams` on loopback, then in
a new terminal with the venv active, set PROOFLINE_ACCESS_FILE to **the path**
printed by that instance and run `python tests/browser_teams.py`. No key goes
on the command line. That test expects a fresh register and synthetic samples.

**Next:** normalise seeded balances and reconcile the posting journal against
remaining PO amounts before moving reads. Keep the operator-facing SLA and
discount cases T110–T112, redaction, OCR and integration work in the
[original five-day plan and audit](AUDIT.md). The demo still uses scoped JSON,
a coarse writer lock and local key possession rather than managed authentication.
The next run must not treat a recorded review as an immutable external audit log.

## Ledger and review increment — draft, not production

**Mac baseline (user-reported):** original 45 tests passed with five warnings. The local,
sequential 16-PDF run matched every decision, including image OCR. The UI showed 01
approved, 06 rejected and 11 held with PO-101 at zero. No new branch results are
attributed to the Mac. Preserve the existing .venv; the original launch issue was
a broken Node runtime and an incomplete Python environment.

**Branch verification (separate Linux runner):** Python 3.12, Tesseract, Node 24,
SQLite and disposable PostgreSQL 16.2. Both full pytest runs passed 114 cases,
including two independent workers claiming the same limited balance and a correction
submitted after the balance changed. One test-runner deprecation warning per suite.
Ruff passed. The production TypeScript/Vite build completed with dependency directive
warnings. Local Chromium/Playwright passed navigation, text evidence, policy replay,
review, revision and the new upload with a shipping hold. The reviewer can still
ask for clarification or reject it. No paid inference, notifications, mailbox or
payment actions. Offline provider tests use mocks. No Docker or hosted CI result
is implied by these runs.

- Guard each PO line as well as the total. Validate the number of rows actually
  updated; any missed posting aborts the transaction. Clear proposed allocations
  on non-approvals. Tests include the exact 40,000 / 45,000 / 20,000 case from
  AGENTS.md separately from the numbered fixtures.
- Keep immutable source exceptions separate from editable extraction fields.
  Store control identifiers, time, version and comparison values where available.
  Keep prior evidence on review and expose original PDF and trace reads.
- Fence stale worker attempts, resume event streams, allow explicit retry of
  technical failures, retain pending messages on delivery failure and version
  extraction keys. Start the Mac demo with a new ignored ledger, not a database reset.
- [Test plan](test-plan.csv): 93 of 116 scenarios backed by passing assertions on
  both stores, 3 partial, 20 planned. One scenario may require several tests and
  one test may cover multiple scenarios. The 114 pytest cases are not 114 scenarios.
- [Offline results](local-run.json): 16/16 expected outcomes, 0/9 false approvals
  among expected non-approvals, 8/16 routed to review. Known fixtures only. At
  n=16 the nearest-rank p95 is the slowest single case. The OCR case includes
  process startup. Do not compare timings across machines as an SLA.

### Reproduce

Run from the checkout with development dependencies installed, local tracing
and providers disabled and no TEST_DATABASE_URL in the first terminal. Use a new
empty PostgreSQL database **only** for the second suite. The fixtures clear it.

```bash
source .venv/bin/activate
unset OPENAI_API_KEY TYPESAFE_API_KEY EMBEDDINGS NOTIFY_URL EXTERNAL_WORKER
unset WORKSPACE_KEY MANAGER_KEY TEST_DATABASE_URL DATABASE_URL
export LANGSMITH_TRACING=false LANGCHAIN_TRACING_V2=false
python -m pytest -q --junitxml=/tmp/proof-sql.xml
python benchmark.py
ruff check *.py tests
(cd web && npm ci && npm run build)
# Set PROOF_DISPOSABLE_TEST_URL separately; the database name must end in _test.
TEST_DATABASE_URL="${PROOF_DISPOSABLE_TEST_URL:?set a disposable test DB}" python -m pytest -q --junitxml=/tmp/proof-pg.xml
python tests/check_plan.py /tmp/proof-sql.xml /tmp/proof-pg.xml
bash run.sh --demo
# In a second terminal with .venv active and Chromium installed:
BASE_URL=http://127.0.0.1:8000 python tests/browser.py
```

The build runner used an existing compatible Chromium binary via CHROMIUM and
preinstalled dependencies with the pip index disabled for the launch smoke test. The original browser test captures
temporary screenshots; committed screenshots predate this increment.

### Handoff from this earlier increment

The company review proof above is the next increment in the full audit sequence.
Do not treat a synthetic key directory as production access management.

## Original baseline (before this branch)

- 45 pytest cases passed on SQLite and the same 45 on PostgreSQL 16. One test runner deprecation warning. The parallel claim test starts two independent graph runs and asserts exactly one approval. Other checks include malformed fields, inclusive boundaries, retries, imports, corrections and tax.
- Built with Node 24, TypeScript and Vite. Chromium via Playwright exercised sample submission, evidence selection, navigation, simulation, rejection, revision, ambiguous matching and the review queue. Screenshots in this folder show the actual app.
- 16 of 16 expected outcomes on the supplied synthetic sequence, independently repeated in a clean Python environment. This measures regression behaviour on known fixtures, not accuracy on new vendor formats.
- Ruff checks passed. No credentials, third-party calls, publication or outbound email required.

## Standalone demo without sign-in
- Separate offline database, synthetic samples, private browser runs, scoped reset and restricted writes. No credentials or changes to team profiles. See [deployment and stop instructions](PUBLIC-DEMO.md).
- SQLite: five visitor tests plus deployment and private credential checks (14 passed); web TypeScript/Vite production build passed. The broader workspace suite has the same 15 failures on the unmodified parent (demo lock in named worker and legacy pre-migration tests). No claim of full regression success. Docker, Postgres, live HTTPS, browser and EC2 verification remain with the operator. No public server started by this change.

## Public PDF preview · visitor runs and optional Groq

- Added the local invoice picker and batch receipts to anonymous intake. Scoped PDF access, bounded parsing and preview, cross-visitor isolation, repeat delivery, optional projected reader and separate localhost preview. Keep real invoices out of this evaluation. No sign-in or public key. No team profile changes.
- Targeted SQLite test suite passed (85 tests, mocked hosted responses). Ruff on changed Python, shell syntax, production web build and local Chromium single-file and mobile-width two-file submissions passed. Browser used a temporary DB with the deployment URL guard replaced by a fixture. Not a full-suite result; see prior workspace failures. No hosted calls. Docker Compose, real Postgres, Mac Docker Desktop, EC2 and external HTTPS still need operator testing. See [demo runbook](PUBLIC-DEMO.md).

### Local preview · Docker Desktop read-only reader

- Use the shared file-backed secret in the preview rather than an environment secret. Keep the private parent outside Git, avoid passing credentials to builds, recreate the reader after replacement and clean up on down/offline. Nine targeted tests passed (stub CLI, disposable DB, mocked Groq). Real Docker Desktop and live inference not run here.
