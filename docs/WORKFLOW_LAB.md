# Dock 60 — workflow lab and measured comparison

Start a **fresh synthetic ledger** after pulling. Do not overwrite an existing register or reset posted jobs. Open Process invoice → Workflow lab → Queue all 60 on a fresh demo, or use PROOFLINE_PORTFOLIO=1 bash run.sh --demo to seed before launch. Use local providers only. Let the queue drain. Replaying a submission changes the ledger; a fresh workspace is not a deletion of existing data.

## Walkthrough

- 16 core PDFs and 44 lab PDFs, 60 font faces across 24 families, 12 heading styles with five detail arrangements, 54 digital and six image-only documents. The layouts share conventions. Procurement has 71 orders, 74 lines and 41 suppliers. See samples/faces.csv for hashes, FONTS.txt for licences, guide.csv for reviewer hints and procurement.csv or procurement.xlsx for opening balances.
- Submit in numeric order. Run 01 before 06 and 11. Submit 03, 12, 25 and 34 before the reissues 51–54. For exact duplicate bytes submit 01 again **outside** the 60. Run 12–14 in order for three valid partial deliveries. Claims 15 and 16 fit together; test_competing_claims in tests/test_guided.py races 01 and 11 independently against six remaining units.
- Compare 02 and 03 (ambiguous vs unique), 04 and 05 (components vs opaque kit), 07 (unit price), 09 (clean OCR), 10 (missing fields). Compare 17 (typo), 19–22 (different wording) and 24 (no related order). 25–42 include supplier, status, currency, price tolerance, tax, arithmetic and split orders. Compare 43–47 for damaged, rotated and implied-PO scans. Inspect the actual route on 47: a source hold may stop order search. 48–54 cover exposure, opening usage, lookalike IDs and changed layouts. Financial controls remain authoritative. Exact copies, corrections, conflicting writers, authority and recovery also have separate tests.

## Offline comparison · Dock

One synthetic development run per arm on Linux CPU / SQLite, sequential, disposable ledgers. Not blind, production or Mac results. Both measured 35 approved, 20 in review, five rejected, 60/60 matching decisions, no false approvals among 25 negatives, 541/554 matching field values. OCR builds can vary. No change to approval thresholds.

| Run | First PO correct | In top three | Median / p95 | Generative reads |
| --- | --- | --- | --- | --- |
| Rules + Tesseract + fuzzy search | 6/10 | 7/10 | 77 / 682 ms | 0 |
| Local hybrid | 7/10 | 9/10 | 201 / 12463 ms | 3 |

Score displayed candidates when search ran with one target and no reissue (03, 17–23, 26, 57). Exclude ambiguity, no-target and duplicate cases. Hybrid moved 19 to first place but both held it. Both missed 20–22 at rank one. Local reading ran on 10, 43 and 47 (1,732 reported tokens), without improving the final field score. Different components changed together: this does not isolate a model effect or establish ROI. No API charges; compute and labour are not free. These snapshots are separate from workspace filters. Other datasets are archived evidence, not active lab fixtures.

## Reproduction

Run python benchmark.py for the offline control. With local order models, embeddings and loopback Ollama configured, run:

~~~sh
python -m comparison --suite dock --arms control optimised > /tmp/dock.json
~~~

The scorer pins labels, order register and document bytes; labels are not passed to intake. Review a complete new run before replacing comparison/dock/measured.json and exporting via python -m comparison.dock. No paid comparisons. Committed PDFs need no regeneration. The generation recipe uses DOCK_FONTS pointing to family folders with static TTFs and OFL.txt. Regeneration changes hashes: isolate and version new inputs before measuring.

## Start a local demonstration

On the project Mac with the local checkpoints already installed and Ollama running, stop the previous server first. From the repository root run

```sh
PROOFLINE_READER=nuextract3 PROOFLINE_OCR=tesseract EMBEDDINGS=1 \
PROOFLINE_DECIDE_DIR="$HOME/.cache/proofline-cpu/decide" \
PROOFLINE_BGE_DIR="$HOME/.cache/proofline-bge/bge" bash run.sh --demo
```
