# Proofline operator guide

Intelligent invoice automation. Evidence behind every decision.

![Overview with a recorded synthetic approval](screens/overview.webp)

[Earlier interface recording of a synthetic scan, recorded replay and decision](screens/workflow.mp4) · [Team sign-in](screens/access.webp) · [Mobile](screens/mobile.webp)

## Show a decision in five minutes

Start an isolated demonstration with a fresh database and no external provider or notification credentials. The samples change the demo ledger. A second submission can legitimately produce a different outcome.

1. Open Process invoice → 01, inspect the six drums on PO-8101, then run 06 to show duplicate rejection.
2. Compare the missing order in 02 to the unique reference-free match in 03.
3. Inspect 07 in the review queue. Compare its rate to the agreed price before acting.
4. Run 17 and 19 under Order search. Confirm that a suggestion alone cannot post.
5. Open Metrics. Compare processing times and review reasons. For the offline comparison see [Dock](WORKFLOW_LAB.md). Screens below predate the new pack.

![Synthetic scenarios](screens/intake.webp)
![Exception and workflow](screens/inspection.webp)
![Source and extracted fields](screens/evidence.webp)

## Add purchase orders without replacing the register

In Procurement, managers can enter one new order using **Add order** or use **Append CSV / XLSX**. Send all lines of a new multi-item order in one file. Use the workbook headers and keep IDs as text. Identical lines already on file are counted and skipped. A changed line, an extra item on an existing PO, or a conflicting vendor identity stops the entire file before it is posted. Keep the vendor name, approval status and tax ID consistent. Run **Check balances** to verify the result. Full replacement is a separate, confirmed operation and remains locked after an approval.

API: submit a multipart field named `file` to `POST /api/v1/procurement/append` with the same workspace and manager permissions as import. The response reports added and unchanged line counts. Fresh line references, openings and balance projections are inserted in the same transaction.

## What the interface measures

Overview uses the workspace projection requested with `/api/v1/overview?insights=true`. Processing time is measured per invoice, from the last Reading document event before its first Checks completed event. Queueing, abandoned attempts and later human review do not count. Existing events are recalculated on read. Missing or reversed timestamps are excluded from the median and chart. The decision chart counts current states, including failed processing as a distinct category. Open review counts by receipt day describe today's unresolved invoices. Selecting a period scopes the summary, mix and recent rows. The workflow chooser and review priorities remain workspace-wide.

The live inspector uses the existing event stream for anonymous demo access and authenticated polling for keyed workspaces. The server can finish several checks in one transaction. The interface renders those results together, without manufacturing individual start times. A quick document may move straight to the final panel. An event interval includes intervening work. Missing timestamps, skipped controls, missing prices and unrecorded integrations stay explicit. Local receipts are simulations. A user key chooses the authorised workspace. Switching user clears stored access before reloading.

![Observed routes and provider coverage](screens/performance.webp)

The [offline evaluation](EVALUATION.md) is separate from live AI performance. The snapshot in `web/src/data/offline.json` records the suite and manifest. When updating it, compare both modes from `python -m evaluation` and `python -m evaluation --candidate drop-total` against the pinned reference. The second command must remain blocked. A simulated fault does not measure an alternative model. Reported load duration alone does not establish cold or warm state. Provider comparisons still require independently labelled documents.

Metrics uses current decisions in the selected source. The illustrative cost defaults to ₹200 per million reported tokens (input plus output, counted once), plus optional hosting and setup for that volume. For example, 1,735 tokens at this hypothetical rate cost ₹0.347 before other costs. Unreported calls are not counted. No telemetry means no automatic estimate; use a manual total. Select **Use token estimate** to clear the override. The rate is not a price quote or a bill. ROI needs a positive cost.

AI performance lists reader and order outcomes in plain language. The policy percentage divides invoices with citations by all filtered runs, not by clauses. A recorded similarity score describes a search, not correctness. Open an evidence row to check a source invoice. The release-gate snapshot retains its original historical suite rather than silently changing versions.

## Identity and motion

The Proofline wordmark uses interactive dot lettering. It responds to pointer movement and stays still under reduced motion. Desktop navigation runs across the top. Small screens use the menu.

![Four stages of review with extraction selected](screens/reviewer-flow.webp)

Select any step to inspect its recorded input, result and available checks. Use Extracted fields to locate a value in the PDF. Policy cards show page and section. Open the edition for full text and version details.

Business rules lets authorised users preview and save R16 unit price tolerance. The example price is illustrative. Preview impact uses stored snapshots. Other controls are inspectable and can be filtered by outcome.

AI performance shows local approvals without review, AI reading attempts and outstanding reviews in the filtered set. Metrics reports workspace results only. See the separate [synthetic comparison](WORKFLOW_LAB.md).

The foundation stylesheet defines ink surfaces, tabular figures, focus rings and shared controls. Blue indicates navigation and recorded activity. Green, amber and red carry status alongside words and symbols. The console stylesheet adapts the split layouts to smaller viewports. Motion uses 150 ms interaction feedback and 210–320 ms panel and chart transitions. Reduced motion disables keyframes and transitions. No animation schedules or authorises a financial action.

## Browser verification

From the repository root with development dependencies and Chromium installed, build the client and run the audit.

```sh
(cd web && npm ci && npm run build)
python tests/browser_visual.py
```

Set CHROMIUM to a compatible executable if using a system installation. The audit starts its own disposable server on loopback port 8302 and stores images in VISUAL_OUT or /tmp/proofline-ui. Use an unused port 8302. The two role-specific interaction suites use fresh servers separately.

Linux Chromium passed the nine-page navigation, inspection, replay and overflow checks at 1440, 1280, 1024 and 390 pixels. Native Safari and assistive technology testing remain separate checks.
