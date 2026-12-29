import { Coverage } from "./Manager";

import frozen from "../data/offline.json";
import { useState } from "react";
import { Gauge, Timer, BrainCircuit, Coins, Cpu, Database } from "lucide-react";
import { Metric, Status } from "../components/ui";
import { estimated, duration, median, stamp, human } from "../utils/format";
function categories(rows: any[], get: (row: any) => string) {
  const counts = new Map<string, number>();
  for (const r of rows) {
    let name = get(r) || "Not recorded";
    counts.set(name, (counts.get(name) || 0) + 1);
  }
  return [...counts].sort((a, b) => b[1] - a[1]);
}
function Distribution({ title, rows, group, subtitle }: any) {
  return (
    <section>
      <div className="bar">
        <h2>{title}</h2>
        <small>{rows.length} observations</small>
      </div>
      {categories(rows, group).map(([name, count]) => (
        <div key={name} className="distribution">
          <div className="bar">
            <span>{human(name)}</span>
            <b>
              {count} · {Math.round((100 * count) / rows.length)}%
            </b>
          </div>
          <progress aria-label={name} max={rows.length} value={count} />
        </div>
      ))}
      {!rows.length && <p>No observations yet.</p>}
      <small>{subtitle}</small>
    </section>
  );
}
function usage(c: any) {
  const u = c.usage || {};
  const a = u.prompt_tokens ?? u.prompt_eval_count,
    b = u.completion_tokens ?? u.eval_count;
  return Number.isFinite(a) && Number.isFinite(b) ? a + b : null;
}
const reader = (c: any) =>
  !c.task &&
  [
    "nuextract3",
    "nuextract3-image",
    ...["gpt-5.4-mini", "gpt-5.4-nano"],
  ].includes(c.model);
const named = (c: any) =>
  c.task === "po_comparison"
    ? "Order advice"
    : reader(c)
      ? "Extraction"
      : "Retrieval";
export function Performance({ jobs, open }: any) {
  const [model, choose] = useState(""),
    [origin, set] = useState(""),
    [lane, route] = useState("");
  const available = jobs.filter((j: any) => !origin || j.source === origin);
  const rows = available.filter(
    (j: any) =>
      (!model || j.calls.some((c: any) => c.model === model)) &&
      (!lane || j.insights.route === lane),
  );
  const calls = rows.flatMap((j: any) => j.calls),
    executions = rows.filter((j: any) => !j.cached && j.insights.route);
  const tokens = calls.map(usage).filter(Number.isFinite),
    times = calls.map((a: any) => a.ms).filter(Number.isFinite);
  const flags = calls.filter(
    (a: any) => a.status === "unavailable" || Number(a.status) >= 400,
  );
  const local = executions.filter(
    (j: any) => j.insights.route === "local",
  ).length;
  const second = executions.filter((j: any) => j.calls.some(reader)).length;
  const samples = rows
    .flatMap((a: any) => a.insights.confidence)
    .filter((n: any) => Number.isFinite(n) && n >= 0 && n <= 100);
  const [scope, change] = useState(""),
    selector = (
      name: string,
      value: string,
      setter: any,
      get: (j: any) => string,
    ) => (
      <select
        aria-label={name}
        value={value}
        onChange={(e) => setter(e.target.value)}
      >
        <option value="">All {name}</option>
        {[...new Set<string>(jobs.map(get).filter(Boolean))].map((x) => (
          <option key={x} value={x}>
            {x}
          </option>
        ))}
      </select>
    );
  const decided = rows.filter((j: any) =>
    ["APPROVED", "REJECTED", "REVIEW"].includes(j.status),
  );
  const assisted = decided.filter((j: any) => j.calls.some(reader));
  const noReader = decided.filter(
    (j: any) =>
      !j.calls.some(reader) &&
      !j.cached &&
      j.insights.route === "local" &&
      j.status === "APPROVED" &&
      !j.insights.reviewed,
  );
  const awaiting = assisted.filter((j: any) => j.status === "REVIEW");
  const matches = rows.filter((a: any) => a.insights.match),
    opinions = matches.filter((a: any) =>
      a.calls.some((c: any) => c.task === "po_comparison"),
    );
  return (
    <>
      <div className="bar scope">
        <b>
          Recorded runs · {rows.length} of {jobs.length}
        </b>
        <div className="actions">
          {selector("sources", origin, set, (j) => j.source)}
          <select
            aria-label="Provider on invoice"
            value={model}
            onChange={(e) => choose(e.target.value)}
          >
            <option value="">All providers</option>
            {categories(
              jobs.flatMap((j: any) => j.calls),
              (c) => c.model,
            ).map(([name]) => (
              <option key={name}>{name}</option>
            ))}
          </select>
          {selector("routes", lane, route, (j) => j.insights.route)}
        </div>
      </div>
      <section className="impactStrip">
        <div>
          <small>Approved locally without review</small>
          <strong>
            {noReader.length} <small>of {decided.length} decisions</small>
          </strong>
        </div>
        <div>
          <small>AI reading attempts by invoice</small>
          <strong>
            {assisted.length} <small>of {decided.length} decisions</small>
          </strong>
        </div>
        <div>
          <small>AI-assisted invoices still in review</small>
          <strong>
            {awaiting.length} <small>of {assisted.length} sent to AI</small>
          </strong>
        </div>
        {awaiting.length > 0 && (
          <button className="outline" onClick={() => open(1, awaiting[0].id)}>
            Inspect latest exception
          </button>
        )}
      </section>
      <div className="metrics">
        <Metric
          label="Local reads"
          value={local}
          icon={Cpu}
          foot={executions.length + " uncached routes"}
        />
        <Metric
          label="AI attempts"
          value={second}
          icon={BrainCircuit}
          tone="violet"
          foot="Uncached invoices"
        />
        <Metric
          label="Cache hits"
          icon={Database}
          tone="green"
          value={rows.filter((j: any) => j.cached).length}
          foot="Reused extraction"
        />
        <Metric
          label="Call latency"
          value={duration(median(times))}
          icon={Timer}
          foot={times.length + " timed · median"}
        />
        <Metric
          label="Reported tokens"
          value={
            tokens.length
              ? tokens
                  .reduce((x: number, y: number) => x + y, 0)
                  .toLocaleString()
              : "—"
          }
          foot={tokens.length + " of " + calls.length + " calls"}
          icon={Gauge}
        />
        <Metric
          label="Est. API cost"
          value={estimated(calls)}
          icon={Coins}
          tone="cyan"
          foot={calls.length + " recorded calls"}
        />
      </div>
      <div className="pair">
        <Coverage rows={rows} open={open} />
        <Distribution
          rows={rows.filter((j: any) => j.insights.citations)}
          title="Policy evidence"
          group={(j: any) =>
            j.insights.semantic_citations
              ? j.insights.policy_backend + " · semantic score"
              : "Without semantic score"
          }
          subtitle="Invoices with cited policies or contracts. Order retrieval is tracked separately."
        />
      </div>

      <div className="pair">
        <Distribution
          rows={executions}
          title="Extraction routes"
          group={(j: any) => j.method + " · " + human(j.insights.route)}
          subtitle="Uncached attempts only. A supported field is not ground truth."
        />
        <Distribution
          rows={matches}
          title="Order matching"
          group={(j: any) =>
            [j.insights.retrieval || "Reference", human(j.insights.match)].join(
              " · ",
            )
          }
          subtitle={
            opinions.length +
            " with recorded order advice · " +
            matches.filter((j: any) => j.insights.match === "disagreement")
              .length +
            " disagreements. Suggestions cannot approve."
          }
        />
      </div>
      <section>
        <h2>Provider activity</h2>
        <p>
          {second} of {executions.length} uncached routes attempted a generative
          reader. {rows.filter((j: any) => j.insights.reviewed).length} invoices
          have reviewer actions.{" "}
          {
            rows.filter(
              (j: any) =>
                j.calls.some(
                  (c: any) =>
                    c.task === "po_comparison" && /gliner/i.test(c.model),
                ) && j.calls.some((c: any) => /jev/i.test(c.model)),
            ).length
          }{" "}
          used both local comparison and Jev.
        </p>
        <p>
          {flags.length} unavailable or HTTP errors ·{" "}
          {calls.filter((c: any) => /jev/i.test(c.model)).length} Jev calls ·{" "}
          {
            calls.filter(
              (c: any) =>
                c.task === "po_comparison" && c.status !== "suggested",
            ).length
          }{" "}
          comparison calls without a suggestion. Selecting a provider includes
          other calls on the same invoices.
        </p>
        {calls.length ? (
          <div className="scroll">
            <table>
              <thead>
                <tr>
                  {[
                    "Provider",
                    "Purpose",
                    "Responses",
                    "Tokens",
                    "Median",
                    "Load median",
                    "API estimate",
                  ].map((t) => (
                    <th key={t}>{t}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {categories(calls, (c) => c.model).map(([n, count]) => {
                  const data = calls.filter((c: any) => c.model === n),
                    amounts = data.map(usage).filter(Number.isFinite),
                    loads = data
                      .map((c: any) => c.usage?.load_duration)
                      .filter(Number.isFinite);
                  return (
                    <tr key={n}>
                      <td>
                        <b>{n}</b>
                        <small>{count} attempts</small>
                      </td>
                      <td>
                        {[...new Set<string>(data.map(named))].join(", ")}
                      </td>
                      <td>
                        {categories(data, (c) =>
                          String(c.status ?? "Unknown"),
                        ).map(([x, y]) => (
                          <small key={x}>
                            {human(x)} × {y}
                          </small>
                        ))}
                      </td>
                      <td>
                        {amounts.length
                          ? amounts.reduce((a: number, b: number) => a + b, 0)
                          : "—"}
                        <small>
                          {amounts.length}/{count} with usage
                        </small>
                      </td>
                      <td>{duration(median(data.map((c: any) => c.ms)))}</td>
                      <td>
                        {duration(median(loads.map((n: number) => n / 1e6)))}
                      </td>
                      <td>{estimated(data)}</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        ) : (
          <p className="empty">
            No provider calls in this selection. Template checks and cached
            reads can run without a generative reader.
          </p>
        )}
      </section>
      <div className="pair">
        <Distribution
          rows={samples}
          title="OCR confidence"
          group={(n: number) =>
            n < 50 ? "Below 50" : n < 80 ? "50 – 79" : "80 – 100"
          }
          subtitle="Minimum word confidence for each recorded field. Not extraction accuracy."
        />
        <Distribution
          rows={rows}
          title="Review outcomes"
          group={(j: any) =>
            (j.insights.reviewed
              ? "After intervention · "
              : "No intervention · ") + human(j.status.toLowerCase())
          }
          subtitle="Includes synthetic invoices and recorded interventions, not a controlled experiment."
        />
      </div>
      <section>
        <div className="bar">
          <h2>Run evidence</h2>
          <input
            aria-label="Filter run evidence"
            value={scope}
            onChange={(e) => change(e.target.value)}
            placeholder="Search invoice or reader"
          />
        </div>
        <div className="scroll">
          <table>
            <thead>
              <tr>
                {[
                  "Invoice",
                  "Reader",
                  "PO evidence",
                  "Document",
                  "First decision",
                  "API cost",
                  "Outcome",
                ].map((t) => (
                  <th key={t}>{t}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {rows
                .filter((j: any) =>
                  [
                    j.file,
                    j.number,
                    j.method,
                    ...j.calls.map((c: any) => c.model),
                  ]
                    .join(" ")
                    .toLowerCase()
                    .includes(scope.toLowerCase()),
                )
                .map((j: any) => (
                  <tr onClick={() => open(1, j.id)} key={j.id}>
                    <td>
                      <button className="doc-link">{j.number || j.file}</button>
                      <small>
                        {stamp(j.created)} · {j.source}
                      </small>
                    </td>
                    <td>
                      {j.method || "—"}
                      {j.cached && " · cached"}
                      <small>
                        {j.calls.map((c: any) => c.model).join(", ")}
                      </small>
                    </td>
                    <td>{human(j.insights.match)}</td>
                    <td>{j.insights.warnings} warnings</td>
                    <td>{duration(j.insights.decision_ms)}</td>
                    <td>{estimated(j.calls)}</td>
                    <td>
                      <Status s={j.status} />
                    </td>
                  </tr>
                ))}
            </tbody>
          </table>
        </div>
      </section>
      <section>
        <div className="bar">
          <h2>Offline evaluation</h2>
          <span className="env">Synthetic · not live usage</span>
        </div>
        <div className="scroll">
          <table>
            <thead>
              <tr>
                {[
                  "Reader",
                  "Mode",
                  "Correct decisions",
                  "Correct fields",
                  "False approvals",
                  "Review",
                ].map((t) => (
                  <th key={t}>{t}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {frozen.rows.map((x) => (
                <tr key={x.reader + x.mode}>
                  <td>
                    {x.reader === "local"
                      ? "Local"
                      : "Total removed · fault test"}
                  </td>
                  <td>{x.mode}</td>
                  {x.metrics.map((m, i) => (
                    <td key={i}>{m}</td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <small>
          Frozen suite {frozen.suite} · {frozen.manifest.slice(0, 12)} · False
          approvals use negative cases only. The fault test deliberately removes
          the invoice total. No provider comparison is loaded.
        </small>
      </section>
    </>
  );
}
