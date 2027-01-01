import { explain, isInvoiceReader, readerName, searchName } from "../utils/language";
import { clean, issues } from "../utils/reviewer";
import { useState, useEffect } from "react";
import { useQuery } from "@tanstack/react-query";
import {
  Inbox,
  ScanLine,
  BrainCircuit,
  Building2,
  Network,
  ShieldCheck,
  Clock3,
  ArrowUpRight,
  FileCheck2,
  Waypoints,
  ClipboardList,
  GitBranch,
  Activity,
  CopyCheck,
  UserRoundCheck,
  Send,
  Mail,
} from "lucide-react";
import { api } from "../services/workspace";
import { time, duration, human, money, active } from "../utils/format";

type Entry = { label: string; time: number };
type Outcome =
  | "Recorded"
  | "Needs attention"
  | "Failed"
  | "In progress"
  | "Pending"
  | "Not recorded"
  | "Not used"
  | "Approved"
  | "Rejected"
  | "Closed"
  | "Waiting"
  | "Skipped"
  | "Review";
type Stage = {
  title: string;
  icon: typeof Inbox;
  purpose: string;
  input: string;
  output: string;
  state: Outcome;
  at?: Entry;
  since?: Entry;
  rules?: any[];
  detail?: string[];
};
const tone = (v: Outcome) =>
  v === "Failed" || v === "Rejected"
    ? "red"
    : ["Needs attention", "Review", "Waiting"].includes(v)
      ? "amber"
      : v === "Recorded" || v === "Approved" || v === "Closed"
        ? "green"
        : v === "In progress"
          ? "blue"
          : "neutral";
const readable = (s: string) =>
  s === "REVIEW"
    ? "Review"
    : s === "APPROVED"
      ? "Approved"
      : s === "REJECTED"
        ? "Rejected"
        : s === "FAILED"
          ? "Failed"
          : s === "RUNNING"
            ? "In progress"
            : "Pending";
export const msBetween = (s?: Entry, e?: Entry) =>
  s && e ? duration((e.time - s.time) * 1000) : "—";
function badge(s: Stage) {
  return <span className={"stage-status " + tone(s.state)}>{s.state}</span>;
}

// Events describe boundaries, not a per-rule clock. Multi-control results arrive
// together with the recorded decision; snapshots without evidence stay neutral.
export function buildTrace(r: any, events: Entry[]): Stage[] {
  const ex = r.ex || {},
    data = ex.data || {},
    path = ex.routing,
    match = path?.matching;
  const live = active(r.status);
  const last = (f: (v: Entry) => boolean) =>
    events.reduce((n, e, i) => (f(e) ? i : n), -1);
  const begin = last((e) =>
    /^(PDF received|Retry requested|Stale worker)/.test(e.label),
  );
  const current = events.slice(Math.max(0, begin));
  const reading = current.find((e) => e.label === "Reading document"),
    lookup = current.find((e) => /^PO (lookup|suggestions)/.test(e.label));
  const parsed = current.find(
    (e) =>
      e.label === "Cached extraction" ||
      /^(PDF|OCR)( \+ (PDF|OCR))* • /.test(e.label),
  );
  const recorded = current
    .filter((e) => e.label.startsWith("Checks completed"))
    .at(-1);
  const first = events.find((e) => e.label === "PDF received");
  const done = Boolean(recorded) && !live && r.status !== "FAILED";
  const read = !!parsed && !!r.ex,
    matched = !!lookup && read;
  const none: Outcome = live ? "Pending" : "Not recorded";
  const stages: Stage[] = [];
  function group(
    title: string,
    icon: typeof Inbox,
    purpose: string,
    input: string,
    from: number,
    to: number,
  ) {
    const rows = (done ? r.validation || [] : []).filter(
      (v: any) => +v.rule.slice(1) >= from && +v.rule.slice(1) <= to,
    );
    const fails = rows.filter((x: any) => x.outcome === "FAIL"),
      pass = rows.filter((x: any) => x.outcome === "PASS");
    stages.push({
      title,
      icon,
      purpose,
      input,
      output: rows.length
        ? pass.length +
          " passed · " +
          fails.length +
          " failed · " +
          (rows.length - pass.length - fails.length) +
          " skipped"
        : "No recorded checks",
      state: !rows.length
        ? none
        : fails.length
          ? "Needs attention"
          : !pass.length
            ? "Skipped"
            : rows.some((x: any) => x.outcome === "SKIPPED" && x.mandatory)
              ? "Needs attention"
              : "Recorded",
      rules: rows,
      at: rows.length ? recorded : undefined,
    });
  }
  const modelSteps = path?.steps?.filter((s: any) => s.model !== "local") || [];
  const provider =
    ex.calls?.filter(
      (c: any) =>
        (!c.task && typeof c.status === "number") ||
        isInvoiceReader(c),
    ) || [];
  const choices = match?.attempts || [];
  const iddata = [data.vendor, data.name].filter(Boolean).join(" · ");
  stages.push(
    {
      title: "Intake",
      icon: r.source === "Email" ? Mail : Inbox,
      purpose: "Identify the document and how it arrived.",
      input: r.source + " · " + r.file,
      output: first?.label || "Awaiting receipt",
      state: first ? "Recorded" : none,
      at: first,
    },
    {
      title: "Document",
      icon: ScanLine,
      purpose: "Read the text in the PDF. For scans, turn the printed words into searchable text.",
      input: r.file,
      output: parsed
        ? ex.cached
          ? "Cached fields"
          : parsed!.label
        : reading
          ? "Reading document"
          : "No reading yet",
      state: parsed
        ? ex.pages?.some((p: any) => p.warnings?.length)
          ? "Needs attention"
          : "Recorded"
        : live && reading
          ? "In progress"
          : r.status === "FAILED" && reading
            ? "Failed"
            : none,
      at: parsed,
      since: reading,
      detail: read
        ? ex.pages?.map(
            (p: any) =>
              "Page " +
              p.page +
              " · " +
              p.method +
              " · " +
              (p.warnings?.join(", ") || "No warnings"),
          )
        : [],
    },
    {
      title: "Extraction",
      icon: BrainCircuit,
      purpose:
        "Read invoice fields and compare them with the original document. Check any disputed values before continuing.",
      input: read ? readerName(ex.method) : "Awaiting reader",
      output: read
        ? Object.keys(ex.sources || {}).length +
          " fields · " +
          (ex.cached ? "Reused saved fields" : explain(path?.outcome))
        : "Waiting for evidence",
      state: !read
        ? none
        : ex.errors?.length || ex.holds?.length || path?.outcome === "review"
          ? "Needs attention"
          : "Recorded",
      at: parsed,
      detail: read
        ? [
            ...(ex.cached
              ? ["Cached route · no new extraction call"]
              : modelSteps.length
                ? []
                : ["No AI reader recorded"]),
            ...(path?.steps || []).map(
              (s: any) => readerName(s.model) + " · " + explain(s.outcome) + " · " + explain(s.reason),
            ),
            ...(ex.errors || []),
          ]
        : [],
    },
  );
  if (done) {
    stages[2].rules = (r.validation || []).filter((x: any) =>
      /^R0[1-4]$/.test(x.rule),
    );
    if (stages[2].rules?.some((x) => x.outcome === "FAIL"))
      stages[2].state = "Needs attention";
  }
  group(
    "Vendor",
    Building2,
    "Check the supplier name and ID against the approved list. An unknown supplier needs review.",
    iddata || "No supplier extracted",
    5,
    6,
  );
  stages.push(
    {
      title: "Find orders",
      icon: ClipboardList,
      purpose: "Look for purchase orders for this supplier. If the invoice lists a purchase order (PO) number, check that order first.",
      input: data.po || iddata || "No reference",
      output: matched
        ? [
            r.po || (match?.outcome && explain(match.outcome)),
            match?.backend && searchName(match.backend),
            match?.eligible != null ? match.eligible + " eligible" : null,
          ]
            .filter(Boolean)
            .join(" · ") || lookup!.label
        : lookup?.label || "No lookup evidence",
      state: matched
        ? [
            "unresolved_supplier",
            "verify_source",
            "ambiguous",
            "disagreement",
            "no_exact_match",
          ].includes(match?.outcome)
          ? "Needs attention"
          : "Recorded"
        : none,
      at: lookup,
      since: parsed,
      detail: matched
        ? r.candidates?.map((c: any) =>
            [
              c.po,
              c.sku,
              "Wording similarity: " + c.score + "/100",
              c.cosine != null ? "Meaning similarity: " + c.cosine : "",
            ]
              .filter(Boolean)
              .join(" · "),
          )
        : [],
    },
    {
      title: "Matching",
      icon: Network,
      purpose:
        "Compare descriptions, quantities and prices with each order line. A similar description alone is not enough to approve a payment.",
      input: matched ? searchName(match?.backend) : "No candidate set",
      output: matched ? explain(match?.outcome) : "No matching record",
      state: !matched
        ? none
        : [
              "ambiguous",
              "disagreement",
              "no_exact_match",
              "verify_source",
              "unresolved_supplier",
            ].includes(match?.outcome)
          ? "Needs attention"
          : match?.outcome
            ? "Recorded"
            : "Not recorded",
      at: lookup,
      detail: matched
        ? [
            ...(match?.shortlist || []).map((c: any) => c.po + " · " + c.sku),
            ...choices.map(
              (c: any) =>
                c.model + " · " + explain(c.status) + " · " + duration(c.ms),
            ),
          ]
        : [],
    },
  );
  group(
    "Order checks",
    Waypoints,
    "Check open order, currency, line identities and quantities.",
    r.po || data.po || "No order",
    10,
    15,
  );
  group(
    "Financial",
    ShieldCheck,
    "Recalculate prices, tax, totals and outstanding order balances.",
    money(data.total, data.currency),
    15,
    25,
  );
  group(
    "Duplicates",
    CopyCheck,
    "Check file identity, invoice numbers and revisions.",
    data.number || r.file,
    7,
    9,
  );
  group(
    "Risk",
    Activity,
    "Check historical signals, authority, payment changes and posting controls.",
    iddata || r.file,
    26,
    30,
  );
  stages.push({
    title: "Decision",
    icon: FileCheck2,
    purpose:
      "The decision combines source checks, the order balance and the applicable approval policy.",
    input: done
      ? (r.validation || []).length + " control records"
      : "Awaiting checks",
    output: r.reason || human(r.status),
    state: readable(r.status),
    at: done ? recorded : r.status === "FAILED" ? events.at(-1) : undefined,
    since: done && !r.reviews.length ? lookup : undefined,
    detail: r.checks
      ?.filter((c: any) => !c.ok)
      .map((c: any) => c.label + " · " + c.detail),
  });
  const attempts = (names: RegExp) =>
    choices.filter((a: any) => names.test(a.model));
  const advisory = (title: string, who: RegExp): Stage => {
    const a = attempts(who);
    return {
      title,
      icon: GitBranch,
      purpose:"GLiNER compares the invoice with the shortlisted orders. It can suggest a line or leave the choice to a reviewer. It cannot approve an invoice.",
      input: matched
        ? match?.shortlist?.map((c: any) => c.po).join(", ") ||
          "No shortlist recorded"
        : "Waiting for lookup",
      output:
        a.map((c: any) => explain(c.status)).join(", ") || "No recorded attempt",
      state: a.length
        ? a.some((c: any) => c.status === "unavailable")
          ? "Failed"
          : a.some((c: any) => c.status !== "suggested") ||
              match?.outcome === "disagreement"
            ? "Needs attention"
            : "Recorded"
        : matched
          ? "Not used"
          : none,
      detail: a
        .map(
          (c: any) =>
            c.model +
            " · " +
            duration(c.ms) +
            (c.score != null ? " · score " + c.score : ""),
        )
        .concat(
          (match?.choices || [])
            .filter((c: any) => who.test(c.model))
            .map((c: any) => c.po + " · " + c.sku),
        ),
    };
  };
  stages.push(
    {
      title: "Choose reader",
      icon: GitBranch,
      purpose:
        "Use the PDF text first. If fields are uncertain, the selected reader can suggest values. Check them against the original before relying on them.",
      input: read ? readerName(ex.method) : "No route recorded",
      output: ex.cached
        ? "Reused extraction"
        : modelSteps.map((s: any) => readerName(s.model)).join(" → ") ||
          (read ? "No AI reading was recorded" : "—"),
      state: !read
        ? none
        : ex.cached
          ? "Not used"
          : modelSteps.some((s: any) => s.failed)
            ? "Failed"
            : !modelSteps.length
              ? "Not used"
              : path?.outcome === "review"
                ? "Needs attention"
                : "Recorded",
      detail: provider.map(
        (c: any) => readerName(c.model) + " · " + explain(c.status) + " · " + duration(c.ms),
      ),
    },
    {
      title: "Compare wording",
      icon: Network,
      purpose:
        "Compare what the items mean, not just their spelling. For example, “window cleaning” and “washing glass panes” can describe the same service.",
      input: matched
        ? data.items?.[0]?.description || "No item"
        : "Waiting for lookup",
      output: searchName(match?.backend, "Search method not recorded"),
      state: !matched
        ? none
        : !match?.backend
          ? "Not used"
          : /cosine|vector/.test(match.backend)
            ? "Recorded"
            : "Skipped",
    },
    advisory("Local comparison", /gliner/i),
    {
      title: "Human review",
      icon: UserRoundCheck,
      purpose:
        "Resolve an exception against original evidence. Maker and reviewer permissions still apply.",
      input: r.reviews.length + " recorded actions",
      output:
        r.status === "REVIEW"
          ? "Awaiting authorised review"
          : r.reviews.at(-1)?.action || "No manual action",
      state:
        r.status === "REVIEW"
          ? "Waiting"
          : r.reviews.length
            ? "Recorded"
            : done
              ? "Not used"
              : none,
      detail: r.reviews.map((v: any) => v.action + " · " + time(v.time)),
    },
    {
      title: "Posting & alerts",
      icon: Send,
      purpose:
        "Only approved allocations consume order capacity. A receipt is not external delivery.",
      input: r.status,
      output:
        r.status === "APPROVED"
          ? (r.alloc || []).length + " posted allocation(s)"
          : "No approved allocation",
      state:
        r.status === "APPROVED" && (r.alloc || []).length
          ? "Recorded"
          : done
            ? "Not used"
            : none,
      detail: [
        ...(r.alloc || []).map(
          (a: any) => a.po + " · " + a.sku + " · " + a.qty + " units",
        ),
        "No external delivery confirmed by this record.",
      ],
    },
  );
  return stages;
}

const lanes: [string, number[]][] = [
  ["Document", [0, 1, 11, 2]],
  ["Order search", [3, 4, 12, 13]],
  ["Validation", [5, 6, 7, 8, 9]],
  ["Resolution", [10, 14, 15]],
];
const stepHints = [
 "Log the incoming PDF","Read text or scan images","Identify invoice fields","Check the supplier register",
 "Find eligible orders","Compare each billed item","Check dates and balances","Recalculate totals",
 "Find repeat invoices","Flag unusual activity","Apply business rules","Choose how to read fields",
 "Find similar descriptions","Suggest an order only","Resolve flagged issues","Update approved balances"
];
const stageNames = [
  "Intake",
  "Read the PDF",
  "Extraction",
  "Supplier",
  "Find orders",
  "Line matching",
  "Order checks",
  "Amounts & tax",
  "Duplicates",
  "Risk",
  "Decision",
  "Choose reader",
  "Compare wording",
  "GLiNER order advice",
  "Human review",
  "Posting & alerts",
];
export function Workflow({ job: r, events, locate, stage }: any) {
  const [selected, select] = useState<number | null>(stage ?? null);
  const { data: cursor, error } = useQuery({
    queryKey: ["cursor", r.id, r.workflow_seq, r.status, r.review_revision],
    queryFn: () => api("/invoices/" + r.id + "/workflow"),
    retry: false,
    refetchInterval: active(r.status) ? 1200 : false,
  });
  useEffect(() => {
    if (stage != null)
      document.querySelector(".workflow")?.scrollIntoView({ block: "start" });
  }, [stage]);
  const last = cursor?.at(-1);
  const stages = buildTrace(r, events);
  const focus =
    (selected != null && stages[selected] ? selected : null) ??
    (active(r.status)
      ? Math.max(
          0,
          stages.reduce((k, s, i) => (i < 11 && s.at ? i : k), 0),
        )
      : 10);

  const activeRun = active(r.status);
  const [replay, frame] = useState<number | null>(null);
  const log = replay == null ? events : events.slice(0, replay);
  useEffect(() => {
    frame(null);
  }, [r.attempt, r.review_revision, activeRun]);
  const historical = replay != null && replay < events.length;
  const timeline = historical
    ? buildTrace(
        {
          ...r,
          ex: undefined,
          po: null,
          status: "QUEUED",
          reviews: [],
          reason: "Waiting for recorded outcome",
          checks: [],
          validation: [],
          alloc: [],
        },
        log,
      )
    : stages;
  const effective =
    historical && selected === null
      ? timeline.reduce((k, s, i) => (i < 11 && s.at ? i : k), 0)
      : focus;
  const selectedStage = timeline[effective];
  const keys: Record<number, string[]> = {
    1: ["number"],
    2: [...(r.ex?.routing?.steps?.[0]?.unconfirmed || []), "number"],
    3: ["vendor", "name"],
    4: ["po"],
    5: ["items.0.description"],
    6: ["items.0.qty"],
    7: ["total"],
    8: ["number"],
    12: ["items.0.description"],
  };
  const target = keys[effective]?.find((k) => r.ex?.sources?.[k]?.page);

  const current = selectedStage,
    Icon = current.icon;
  return (
    <section className="workflow" aria-label="Workflow execution">
      <div className="bar">
        <h2>
          <WorkflowIcon /> Invoice workflow
        </h2>
        <div className="actions">
          {!activeRun && (
            <button
              className="link"
              aria-pressed={replay != null}
              onClick={() => {
                frame(replay == null ? 1 : null);
                select(null);
              }}
            >
              {replay == null ? "Replay events" : "Exit replay"}
            </button>
          )}
        </div>
      </div>
      <div className="bar" aria-live="polite">
        <span>
          {replay != null
            ? "Recorded replay · " + replay + " / " + events.length
            : activeRun
              ? "Live execution"
              : "Recorded execution"}{" "}
          · {log.at(-1)?.label}
        </span>
        <small className="mono">
          {r.id} · {msBetween(log[0], log.at(-1))}
        </small>
      </div>
      {replay != null && (
        <div className="actions">
          <button
            className="outline"
            disabled={replay <= 1}
            onClick={() => frame(replay! - 1)}
          >
            Previous event
          </button>
          <button disabled={!historical} onClick={() => frame(replay! + 1)}>
            Next event
          </button>
          <small>
            Only the map is replayed. The invoice and decision stay current.
          </small>
        </div>
      )}
      <p className="traceIntro">Select a step to see what was checked and what happened. A purchase order (PO) suggestion never approves an invoice.</p>
      <div className="trace-map">
        {lanes.map(([title, steps], lane) => (
          <div className="processLane" key={title}>
            <div className="laneTitle">
              <small>0{lane + 1}</small>
              {title}
            </div>
            <div className="laneSteps">
              {steps.map((i) => {
                const s = timeline[i],
                  Glyph = s.icon;
                return (
                  <button
                    type="button"
                    key={i}
                    aria-controls="stageInfo"
                    aria-pressed={i === effective}
                    data-pending={s.state === "In progress" && replay == null}
                    className={"node " + tone(s.state)}
                    onClick={() => {
                      select(i);
                      requestAnimationFrame(() => {
                        const panel = document.getElementById("stageInfo");
                        if (
                          panel &&
                          panel.getBoundingClientRect().top >
                            window.innerHeight - 220
                        )
                          panel.scrollIntoView({ block: "start" });
                      });
                    }}
                  >
                    <Glyph />
                    <b>{stageNames[i]}</b>
                    <span className="stageHint">{stepHints[i]}</span>
                    {badge(s)}
                  </button>
                );
              })}
            </div>
          </div>
        ))}
      </div>
      <div
        id="stageInfo"
        aria-live="polite"
        className={"node-detail " + tone(current.state)}
        key={effective + "-" + current.state}
      >
        <Icon />
        <div className="stageBody">
          <div className="bar">
            <h3>{stageNames[effective]}</h3>
            {badge(current)}
          </div>
          <p>{current.purpose}</p>
          <div className="stageFacts">
            <div>
              <small>Checked</small>
              <strong>{clean(current.input) || "No input recorded"}</strong>
            </div>
            <div>
              <small>Result</small>
              <strong>
                {effective === 10 ? current.state : clean(current.output)}
              </strong>
            </div>
            {current.at && (
              <div>
                <small>Recorded at</small>
                <strong>{time(current.at.time)}</strong>
              </div>
            )}
          </div>
          {!historical && effective === 10 && r.status === "REVIEW" && (
            <p>
              <a href="#review">Resolve the review</a> after checking the
              flagged evidence.
            </p>
          )}
          {!historical &&
            [1, 2, 10, 11].includes(effective) &&
            r.status === "REVIEW" &&
            issues(r)
              .filter(
                ([k]) =>
                  effective === 10 ||
                  k === "Check the original" ||
                  k === "Readings disagree",
              )
              .map(([k, v]) => (
                <p className="attention" key={k}>
                  <b>{k}</b> {v}
                </p>
              ))}
          {current.rules?.map((x) => (
            <div key={x.rule} className={"stageCheck " + x.outcome}>
              <b>{x.title}</b>
              <span>
                {x.outcome === "PASS"
                  ? "Passed"
                  : x.outcome === "FAIL"
                    ? "Check required"
                    : "Skipped"}
              </span>
              <small>{clean(x.reason)}</small>
            </div>
          ))}
          {effective !== 10 && current.detail?.length ? (
            <details open={![1, 2].includes(effective)}>
              <summary>Recorded details</summary>
              {[...new Set(current.detail)].map((x, i) => (
                <p key={i}>{clean(x)}</p>
              ))}
            </details>
          ) : null}
          {!historical && target && (
            <button className="link" onClick={() => locate(target)}>
              Locate source <ArrowUpRight />
            </button>
          )}
          {current.since && current.at && (
            <small>
              Time between events · {msBetween(current.since, current.at)}
            </small>
          )}
        </div>
      </div>
      <details>
        <summary>Execution timeline · {events.length} events</summary>
        {events.map((ev: Entry, k: number) => (
          <div className="step" key={k}>
            <Clock3 />
            {ev.label}
            <small>
              {time(ev.time)} · {k ? msBetween(events[k - 1], ev) : "Start"}
            </small>
          </div>
        ))}
        <small>
          Intervals include all work between events, not isolated model times.
        </small>
        {error && <p>Checkpoints unavailable</p>}
        {last && (
          <p>
            Checkpoint {last.seq} · {human(last.stage)} · revision{" "}
            {last.revision} · attempt {last.attempt}
          </p>
        )}
        {cursor?.map((c: any) => (
          <small key={c.seq}>
            {time(c.occurred)} · {c.stage} · #{c.seq}
          </small>
        ))}
      </details>
    </section>
  );
}
function WorkflowIcon() {
  return <Waypoints size={18} />;
}
