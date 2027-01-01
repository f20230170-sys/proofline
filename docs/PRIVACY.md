# What can I send to support? (T116)

Send the **body of the support summary**, not a screenshot of the invoice or the
request. A URL, receipt ID, filename, idempotency key or access header can identify
a document even if its contents are hidden. Do not paste headers or keys in tickets.

## Local reads under /api/v1/invoices/{id}

| Reader | Use | Contents |
| --- | --- | --- |
| `/trace` | Diagnose where processing stopped | Status, rule codes and pass flags, historical action categories and their check flags, cache/scan/attempt flags, event count. Unrecognised categories become `unknown`. No free-text details. |
| `/evidence` | Explain the decision at the time it was made | Stored checks, event timeline, posting details, routing and prior decisions with decision-maker information. This is the **former /trace contract**, not a safe export. |
| Detail, `/document`, previews, event stream | Investigate and resolve a hold | Uploaded content, extracted readings, reviewer notes on detail, identity and other business data. Never a support export. |

Both projections read the same stored job. Neither reruns the rules or edits
evidence. The diagnostic boundary is a new object built from a fixed list of
fields, not a list of patterns to remove. Unknown legacy fields stay private.
All reads still use the same workspace controls. **No separate support role**:
a person with invoice access can read the detailed record. Default demo mode
is unauthenticated on loopback. Only use fictional documents.

## Outside the process

Default to `bash run.sh --demo` or `--teams` and run the offline tests without
real credentials. These modes discard external adapter settings.

- **Tracing.** Disable parent and automatic LangGraph tracing around execution:
  intermediate state includes source text and business identifiers. The only
  optional LangSmith export requires both `PROOFLINE_SAFE_TRACING=1` and
  `LANGSMITH_API_KEY`. No generic tracing flag is sufficient. It sends the processing
  outcome from the committed snapshot, extraction flags and check/failure counts,
  a fixed schema, SDK run identity and timing. It excludes prompts, evidence,
  company/worker/invoice IDs, notes and contact data. Not an audit trail:
  an outage can lose a summary without undoing or retrying a posting. Short
  synchronous export timeouts can still delay a worker. Leave this off.
- **Local reading.** Tesseract and optional PP-OCR are local. Opting into
  [NuExtract3](LOCAL_READING.md) gives a **trusted local process** the bounded
  transcript or one complete page image (including identifiers and notes),
  never both. This is not the hosted projection. Loopback only, no network
  proxy or redirects. Disable cloud and debug logs on that daemon. Do not
  enable this on untrusted machines. No automatic downloads or paid fallback.
- **Hosted reading.** Only the selected Groq reader or hosted benchmark with separate approval
  and a key may make one extraction request. It uses at most 32
  whole labelled date, amount, percentage or currency values. Never send a
  rendered page, PDF, full OCR transcript, identity fields or free-form prose.
  An allowlisted total or date is **still commercially sensitive**. Printed
  numbers are not proof of their meaning. Amount-like identifiers under false
  labels are possible. No hosted image path exists. Missing evidence stays
  with the reviewer. Demo modes prevent hosted use even if keys are present.
- **Order suggestions.** Locally select eligible candidates and the five closest
  descriptions. The optional local GLiNER child sees the single product description
  and those descriptions in plaintext over pipes, not the PDF or app secrets.
  Install from a trusted terminal before enabling. The offline settings are not
  an OS sandbox. For optional external Jev only, generate a new token dictionary
  per request. The advisory
  service can observe equality, order and lengths of token sequences, not original
  words or PO/SKU values. Resolve its bounded index in the actual offered order.
  Local matching sees the originals. An alias loses semantic information; test
  quality separately before relying on this route. Advice cannot authorise spend.
- **Notifications.** The optional receiver now gets only a stable `event_id`
  and a status, including on replay of earlier payloads. Use the event ID for
  deduplication, not invoice lookup. Old rows are not purged. No delivery in
  teams mode. Adapter authentication, network routing and timing remain visible
  to the corresponding service. No external delivery was attempted.

## Verification and limits

Run `python -m pytest -q tests/test_privacy.py tests/test_batch.py`. The fixtures
use synthetic markers and fake credentials. Tests check **both** that markers
remain in legitimate evidence and that they are missing from projected outputs.
They intercept the installed SDK at the prepared HTTP request, inject ambient
trace flags, test a reviewer racing the export, and simulate a failed sink after
commit. Model and notification requests are inspected at the HTTP adapter,
not at live services. The partial-batch test checks retry after a generic 500.

Application errors do not repeat submitted validation values or driver exceptions.
Bundled entrypoints suppress access logs. Avoid enabling SQL echo, client debug
logs or host-level automatic instrumentation. Process metrics are not a complete
worker audit. This does not scrub historical records, implement encryption or
retention, prevent linkage through counts or timing, or govern reverse proxies,
host logs, screenshots, third-party SDK changes or remote storage. Before
deployment, review infrastructure logging, access, consent, retention and deletion;
repeat the offline contract on dependency upgrades. No hosted trace, payment,
paid provider call or outbound message is part of this evidence.

### Local retrieval

Apply workspace and supplier filters before encoding. BGE sees local product descriptions,
clauses and queries. GLiNER receives only the bounded product comparison. Do not log the
queries or vectors; treat the vector cache, clauses, digests and revision snapshots as
sensitive. No query embeddings are stored. A content change creates a new scoped key,
not deletion of the old vector. See [retrieval boundaries](RETRIEVAL.md) for retention,
source access, prerequisites and model installation. No embeddings or excerpts enter
the hosted comparison prompt, operational trace or notification channel.
