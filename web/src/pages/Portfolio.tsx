import { RunPanel } from "../components/RunPanel";
import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import {
  ArrowRight,
  ArrowUpRight,
  Layers,
  CheckCircle2,
  CopyX,
  Inbox,
  Timer,
  Coins,
  Play,
  Workflow,
} from "lucide-react";
import { api } from "../services/workspace";
import { Invoices } from "./Register";
import {
  money,
  stamp,
  estimated,
  active,
  median,
  duration,
} from "../utils/format";
import { Metric } from "../components/ui";
import { msBetween } from "../components/workflow";

const decisions = [
  ["APPROVED", "Approved", "#4bd6ad"],
  ["REVIEW", "Needs review", "#f6bd69"],
  ["REJECTED", "Rejected", "#ff818f"],
  ["FAILED", "Failed", "#c396ff"],
];
function Run({ jobs, open, sample, busy, d }: any) {
  const [id, choose] = useState("");
  const picked = jobs.find((v: any) => v.id === id) || jobs[0];
  const {
    data: r,
    error,
    refetch,
  } = useQuery({
    queryKey: [
      "run",
      picked?.id,
      picked?.status,
      picked?.finished,
      picked?.reason,
      picked?.insights?.reviewed,
    ],
    enabled: !!picked,
    queryFn: () => api("/invoices/" + picked.id),
    retry: 1,
    refetchInterval: picked && active(picked.status) ? 900 : false,
  });
  const live = r && active(r.status);

  const sampleFile = d.samples[0];
  return (
    <section className="execution">
      <div className="bar">
        <h2>
          <Workflow />
          Workflow execution
        </h2>
        {picked ? (
          <label className="run-select">
            <select
              aria-label="Choose workflow"
              value={picked.id}
              onChange={(e) => choose(e.target.value)}
            >
              {jobs.map((v: any) => (
                <option value={v.id} key={v.id}>
                  {v.number || v.file} · {v.id.slice(-6)}
                </option>
              ))}
            </select>
          </label>
        ) : (
          <span className="env">Synthetic preview</span>
        )}
      </div>
      {error ? (
        <p role="alert">
          Could not load this run.{" "}
          <button onClick={() => refetch()}>Retry</button>
        </p>
      ) : (
        <RunPanel
          picked={picked}
          job={r}
          events={r?.events}
          inspect={(stage: number) => open(1, picked.id, undefined, stage)}
        />
      )}
      <div className="bar run-foot">
        {picked ? (
          <small>
            {live ? "Last update" : "Last event"} ·{" "}
            {r?.events.at(-1)?.label || "Awaiting evidence"}
            {r && !live ? " · " + msBetween(r.events[0], r.events.at(-1)) : ""}
          </small>
        ) : (
          <small>Real processing · uses this ledger</small>
        )}
        <button
          className={picked ? "link" : "primary"}
          disabled={busy || !sampleFile}
          onClick={() => sample(sampleFile)}
        >
          <Play />
          Process sample
        </button>
        <button className="link" onClick={() => open(1)}>
          All samples <ArrowRight />
        </button>
      </div>
    </section>
  );
}
function Mix({ jobs, open }: any) {
  const counts = decisions.map(([status, title, c]) => ({
    status,
    title,
    c,
    val: jobs.filter((a: any) => a.status === status).length,
  }));
  const n = counts.reduce((a, b) => a + b.val, 0);
  const at = counts.reduce<number[]>(
    (a, x) => a.concat(a.at(-1)! + x.val),
    [0],
  );
  return (
    <section className="mix">
      <div className="bar">
        <h2>Decision mix</h2>
        <button
          aria-label="All decisions"
          className="link"
          onClick={() => open(2)}
        >
          <ArrowUpRight />
        </button>
      </div>
      <div className="mix-body">
        <div className="orbit">
          <svg viewBox="0 0 126 126" aria-hidden="true">
            <circle
              cx="63"
              cy="63"
              r="54"
              fill="none"
              stroke="var(--line)"
              strokeWidth="11"
            />
            {n > 0 &&
              counts.map(
                ({ val, c, status }, i) =>
                  val > 0 && (
                    <circle
                      key={status}
                      cx="63"
                      cy="63"
                      r="54"
                      fill="none"
                      stroke={c}
                      strokeWidth="11"
                      pathLength="100"
                      strokeDasharray={
                        Math.max(0, (val * 100) / n - (val === n ? 0 : 0.75)) +
                        " 100"
                      }
                      strokeDashoffset={(-at[i] * 100) / n}
                    />
                  ),
              )}
          </svg>
          <div>
            <strong>{n}</strong>
            <small>Decided</small>
          </div>
        </div>
        <div>
          {counts.map(({ status, title, c, val }) => (
            <button
              className="key"
              key={status}
              onClick={() =>
                open(status === "REVIEW" ? 3 : 2, "", "", null, status)
              }
            >
              <i style={{ background: c }} />
              {title}
              <b>{val}</b>
              <small>{n ? Math.round((val * 100) / n) + "%" : "—"}</small>
            </button>
          ))}
        </div>
      </div>
      <small>{jobs.length - n} in progress or awaiting a decision</small>
    </section>
  );
}
function Trend({ jobs }: any) {
  const labels = Array.from({ length: 7 }, (_, k) => {
    const d = new Date();
    d.setDate(d.getDate() - (6 - k));
    const subset = jobs.filter(
      (j: any) =>
        new Date(j.created * 1000).toDateString() === d.toDateString(),
    );
    return {
      day: d.toLocaleDateString("en-IN", { weekday: "short" }),
      total: subset.length,
      held: subset.filter((j: any) => j.status === "REVIEW").length,
    };
  });
  const max = Math.max(...labels.map((z) => z.total), 1);
  return (
    <section className="trend">
      <div className="bar">
        <h2>Invoice activity</h2>
        <small>Last 7 days · local</small>
      </div>
      <div className="actions">
        <small>
          <i className="blue" /> Received
        </small>
        <small>
          <i className="amber" /> Still in review
        </small>
      </div>
      <div className="bars">
        {labels.map(({ day, total, held }) => (
          <div
            key={day}
            title={day + ": " + total + " received, " + held + " in review"}
          >
            <b>{total}</b>
            <div className="shafts">
              <span style={{ height: (total * 100) / max + "%" }} />
              <span style={{ height: (held * 100) / max + "%" }} />
            </div>
            <small>
              {day} · {held}
            </small>
          </div>
        ))}
      </div>
    </section>
  );
}
export function Portfolio({ jobs, review, d, sample, open, busy }: any) {
  const [period, set] = useState(0);
  const subset = jobs.filter(
    (j: any) => !period || j.created >= Date.now() / 1000 - period * 86400,
  );
  const settled = subset.filter((j: any) =>
    ["APPROVED", "REVIEW", "REJECTED"].includes(j.status),
  );
  const auto = settled.filter(
    (a: any) => a.status === "APPROVED" && a.insights && !a.insights.reviewed,
  ).length;
  const duplicates = subset.filter(
    (a: any) => a.status === "REJECTED" && a.insights?.duplicate,
  ).length;
  const speed = settled
    .map((j: any) => j.insights?.decision_ms)
    .filter(Number.isFinite);
  const calls = subset.flatMap((j: any) => j.calls);
  const hold = subset.filter((a: any) => a.status === "REVIEW").length;
  const op = d.operations;
  return (
    <>
      <div className="bar scope">
        <div className="actions">
          <b>Invoice summary</b>
          <small>
            {subset.filter((a: any) => a.source === "Sample").length} synthetic
            samples included
          </small>
        </div>
        <select
          aria-label="Received within"
          value={period}
          onChange={(e) => set(+e.target.value)}
        >
          <option value={0}>All time</option>
          <option value={1}>Last 24 hours</option>
          <option value={7}>Last 7 days</option>
          <option value={30}>Last 30 days</option>
        </select>
      </div>
      <div className="metrics">
        <Metric
          icon={Layers}
          label="Received"
          value={subset.length}
          foot={settled.length + " decisions"}
          onClick={() => open(2)}
        />
        <Metric
          icon={CheckCircle2}
          label="Auto-approval"
          tone="green"
          value={
            settled.length
              ? +((100 * auto) / settled.length).toFixed(1) + "%"
              : "—"
          }
          foot={auto + " of " + settled.length + " · no review"}
        />
        <Metric
          icon={Inbox}
          label="Needs review"
          tone="amber"
          value={hold}
          foot={
            period
              ? "In selected window"
              : op.overdue + " overdue · " + op.soon + " due soon"
          }
          onClick={() => open(3)}
        />
        <Metric
          icon={CopyX}
          label="Duplicates"
          tone="red"
          value={duplicates}
          foot="Blocked by checks"
        />
        <Metric
          icon={Timer}
          label="First decision"
          tone="violet"
          value={duration(median(speed))}
          foot={"Median · " + speed.length + " timed"}
        />
        <Metric
          icon={Coins}
          label="Est. API cost"
          tone="cyan"
          value={estimated(calls)}
          foot={calls.length + " provider calls"}
          onClick={() => open(6)}
        />
      </div>
      <div className="spot">
        <Run {...{ jobs, open, sample, busy, d }} />
        <Mix jobs={subset} open={open} />
      </div>
      <section className="recent">
        <div className="bar">
          <h2>Recent invoices</h2>
          <button className="link" onClick={() => open(2)}>
            View all <ArrowUpRight />
          </button>
        </div>
        <Invoices rows={subset.slice(0, 6)} open={open} page={0} />
      </section>
      <div className="pair">
        <section>
          <div className="bar">
            <h2>Review priorities</h2>
            <button className="link" onClick={() => open(3)}>
              Open queue <ArrowRight />
            </button>
          </div>
          <small>
            Entire queue · {op.overdue} overdue · {op.soon} due within 24 hours
          </small>
          {review.slice(0, 4).map((x: any) => (
            <button className="fact" key={x.id} onClick={() => open(1, x.id)}>
              <span>
                <b>{x.number || x.file}</b>
                <small>{x.fails[0] || "Check original"}</small>
              </span>
              <span>
                {money(x.total, x.currency)}
                <small>
                  {x.review_clock?.at
                    ? stamp(new Date(x.review_clock.at).valueOf() / 1000)
                    : "No deadline"}
                </small>
              </span>
            </button>
          ))}
          {!review.length && <p>No outstanding reviews.</p>}
        </section>
        <Trend jobs={jobs} />
      </div>
      <details>
        <summary>How these metrics work</summary>
        <p>
          Auto-approval = current approvals without a reviewer action divided by
          approvals, reviews and rejections. Duplicate counts require a recorded
          failed identity control and a rejection. Time to first decision
          includes waiting for a worker. The chart groups current statuses by
          receipt date; it is not a historical backlog. Cost estimates exclude
          local compute. The summary, decision mix and recent invoices follow
          the selected period.
        </p>
      </details>
    </>
  );
}
