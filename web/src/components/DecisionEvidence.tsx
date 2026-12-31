import type { ComponentProps } from "react";
import { ReadingPath } from "./ReadingEvidence";
import { clean } from "../utils/reviewer";
import { CheckCircle2, AlertTriangle } from "lucide-react";
import { ValidationResults } from "../ValidationResults";

type Balance = { qty?: number | string; net?: number | string };
type Check = {
  ok: boolean;
  rule?: string;
  label: string;
  detail: string;
  control_version?: string;
  expected?: Balance;
  actual?: Balance;
  parity?: string;
  sql_balance?: Balance;
  currency?: string;
};
type OrderCandidate = {
  po: string;
  sku: string;
  description: string;
  score: number;
  cosine?: number | null;
  exact?: boolean;
};
type DecisionRecord = {
  ex?: {
    routing?: ComponentProps<typeof ReadingPath>["route"];
    cached?: boolean;
  };
  validation: ComponentProps<typeof ValidationResults>["results"];
  checks: Check[];
  candidates?: OrderCandidate[];
};
export function DecisionEvidence({ job: r }: { job: DecisionRecord }) {
  const ex = r.ex || {};
  return (
    <section className="checkPanel">
      <h2>Decision evidence</h2>
      <ReadingPath route={ex.routing} cached={ex.cached} />
      <ValidationResults results={r.validation} />
      <div className="checksGrid">
        {[...r.checks]
          .sort((a, b) => Number(a.ok) - Number(b.ok))
          .map((c, k) => (
            <div className={"row " + (c.ok ? "" : "fail")} key={k}>
              {c.ok ? <CheckCircle2 size={17} /> : <AlertTriangle size={17} />}
              <div>
                <b>
                  {c.rule && c.rule + " · "}
                  {c.label}
                </b>
                <small>{clean(c.detail)}</small>
                {["posting-v1", "posting-v2", "posting-v3"].includes(
                  c.control_version ?? "",
                ) &&
                  !c.ok && (
                    <small>
                      Expected: {c.expected?.qty ?? "—"} units ·{" "}
                      {c.expected?.net ?? "—"} {c.currency} net. Recorded:{" "}
                      {c.actual?.qty ?? "—"} units · {c.actual?.net ?? "—"}{" "}
                      {c.currency} net.
                      {c.parity === "MISMATCH" && c.sql_balance && (
                        <>
                          {" "}
                          SQL line: {c.sql_balance.qty ?? "—"} units ·{" "}
                          {c.sql_balance.net ?? "—"} {c.currency} net.
                        </>
                      )}
                    </small>
                  )}
              </div>
            </div>
          ))}
      </div>
      {r.candidates?.map((c) => (
        <p key={c.po + c.sku}>
          {c.po} · {c.sku} · {c.description}
          <small>
            Fuzzy {c.score}/100
            {c.cosine != null && " · Similarity score " + c.cosine.toFixed(3)}
            {c.exact && " · exact product"}
            {" · advisory only"}
          </small>
        </p>
      ))}
      <details>
        <summary>Recorded evidence and model usage</summary>
        <pre>{JSON.stringify(r, null, 2)}</pre>
      </details>
    </section>
  );
}
