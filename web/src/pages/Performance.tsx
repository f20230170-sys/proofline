import { usage } from "../utils/usage";
import { explain, searchName, readerName } from "../utils/language";
import {
  BookOpenCheck,
  ChevronRight,
  ScanText,
  ShoppingBag,
} from "lucide-react";
import { Coverage } from "./Coverage";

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
function Distribution({ title, rows, group, subtitle, kind }: any) {
  return (
    <section className="distributionPanel" data-kind={kind}>
      <div className="bar">
        <h2>
          {kind === "read" ? (
            <ScanText size={17} />
          ) : kind === "order" ? (
            <ShoppingBag size={17} />
          ) : null}
          {title}
        </h2>
        <small>
          {rows.length} {kind ? "invoices" : "observations"}
        </small>
      </div>
      {categories(rows, group).map(([name, count]) => (
        <div key={name} className="distribution">
          <div className="bar">
            <span>{name}</span>
            <b>
              {count} · {Math.round((100 * count) / rows.length)}%
            </b>
          </div>
          <progress aria-label={name} max={rows.length} value={count} />
        </div>
      ))}
      {!rows.length && <p>No observations yet.</p>}
      <small className="chartNote">{subtitle}</small>
    </section>
  );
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
            {name === "routes" ? explain(x) : x}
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
  const cited = rows.filter((j: any) => j.insights.citations > 0);
  const byMeaning = cited.filter((j: any) => j.insights.semantic_citations > 0);
  const referenceCount = cited.reduce(
    (n: number, j: any) => n + j.insights.citations,
    0,
  );
  const semanticCount = cited.reduce(
    (n: number, j: any) => n + j.insights.semantic_citations,
    0,
  );
  const meaningSearch = matches.filter((j: any) =>
    /cosine|vector/.test(j.insights.retrieval || ""),
  );

  return (
    <div className="modelPage">
      <div className="bar scope filterRibbon">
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
          <small>Approved without a reader or reviewer</small>
          <strong>
            {noReader.length} <small>of {decided.length} decisions</small>
          </strong>
        </div>
        <div>
          <small>Invoices sent to an AI reader</small>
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
          label="Standard reads"
          value={local}
          icon={Cpu}
          foot={executions.length + " new reads"}
        />
        <Metric
          label="AI reader attempts"
          value={second}
          icon={BrainCircuit}
          tone="violet"
          foot="Uncached invoices"
        />
        <Metric
          label="Reused reads"
          icon={Database}
          tone="green"
          value={rows.filter((j: any) => j.cached).length}
          foot="Reused extraction"
        />
        <Metric
          label="Typical response"
          value={duration(median(times))}
          icon={Timer}
          foot={times.length + " calls · median"}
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
          foot={tokens.length + " of " + calls.length + " calls reported usage"}
          icon={Gauge}
        />
        <Metric
          label="Estimated API fees"
          value={estimated(calls)}
          icon={Coins}
          tone="cyan"
          foot={calls.length + " recorded calls"}
        />
      </div>
      <div className="pair performanceFocus">
        <Distribution
          rows={executions}
          kind="read"
          title="How invoices were read"
          group={(j: any) => {
            const route = j.insights.route;
            const source = j.insights.ocr ? "Scanned image" : "PDF text";
            const model = j.calls.find(reader);
            if (model) return readerName(model.model) + " · " + explain(route);
            if (route === "local") return source + " · standard checks only";
            return source + " · " + explain(route);
          }}
          subtitle="Standard checks read fields without a generative model. NuExtract can help with unclear values. A reading is not an approval. Cached reads are excluded."
        />
        <Distribution
          rows={matches}
          title="How orders were matched"
          kind="order"
          group={(j: any) => explain(j.insights.match)}
          subtitle={
            <>
              {meaningSearch.length} searches compared item descriptions by
              meaning, not just spelling. {opinions.length} invoices requested
              order advice. When GLiNER makes no suggestion, a reviewer can
              check the options. Suggestions cannot approve invoices.
            </>
          }
        />
      </div>
      <div className="pair modelSupport">
        <Coverage rows={rows} open={open} />
        <section className="policyInsights">
          <div className="bar">
            <h2>
              <BookOpenCheck size={18} /> Policy evidence
            </h2>
            <small>
              {cited.length} of {rows.length} invoices
            </small>
          </div>
          <div className="citationSummary">
            <div
              className="citationRing"
              style={
                {
                  "--share":
                    (rows.length ? (100 * cited.length) / rows.length : 0) +
                    "%",
                } as React.CSSProperties
              }
            >
              <b>
                {rows.length
                  ? Math.round((100 * cited.length) / rows.length) + "%"
                  : "—"}
              </b>
            </div>
            <div>
              <h3>{cited.length} invoices cited a policy</h3>
              <p>
                {referenceCount} references to a policy or contract.{" "}
                {semanticCount} included a score for how closely the wording
                matched the question.
              </p>
            </div>
          </div>
          <div className="policyRows">
            {(
              [
                [
                  "Compared by meaning",
                  byMeaning,
                  "A clause was ranked by how closely it relates to the invoice.",
                ],
                [
                  "Cited without a similarity score",
                  cited.filter((j: any) => !j.insights.semantic_citations),
                  "A document was referenced, but no meaning score was recorded.",
                ],
                [
                  "No citation recorded",
                  rows.filter((j: any) => !j.insights.citations),
                  "No policy or contract reference was logged. This is not a failed check.",
                ],
              ] as const
            ).map(([label, group, description]) => (
              <button
                className="evidenceLine"
                key={label}
                disabled={!group.length}
                onClick={() => open(1, group[0].id)}
                aria-label={
                  label +
                  " · " +
                  group.length +
                  " invoices" +
                  (group.length ? ", inspect example" : "")
                }
              >
                <span>
                  <b>{label}</b>
                  <small>{description}</small>
                </span>
                <strong>{group.length}</strong>
                <ChevronRight size={16} />
              </button>
            ))}
          </div>
          <small>
            Open a row to inspect one invoice. A citation explains a rule; it
            does not approve a payment.
          </small>
        </section>
      </div>
      <section className="providerCard">
        <div className="bar">
          <h2>Model activity</h2>
          <small>
            {calls.length} calls · {flags.length} service errors
          </small>
        </div>
        <p>
          GLiNER recommends orders. NuExtract reads invoice fields. A successful
          response does not prove accuracy. Selecting a provider shows all calls
          for its invoices.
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
                        <b>{readerName(n)}</b>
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
                            {+x >= 200 && +x < 300 ? "Responded" : explain(x)} ×{" "}
                            {y}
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
          title="Scan readability"
          group={(n: number) =>
            n < 50 ? "Below 50" : n < 80 ? "50 – 79" : "80 – 100"
          }
          subtitle="The least legible word in each scanned field sets its score. A clear scan can still contain an incorrect value."
        />
        <Distribution
          rows={rows}
          title="Decisions and reviewer involvement"
          group={(j: any) =>
            (j.insights.reviewed
              ? "After intervention · "
              : "No reviewer action · ") + human(j.status.toLowerCase())
          }
          subtitle="Includes synthetic invoices and recorded interventions, not a controlled experiment."
        />
      </div>
      <section>
        <div className="bar">
          <h2>Invoice evidence</h2>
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
                      {readerName(j.method)}
                      {j.cached && " · cached"}
                      <small>
                        {j.calls
                          .map((c: any) => readerName(c.model))
                          .join(", ")}
                      </small>
                    </td>
                    <td>
                      {explain(j.insights.match)}
                      <small>
                        {j.insights.retrieval &&
                          searchName(j.insights.retrieval)}
                      </small>
                    </td>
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
      <details className="offlinePanel">
        <summary>Offline evaluation · synthetic examples</summary>
        <div className="bar">
          <h2>Test results</h2>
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
      </details>
    </div>
  );
}
