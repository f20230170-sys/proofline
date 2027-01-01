# Why this order? Which clause applied?

An AP analyst should be able to reproduce a hold without trusting a model.
The advisory path can surface a missed synonym or flag disagreement. It cannot
supply a PO identifier to the ledger, remove competing exact matches, widen a
tolerance or authorise payment. Quotes are attached **after** posting controls.

## Try it with no credentials

1. Start with the [Mac setup](../README.md). In **Business rules**, search
   **unit price** as of **2026-12-12**. Expand the first result; compare
   AP-01 v1, page 1, section 4 and the quote against the original edition.
2. Run synthetic sample **02**. No exact product identifier: review, R10 and a
   purchase-order citation. No allocation. Compare the fuzzy scores (and cosine
   if enabled) with the original. Run **03**; only PO-102 matches exactly,
   and all normal controls still apply. Run **07** to see R16. A citation is
   not evidence that a supplier has earned an exception.
3. Search with a different date or supplier. Access uses the signed-in workspace.
   On inspection, the evidence is the **decision snapshot**, not today's search
   result. A corrected/rechecked decision can have new quotes; its review
   history retains the earlier evidence. Viewing a source never re-runs checks.

### Optional local BGE

The [BAAI model card](https://huggingface.co/BAAI/bge-small-en-v1.5)
specifies MIT, English, 384 dimensions, 512 tokens and Sentence Transformers.
See the [pinned release](https://huggingface.co/BAAI/bge-small-en-v1.5/tree/5c38ec7c405ec4b44b94cc5a9bb96e735b38267a).
Use only the verified safetensors and tokenizer/config files. Keep the model,
cache and the original licence notice outside Git. Model licence is distinct
from dependency licences. The model is for retrieval, not reading PDF images.

From the checkout, leave your existing [GLiNER installation](SYSTEM_ONE.md)
alone. Use a separate **trusted** venv outside the repo for BGE; no API token.
Public downloads during installation only. Do not proceed if verification fails.

~~~bash
export BGE_ENV="$HOME/.cache/proofline-bge"
python3.12 -m venv "$BGE_ENV" &&
  "$BGE_ENV/bin/python" -m pip install "torch==2.9.1" "sentence-transformers==5.4.1" "transformers==5.27.1" &&
  "$BGE_ENV/bin/python" -I bge_worker.py --install
~~~

After **Verified**, in the shell that starts the worker:

~~~bash
export PROOFLINE_BGE_DIR="$BGE_ENV/bge" EMBEDDINGS=1
# Point to the existing Decide folder only if installed; see SYSTEM_ONE.md.
export PROOFLINE_DECIDE_DIR="$HOME/.cache/proofline-cpu/decide"
bash run.sh --demo
~~~

The opt-in switches are per process. Restart without EMBEDDINGS to disable
BGE. The demo still unsets hosted provider keys, tracing and notifications.
For native CPU use the API and worker on the host. The [local deployment profiles](DEPLOYMENT.md) isolate CPU packages in a separate venv in the two AI image builds and mount the verified folders read-only. No image build downloads weights. Verify Linux CPU, Apple silicon and Compose separately.

**Operator checks.** The PO trace reports fuzzy, local-cosine or pgvector.
Explicit orders bypass product advice. Search also reports the actual backend.
A missing model, invalid vector or timeout falls back to lexical/fuzzy evidence,
never a positive model result. Verify hashes, environment paths and that
the sibling bin/python exists. The isolated interpreter runs offline without
inherited secrets. One serial subprocess per app process, batches of 48,
four seconds for its lock, 40 seconds per response. Cold loads add latency;
size the lease and test queue pressure before service deployment. No embeddings
or policy text go to external providers. Keep SQL debug logs off.

### PostgreSQL

Use the pgvector image in compose.yaml (new volumes run migrations/enable_vector.sql)
or have an administrator enable vector **before** first startup/upgrade to
006 in the target schema. Tested pgvector 0.8.1. Do not give the API extension
installation privileges. For synthetic integration tests use only a disposable
database ending in _test. Never run the test harness against a shared DB.

~~~sql
CREATE EXTENSION IF NOT EXISTS vector;
-- After the application migration:
SELECT to_regclass('retrieval_vectors'), extversion FROM pg_extension WHERE extname='vector';
SELECT corpus, vector_dims(embedding), count(*) FROM retrieval_vectors
 GROUP BY corpus, vector_dims(embedding);
~~~

Revision 006 installs the cache and cosine HNSW index only when the vector type
is visible. Plain PostgreSQL and SQLite use the same BGE encoder and an in-memory
normalised dot product. If 006 already ran without vector, plan a separate DBA
migration using the table and index DDL in 006 or create a **fresh disposable**
database with vector enabled first. Do not roll back or delete the ledger to
change retrieval modes. See [pgvector](https://github.com/pgvector/pgvector).

SQL stores reference embeddings keyed by organisation, corpus, model revision
and SHA-256 of the precise passage. Eligibility is recomputed on every request;
cache membership never grants access. Cosine search uses only these keys.
If a filtered approximate scan returns too few rows, repeat with exact ordering.
Never store query embeddings or invoice content in this index. Treat vectors
and snapshots as sensitive; obsolete fingerprints may persist until purged by
a controlled retention process. This is not a throughput guarantee.

## Matching and authority

- Printed PO references still take the explicit SQL/check path. For missing
  references intersect the live register with company-scoped SQL order lines.
  Require resolved approved supplier, same currency, open state and positive
  remaining quantity. Optional register columns **valid_from,valid_until** go
  together after the sample header and before optional tax_id. ISO dates use
  [start, end). If absent there is no extra window. An outside-window printed
  or inferred PO fails R11. Never hide an identity tie by narrowing the pool.
- Score the full eligible vocabulary with RapidFuzz and optional BGE. Rank by
  reciprocal ranks (constant 60, ties share rank, stable PO/SKU identity).
  Exact SKU/normalised description evidence comes first. Preserve one slot
  for a unique semantic leader ≥0.70 that fuzzy sorting would omit, without
  evicting an exact candidate. At most five go to an enabled GLiNER, one line
  only. Its choice promotes within a tier. Jev is optional under the existing
  [disclosure boundary](SYSTEM_ONE.md); hosted trials require approval.
- A unique BGE leader ≥0.70 with margin ≥0.04 may record a suggestion. These
  are provisional flags, **not calibrated probabilities**. A clear conflict can
  add a hold; low confidence is not a vote. An exact tie, different model
  number, stale register, exhausted balance or failed identity stays blocked.
  All 30 structured results and locked revalidation still govern posting.

## Publishing and source verification

Use the existing workspace authentication on /api/v1. A manager may POST
/policies with reviewed, page-tagged JSON, not an arbitrary URL, a PDF or
model-generated instructions. Example synthetic contract for the demo register:

~~~json
{
  "document":"SUP-7", "version":1, "kind":"contract", "vendor":"V007",
  "title":"Synthetic supplier terms", "starts":"2025-01-01", "ends":"2027-01-01",
  "pages":[{"page":8,"section":"4.7 Pricing","rule":"R16",
    "passage":"Compare the unit price with the signed schedule. Request a corrected invoice."}]
}
~~~

Use kind policy and omit vendor for workspace-wide material. Pages link to
known R01–R30 controls. The server splits at page/section boundaries and into
parts of at most 680 characters. A document's next edition needs the next integer,
the same scope and a later start. The start is inclusive; expiry and supersession
are exclusive. Superseded clauses do not revive if a later edition expires.
Dates are the original or corrected invoice date, not the upload clock.
Undated invoices get no invented effective date. Unverified supplier identity
cannot supply contract evidence. AP-01 is a synthetic starter, not legal advice.

- POST /policies/search with {"question":"unit price","as_of":"2026-12-12","vendor":"V007","rule":"R16"}.
  Vendor and rule are optional. The backend filters editions **before**
  embedding, then combines token-set overlap (45%) and cosine (55%) when
  available. Search quotes up to five clauses with lexical ≥0.46 or cosine
  ≥0.64. An empty answer is valid. Weights are provisional. Extractive RAG
  generates the answer from cited passages, not free-form recommendations.
- Inspect /invoices/{id}/evidence for policy_evidence. Each failed control
  gets at most one matching policy and one applicable contract excerpt,
  or an explicit gap. No retrieval from another rule, company or vendor.
  A correction inside the writer fence uses fresh lexical citations only.
  No financial check reads prose or thresholds from this store.
- GET /policies/{document}/{version} returns the immutable application edition
  with page/section, author, chunks and canonical JSON digest. Check the digest
  and excerpt against the recorded citation. This identifies the submitted
  edition, not a digital signature or independent verification of page numbers.
  Content remains untrusted plain text, never executable tools or model instructions.
  No PDF OCR ingestion for contracts is claimed; the manager supplies page evidence.

## Reproduction

~~~bash
.venv/bin/python -m pytest -q tests/test_retrieval.py
PROOFLINE_VERIFY_DECIDE="$PROOFLINE_DECIDE_DIR" PROOFLINE_VERIFY_BGE="$PROOFLINE_BGE_DIR" \
  .venv/bin/python -m pytest -qs tests/live_retrieval.py
~~~

The second command is opt-in and requires both verified checkpoints. Repeat
with TEST_DATABASE_URL pointing to a fresh disposable pgvector database.
The live test requires actual reported backends, not the lexical fallback.
See [evaluation notes](EVALUATION.md) for the distinction between a smoke
test, an offline regression and the future unseen-vendor comparison.
