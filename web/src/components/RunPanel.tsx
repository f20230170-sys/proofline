import { Check, FileText, ArrowUpRight, TriangleAlert, X } from "lucide-react";
import { active, money } from "../utils/format";
import { buildTrace } from "./workflow";
import { Status } from "./ui";

const lanes: [string, number[]][] = [
  ["Read document", [1, 2]],
  ["Verify supplier", [3]],
  ["Match purchase order", [4, 5, 6]],
  ["Validate amounts", [7]],
  ["Check duplicates & risk", [8, 9]],
];
const preview = {
  name: "Dell Technologies",
  number: "INV-505",
  po: "PO-101",
  date: "2026-12-12",
  tax: 54000,
  total: 354000,
  currency: "INR",
};
export function RunPanel({ job, picked, events, inspect }: any) {
  const example = !picked,
    live = job && active(job.status);
  const data = example ? preview : job?.ex?.data || {};
  const trace = job ? buildTrace(job, events) : [];
  const status = job?.status;
  return (
    <div className="run-body">
      <div
        className={
          "slip" +
          (job?.status === "RUNNING" && trace[1]?.state === "In progress"
            ? " scanning"
            : "")
        }
      >
        <div className="mono">
          <FileText />{" "}
          {example
            ? "SAMPLE PDF"
            : live
              ? job.status === "QUEUED"
                ? "QUEUED"
                : "LIVE"
              : job
                ? "RECORDED"
                : "LOADING"}{" "}
          · {picked ? picked.id.slice(-6) : "01"}
        </div>
        <h3>{data.name || picked?.file || "Awaiting document"}</h3>
        <small>{data.number || "No invoice number yet"}</small>
        {[
          ["Order", data.po],
          ["Invoice date", data.date],
          ["Tax", money(data.tax, data.currency)],
          ["Total", money(data.total, data.currency)],
        ].map(([k, v]) => (
          <div className="readout" key={k}>
            <span>{k}</span>
            <b key={v}>{v || "—"}</b>
          </div>
        ))}
        {live && <div className="scanline" />}
      </div>
      <div className="lanes">
        {lanes.map(([name, indices]) => {
          const bad = indices.find((i) =>
            ["Failed", "Rejected", "Needs attention", "Review"].includes(
              trace[i]?.state,
            ),
          );
          const target =
            bad ??
            indices.find((i) => trace[i]?.state !== "Recorded") ??
            indices[0];
          const state = trace[target]?.state;
          const icon =
            state === "Failed" ? (
              <X />
            ) : bad != null ? (
              <TriangleAlert />
            ) : state === "Recorded" ? (
              <Check />
            ) : null;
          return (
            <button
              className={
                "lane " +
                (bad != null
                  ? "issue"
                  : icon
                    ? "done"
                    : state === "In progress"
                      ? "running"
                      : "")
              }
              key={name}
              title={state || "Awaiting evidence"}
              disabled={!job || !inspect}
              onClick={() => inspect(target)}
            >
              <span>{icon}</span>
              {name}
              <small>{state}</small>
            </button>
          );
        })}
        <div className={"verdict " + status}>
          {job ? (
            <>
              <div className="bar">
                <Status s={status} />
                {inspect && (
                  <button className="link" onClick={() => inspect(10)}>
                    Inspect <ArrowUpRight />
                  </button>
                )}
              </div>
              <p>
                {live
                  ? events.at(-1)?.label
                  : job.status === "REVIEW"
                    ? [
                        ...new Set<string>(
                          job.checks
                            ?.filter((x: any) => !x.ok)
                            .map((x: any) => x.label),
                        ),
                      ].join(" · ") || job.reason
                    : job.reason}
              </p>
            </>
          ) : (
            <p>
              {example
                ? "Run this synthetic invoice to see the decision and its supporting evidence."
                : "Waiting for the invoice record…"}
            </p>
          )}
        </div>
      </div>
    </div>
  );
}
