import { useState, useEffect } from "react";
import { Search, ChevronRight, ChevronLeft } from "lucide-react";
import { money, stamp } from "../utils/format";
import { Status } from "../components/ui";
import { ReviewTiming } from "../components/ReviewTiming";

export function Register({
  search,
  filter,
  page,
  jobs,
  review,
  open,
  initialStatus,
}: any) {
  const [status, select] = useState(initialStatus || ""),
    [vendor, v] = useState(""),
    [day, date] = useState(""),
    [order, sort] = useState(""),
    [offset, move] = useState(0);
  const queue = page === 3;
  useEffect(() => move(0), [status, search, vendor, day, order]);
  const list = queue ? review : jobs;
  const filtered = list.filter(
    (a: any) =>
      (!status || a.status === status) &&
      (!vendor || a.name === vendor) &&
      (!day ||
        new Date(a.created * 1000).toLocaleDateString("sv-SE") === day) &&
      [
        a.number,
        a.po,
        a.id,
        a.file,
        a.source,
        a.name,
        a.status,
        a.reason,
        ...a.fails,
      ]
        .join(" ")
        .toLowerCase()
        .includes(search.trim().toLowerCase()),
  );
  if (order)
    filtered.sort((a: any, b: any) =>
      order === "priority"
        ? b.priority - a.priority
        : order === "vendor"
          ? (a.name || "").localeCompare(b.name || "")
          : order === "old"
            ? a.created - b.created
            : b.created - a.created,
    );
  const last = Math.max(0, Math.ceil(filtered.length / 12) - 1),
    idx = Math.min(offset, last);
  return (
    <section className="register">
      <div className="filters">
        <label className="find">
          <Search />
          <input
            placeholder="Search invoice, vendor, PO or reason"
            aria-label="Search invoices"
            value={search}
            onChange={(e) => filter(e.target.value)}
          />
        </label>
        {!queue && (
          <select
            aria-label="Decision"
            value={status}
            onChange={(e) => select(e.target.value)}
          >
            <option value="">All decisions</option>
            {[
              "APPROVED",
              "REVIEW",
              "REJECTED",
              "FAILED",
              "QUEUED",
              "RUNNING",
            ].map((t) => (
              <option key={t} value={t}>
                {t === "REVIEW" ? "Needs review" : t.toLowerCase()}
              </option>
            ))}
          </select>
        )}
        <select
          aria-label="Vendor"
          value={vendor}
          onChange={(e) => v(e.target.value)}
        >
          <option value="">All vendors</option>
          {Array.from(
            new Set<string>(list.map((a: any) => a.name).filter(Boolean)),
          )
            .sort()
            .map((t) => (
              <option key={t}>{t}</option>
            ))}
        </select>
        <input
          aria-label="Received on"
          title="Received on · browser date"
          value={day}
          onChange={(e) => date(e.target.value)}
          type="date"
        />
        <select
          aria-label="Order by"
          value={order}
          onChange={(e) => sort(e.target.value)}
        >
          <option value="">{queue ? "Deadline first" : "Newest first"}</option>
          <option value="old">Oldest first</option>
          <option value="priority">Highest priority</option>
          <option value="vendor">Vendor A–Z</option>
        </select>
        {(search || status || day || vendor || order) && (
          <button
            className="link"
            onClick={() => {
              filter("");
              date("");
              v("");
              select("");
              sort("");
            }}
          >
            Clear
          </button>
        )}
      </div>
      <Invoices
        rows={filtered.slice(idx * 12, idx * 12 + 12)}
        open={open}
        page={page}
      />
      <div className="bar pages">
        <small>
          {filtered.length} invoices · {idx + 1} / {last + 1}
        </small>
        <div className="actions">
          <button
            className="outline"
            disabled={!idx}
            onClick={() => move(idx - 1)}
          >
            <ChevronLeft />
            Previous
          </button>
          <button
            className="outline"
            disabled={idx === last}
            onClick={() => move(idx + 1)}
          >
            Next
            <ChevronRight />
          </button>
        </div>
      </div>
    </section>
  );
}
export function Invoices({ rows, page, open }: any) {
  return (
    <div className="scroll dataGrid" tabIndex={0} aria-label="Invoice results">
      <table>
        <thead>
          <tr>
            {[
              "Invoice",
              "Supplier",
              "Order",
              "Amount",
              ...(page === 3 ? ["Exception", "Review by · IST"] : ["Received"]),
              "Decision",
              "",
            ].map((t) => (
              <th key={t}>{t}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((a: any) => (
            <tr key={a.id} onClick={() => open(1, a.id)}>
              <td>
                <button className="doc-link">{a.number || a.file}</button>
                <small>
                  {a.source}
                  {a.source === "Sample" ? " · Synthetic" : ""}
                </small>
              </td>
              <td>
                <div className="vendor">
                  <span
                    className={"avatar c" + ((a.name || "A").charCodeAt(0) % 5)}
                    aria-hidden="true"
                  >
                    {a.name
                      ?.trim()
                      .split(/\s+/)
                      .slice(0, 2)
                      .map((v: string) => v[0])
                      .join("") || "?"}
                  </span>
                  {a.name || "Unknown vendor"}
                </div>
              </td>
              <td className="mono">{a.po || "—"}</td>
              <td className="amount">{money(a.total, a.currency)}</td>
              {page !== 3 ? (
                <td className="mono dim">{stamp(a.created)}</td>
              ) : (
                <td>
                  <b className="warn">{a.fails?.[0] || "Verify source"}</b>
                  <small>Priority {a.priority}/100</small>
                  <details onClick={(e) => e.stopPropagation()}>
                    <summary>Reason</summary>
                    <p>{a.reason}</p>
                  </details>
                </td>
              )}
              {page === 3 && (
                <td className="deadline-cell">
                  <ReviewTiming job={a} />
                </td>
              )}
              <td>
                <Status s={a.status} />
                {a.frequency?.flagged && (
                  <small className="timing-soon">Frequency alert</small>
                )}
              </td>
              <td>
                <ChevronRight size={16} />
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      {!rows.length && <p className="empty">No invoices here yet.</p>}
    </div>
  );
}
