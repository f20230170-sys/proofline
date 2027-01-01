import { useState } from "react";
import {
  RotateCcw,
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
    "Compare six units against the last six on PO-8101.",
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
    "Price exception",
    7,
    "Compare the billed price with the agreed rate.",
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
  resetDemo,
  staff,
  sample,
  jobs,
  open,
  busy,
}: any) {
  const [chosen, pick] = useState<File[]>([]),
    [drag, hover] = useState(false),
    [fail, error] = useState("");
  const [allowReader, setReader] = useState(false);
  const [group, pickGroup] = useState("Order search");
  const extra = [
    [
      3,
      "Implied order",
      "Check why the face shield description supports a unique match.",
    ],
    [4, "Itemised bundle", "Trace the kit to its two order lines."],
    [5, "Opaque bundle", "Inspect missing component evidence."],
    [
      8,
      "Separate receipt",
      "Compare this shipment at the agreed rate with 07.",
    ],
    [9, "Scanned page", "Check the OCR source and word confidence."],
    [10, "Missing field", "Check the missing number, date and total."],
    [13, "Second partial", "After 12, check remaining quantity and net."],
    [14, "Third partial", "After 12 and 13, verify the remaining limit."],
    [15, "Competing claims", "Submit 15 and 16 against the same order."],
    [
      16,
      "Balance lock",
      "Check combined allocations. Submission order alone does not prove concurrency.",
    ],
  ] as const;
  const more = [
    ...extra,
    ...scenarios.map(([name, n, hint]) => [n, name, hint] as const),
  ]
    .sort((a, b) => a[0] - b[0])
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
  const batchNames = remaining;
  const allFiles = [...more, ...d.guides].map((x) => x.file as string).sort();
  const disabled = delivery?.busy || busy;
  const processing = jobs.some((j: any) =>
    ["QUEUED", "RUNNING"].includes(j.status),
  );
  const samplesOnly =
    d.publicDemo || jobs.every((j: any) => j.source === "Sample");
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
    setReader(false);
    pick(issue ? [] : list);
  }
  return (
    <>
      {d.publicDemo && (
        <p>
          Use test invoices only. Other visitors can’t see your runs. Files stay
          on the demo server after your session ends.
        </p>
      )}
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
          {d.publicDemo && d.groqReader && (
            <label className="row">
              <input
                type="checkbox"
                checked={allowReader}
                onChange={(e) => setReader(e.currentTarget.checked)}
                disabled={disabled}
              />
              Allow Groq to check dates, currency and amounts if needed. The PDF
              stays on the demo server.
            </label>
          )}
          <button
            disabled={disabled}
            onClick={() => {
              invoices(
                chosen,
                d.publicDemo
                  ? d.groqReader && allowReader
                    ? "groq"
                    : "local"
                  : undefined,
              );
              setReader(false);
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
                onClick={() =>
                  sendBatch(delivery.files!, delivery.group, delivery.reader)
                }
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
      {d.publicDemo && d.groqReader && (
        <p>Sample invoices can use Groq when a local read is incomplete.</p>
      )}
      <section className="demos">
        <div className="bar">
          <h2>Guided demonstrations</h2>
          <span className="env">Synthetic PDFs</span>
        </div>
        <p>Each submission uses current balances and updates this workspace.</p>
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
        <p>Select a group to preview files and inspect previous submissions.</p>
        <div className="guidePicker">
          {[
            "Core sequences",
            ...new Set<string>(d.guides.map((x: any) => x.group)),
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
        {group === "Order search" && (
          <p>
            Compare similar products, typos and alternative wording. A suggested
            order still needs a verified match.
          </p>
        )}
        {group === "Risk and revisions" && (
          <p>
            Run 03, 12, 25 and 34 before their reissues. Compare the invoice
            identity across layouts.
          </p>
        )}
        {group === "Scans" && (
          <p>
            Compare the scan with the extracted values. The reader may ask for
            confirmation.
          </p>
        )}
        <div className="bar">
          <small>
            {guides.length - remaining.length} of {guides.length} submitted ·
            select a filename to preview
          </small>
          {!staff && ![...more, ...d.guides].some((x) => latest(x.file)) && (
            <button
              type="button"
              className="outline"
              disabled={disabled || allFiles.length !== 60}
              onClick={() => queueSet(allFiles)}
            >
              Queue all {allFiles.length}
            </button>
          )}
          {!staff && (
            <button
              className="outline"
              disabled={disabled || !batchNames.length}
              onClick={() => queueSet(batchNames)}
            >
              Queue remaining ({batchNames.length})
            </button>
          )}
          {!staff && jobs.length > 0 && (
            <button
              type="button"
              className="outline"
              disabled={disabled || processing || !samplesOnly}
              onClick={() => resetDemo(d.access.org)}
            >
              <RotateCcw size={16} aria-hidden="true" />
              Reset demo runs
            </button>
          )}
        </div>
        {!staff && jobs.length > 0 && (!samplesOnly || processing) && (
          <small role="status">
            {!samplesOnly
              ? "Reset is unavailable because this workspace includes uploaded invoices."
              : "Reset will be available when invoice processing finishes."}
          </small>
        )}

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
                  {group === "Scans" && job && (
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
    </>
  );
}
