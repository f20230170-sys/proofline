import { ShieldCheck } from "lucide-react";
import { useState as state } from "react";
import { money } from "../utils/format";
import { api } from "../services/workspace";
type Balance = { qty: string | null; net: string | null };
type CheckedLine = {
  ref: number;
  po: string | null;
  sku: string | null;
  currency: string | null;
  status: "BALANCED" | "UNVERIFIED" | "DRIFT";
  issues: string[];
  ordered: Balance;
  prior: Balance;
  posted: Balance;
  expected: Balance;
  recorded: Balance;
  sql_balance: Balance;
  parity: "MATCH" | "INCOMPLETE" | "MISMATCH";
  difference: Balance;
};
type Reconciliation = {
  lines: CheckedLine[];
  status: CheckedLine["status"];
  exceptions: number;
  postings: number;
  unassigned: Record<string, number>;
};

function OrderCheck() {
  const [report, show] = state<Reconciliation>();
  const [failure, fail] = state("");
  const [pending, busy] = state(false);

  const [original, selectOriginal] = state<File>();

  async function check() {
    selectOriginal(undefined);
    busy(true);
    show(undefined);
    fail("");
    try {
      show(await api("/procurement/reconciliation"));
    } catch (err) {
      fail(err instanceof Error ? err.message : "Balance check unavailable");
    } finally {
      busy(false);
    }
  }

  async function confirmOpenings(file: File) {
    const evidence = new FormData();
    evidence.append("file", file);
    busy(true);
    fail("");
    try {
      await api("/procurement/confirm-openings", evidence);
    } catch (err) {
      fail(err instanceof Error ? err.message : "Register check failed");
      busy(false);
      return;
    }
    await check();
  }

  const labels = {
    BALANCED: "Balances match",
    UNVERIFIED: "Opening evidence needed",
    DRIFT: "Investigate differences",
  };
  const exceptions =
    report?.lines.filter((row) => row.status !== "BALANCED") || [];
  const figures = (v: Balance) => (
    <>
      {v.qty ?? "—"}
      <small>{v.net ?? "—"}</small>
    </>
  );
  return (
    <div className="reconcile">
      <div className="bar">
        <button onClick={check} disabled={pending}>
          <ShieldCheck size={16} />
          {pending ? "Checking…" : "Check balances"}
        </button>
        <span role="status">
          {report ? (
            <>
              <strong>{labels[report.status]}</strong> · {report.lines.length}{" "}
              lines · {report.postings} postings · {report.exceptions}{" "}
              exceptions
            </>
          ) : !pending && !failure ? (
            "Compare PO quantities and net amounts with posted invoices."
          ) : null}
        </span>
      </div>
      {failure && <p role="alert">{failure}</p>}
      {report && (
        <>
          {Object.entries(report.unassigned).map(([code, n]) => (
            <p key={code}>
              {code.replaceAll("_", " ").toLowerCase()}: {n}
            </p>
          ))}
          {exceptions.some((row) =>
            row.issues.includes("UNCONFIRMED_LEGACY"),
          ) && (
            <section>
              <h3>Verify opening balances</h3>
              <p>
                Select the original order register, not a current balance
                export. Include only unconfirmed lines. All rows must match.
                This records your confirmation without changing balances or
                releasing invoices.
              </p>
              <label>
                Original register (CSV or XLSX){" "}
                <input
                  type="file"
                  accept=".csv,.xlsx"
                  disabled={pending}
                  onChange={(event) => selectOriginal(event.target.files?.[0])}
                />
              </label>
              <button
                disabled={pending || !original}
                onClick={() => original && confirmOpenings(original)}
              >
                Confirm matching lines
              </button>
            </section>
          )}
          <details open={report.status !== "BALANCED"}>
            <summary>Balance breakdown</summary>
            <p>
              Each column shows units, then net in the order currency. Compare
              the register with the separate SQL line. Difference is recorded
              minus expected. A dash means the value could not be verified. This
              check does not change balances.
            </p>
            <div className="scroll">
              <table aria-label="Balance breakdown">
                <thead>
                  <tr>
                    {[
                      "Order / SKU",
                      "Ordered",
                      "Prior use",
                      "Posted",
                      "Expected left",
                      "Recorded left",
                      "SQL line left",
                      "Difference",
                      "Result",
                    ].map((x) => (
                      <th key={x}>{x}</th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {[
                    ...exceptions,
                    ...report.lines.filter((r) => r.status === "BALANCED"),
                  ].map((row) => (
                    <tr key={row.ref}>
                      <td>
                        {row.po || "Unknown PO"} · {row.currency || "—"}
                        <small>{row.sku || "Unknown item"}</small>
                      </td>
                      <td>{figures(row.ordered)}</td>
                      <td>{figures(row.prior)}</td>
                      <td>{figures(row.posted)}</td>
                      <td>{figures(row.expected)}</td>
                      <td>{figures(row.recorded)}</td>
                      <td>{figures(row.sql_balance)}</td>
                      <td>{figures(row.difference)}</td>
                      <td>
                        {row.status === "BALANCED"
                          ? "Matched"
                          : row.issues.map((issue) => (
                              <small key={issue}>
                                {issue.toLowerCase().replaceAll("_", " ")}
                              </small>
                            ))}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </details>
          <small>Snapshot only. Check again after a posting or import.</small>
        </>
      )}
    </div>
  );
}
export function Procurement({ d, upload, manage, open }: any) {
  const [query, search] = state("");
  const lines = d.pos.filter((p: any) =>
    [p.vendor, p.po, p.sku, p.description]
      .join(" ")
      .toLowerCase()
      .includes(query.toLowerCase()),
  );
  return (
    <section>
      <div className="bar">
        <input
          aria-label="Find a purchase order"
          placeholder="Search vendor, PO or item"
          value={query}
          onChange={(e) => search(e.target.value)}
        />
        <a href="/samples/procurement.xlsx">Workbook template ↗</a>
        {manage && (
          <label className="btn">
            <span>Import CSV / XLSX</span>
            <input
              type="file"
              className="file-picker"
              accept=".xlsx,.csv"
              onChange={(e) => upload(e.target.files![0], true)}
            />
          </label>
        )}
      </div>
      <p>
        Import replaces the register. Locked after the first approval. You can
        add tax_id as the last column. Use text to preserve leading zeros.
      </p>
      {manage && <OrderCheck key={JSON.stringify(d.pos)} />}
      <div className="scroll">
        <table>
          <thead>
            <tr>
              {[
                "Order",
                "Vendor",
                "Item",
                "Available",
                "Unit price",
                "Net left",
                "Linked",
              ].map((x) => (
                <th key={x}>{x}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {lines.map((p: any) => (
              <tr key={p.po + p.sku}>
                <td>
                  <b>{p.po}</b>
                  <small>{p.po_status}</small>
                </td>
                <td>
                  {p.vendor}
                  <small>
                    {p.status}
                    {p.tax_id ? " · Tax ID ending " + p.tax_id.slice(-4) : ""}
                  </small>
                </td>
                <td>
                  {p.description}
                  <small>{p.sku}</small>
                </td>
                <td>
                  {p.qty_left} / {p.quantity}
                  <progress
                    aria-label="Units consumed"
                    max={Number(p.quantity) || 1}
                    value={Number(p.quantity) - Number(p.qty_left)}
                  />
                </td>
                <td>{money(p.price, p.currency)}</td>
                <td>
                  {money(p.net_left, p.currency)}
                  <small>
                    {money(
                      Number(p.quantity) * Number(p.price) - Number(p.net_left),
                      p.currency,
                    )}{" "}
                    consumed
                  </small>
                  <small>
                    {money(Number(p.quantity) * Number(p.price), p.currency)}{" "}
                    original
                  </small>
                </td>
                <td>
                  <button className="link" onClick={() => open(2, "", p.po)}>
                    Invoices
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {!lines.length && <p>No matching purchase orders.</p>}
    </section>
  );
}
