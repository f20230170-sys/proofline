# Engineering handoff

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

### Next handoff

See [the requirement audit and five-day sequence](AUDIT.md). Start with
organisation-scoped migrations, allocations and independent reviewer identity;
prove isolation with T106–T109 before claiming maker-checker enforcement.
Keep all unseen-vendor and integration checks separate from the local benchmark.

## Original baseline (before this branch)

- 45 pytest cases passed on SQLite and the same 45 on PostgreSQL 16. One test runner deprecation warning. The parallel claim test starts two independent graph runs and asserts exactly one approval. Other checks include malformed fields, inclusive boundaries, retries, imports, corrections and tax.
- Built with Node 24, TypeScript and Vite. Chromium via Playwright exercised sample submission, evidence selection, navigation, simulation, rejection, revision, ambiguous matching and the review queue. Screenshots in this folder show the actual app.
- 16 of 16 expected outcomes on the supplied synthetic sequence, independently repeated in a clean Python environment. This measures regression behaviour on known fixtures, not accuracy on new vendor formats.
- Ruff checks passed. No credentials, third-party calls, publication or outbound email required.
