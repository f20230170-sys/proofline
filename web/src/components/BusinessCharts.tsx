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
        label="Decision mix"
        base={n}
        items={[
          ["Approved", status("APPROVED"), green],
          ["Open review", review.length, amber],
          ["Rejected", status("REJECTED"), red],
        ]}
      />
      <Bars
        label="Time to first decision"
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
        label="Controls triggered"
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
          label="Top open review reasons"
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
  const [selected, choose] = useState("inlet");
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
      <section className="hybridStory">
        <div className="bar">
          <h2>When does hybrid extraction help?</h2>
          <select
            aria-label="Benchmark dataset"
            value={selected}
            onChange={(e) => choose(e.target.value)}
          >
            <option value="inlet">
              {inlet.suite} · {inlet.runs[0].n} invoices
            </option>
            <option value="marlin">
              {original.suite} · {original.runs[0].n} invoices
            </option>
          </select>
        </div>
        <p>
          {selected === "inlet"
            ? "New supplier layouts, scans and reissues. Labels were fixed before the first run."
            : "Earlier development set."}{" "}
          The hybrid reader calls NuExtract only for incomplete evidence. The
          same financial rules decide in all four runs.
        </p>
        {incomplete ? (
          <p role="alert">
            Incomplete provider evidence. See individual runs before comparing.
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
              Rules alone got {control.correct}/{control.n} decisions right in{" "}
              {duration(control.totalMs)}. Hybrid got {hybrid.correct}/
              {hybrid.n} right in {duration(hybrid.totalMs)} with{" "}
              {delta === 0
                ? "the same number of correct fields"
                : `${Math.abs(delta)} ${delta > 0 ? "more" : "fewer"} correct ${Math.abs(delta) === 1 ? "field" : "fields"}`}
              . Calling the model every time took {duration(direct.totalMs)}.
            </p>
          </>
        )}
        <small>
          Fixed synthetic comparison, independent of workspace filters. Fewer
          tokens do not establish cash savings.
        </small>
      </section>
      <Comparison key={snapshot.manifest} snapshot={snapshot} cache={cache} />
    </>
  );
}
