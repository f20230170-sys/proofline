import { ShieldCheck, Plus, FileUp, RefreshCcw, X, Check } from "lucide-react";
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
const fields = [
  ["vendor_id", "Vendor ID"],
  ["vendor", "Vendor name"],
  ["status", "Vendor status"],
  ["po", "Purchase order number"],
  ["po_status", "Order status"],
  ["currency", "Currency", "INR"],
  ["sku", "Item code (SKU)"],
  ["description", "Item description"],
  ["quantity", "Quantity"],
  ["price", "Unit price"],
  ["prior_qty", "Previously used units", "0"],
  ["prior_net", "Previous spend", "0"],
  ["tax_id", "Tax ID (optional)"],
];

function NewOrder({
  close,
  refresh,
}: {
  close: () => void;
  refresh: () => Promise<unknown>;
}) {
  const [saving, save] = state(false),
    [notice, tell] = state("");
  async function add(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (saving) return;
    const form = event.currentTarget,
      values = new FormData(form);
    const row = fields.map(([key]) => String(values.get(key) ?? "").trim());
    const csv = [
      fields.map(([key]) => key).join(","),
      row.map((x) => '"' + x.replaceAll('"', '""') + '"').join(","),
    ].join("\r\n");
    const body = new FormData();
    body.append(
      "file",
      new File([csv], "single-order.csv", { type: "text/csv" }),
    );
    save(true);
    tell("");
    try {
      const result = await api("/procurement/append", body);
      if (result.added) {
        form.reset();
        tell("Order added. Existing balances are unchanged.");
        await refresh();
      } else tell("This line is already in the register. Nothing changed.");
    } catch (err) {
      tell(err instanceof Error ? err.message : "Could not add order");
    } finally {
      save(false);
    }
  }
  return (
    <form className="newOrder" onSubmit={add} aria-label="Add a purchase order">
      <div className="bar">
        <h3>New purchase order</h3>
        <button
          className="link"
          type="button"
          onClick={close}
          disabled={saving}
          aria-label="Close order form"
        >
          <X size={18} />
        </button>
      </div>
      <div className="orderFields">
        {fields.map(([id, label, start], i) => (
          <label key={id}>
            {label}
            {id === "status" || id === "po_status" ? (
              <select name={id} required defaultValue="">
                <option value="" disabled>
                  Choose status
                </option>
                {(id === "status"
                  ? ["Approved", "Suspended"]
                  : ["Open", "Closed"]
                ).map((t) => (
                  <option key={t}>{t}</option>
                ))}
              </select>
            ) : (
              <input
                name={id}
                required={id !== "tax_id"}
                defaultValue={start}
                autoComplete="off"
                type={i >= 8 && i <= 11 ? "number" : "text"}
                step="any"
                min={i >= 8 && i <= 11 ? "0" : undefined}
                maxLength={200}
              />
            )}
          </label>
        ))}
      </div>
      <div className="bar">
        <button disabled={saving}>
          <Check size={16} /> {saving ? "Adding…" : "Save order"}
        </button>
        <span role="status">
          {notice ||
            "Use a new PO number. For several lines on one order, append them together in a file."}
        </span>
      </div>
    </form>
  );
}

function FileAction({
  replace = false,
  upload,
  disabled = false,
}: {
  replace?: boolean;
  disabled?: boolean;
  upload: (file: File, order: boolean, append: boolean) => void;
}) {
  const Icon = replace ? RefreshCcw : FileUp;
  return (
    <label
      aria-disabled={disabled}
      className={
        "btn orderFile " + (replace ? "outline replaceSheet" : "outline")
      }
    >
      <Icon size={16} />
      {replace ? "Replace register" : "Append CSV / XLSX"}
      <input
        type="file"
        disabled={disabled}
        className="file-picker"
        aria-label={replace ? "Replace from file" : "Append from file"}
        accept=".xlsx,.csv"
        onChange={(e) => {
          const file = e.target.files?.[0];
          e.target.value = "";
          if (file) upload(file, true, !replace);
        }}
      />
    </label>
  );
}
export function Procurement({ d, upload, manage, open, refetch }: any) {
  const [query, search] = state("");
  const [adding, toggle] = state(false);
  const posted = d.jobs.some(
    (j: { status: string }) => j.status === "APPROVED",
  );
  const lines = d.pos.filter((p: any) =>
    [p.vendor, p.po, p.sku, p.description]
      .join(" ")
      .toLowerCase()
      .includes(query.toLowerCase()),
  );
  return (
    <section className="ordersPage">
      <div className="bar orderTools">
        <input
          aria-label="Find a purchase order"
          placeholder="Search vendor, PO or item"
          value={query}
          onChange={(e) => search(e.target.value)}
        />
        {manage && (
          <div className="actions">
            <button aria-expanded={adding} onClick={() => toggle(!adding)}>
              <Plus size={16} /> Add order
            </button>
            <FileAction upload={upload} />
            <FileAction upload={upload} replace disabled={posted} />
          </div>
        )}
      </div>
      {manage && (
        <div className="orderNote">
          <a href="/samples/procurement.xlsx">Workbook template ↗</a>
          <span>
            {posted
              ? "Register locked for replacement after an approval. You can still add new orders."
              : "Append keeps existing orders and balances. Replace removes the current register."}
          </span>
          <details>
            <summary>File requirements</summary>
            <p>
              Use the template headers in CSV or XLSX. Keep IDs as text.
              Optional columns: valid_from and valid_until together, then
              tax_id. Add all lines of a new PO together. Existing lines are
              skipped if identical; conflicting changes stop the entire upload.
            </p>
          </details>
        </div>
      )}
      {manage && adding && (
        <NewOrder
          close={() => toggle(false)}
          refresh={async () => {
            search("");
            await refetch();
          }}
        />
      )}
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
