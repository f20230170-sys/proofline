import { BenchmarkSummary } from "./BenchmarkSummary";
import { useState } from "react";
import { Download } from "lucide-react";
import evidence from "../data/harbor.json";
import { duration, median } from "../utils/format";

type Invoice = (typeof evidence.cases)[number];
type Arm = "rules" | "hybrid";
const arms = ["rules", "hybrid"] as const;
const titles = { rules: "Rules + RapidFuzz", hybrid: "Hybrid" };
const cases = evidence.cases;
const products = new Map(cases.map((c) => [c.target, c.product]));
const found = (c: Invoice, arm: Arm, k = 1) =>
  c[arm].shown.slice(0, k).includes(c.target);
const count = (test: (row: Invoice) => boolean) => cases.filter(test).length;
const first = (arm: Arm) => count((c) => found(c, arm));
const gain = first("hybrid") - first("rules");
const tests = {
  "All invoices": () => true,
  "Hybrid only · first": (c: Invoice) =>
    found(c, "hybrid") && !found(c, "rules"),
  "Rules only · first": (c: Invoice) =>
    found(c, "rules") && !found(c, "hybrid"),
  "Both missed first": (c: Invoice) =>
    !found(c, "hybrid") && !found(c, "rules"),
  "Both correct first": (c: Invoice) => found(c, "hybrid") && found(c, "rules"),
  "Hybrid only · top five": (c: Invoice) =>
    found(c, "hybrid", 5) && !found(c, "rules", 5),
  "Sent to review": (c: Invoice) => arms.some((a) => c[a].status === "REVIEW"),
};
type Filter = keyof typeof tests;
const metrics: [string, (arm: Arm) => string | number][] = [
  ["Correct first PO", first],
  ["Correct in top five", (a) => count((c) => found(c, a, 5))],
  ["Approved", (a) => count((c) => c[a].status === "APPROVED")],
  ["Held for review", (a) => count((c) => c[a].status === "REVIEW")],
  [
    "Incorrect approvals",
    (a) =>
      count((c) => c[a].status === "APPROVED" && c.expected !== "APPROVED"),
  ],
  ["Median time", (a) => duration(median(cases.map((c) => c[a].ms)))],
];
function rank(c: Invoice, a: Arm) {
  const index = c[a].shown.indexOf(c.target);
  return index < 0 ? "Not in top 5" : "Rank " + (index + 1);
}
function CaseResult({ row }: { row: Invoice }) {
  return (
    <details className="poCase">
      <summary>
        <span className="poText">
          <small>
            {row.id} · {row.vendor}
          </small>
          <strong>{row.billed}</strong>
          <span>
            Target: {row.product} · {row.target}
          </span>
        </span>
        {arms.map((a) => (
          <span key={a} className="poRank" data-hit={found(row, a)}>
            <small>{a === "rules" ? "Rules" : "Hybrid"}</small>
            <b>{rank(row, a)}</b>
          </span>
        ))}
      </summary>
      <div className="poLists">
        {arms.map((a) => (
          <div key={a}>
            <b>{titles[a]}</b>
            <ol>
              {row[a].shown.map((id) => (
                <li key={id} data-hit={row.target === id}>
                  {products.get(id)} · {id}
                  {row.target === id ? " ✓" : ""}
                </li>
              ))}
            </ol>
            <small>
              {row[a].status} · {duration(row[a].ms)}
            </small>
          </div>
        ))}
      </div>
      <small>
        GLiNER response: {row.hybrid.calls[0][1].replaceAll("_", " ")}. The
        highlighted order is the labelled target.
      </small>
    </details>
  );
}

export function HarborResults() {
  const [filter, setFilter] = useState<Filter>("All invoices");
  const [query, search] = useState("");
  const visible = cases.filter(
    (c) =>
      tests[filter](c) &&
      [c.id, c.vendor, c.product, c.target, c.billed].some((t) =>
        t.toLowerCase().includes(query.trim().toLowerCase()),
      ),
  );
  const held = count(
    (c) => c.rules.status === "REVIEW" && c.hybrid.status === "REVIEW",
  );
  const approved = count(
    (c) => c.rules.status === "APPROVED" && c.hybrid.status === "APPROVED",
  );
  return (
    <div className="harbor">
      <div className="bar">
        <h3>Missing PO numbers · {cases.length} invoices</h3>
        <a download href="/harbor-48.zip">
          <Download size={15} aria-hidden="true" /> Download PDFs &amp; results
        </a>
      </div>
      <p>
        Each supplier has eight open orders at the same price. Eight invoices
        repeat the order wording and 40 describe it differently. Neither the PO
        number nor the item code is printed.
      </p>
      <BenchmarkSummary rightBefore={first("rules")} rightAfter={first("hybrid")} total={cases.length} eligible={cases.length} agreed={count(c=>c.rules.status===c.hybrid.status)}/>
      <details className="setupAdvice">
        <summary>Trying these PDFs in Proofline?</summary>
        <p>In a separate demo workspace, open Procurement and append <code>orders.csv</code> from the download before processing the PDFs. Without those suppliers and orders, the invoices can all go to review. The chart shows a recorded test, not your uploads.</p>
      </details>
      <div className="poScore">
        <h3>Correct first suggestion</h3>
        {arms.map((a) => (
          <div className="poSeries" key={a}>
            <span>{titles[a]}</span>
            <progress
              aria-label={titles[a] + " first choice"}
              value={first(a)}
              max={cases.length}
            />
            <b>
              {first(a)} / {cases.length}
            </b>
          </div>
        ))}
        <p>
          <strong>
            {gain > 0
              ? gain + " more"
              : gain < 0
                ? -gain + " fewer"
                : "The same number of"}{" "}
            correct first suggestions with hybrid.
          </strong>{" "}
          Hybrid placed the target in its top five on{" "}
          {count(tests["Hybrid only · top five"])} invoices where rules missed
          it. Both missed first place on {count(tests["Both missed first"])}.
        </p>
      </div>
      <p>
        Both approved the same {approved} invoices and held {held} for review. A
        better suggestion helps the reviewer find an order. It cannot authorise
        posting.
      </p>
      <table aria-label="Purchase order retrieval results">
        <thead>
          <tr>
            <th scope="col">Measure</th>
            <th scope="col">Rules</th>
            <th scope="col">Hybrid</th>
          </tr>
        </thead>
        <tbody>
          {metrics.map(([label, value]) => (
            <tr key={label}>
              <th scope="row">{label}</th>
              {arms.map((a) => (
                <td key={a}>{value(a)}</td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
      <small>
        Harbor 48 v1 · synthetic challenge, separate from Dock 60 and workspace
        filters. Hybrid adds local BGE search and GLiNER advice. Median time
        includes intake through decision on a Linux CPU, excluding model
        startup. These examples test retrieval, not production accuracy.
      </small>
      <div className="poTools">
        <h3>Invoice results</h3>
        <select
          aria-label="Filter PO results"
          value={filter}
          onChange={(e) => setFilter(e.target.value as Filter)}
        >
          {(Object.keys(tests) as Filter[]).map((k) => (
            <option key={k} value={k}>
              {k} ({count(tests[k])})
            </option>
          ))}
        </select>
        <input
          type="search"
          aria-label="Search PO cases"
          value={query}
          onChange={(e) => search(e.target.value)}
          placeholder="Invoice, supplier, description or PO"
        />
      </div>
      <div className="bar">
        <span role="status">
          {visible.length} of {cases.length} invoices
        </span>
        {(query || filter !== "All invoices") && (
          <button
            type="button"
            className="link"
            onClick={() => {
              search("");
              setFilter("All invoices");
            }}
          >
            Clear filters
          </button>
        )}
      </div>
      <div>
        {visible.map((row) => (
          <CaseResult key={row.id} row={row} />
        ))}
        {!visible.length && <p>No invoices match these filters.</p>}
      </div>
    </div>
  );
}
