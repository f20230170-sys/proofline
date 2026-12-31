import { usage } from "../utils/usage";
import { Calculator, Clock3, Wallet, Percent } from "lucide-react";
import { BusinessCharts } from "../components/BusinessCharts";
import { useState } from "react";
import {
  Files,
  CheckCircle2,
  Inbox,
  CopyCheck,
  Timer,
  Ban,
} from "lucide-react";
import { Metric } from "../components/ui";
import { duration, median, money } from "../utils/format";
import "./manager.css";

export function Manager({ jobs }: any) {
  const [source, setSource] = useState("");
  const [inputs, setInputs] = useState(["10", "6", "600", "", "200", "0"]);
  const selected = jobs.filter((x: any) => !source || x.source === source);
  const rows = selected.filter((x: any) =>
    ["APPROVED", "REJECTED", "REVIEW"].includes(x.status),
  );
  const count = (fn: (x: any) => boolean) => rows.filter(fn).length;
  const n = rows.length;
  const approved = count((x) => x.status === "APPROVED");
  const straight = count(
    (x) => x.status === "APPROVED" && !x.insights.reviewed,
  );
  const held = count((x) => x.status === "REVIEW");
  const times = rows
    .map((x: any) => x.insights.decision_ms)
    .filter(Number.isFinite);
  const charges = rows.flatMap((x: any) => x.calls ?? []);
  const reported = charges.map(usage).filter(Number.isFinite);
  const total = reported.reduce((sum: number, t: number) => sum + t, 0);
  const [manual, exception, rate, , unit, overhead] = inputs.map(Number);
  const automatic = inputs[3] === "";
  const estimateAvailable =
    reported.length > 0 &&
    [4, 5].every(
      (i) =>
        inputs[i].trim() !== "" &&
        +inputs[i] >= 0 &&
        +inputs[i] <= 1e9 &&
        Number.isFinite(+inputs[i]),
    );
  const estimate = estimateAvailable
    ? String(Math.round(((unit * total) / 1e6 + overhead) * 1e6) / 1e6)
    : "";
  const values = [...inputs];
  if (automatic) values[3] = estimate;
  const cost = Number(values[3]);
  const valid = values
    .slice(0, 4)
    .every((x) => x !== "" && Number.isFinite(+x) && +x >= 0 && +x <= 1e9);
  const hours = (n * manual - (n - straight) * exception) / 60;
  const gross = hours * rate;
  const net = gross - cost;
  const ready = valid && n > 0;
  return (
    <>
      <div className="bar">
        <span className="env">
          All time · {n} decisions · {selected.length - n} unfinished or failed
        </span>
        <select
          aria-label="Invoice source"
          value={source}
          onChange={(e) => {
            setSource(e.target.value);
            setInputs((v) => v.map((x, i) => (i === 3 ? "" : x)));
          }}
        >
          <option value="">All sources</option>
          {Array.from(new Set<string>(jobs.map((x: any) => x.source))).map(
            (s) => (
              <option key={s}>{s}</option>
            ),
          )}
        </select>
      </div>
      <div className="metrics decisionStats">
        <Metric
          icon={Files}
          label="Approved"
          value={approved}
          foot={n + " invoice decisions"}
        />
        <Metric
          icon={CheckCircle2}
          label="Auto-approval rate"
          value={n ? Math.round((straight * 100) / n) + "%" : "—"}
          foot={straight + " approved without a reviewer"}
          tone="green"
        />
        <Metric
          icon={Inbox}
          label="Awaiting review"
          value={held}
          foot={
            count(
              (x) =>
                x.status === "REVIEW" && x.review_clock?.state === "overdue",
            ) + " overdue"
          }
          tone="amber"
        />
        <Metric
          icon={Ban}
          label="Rejected"
          value={n - held - approved}
          foot="Of all decisions"
          tone="red"
        />
        <Metric
          icon={CopyCheck}
          label="Possible duplicates"
          value={count((x) => x.insights.duplicate)}
          foot="Reissues included"
        />
        <Metric
          icon={Timer}
          label="Median processing time"
          value={duration(median(times))}
          foot={times.length + " timed invoices"}
        />
      </div>
      <BusinessCharts rows={rows} />
      <small>
        Decision and control rates use {n} decisions. Processing time covers{" "}
        {times.length} invoices, from the start of reading to the first decision. It excludes queue and reviewer wait time. Review reasons use {held} open reviews. A
        single invoice may trigger multiple controls.
      </small>
      <section className="roi">
        <div className="bar">
          <h2>
            <Calculator size={18} /> Return on investment
          </h2>
          <span className="env">Illustrative only</span>
        </div>
        <div className="roiLead">
          <div>
            <small>Reported usage</small>
            <strong>
              {reported.length
                ? total.toLocaleString("en-IN") + " tokens"
                : "Not reported"}
            </strong>
            <small>
              {reported.length} of {charges.length} calls reported usage · {n}{" "}
              decisions
            </small>
          </div>
          <div>
            <small>Estimated model cost</small>
            <strong>
              {estimateAvailable
                ? "₹" + ((total * unit) / 1e6).toFixed(4)
                : "—"}
            </strong>
            <small>Illustrative paid rate · not a bill</small>
          </div>
          <div>
            <small>Break-even cost</small>
            <strong>{valid && n ? money(gross) : "—"}</strong>
            <small>Labour savings before system costs</small>
          </div>
        </div>
        <p>
          Assume a paid reader at ₹200 per million tokens by default. Only
          reported tokens count. Add hosting and setup costs or override the
          total.
        </p>
        <div className="inputs">
          {[
            "Manual minutes per invoice",
            "Minutes per exception",
            "Labour rate (₹/hour)",
            "Model rate (₹/million tokens)",
            "Hosting and setup (₹)",
            "Total system cost (₹)",
          ].map((label, index) => {
            const i = [0, 1, 2, 4, 5, 3][index];
            return (
              <label key={i}>
                {label}
                <input
                  type="number"
                  min="0"
                  max="1000000000"
                  step="any"
                  value={values[i]}
                  placeholder={i === 3 ? "Enter full cost" : "Enter amount"}
                  onChange={(e) =>
                    setInputs(
                      inputs.map((v, j) => (i === j ? e.target.value : v)),
                    )
                  }
                />
              </label>
            );
          })}
        </div>
        <div className="bar roiSource">
          <small>
            {automatic
              ? estimateAvailable
                ? "Calculated from token usage and additional costs. Unreported usage is excluded."
                : "Usage or pricing is missing. Enter a total cost to calculate ROI."
              : "Manual total overrides the token estimate."}
          </small>
          {!automatic && (
            <button
              className="link"
              onClick={() =>
                setInputs(inputs.map((v, i) => (i === 3 ? "" : v)))
              }
            >
              Use token estimate
            </button>
          )}
        </div>
        <div className="forecast" aria-live="polite">
          <div>
            <small>
              <Clock3 size={16} /> Labour hours saved
            </small>
            <b>{ready ? hours.toFixed(1) : "—"}</b>
          </div>
          <div>
            <small>
              <Wallet size={16} /> Net value
            </small>
            <b>{ready ? money(net) : "—"}</b>
          </div>
          <div data-negative={ready && net < 0}>
            <small>
              <Percent size={16} /> Estimated ROI
            </small>
            <b data-roi="">
              {ready && cost > 0
                ? ((100 * net) / cost).toLocaleString("en-IN", {
                    minimumFractionDigits: 1,
                    maximumFractionDigits: 1,
                  }) + "%"
                : "—"}
            </b>
          </div>
        </div>
        <p>
          {!n ? (
            "No decisions for this source."
          ) : !valid ? (
            "Check the inputs and supply a total cost."
          ) : (
            <>
              {cost > gross
                ? "Handling savings fall short of the selected cost. "
                : "Handling savings cover the selected cost. "}
              {cost === 0 ? "ROI requires a positive cost." : ""}
            </>
          )}
        </p>
        <small>
          Manual time for {n} invoices minus handling time for {n - straight}{" "}
          exceptions. Only touchless approvals assume zero handling. ROI divides
          net labour value by system cost. Duplicate amounts and discounts are
          excluded.
        </small>
      </section>
    </>
  );
}
