import { BenchmarkSummary } from "./BenchmarkSummary";
import { HarborResults } from "./HarborResults";
import dock from "../data/dock.json";
import { useState } from "react";
import inlet from "../data/inlet.json";
import inletCache from "../data/inlet-cache.json";
import originalCache from "../data/cache.json";
import original from "../data/comparison.json";
import { duration } from "../utils/format";
import { Comparison } from "./Comparison";
const pct = (n: number, d: number) =>
  d ? Math.round((n * 100) / d) + "%" : "—";
function Bars({
  label,
  items,
  base,
}: {
  label: string;
  items: [string, number, string][];
  base: number;
}) {
  return (
    <section className="kplot">
      <h2>{label}</h2>
      {items.map(([name, n, color]) => (
        <div key={name}>
          <div className="bar">
            <span>{name}</span>
            <b>
              {n} · {pct(n, base)}
            </b>
          </div>
          <div className="rail">
            <div
              style={{
                background: color,
                width: base ? (n * 100) / base + "%" : "0%",
              }}
            />
          </div>
        </div>
      ))}
    </section>
  );
}
export function BusinessCharts({ rows }: { rows: any[] }) {
  const n = rows.length;
  const count = (fn: (r: any) => boolean) => rows.filter(fn).length;
  const times = rows
    .map((r) => r.insights.decision_ms)
    .filter((t) => Number.isFinite(t) && t >= 0);
  const status = (key: string) => count((r) => r.status === key);
  const green = "var(--green)",
    amber = "var(--amber)",
    red = "var(--red)",
    blue = "var(--blue)",
    violet = "var(--violet)";
  const review = rows.filter((r) => r.status === "REVIEW");
  const flags = new Map<string, number>();
  for (const row of review)
    for (const reason of new Set<string>(row.fails))
      flags.set(reason, (flags.get(reason) || 0) + 1);
  const top = [...flags].sort((a, b) => b[1] - a[1]).slice(0, 4);
  return (
    <div className="kgrid">
      <Bars
        label="Invoice decisions"
        base={n}
        items={[
          ["Approved", status("APPROVED"), green],
          ["Open review", review.length, amber],
          ["Rejected", status("REJECTED"), red],
        ]}
      />
      <Bars
        label="Time until the first decision"
        base={times.length}
        items={[
          ["Under 1 s", times.filter((t) => t < 1000).length, green],
          [
            "1 to under 10 s",
            times.filter((t) => t >= 1000 && t < 10000).length,
            blue,
          ],
          ["10 s or more", times.filter((t) => t >= 10000).length, amber],
        ]}
      />
      <Bars
        label="Exceptions flagged"
        base={n}
        items={[
          [
            "Exact file repeat",
            count((r) => r.insights.controls.R07 === "FAIL"),
            violet,
          ],
          [
            "Duplicate or revision",
            count((r) => r.insights.controls.R08 === "FAIL"),
            blue,
          ],
          [
            "Overdue review",
            count(
              (r) =>
                r.status === "REVIEW" && r.review_clock?.state === "overdue",
            ),
            red,
          ],
        ]}
      />
      {top.length ? (
        <Bars
          label="Why invoices need review"
          base={review.length}
          items={top.map(([name, value]) => [name, value, amber])}
        />
      ) : (
        <section>
          <h2>Open review reasons</h2>
          <p>No failed checks recorded for open reviews.</p>
        </section>
      )}
    </div>
  );
}
export function HybridEvidence() {
  const [selected, choose] = useState("dock");
  const snapshot = selected === "inlet" ? inlet : original;
  const cache = selected === "inlet" ? inletCache : originalCache;
  const get = (arm: string) => snapshot.runs.find((r) => r.arm === arm)!;
  const control = get("control"),
    hybrid = get("optimised"),
    direct = get("direct");
  const incomplete = snapshot.runs.some((r) => r.issues.length > 0);
  const delta = hybrid.fields - control.fields;
  return (
    <>
      <section
        className="hybridStory"
        aria-label={
          selected === "dock" || selected === "harbor"
            ? "Architecture comparison"
            : undefined
        }
      >
        <div className="bar">
          <div><small className="miniTitle">Synthetic benchmarks</small><h2>Rules vs. hybrid AI</h2></div>
          <select
            aria-label="Benchmark dataset"
            value={selected}
            onChange={(e) => choose(e.target.value)}
          >
            <option value="dock">Dock · 60 invoice decisions</option>
            <option value="harbor">Harbor · 48 missing PO numbers</option>
            <option value="inlet">
              Archive · {inlet.suite} · {inlet.runs[0].n} invoices
            </option>
            <option value="marlin">
              Archive · {original.suite} · {original.runs[0].n} invoices
            </option>
          </select>
        </div>
        {selected === "dock" ? (
          <DockResults />
        ) : selected === "harbor" ? (
          <HarborResults />
        ) : (
          <>
            {" "}
            <p>
              {selected === "inlet"
                ? "New supplier layouts, scans and reissues. Labels were fixed before the first run."
                : "Earlier development set."}{" "}
              The hybrid reader calls NuExtract only for incomplete evidence.
              The same financial rules decide in all four runs.
            </p>
            {incomplete ? (
              <p role="alert">
                Incomplete provider evidence. See individual runs before
                comparing.
              </p>
            ) : (
              <>
                <div className="forecast">
                  <div>
                    <small>Calls avoided vs direct</small>
                    <b>
                      {direct.calls - hybrid.calls} of {direct.calls}
                    </b>
                  </div>
                  <div>
                    <small>Fewer tokens vs direct</small>
                    <b>{pct(direct.tokens - hybrid.tokens, direct.tokens)}</b>
                  </div>
                  <div>
                    <small>Hybrid vs direct · in review</small>
                    <b>
                      {hybrid.review} vs {direct.review}
                    </b>
                  </div>
                </div>
                <p>
                  Rules alone got {control.correct}/{control.n} decisions right
                  in {duration(control.totalMs)}. Hybrid got {hybrid.correct}/
                  {hybrid.n} right in {duration(hybrid.totalMs)} with{" "}
                  {delta === 0
                    ? "the same number of correct fields"
                    : `${Math.abs(delta)} ${delta > 0 ? "more" : "fewer"} correct ${Math.abs(delta) === 1 ? "field" : "fields"}`}
                  . Calling the model every time took {duration(direct.totalMs)}
                  .
                </p>
              </>
            )}
            <small>
              Fixed synthetic comparison, independent of workspace filters.
              Fewer tokens do not establish cash savings.
            </small>
            <Comparison
              key={snapshot.manifest}
              snapshot={snapshot}
              cache={cache}
            />
          </>
        )}{" "}
      </section>
    </>
  );
}

function DockResults() {
  const [base, local] = dock.runs;
  const titles = ["Rules + Tesseract", "Hybrid · local AI"];
  return (
    <div className="dockResults">
      <div className="bar">
        <span>Dock 60 · Recorded synthetic run</span>
        <span>Linux CPU · SQLite</span>
      </div>
      <BenchmarkSummary rightBefore={base.top} rightAfter={local.top} eligible={base.hits.length} total={base.n} agreed={base.correct===base.n && local.correct===base.n && local.n===base.n?base.n:null}/>
      <div className="kgrid">
        <Bars
          label="Invoice decisions · both runs"
          base={base.n}
          items={[
            [base.approved + " approved", base.approved, "var(--green)"],
            [base.review + " in review", base.review, "var(--amber)"],
            [base.rejected + " rejected", base.rejected, "var(--red)"],
          ]}
        />
        <Bars
          label="Right order ranked first · missing PO number"
          base={base.hits.length}
          items={dock.runs.map((r, i) => [
            titles[i] + " · " + r.top + " of " + r.hits.length,
            r.top,
            i ? "var(--blue)" : "var(--violet)",
          ])}
        />
      </div>
      <p>
        <b>Hybrid suggested a better match for one invoice. Both systems kept it in review.</b> On invoice 19, the hybrid search
        put the office cleaning order first for “Janitorial work for the
        workplace”. Neither system found the
        correct first choice for 20, 21 or 22.
      </p>
      <div className="dockScroll">
        <table>
          <thead>
            <tr>
              <th>Measure</th>
              {titles.map((t) => (
                <th key={t}>{t}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {(
              [
                ["Decisions matching labels", (r) => r.correct + " / " + r.n],
                [
                  "False approvals",
                  (r) => r.falseApprovals + " / " + r.negative,
                ],
                [
                  "Fields matching labels",
                  (r) => r.fields + " / " + r.possible,
                ],
                [
                  "Correct in first three",
                  (r) =>
                    r.hits.filter((x) => x.rank && x.rank <= 3).length +
                    " / " +
                    r.hits.length,
                ],
                ["Generative reads", (r) => r.calls + " / " + r.n],
                ["Reader tokens", (r) => String(r.tokens)],
                ["Median per invoice", (r) => duration(r.medianMs)],
                ["95th percentile", (r) => duration(r.p95Ms)],
                ["External API charges", (r) => "$" + r.apiUsd.toFixed(2)],
              ] as [string, (r: typeof base) => string][]
            ).map(([label, value]) => (
              <tr key={label}>
                <th scope="row">{label}</th>
                {dock.runs.map((r, index) => (
                  <td key={r.arm} data-label={titles[index]}>
                    {value(r)}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <details>
        <summary>Compare purchase order suggestions</summary>
        <p>
          Searches with a single intended order, excluding reissues, ambiguous
          requests and unrelated orders. A suggestion cannot authorise posting.
        </p>
        <div className="dockScroll">
          <table>
            <thead>
              <tr>
                <th>Invoice</th>
                <th>Target</th>
                <th>Fuzzy first</th>
                <th>Hybrid first</th>
              </tr>
            </thead>
            <tbody>
              {base.hits.map((x, i) => (
                <tr key={x.id}>
                  <th scope="row">{x.id}</th>
                  <td data-label="Target">{x.target}</td>
                  {[x, local.hits[i]].map((hit, j) => (
                    <td key={j} data-label={j ? "Hybrid first" : "Fuzzy first"}>
                      {hit.first || "None"} ·{" "}
                      {hit.rank === 1 ? "Match" : "Miss"}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </details>
      <small>
        One synthetic development run, not a forecast. Local reading ran on{" "}
        {local.routes.join(", ")} without improving the final field score. API
        charges exclude hardware and electricity.
      </small>
    </div>
  );
}
