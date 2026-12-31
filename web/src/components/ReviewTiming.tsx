type ReviewSchedule = {
  review_clock?: {
    basis: string;
    at: string;
    state: string;
  };
  terms?: {
    state: string;
    currency?: string;
    potential?: string;
    rate?: string;
    basis?: string;
    deadline?: string;
    due?: string;
  };
};

type QueueDeadlines = {
  overdue: number;
  soon: number;
  active_by_currency: Record<string, string>;
};

const deadlineLabels: Record<string, string> = {
  receipt: "48h review target",
  net: "Net due date",
  discount: "Discount cutoff",
};

export function ReviewTiming({ job }: { job: ReviewSchedule }) {
  const clock = job.review_clock;
  const terms = job.terms;
  const notice: Record<string, string> = {
    verify:
      "Verify terms or amount against the original · excluded from estimates",
    expired: "Discount expired",
    future: "Discount window not yet open",
    closed: "Not in the open review queue",
    missing: "No payment terms found",
  };
  return (
    <div className="timing">
      {clock && (
        <div>
          <b className={"timing-" + clock.state}>
            {clock.state === "overdue"
              ? "Overdue"
              : clock.state === "soon"
                ? "Due within 24h"
                : "Scheduled"}
          </b>
          {" · "}
          {deadlineLabels[clock.basis]} · {clock.at.slice(0, 10)}{" "}
          {clock.at.slice(11, 16)} IST
        </div>
      )}
      {terms?.state === "active" && (
        <div className="estimate">
          Potential saving: {terms.currency} {terms.potential} · {terms.rate}%
          of gross {terms.currency} {terms.basis} through {terms.deadline} IST
        </div>
      )}
      {terms?.due && (
        <small>
          Net due {terms.due}
          {terms.deadline && terms.state !== "active"
            ? ` · ${terms.rate}% through ${terms.deadline} IST`
            : ""}
        </small>
      )}
      {terms && notice[terms.state] && (clock || terms.state !== "missing") && (
        <small>{notice[terms.state]}</small>
      )}
    </div>
  );
}

export function QueueSummary({ summary: v }: { summary: QueueDeadlines }) {
  const totals = Object.entries(v.active_by_currency);
  return (
    <section className="queue-summary" aria-label="Review deadlines">
      <div className="bar">
        <h3>Review deadlines</h3>
        <b className={v.overdue ? "timing-overdue" : ""}>
          {v.overdue} overdue · {v.soon} due within 24h
        </b>
      </div>
      <small>
        Earliest deadline first · India time (IST) · Ties use priority, then
        receipt time.
      </small>
      <div className="estimate">
        {totals.length
          ? "Potential discounts in open reviews: " +
            totals
              .map(([currency, amount]) => `${currency} ${amount}`)
              .join(" · ")
          : "No active discounts in open reviews."}
      </div>
      <small>
        Queue total before search · Estimates only. No approval or balance
        changes.
      </small>
    </section>
  );
}
