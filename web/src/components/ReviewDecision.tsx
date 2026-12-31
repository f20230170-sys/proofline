import { fieldName, draftFor } from "../utils/reviewer";
import { useState } from "react";
import { money } from "../utils/format";
import { Confirm, type Confirmation } from "./ui";
import { api, ReviewConflict } from "../services/workspace";
type ReviewProps = {
  id: string;
  job: {
    file: string;
    review_revision: number;
    submitted_by?: string;
    within_limit: boolean;
    can_sign: boolean;
    ex?: {
      data?: {
        currency?: string;
        total?: number | string;
        items?: { po?: string }[];
        [field: string]: unknown;
      };
      sources?: Record<string, { raw?: string }>;
    };
    checks: { blocking: boolean; ok: boolean }[];
  };
  member: { role: string; limit_inr?: number };
  run: (change: () => Promise<void>) => Promise<void>;
  refetch: () => Promise<unknown>;
};

export function ReviewDecision({
  id,
  job: r,
  member,
  run,
  refetch,
}: ReviewProps) {
  const ex = r.ex ?? {};
  const [note, set] = useState(""),
    [edit, change] = useState(""),
    [po, select] = useState("");
  const [ask, confirm] = useState<Confirmation | null>(null),
    [busy, saving] = useState(false);
  const staff = member.role !== "demo";
  const changed = Boolean(edit || po);
  const overLimit = staff && !r.within_limit;
  const lineOrders =
    ex.data?.items?.some((i) => i.po) ||
    Object.keys(ex.sources || {}).some((k) => /^items\.\d+\.po$/.test(k)) ||
    ex.sources?.po?.raw?.includes(",");
  const held = r.checks.some((c) => c.blocking && !c.ok);
  return (
    <>
      {ask && <Confirm {...ask} close={() => confirm(null)} />}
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
                    Save this correction before review. You cannot approve your
                    own edits.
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
                Compare each correction with the PDF. Saving reruns the checks.
              </p>
              {(() => {
                let draft;
                try {
                  draft = JSON.parse(edit || JSON.stringify(ex.data));
                } catch {
                  return (
                    <p role="alert">Check the advanced fields before saving.</p>
                  );
                }
                if (!draft || typeof draft !== "object" || Array.isArray(draft))
                  return <p role="alert">Invoice fields must be an object.</p>;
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
                        <small>Original · {String(ex.data?.[k] ?? "—")}</small>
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
                    a === "reject" ? "danger" : a === "clarify" ? "outline" : ""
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
                                      data: edit ? JSON.parse(edit) : undefined,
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
    </>
  );
}
