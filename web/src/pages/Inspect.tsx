import { explain,readerName } from "../utils/language";
import { fieldName, clean, issues, draftFor } from "../utils/reviewer";
import { RunPanel } from "../components/RunPanel";
import { useState as state, useEffect as effect } from "react";
import { useQuery } from "@tanstack/react-query";
import {
  ChevronLeft,
  ChevronRight,
  ArrowDownRight,
  CheckCircle2,
  AlertTriangle,
  ZoomIn,
  ZoomOut,
} from "lucide-react";
import { time, money, active } from "../utils/format";
import { ReviewTiming } from "./Register";
import { Status, Confirm, Loading } from "../components/ui";
import { api, base, key, ReviewConflict } from "../services/workspace";
import { Workflow } from "../components/workflow";
import { PolicyEvidence } from "../PolicyEvidence";
import { ValidationResults } from "../ValidationResults";
const results: Record<string, string> = {
  escalate: "Another reading needed",
  offline: "Reader unavailable · check the document",
  complete: "Source checks complete",
  corroborated: "Matches the source · review required",
  review: "Check the original",
};
function ReadingPath({ route, cached }: any) {
  if (!route?.steps?.length) return null;
  const match = route.matching;
  const disputed = match?.outcome === "disagreement";
  const manual =
    route.outcome === "review" || disputed || match?.outcome === "ambiguous";
  return (
    <details open={manual}>
      <summary>Extraction evidence{cached ? " · cached" : ""}</summary>
      {route.steps.map((s: any) => (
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
              {readerName(s.model)} ·{" "}
              {results[s.outcome] || explain(s.outcome)}
            </b>
            {s.failed ? (
              <small>{s.reason}</small>
            ) : (
              <>
                <small>
                  {s.supported} of {s.required} fields supported by the document
                </small>
                {s.signals?.length > 0 && (
                  <small>{s.signals.join(" · ")}</small>
                )}
                {s.unconfirmed?.length > 0 && (
                  <small>
                    Check: {s.unconfirmed.map(fieldName).join(", ")}
                  </small>
                )}
                {s.conflicts?.length > 0 && (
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
      {route.identity_conflicts?.length > 0 && (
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
      {route.suggested?.length > 0 && (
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
      {match?.attempts?.map((a: any) => (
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
      {match?.choices?.map((c: any) => (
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
function SupplierVolume({ evidence: f }: any) {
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

export function Inspect({ id, run, goBack, member, stage }: any) {
  const [pg, page] = state(1),
    [field, highlight] = state(""),
    [note, set] = state(""),
    [edit, change] = state(""),
    [po, select] = state(""),
    [url, image] = state(""),
    [events, show] = state<any[]>([]);
  const [zoom, scale] = state(100),
    [previewError, missing] = state(false),
    [ask, confirm] = state<any>(),
    [busy, saving] = state(false);
  const {
    data: r,
    refetch,
    error,
  } = useQuery({
    queryKey: ["detail", id],
    queryFn: () => api("/invoices/" + id),
    refetchInterval: (q) =>
      ["QUEUED", "RUNNING"].includes(q.state.data?.status)
        ? 500
        : q.state.data?.status === "REVIEW"
          ? 30000
          : false,
  });
  effect(() => {
    if (!key) {
      const stream = new EventSource(base + "/invoices/" + id + "/events");
      stream.onmessage = (e) => {
        show(JSON.parse(e.data));
        void refetch();
      };
      stream.addEventListener("complete", () => {
        stream.close();
        void refetch();
      });
      return () => stream.close();
    }
  }, [id, r?.attempt]);
  effect(() => {
    let src = "";
    const ctrl = new AbortController();
    image("");
    missing(false);
    if (!r?.ex?.pages?.length) return;
    fetch(base + "/invoices/" + id + "/page/" + pg + "?field=" + field, {
      signal: ctrl.signal,
      headers: { "X-Workspace-Key": key },
    })
      .then((r) => (r.ok ? r.blob() : null))
      .then((b) => {
        if (ctrl.signal.aborted) return;
        if (b) {
          src = URL.createObjectURL(b);
          image(src);
        } else missing(true);
      })
      .catch(() => {
        if (!ctrl.signal.aborted) missing(true);
      });
    return () => {
      ctrl.abort();
      URL.revokeObjectURL(src);
    };
  }, [pg, field, r?.status]);
  effect(() => {
    const total = r?.ex?.sources?.total;
    if (total?.box && !field) {
      page(total.page);
      highlight("total");
    }
  }, [r?.ex?.sources?.total?.page]);
  if (error) return <Loading error={error.message} retry={refetch} />;
  if (!r) return <Loading message="Reading invoice…" />;
  const ex = r.ex || {};
  const streamData =
    events.length > r.events.length && active(r.status) ? events : r.events;
  const locate = (k: string) => {
    const s = ex.sources?.[k];
    if (!s) return;
    page(s.page);
    highlight(k);
    document.querySelector("#verify")?.scrollIntoView({ block: "start" });
  };
  const sourcePage = ex.pages?.[pg - 1];
  const staff = member.role !== "demo";
  const changed = Boolean(edit || po);
  const overLimit = staff && !r.within_limit;
  const lineOrders =
    ex.data?.items?.some((i: any) => i.po) ||
    Object.keys(ex.sources || {}).some((k) => /^items\.\d+\.po$/.test(k)) ||
    ex.sources?.po?.raw?.includes(",");
  const severalOrders = new Set((r.alloc || []).map((a: any) => a.po)).size > 1;
  const findings = issues(r);
  const held = r.checks.some((c: any) => c.blocking && !c.ok);
  return (
    <>
      {" "}
      {ask && <Confirm {...ask} close={() => confirm(null)} />}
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
      <div className="work" id="verify">
        <div className="documentPane">
          <section>
            <div className="bar">
              <button
                aria-label="Previous page"
                disabled={pg === 1}
                className="outline"
                onClick={() => {
                  highlight("");
                  page(pg - 1);
                }}
              >
                <ChevronLeft />
              </button>
              Page {pg} / {ex.pages?.length || 1}
              <button
                aria-label="Next page"
                disabled={pg >= (ex.pages?.length || 1)}
                className="outline"
                onClick={() => {
                  highlight("");
                  page(pg + 1);
                }}
              >
                <ChevronRight />
              </button>
            </div>
            <div className="actions">
              <button
                className="outline"
                aria-label="Zoom out"
                disabled={zoom <= 75}
                onClick={() => scale(zoom - 25)}
              >
                <ZoomOut />
              </button>
              <button
                className="link"
                aria-label="Reset zoom"
                onClick={() => scale(100)}
              >
                {zoom}%
              </button>
              <button
                aria-label="Zoom in"
                className="outline"
                disabled={zoom >= 200}
                onClick={() => scale(zoom + 25)}
              >
                <ZoomIn />
              </button>
            </div>
            <div className="viewer" tabIndex={0} aria-label="Source PDF">
              {url ? (
                <img
                  id="page-preview"
                  onLoad={({ currentTarget: img }) => {
                    const box = ex.sources?.[field]?.box;
                    const frame = img.parentElement;
                    if (box && frame && ex.sources[field].page === pg) {
                      frame.scrollTop =
                        (img.clientHeight * (box[1] + box[3])) / 2 -
                        frame.clientHeight / 2;
                      frame.scrollLeft =
                        (img.clientWidth * (box[0] + box[2])) / 2 -
                        frame.clientWidth / 2;
                    }
                  }}
                  key={field + pg}
                  style={{ width: zoom + "%" }}
                  alt="Invoice source page"
                  src={url}
                />
              ) : (
                <p>
                  {previewError
                    ? "Page preview unavailable"
                    : ex.pages?.length
                      ? "Rendering source…"
                      : "No preview available yet"}
                </p>
              )}
            </div>
            {field && (
              <p className="focus-field">
                {ex.sources?.[field]?.box ? "Highlighted" : "Selected"} ·{" "}
                {fieldName(field)} · {ex.sources?.[field]?.raw}
              </p>
            )}
            {sourcePage?.route && (
              <p>
                {sourcePage.method === "OCR"
                  ? "OCR" +
                    (sourcePage.rotation
                      ? " · corrected " + sourcePage.rotation + "° clockwise"
                      : "")
                  : "PDF text"}
                {ex.route === "layout-review" && " · Verify changed layout"}
              </p>
            )}
            {sourcePage?.warnings?.map((warning: string) => (
              <p className="attention" key={warning}>
                {clean(warning)}
              </p>
            ))}
            <details>
              <summary>Extracted text</summary>
              <pre>{ex.pages?.map((p: any) => p.text).join("\n")}</pre>
            </details>
          </section>
        </div>
        <div>
          <section className="structured">
            <div className="bar">
              <h3>Extracted fields</h3>
              <small>Select a value to locate it on the PDF</small>
            </div>
            {Object.entries(ex.sources || {}).map(([k, v]: any) => (
              <button
                key={k}
                className="fact"
                aria-label={
                  fieldName(k) +
                  " " +
                  (v.value ?? v.raw ?? "") +
                  " " +
                  (ex.evidence?.[k]?.[1] || "")
                }
                aria-pressed={k === field}
                onClick={() => locate(k)}
              >
                <span>
                  {fieldName(k)}
                  <small>
                    {v.method} · Page {v.page}
                    {v.confidence != null
                      ? " · Confidence " + v.confidence
                      : ""}
                  </small>
                </span>
                <span>
                  {String(v.value ?? v.raw ?? "—")}
                  {v.raw && String(v.raw) !== String(v.value) && (
                    <small>Original: {v.raw}</small>
                  )}
                </span>
              </button>
            ))}
            {!ex.data && <p>No structured values reported yet.</p>}
          </section>
        </div>
      </div>
      <PolicyEvidence key={r.id} job={r} api={api} />
      <section className="checkPanel">
        <h2>Decision evidence</h2>
        <ReadingPath route={ex.routing} cached={ex.cached} />
        <ValidationResults results={r.validation} />
        <div className="checksGrid">
          {[...r.checks]
            .sort((a, b) => Number(a.ok) - Number(b.ok))
            .map((c: any, k: number) => (
              <div className={"row " + (c.ok ? "" : "fail")} key={k}>
                {c.ok ? (
                  <CheckCircle2 size={17} />
                ) : (
                  <AlertTriangle size={17} />
                )}
                <div>
                  <b>
                    {c.rule && c.rule + " · "}
                    {c.label}
                  </b>
                  <small>{clean(c.detail)}</small>
                  {["posting-v1", "posting-v2", "posting-v3"].includes(
                    c.control_version,
                  ) &&
                    !c.ok && (
                      <small>
                        Expected: {c.expected.qty ?? "—"} units ·{" "}
                        {c.expected.net ?? "—"} {c.currency} net. Recorded:{" "}
                        {c.actual.qty ?? "—"} units · {c.actual.net ?? "—"}{" "}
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
        {r.candidates?.map((c: any) => (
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
        <section id="review">
          <div className="bar">
            <h2>Review decision</h2>
            <a href="#verify">Compare with PDF</a>
          </div>
          <div className="reviewColumns">
            <div>
              {staff && (
                <>
                  <p>
                    Submitted by <b>{r.submitted_by}</b>.{" "}
                    {member.role === "maker" ? (
                      "Save corrections for a separate reviewer."
                    ) : (
                      <>Your gross approval limit: {money(member.limit_inr)}.</>
                    )}
                  </p>
                  {!r.can_sign && member.role !== "maker" && (
                    <p>
                      Another reviewer must decide because you submitted or
                      corrected this invoice.
                    </p>
                  )}
                  {r.can_sign && overLimit && (
                    <p>
                      Outside your approval authority. Refer to a manager with a
                      sufficient INR limit.
                    </p>
                  )}
                  {changed && (
                    <p>
                      Save this correction before review. You cannot approve
                      your own edits.
                    </p>
                  )}
                </>
              )}
              <p>
                {held
                  ? "This document needs independent verification. Request clarification or reject it and ask for a replacement. Editing fields cannot clear the hold."
                  : "Verify the source before confirming. Corrections trigger all checks again."}
              </p>
              <details>
                <summary>Suggested clarification draft</summary>
                <p className="letter">{draftFor(r)}</p>
              </details>
              {lineOrders ? (
                <p>
                  Check each line against the original PO references. A single
                  order cannot replace them. No balance changes until every line
                  passes.
                </p>
              ) : (
                <label>
                  Confirmed purchase order
                  <input
                    placeholder="Confirmed PO (optional)"
                    value={po}
                    onChange={(e) => select(e.target.value)}
                  />
                </label>
              )}
              <details>
                <summary>Correct extracted fields</summary>
                <p>
                  Compare each correction with the PDF. Saving reruns the
                  checks.
                </p>
                {(() => {
                  let draft;
                  try {
                    draft = JSON.parse(edit || JSON.stringify(ex.data));
                  } catch {
                    return (
                      <p role="alert">
                        Check the advanced fields before saving.
                      </p>
                    );
                  }
                  if (
                    !draft ||
                    typeof draft !== "object" ||
                    Array.isArray(draft)
                  )
                    return (
                      <p role="alert">Invoice fields must be an object.</p>
                    );
                  return (
                    <div className="corrections">
                      {[
                        "number",
                        "date",
                        "vendor",
                        "name",
                        "currency",
                        "total",
                      ].map((k) => (
                        <label key={k}>
                          {fieldName(k)}
                          <input
                            value={String(draft[k] ?? "")}
                            onChange={(e) =>
                              change(
                                JSON.stringify(
                                  { ...draft, [k]: e.target.value },
                                  null,
                                  2,
                                ),
                              )
                            }
                          />
                          <small>Original · {ex.data?.[k] ?? "—"}</small>
                        </label>
                      ))}
                    </div>
                  );
                })()}
                <details>
                  <summary>Advanced fields</summary>
                  <textarea
                    aria-label="Extracted fields as JSON"
                    rows={15}
                    value={edit || JSON.stringify(ex.data, null, 2)}
                    onChange={(e) => change(e.target.value)}
                  />
                </details>
              </details>
            </div>
            <div>
              <label>
                Decision note · required
                <textarea
                  rows={4}
                  aria-label="Justification for reviewer action"
                  required
                  placeholder="Required justification"
                  value={note}
                  onChange={(e) => set(e.target.value)}
                />
              </label>
              <small>
                {held
                  ? "Approval is blocked until independent verification."
                  : !note.trim()
                    ? "Add a reason to enable available actions."
                    : "You will confirm before saving."}
              </small>
              <div className="reviewActions">
                {(staff
                  ? ["correct", "approve", "reject", "clarify"]
                  : ["approve", "reject", "clarify"]
                ).map((a) => (
                  <button
                    key={a}
                    className={
                      a === "reject"
                        ? "danger"
                        : a === "clarify"
                          ? "outline"
                          : ""
                    }
                    disabled={
                      busy ||
                      !note.trim() ||
                      (a === "approve" && (held || overLimit)) ||
                      (staff &&
                        (a === "correct"
                          ? !changed
                          : changed || (a !== "clarify" && !r.can_sign)))
                    }
                    onClick={() => {
                      const action =
                        a === "approve"
                          ? "Recheck for approval"
                          : a === "correct"
                            ? "Save correction"
                            : a === "reject"
                              ? "Reject invoice"
                              : "Record clarification";
                      confirm({
                        title: action + "?",
                        label: "Confirm " + a,
                        body: (
                          <>
                            <p>
                              {r.file} ·{" "}
                              {money(ex.data?.total, ex.data?.currency)}
                            </p>
                            <p>{note}</p>
                            {changed &&
                              (a === "correct" ||
                                (!staff && a === "approve")) && (
                                <details>
                                  <summary>Proposed changes</summary>
                                  <pre>
                                    {po} {edit}
                                  </pre>
                                </details>
                              )}
                            <p>
                              {a === "approve"
                                ? "All checks will run again. A successful posting consumes PO capacity."
                                : a === "reject"
                                  ? "This records a rejection, not a temporary hold."
                                  : "This records your action in the review history."}
                            </p>
                          </>
                        ),
                        apply: async () => {
                          saving(true);
                          try {
                            await run(async () => {
                              try {
                                await api("/reviews/" + id + "/" + a, {
                                  note,
                                  revision: r.review_revision,
                                  ...(!staff || a === "correct"
                                    ? {
                                        po: po || undefined,
                                        data: edit
                                          ? JSON.parse(edit)
                                          : undefined,
                                      }
                                    : {}),
                                });
                              } catch (error) {
                                // Never carry an old decision into a newer revision.
                                if (error instanceof ReviewConflict) {
                                  await refetch();
                                  select("");
                                  change("");
                                  set("");
                                }
                                throw error;
                              }
                              await refetch();
                              select("");
                              change("");
                              set("");
                            });
                          } finally {
                            saving(false);
                          }
                        },
                      });
                    }}
                  >
                    {a === "correct"
                      ? "Save correction"
                      : a === "approve"
                        ? staff
                          ? "Approve after checks"
                          : "Verify & recheck"
                        : a === "reject"
                          ? "Reject"
                          : "Record clarification request"}
                  </button>
                ))}
              </div>
            </div>
          </div>
        </section>
      )}
    </>
  );
}
