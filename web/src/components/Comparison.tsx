import cache from "../data/cache.json";
import { useState } from "react";
import { FlaskConical } from "lucide-react";
import snapshot from "../data/comparison.json";
import { duration } from "../utils/format";

import "./comparison.css";
const names: Record<string, string> = {
  control: "Rules + Tesseract",
  direct: "NuExtract every time",
  mobile: "Hybrid · PP-OCR",
  optimised: "Hybrid · Tesseract",
};
function percent(n: number, d: number) {
  return ((100 * n) / d).toFixed(1) + "%";
}
export function Comparison() {
  const [plot, setPlot] = useState<
    "correct" | "review" | "tokens" | "p95Ms" | "fields" | "falseApprovals"
  >("correct");
  const maximum = Math.max(
    1,
    ...snapshot.runs.map((r) =>
      plot === "fields"
        ? r.possible
        : plot === "falseApprovals"
          ? r.negative
          : plot === "correct" || plot === "review"
            ? r.n
            : r[plot],
    ),
  );
  const hybrid = snapshot.runs.find((r) => r.arm === "optimised");
  const [selected, select] = useState("optimised");
  const [misses, filter] = useState(false);
  const row = snapshot.runs.find((r) => r.arm === selected) ?? snapshot.runs[0];
  const direct = snapshot.runs.find((r) => r.arm === "direct");
  const visible = row.cases.filter((c) => !misses || !c.correct);
  return (
    <section className="comparison" aria-label="Architecture comparison">
      <div className="bar">
        <h2>
          <FlaskConical />
          Architecture comparison
        </h2>
        <span className="env">{snapshot.suite} · Synthetic</span>
      </div>
      <p>
        One local run per architecture on the same {row.n} documents. Workspace
        filters do not change these results.
      </p>
      <div className="arm-grid">
        {snapshot.runs.map((r) => (
          <button
            className="arm"
            key={r.arm}
            aria-pressed={r.arm === row.arm}
            onClick={() => select(r.arm)}
          >
            <b>{names[r.arm]}</b>
            <strong>
              {r.calls}
              <small> calls · {r.n} invoices</small>
            </strong>
            <progress
              value={r.calls}
              max={r.n}
              aria-label={names[r.arm] + " generations"}
            />
            <small>
              {r.correct} correct decisions · {r.falseApprovals} false approvals
            </small>
          </button>
        ))}
      </div>
      <div className="chartArea">
        <div className="bar">
          <b>Compare measured results</b>
          <select
            aria-label="Benchmark measure"
            value={plot}
            onChange={(e) => setPlot(e.target.value as typeof plot)}
          >
            <option value="correct">Correct decisions</option>
            <option value="fields">Correct fields</option>
            <option value="review">Held for review</option>
            <option value="falseApprovals">False approvals</option>
            <option value="tokens">Reported tokens</option>
            <option value="p95Ms">P95 latency</option>
          </select>
        </div>
        {snapshot.runs.map((r) => (
          <div
            key={r.arm}
            className="benchBar"
            data-active={r.arm === selected}
          >
            <span>{names[r.arm]}</span>
            <progress
              value={r[plot]}
              max={maximum}
              aria-label={names[r.arm] + " " + plot}
            />
            <b>
              {plot === "p95Ms"
                ? duration(r[plot])
                : plot === "tokens"
                  ? r.tokens.toLocaleString("en-IN")
                  : r[plot] + " / " + maximum}
            </b>
          </div>
        ))}
        {direct && hybrid && direct.tokens > 0 && (
          <small>
            Hybrid Tesseract used{" "}
            {percent(direct.tokens - hybrid.tokens, direct.tokens)} fewer tokens
            than always calling NuExtract. P95 latency was{" "}
            {duration(hybrid.p95Ms)} versus {duration(direct.p95Ms)}. This small
            synthetic set cannot establish production accuracy.
          </small>
        )}
      </div>
      <div className="scroll" tabIndex={0} aria-label="Benchmark metrics">
        <table>
          <thead>
            <tr>
              {[
                "Architecture",
                "Correct decisions",
                "False approvals",
                "Held for review",
                "Reader fields",
                "PO links",
                "Generations",
                "Tokens",
                "Median",
                "P95",
                "Peak RSS",
              ].map((x) => (
                <th key={x}>{x}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {snapshot.runs.map((r) => (
              <tr key={r.arm} data-selected={r.arm === row.arm}>
                <td>
                  <button
                    className="link"
                    aria-pressed={r.arm === row.arm}
                    onClick={() => select(r.arm)}
                  >
                    {names[r.arm]}
                  </button>
                </td>
                <td>
                  {r.correct}/{r.n}
                  <progress
                    value={r.correct}
                    max={r.n}
                    aria-label={names[r.arm] + " correct decisions"}
                  />
                </td>
                <td>
                  {r.falseApprovals}/{r.negative}
                </td>
                <td>
                  {percent(r.review, r.n)}
                  <small>
                    {r.review}/{r.n}
                  </small>
                </td>
                <td>
                  {r.fields}/{r.possible}
                  <small>{r.extra} with extras</small>
                </td>
                <td>
                  {r.orders}/{r.n}
                </td>
                <td>{r.calls}</td>
                <td>{r.tokens?.toLocaleString() ?? "—"}</td>
                <td>{duration(r.medianMs)}</td>
                <td>{duration(r.p95Ms)}</td>
                <td>{r.peakMiB ?? "—"} MiB</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <div className="bar">
        <h3>{names[row.arm]}</h3>
        <select
          value={row.arm}
          onChange={(e) => select(e.target.value)}
          aria-label="Inspect architecture"
        >
          {snapshot.runs.map((r) => (
            <option value={r.arm} key={r.arm}>
              {names[r.arm]}
            </option>
          ))}
        </select>
      </div>
      {row.issues.length > 0 && <p role="alert">{row.issues.join(" · ")}</p>}
      <p>
        {row.retained}/{row.possible} retained fields matched the answer key.{" "}
        {row.proposalCells > 0 && (
          <>
            {row.proposed}/{row.proposalCells} fields matched in model proposals
            on the invoices that used the reader.
          </>
        )}
      </p>
      <p>
        {direct &&
          !direct.issues.length &&
          !row.issues.length &&
          row.arm !== "direct" && (
            <b>
              {direct.calls - row.calls} fewer generations than always calling
              NuExtract.{" "}
            </b>
          )}
        {duration(row.totalMs)} across all invoices. Local provider fees $0.
        Hardware and energy excluded.
      </p>
      {row.arm === "direct" && (
        <p>
          The direct run requires agreement with the source reader.{" "}
          {
            row.cases.filter((c) =>
              c.differences.some((field) => field === "terms"),
            ).length
          }{" "}
          proposals differed on payment terms. Open the outcomes below for the
          fields involved.
        </p>
      )}
      <div className="cohorts">
        {[
          ["Unfamiliar layouts", row.cases.slice(0, 9)],
          ["Recognised layouts", row.cases.slice(9)],
        ].map(([label, group]) => {
          const subset = group as typeof row.cases;
          return (
            <div key={String(label)}>
              <b>{String(label)}</b>
              <small>
                {subset.filter((c) => c.correct).length}/{subset.length} correct
                · {subset.filter((c) => c.actual === "REVIEW").length} in review
              </small>
            </div>
          );
        })}
      </div>
      <details>
        <summary>Inspect {row.n} outcomes and exceptions</summary>
        <label>
          <input
            type="checkbox"
            checked={misses}
            onChange={(e) => filter(e.target.checked)}
          />{" "}
          Decision mismatches only
        </label>
        <div className="scroll">
          <table>
            <thead>
              <tr>
                {[
                  "Case",
                  "Expected",
                  "Observed",
                  "Reader",
                  "Order advice",
                  "Generations",
                  "Time",
                  "Failed checks",
                  "Proposal vs retained",
                ].map((x) => (
                  <th key={x}>{x}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {visible.map((c) => (
                <tr key={c.case}>
                  <td>{c.case}</td>
                  <td>{c.expected}</td>
                  <td className={c.correct ? "" : "warn"}>{c.actual}</td>
                  <td>{c.route}</td>
                  <td>{c.advice.join(", ") || "—"}</td>
                  <td>{c.calls}</td>
                  <td>{duration(c.ms)}</td>
                  <td>{[...new Set(c.failed)].join(", ") || "—"}</td>
                  <td>
                    {c.calls
                      ? c.differences
                          .map((k) => k.replace("items.0.", "line 1 · "))
                          .join(", ") || "Agreement"
                      : "No generation"}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        {!visible.length && <p>No mismatches in this selection.</p>}
      </details>
      <details>
        <summary>
          Extraction cache · {cache.hits.length}/{cache.n} reused
        </summary>
        <p>
          Separate rules-only replay with identical decisions on two fresh
          ledgers. The empty cache took {duration(cache.empty.medianMs)} at the
          median and {duration(cache.empty.p95Ms)} at P95. With eligible fields
          cached, these were {duration(cache.seeded.medianMs)} and{" "}
          {duration(cache.seeded.p95Ms)}. Purchase order and payment checks ran
          again.
        </p>
      </details>
      <details>
        <summary>How to interpret this run</summary>
        <p>
          Linux CPU, local Ollama Q4_K_M, sequential runs with a shared model
          service. First loads affect latency. RSS sums process samples and can
          count shared pages twice. Both hybrids use BGE and GLiNER. No hosted
          provider or Jev measurement.
        </p>
        <p>
          Cases M1–M9 test unfamiliar layouts. M10–M15 test recognised layouts.
          Each case scores nine labelled fields. Direct scores the model
          proposal, hybrids score the fields retained after source checks. Extra
          rows or line references are flagged separately. PO links count exact
          sets, including an expected empty set. Only deterministic controls can
          approve.
        </p>
        <small>Run fingerprint · {snapshot.manifest}</small>
      </details>
    </section>
  );
}
