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
  sample,
  jobs,
  open,
  busy,
}: any) {
  const [chosen, pick] = useState<File[]>([]),
    [drag, hover] = useState(false),
    [fail, error] = useState("");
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
