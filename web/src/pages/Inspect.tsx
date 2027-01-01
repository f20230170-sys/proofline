import { useInvoice } from "../hooks/useInvoice";
import {
  InvoicePreview,
  useInvoicePreview,
} from "../components/InvoicePreview";
import { DecisionEvidence } from "../components/DecisionEvidence";
import { ReviewDecision } from "../components/ReviewDecision";
import { SupplierVolume } from "../components/ReadingEvidence";
import { clean, issues } from "../utils/reviewer";
import { RunPanel } from "../components/RunPanel";
import { ArrowDownRight } from "lucide-react";
import { time, money, active } from "../utils/format";
import { ReviewTiming } from "../components/ReviewTiming";
import { Status, Loading } from "../components/ui";
import { api } from "../services/workspace";
import { Workflow } from "../components/workflow";
import { PolicyEvidence } from "../PolicyEvidence";
export function Inspect({ id, run, goBack, member, stage }: any) {
  const { r, streamData, error, refetch } = useInvoice(id);
  const preview = useInvoicePreview(id, r?.ex, r?.status);
  const { locate } = preview;
  if (error) return <Loading error={error.message} retry={refetch} />;
  if (!r) return <Loading message="Reading invoice…" />;
  const ex = r.ex || {};
  const staff = member.role !== "demo";
  const severalOrders = new Set((r.alloc || []).map((a: any) => a.po)).size > 1;
  const findings = issues(r);
  return (
    <>
      <section
        id="decision"
        className={"decision " + r.status}
        key={r.status}
        aria-live="polite"
      >
        <div className="bar">
          <h3>{r.file}</h3>
          <Status s={r.status} />
        </div>
        {active(r.status) ? (
          <RunPanel picked={r} job={{ ...r, id }} events={streamData} />
        ) : r.status === "REVIEW" && findings.length ? (
          <div className="whyReview">
            <h3>What needs checking</h3>
            {findings.map(([label, body]) => (
              <div key={label}>
                <b>{label}</b>
                <span>{body}</span>
              </div>
            ))}
          </div>
        ) : (
          <p>{clean(r.reason)}</p>
        )}
        {active(r.status) && (
          <small>
            Decisions appear only after checks are recorded. You may leave this
            page.
          </small>
        )}
        {r.status === "REVIEW" && (
          <a className="jump" href="#review">
            Resolve exception <ArrowDownRight size={14} />
          </a>
        )}
        {ex.data && (
          <div className="facts">
            {[
              ["Vendor", ex.data.name, "name"],
              ["Invoice", ex.data.number, "number"],
              ["Purchase order", r.po || ex.data.po, "po"],
              ["Net", ex.data.subtotal, "subtotal"],
              ["Tax", ex.data.tax, "tax"],
              ["Amount", ex.data.total, "total"],
            ].map(([label, v, k], i) => (
              <button
                className="fact"
                disabled={!ex.sources?.[k]}
                key={k}
                onClick={() => locate(k)}
              >
                <small>{label}</small>
                <b>{i > 2 ? money(v, ex.data.currency) : v || "—"}</b>
                {ex.sources?.[k]?.confidence != null && (
                  <small>OCR {ex.sources[k].confidence}</small>
                )}
              </button>
            ))}
          </div>
        )}
        {r.reviews.length > 0 && (
          <details>
            <summary>Review history ({r.reviews.length})</summary>
            {r.reviews.map((entry: any, n: number) => (
              <p key={n}>
                <b>{entry.actor}</b> · {entry.role} · {entry.action} ·{" "}
                {time(entry.time)}
                <br />
                {entry.note}
              </p>
            ))}
          </details>
        )}
        {r.status === "APPROVED" && severalOrders && (
          <div>
            <h3>Posted allocations</h3>
            {r.alloc.map((a: any) => (
              <p key={a.po + ":" + a.sku}>
                <b>{a.po}</b> · {a.sku} · Qty {a.qty} ·{" "}
                {money(a.net, ex.data.currency)} net
              </p>
            ))}
          </div>
        )}
        {r.alerts?.length > 0 && (
          <p>
            Priority {r.priority}/100 · {r.alerts.join(" · ")}
          </p>
        )}

        <ReviewTiming job={r} />
        <SupplierVolume evidence={r.frequency} />
      </section>
      <Workflow job={r} events={streamData} locate={locate} stage={stage} />
      <InvoicePreview ex={ex} preview={preview} />
      <PolicyEvidence key={r.id} job={r} api={api} />
      <DecisionEvidence job={r} />
      {r.status === "FAILED" && (
        <section>
          <h3>Processing failed</h3>
          <p>No allocation was made.</p>
          {r.retryable === false || (staff && member.role !== "manager") ? (
            <button onClick={() => goBack()}>Upload a readable PDF</button>
          ) : (
            <button
              onClick={() =>
                run(async () => {
                  await api("/invoices/" + id + "/reprocess", {});
                  await refetch();
                })
              }
            >
              Retry processing
            </button>
          )}
        </section>
      )}
      {r.status === "REVIEW" && (
        <ReviewDecision
          id={id}
          job={r}
          member={member}
          run={run}
          refetch={refetch}
        />
      )}
    </>
  );
}
