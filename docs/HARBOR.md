# Harbor 48 v1 — finding an order without its number

In Metrics, select **Harbor · 48 missing POs**. Search HB-002 for a supplier billing
“Washing the glass panes” against “Window cleaning”. Expand the row to compare both
lists. Switch to **Both missed first** for counterexamples. The downloadable
packet contains every PDF, the separate PO register and both sets of results.
Never import it into the active Dock workspace.

## Design and limits

This is a new, deliberately difficult synthetic search exercise, **not** a recovered
run, random production sample, independent holdout or release gate. Do not combine
it with Dock 60. It isolates wording: six suppliers, eight open orders per supplier,
identical prices and quantities, one text layout, no PO number or usable SKU.
Eight literal controls and 40 paraphrases were fixed before the scored replay.
The author paired each billed phrase with one intended order; another reviewer
might interpret a broad phrase differently. These pairs define search relevance,
not permission to post. By construction the literal controls should approve
and the paraphrases should go to review. There are no rejection cases.

The matcher receives just the rendered PDF and the complete synthetic register.
Each arm starts with an independent temporary SQLite ledger. The scorer compares
the displayed top five, not the model vote, with the intended order after replay.
It checks the pinned register, labels and PDF hashes, eligible pool, five distinct
same-supplier suggestions, backend and provider responses. An unavailable
provider invalidates a run; low confidence and abstentions stay in the denominator.

| Recorded Linux CPU run | Rules + RapidFuzz | Hybrid (+ BGE and GLiNER) |
| --- | ---: | ---: |
| Intended order first | 14/48 | 35/48 |
| Intended order in five | 31/48 | 48/48 |
| Approved / review / rejected | 8 / 40 / 0 | 8 / 40 / 0 |
| Incorrectly approved among 40 review cases | 0 | 0 |
| Median intake through decision | 235 ms | 4.48 s |

Both ranked the target first on 14 invoices; only hybrid on 21; only rules on
none; both missed first on 13. The hybrid shortlist included 17 targets absent
from the rules shortlist. GLiNER returned 26 suggestions, 21 low-confidence
responses and one abstention. This measures the combined hybrid path, not the
isolated contribution of either model. It did not reduce the number of reviews.
Timings are single-run, sequential wall times with model startup excluded.
No reviewer time savings, hosted fees or general accuracy are inferred.

### Trying individual PDFs

Use a separate synthetic demo workspace. In Procurement, choose **Append CSV / XLSX** and select `orders.csv` from the packet before uploading the PDFs. PDF upload alone does not install suppliers. Retry the sheet safely; an identical line is skipped. If that workspace has already seen an invoice, submitting it again is not a fresh test. The benchmark below uses the isolated packet, not workspace decisions.

## Reproduce

From the repo root using the local model environment in [Retrieval](RETRIEVAL.md)
and [System one](SYSTEM_ONE.md), set PROOFLINE_BGE_DIR and PROOFLINE_DECIDE_DIR to
the respective existing checkpoints. No hosted credentials are needed.

```sh
python -m comparison.harbor > /tmp/harbor-replay.json
python -m pytest -q tests/test_harbor.py
python -m comparison.harbor --bundle
```

The first command runs real inference and prints a fresh report, without replacing
the recorded one. Neutral startup probes are unscored; only the initial GLiNER
probe gets an extended cold-load wait. Normal deadlines apply on all measured
documents. Hardware and weights may change ranks and timings. The other two
commands require no model weights. The last validates web/src/data/harbor.json
and regenerates web/public/harbor-48.zip from that saved snapshot. Compare
uncompressed entries across platforms; compression may vary. Use a new version
for changed inputs. No scoring label or model changes a ledger decision.
