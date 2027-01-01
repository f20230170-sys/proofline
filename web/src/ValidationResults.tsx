type Result = {
  rule: string;
  title: string;
  outcome: "PASS" | "FAIL" | "SKIPPED";
  reason: string;
  actual: unknown;
  expected: unknown;
  units: string;
  source: string;
  policy_version: number;
  rule_version: string;
  depends_on: string[];
  evidence: { field: string; page?: number }[];
  scanned_pages: number[];
};

function value(input: unknown): string {
  if (input == null) return "Not evaluated";
  if (Array.isArray(input)) return input.map(value).join(" · ");
  if (typeof input === "object")
    return Object.entries(input)
      .map(([k, v]) => k.replaceAll("_", " ") + ": " + value(v))
      .join(", ");
  return String(input) || "Missing";
}

export function ValidationResults({ results }: { results?: Result[] }) {
  if (!results?.length) return null;
  const byOutcome = (state: Result["outcome"]) =>
    results.filter((rule) => rule.outcome === state);
  const failed = byOutcome("FAIL"),
    skipped = byOutcome("SKIPPED"),
    passed = byOutcome("PASS");
  return (
    <details className="validation">
      <summary>
        Validation results · {failed.length} failed · {skipped.length} skipped ·{" "}
        {passed.length} passed
      </summary>
      {[...failed, ...skipped, ...passed].map((row) => {
        const locations = [
          ...new Set(
            row.evidence.map(
              (f) => f.field + (f.page ? " (p. " + f.page + ")" : ""),
            ),
          ),
        ];
        return (
          <details
            key={row.rule}
            data-rule={row.rule}
            data-outcome={row.outcome}
          >
            <summary>
              {row.rule} · {row.title}{" "}
              <span>
                {row.outcome === "SKIPPED"
                  ? "Skipped"
                  : row.outcome === "FAIL"
                    ? "Failed"
                    : "Passed"}
              </span>
            </summary>
            <p>Reason: {row.reason}</p>
            <dl>
              {row.outcome !== "SKIPPED" && (
                <>
                  <dt>Actual</dt>
                  <dd>{value(row.actual)}</dd>
                </>
              )}
              <dt>Expected</dt>
              <dd>
                {value(row.expected)}
                {!["condition", "per observation"].includes(row.units) &&
                  " · " + row.units}
              </dd>
              <dt>Source</dt>
              <dd>{row.source}</dd>
              {!!locations.length && (
                <>
                  <dt>Invoice fields</dt>
                  <dd>{locations.join(" · ")}</dd>
                </>
              )}
              {!!row.scanned_pages?.length && (
                <>
                  <dt>Pages checked</dt>
                  <dd>{row.scanned_pages.join(", ")}</dd>
                </>
              )}
              {!!row.depends_on.length && (
                <>
                  <dt>Depends on</dt>
                  <dd>{row.depends_on.join(", ")}</dd>
                </>
              )}
              <dt>Version</dt>
              <dd>
                Rule {row.rule_version} · Policy {row.policy_version}
              </dd>
            </dl>
          </details>
        );
      })}
    </details>
  );
}
