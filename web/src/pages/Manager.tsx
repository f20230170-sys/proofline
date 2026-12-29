import { BusinessCharts, HybridEvidence } from "../components/BusinessCharts";
import { useState } from "react";
import {
  Files,
  CheckCircle2,
  Inbox,
  CopyCheck,
  Timer,
  Ban,
} from "lucide-react";
import { Metric } from "../components/ui";
import { duration, median, money } from "../utils/format";
import "./manager.css";

export function Coverage({ rows, open }: any) {
  const lanes: [string, (x: any) => boolean][] = [
    ["Local extraction", (x) => !x.cached && x.insights.route === "local"],
    ["OCR used", (x) => !x.cached && x.insights.ocr],
    [
      "Ollama attempts",
      (x) =>
        x.calls.some((c: any) =>
          ["nuextract3", "nuextract3-image"].includes(c.model),
        ),
    ],
    ["Cached extraction", (x) => x.cached],
    [
      "Semantic PO search",
      (x) => ["local-cosine", "pgvector"].includes(x.insights.retrieval),
    ],
    [
      "GLiNER attempts",
      (x) => x.calls.some((c: any) => c.model === "GLiNER2.5-Decide"),
    ],
    ["Policy citations", (x) => x.insights.citations > 0],
    ["With cosine scores", (x) => x.insights.semantic_citations > 0],
    ["Reviewer actions", (x) => x.insights.reviewed],
  ];
  return (
    <section className="reach">
      <div className="bar">
        <h2>Workflow coverage</h2>
        <small>{rows.length} invoices</small>
      </div>
      <p>
        Each bar counts distinct invoices. Select a row to inspect one example.
      </p>
      {lanes.map(([label, test]) => {
        const hits = rows.filter(test);
        return (
          <button
            key={label}
            className="coverageLine"
            disabled={!hits.length}
            onClick={() => open(1, hits[0].id)}
          >
            <span>{label}</span>
            <progress
              max={rows.length || 1}
              value={hits.length}
              aria-label={label}
            />
            <b>{hits.length}</b>
          </button>
        );
      })}
      <small>
        Stages overlap. Model attempts include failures. Policy scores count
        only citations with recorded semantic evidence.
      </small>
    </section>
  );
}
export function Manager({ jobs, open }: any) {
  const [source, setSource] = useState("");
  const [inputs, setInputs] = useState(["10", "6", "600", ""]);
  const selected = jobs.filter((x: any) => !source || x.source === source);
  const rows = selected.filter((x: any) =>
    ["APPROVED", "REJECTED", "REVIEW"].includes(x.status),
  );
  const count = (fn: (x: any) => boolean) => rows.filter(fn).length;
  const n = rows.length;
  const approved = count((x) => x.status === "APPROVED");
  const straight = count(
    (x) => x.status === "APPROVED" && !x.insights.reviewed,
  );
  const held = count((x) => x.status === "REVIEW");
  const times = rows
    .map((x: any) => x.insights.decision_ms)
    .filter(Number.isFinite);
  const [manual, exception, rate, cost] = inputs.map(Number);
  const valid = inputs.every(
    (x) => x !== "" && Number.isFinite(+x) && +x >= 0 && +x <= 1e9,
  );
  const hours = (n * manual - (n - straight) * exception) / 60;
  const gross = hours * rate;
  const net = gross - cost;
  const ready = valid && n > 0;
  return (
    <>
      <div className="bar">
        <span className="env">
          All time · {n} decisions · {selected.length - n} unfinished or failed
        </span>
        <select
          aria-label="Invoice source"
          value={source}
          onChange={(e) => setSource(e.target.value)}
        >
          <option value="">All sources</option>
          {Array.from(new Set<string>(jobs.map((x: any) => x.source))).map(
            (s) => (
              <option key={s}>{s}</option>
            ),
          )}
        </select>
      </div>
      <div className="metrics">
        <Metric
          icon={Files}
          label="Approved"
          value={approved}
          foot={n + " decisions"}
        />
        <Metric
          icon={CheckCircle2}
          label="Touchless"
          value={n ? Math.round((straight * 100) / n) + "%" : "—"}
          foot={straight + " unassisted approvals"}
          tone="green"
        />
        <Metric
          icon={Inbox}
          label="Open review"
          value={held}
          foot={
            count(
              (x) =>
                x.status === "REVIEW" && x.review_clock?.state === "overdue",
            ) + " overdue"
          }
          tone="amber"
        />
        <Metric
          icon={Ban}
          label="Rejected"
          value={n - held - approved}
          foot="Current decisions"
          tone="red"
        />
        <Metric
          icon={CopyCheck}
          label="Duplicate flags"
          value={count((x) => x.insights.duplicate)}
          foot="Includes revisions"
        />
        <Metric
          icon={Timer}
          label="First decision"
          value={duration(median(times))}
          foot={times.length + " timed · median"}
        />
      </div>
      <BusinessCharts rows={rows} />
      <small>
        Decision and control rates use {n} decisions. Latency uses{" "}
        {times.length} timed jobs. Review reasons use {held} open reviews. A
        single invoice may trigger multiple controls.
      </small>
      <div className="pair">
        <Coverage rows={rows} open={open} />
        <section className="roi">
          <div className="bar">
            <h2>Return on investment</h2>
            <span className="env">Scenario only</span>
          </div>
          <p>
            Illustrative assumptions for these {n} decisions. Enter the full
            cost for this volume, including hosting, setup and model usage.
          </p>
          <div className="inputs">
            {[
              "Manual minutes per invoice",
              "Minutes per exception",
              "Labour rate (₹/hour)",
              "Total system cost (₹)",
            ].map((label, i) => (
              <label key={i}>
                {label}
                <input
                  type="number"
                  min="0"
                  max="1000000000"
                  step="any"
                  value={inputs[i]}
                  placeholder="Enter cost"
                  onChange={(e) =>
                    setInputs(
                      inputs.map((v, j) => (i === j ? e.target.value : v)),
                    )
                  }
                />
              </label>
            ))}
          </div>
          <div className="forecast" aria-live="polite">
            <div>
              <small>Labour hours saved</small>
              <b>{ready ? hours.toFixed(1) : "—"}</b>
            </div>
            <div>
              <small>Net value</small>
              <b>{ready ? money(net) : "—"}</b>
            </div>
            <div>
              <small>Estimated ROI</small>
              <b data-roi="">
                {ready && cost > 0
                  ? ((100 * net) / cost).toFixed(1) + "%"
                  : "—"}
              </b>
            </div>
          </div>
          <p>
            {!n ? (
              "No decisions for this source."
            ) : !valid ? (
              "Enter non-negative values in all four fields."
            ) : (
              <>
                Break-even system cost · {money(gross)}.{" "}
                {cost === 0 ? "ROI requires a positive cost." : ""}
              </>
            )}
          </p>
          <small>
            Manual time for {n} invoices less exception time for {n - straight}.
            Only touchless approvals assume zero handling. ROI divides net
            labour value by system cost. Duplicate amounts and discounts are
            excluded.
          </small>
        </section>
      </div>
      <HybridEvidence />
    </>
  );
}
