# Workflow lab and manager report

The original 16 ledger examples are unchanged. Proofline renders 78 fictional PDFs on demand from a fixed catalogue in `guided.py` and serves six fixed synthetic scans from `samples/scans`. These are teaching cases, deliberately rich in exceptions. They do not estimate the mix of invoices at a real company and are excluded from the Quay and Marlin scores.

## Start a local demonstration

On the project Mac with the local checkpoints already installed and Ollama running, stop the previous server first. From the repository root run

```sh
PROOFLINE_READER=nuextract3 PROOFLINE_OCR=tesseract EMBEDDINGS=1 \
PROOFLINE_DECIDE_DIR="$HOME/.cache/proofline-cpu/decide" \
PROOFLINE_BGE_DIR="$HOME/.cache/proofline-bge/bge" bash run.sh --demo
```

Open [Proofline](http://127.0.0.1:8000), then Process invoice → Workflow lab. Select a filename to preview, Run to inspect one invoice or Queue remaining to submit a group. The latter is a demo shortcut for individual authenticated submissions. It skips previously submitted sample filenames, including failures. Check the list after interruptions before resubmitting. Repeated submissions are real jobs. Previewing the fixed synthetic files is public, like the existing samples. No customer PDF is accessible through that route.

## Presenter path

| Cases | Demonstrate | Evidence to inspect |
|---|---|---|
| 01 → 06 → 11 | Approval, regenerated duplicate and exhausted order | Approval consumes the last six units. Check the register after each exception. |
| 02–05 | Multiple candidates and bundles | Contrast exact item support with an unspecified kit. |
| 07 → 08 | Reviewer controls | Inspect the discrepancy, reject with a reason if warranted, then submit the linked revision. |
| 09–10, 17–22, 39 | OCR, unfamiliar dates, absent identifiers, contradictory evidence and rotation | Check source confidence and the proposal. Missing supplier code can resolve by name. A readable document need not call Ollama. |
| 12–14, 15–16 | Partial consumption and competing claims | Inspect remaining quantity. Concurrency itself requires the automated parallel tests. |
| 23–28 | PO retrieval | Compare 25 with 28. Related wording can suggest a candidate. Only verified evidence can authorise it. |
| 29–34 | Financial controls and citations | Compare ₹102 and ₹103 against ₹100. Inspect the policy version, quantity, gross and missing-order checks. Case 32 checks arithmetic at a different rate, not legal tax eligibility. |
| 35–38 | Vendor and revision safeguards | Inspect the owner, vendor status, name conflict and missing predecessor. |
| 40–41 | Multiple orders | Start fresh before 01. Inspect both balances before and after the excessive second line. |
| 42 twice | Cache versus authority | Run first on a fresh register. The second run can reuse extraction but must check the duplicate again. |

For batch intake, save several preview PDFs and submit them together using the upload area. For local receipts, inspect worker health after a [local automation tick](AUTOMATION.md). Sample submission exercises neither a mailbox nor external delivery. Crash recovery, isolation, malformed inputs and parallel writes require the integration tests.

![Order search and actual outcomes](screens/workflow-lab.webp)

## Model exercise on Linux

On a fresh SQLite ledger, sequential 17–42 with Tesseract, local NuExtract3, BGE and GLiNER yielded 8 approvals and 18 reviews. The five Ollama responses (17, 18, 20, 21, 22) all returned HTTP 200. All five invoices remained in review. Six semantic PO searches (23–28) had four GLiNER suggestions and two low-confidence results. Ten invoices had at least one source citation with a recorded cosine score. Two went through OCR. These sets overlap. Retrieval without a selected citation does not increment the scored-citation count. The run used local cosine, not pgvector. The manager screenshot shows this stored run. Illustrative inputs can be edited.

![Metrics from the 26-document exercise](screens/manager.webp)

## How to read the numbers

Metrics is visible in the demo or to a team manager. Its scope is all time in the current workspace with an optional source filter. Counts are submissions, including repeats. The denominator includes current approved, rejected and review outcomes. The report excludes unfinished or failed jobs and shows how many were excluded. First-decision time is the median elapsed time from submission to the first recorded checks-completed event, including queue time. Duplicate flags include potential revisions. These amounts are never booked as savings.

Enter handling minutes, labour cost per hour and total system cost for the same volume. Default minutes and wage are illustrative. Cost starts blank. Estimated hours equal manual minutes for every decision less exception minutes for every case except approvals without reviewer action, divided by 60. Multiply by the hourly rate to obtain break-even spend. Deduct system cost for net value and divide net value by positive system cost for ROI. Negative returns remain visible. The scenario excludes unmeasured risk avoidance and discounts. Charges and labour are not inferred from tokens.

AI performance → Architecture comparison switches between six measures from [Marlin](MARLIN.md). The chart uses the same stored results as the table and remains separate from the workflow lab. Its four arms use the same 15 explored examples. No new blind accuracy claim is implied.

![Measured token comparison](screens/benchmark-chart.webp)

For the demo use the built-in views. Leave remote tracing off. Optional safe LangSmith traces help diagnose individual AI runs. Retain the existing metrics endpoint for future monitoring. It is disabled in company mode. No new telemetry service or account is required.

## Damaged scans

Use Process invoice → Workflow lab → Damaged scans. Queue 43–47 with a local reader enabled. Their defects include defocus, a faded photocopy, heavy compression, skew and a blurred invoice identifier on a Dell bill without a printed PO. Rebuild 43–47 with `python -m tools.make_scans`.

Open 47 before running 48 separately. With unresolved extraction errors the order matcher must pause. The damaged scan can still show policy evidence. The clear rescan preserves the invoice details and missing PO so order retrieval and GLiNER can run when the supplier is verified. This is a second submission. It does not resolve or delete the first review. OCR, available balances and provider configuration can change the route.

## 100-invoice presentation

Run `PROOFLINE_PORTFOLIO=1 bash run.sh --demo` to process 100 submissions on a fresh ledger before starting the server. The standard demo remains empty. Keep the existing local-model environment variables above to exercise optional providers. The server starts after processing. All PDFs are available individually in Process invoice. Four repeated files intentionally share bytes, so there are 96 unique PDFs. The demo uses the normal queue with two competing workers for 15 and 16, then resumes sequential processing. Submitting them manually in order is not a concurrency test.

- 49 is a mildly blurred, readable copy. 92 repeats those bytes under another name.
- 50–91 cover repeat deliveries on the same purchase orders, partial balances, discounts, payment terms, prices near tolerance and tax-inclusive invoices. Shared PO references alone are legitimate.
- 92–100 include four identical-file resubmissions, four regenerated layouts and a duplicate bill that changes the PO. Run the originals before resubmitting.

The local Linux SQLite exercise with Tesseract and optional models off produced 58 approvals, 32 open reviews and 10 rejections. The case mix was designed for demonstration. Decisions can change with OCR, models, order of arrival and prior activity. This is not an accuracy or savings estimate.

![Metrics from 100 synthetic submissions](screens/metrics100.webp)

Metrics includes the separate frozen Marlin chart. Hybrid reduced generations from 15 to 2 versus direct and recovered one additional correct field versus rules alone. It tied the rules-only decision count, with higher latency. No new held-out scoring was performed.

![Hybrid tradeoffs](screens/hybrid100.webp)
