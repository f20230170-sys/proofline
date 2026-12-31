import { useState } from "react";
import { PolicySearch } from "../PolicyEvidence";
import { api } from "../services/workspace";
import { stamp } from "../utils/format";
import { Status } from "../components/ui";
function Controls({ d, jobs, open }: any) {
  const [outcomeFilter, filterBy] = useState("");
  const [term, set] = useState("");
  const [filter, choose] = useState(""),
    [id, focus] = useState("");
  const results = jobs.filter(
    (j: any) => Object.keys(j.insights.controls).length,
  );
  const selected = results.find((a: any) => a.id === id) ?? results[0];
  const groups = [
    "Source & identity",
    "Duplicates & revisions",
    "Purchase orders",
    "Amounts & tax",
    "Risk & transaction",
  ];
  const category = (code: string) =>
    groups[[6, 9, 15, 25, 30].findIndex((n) => +code.slice(1) <= n)];
  const entries = Object.entries(d.controls).filter(
    ([code]) => !filter || category(code) === filter,
  );
  const controls = entries
    .filter(
      ([code, c]: any) =>
        !outcomeFilter || selected?.insights.controls[code] === outcomeFilter,
    )
    .filter(([code, c]: any) =>
      (code + " " + c.title + " " + c.expected)
        .toLowerCase()
        .includes(term.trim().toLowerCase()),
    );
  return (
    <section className="validationControls">
      <div className="bar">
        <h2>
          Validation controls{" "}
          <span className="countChip">{Object.keys(d.controls).length}</span>
        </h2>
        {selected && (
          <button className="link" onClick={() => open(1, selected.id)}>
            Inspect evidence ↗
          </button>
        )}
      </div>
      <div className="filters">
        <input
          aria-label="Search controls"
          placeholder="Search by rule or purpose"
          value={term}
          onChange={(e) => set(e.target.value)}
        />
        <select
          aria-label="Control group"
          value={filter}
          onChange={(e) => choose(e.target.value)}
        >
          <option value="">All categories</option>
          {groups.map((t) => (
            <option key={t}>{t}</option>
          ))}
        </select>
        <select
          aria-label="Recorded decision"
          value={selected?.id || ""}
          onChange={(e) => focus(e.target.value)}
        >
          {!selected && <option>No recorded results</option>}
          {results.map((a: any) => (
            <option value={a.id} key={a.id}>
              {a.number || a.file} · {a.id.slice(-6)}
            </option>
          ))}
        </select>
      </div>
      <div className="seg" role="group" aria-label="Filter checks by result">
        {["", "FAIL", "SKIPPED", "PASS"].map((v, i) => (
          <button
            className="outline"
            key={v}
            aria-pressed={outcomeFilter === v}
            onClick={() => filterBy(v)}
          >
            {["All checks", "Failed", "Skipped", "Passed"][i]}{" "}
            {v
              ? entries.filter(
                  ([key]) => selected?.insights.controls[key] === v,
                ).length
              : entries.length}
          </button>
        ))}
      </div>
      {!controls.length && <p role="status">No checks match these filters.</p>}
      <div className="ruleList">
        {groups.map((t) => {
          const matches = controls.filter(([code]) => category(code) === t);
          return (
            (!filter || filter === t) &&
            matches.length > 0 && (
              <div key={t} className="ruleset">
                <h3>
                  {t} <small>{matches.length}</small>
                </h3>
                {matches.map(([code, c]: any) => {
                  const outcome = selected?.insights.controls[code];
                  return (
                    <details
                      key={code}
                      open={term !== "" && controls.length === 1}
                    >
                      <summary>
                        <span className="mono">{code}</span>{" "}
                        <span className="ruleName">{c.title}</span>
                        <span className={outcome || "dim"}>
                          {outcome === "PASS"
                            ? "Passed"
                            : outcome === "FAIL"
                              ? "Failed"
                              : outcome === "SKIPPED"
                                ? "Skipped"
                                : "Not evaluated"}
                        </span>
                      </summary>
                      <p>{c.expected}</p>
                      {code === "R16" && <a href="#price">Edit tolerance</a>}
                      <p>
                        Evidence: {c.source} ·{" "}
                        {c.fields || "Document and register"}
                      </p>
                      <small>
                        {code === "R26"
                          ? "Conditional history check"
                          : "Required for posting"}{" "}
                        · Rule {c.version} · Depends on{" "}
                        {c.prerequisites || "no other control"}
                        {code === "R16" ? " · ±" + d.rules.tolerance + "%" : ""}
                      </small>
                      {selected && (
                        <button
                          className="link"
                          onClick={() => open(1, selected.id)}
                        >
                          View recorded decision
                        </button>
                      )}
                    </details>
                  );
                })}
              </div>
            )
          );
        })}
      </div>
    </section>
  );
}
export function Rules({
  page,
  confirm,
  setToast,
  open,
  jobs,
  d,
  tol,
  setTol,
  run,
  manage,
  staff,
  sim,
  simulate,
}: any) {
  const [price, setPrice] = useState("1000");
  const [changedOnly, showChanged] = useState(false);
  const [testing, test] = useState(false);
  const valid = price !== "" && +price > 0 && +price <= 1e12;
  const adjust = (v: string) => {
    setTol(v);
    simulate(null);
  };
  const changes = sim?.filter((r: any) => r.before !== r.after);
  const preview = async () => {
    test(true);
    try {
      await run(async () =>
        simulate(await api("/simulations?tolerance=" + tol)),
      );
    } finally {
      test(false);
    }
  };
  return (
    <>
      <section className="priceCard" id="price">
        <div className="bar">
          <h2>Unit price tolerance</h2>
          <span className="env">R16 · Active version {d.rules.version}</span>
        </div>
        {page === 7 && (
          <div className="callout">
            Read-only · tests R16 and downstream decisions. No register or
            invoice changes.
          </div>
        )}
        <div className="priceGrid">
          <div>
            <div className="bar">
              <b>Current ±{d.rules.tolerance}%</b>
              <strong>Proposed ±{tol}%</strong>
            </div>
            <input
              type="range"
              min="0"
              max="10"
              step=".01"
              aria-label="Proposed price tolerance"
              disabled={testing}
              value={tol}
              onChange={(e) => adjust(e.target.value)}
            />
            <div className="seg">
              {[0, 1, 2, 5, 10].map((v) => (
                <button
                  className="outline"
                  key={v}
                  disabled={testing}
                  aria-pressed={+tol === v}
                  onClick={() => adjust(String(v))}
                >
                  {v === 0 ? "Exact" : v + "%"}
                </button>
              ))}
              <button
                className="link"
                disabled={testing}
                onClick={() => adjust(d.rules.tolerance)}
              >
                Reset
              </button>
            </div>
          </div>
          <div className="priceExample">
            <label>
              Example order price (₹)
              <input
                type="number"
                min="0.01"
                step=".01"
                value={price}
                onChange={(e) => setPrice(e.target.value)}
              />
            </label>
            <small>Illustrative unit price range</small>
            <strong>
              {valid
                ? "₹" +
                  (+price * (1 - Number(tol) / 100)).toFixed(2) +
                  " – ₹" +
                  (+price * (1 + Number(tol) / 100)).toFixed(2)
                : "Enter a positive price"}
            </strong>
            <small>Quantity and net balance limits still apply.</small>
          </div>
        </div>
        <div className="actions">
          <button
            className={page === 5 ? "outline" : ""}
            disabled={testing}
            onClick={preview}
          >
            {testing
              ? "Calculating…"
              : page === 7
                ? "Replay historical decisions"
                : "Preview impact"}
          </button>
          {page === 5 && (
            <button
              disabled={
                !manage || testing || Number(tol) === Number(d.rules.tolerance)
              }
              onClick={() => {
                const save = () =>
                  run(async () => {
                    {
                      await api("/rules", { tolerance: tol }, "PUT");
                      setToast("New policy version saved");
                    }
                  });

                confirm({
                  title: "Save new policy version?",
                  label: "Confirm change",
                  body: (
                    <p>
                      Update the unit price tolerance from ±{d.rules.tolerance}%
                      to ±{tol}% for new decisions. No historical decision will
                      be changed.
                    </p>
                  ),
                  apply: save,
                });
              }}
            >
              Save new version
            </button>
          )}
        </div>
        {sim && (
          <>
            <p>
              Read-only. Each unreviewed result is tested against its original
              procurement snapshot. Prior allocations remain fixed.
            </p>
            {sim && (
              <h3>
                {sim.filter((r: any) => r.before !== r.after).length} of{" "}
                {sim.length} decisions would change
              </h3>
            )}
            <button className="link" onClick={() => showChanged(!changedOnly)}>
              {changedOnly ? "Show all results" : "Show changed only"}
            </button>
            {(changedOnly ? changes : sim).map((s: any) => (
              <div className="bar" key={s.id}>
                <button className="link" onClick={() => open(1, s.id)}>
                  {jobs.find((j: any) => j.id === s.id)?.number || s.id}
                </button>
                <div className="actions">
                  <Status s={s.before} /> → <Status s={s.after} />
                </div>
                <small>
                  {s.before === s.after
                    ? "Unchanged"
                    : "R16 replay · different outcome"}
                </small>
              </div>
            ))}
          </>
        )}
        {page === 5 && (
          <details>
            <summary>Policy history ({d.rules.changes.length})</summary>
            {d.rules.changes.map(([t, a, b, user]: any) => (
              <p key={t}>
                {stamp(t)}　{a}% → {b}%{user && staff ? " · " + user : ""}
              </p>
            ))}
          </details>
        )}
      </section>

      {page === 5 && <PolicySearch api={api} />}
      {page === 5 && <Controls {...{ d, jobs, open }} />}
    </>
  );
}
