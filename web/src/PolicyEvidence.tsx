import { useState } from "react";

type Quote = {
  document: string;
  title: string;
  version: number;
  kind: string;
  vendor: string;
  digest: string;
  section: string;
  page: number;
  part: number;
  passage: string;
  starts: string;
  ends: string | null;
  as_of: string;
  rule: string;
  rule_version?: string;
  finding?: string;
  decision_version?: number;
};
type Result = {
  citations: Quote[];
  backend: string;
  summary?: string;
  uncovered?: string[];
};
type Call = (path: string, body?: unknown) => Promise<any>;

const sectionLabel = (v: string) => v.replace(/^§\s*/, "Section ");
function Sources({ result, api }: { result: Result; api: Call }) {
  const [source, setSource] = useState<Record<string, any>>({});
  return (
    <>
      {result.citations.map((q) => {
        const id = [q.document, q.version, q.part].join(":");
        const full = source[id];
        async function read() {
          setSource((s) => ({ ...s, [id]: "Loading…" }));
          try {
            const doc = await api(
              "/policies/" + encodeURIComponent(q.document) + "/" + q.version,
            );
            if (
              doc.digest !== q.digest ||
              !doc.chunks.some(
                (c: any) => c.part === q.part && c.passage === q.passage,
              )
            )
              throw new Error();
            setSource((s) => ({ ...s, [id]: doc }));
          } catch {
            setSource((s) => ({
              ...s,
              [id]: "Cannot verify this source. The recorded excerpt is unchanged.",
            }));
          }
        }
        return (
          <article className="clause" key={id}>
            <b>
              {q.finding || q.title} <small>{q.rule}</small>
            </b>
            <p>{q.passage}</p>
            <small>
              {q.document} v{q.version} · Page {q.page} ·{" "}
              {sectionLabel(q.section)}
              {q.vendor && " · " + q.vendor}
            </small>
            <details
              onToggle={(e) => {
                if (e.currentTarget.open && !full) void read();
              }}
            >
              <summary>View source edition</summary>
              <small>
                {q.title} · Effective from {q.starts}
                {q.ends && " until " + q.ends + " (exclusive)"} · Checked for{" "}
                {q.as_of}
              </small>
              {q.rule_version && (
                <small>
                  Control v{q.rule_version} · Decision policy v
                  {q.decision_version}
                </small>
              )}
              <details>
                <summary>Document fingerprint</summary>
                <code>{q.digest}</code>
              </details>
              {typeof full === "string" ? (
                <p role="status">{full}</p>
              ) : (
                full?.chunks.map((c: any) => (
                  <p className={c.part === q.part ? "quoted" : ""} key={c.part}>
                    <b>
                      Page {c.page} · {sectionLabel(c.section)}
                    </b>{" "}
                    {c.passage}
                  </p>
                ))
              )}
            </details>
          </article>
        );
      })}
      {!!result.uncovered?.length && (
        <small>No applicable citation for {result.uncovered.join(", ")}.</small>
      )}
      {!!result.citations.length && (
        <small>Guidance only. Financial checks use the active rules.</small>
      )}
    </>
  );
}
export function PolicyEvidence({ job, api }: { job: any; api: Call }) {
  const result = job.policy_evidence;
  if (!result)
    return (
      job.guidance?.map(([ref, , tip]: string[]) => (
        <p key={ref}>
          <b>{ref}</b> {tip}
        </p>
      )) ?? null
    );
  if (result.backend === "unavailable")
    return (
      <p>Policy sources unavailable. Check the recorded decision evidence.</p>
    );
  if (!result.citations.length && !result.uncovered.length) return null;
  return (
    <div className="sources" aria-label="Policy citations" role="region">
      <h3>Policy citations</h3>
      <div className="policyGrid">
        <Sources result={result} api={api} />
      </div>
    </div>
  );
}
export function PolicySearch({ api }: { api: Call }) {
  const [result, setResult] = useState<Result>();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(false);
  return (
    <section className="sources">
      <h3>Search policy and contracts</h3>
      <form
        onChange={() => {
          setResult(undefined);
          setError(false);
        }}
        onSubmit={async (e) => {
          e.preventDefault();
          const data = Object.fromEntries(new FormData(e.currentTarget));
          setBusy(true);
          setError(false);
          setResult(undefined);
          try {
            setResult(await api("/policies/search", data));
          } catch {
            setError(true);
          } finally {
            setBusy(false);
          }
        }}
      >
        <label>
          Question
          <input
            disabled={busy}
            required
            minLength={2}
            maxLength={384}
            name="question"
            placeholder="How do I check a unit price?"
          />
        </label>
        <label>
          Effective date
          <input disabled={busy} required type="date" name="as_of" />
        </label>
        <label>
          Supplier ID for contract (optional)
          <input
            disabled={busy}
            name="vendor"
            maxLength={60}
            placeholder="V001"
          />
        </label>
        <button disabled={busy} type="submit">
          {busy ? "Searching…" : "Find clauses"}
        </button>
      </form>
      {error && (
        <p role="alert">
          Search unavailable. Check the date and use a plain-text policy
          question.
        </p>
      )}
      {result && (
        <div role="status">
          <p>{result.summary}</p>
          <Sources result={result} api={api} />
        </div>
      )}
    </section>
  );
}
