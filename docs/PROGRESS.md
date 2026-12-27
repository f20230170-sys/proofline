# Engineering handoff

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
