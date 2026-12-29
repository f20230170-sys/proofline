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
  ChevronDown,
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
const evidence = (rule: any) =>
  rule.rule +
  " · " +
  rule.title +
  " — " +
  human(rule.outcome) +
  " · " +
  rule.reason;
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
        (!c.task && c.model?.startsWith("nuextract")),
    ) || [];
  const choices = match?.attempts || [];
  const iddata = [data.vendor, data.name].filter(Boolean).join(" · ");
  stages.push(
    {
      title: "Intake",
      icon: r.source === "Email" ? Mail : Inbox,
      purpose:
        "Record the PDF and its origin. Email is only shown when recorded.",
      input: r.source + " · " + r.file,
      output: first?.label || "Awaiting receipt",
      state: first ? "Recorded" : none,
      at: first,
    },
    {
      title: "Document",
      icon: ScanLine,
      purpose: "Read embedded text or use OCR for scanned pages.",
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
        "Route unfamiliar layouts for advisory extraction. Templates and cache hits can avoid a new model call.",
      input: read ? ex.method : "Awaiting reader",
      output: read
        ? Object.keys(ex.sources || {}).length +
          " fields · " +
          (ex.cached ? "cache" : human(path?.outcome))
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
                : ["Generative reader not recorded"]),
            ...(path?.steps || []).map(
              (s: any) => s.model + " · " + human(s.outcome) + " · " + s.reason,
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
    "Verify the supplier against the approved register.",
    iddata || "No supplier extracted",
    5,
    6,
  );
  stages.push(
    {
      title: "PO lookup",
      icon: ClipboardList,
      purpose: "Retrieve purchase orders in the supplier’s scope.",
      input: data.po || iddata || "No reference",
      output: matched
        ? [
            r.po || match?.outcome,
            match?.backend,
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
              "Fuzzy " + c.score + "/100",
              c.cosine != null ? "Cosine " + c.cosine : "",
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
        "Compare order lines. Semantic retrieval and model suggestions cannot grant approval.",
      input: matched ? match?.backend || "Order reference" : "No candidate set",
      output: matched ? human(match?.outcome) : "No matching record",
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
                c.model + " · " + human(c.status) + " · " + duration(c.ms),
            ),
          ]
        : [],
    },
  );
  group(
    "PO checks",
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
    16,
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
      "Report only the stored outcome. No model or animation can post an invoice.",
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
      purpose:
        "A second opinion on the eligible order shortlist. Advisory only.",
      input: matched
        ? match?.shortlist?.map((c: any) => c.po).join(", ") ||
          "No shortlist recorded"
        : "Waiting for lookup",
      output:
        a.map((c: any) => human(c.status)).join(", ") || "No recorded attempt",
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
      title: "Model routing",
      icon: GitBranch,
      purpose:
        "See which reader contributed fields, and whether the source supports them.",
      input: read ? ex.method : "No route recorded",
      output: ex.cached
        ? "Reused extraction"
        : modelSteps.map((s: any) => s.model).join(" → ") ||
          (read ? "No generative reader recorded" : "—"),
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
        (c: any) => c.model + " · " + c.status + " · " + duration(c.ms),
      ),
    },
    {
      title: "Semantic search",
      icon: Network,
      purpose:
        "Compare descriptions by meaning when the order reference needs help.",
      input: matched
        ? data.items?.[0]?.description || "No item"
        : "Waiting for lookup",
      output: match?.backend || "No retrieval backend recorded",
      state: !matched
        ? none
        : !match?.backend
          ? "Not used"
          : /cosine|vector/.test(match.backend)
            ? "Recorded"
            : "Skipped",
    },
    advisory("Local comparison", /gliner/i),
    advisory("Jev", /jev/i),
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

export function Workflow({ job: r, events, locate, stage }: any) {
  const [selected, select] = useState<number | null>(stage ?? null),
    [all, setAll] = useState(false);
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
    selected ??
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
          <button
            className="outline"
            aria-expanded={all}
            onClick={() => {
              setAll(!all);
              if (all && focus >= 11) select(null);
            }}
          >
            {all ? "Core stages" : "Architecture"}
            <ChevronDown />
          </button>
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
      <div className="trace-map">
        {timeline.slice(0, all ? undefined : 11).map((s, i) => {
          const Glyph = s.icon;
          return (
            <button
              key={i}
              aria-pressed={i === effective}
              data-pending={s.state === "In progress" && replay == null}
              className={"node " + tone(s.state)}
              onClick={() => select(i)}
            >
              <Glyph />
              <b>{s.title}</b>
              {badge(s)}
            </button>
          );
        })}
      </div>
      <div
        className={"node-detail " + tone(selectedStage.state)}
        key={focus + selectedStage.state}
      >
        <Icon />
        <div>
          <b>
            {current.title} · {selectedStage.state}
          </b>
          <p>{current.purpose}</p>
          <span>Input: {selectedStage.input || "—"}</span>
          <span>Output: {selectedStage.output}</span>
          <small>
            {selectedStage.at
              ? "Observed at " + time(selectedStage.at.time)
              : "No separate timestamp"}{" "}
            ·{" "}
            {selectedStage.since && selectedStage.at
              ? "Event interval " +
                msBetween(selectedStage.since, selectedStage.at)
              : "Duration not measured separately"}
          </small>
          {selectedStage.rules?.map((x) => (
            <div key={x.rule} className={x.outcome}>
              {evidence(x)}
            </div>
          ))}
          {selectedStage.detail?.map((x, i) => (
            <small key={i}>{x}</small>
          ))}
          {!historical &&
            [2, 3, 4, 5].includes(focus) &&
            Object.keys(r.ex?.sources || {}).length > 0 && (
              <button
                className="link"
                onClick={() =>
                  locate(focus === 3 ? "vendor" : focus > 3 ? "po" : "number")
                }
              >
                Locate source <ArrowUpRight />
              </button>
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
