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
5. Open Metrics → Dock. Compare purchase order ranking, false approvals and time. Screens below predate the new pack.

![Synthetic scenarios](screens/intake.webp)
![Exception and workflow](screens/inspection.webp)
![Source and extracted fields](screens/evidence.webp)

## What the interface measures

Overview uses the workspace projection requested with `/api/v1/overview?insights=true`. Time to first decision is measured from creation to the first recorded checks-completed event. The decision chart counts current states, including failed processing as a distinct category. Open review counts by receipt day describe today's unresolved invoices. Selecting a period scopes the summary, mix and recent rows. The workflow chooser and review priorities remain workspace-wide.

The live inspector uses the existing event stream for anonymous demo access and authenticated polling for keyed workspaces. The server can finish several checks in one transaction. The interface renders those results together, without manufacturing individual start times. A quick document may move straight to the final panel. An event interval includes intervening work. Missing timestamps, skipped controls, missing prices and unrecorded integrations stay explicit. Local receipts are simulations. A user key chooses the authorised workspace. Switching user clears stored access before reloading.

![Observed routes and provider coverage](screens/performance.webp)

The evaluation table is a snapshot from the local release gate. The snapshot in `web/src/data/offline.json` records the suite and manifest. When updating it, compare both modes from `python -m evaluation` and `python -m evaluation --candidate drop-total` against the pinned reference. The second command must remain blocked. A simulated fault does not measure an alternative model. Reported load duration alone does not establish cold or warm state. Provider comparisons still require independently labelled documents.

## Identity and motion

The Proofline wordmark uses interactive dot lettering. It responds to pointer movement and stays still under reduced motion. Desktop navigation runs across the top. Small screens use the menu.

![Four stages of review with extraction selected](screens/reviewer-flow.webp)

Select any step to inspect its recorded input, result and available checks. Use Extracted fields to locate a value in the PDF. Policy cards show page and section. Open the edition for full text and version details.

Business rules lets authorised users preview and save R16 unit price tolerance. The example price is illustrative. Preview impact uses stored snapshots. Other controls are inspectable and can be filtered by outcome.

AI performance shows local approvals without review, AI reading attempts and outstanding reviews in the filtered set. Metrics houses the separate architecture benchmark.

The foundation stylesheet defines ink surfaces, tabular figures, focus rings and shared controls. Blue indicates navigation and recorded activity. Green, amber and red carry status alongside words and symbols. The console stylesheet adapts the split layouts to smaller viewports. Motion uses 150 ms interaction feedback and 210–320 ms panel and chart transitions. Reduced motion disables keyframes and transitions. No animation schedules or authorises a financial action.

## Browser verification

From the repository root with development dependencies and Chromium installed, build the client and run the audit.

```sh
(cd web && npm ci && npm run build)
python tests/browser_visual.py
```

Set CHROMIUM to a compatible executable if using a system installation. The audit starts its own disposable server on loopback port 8302 and stores images in VISUAL_OUT or /tmp/proofline-ui. Use an unused port 8302. The two role-specific interaction suites use fresh servers separately.

Linux Chromium passed the nine-page navigation, inspection, replay and overflow checks at 1440, 1280, 1024 and 390 pixels. Native Safari and assistive technology testing remain separate checks.
