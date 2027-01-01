import { nav, descriptions } from "../data/navigation";
import React, { useEffect, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import {
  FileUp,
  Inbox,
  Landmark,
  SlidersHorizontal,
  Activity,
  FlaskConical,
  ArrowLeft,
  Files,
} from "lucide-react";
import { Procurement } from "../pages/Procurement";
import { ChartColumn } from "lucide-react";
import { api, switchUser } from "../services/workspace";
import { Brand } from "./ui";
import {
  LayoutDashboard,
  Menu,
  ChevronsUpDown,
  X,
  ChevronDown,
  RefreshCw,
  CircleHelp,
} from "lucide-react";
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
function Help({ close }: any) {
  const el = React.useRef<HTMLDialogElement>(null);
  useEffect(() => {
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
        Open Process invoice and choose a sample. Select a workflow stage to
        inspect the source and checks. Open the review queue for an exception.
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
  const [receipts, show] = useState(false);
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
export function AppFrame({
  d,
  page,
  id,
  open,
  staff,
  review,
  drawer,
  setDrawer,
  info,
  setInfo,
  children,
}: any) {
  const member = d.access;
  const mobile = React.useRef<HTMLButtonElement>(null);
  const pane = React.useRef<HTMLElement>(null);
  useEffect(() => {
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
  useEffect(() => {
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
      className={"frame" + (drawer ? " drawer" : "")}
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
      <header inert={drawer || undefined}>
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
        <Brand />
        <span className="deskLabel">Accounts payable</span>
        <div className="right">
          <span className="env">
            {d.publicDemo ? "Public demo" : staff ? "Team sandbox" : "Sandbox"}
          </span>
          <Monitor demo={!staff} role={member.role} />
        </div>
        <div className="rail-end">
          <button
            className="link"
            aria-label="Workspace guide"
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
              <small>{staff ? member.role : "Finance"}</small>
            </div>
          </div>
          {staff && (
            <button
              className="link"
              aria-label="Switch user"
              onClick={() => switchUser()}
            >
              <ChevronsUpDown />
              <span>Switch user</span>
            </button>
          )}
        </div>
      </header>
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
      </aside>
      <main inert={drawer || undefined}>
        <article id="content" tabIndex={-1} key={page + id}>
          <div className="top">
            <div>
              <h1>{id ? "Invoice inspection" : nav[page]}</h1>
              {!id && <p>{descriptions[page]}</p>}
            </div>
            {page === 1 && (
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
