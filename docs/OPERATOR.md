# Proofline operator guide

Intelligent invoice automation. Evidence behind every decision.

![Overview with a recorded synthetic approval](screens/overview.webp)

[Watch a synthetic scan, recorded replay and decision](screens/workflow.mp4) · [Team sign-in](screens/access.webp) · [Mobile](screens/mobile.webp)

## Show a decision in five minutes

Start an isolated demonstration with a fresh database and no external provider or notification credentials. The samples change the demo ledger. A second submission can legitimately produce a different outcome.

1. **0–1 minute.** Open Process invoice and choose Clean match. Follow the six units on PO-101. For a clean first submission the remaining six units are allocated. Approval means eligible for accounts payable processing. No money moves.
2. **1–2 minutes.** Open Amount to locate the printed total. Select Financial to see the checks. Use Architecture to explain how a suggestion differs from a recorded control. Replay events steps through the recorded event log. The rest of the invoice remains current.
3. **2–3 minutes.** Run 06 after 01. Compare the regenerated document with the original. Show the duplicate evidence and verify the order balance did not change. Run 02 to show ambiguity.
4. **3–4 minutes.** Run 07. Explain the discrepancy and inspect the cited policy. In a disposable demo, reject the incorrect bill with a reason, then run 08 and inspect PO-707. In team mode use separate authorised identities. The server enforces the separation.
5. **4–5 minutes.** Show review deadlines, read-only policy replay and AI performance. Explain which documents avoided model calls and which needed attention. Use the measured denominators. Do not extrapolate the demo to production savings.

![Synthetic scenarios](screens/intake.webp)
![Exception and workflow](screens/inspection.webp)
![Source and extracted fields](screens/evidence.webp)

## What the interface measures

Overview uses the workspace projection requested with `/api/v1/overview?insights=true`. Time to first decision is measured from creation to the first recorded checks-completed event. The decision chart counts current states, including failed processing as a distinct category. Open review counts by receipt day describe today's unresolved invoices. Selecting a period scopes the summary, mix and recent rows. The workflow chooser and review priorities remain workspace-wide.

The live inspector uses the existing event stream for anonymous demo access and authenticated polling for keyed workspaces. The server can finish several checks in one transaction. The interface renders those results together, without manufacturing individual start times. A quick document may move straight to the final panel. An event interval includes intervening work. Missing timestamps, skipped controls, missing prices and unrecorded integrations stay explicit. Local receipts are simulations. A user key chooses the authorised workspace. Switching user clears stored access before reloading.

![Observed routes and provider coverage](screens/performance.webp)

The evaluation table is a snapshot from the local release gate. The snapshot in `web/src/data/offline.json` records the suite and manifest. When updating it, compare both modes from `python -m evaluation` and `python -m evaluation --candidate drop-total` against the pinned reference. The second command must remain blocked. A simulated fault does not measure an alternative model. Reported load duration alone does not establish cold or warm state. Provider comparisons still require independently labelled documents.

## Identity and motion

![Three original symbol studies](brand-concepts.svg)

The document check conveys verification but loses internal lines at small sizes. The workflow loop emphasizes connections. The selected folded P keeps its outer shape at favicon size and puts the check in the return stroke. The icon and browser mark live in `web/public/mark.svg`. The day, night, ink and white variants are in `web/public/brand`. Use the symbol alone in a folded rail. Inter is bundled locally under the SIL Open Font License.

The foundation stylesheet defines ink surfaces, tabular figures, focus rings and shared controls. Blue indicates navigation and recorded activity. Green, amber and red carry status alongside words and symbols. The console stylesheet adapts the split layouts to smaller viewports. Motion uses 150 ms interaction feedback and 210–320 ms panel and chart transitions. Reduced motion disables keyframes and transitions. No animation schedules or authorises a financial action.

## Browser verification

From the repository root with development dependencies and Chromium installed, build the client and run the audit.

```sh
(cd web && npm ci && npm run build)
python tests/browser_visual.py
```

Set CHROMIUM to a compatible executable if using a system installation. The audit starts its own disposable server on loopback port 8302 and stores images in VISUAL_OUT or /tmp/proofline-ui. Use an unused port 8302. The two role-specific interaction suites use fresh servers separately.

Linux Chromium 158 captured all eight pages, invoice inspection, replay and evidence at 1440, 1280, 1024 and 390 pixels, plus a folded sidebar and a selected approval. The pass checked heading navigation, page errors, reduced motion and document overflow. The team suite separately captured sign-in. The first pass exposed cramped table cells, long citation stacks and an uneven sign-in headline. Tables now scroll within their region, citations follow the workflow, and the headline stacks. The recording uses time-stamped browser frames and includes the explicitly labelled replay. It is not a frame-rate benchmark. Native Safari, assistive technology testing and production deployment remain separate checks.
