# Engineering handoff

## Verified in the build environment

- 45 pytest cases passed on SQLite and the same 45 on PostgreSQL 16. One test runner deprecation warning. The parallel claim test starts two independent graph runs and asserts exactly one approval. Other checks include malformed fields, inclusive boundaries, retries, imports, corrections and tax.
- Built with Node 24, TypeScript and Vite. Chromium via Playwright exercised sample submission, evidence selection, navigation, simulation, rejection, revision, ambiguous matching and the review queue. Screenshots in this folder show the actual app.
- 16 of 16 expected outcomes on the supplied synthetic sequence, independently repeated in a clean Python environment. This measures regression behaviour on known fixtures, not accuracy on new vendor formats.
- Ruff checks passed. No credentials, third-party calls, publication or outbound email required.

## Remaining work against the target in AGENTS.md

1. Validate provider responses on a separately labelled, unfamiliar set with approved credentials. Jev and embeddings are advisory. A true three-way model benchmark, calibrated thresholds, real model cost comparison and generalised vendor extraction remain open. No live inference, vector extension, external tracing or model downloads were used in verification.
2. Validate Compose, CI, optional n8n mailbox and webhook in a test environment. The import template is inactive. Scheduled notifications, SLA reminders, accounting integration and deployment are outstanding.
3. Current state persistence uses SQL records with JSON bodies and PDF blobs. The worker reclaims stale jobs and rechecks the ledger on review. The complete normalised schema, migration lineage, native graph checkpointer, fine-grained locks, role accounts, maker-checker and customer isolation remain open. A true failed-job retry interface would improve usability.
4. The demo uses CSS, native controls and server-rendered previews. It uses local rule references for guidance. Full policy-document RAG, historical model evaluation, discount and shipping reconciliation, general multi-PO allocation, expanded bank-change checks and a full access-controlled audit log are outstanding. Complex exceptions need manual resolution. Scanned evidence has page text but no OCR bounding boxes.
5. Extend coverage in test-plan.csv, especially multi-page documents, external failures, tenant isolation, redaction and service recovery. No claim is made that all 116 cases pass. Prepare a recorded demonstration after independently verifying the clean session.
