# Can we replace the invoice reader? (T114)

See [Marlin v1](MARLIN.md) for the separate local architecture comparison.

**Offline result:** keep the current local reader eligible. Block the reader that loses the printed total. Neither result is permission to deploy, release funds, merge a PR or approve a vendor. The financial rules, not the reader, decide the outcome.

The 16 samples in `benchmark.py` exercise known demo behaviours. This exercise used **14 additional synthetic text invoices**, six new suppliers and eight purchase orders. Their wording, opening register, expected answers with business reasons, sequence and quality thresholds were [sealed before first inference](https://github.com/f20230170-sys/proofline/commit/3e190092c77fdb7b507b4d94e5bef9fe7aa9c512). Labels were written separately from the reader, not inferred from outputs or generated from the demo. There was no independent second reviewer. This split was held back for the first run. Now it is a public-to-the-team regression set: do not tune on it and then report it as new evidence. Reserve another blind set for a final evaluation.

## Run it locally

From a development checkout, with the Python virtual environment active:

~~~bash
python -m evaluation
python -m evaluation --candidate drop-total  # deliberately returns 1
python -m pytest -q tests/test_evaluation.py
~~~

The first two commands write JSON to stdout. Exit **0** means offline criteria met in **both** runs, **1** means blocked for quality or safety, **2** means invalid evaluation or invocation. Treat **any** nonzero exit or missing report as blocked. The existing pytest CI job runs the healthy reader and verifies rejection of the negative control. This is a test/release decision, not GitHub branch protection or a deployment job. Nothing automatically updates the reference.

[Recorded results](holdout-run.json) from [the tested tree](https://github.com/f20230170-sys/proofline/commit/f2eb66544aab177291b8219716831a7f5f38f312), one offline Linux run with Python 3.12 and disposable SQLite. Measured end to end from PDF submission through claim, processing and decision read. Excludes PDF creation, server startup, remote network latency and reviewer time. Nearest-rank p95 with 14 observations is the maximum. Do not use these timings as an SLA.

| Reader / cache | Decisions | False approvals | Eligible approved | Scored cells | PO sets | Review | Cache hits | Median / p95 ms | Result |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| Local / cold | 14/14 | 0/8 | 6/6 | 131/132 | 14/14 | 7/14 | 0/14 | 14.24 / 25.63 | Pass |
| Local / warm | 14/14 | 0/8 | 6/6 | 131/132 | 14/14 | 7/14 | 12/14 | 9.35 / 14.63 | Pass |
| Missing total / cold | 7/14 | 0/8 | 0/6 | 117/132 | 14/14 | 14/14 | 0/14 | 18.30 / 39.58 | Block |
| Missing total / warm | 7/14 | 0/8 | 0/6 | 117/132 | 14/14 | 14/14 | 12/14 | 10.97 / 69.79 | Block |

**Why two safety measures?** Referring every bill to a person avoids approving bad bills at the cost of holding every good one. We deliberately removed the reader's total **before** normal cache writes and validation. The real worker held all six eligible bills and sent the duplicate to review rather than rejecting it; the scorer did not assign those outcomes. Conversely, even a single inappropriate approval blocks promotion regardless of throughput.

- The eight negatives are seven holds and one duplicate. A false approval is an approval of either type. Exact three-way decisions count a review instead of a rejection as wrong. H04 is a newly typeset copy of H01. H05 uses two orders; H06 needs more stock than remains after earlier approvals. H08 crosses the 2% price ceiling and H12 sits on it. H10 has a human-readable date with an unsupported label. Missing it cost one field but led to the intended review; that miss stays in the reference.
- [Answer key](../evaluation/gold.csv): five critical header fields (supplier ID, invoice number, issue date, currency, printed gross) × 14, four item cells (SKU, quantity, price, net) × 15, plus two explicit per-line POs = **132**. Compare numbers as exact decimals, identifiers and ISO dates as strings, lines in printed order. Extra lines and invented line orders are regressions even if no labelled cell is lost. PO accuracy is the exact supplier-validated order set per invoice (passing R10 and R12), not a suggestion or posting. Empty is correct for a tie, an early duplicate stop and a wrong supplier. A closed order can be correctly linked and still fail R11.
- Each cold run starts empty. The warm run starts a second ledger with the same opening register and **only** that candidate's eligible cold extraction cache. It does not copy jobs, decisions, allocations or notifications. Posting checks always rerun. Both modes score the same 14 invoices, not 28 independent examples. Separate suite tests run the cold worker on the selected database engine; the CLI never uses the caller's ledger.
- Both offline arms made **0 provider calls / 14 invoices** per mode, incurred **$0 in provider fees per invoice**, and had **0/14** technical failures. Total compute cost and model calls avoided relative to a live route are unmeasured. Cache hits are not evidence of avoided paid calls. No savings or model comparison is inferred.

## Release policy and limits

The [frozen policy](../evaluation/policy.json) requires at least 80% exact decisions, 80% eligible approvals, 90% critical fields and 80% order sets. No failed jobs, provider calls or false approvals are allowed. Every previously correct label, field and order set must remain correct **in each arm**, even if other cases improve. Do not pool modes. Missing or substituted cases, cold hits or changed manifest invalidate the comparison. No warm hits also blocks eligibility.

The [reference](../evaluation/reference.json) preserves observed case-level results from the first local extraction run, separate from the business labels. The manifest pins canonical page text, rendering source, labels, input order, register, financial control sources, route and gate settings. Each submitted PDF digest is checked again within the run. When financial controls or gold change, stop: review the change separately, version the suite and rerun both arms under one policy. Do not silently refresh expected values to pass a build.

### quay-v2 — exact PO capacity and SQL parity

Two four-decimal register facts can produce eight decimal places. Treating a
closing balance as an invoice field previously treated it as invalid. The wider
parser accepts only **internal capacity**. Supplier input limits, labels,
case order and promotion thresholds are unchanged. R30 now checks both
balances. The manifest adds the line writer, projection and reconciliation
sources to the earlier controls.

The old gate correctly rejected the changed controls (exit 2). Before updating
the manifest, we ran the previous feature tree and the proposed implementation
offline, both local and dropped-total workers, cold and warm. Comparing
`observation` for each case yielded identical IDs, decisions, missed fields and
PO correctness across **all 56 paired observations**. These are 14 repeat cases,
not 56 independent invoices. The local results also matched every frozen case.
Only the manifest changed in the reference; no expected result or threshold
was relaxed. The fractional cases live in `tests/test_po_lines.py`, not in
this published regression set.

- Previous quay-v1 manifest: `d5ec97a34540a2619abb004db85c828aa78eedb910866a119d5d962a5ed7dbed`.
- New quay-v2 manifest: `3252a9e5285b6aeb1120d643cc14670ef9f355d63567ee1d283e08910d0bbbc8`.

### Order selection comparison: quay-v3

A new veto can change a decision even if the original order's balance agrees.
We added `order_lookup.py` to the pinned controls. The previous suite refused
the changed fingerprint. In isolated ledgers we ran the feature parent and the
proposed implementation, both readers (local and missing-total) and both cache
conditions. Compared per-case observations for all 14 synthetic invoices:
identical decisions, missed fields and order correctness in each of the four
pairs of runs. Both local runs also matched the original observations.
Only the manifest changed in the reference. No new labels or weaker thresholds.
The second-eligible-order discrepancy belongs to a separate development test
in `tests/test_order_lookup.py`, not a new blind invoice.

- Prior v2: `3252a9e5285b6aeb1120d643cc14670ef9f355d63567ee1d283e08910d0bbbc8`.
- Previous v3: `23fc5b1303c110774396361a61302054724e3f6325109de4838052ce3f4d629a`.

### Posting evidence: quay-v4

The reconciliation source changed, so the previous gate refused the new
fingerprint. Compared each of the 14 cases before and after the change for
the local and deliberately missing-total readers with cold and warm caches.
All 56 paired observations matched (same 14 invoices, not 56 independent
samples). The local reader still matched the frozen reference on every case.
No provider calls. Only the suite ID and reference fingerprint changed, not
labels, thresholds or observations. Staged ledger faults are tested separately
in `tests/test_posting_scope.py`, not added to these cases.

- Previous v4: `7a2e2306432b426e2fe446c83a3d472973de3451861671571196581c3e7e6eb8`.

### Decision contract: quay-v5

The controls now include the extraction source screens, the amount history
check and the decision transaction in addition to the rules and evidence
modules. The previous fingerprint refused the change. Before updating the
reference, we compared the v4 observations with the new worker on the same 14
cases for each reader and cache mode. All **56 paired observations** matched.
Both local runs matched the original per-case reference. The suite ID and
fingerprint changed, not the labels, limits or expected outcomes.

Cold and warm local runs each had 14/14 correct decisions, 131/132 scored
fields and 0/8 false approvals. The missing-total reader remained blocked
(7/14 decisions in each mode). This is an offline regression, not a new
provider benchmark. Test missing controls, reviewer history and receipt
rollback separately with `tests/test_validation.py`.

- Previous v5: `b7af60f36c310e0d4be3cf985b2dff12113086ede1cd5f9202c93c59e2a84c3c`.

This is a small labelled text-PDF test, **not** an independent scan study or a live provider trial. The negative control is deliberate reader damage, not a vendor model. The generative baseline, advisory hybrid and optimised cascade were **not run**. A separately authorised comparison still needs a new unseen split, matched controls and cache conditions, pinned model versions, repeated trials, actual billing and privacy approval. No production reliability, labour saving or deployment readiness follows from 0/8.

### Advisory provider boundary: quay-v6

The manifest now covers both local provider modules, the outbound projection
and the routing policy as well as the changed reader, matching and app code.
Compared the parent and candidate using the local and drop-total readers:
14 identical inputs × two cache modes × two readers = **56 matched observations**.
Both local runs matched the frozen reference before refreshing its fingerprint.
Only the suite ID and fingerprint changed, not the labels, thresholds or
expected outcomes. No model is configured in this gate.

- Previous v6: `4fd6d4431b0b262b89b4b45d2eadcf72849609b91b4f98f9bca347dbb8d3d72d`.
- Cold and warm, each: 14/14 decisions, 131/132 fields, 0/8 false approvals.
  Drop-total scored 7/14 in each and failed the gate as intended.
- [Two local checkpoint examples](SYSTEM_ONE.md) exercise a separate development
  path. They do not enlarge this set or support a vendor comparison.

### Hybrid PO advice and cited terms: quay-v7

Manifest `b8189b78714135f4bfc8cc7418a1f4b67180af6532580ab49d1cbce0c0ba4ff8` additionally covers the CPU encoder,
scoped scoring, contract retrieval and migration. Compared the parent execution
to the revised code on identical input bytes and labels. All **56/56** scored
observations matched across two readers, 14 invoices and both cache modes.
The local observations also matched the frozen reference. Only fingerprint and
suite name changed; no label, threshold, filter or expected decision was changed.
Local: 14/14 decisions, 131/132 fields, 0/8 false approvals per mode; drop-total
still blocked at 7/14. Worker isolation explicitly excludes all model settings.

Separate Linux CPU integration, **not** the offline gate: both SQLite and
PostgreSQL + vector ran the same real BGE and GLiNER checkpoints on 02 and 03.
No allocation on 02; exactly one on 03, PO-102. On six authored questions the
first result was the intended rule in 6/6 on each engine. This tiny, overlapping
development check is neither an unseen evaluation nor evidence of generalisation.
See [exact procedure and limitations](RETRIEVAL.md). Keep the hosted baseline,
Jev and optimised comparison arms on the fresh common benchmark.

### Recovery and local automation: quay-v8

Manifest `74a5abfe1dd9e6f9e4a5c3cd4ab89f99aad135aa9fa9322c1669df589ac6acb5` now pins the workflow adapter,
AP simulator and migration 007 in addition to the earlier controls. Compared
pre/post workers on the same fourteen synthetic inputs, in both cache modes
and with both the local reader and total-dropping negative control. All 56
scored observations were unchanged; local still matches the frozen reference.
No target, threshold or scored output was changed. The local candidate passed
(14/14 decisions, 131/132 fields, 0/8 false approvals per mode); the negative
control remained blocked (7/14 decisions). No hosted readers were invoked.

### Single-reader boundary: quay-v9

Manifest `891a49bcec6fbd839abef6bee1b030b3ba045289cd7be3d86b18e17fbf0393a7` now includes the mobile child and
local adapter. Before refreshing the pinned manifest, compared every scoring
observation pre/post for local and drop-total, cold and warm. All 56 matched;
the local results still matched the frozen reference. Local passed (14/14
decisions, 131/132 fields, zero false approvals out of eight negatives per
mode); dropping the total remained blocked (7/14 decisions). No thresholds,
labels or reference predictions changed. This is the **offline** arm only.
See [development probe](LOCAL_READING.md) for the real CPU reader measurements.
Do not include those fixtures in a fresh held-out model comparison.

### Native scan scaling: quay-v10

Pinned `page_reader.py` alongside the extraction cache version (manifest
`73aa5181b2e901c8f1678af1c8b19193f863e30739e2b965589a66e9b4ba92f5`).
Compared before/after worker outputs for local and drop-total, both cache modes:
all 56 scored observations were identical. Only the manifest changed in the
reference; no labels, predictions or limits changed. The held-out gate is
not evidence of Mac OCR reliability. See the [scan check](LOCAL_READING.md#mac-scan-check).

### Low-resolution OCR input: quay-v11

Manifest `ef9f352574222e4915a128477292b8db5e87342d23dd7b691e690cde3fcfcb07` versions the one-pass OCR change. Compared v10 and v11
local and drop-total workers before changing the reference manifest. All 56
scored rows matched across both cache modes; labels, thresholds and reference
predictions are unchanged. Local passed; drop-total stayed blocked. This is
not a native macOS measurement. See [scan checks](LOCAL_READING.md#mac-scan-check).

### Workspace evidence projection · quay-v12

The optional overview projection changed the pinned app.py input. Compared
quay-v11 and quay-v12 using the same 14 cases in cold and warm modes, local
and drop-total. All 56 scored observations matched before moving the manifest
to `be78047a27ecfd0461e3d4ba68d29f499d272f0d25deba068a91764082283a6e`.
No label, reference prediction or limit changed. Local passed and the fault
candidate was blocked. The operator table uses the exported ratios from both
runs. These are offline measurements only.

### Guided sample routes and coverage projection · quay-v13

The application fingerprint changed for sample generation and read-only workflow counts. Compared the parent 0bfbf96 with the new application before moving the reference. All 56 observations matched across 14 cases, cold and warm caches and the local and drop-total workers. Only the manifest changed in the reference. The local candidate passed and the negative control remained blocked. No lab PDFs were added to the gate.

### Local deployment boundaries · quay-v14

The parent 3a74eee passed the previous fingerprint. Personal sign-in checks, worker readiness and the explicit remote advisory switch changed pinned code. The previous gate declined these inputs. Added the startup guard to the pinned files. Ran the parent and candidate in fresh offline ledgers for the same 14 synthetic cases with both readers and both cache conditions. All 56 paired observations matched on identity, decision, missed fields and PO correctness. Both local arms matched every saved reference observation. The local reader remained eligible and the deliberate total-removal fault remained blocked. Updated only the manifest in the reference to `2f9daaa72bc988675c7cabfa3d8be9c025ac05199db7c4063cfcfe49b10c050d`. No thresholds, expected decisions, labels or historical times were changed.

### Append-only register · quay-v14

The append route and opening-balance offsets change two pinned modules. Before updating the reference fingerprint we compared the parent and candidate on 14 synthetic invoices per mode, with both the local reader and the missing-total fault. All 56 paired, scored observations matched on case, decision, field losses and order correctness. Cache hits and provider counts matched too. Audit timestamps and run times are not scoring labels. The local reader passed and the fault stayed blocked. Reference predictions, labels and limits are unchanged.

- Previous quay-v13: 2f9daaa72bc988675c7cabfa3d8be9c025ac05199db7c4063cfcfe49b10c050d.
- New quay-v14: 73a221edaa6494c6f7db482fb2f120143359b2dc0839657e890c8a93fa193479.

### Invoice processing time · quay-v15

The overview now uses worker start instead of upload time. Offline checks are separate from live dashboards. Replaying quay-v14 and quay-v15 with both readers and both cache modes gave identical scored observations, call counts and cache hits for all 56 pairs (14 invoices). The local reader passed and the dropped-total control stayed blocked. Only the suite version and reference fingerprint changed in the gate; no labels, floors or expected results changed.

- New quay-v15: 9b68601fbc855d6ba54324babba5d02e21ad71c9e3313a372848f1a1dcdf755d.

### Phase 2 module boundaries · quay-v16

The pinned application now delegates to `invoice_views.py` and `register_input.py`. Both are included in the manifest. Only the manifest changed in the reference; the labels, thresholds and prior observations are unchanged.

Compared the parent with this split across 14 invoices × cold/warm × local/total-removed. All 56 pairs had identical extracted data, decision, order result, cache flag, call count and validation records (excluding the evaluation timestamp). Local passed; the total-removed control remained blocked. Elapsed times were not compared for equality.

- quay-v16: c55d59df6f0ca953e15bae9af0447b02b8f8aeb72031b8d2d1c504c596b13986.

### Invoice processing and posting · quay-v17

The corpus now also pins `invoice_pipeline.py` and `invoice_posting.py`, since they carry logic previously in `app.py`. The reference diff is manifest-only. No labels, thresholds, limits or expected scores changed.

Compared 14 invoices × two cache modes × two offline readers against the previous version. All 56 pairs had identical invoice data, decisions, PO results, validation records (apart from evaluation timestamps), cache flags and call counts. The local reader passed; the control that removes the total was still blocked. This verifies compatibility, not performance gains.

- quay-v17: 2abc57b1f4db1444fb6db11d0a419180f5c5cdc8d70b5e1327cd74222060c458.
