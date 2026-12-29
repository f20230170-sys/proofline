import { useState } from "react";
import {
  UploadCloud,
  FileText,
  Play,
  ArrowRight,
  X,
  ScanLine,
  CopyCheck,
  GitFork,
  ClipboardPen,
  Layers3,
} from "lucide-react";
import { Status } from "../components/ui";
const scenarios = [
  [
    "Clean match",
    1,
    "Compare six units against the last six on PO-101.",
    ScanLine,
  ],
  [
    "Duplicate detection",
    6,
    "First run 01. Submit the same bill in a new layout.",
    CopyCheck,
  ],
  [
    "Ambiguous order",
    2,
    "Inspect competing orders without a reliable reference.",
    GitFork,
  ],
  [
    "Partial allocation",
    12,
    "Run 12, 13 and 14 in order. Compare what is left.",
    Layers3,
  ],
  [
    "Reviewer correction",
    7,
    "Review and reject 07 if warranted, then run 08.",
    ClipboardPen,
  ],
  [
    "Balance overrun",
    11,
    "Process 01 first, then request an extra unit.",
    FileText,
  ],
] as const;
export function Intake({
  d,
  invoices,
  delivery,
  setDelivery,
  sendBatch,
  queueSet,
  staff,
  sample,
  jobs,
  open,
  busy,
}: any) {
  const [chosen, pick] = useState<File[]>([]),
    [drag, hover] = useState(false),
    [fail, error] = useState("");
  const [group, pickGroup] = useState("Reader");
  const extra = [
    [
      3,
      "Implied order",
      "Check why the exact laptop description supports a unique match.",
    ],
    [4, "Itemised bundle", "Trace the kit to its three order lines."],
    [5, "Opaque bundle", "Inspect missing component evidence."],
    [
      8,
      "Replacement",
      "Reject 07 with a reason first. Check the revision link.",
    ],
    [9, "Scanned page", "Check the OCR source and word confidence."],
    [
      10,
      "Missing field",
      "Compare missing date evidence with the reader response.",
    ],
    [13, "Second partial", "After 12, check remaining quantity and net."],
    [14, "Third partial", "After 12 and 13, verify the remaining limit."],
    [15, "Competing claims", "Submit 15 and 16 against the same order."],
    [
      16,
      "Balance lock",
      "Check combined allocations. Submission order alone does not prove concurrency.",
    ],
  ] as const;
  const more = extra
    .map(([n, title, hint]) => ({
      file: d.samples.find((s: string) => parseInt(s) === n),
      title,
      hint,
      group: "Core sequences",
    }))
    .filter((x) => x.file);
  const guides = [...d.guides, ...more].filter((x) => x.group === group);
  const latest = (file: string) =>
    jobs.find((j: any) => j.source === "Sample" && j.file === file);
  const remaining = guides.filter((x) => !latest(x.file)).map((x) => x.file);
  const batchNames = remaining.filter((name) => name !== "48-clear-rescan.pdf");
  const disabled = delivery?.busy || busy;
  function select(files: FileList | null) {
    const list = Array.from(files || []);
    const issue = list.some((f) => !f.name.toLowerCase().endsWith(".pdf"))
      ? "Select PDF files only."
      : list.length > 10 ||
          list.some((f) => f.size > 12000000) ||
          list.reduce((s, f) => s + f.size, 0) > 36000000
        ? "Choose up to 10 PDFs, 12 MB each and 36 MB in total."
        : "";
    error(issue);
    pick(issue ? [] : list);
  }
  return (
    <>
      <label
        className={"drop" + (drag ? " dragging" : "")}
        onDragEnter={() => hover(true)}
        onDragLeave={() => hover(false)}
        onDragOver={(e) => e.preventDefault()}
        onDrop={(e) => {
          e.preventDefault();
          hover(false);
          if (!disabled) select(e.dataTransfer.files);
        }}
      >
        <UploadCloud size={30} />
        <h3>
          Drop invoices here or <u>browse files</u>
        </h3>
        <span>Up to 10 PDFs · 12 MB and 16 pages each · 36 MB per request</span>
        <input
          className="file-picker"
          type="file"
          accept=".pdf"
          multiple
          disabled={disabled}
          onChange={(e) => {
            select(e.currentTarget.files);
            e.currentTarget.value = "";
          }}
        />
      </label>
      {fail && <p role="alert">{fail}</p>}
      {chosen.length > 0 && (
        <section>
          <div className="bar">
            <h3>Ready to submit · {chosen.length}</h3>
            <button className="link" onClick={() => pick([])}>
              Clear selection
            </button>
          </div>
          {chosen.map((file, i) => (
            <div className="row" key={i}>
              <FileText />
              <div>
                <b>{file.name}</b>
                <small>{(file.size / 1000000).toFixed(2)} MB</small>
              </div>
              <button
                className="link right"
                aria-label={"Remove " + file.name}
                onClick={() => pick(chosen.filter((_, index) => index !== i))}
              >
                <X />
              </button>
            </div>
          ))}
          <button
            disabled={disabled}
            onClick={() => {
              invoices(chosen);
              pick([]);
            }}
          >
            {chosen.length > 1 ? "Submit batch" : "Submit invoice"}
            <ArrowRight />
          </button>
        </section>
      )}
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
          {delivery.busy && <p>Uploading {delivery.files?.length} files…</p>}
          {delivery.error && delivery.files && (
            <div role="alert">
              <p>{delivery.error}. Some files may already have arrived.</p>
              <button
                className="outline"
                onClick={() => sendBatch(delivery.files!, delivery.group)}
              >
                Retry same batch
              </button>
            </div>
          )}
          {delivery.results?.map((row: any) => {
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
      <section className="demos">
        <div className="bar">
          <h2>Guided demonstrations</h2>
          <span className="env">Synthetic PDFs</span>
        </div>
        <p>
          Each run writes to this workspace’s ledger. Prior decisions and
          balances affect the result. Use a fresh demo workspace to start again.
        </p>
        <div className="cases">
          {scenarios.map(([name, n, hint, Icon]) => {
            const file = d.samples.find((s: string) => parseInt(s) === n);
            return (
              <button
                key={n}
                className="scene"
                disabled={!file || disabled}
                onClick={() => sample(file)}
              >
                <Icon />
                <b>{name}</b>
                <small>{hint}</small>
                <span>
                  <Play size={13} /> Run {file?.slice(0, 2) || "unavailable"}
                </span>
              </button>
            );
          })}
        </div>
      </section>
      <section aria-label="Workflow lab">
        <div className="bar">
          <h2>Workflow lab</h2>
          <span className="env">
            {d.samples.length + d.guides.length} synthetic documents
          </span>
        </div>
        <p>
          Start with a fresh demo ledger. Try Reader for unfamiliar fields,
          Order search for missing references and Policy for cited exceptions.
          Actual routes depend on enabled providers and current balances.
        </p>
        <div className="guidePicker">
          {[
            "Reader",
            "Order search",
            "Policy",
            "Safeguards",
            "Damaged scans",
            "Core sequences",
            "Routine orders",
            "Partial deliveries",
            "Amounts and terms",
            "Duplicate controls",
          ].map((g) => (
            <button
              key={g}
              className="outline"
              aria-pressed={group === g}
              onClick={() => pickGroup(g)}
            >
              {g}
            </button>
          ))}
        </div>
        {group === "Duplicate controls" && (
          <p>
            Run 49–91 first. Exact copies test file hashes. Reissued bills test
            supplier, invoice number, date and amount across different layouts.
            Reusing a PO alone is valid up to its remaining balance.
          </p>
        )}
        {group === "Damaged scans" && (
          <p>
            Queue the five damaged copies, then run 48 separately. When source
            evidence is uncertain, order comparison pauses. The clearer copy
            lets you inspect how a missing PO is resolved. Both submissions
            remain in the ledger.
          </p>
        )}
        <div className="bar">
          <small>
            {guides.length - remaining.length} of {guides.length} submitted ·
            select a filename to preview
          </small>
          {!staff && group !== "Core sequences" && (
            <button
              className="outline"
              disabled={disabled || !batchNames.length}
              onClick={() => queueSet(batchNames)}
            >
              {group === "Damaged scans"
                ? "Queue damaged scans"
                : "Queue remaining"}{" "}
              ({batchNames.length})
            </button>
          )}
        </div>
        <details>
          <summary>Presenter guide · follow the evidence</summary>
          <ol>
            <li>
              Run 01, then 06 and 11. Compare duplicate protection with an
              exhausted order in Procurement.
            </li>
            <li>
              Compare 17 and 21 for text and OCR. Check actual reader calls in
              AI performance.
            </li>
            <li>
              Compare 25, 27 and 28. Inspect the order shortlist, model advice
              and the final financial checks.
            </li>
            <li>
              Open 30 to trace a policy citation. Use Policy simulator to
              explore tolerance changes without posting.
            </li>
            <li>
              Inspect 07 in Review queue. If rejected, submit 08 and compare the
              balance and audit trail.
            </li>
            <li>
              Open worker health to inspect local receipts when available.
              Sample runs do not test mailbox delivery.
            </li>
            <li>
              Finish with Metrics. Keep illustrative labour assumptions separate
              from measured decisions.
            </li>
          </ol>
        </details>
        <div className="guideRows">
          {guides.map((x) => {
            const job = latest(x.file);
            return (
              <div className="bar" key={x.file}>
                <div>
                  <b>{x.title}</b> ·{" "}
                  <a
                    target="_blank"
                    rel="noopener noreferrer"
                    href={
                      (group === "Core sequences"
                        ? "/samples/"
                        : "/guided-documents/") + x.file
                    }
                  >
                    {x.file}
                  </a>
                  <small>{x.hint}</small>
                  {group === "Damaged scans" && job && (
                    <small style={{ color: "var(--cyan)" }}>
                      {[
                        job.insights.ocr && !job.cached && "OCR",
                        job.cached && "Cached extraction",
                        ...job.calls.map(
                          (c: any) => c.model + " · " + c.status,
                        ),
                        ["pgvector", "local-cosine"].includes(
                          job.insights.retrieval,
                        ) && "Semantic PO search",
                        job.insights.semantic_citations > 0 &&
                          "Scored policy evidence",
                      ]
                        .filter(Boolean)
                        .join("  /  ")}
                    </small>
                  )}
                </div>
                {job && (
                  <>
                    <Status s={job.status} />
                    <button className="link" onClick={() => open(1, job.id)}>
                      Evidence
                    </button>
                  </>
                )}
                <button
                  className="outline"
                  disabled={disabled}
                  onClick={() => sample(x.file)}
                >
                  <Play size={14} />
                  {job ? "Run again" : "Run"}
                </button>
              </div>
            );
          })}
        </div>
      </section>
      <section>
        <h3>Test documents</h3>
        <p>
          Samples use the same live ledger as uploads. Run 01 before 06 and 11.
          Reject 07 before processing 08.
        </p>
        <div className="grid">
          {d.samples.map((n: string) => (
            <div key={n} className="card sample">
              <a
                href={"/samples/" + n}
                target="_blank"
                rel="noopener noreferrer"
              >
                {n}
              </a>
              <button
                className="outline"
                disabled={disabled}
                onClick={() => sample(n)}
              >
                Run <ArrowRight />
              </button>
            </div>
          ))}
        </div>
      </section>
    </>
  );
}
