export function BenchmarkSummary({
  rightBefore,
  rightAfter,
  eligible,
  total,
  agreed,
}: {
  rightBefore: number;
  rightAfter: number;
  eligible: number;
  total: number;
  agreed: number | null;
}) {
  const difference = rightAfter - rightBefore;
  return (
    <div className="benchSummary">
      <div>
        <span>Right order ranked first</span>
        <b>
          {rightBefore} <i>→</i> {rightAfter}
          <small> / {eligible}</small>
        </b>
        <small>Rules first, then hybrid AI</small>
      </div>
      <div>
        <span>Change in correct matches</span>
        <b>
          {difference > 0 ? "+" : ""}
          {difference} <small>invoices</small>
        </b>
        <small>When the PO number is missing</small>
      </div>
      <div>
        <span>Same final decision</span>
        <b>
          {agreed == null ? (
            "—"
          ) : (
            <>
              {agreed}
              <small> / {total}</small>
            </>
          )}
        </b>
        <small>Includes invoices held for review</small>
      </div>
    </div>
  );
}
