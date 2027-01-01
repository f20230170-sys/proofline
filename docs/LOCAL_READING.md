# Phase 5.5 — local invoice reading

**Why this exists.** AP needs to know when a value is actually printed, not how many
models repeated it. A complete deterministic reading makes zero generative calls.
An uncertain reading can buy at most one proposal; it never buys permission to post.
Successful corroboration, disagreement, a timeout and malformed JSON all leave a
model-assisted invoice in review. Missing evidence still needs independent resolution.

## Groq

For a separate opt-in container setup, see [Groq on Docker](DEPLOYMENT.md#groq-on-docker).
The three local-only profiles do not accept hosted keys.

For an opt-in hosted **text** reader instead of local NuExtract, use the normal
PostgreSQL startup, not the isolated demo flags or local-only Compose profiles.
Use synthetic files only. Select a dedicated ledger, not a production database.
In an interactive Bash terminal, with the backend dependencies installed:

```bash
export PROOFLINE_READER=groq PROOFLINE_READER_BUDGET=1
read -rs -p "Groq API key: " GROQ_API_KEY; echo
export GROQ_API_KEY
bash run.sh
```

Alternatively supply those variables to the backend and worker through the host's
secret settings. Never use a browser variable or commit a key. A .env file is not
automatically loaded by run.sh. On shutdown, unset GROQ_API_KEY and PROOFLINE_READER.
A key alone will not enable the reader. No NuExtract or Ollama service is needed in
this mode. A missing key leaves only the normal local PDF and OCR checks active.

An uncertain reading with eligible evidence can make one request to the fixed Groq
chat endpoint for `openai/gpt-oss-20b` using strict JSON Schema. Projection is capped
at 32 labelled dates, currency codes, percentages or amounts. No PDF, page pixels,
vendor names, identifiers, bank details or free text are intentionally forwarded.
Even projected values can be sensitive. Review the [privacy boundary](PRIVACY.md)
before enabling. Usage can be rate-limited or billable; there is no automatic switch
to another provider. The UI reports token usage if available, not an assumed bill.

A timeout, quota error, malformed output or conflicting suggestion leaves the invoice
for review. Suggestions cannot approve, consume PO balance or bypass evidence checks.
A successful suggestion is still subject to the same human review. GLiNER remains
separate, advisory only. For a keyless contract check run
`python -m pytest tests/test_groq.py` against a disposable test ledger.

## Select one reader, not a sequence

Use a native checkout. Defaults are Tesseract and no generative model. Start with
synthetic data. These are process settings, not upload parameters; restart the worker
after changing them. **An API key alone no longer enables hosted extraction.**

| PROOFLINE_READER | What the selected reader receives |
|---|---|
| off (default) | Nothing. Templates and local OCR still work. |
| nuextract3 | Local Ollama only: bounded digital or OCR text including supplier information. No preview. |
| nuextract3-image | Local Ollama only: one upright RGB PNG of the whole page. No transcript or other attachment. |
| groq | Groq GPT-OSS 20B; one hosted request using only the allowlisted printed values below. |
| nano or mini | Separate opt-in hosted benchmark arms. One projected request to the existing structured GPT adapter; needs an approved key and expense. Not a local fallback. |

`PROOFLINE_READER_BUDGET=0` disables every arm. 1 is the default, legacy 2 is clamped
to **one** and invalid settings fail closed. A single **uncached extraction attempt**
is the unit, not all future resubmissions. A committed extraction can be resumed
without re-reading. A crash before committing it or a new explicit attempt can incur
another call. This is not exactly-once inference or an account-wide spend limit.
One non-generative OCR pass can involve multiple orientation attempts. PO advice
(GLiNER or optional Jev), BGE retrieval, policy citations, workflow recovery and
notification delivery are independent operations, not additional invoice generators.

## Run offline on synthetic documents

Use Python 3.12 in the project root. Tesseract with English data stays the default.
Optional CPU mobile OCR uses a **separate venv** to isolate NumPy, ONNX Runtime and
OpenCV from the main app, GLiNER and BGE. No global pip changes:

```bash
python3.12 -m venv .venv-ocr
.venv-ocr/bin/python -m pip install -r requirements-ocr.txt
.venv-ocr/bin/python -m pip check
PYTHONPATH=.:tests .venv/bin/python tests/live_readers.py mobile
```

The [RapidOCR wheel](https://pypi.org/project/rapidocr-onnxruntime/1.4.4/) bundles
[PP-OCRv4](https://www.paddleocr.ai/main/en/version2.x/ppocr/model_list.html)
mobile detection and recognition ONNX weights (ch_PP-OCRv4_det_infer and
ch_PP-OCRv4_rec_infer). Not PaddleOCR-VL, not an unverified PP-OCRv5 port.
The child reads one bounded page from a pipe. The classifier is disabled because
the existing orientation sweep maps evidence back to the upload. The child has
a 25 s maximum within the shared 55 s OCR deadline. It gets a restricted
environment, not application keys. Process isolation is not a system sandbox.
Mobile region scores are not calibrated word probabilities. **All mobile scans
must be verified**, even at high region confidence. Missing weights, an unavailable
interpreter, broken output or an invalid backend leave the scan unresolved;
no silent switch to another OCR engine.

For the generative arms, review the [NuMind model card and license](https://huggingface.co/numind/NuExtract3)
and [Ollama package](https://ollama.com/numind/nuextract3). Use a current native
Ollama with template-role and vision support. No provider key or paid API is
needed. The first pull downloads several GB; Proofline never pulls anything.
Do not start a second service on the same port.

```bash
# Shell 1, only if an isolated local service isn't already running
OLLAMA_NO_CLOUD=1 OLLAMA_HOST=127.0.0.1:11434 ollama serve
```
```bash
# Shell 2; only the explicit pull needs the registry
export OLLAMA_HOST=127.0.0.1:11434
ollama pull numind/nuextract3:Q4_K_M
ollama show numind/nuextract3:Q4_K_M
PYTHONPATH=.:tests .venv/bin/python tests/live_readers.py ollama
# Pick one, e.g. local text + optional mobile. No cloud credentials.
PROOFLINE_READER=nuextract3 PROOFLINE_OCR=mobile bash run.sh --demo
```

Use `PROOFLINE_READER=nuextract3-image` **instead**, not as a second stage, for
a difficult single-page document. Enable only on a trusted machine; even a local
reader sees sensitive data. `bash run.sh --demo` without those variables is the
original offline path; unset both variables to return to it. Avoid a shared
Ollama, request-body logging, proxying, tunnels or a cloud model alias. The fixed
IPv4 loopback is the process host: a Compose container does **not** see the Mac
daemon there. [Recommended and evaluation](DEPLOYMENT.md) instead share the worker's network namespace with a private Ollama service. Only evaluation adds the optional OCR environment. The native commands here still use the host service. No Mac/GPU speed or wheel compatibility claim. If an optional install fails, keep Tesseract and off.

For reproducible service RSS on Linux, use a dedicated server with no other
clients. Stop the first service, keep its model directory and start the probe
in the same shell as the server. This requires ps (procps).

~~~bash
(
  set -eu
  export OLLAMA_NO_CLOUD=1 OLLAMA_HOST=127.0.0.1:11434
  export OLLAMA_NUM_PARALLEL=1 OLLAMA_KEEP_ALIVE=3m OLLAMA_CONTEXT_LENGTH=4096
  ollama serve >/dev/null 2>&1 & service=$!
  trap 'kill "$service" 2>/dev/null || :; wait "$service" 2>/dev/null || :' EXIT
  curl --retry 10 --retry-connrefused --retry-delay 1 -fsS http://127.0.0.1:11434/api/version
  kill -0 "$service"
  PROOFLINE_PROBE_PID=$service PYTHONPATH=.:tests .venv/bin/python tests/live_readers.py ollama
)
~~~

## Evidence, privacy and correctness

1. Classify each page and preserve printed source, original geometry and flags.
   Deterministic source coverage gates inference. Complete fields with document
   warnings need a person, not another generation. Source holds, duplicate checks,
   OCR doubts and multi-page review survive. Never use an order to repair a read.
2. Text: skip empty, truncated or >2,000 UTF-8 bytes; image: only one page,
   0.95 MP target, bounded sides and encoded size. The direct request substitutes
   pixels **for** model input text, not for independent PDF/OCR evidence. It does
   not turn a guessed amount into a source. Only the explicitly selected hosted readers use
   the existing printed-value projection; never send it pixels or full text.
3. Fixed tag and native /api/chat on 127.0.0.1:11434, no inherited HTTP proxies
   or redirects. One template message (printed labels and typed rows) and one
   user message. Temperature zero, non-streaming, thinking off, 4,096 context
   and 1,536 new tokens. Two-second connect and 115-second I/O timeouts, not a
   whole-job SLA. Verify model, completion and role; reject duplicate fields,
   unexpected keys, inconsistent shapes, >100 rows and replies >64 KiB. Require
   structured strings/null, no tools or markdown salvage. Invalid output cannot
   trigger a cloud request. Review the route, not just an HTTP 200.
4. Only a tentative date can enter an otherwise empty date field. Source
   conflicts exclude it; unsupported dates stay flagged. Printed identity,
   money and items remain authoritative. No proposed field becomes printed
   evidence. The same deterministic rules, reviewer obligations, transactional
   rechecks and ledger control the result. No model-assisted reading or hold is reused from the clean extraction cache.
   OCR mode, provider arm, tag, template, versions and policy partition the
   extraction cache. Restart and revalidate after changing runtime artifacts;
   the tag is not a guarantee of immutable weights.
5. Do not store temporary model inputs, raw responses, prompts or free-text
   error bodies in the call log. It contains a fixed arm/tag, time, status and
   allowlisted numeric counters. A date suggestion, original evidence and the
   original PDF are still sensitive, access-controlled business records.

## Actual compatibility probe, not a promotion benchmark

Synthetic development forms, Linux x86-64 CPU, Python 3.12.16. One observation
per path. Wall clock covers document extraction including the reader, not
queueing, loading the web app, reviewer time or posting. No provider fees incurred;
local compute is not free. Linux Ollama 0.40.26 reported 4.2B parameters
(Q4_K_M, GGUF with vision projector). A fresh service with cloud disabled, model
already on disk; the second arm reused the loaded model.

| Input | Actual reader | Generations | Wall | Result |
|---|---|---:|---:|---|
| Complete digital control | NuExtract configured but bypassed | 0 | 9 ms | Local evidence complete |
| Alternate printed date, text | NuExtract3, cold | 1 | 27,030 ms | Correct tentative date, review |
| Same PDF rendered to pixels | NuExtract3, warm | 1 | 41,249 ms | Correct tentative date, review |
| Independent synthetic scan | PP-OCRv4 mobile, no generation | 0 | 4,067 ms | Correct number and total; line fields unsupported, review |

Both generative routes repeated the header PO as an unsupported line PO.
Evidence checks caught that distinction. The image was rendered from the dated
PDF, **not** a new supplier test or a proof of accuracy on blurry scans.
An early raw-key template confused vendor name and ID; the integrated native
template uses printed labels. Do not infer an accuracy or speed comparison from
one cold and one warm read.

On a dedicated service, `PROOFLINE_PROBE_PID` set to the Ollama server PID
enabled 150 ms sampling of summed server and direct-child RSS: peak
4,128,620 KiB (~3.94 GiB). Shared pages can be counted twice; not VRAM, model
file size, app memory or a hardware minimum. The separate mobile-only process
reported peak child RSS of 638,704 KiB (~624 MiB), including interpreter startup.
The opt-in probes print counters and field match flags, not invoice content.
Synthetic transport tests run in the ordinary suite with no runtime, service,
weights or API keys needed. No hosted-provider accuracy, pricing or performance
comparison is claimed; reserve a fresh labelled split and explicit budget for Phase 7.

## Mac scan check

Stop older workers before starting the updated demo. At the checkout root run
`bash run.sh --check`. No active server, API key or model is required. It uses
a temporary SQLite ledger, not your .demo folder. It checks the built React
assets, API, worker, scan 09, two low-confidence holds, blur and a posting race.
If a scan fails, share just the printed versions, synthetic **09 vendor** and
**09** status lines plus the failing test name. No .env, keys or real invoices.

A single full-page low-resolution raster without a text layer (108–150 DPI,
axis aligned, at most nine million enlarged pixels) is doubled by exact linear
interpolation. Sample 09 goes from 144 to 288 DPI. Apply one page-wide Otsu
ink/paper split to this enlarged Tesseract input only. Measure local blur on
the original grayscale raster in the same coordinate frame, never on binary
edges. The 216 DPI fallback, mobile path and financial checks are unchanged.
The new cache key is for new extractions; historical decisions are not rewritten.
Thresholding may lose pale strokes and different native OCR builds can still
disagree. Do not choose a render by its confidence, a known ID or the desired
outcome. Low confidence or blur still requires source review.

If the engine cannot start, confirm `tesseract --list-langs` includes eng.
A working Tesseract binary is not enough if a stale TESSDATA_PREFIX points it
at the wrong language folder. Try `(unset TESSDATA_PREFIX; bash run.sh --check)`
only when that variable is stale. No permanent PATH or profile edits required.
