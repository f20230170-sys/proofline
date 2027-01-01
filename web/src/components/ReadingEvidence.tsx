import { AlertTriangle, CheckCircle2 } from "lucide-react";
import { explain, readerName } from "../utils/language";
import { fieldName } from "../utils/reviewer";

type ReadingRoute = {
  outcome: string;
  steps: {
    model: string;
    outcome: string;
    failed?: boolean;
    reason?: string;
    supported?: number;
    required?: number;
    signals?: string[];
    unconfirmed?: string[];
    conflicts?: string[];
  }[];
  identity_conflicts?: string[];
  suggested?: string[];
  support?: { date?: { label: string; page: number } };
  matching?: {
    outcome: string;
    attempts?: { model: string; status: string; ms: number; score?: number }[];
    choices?: { model: string; po: string; sku: string }[];
  };
};

type SupplierFrequency = {
  vendor: string;
  flagged: boolean;
  recent: number;
  window_days: number;
  baseline: number;
  baseline_weeks: number;
  minimum: number;
  threshold: number;
};

const results: Record<string, string> = {
  escalate: "Another reading needed",
  offline: "Reader unavailable · check the document",
  complete: "Source checks complete",
  corroborated: "Matches the source · review required",
  review: "Check the original",
};
export function ReadingPath({
  route,
  cached,
}: {
  route?: ReadingRoute;
  cached?: boolean;
}) {
  if (!route?.steps?.length) return null;
  const match = route.matching;
  const disputed = match?.outcome === "disagreement";
  const manual =
    route.outcome === "review" || disputed || match?.outcome === "ambiguous";
  return (
    <details open={manual}>
      <summary>Extraction evidence{cached ? " · cached" : ""}</summary>
      {route.steps.map((s) => (
        <div className="row" key={s.model}>
          {s.failed ||
          s.unconfirmed?.length ||
          s.conflicts?.length ||
          s.signals?.length ? (
            <AlertTriangle size={16} />
          ) : (
            <CheckCircle2 size={16} />
          )}
          <div>
            <b>
              {readerName(s.model)} · {results[s.outcome] || explain(s.outcome)}
            </b>
            {s.failed ? (
              <small>{s.reason}</small>
            ) : (
              <>
                <small>
                  {s.supported} of {s.required} fields supported by the document
                </small>
                {!!s.signals?.length && <small>{s.signals.join(" · ")}</small>}
                {!!s.unconfirmed?.length && (
                  <small>
                    Check: {s.unconfirmed.map(fieldName).join(", ")}
                  </small>
                )}
                {!!s.conflicts?.length && (
                  <small>
                    Conflicting readings:{" "}
                    {s.conflicts.map(fieldName).join(", ")}
                  </small>
                )}
              </>
            )}
          </div>
        </div>
      ))}
      {!!route.identity_conflicts?.length && (
        <p>
          Identifier mismatch:{" "}
          {route.identity_conflicts.map(fieldName).join(", ")}. A note cannot
          clear this hold.
        </p>
      )}
      {route.support?.date && route.suggested?.includes("date") && (
        <small>
          Compare {route.support.date.label} on page {route.support.date.page}{" "}
          with the proposed date.
        </small>
      )}
      {!!route.suggested?.length && (
        <p>
          Proposed, not verified: {route.suggested.map(fieldName).join(", ")}
        </p>
      )}
      {match?.outcome === "no_exact_match" && (
        <p>No exact order match. Check the original description and SKU.</p>
      )}
      {disputed && (
        <p>
          PO suggestions disagree. Compare the original line with the order.
        </p>
      )}
      {match?.attempts?.map((a) => (
        <div className="row" key={a.model}>
          <div>
            <b>
              {readerName(a.model)} · {explain(a.status)}
            </b>
            <small>
              {a.ms} ms{a.score != null && " · score " + a.score.toFixed(3)}
              {" · advisory only"}
            </small>
          </div>
        </div>
      ))}
      {match?.choices?.map((c) => (
        <small key={c.model}>
          {c.model} suggested {c.po} · {c.sku}
        </small>
      ))}
      {match?.outcome === "ambiguous" && (
        <p>
          Multiple eligible orders. Select an order using the original document.
        </p>
      )}
    </details>
  );
}
export function SupplierVolume({
  evidence: f,
}: {
  evidence?: SupplierFrequency;
}) {
  if (!f) return null;
  return (
    <details className="volume">
      <summary>
        {f.flagged ? "Unusual invoice frequency" : "Supplier frequency"} ·{" "}
        {f.recent} in {f.window_days} days
      </summary>
      <p>
        {f.vendor} · Includes this invoice and distinct earlier approvals.{" "}
        {f.baseline} in the previous {f.baseline_weeks} weeks.{" "}
        {f.baseline < f.minimum
          ? `Need at least ${f.minimum} prior invoices to compare.`
          : `Alert threshold: ${f.threshold} invoices in ${f.window_days} days.`}{" "}
        Measured at receipt. This signal cannot decide an invoice.
      </p>
    </details>
  );
}
