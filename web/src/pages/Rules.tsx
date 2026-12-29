import { useState } from "react";
import { PolicySearch } from "../PolicyEvidence";
import { api } from "../services/workspace";
import { time } from "../utils/format";
import { Status } from "../components/ui";
function Controls({ d, jobs, open }: any) {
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
  const controls = Object.entries(d.controls).filter(([code, c]: any) =>
    (code + " " + c.title + " " + c.expected)
      .toLowerCase()
      .includes(term.toLowerCase()),
  );
  return (
    <section>
      <div className="bar">
        <h2>Validation controls · {Object.keys(d.controls).length}</h2>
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
      <p>
        Current definitions · outcomes come from the selected invoice’s recorded
        policy. A skipped check is not a pass.
      </p>
      {groups.map((t, i) => {
        const rows = controls.filter(
          ([code]) =>
            [6, 9, 15, 25, 30].findIndex((n) => +code.slice(1) <= n) === i,
        );
        return (
          (!filter || filter === t) &&
          rows.length > 0 && (
            <div key={t} className="ruleset">
              <h3>{t}</h3>
              {rows.map(([code, c]: any) => {
                const outcome = selected?.insights.controls[code];
                return (
                  <details key={code}>
                    <summary>
                      <span className="mono">{code}</span> {c.title}{" "}
                      <span className={outcome || "dim"}>
                        {outcome || "Not evaluated"}
                      </span>
                    </summary>
                    <p>{c.expected}</p>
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
      {!controls.length && <p>No controls match this search.</p>}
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
  return (
    <>
      {page === 5 && <PolicySearch api={api} />}

      <section>
        <h3>Unit price tolerance</h3>
        {page === 7 && (
          <div className="callout">
            Read-only · tests R16 and downstream decisions. No register or
            invoice changes.
          </div>
        )}
        <p>
          R16 · Active policy v{d.rules.version} · ±{d.rules.tolerance}%.
          Remaining quantity and net balance limits always apply.
        </p>
        <input
          type="range"
          min="0"
          max="10"
          step=".25"
          aria-label="Proposed price tolerance"
          value={tol}
          onChange={(e) => {
            setTol(e.target.value);
            simulate(null);
          }}
        />{" "}
        ±{tol}%{" "}
        <button
          disabled={page !== 7 && !manage}
          onClick={() => {
            const save = () =>
              run(async () => {
                if (page === 7)
                  simulate(await api("/simulations?tolerance=" + tol));
                else {
                  await api("/rules", { tolerance: tol }, "PUT");
                  setToast("New policy version saved");
                }
              });
            if (page === 7) void save();
            else
              confirm({
                title: "Save new policy version?",
                label: "Confirm change",
                body: (
                  <p>
                    Update the unit price tolerance from ±{d.rules.tolerance}%
                    to ±{tol}% for new decisions. No historical decision will be
                    changed.
                  </p>
                ),
                apply: save,
              });
          }}
        >
          {page === 7 ? "Replay historical decisions" : "Save new version"}
        </button>
        {page === 7 ? (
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
            {sim &&
              sim.map((s: any) => (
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
        ) : (
          <>
            <h3>Policy history</h3>
            {d.rules.changes.map(([t, a, b, user]: any) => (
              <p key={t}>
                {time(t)}　{a}% → {b}%{user && staff ? " · " + user : ""}
              </p>
            ))}
          </>
        )}
      </section>

      {page === 5 && <Controls {...{ d, jobs, open }} />}
    </>
  );
}
