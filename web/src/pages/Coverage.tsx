export function Coverage({ rows, open }: any) {
  const lanes: [string, (x: any) => boolean][] = [
    [
      "Read without a generative model",
      (x) => !x.cached && x.insights.route === "local",
    ],
    ["Text read from scans", (x) => !x.cached && x.insights.ocr],
    [
      "NuExtract reader used",
      (x) =>
        x.calls.some((c: any) =>
          ["nuextract3", "nuextract3-image"].includes(c.model),
        ),
    ],
    ["Reused a prior reading", (x) => x.cached],
    [
      "Orders searched by meaning",
      (x) => ["local-cosine", "pgvector"].includes(x.insights.retrieval),
    ],
    [
      "GLiNER order checks",
      (x) => x.calls.some((c: any) => c.model === "GLiNER2.5-Decide"),
    ],
    ["Policy references", (x) => x.insights.citations > 0],
    ["Policies compared by meaning", (x) => x.insights.semantic_citations > 0],
    ["Human review recorded", (x) => x.insights.reviewed],
  ];
  return (
    <section className="reach">
      <div className="bar">
        <h2>Processing steps</h2>
        <small>{rows.length} invoices</small>
      </div>
      <p>
        Each bar counts distinct invoices. Select a row to inspect one example.
      </p>
      {lanes.map(([label, test]) => {
        const hits = rows.filter(test);
        return (
          <button
            key={label}
            className="coverageLine"
            disabled={!hits.length}
            onClick={() => open(1, hits[0].id)}
          >
            <span>{label}</span>
            <progress
              max={rows.length || 1}
              value={hits.length}
              aria-label={label}
            />
            <b>{hits.length}</b>
          </button>
        );
      })}
      <small>
        An invoice can appear in several steps. Attempts include calls that
        failed.
      </small>
    </section>
  );
}
