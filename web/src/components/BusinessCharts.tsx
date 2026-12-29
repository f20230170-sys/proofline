import snapshot from "../data/comparison.json";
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
  const get = (arm: string) => snapshot.runs.find((r) => r.arm === arm)!;
  const control = get("control"),
    hybrid = get("optimised"),
    direct = get("direct");
  return (
    <>
      <section className="hybridStory">
        <div className="bar">
          <h2>Why use hybrid extraction?</h2>
          <span className="env">
            {snapshot.suite} · {hybrid.n} fixed invoices
          </span>
        </div>
        <p>
          Read supported fields locally. Ask NuExtract only when evidence is
          incomplete. Financial rules still decide.
        </p>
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
            <small>Correct decisions</small>
            <b>
              {hybrid.correct} vs {direct.correct} direct
            </b>
          </div>
        </div>
        <p>
          Hybrid recovered {hybrid.fields - control.fields} more correct field
          than rules alone. Both got {control.correct}/{control.n} decisions
          right. Rules alone were faster. Hybrid reduced total processing time
          versus direct extraction from {duration(direct.totalMs)} to{" "}
          {duration(hybrid.totalMs)}, with a slower P95.
        </p>
        <small>
          Measured on a separate synthetic set. Workspace filters apply only
          above. Token reduction is not measured cash savings.
        </small>
      </section>
      <Comparison />
    </>
  );
}
