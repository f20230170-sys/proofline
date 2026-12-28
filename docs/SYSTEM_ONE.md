# When the invoice has no purchase order number

For a missing reference, AP needs to know **which evidence is missing**, not
just which PO looks closest. Proofline compares the item with eligible products
on the same machine. A reviewer can see the model’s attempt, score, elapsed
time, suggestion and the independent exact matches. A suggestion can add a
hold for disagreement; it cannot clear a missing fact, pick between two valid
orders, or spend a balance. Disconnecting every model leaves the rules intact.

## Try it locally (Mac or Linux)

Start in the project root after the normal [setup](../README.md). Use a trusted,
separate Python 3.12 environment **outside** the checkout. This keeps PyTorch
out of the web app, demo installation, Docker image and CI test dependencies.
Allow space for the runtime, cache, memory and ~1.95 GB of weights. The public
download needs Internet access, not an API subscription. No invoice is used at
installation. None of the files under the model environment belong in Git.

```bash
export CPU_ENV="$HOME/.cache/proofline-cpu"
python3.12 -m venv "$CPU_ENV" &&
  "$CPU_ENV/bin/python" -m pip install "torch==2.9.1" "gliner2[local]==2.2.2" "transformers==5.27.1" &&
  "$CPU_ENV/bin/python" -I decide_worker.py --install
```

Continue only after **Verified**. Install development dependencies for the
optional test in the app environment, not the model environment:

```bash
unset OPENAI_API_KEY TYPESAFE_API_KEY EMBEDDINGS NOTIFY_URL TEST_DATABASE_URL
export PROOFLINE_DECIDE_DIR="$CPU_ENV/decide"
.venv/bin/python -m pip install -r requirements-dev.txt
PROOFLINE_VERIFY_DECIDE="$PROOFLINE_DECIDE_DIR" .venv/bin/python -m pytest -qs tests/live_decide.py
bash run.sh --demo
```

Open a fresh demo and run **02**, then **03**. Inspect the extraction path
and PO evidence on the invoice. To disable, stop, `unset PROOFLINE_DECIDE_DIR`
and restart. A later terminal needs both exports again. No keys required.
Use the README Node PATH fix if Homebrew selects another version. The tested
host was Linux CPU, Python 3.12 and CPU PyTorch; not an Apple Silicon or Intel
Mac compatibility claim. On Linux install the CPU wheel from the PyTorch CPU
index first to avoid unneeded accelerator packages. A SOCKS proxy can require
`socksio` in the isolated environment for the installer.

## Checkpoint and runtime

- [Publisher card](https://huggingface.co/fastino/GLiNER2.5-Decide) lists Apache-2.0.
  [Pinned files](https://huggingface.co/fastino/GLiNER2.5-Decide/tree/9d1bfb848cd16d93ee56ccbc59cd92bf0f284d90).
  Review the model and runtime terms before distribution. No weights or third-party
  code are vendored. `decide_worker.py --install` fetches only six files and
  verifies each SHA-256. The child verifies them again on cold start.
- The isolated worker loads `gliner2.AutoExtractor` locally, calls
  `classify_text(..., include_confidence=True)` over a single candidate set
  plus a no-match label, and returns just an index and score. No text generation,
  request-time download or raw description sent to a hosted model. Configure
  only a trusted path: it selects the Python executable as well as the weights.
- One serial worker per app process, two CPU threads. A busy worker waits at most
  two seconds for the lock. After a child failure or a 30-second response timeout
  the child is discarded; wait 60 seconds before reloading. If unavailable, check
  the opt-in test, environment directory and install output. The normal app does
  not need to import PyTorch. Use one app process on memory-constrained machines.

## Routing and evidence

1. **Read locally.** A reliable local result stops. Otherwise the optional
   [Nano](https://developers.openai.com/api/docs/models/gpt-5.4-nano) then
   [Mini](https://developers.openai.com/api/docs/models/gpt-5.4-mini) reader
   can attempt a strict structured response when labelled evidence exists.
   Set `PROOFLINE_READER_BUDGET` to 0, 1 or 2 (invalid disables; default
   2 only with `OPENAI_API_KEY`). This is a stage limit per uncached extraction,
   not a currency cap. Only projected values leave the app, never scan images.
   Stop on source corroboration. Conflicting readings, malformed results,
   refusals or truncation cannot substitute for source evidence. Unresolved
   gaps stay with the reviewer. The cache key covers schema, prompt and chain.
2. **Compare only where useful.** An explicit order, failed identity or source
   hold bypasses this path. For a single implicit item, shortlist up to five
   eligible register lines locally. GLiNER is the first configured adviser.
   Duplicate labels, unsupported input and explicit no-match stop escalation.
   The provisional floor is 0.85, **not** the probability of a valid invoice.
3. **Optional fallback.** Only with `TYPESAFE_API_KEY` outside demo modes:
   if local is disabled, unavailable or below the floor, try one Jev request.
   [TypeSafe API](https://api.typesafe.ai/docs), POST /v1/systemone, model
   alias `jev-latest`, named choice criteria and per-request token aliases.
   Check a complete, normalised score map, winning key, confidence and winning
   score ≥0.85 and gap ≥0.20. Never persist remote free text or provider errors.
   See [exposure limits](PRIVACY.md). No generative PO tie-breaker.
4. **Decide separately.** Compare against the original PO/SKU, not the position
   after any semantic re-sort. Review conflicting advice. An outage or abstention
   gives no extra evidence: deterministic rules can still post a unique exact
   match, never an ambiguous one. R30 rechecks under lock. Only the reading is
   cached; compare against the current register each time.

## Observations, not a benchmark

In a Linux CPU run with the pinned weights and synthetic samples, 02 scored
0.420 and stayed in review with no ledger change. For 03 the model suggested
PO-102 at 0.998; the exact eligible order was independently PO-102, all mandatory
checks passed and one allocation posted. Recorded attempts were 12,591 ms
including startup and 615 ms with the warm worker. Do not extrapolate a
speedup, certainty or accuracy from two examples. Compare fresh suppliers
including similar SKUs and no-match cases before adjusting either cutoff.

`python -m pytest -q tests/test_system_one.py tests/test_routing.py` exercises
offline boundaries, including a confident wrong order and a failed fallback.
The regular suite does not download checkpoints. Paid API paths have **not**
been run live. Permission and a synthetic-data budget are prerequisites for
account/model verification, calibration and the separate held-out comparison.
