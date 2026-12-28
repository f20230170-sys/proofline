import { PolicyEvidence, PolicySearch } from "./PolicyEvidence";
import { ValidationResults } from "./ValidationResults";
import React, { useState as state, useEffect as effect } from "react";
import { createRoot } from "react-dom/client";
import {
  QueryClient,
  QueryClientProvider,
  useQuery,
} from "@tanstack/react-query";
import {
  FileUp,
  Layers,
  Inbox,
  PanelLeft,
  Landmark,
  SlidersHorizontal,
  Activity,
  FlaskConical,
  Plus,
  ArrowUpRight,
  CheckCircle2,
  AlertTriangle,
  XCircle,
  Clock,
  ChevronRight,
  ChevronLeft,
  ArrowLeft,
  Search,
  Files,
  ArrowRight,
  UploadCloud,
  ScanLine,
  ShieldCheck,
} from "lucide-react";
import { BarChart, Bar, ResponsiveContainer, XAxis, Tooltip } from "recharts";
import "./style.css";
const icons = [
  PanelLeft,
  FileUp,
  Files,
  Inbox,
  Landmark,
  SlidersHorizontal,
  Activity,
  FlaskConical,
];
const nav = [
  "Overview",
  "Process invoice",
  "All invoices",
  "Review queue",
  "Procurement",
  "Business rules",
  "AI performance",
  "Policy simulator",
];
const q = new QueryClient();
const base = "/api/v1";
const key = sessionStorage.getItem("key") || "";
class SignInRequired extends Error {}
class ReviewConflict extends Error {}
let namedWorkspace = false;
function switchUser(nextKey = "") {
  sessionStorage.removeItem("key");
  sessionStorage.removeItem("manager");
  if (nextKey) sessionStorage.setItem("key", nextKey);
  location.reload();
}
function SignIn() {
  const [code, setCode] = state("");
  return (
    <main className="signin">
      <form
        onSubmit={(event) => {
          event.preventDefault();
          switchUser(code.trim());
        }}
      >
        <div className="eyebrow">PROOFLINE　 /　 FINANCE</div>
        <h1>Open workspace</h1>
        <label htmlFor="workspace-key">Workspace key</label>
        <input
          id="workspace-key"
          type="password"
          autoComplete="off"
          required
          value={code}
          onChange={(event) => setCode(event.target.value)}
        />
        {key && (
          <p role="alert">Key not recognised. Check your individual key.</p>
        )}
        <button disabled={!code.trim()}>Sign in</button>
      </form>
    </main>
  );
}
async function api(path: string, body?: any, method = "POST", group?: string) {
  const form = body instanceof FormData;
  const res = await fetch(base + path, {
    headers: {
      ...(group ? { "Idempotency-Key": group } : {}),
      "X-Workspace-Key": key,
      "X-Manager-Key": sessionStorage.getItem("manager") || "",
      ...(!form ? { "Content-Type": "application/json" } : {}),
    },
    method: body ? method : "GET",
    body: body ? (form ? body : JSON.stringify(body)) : undefined,
  });
  if (!res.ok) {
    const failure = await res.json().catch(() => null);
    const detail =
      typeof failure?.detail === "string"
        ? failure.detail
        : "Request failed (" + res.status + ")";
    if (res.status === 401) throw new SignInRequired(detail);
    if (
      res.status === 403 &&
      detail === "Manager permission required" &&
      !namedWorkspace
    ) {
      const code = prompt("Manager key");
      if (code) {
        sessionStorage.setItem("manager", code);
        location.reload();
      }
    }
    if (res.status === 409) throw new ReviewConflict(detail);
    throw Error(detail);
  }
  return res.json();
}
const money = (x: any, c = "INR") =>
  x !== undefined && x !== null && x !== ""
    ? (c === "INR" ? "₹" : c + " ") +
      Number(x).toLocaleString("en-IN", { maximumFractionDigits: 2 })
    : "—";
function estimated(calls: any[]) {
  let cost = 0;
  for (const c of calls) {
    if (
      ["GLiNER2.5-Decide", "nuextract3", "nuextract3-image"].includes(c.model)
    )
      continue;
    if (!c.usage || !["gpt-5.4-mini", "gpt-5.4-nano"].includes(c.model))
      return "Unpriced";
    const mini = c.model.endsWith("mini");
    cost +=
      (c.usage.prompt_tokens * (mini ? 0.75 : 0.2) +
        c.usage.completion_tokens * (mini ? 4.5 : 1.25)) /
      1000000;
  }
  return "$" + cost.toFixed(5);
}
const time = (t: number) =>
  new Date(t * 1000).toLocaleTimeString("en-IN", {
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
  });
function Status({ s }: any) {
  const I =
    s === "APPROVED"
      ? CheckCircle2
      : s === "REVIEW"
        ? AlertTriangle
        : s === "REJECTED" || s === "FAILED"
          ? XCircle
          : Clock;
  return (
    <span className={"pill " + s}>
      <I size={14} />
      {s === "REVIEW" ? "Needs review" : s.toLowerCase()}
    </span>
  );
}
type Delivery = {
  group: string;
  busy?: boolean;
  files?: File[];
  error?: string;
  results?: {
    index: number;
    file: string;
    receipt: "ACCEPTED" | "REUSED" | "INVALID" | "CONFLICT";
    id?: string;
    error?: string;
  }[];
};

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

function App() {
  const [delivery, setDelivery] = state<Delivery | null>(null);
  const [page, go] = state(0),
    [id, setId] = state(""),
    [search, filter] = state(""),
    [error, err] = state(""),
    [tol, setTol] = state("2"),
    [sim, simulate] = state<any>(null);
  const {
    data: d,
    error: e,
    refetch,
  } = useQuery({
    queryKey: ["overview"],
    queryFn: () => api("/overview"),
    refetchInterval: 3000,
    retry: false,
  });
  function open(n: number, i = "") {
    go(n);
    setId(i);
    filter("");
    err("");
    window.scrollTo(0, 0);
  }
  async function run(f: () => Promise<any>) {
    try {
      err("");
      await f();
      await refetch();
    } catch (e: any) {
      err(e.message);
    }
  }
  function sample(name: string) {
    run(async () => open(1, (await api("/samples/" + name, {})).id));
  }
  function upload(file: File, po = false) {
    if (!file) return;
    run(async () => {
      const body = new FormData();
      body.append("file", file);
      let res = await api(po ? "/procurement/import" : "/invoices", body);
      if (!po) open(1, res.id);
      else alert(res + " rows imported");
    });
  }
  async function sendBatch(files: File[], group: string) {
    setDelivery({ group, files, busy: true });
    const form = new FormData();
    files.forEach((file) => form.append("files", file));
    try {
      const { results } = await api("/invoices/batch", form, "POST", group);
      setDelivery({ group, results });
      await refetch();
    } catch (cause) {
      // A lost response does not mean the server rolled back. Keep the same
      // file order and request key until the receipt is acknowledged.
      const message =
        cause instanceof Error ? cause.message : "Upload interrupted";
      setDelivery({ group, files, error: message });
    }
  }
  function invoices(input: FileList | null) {
    const files = Array.from(input || []);
    if (!files.length || delivery?.busy) return;
    if (
      files.length > 10 ||
      files.reduce((size, f) => size + f.size, 0) > 36_000_000
    ) {
      err(
        "Split this into smaller batches: up to 10 files and 36 MB per request.",
      );
      return;
    }
    err("");
    setDelivery(null);
    if (files.length === 1) return upload(files[0]);
    const group = crypto.getRandomValues(new Uint32Array(4)).join("-");
    void sendBatch(files, group);
  }
  if (e instanceof SignInRequired) return <SignIn />;
  if (!d) return <main>{e ? e.message : "Opening Proofline…"}</main>;
  const staff = d.access.role !== "demo";
  namedWorkspace = staff;
  const manage = !staff || d.access.role === "manager";
  const jobs = d.jobs,
    byId = new Map(jobs.map((j: any) => [j.id, j])),
    review = d.operations.order.map((id: string) => byId.get(id)),
    approved = jobs.filter((a: any) => a.status === "APPROVED"),
    rejected = jobs.filter((a: any) => a.status === "REJECTED"),
    calls = jobs.flatMap((a: any) => a.calls),
    visible = (page === 3 ? review : jobs).filter((a: any) =>
      JSON.stringify(a).toLowerCase().includes(search.toLowerCase()),
    );
  function list(rows: any[]) {
    return (
      <div className="scroll">
        <table>
          <thead>
            <tr>
              {[
                "Invoice",
                "Supplier",
                "Order",
                "Amount",
                ...(page === 3 ? ["Review by · IST"] : []),
                "Decision",
                "",
              ].map((t) => (
                <th key={t}>{t}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.map((a) => (
              <tr key={a.id} onClick={() => open(1, a.id)}>
                <td>
                  <b>{a.number || a.file}</b>
                  <small>
                    {time(a.created)} · {a.source}
                  </small>
                </td>
                <td>{a.name || "—"}</td>
                <td>{a.po || "—"}</td>
                <td>{money(a.total, a.currency)}</td>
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
  return (
    <>
      <aside>
        <div className="logo">
          <Layers color="#c6f486" size={32} /> Proofline
        </div>
        <div className="cap">WORKSPACE</div>
        {nav.map((n, k) => {
          let Icon = icons[k];
          return (
            <React.Fragment key={n}>
              {k === 4 && <div className="cap">CONTROLS</div>}
              <button
                className={page === k ? "selected" : ""}
                onClick={() => open(k)}
              >
                <Icon size={17} />
                {n}
                {k === 3 && <em>{review.length}</em>}
              </button>
            </React.Fragment>
          );
        })}
        <footer>
          <b>AP workspace</b>
          <small>
            {d.db} · {d.ai ? "AI enabled" : "Local extraction"}
          </small>
        </footer>
      </aside>
      <main>
        <header>
          <span>
            Accounts payable　/　<b>{nav[page]}</b>
          </span>
          {staff ? (
            <div className="staff">
              <span>
                <b>
                  {d.access.org} / {d.access.user}
                </b>{" "}
                · {d.access.role}
              </span>
              <button className="link" onClick={() => switchUser()}>
                Switch user
              </button>
            </div>
          ) : (
            <span className="live">●　{d.ai ? "Reader configured" : "Local mode"}</span>
          )}
        </header>
        <div className="top">
          <div>
            <div className="eyebrow">PROOFLINE　 /　 FINANCE</div>
            <h1>{id ? "Invoice inspection" : nav[page]}</h1>
          </div>
          {page !== 1 ? (
            <button onClick={() => open(1)}>
              <Plus /> Process invoice
            </button>
          ) : (
            <button className="outline" onClick={() => open(id ? 2 : 0)}>
              <ArrowLeft /> {id ? "All invoices" : "Overview"}
            </button>
          )}
        </div>
        {error && <p className="error">{error}</p>}
        {page === 0 && (
          <>
            <div className="stats">
              {[
                ["Received", jobs.length, Files],
                ["Approved", approved.length, CheckCircle2],
                ["Needs review", review.length, Inbox],
                ["Rejected", rejected.length, XCircle],
              ].map(([l, n, I]: any, k) => (
                <button
                  key={l}
                  className="card stat"
                  onClick={() => {
                    open(k === 2 ? 3 : 2);
                    if (k === 1 || k === 3)
                      filter(k === 1 ? "APPROVED" : "REJECTED");
                  }}
                >
                  <span>
                    <I size={18} />
                    {l}
                  </span>
                  <strong>{n}</strong>
                </button>
              ))}
            </div>
            <section className="hero">
              <div>
                <div className="eyebrow">GUIDED DEMO　 /　 01</div>
                <h2>Follow the evidence.</h2>
                <p>
                  Run a six-unit invoice against the last six units on PO-101.
                  Inspect every check and the remaining balance.
                </p>
                <button onClick={() => sample(d.samples[0])}>
                  Process sample <ArrowRight />
                </button>{" "}
                <button className="link" onClick={() => open(1)}>
                  All samples
                </button>
              </div>
              <div className="art">
                <div>
                  <ScanLine size={29} />
                  <hr />
                  <hr />
                  <hr />
                  <b>₹3,54,000</b>
                  <ShieldCheck size={50} />
                </div>
              </div>
            </section>
            <section>
              <div className="bar">
                <h3>Recent invoices</h3>
                <button className="link" onClick={() => open(2)}>
                  View all <ArrowUpRight />
                </button>
              </div>
              {list(jobs.slice(0, 6))}
            </section>
          </>
        )}
        {page === 1 && !id && (
          <>
            <label
              className="drop"
              onDragOver={(e) => e.preventDefault()}
              onDrop={(e) => {
                e.preventDefault();
                invoices(e.dataTransfer.files);
              }}
            >
              <UploadCloud size={34} />
              <h3>Drop invoices or click to browse</h3>
              <span>
                Up to 10 PDFs · 12 MB and 16 pages each · 36 MB per request
              </span>
              <input
                className="file-picker"
                type="file"
                accept=".pdf"
                multiple
                disabled={delivery?.busy}
                onChange={(e) => {
                  invoices(e.currentTarget.files);
                  e.currentTarget.value = "";
                }}
              />
            </label>
            {delivery && (
              <section aria-label="Batch results" aria-live="polite">
                <div className="bar">
                  <h3>Batch results</h3>
                  {!delivery.busy && (
                    <button className="link" onClick={() => setDelivery(null)}>
                      Dismiss
                    </button>
                  )}
                </div>
                {delivery.busy && (
                  <p>Uploading {delivery.files?.length} files…</p>
                )}
                {delivery.error && delivery.files && (
                  <div role="alert">
                    <p>
                      {delivery.error}. Some files may already have arrived.
                    </p>
                    <button
                      className="outline"
                      onClick={() => sendBatch(delivery.files!, delivery.group)}
                    >
                      Retry same batch
                    </button>
                  </div>
                )}
                {delivery.results?.map((row) => {
                  const job = row.id && jobs.find((j: any) => j.id === row.id);
                  return (
                    <div className="bar batch-item" key={row.index}>
                      <div>
                        <b>
                          {row.index + 1}. {row.file}
                        </b>
                        {row.receipt === "REUSED" && (
                          <small>Original job · retry received</small>
                        )}
                        {row.error && <small>{row.error}</small>}
                        {job && <small>{job.reason}</small>}
                      </div>
                      {row.id ? (
                        <div className="row">
                          <Status s={job?.status || "QUEUED"} />
                          <button
                            className="outline"
                            aria-label={`Inspect file ${row.index + 1}: ${row.file}`}
                            onClick={() => open(1, row.id)}
                          >
                            Inspect
                          </button>
                        </div>
                      ) : (
                        <span className="pill FAILED">Not accepted</span>
                      )}
                    </div>
                  );
                })}
              </section>
            )}
            <h3>Test documents</h3>
            <p>
              Samples use the same live ledger as uploads. Run 01 before 06 and
              11. Reject 07 before processing 08.
            </p>
            <div className="grid">
              {d.samples.map((n: string) => (
                <div key={n} className="card sample">
                  <a href={"/samples/" + n} target="_blank">
                    {n}
                  </a>
                  <button className="outline" onClick={() => sample(n)}>
                    Run <ArrowRight />
                  </button>
                </div>
              ))}
            </div>
          </>
        )}
        {id && (
          <Inspect
            member={d.access}
            key={id}
            id={id}
            run={run}
            goBack={() => open(1)}
          />
        )}
        {page === 3 && <QueueSummary summary={d.operations} />}
        {(page === 2 || page === 3) && (
          <section>
            <div className="bar">
              <Search size={18} />
              <input
                placeholder="Search invoice, vendor, PO or reason"
                value={search}
                onChange={(e) => filter(e.target.value)}
              />
            </div>
            {list(visible)}
          </section>
        )}
        {page === 4 && (
          <section>
            <div className="bar">
              <a href="/samples/procurement.xlsx">Workbook template ↗</a>
              {manage && (
                <label className="btn">
                  Import CSV / XLSX
                  <input
                    type="file"
                    hidden
                    onChange={(e) => upload(e.target.files![0], true)}
                  />
                </label>
              )}
            </div>
            <p>
              Import replaces the register. Locked after the first approval. You
              can add tax_id as the last column. Use text to preserve leading
              zeros.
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
                    ].map((x) => (
                      <th key={x}>{x}</th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {d.pos.map((p: any) => (
                    <tr key={p.po + p.sku}>
                      <td>{p.po}</td>
                      <td>
                        {p.vendor}
                        <small>
                          {p.status}
                          {p.tax_id
                            ? " · Tax ID ending " + p.tax_id.slice(-4)
                            : ""}
                        </small>
                      </td>
                      <td>{p.description}</td>
                      <td>
                        {p.qty_left} / {p.quantity}
                      </td>
                      <td>{money(p.price, p.currency)}</td>
                      <td>{money(p.net_left, p.currency)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>
        )}
        {page === 5 && <PolicySearch api={api} />}
        {(page === 5 || page === 7) && (
          <section>
            <h3>Unit price tolerance</h3>
            <p>
              Active policy v{d.rules.version} · ±{d.rules.tolerance}%.
              Remaining quantity and net balance limits always apply.
            </p>
            <input
              type="range"
              min="0"
              max="10"
              step=".25"
              value={tol}
              onChange={(e) => setTol(e.target.value)}
            />{" "}
            ±{tol}%{" "}
            <button
              disabled={page !== 7 && !manage}
              onClick={() =>
                run(async () => {
                  if (page === 7)
                    simulate(await api("/simulations?tolerance=" + tol));
                  else await api("/rules", { tolerance: tol }, "PUT");
                })
              }
            >
              {page === 7 ? "Replay historical decisions" : "Save new version"}
            </button>
            {page === 7 ? (
              <>
                <p>
                  Read-only. Each unreviewed result is tested against its
                  original procurement snapshot. Prior allocations remain fixed.
                </p>
                {sim &&
                  sim.map((s: any) => (
                    <div className="bar" key={s.id}>
                      {s.id}
                      <Status s={s.before} /> → <Status s={s.after} />
                    </div>
                  ))}
              </>
            ) : (
              <>
                <h3>Policy history</h3>
                {d.rules.changes.map(([t, a, b, user]: any) => (
                  <p key={t}>
                    {time(t)}　{a}% → {b}%{user && staff ? " · " + user : ""}
                  </p>
                ))}
              </>
            )}
          </section>
        )}
        {page === 6 && (
          <section>
            <h3>Extraction routes</h3>
            <p>
              {calls.length} recorded provider calls ·{" "}
              {jobs.filter((a: any) => a.cached).length} cache hits ·{" "}
              {
                jobs.filter(
                  (a: any) => a.method === "Local template" && !a.cached,
                ).length
              }{" "}
              local parses
            </p>
            <ResponsiveContainer width="100%" height={200}>
              <BarChart
                data={Array.from(new Set(jobs.map((j: any) => j.method)))
                  .filter(Boolean)
                  .map((m) => ({
                    name: m,
                    count: jobs.filter((j: any) => j.method === m).length,
                  }))}
              >
                <XAxis dataKey="name" />
                <Tooltip />
                <Bar
                  dataKey="count"
                  fill="#187764"
                  maxBarSize={80}
                  radius={6}
                />
              </BarChart>
            </ResponsiveContainer>
            <p>
              Estimated API cost {estimated(calls)} · assumes standard input /
              output rates, excludes local compute and discounts. Run times
              include queue and review time.
            </p>
            <h3>Measured run times</h3>
            {jobs
              .filter((a: any) => a.finished)
              .map((a: any) => (
                <div className="bar" key={a.id}>
                  {a.file}
                  <b>
                    {a.method} {a.cached ? "· cache" : ""}
                  </b>
                  {(a.finished - a.created).toFixed(2)} s
                </div>
              ))}
          </section>
        )}
      </main>
    </>
  );
}
const sourceLabels: Record<string, string> = {
  vendor: "Vendor ID",
  tax_id: "Vendor tax ID",
  date: "Invoice date",
  name: "Vendor name",
  number: "Invoice number",
  po: "PO",
  currency: "Currency",
  total: "Total",
  subtotal: "Subtotal",
  rate: "Tax rate",
  tax: "Tax",
  inclusive: "Tax included",
  sku: "SKU",
  description: "Description",
  qty: "Quantity",
  price: "Unit price",
  net: "Line net",
};
function fieldName(path: string) {
  const parts = path.split(".");
  const label = sourceLabels[parts.at(-1)!] || path;
  return parts[0] === "items"
    ? "Line " + (Number(parts[1]) + 1) + " · " + label
    : label;
}
const results: Record<string, string> = {
  escalate: "Another reading needed",
  offline: "Local only · review required",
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
              {s.model === "local" ? "Local reader" : s.model} ·{" "}
              {results[s.outcome] || s.outcome}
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
            <b>{a.model} · {a.status.replaceAll("_", " ")}</b>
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
const deadlineLabels: Record<string, string> = {
  receipt: "48h review target",
  net: "Net due date",
  discount: "Discount cutoff",
};

function ReviewTiming({ job }: any) {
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
      {notice[terms?.state] && (clock || terms?.state !== "missing") && (
        <small>{notice[terms.state]}</small>
      )}
    </div>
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

function QueueSummary({ summary: v }: any) {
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

function Inspect({ id, run, goBack, member }: any) {
  const [pg, page] = state(1),
    [field, highlight] = state(""),
    [note, set] = state(""),
    [edit, change] = state(""),
    [po, select] = state(""),
    [url, image] = state(""),
    [events, show] = state<any[]>([]);
  const { data: r, refetch } = useQuery({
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
      stream.onmessage = (e) => show(JSON.parse(e.data));
      stream.addEventListener("complete", () => stream.close());
      return () => stream.close();
    }
  }, [id, r?.attempt]);
  effect(() => {
    let src = "";
    fetch(base + "/invoices/" + id + "/page/" + pg + "?field=" + field, {
      headers: { "X-Workspace-Key": key },
    })
      .then((r) => (r.ok ? r.blob() : null))
      .then((b) => {
        if (b) {
          src = URL.createObjectURL(b);
          image(src);
        }
      });
    return () => URL.revokeObjectURL(src);
  }, [pg, field, r?.status]);
  if (!r) return <p>Loading…</p>;
  const ex = r.ex || {};
  const sourcePage = ex.pages?.[pg - 1];
  const staff = member.role !== "demo";
  const changed = Boolean(edit || po);
  const overLimit = staff && !r.within_limit;
  const lineOrders =
    ex.data?.items?.some((i: any) => i.po) ||
    Object.keys(ex.sources || {}).some((k) => /^items\.\d+\.po$/.test(k)) ||
    ex.sources?.po?.raw?.includes(",");
  const severalOrders = new Set((r.alloc || []).map((a: any) => a.po)).size > 1;
  const held = r.checks.some((c: any) => c.blocking && !c.ok);
  return (
    <>
      <section>
        <div className="bar">
          <h3>{r.file}</h3>
          <Status s={r.status} />
        </div>
        <p>{r.reason}</p>
        {staff && r.reviews.length > 0 && (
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
        <PolicyEvidence key={r.id} job={r} api={api} />
        <ReviewTiming job={r} />
        <SupplierVolume evidence={r.frequency} />
        <small>
          {r.id}　·　{r.source}　·　{r.po || "No PO"}　·　{ex.method}
        </small>
      </section>
      <div className="work">
        <div>
          <section>
            <div className="bar">
              <button
                disabled={pg === 1}
                className="outline"
                onClick={() => page(pg - 1)}
              >
                <ChevronLeft />
              </button>
              Page {pg} / {ex.pages?.length || 1}
              <button
                disabled={pg >= (ex.pages?.length || 1)}
                className="outline"
                onClick={() => page(pg + 1)}
              >
                <ChevronRight />
              </button>
            </div>
            {url && (
              <img id="page-preview" alt="Invoice source page" src={url} />
            )}
          </section>
          <section>
            <h3>Source evidence</h3>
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
              <p key={warning}>{warning}</p>
            ))}
            {Object.entries(ex.evidence || {}).map(([k, [n, line]]: any) => (
              <button
                className="fact"
                key={k}
                onClick={() => {
                  page(n);
                  highlight(k);
                  document
                    .querySelector("#page-preview")
                    ?.scrollIntoView({ behavior: "smooth", block: "center" });
                }}
              >
                <span>
                  {k.startsWith("items.") ? (
                    <>
                      Item {Number(k.split(".")[1]) + 1} · {k.split(".")[2]}:{" "}
                      {ex.sources?.[k]?.raw}
                    </>
                  ) : (
                    line
                  )}
                  {ex.sources?.[k]?.value &&
                    ex.sources[k].raw !== ex.sources[k].value && (
                      <small> → {ex.sources[k].value}</small>
                    )}
                </span>
                <small>p. {n}</small>
              </button>
            ))}
            <details>
              <summary>Extracted text</summary>
              <pre>{ex.pages?.map((p: any) => p.text).join("\n")}</pre>
            </details>
          </section>
        </div>
        <div>
          <section>
            <h3>Execution timeline</h3>
            {(events.length > r.events.length ? events : r.events).map(
              (ev: any, k: number) => (
                <div className="step" key={k}>
                  <CheckCircle2 size={15} />
                  {ev.label}
                  <small>{time(ev.time)}</small>
                </div>
              ),
            )}
          </section>
          <section>
            <h3>Decision evidence</h3>
            <ReadingPath route={ex.routing} cached={ex.cached} />
            <ValidationResults results={r.validation} />
            {r.checks.map((c: any, k: number) => (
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
                  <small>{c.detail}</small>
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
            {r.candidates?.map((c: any) => (
              <p key={c.po + c.sku}>
                {c.po} · {c.sku} · {c.description}
                <small>
                  Fuzzy {c.score}/100
                  {c.cosine != null && " · BGE cosine " + c.cosine.toFixed(3)}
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
        </div>
      </div>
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
        <section>
          <h3>Review decision</h3>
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
            <p>
              Dear {ex.data.name || "supplier"}, please clarify the following
              for invoice {ex.data.number || r.file}. {r.reason}. Please provide
              supporting documentation so we can complete our checks.
            </p>
          </details>
          {lineOrders ? (
            <p>
              Check each line against the original PO references. A single order
              cannot replace them. No balance changes until every line passes.
            </p>
          ) : (
            <input
              placeholder="Confirmed PO (optional)"
              value={po}
              onChange={(e) => select(e.target.value)}
            />
          )}
          <details>
            <summary>Correct extracted fields</summary>
            <textarea
              rows={15}
              value={edit || JSON.stringify(ex.data, null, 2)}
              onChange={(e) => change(e.target.value)}
            />
          </details>
          <textarea
            placeholder="Required justification"
            value={note}
            onChange={(e) => set(e.target.value)}
          />
          {(staff
            ? ["correct", "approve", "reject", "clarify"]
            : ["approve", "reject", "clarify"]
          ).map((a) => (
            <button
              key={a}
              disabled={
                !note.trim() ||
                (a === "approve" && (held || overLimit)) ||
                (staff &&
                  (a === "correct"
                    ? !changed
                    : changed || (a !== "clarify" && !r.can_sign)))
              }
              onClick={() =>
                run(async () => {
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
                })
              }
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
        </section>
      )}
    </>
  );
}
createRoot(document.getElementById("root")!).render(
  <QueryClientProvider client={q}>
    <App />
  </QueryClientProvider>,
);
