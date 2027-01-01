# Marlin v1 · Local architecture comparison

For the later, separately labelled comparison see [Inlet v2](INLET.md). Select Marlin v1 in Metrics to reproduce the table below.

These synthetic supplier invoices are independent of the demo generator and the Quay regression suite. They exercise extraction, advisory retrieval and deterministic authorisation together. They are a small development comparison. They are unsuitable for estimating production risk, workforce savings or the performance of a hosted service.

## What changed and what to do next

**Keep deterministic extraction first.** In this run the rules-only control and the Tesseract hybrid each made 11 correct decisions. The hybrid recovered one additional date for the reviewer, without clearing the underlying hold. Its 2 calls versus 15 for direct saved 13 generations and used 86.6% fewer reported tokens. The rules-only control was faster and used no model tokens. There is no evidence here that adding models reduced manual review relative to that control.

![AI performance comparison from the running application](screens/comparison.webp)

| Architecture | Decisions | False approvals | Review | Reader fields | PO sets | Generations | Tokens | Median | P95 | Peak MiB |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Rules + Tesseract | 11/15 | 0/9 | 11/15 | 130/135 | 14/15 | 0 | 0 | 26 ms | 411 ms | 293 |
| Hybrid + Tesseract | 11/15 | 0/9 | 11/15 | 131/135 | 14/15 | 2 | 1,119 | 198 ms | 26.39 s | 7,920 |
| Hybrid + PP-OCR | 10/15 | 0/9 | 12/15 | 127/135 | 13/15 | 3 | 1,668 | 193 ms | 19.25 s | 8,117 |
| Direct NuExtract | 7/15 | 0/9 | 15/15 | 126/135 | 14/15 | 15 | 8,364 | 16.02 s | 17.86 s | 4,998 |

Read the [measured snapshot](../web/src/data/comparison.json) alongside [the paired cache result](../web/src/data/cache.json). AI performance → Architecture comparison displays these summaries independently of the user's invoice list. Choose an arm, expand outcomes and filter decision mismatches. Retained field scores and proposal-only scores have separate denominators. Additional line claims appear separately. On the direct path 130/135 retained local fields were correct. The model's 126/135 score alone misses 11 invoices with extra line PO claims.

- **Unfamiliar supplier layouts.** All four arms held M1–M9. M1, M2 and M7 should have cleared. The parser requires a literal supplier anchor even when other fields are present. M8 then lacked the approved predecessor needed for duplicate rejection. Investigate evidence-backed alternatives to this anchor on new fixtures, keeping weak scans and ambiguous identities blocked.
- **Recognised layouts.** The control and Tesseract hybrid got all six right. GLiNER suggested a product on M11 and abstained on the ambiguous M12. Both used local BGE cosine retrieval. The deterministic tie check retained the hold. PP-OCR also held M15, a valid scan. Its region-only evidence currently requires a person.
- **Direct.** All 15 model proposals supplied the synthetic nonpayment footer in the terms field. Eleven also differed on a line PO and eight on a SKU. The strict agreement policy held all 15, so zero false approvals on this arm came with zero automatic approvals. This tests this schema and guard policy together. It does not estimate intrinsic model accuracy on real invoices.
- **Cache.** Six eligible extractions were reused. Median latency changed from 26.39 to 22.53 ms and P95 from 441.26 to 346.81 ms. All 15 decisions and retained fields matched the empty-cache pass. One paired run cannot establish a stable speedup.

The next quality experiment should use a new blind split after addressing the layout hold and document-footer confusion. The application has not been tuned against these results. No operational thresholds or provider defaults changed.

## Run locally

Use the development environment with Tesseract installed. The first two commands need no model server. They create only disposable SQLite ledgers.

```sh
source .venv/bin/activate
python -m pip install -r requirements-dev.txt
python -m comparison
python -m comparison.cache
```

For the local AI comparison use [the existing Ollama and mobile setup](LOCAL_READING.md), the isolated BGE and GLiNER environments and the NuExtract3 Q4_K_M tag already installed in Ollama. Start the local service on loopback. On the project Mac the checkpoint paths are as follows.

```sh
export PROOFLINE_DECIDE_DIR="$HOME/.cache/proofline-cpu/decide"
export PROOFLINE_BGE_DIR="$HOME/.cache/proofline-bge/bge"
python -m comparison --arms control optimised mobile direct > /tmp/marlin.json
```

Progress goes to stderr. An invalid invocation fails, and incomplete provider evidence or a false approval yields a nonzero status. Inspect the JSON even on success. This is a measurement tool, not a promotion gate. [Quay](EVALUATION.md) remains the release gate. The command strips application credentials, external notification settings and database URLs. It never downloads checkpoints. Do not run optional model comparisons in CI.

## Protocol

- The 15 documents use a separate [register](../comparison/orders.csv), [source text](../comparison/invoices.txt) and [labels with business reasons](../comparison/gold.csv). M7 and M15 are image-only PDFs. Each process verifies exact input digests, sequence and job identity. Each arm has a fresh register and ledger, with invoices evaluated in order. A blocked earlier approval can legitimately change duplicate or balance findings downstream.
- We piloted layouts without column labels and saw only reviews. After adding labels we found a second source hold on documents missing the word “supplier”. The final set retains these nine unfamiliar examples including M9 without column labels, plus six recognised documents added to exercise posting and comparison. Labels and invoice order were fixed before the four final runs. The first group was explored during development. There was no independent second label reviewer. Use a newly sealed split before making a generalisation claim.
- **Control** uses PyMuPDF, Tesseract and deterministic matching. **Optimised** adds local BGE, GLiNER2.5-Decide and one NuExtract text proposal when the router requests it. **Mobile** swaps PP-OCRv4 mobile for Tesseract in that hybrid. PP-OCR regions have an explicit review safeguard. These arms include OCR policy effects. Two scans cannot establish OCR superiority.
- **Direct** is an experiment confined to the disposable worker. It requests one real NuExtract proposal on every invoice using the same source text and schema. It scores the actual model output separately, including omissions. Disagreement with the canonical local record adds a source hold. All arms use the same financial checks. Amounts, identifiers and posting remain deterministic. Direct is a conservative model-first comparison, not a model-only approver.
- A correct decision requires the exact expected state. Holding an expected rejection is a miss. The denominator for false approvals is all nine expected reviews and rejections. PO accuracy compares the complete linked set for R10 and R12, including intended empty sets. Nine fields per case score vendor ID, invoice number, date, currency, gross, SKU, quantity, unit price and line net. Extra lines or invented line POs are separately flagged. Model field scores in hybrids have smaller, harder denominators. Compare retained fields for the common downstream view.
- Timing runs from submit through job detail, excluding API startup, case construction and operator time. P95 uses nearest rank, the slowest of 15. Input plus output token counts come from Ollama. No paid services ran. API fees were $0 per invoice in every arm. Energy, hardware and labour cost remain unpriced.
- The Linux CPU run used a dedicated Ollama 0.40.26 process with cloud disabled, shared across arms in control, optimised, mobile, direct order. The first generation includes model loading. Later generations may reuse weights and prompt prefixes. The timing comparison is descriptive and order-dependent. The process tree RSS sample sums resident bytes every 200 ms. It can double count shared pages and miss transient peaks. To include the dedicated model service when reproducing the measurement, set PROOFLINE_PROBE_PID to that service PID. Otherwise the service is excluded.
- The separate paired control uses two ledgers and copies only eligible extraction cache rows. It rechecks document contents and decisions on the second ledger. Hits still run validation. This measures a partially populated extraction cache, not cold and warm model throughput.
- Hosted GPT and TypeSafe Jev are excluded pending separate approval. No external traces, mail, notifications or vendor payments were requested.
