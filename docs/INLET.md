# Inlet v2 · What did a second reader buy?

**Use rules first.** On these 16 invoices, selective reading cut 15 of 16 generations and 8 of 16 review referrals compared with always requesting a proposal. It did **not** improve decisions or retained fields over the rules-only control. The control was faster. Don't promote a reader or claim ROI from this comparison.

![Metrics on Inlet with the direct reader selected](screens/inlet.webp)

## One local measurement per architecture

| Architecture | Exact decisions | Correct approvals / 9 eligible | False approvals / 7 ineligible | Review | Fields | PO sets | Generations | Tokens | Median | P95 | Total |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Rules + Tesseract | 13/16 | 7 | 0 | 8 | 144/144 | 16/16 | 0 | 0 | 24 ms | 357 ms | 1.14 s |
| Hybrid + Tesseract | 13/16 | 7 | 0 | 8 | 144/144 | 16/16 | 1 | 533 | 157 ms | 22.77 s | 41.46 s |
| Hybrid + PP-OCR | 11/16 | 5 | 0 | 10 | 140/144 | 15/16 | 2 | 1,084 | 170 ms | 18.53 s | 50.82 s |
| NuExtract every time | 5/16 | 0 | 0 | 16 | 141/144 | 16/16 | 16 | 8,837 | 17.86 s | 19.28 s | 278.36 s |

Direct scores the raw model proposal for fields, not the retained 144/144 fields. All decisions run through deterministic source, PO and ledger checks. Its zero false approvals came with **no approvals at all**. Nine source cells per invoice include missing values; extra claims count separately. A matching PO set can be empty for a blocked case. Open Metrics → Architecture comparison, select the architecture, then Inspect outcomes and exceptions → Decision mismatches only. The earlier [Marlin comparison](MARLIN.md) remains selectable, not pooled.

### What the exceptions mean

- The rules-only and Tesseract hybrid both held I1 and I4 at R01 even with all nine scored cells correct. I9 is a reissue of I1. Because I1 was not approved, R08/R29 kept I9 in review instead of rejecting it as the answer key expected. These are **linked outcomes**, not three independent supplier failures. I15, a reissue of an approved original, was rejected.
- Only I5 used NuExtract on the Tesseract hybrid. A model response does not supply a missing date with trustworthy source evidence. I2, I3 and I8 used local semantic order retrieval instead. The ambiguous I3 stayed in review. Model advice cannot select a payable order on its own.
- The mobile hybrid additionally held both raster scans, I6 and I14. Two pages cannot establish general OCR quality. Direct required source agreement on all 16 invoices. Its 16 reviews matched only the five intended review decisions.
- The [paired cache run](../web/src/data/inlet-cache.json) reused 10/16 eligible readings across two clean ledgers. Decisions and retained data matched on all 16; cached extraction never replaces a ledger check. This is separate from the four uncached arms.

### Reproduce or challenge this result

The [synthetic invoices](../comparison/inlet/invoices.txt), [orders](../comparison/inlet/orders.csv) and [labels](../comparison/inlet/gold.csv) were fixed before measuring this set. Five suppliers, eight orders, 16 unique inputs, 14 text and two 216 dpi image-only PDFs. No tuning of extraction, thresholds, identity checks or financial rules. This supersedes an interrupted experiment whose records were not retained. New layouts and labels are project-authored, not independently blind or representative of deployment. The set is now visible; use a different sealed set for future promotion claims. The original Marlin set, 100 teaching submissions and [Quay gate](EVALUATION.md) remain independent.

Use a separate development shell from the repository root. The first two measurements require only the installed core dependencies and Tesseract. The third requires [the local models](LOCAL_READING.md), isolated PP-OCR, GLiNER and BGE, and loopback Ollama as in [Marlin](MARLIN.md#run-locally).

```sh
source .venv/bin/activate
python -m comparison --suite inlet > /tmp/inlet-control.json
python -m comparison.cache --suite inlet > /tmp/inlet-cache.json
export PROOFLINE_DECIDE_DIR="$HOME/.cache/proofline-cpu/decide"
export PROOFLINE_BGE_DIR="$HOME/.cache/proofline-bge/bge"
python -m comparison --suite inlet --arms control optimised mobile direct > /tmp/inlet.json
```

Check the exit status and every arm's issues, false approvals, model evidence, input source digest and manifest before publishing. Use the same render stack for paired comparisons. The CLI defaults to the original suite when the suite flag is absent. No retry to improve the numbers. [Snapshot](../web/src/data/inlet.json) and cache JSON are stored measurements, **not** live workspace data. All four arms provided the expected evidence with no reported issues. No hosted services, external notifications, paid requests or payment operations. No API fees were incurred. Compute, setup and energy were not priced.

Linux x86-64 CPU, SQLite, loopback NuExtract3 Q4_K_M. Each arm starts a disposable worker and ordered ledger, without cross-arm allocations or extraction cache. The same Ollama process was shared in the order shown: loading and prefix reuse can affect latency. A separate cache replay, formatting and focused checks ran during parts of the measurement; the full regression suites ran afterwards. Timings are not isolated capacity tests. P95 is the maximum for 16 observations. Peak sampled process-tree RSS includes the monitored local server and can double-count shared pages. These are not Mac timings. Hosted GPT and Jev comparisons remain unmeasured pending approval.
