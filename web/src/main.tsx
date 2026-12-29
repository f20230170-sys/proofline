import React, { useState as state, useEffect as effect } from "react";
import { createRoot } from "react-dom/client";
import {
  QueryClient,
  QueryClientProvider,
  useQuery,
} from "@tanstack/react-query";
import {
  FileUp,
  Inbox,
  PanelLeft,
  Landmark,
  SlidersHorizontal,
  Activity,
  FlaskConical,
  Plus,
  CheckCircle2,
  ArrowLeft,
  Files,
} from "lucide-react";
import { SignIn } from "./pages/SignIn";
import { Procurement } from "./pages/Procurement";
import { Inspect } from "./pages/Inspect";
import { Intake } from "./pages/Intake";
import { Portfolio } from "./pages/Portfolio";
import { Rules } from "./pages/Rules";
import { ChartColumn } from "lucide-react";
import { Manager } from "./pages/Manager";
import { Performance } from "./pages/Performance";
import { Register, QueueSummary } from "./pages/Register";
import {
  api,
  SignInRequired,
  setWorkspace,
  switchUser,
} from "./services/workspace";
import type { Delivery } from "./types/batch";
import { Brand, Loading, Confirm } from "./components/ui";
import {
  LayoutDashboard,
  Menu,
  ChevronsUpDown,
  X,
  ChevronDown,
  ChevronRight,
  RefreshCw,
  CircleHelp,
} from "lucide-react";
import "./style.css";
const icons = [
  LayoutDashboard,
  FileUp,
  Files,
  Inbox,
  Landmark,
  SlidersHorizontal,
  Activity,
  FlaskConical,
  ChartColumn,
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
  "Manager report",
];
const q = new QueryClient();
const descriptions = [
  "Invoice activity and exceptions across your workspace.",
  "Upload PDFs or run a synthetic invoice through the same checks.",
  "Find a document and inspect the evidence behind its decision.",
  "Resolve exceptions in deadline and priority order.",
  "Verify supplier records and available purchase order balances.",
  "Explore the controls behind each invoice decision.",
  "Track reader choices, exceptions and measured usage.",
  "Compare price policies without changing any invoice or balance.",
  "Measured invoice outcomes and a separate labour value estimate.",
];
function Help({ close }: any) {
  const el = React.useRef<HTMLDialogElement>(null);
  effect(() => {
    el.current?.showModal();
  }, []);
  return (
    <dialog aria-label="Workspace guide" ref={el} onCancel={close}>
      <div className="bar">
        <h2>Workspace guide</h2>
        <button aria-label="Close guide" className="link" onClick={close}>
          <X />
        </button>
      </div>
      <p>
        Use Process invoice to submit a PDF. Select a workflow stage to inspect
        the source and checks. Open the review queue for an exception.
      </p>
      <p>
        A suggestion can help identify an order. Only recorded financial
        controls and authorised review can change an allocation.
      </p>
      <small>Use Tab to move, Enter to select and Escape to close menus.</small>
    </dialog>
  );
}
function Monitor({ demo, role }: any) {
  const [receipts, show] = state(false);
  const health = useQuery({
    queryKey: ["heartbeat"],
    queryFn: () => api("/automation/health"),
    refetchInterval: 15000,
    retry: false,
  });
  const local = useQuery({
    queryKey: ["receipts"],
    queryFn: () => api("/automation/receipts"),
    enabled: receipts,
    retry: false,
  });
  const h = health.data;
  return (
    <details
      className="health"
      onToggle={(e) => {
        if (!e.currentTarget.open) show(false);
      }}
    >
      <summary>
        <i
          className={
            health.error ? "red" : h?.worker === "alive" ? "green" : "amber"
          }
        />
        {health.error
          ? "Status unavailable"
          : !h
            ? "Connecting"
            : h.worker === "alive"
              ? "Worker online"
              : h.worker === "stale"
                ? "Worker stale"
                : "No heartbeat"}
        <ChevronDown size={14} />
      </summary>
      <div className="popover">
        <h3>Processing health</h3>
        {health.error ? (
          <p role="alert">Could not reach the worker monitor.</p>
        ) : (
          h && (
            <>
              <p>
                {h.queued} waiting · {h.running} active · {h.failed} failed
              </p>
              <small>
                {h.stale_leases} stalled runs · {h.exhausted_deliveries}{" "}
                exhausted deliveries
              </small>
              <button className="outline" onClick={() => health.refetch()}>
                <RefreshCw /> Check now
              </button>
            </>
          )
        )}
        {(demo || role === "manager") && (
          <>
            <button
              className="link"
              onClick={() => {
                if (receipts) local.refetch();
                show(true);
              }}
            >
              {receipts ? "Refresh receipts" : "View local receipts"}
            </button>
            {receipts && (
              <div>
                {local.error ? (
                  <p role="alert">{local.error.message}</p>
                ) : !local.data ? (
                  "Checking…"
                ) : local.data.length === 0 ? (
                  <p>No receipts recorded.</p>
                ) : (
                  <>
                    <small>
                      Latest {local.data.length} · Local records, not proof of
                      external delivery
                    </small>
                    {local.data.map((c: any) => (
                      <details key={c.key + c.category}>
                        <summary>
                          {c.category} ·{" "}
                          {new Date(c.occurred * 1000).toLocaleString()}
                        </summary>
                        <pre>{JSON.stringify(c.body, null, 2)}</pre>
                      </details>
                    ))}
                  </>
                )}
              </div>
            )}
          </>
        )}
      </div>
    </details>
  );
}
function AppFrame({
  d,
  page,
  id,
  open,
  staff,
  review,
  drawer,
  setDrawer,
  mini,
  fold,
  info,
  setInfo,
  children,
}: any) {
  const member = d.access;
  const mobile = React.useRef<HTMLButtonElement>(null);
  const pane = React.useRef<HTMLElement>(null);
  effect(() => {
    if (!drawer) return;
    const last = document.activeElement as HTMLElement;
    pane.current?.querySelector("button")?.focus();
    const media = matchMedia("(max-width:760px)");
    const resize = () => {
      if (!media.matches) setDrawer(false);
    };
    media.addEventListener("change", resize);
    return () => {
      media.removeEventListener("change", resize);
      last?.focus();
    };
  }, [drawer]);
  effect(() => {
    const close = (e: MouseEvent) => {
      document
        .querySelectorAll<HTMLDetailsElement>(".account[open],.health[open]")
        .forEach((m) => {
          if (!m.contains(e.target as Node)) m.open = false;
        });
    };
    document.addEventListener("click", close);
    return () => document.removeEventListener("click", close);
  }, []);
  return (
    <div
      className={"frame" + (mini ? " compact" : "") + (drawer ? " drawer" : "")}
      onKeyDown={(e) => {
        if (e.key === "Escape") {
          const d = (e.target as HTMLElement).closest("details");
          if (d?.matches(".health,.account")) {
            d.open = false;
            d.querySelector("summary")?.focus();
          }
        }
      }}
    >
      <a className="skip" href="#content">
        Skip navigation
      </a>
      {drawer && (
        <button
          aria-label="Close navigation"
          tabIndex={-1}
          className="scrim"
          onClick={() => setDrawer(false)}
        />
      )}
      <aside
        id="rail"
        ref={pane}
        onKeyDown={(e) => {
          if (drawer && e.key === "Tab") {
            let b = pane.current!.querySelectorAll("button");
            if (!e.shiftKey && document.activeElement === b[b.length - 1]) {
              e.preventDefault();
              b[0].focus();
            } else if (e.shiftKey && document.activeElement === b[0]) {
              e.preventDefault();
              b[b.length - 1].focus();
            }
          }
        }}
      >
        <div className="brand-row">
          <Brand />
          <button
            className="link mobile"
            aria-label="Hide menu"
            onClick={() => setDrawer(false)}
          >
            <X />
          </button>
        </div>
        <nav aria-label="Workspace">
          {nav.map((name, i) => {
            if (i === 8 && staff && member.role !== "manager") return null;
            const Icon = icons[i];
            return (
              <React.Fragment key={name}>
                {[0, 4, 6].includes(i) && (
                  <div className="cap">
                    {i === 0
                      ? "Workspace"
                      : i === 4
                        ? "Controls"
                        : "Intelligence"}
                  </div>
                )}
                <button
                  aria-label={name}
                  title={name}
                  aria-current={page === i ? "page" : undefined}
                  onClick={() => open(i)}
                >
                  <Icon />
                  <span>{name}</span>
                  {i === 3 && <em>{review.length}</em>}
                </button>
              </React.Fragment>
            );
          })}
        </nav>
        <div className="rail-end">
          <button
            className="link"
            title="Workspace guide"
            onClick={() => setInfo(true)}
          >
            <CircleHelp />
            <span>Workspace guide</span>
          </button>
          <div className="profile">
            <div className="avatar">
              {staff ? member.user.slice(0, 2).toUpperCase() : "AP"}
            </div>
            <div>
              <b>{staff ? member.org + " / " + member.user : "AP workspace"}</b>
              <small>{staff ? member.role : "Local demonstration"}</small>
            </div>
          </div>
          {staff && (
            <button
              className="link"
              title="Switch user"
              onClick={() => switchUser()}
            >
              <ChevronsUpDown />
              <span>Switch user</span>
            </button>
          )}
        </div>
      </aside>
      <main inert={drawer || undefined}>
        <header>
          <button
            className="link desktop"
            title={mini ? "Expand sidebar" : "Collapse sidebar"}
            aria-expanded={!mini}
            aria-controls="rail"
            onClick={() => fold(!mini)}
          >
            <PanelLeft size={17} />
          </button>
          <button
            ref={mobile}
            className="mobile link"
            aria-label="Show navigation"
            aria-expanded={drawer}
            aria-controls="rail"
            onClick={() => setDrawer(true)}
          >
            <Menu />
          </button>
          <span className="crumb">
            Accounts payable
            <ChevronRight />
            {nav[page]}
          </span>
          <div className="right">
            <span className="env">
              <FlaskConical />
              {staff ? "Team sandbox" : "Demo workspace"}
            </span>
            <Monitor demo={!staff} role={member.role} />
          </div>
        </header>
        <article id="content" tabIndex={-1} key={page + id}>
          <div className="top">
            <div>
              <h1>{id ? "Invoice inspection" : nav[page]}</h1>
              {!id && <p>{descriptions[page]}</p>}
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
          {children}
        </article>
      </main>
      {info && <Help close={() => setInfo(false)} />}
    </div>
  );
}
function App() {
  const [stage, track] = state<number | null>(null),
    [initialStatus, selectStatus] = state("");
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
    queryFn: () => api("/overview?insights=true"),
    refetchInterval: 3000,
    retry: false,
  });
  function open(
    n: number,
    i = "",
    find = "",
    stage: number | null = null,
    verdict = "",
  ) {
    track(stage);
    selectStatus(verdict);
    go(n);
    setId(i);
    filter(find);
    setDrawer(false);
    simulate(null);
    setTol(d?.rules.tolerance || "2");
    setToast("");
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
  const [manager, requestManager] = state(false);
  effect(() => {
    const ask = () => requestManager(true);
    window.addEventListener("proofline:manager", ask);
    return () => window.removeEventListener("proofline:manager", ask);
  }, []);
  const [drawer, setDrawer] = state(false),
    [mini, fold] = state(false),
    [info, setInfo] = state(false),
    [toast, setToast] = state(""),
    [busy, submitting] = state(false),
    [ask, confirm] = state<any>();
  effect(() => {
    document.title = (id ? "Invoice inspection" : nav[page]) + " · Proofline";
    const close = (ev: KeyboardEvent) => {
      if (ev.key === "Escape") {
        setDrawer(false);
        setInfo(false);
      }
    };
    window.addEventListener("keydown", close);
    return () => window.removeEventListener("keydown", close);
  }, [page, id]);
  effect(() => {
    if (!toast) return;
    const h = setTimeout(() => setToast(""), 4000);
    return () => clearTimeout(h);
  }, [toast]);
  effect(() => {
    if (d?.rules.version) setTol(d.rules.tolerance);
  }, [d?.rules.version]);
  function sample(name: string) {
    if (busy || !name) return;
    submitting(true);
    void run(async () =>
      open(1, (await api("/samples/" + encodeURIComponent(name), {})).id),
    ).finally(() => submitting(false));
  }
  function upload(file: File, po = false) {
    if (!file || busy) return;
    if (po) {
      confirm({
        title: "Replace purchase register?",
        body: (
          <p>
            {file.name} will replace existing procurement data. The server
            checks the import lock before making any changes.
          </p>
        ),
        label: "Replace register",
        apply: () => sendFile(file, true),
      });
      return;
    }
    void sendFile(file, false);
  }
  async function sendFile(file: File, po: boolean) {
    submitting(true);
    try {
      await run(async () => {
        const body = new FormData();
        body.append("file", file);
        let res = await api(po ? "/procurement/import" : "/invoices", body);
        if (!po) open(1, res.id);
        else setToast(res + " rows imported");
      });
    } finally {
      submitting(false);
    }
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
  function invoices(input: File[] | null) {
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
  if (!d) return <Loading error={e?.message} retry={refetch} />;
  const staff = d.access.role !== "demo";
  setWorkspace(staff);
  const manage = !staff || d.access.role === "manager";
  const jobs = d.jobs,
    byId = new Map(jobs.map((x: any) => [x.id, x])),
    review = d.operations.order.map((s: string) => byId.get(s)).filter(Boolean);
  const shared = { d, open, review, jobs, manage, staff, run };
  return (
    <AppFrame
      {...{ ...shared, page, id, drawer, setDrawer, mini, fold, info, setInfo }}
    >
      {manager && (
        <Confirm
          close={() => requestManager(false)}
          title="Manager access required"
          label="Use key"
          body={
            <label>
              Manager key
              <input type="password" id="manager-code" autoComplete="off" />
              <small>
                This reloads the workspace. Repeat the action after signing in.
              </small>
            </label>
          }
          apply={async () => {
            const code = (
              document.getElementById("manager-code") as HTMLInputElement
            ).value.trim();
            if (code) {
              sessionStorage.setItem("manager", code);
              location.reload();
            }
          }}
        />
      )}
      {ask && <Confirm {...ask} close={() => confirm(null)} />}
      {toast && (
        <div role="status" className="toast">
          <CheckCircle2 />
          {toast}
        </div>
      )}
      {(error || e) && (
        <p className="error" role="alert">
          {error || e?.message}
          {e && (
            <button className="outline" onClick={() => refetch()}>
              Retry
            </button>
          )}
        </p>
      )}
      {page === 0 && <Portfolio {...{ ...shared, sample, busy }} />}
      {page === 1 && !id && (
        <Intake
          {...{
            ...shared,
            sample,
            busy,
            invoices,
            delivery,
            queueSet: (names: string[]) =>
              confirm({
                title: "Queue " + names.length + " synthetic invoices?",
                body: (
                  <p>
                    These runs use your configured providers and can change
                    workspace balances. If interrupted, check the list before
                    retrying.
                  </p>
                ),
                label: "Queue set",
                apply: async () => {
                  submitting(true);
                  try {
                    await run(async () => {
                      for (const name of names)
                        await api("/samples/" + encodeURIComponent(name), {});
                      setToast(names.length + " samples submitted");
                    });
                  } finally {
                    submitting(false);
                  }
                },
              }),
            sendBatch,
            setDelivery,
          }}
        />
      )}
      {id && (
        <Inspect
          member={d.access}
          stage={stage}
          key={id}
          id={id}
          run={run}
          goBack={() => open(1)}
        />
      )}
      {page === 3 && <QueueSummary summary={d.operations} />}
      {(page === 2 || page === 3) && (
        <Register
          {...{ ...shared, search, filter, page, initialStatus }}
          key={page}
        />
      )}
      {page === 4 && <Procurement {...{ d, upload, manage, open }} />}
      {(page === 5 || page === 7) && (
        <Rules
          {...{
            ...shared,
            page,
            tol,
            setTol,
            sim,
            simulate,
            confirm,
            setToast,
          }}
        />
      )}
      {page === 8 && manage && <Manager jobs={jobs} open={open} />}
      {page === 6 && <Performance jobs={jobs} open={open} />}
    </AppFrame>
  );
}
createRoot(document.getElementById("root")!).render(
  <QueryClientProvider client={q}>
    <App />
  </QueryClientProvider>,
);
