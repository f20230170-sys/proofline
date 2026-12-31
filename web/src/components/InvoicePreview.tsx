import { fieldName, clean } from "../utils/reviewer";
import { useState, useEffect } from "react";
import { ChevronLeft, ChevronRight, ZoomIn, ZoomOut } from "lucide-react";
import { base, key } from "../services/workspace";
type SourceField = {
  page: number;
  raw?: string;
  method?: string;
  confidence?: number;
  value?: string | number | null;
  box?: number[];
};
type Extraction = {
  pages?: {
    text: string;
    route?: string;
    method?: string;
    rotation?: number;
    warnings?: string[];
  }[];
  sources?: Record<string, SourceField>;
  evidence?: Record<string, string[]>;
  route?: string;
  data?: Record<string, unknown>;
};

export function useInvoicePreview(
  id: string,
  ex: Extraction | undefined,
  status?: string,
) {
  const [pg, page] = useState(1),
    [field, highlight] = useState(""),
    [url, image] = useState("");
  const [zoom, scale] = useState(100),
    [previewError, missing] = useState(false);
  useEffect(() => {
    let src = "";
    const ctrl = new AbortController();
    image("");
    missing(false);
    if (!ex?.pages?.length) return;
    fetch(base + "/invoices/" + id + "/page/" + pg + "?field=" + field, {
      signal: ctrl.signal,
      headers: { "X-Workspace-Key": key },
    })
      .then((r) => (r.ok ? r.blob() : null))
      .then((b) => {
        if (ctrl.signal.aborted) return;
        if (b) {
          src = URL.createObjectURL(b);
          image(src);
        } else missing(true);
      })
      .catch(() => {
        if (!ctrl.signal.aborted) missing(true);
      });
    return () => {
      ctrl.abort();
      URL.revokeObjectURL(src);
    };
  }, [pg, field, status]);
  useEffect(() => {
    const total = ex?.sources?.total;
    if (total?.box && !field) {
      page(total.page);
      highlight("total");
    }
  }, [ex?.sources?.total?.page]);
  const locate = (k: string) => {
    const s = ex?.sources?.[k];
    if (!s) return;
    page(s.page);
    highlight(k);
    document.querySelector("#verify")?.scrollIntoView({ block: "start" });
  };
  return { pg, page, field, highlight, url, previewError, locate, zoom, scale };
}

type PreviewProps = {
  ex: Extraction;
  preview: ReturnType<typeof useInvoicePreview>;
};

export function InvoicePreview({ ex, preview }: PreviewProps) {
  const { pg, page, field, highlight, url, previewError, locate, zoom, scale } =
    preview;
  const sourcePage = ex.pages?.[pg - 1];
  return (
    <div className="work" id="verify">
      <div className="documentPane">
        <section>
          <div className="bar">
            <button
              aria-label="Previous page"
              disabled={pg === 1}
              className="outline"
              onClick={() => {
                highlight("");
                page(pg - 1);
              }}
            >
              <ChevronLeft />
            </button>
            Page {pg} / {ex.pages?.length || 1}
            <button
              aria-label="Next page"
              disabled={pg >= (ex.pages?.length || 1)}
              className="outline"
              onClick={() => {
                highlight("");
                page(pg + 1);
              }}
            >
              <ChevronRight />
            </button>
          </div>
          <div className="actions">
            <button
              className="outline"
              aria-label="Zoom out"
              disabled={zoom <= 75}
              onClick={() => scale(zoom - 25)}
            >
              <ZoomOut />
            </button>
            <button
              className="link"
              aria-label="Reset zoom"
              onClick={() => scale(100)}
            >
              {zoom}%
            </button>
            <button
              aria-label="Zoom in"
              className="outline"
              disabled={zoom >= 200}
              onClick={() => scale(zoom + 25)}
            >
              <ZoomIn />
            </button>
          </div>
          <div className="viewer" tabIndex={0} aria-label="Source PDF">
            {url ? (
              <img
                id="page-preview"
                onLoad={({ currentTarget: img }) => {
                  const source = ex.sources?.[field];
                  const box = source?.box;
                  const frame = img.parentElement;
                  if (box && frame && source?.page === pg) {
                    frame.scrollTop =
                      (img.clientHeight * (box[1] + box[3])) / 2 -
                      frame.clientHeight / 2;
                    frame.scrollLeft =
                      (img.clientWidth * (box[0] + box[2])) / 2 -
                      frame.clientWidth / 2;
                  }
                }}
                key={field + pg}
                style={{ width: zoom + "%" }}
                alt="Invoice source page"
                src={url}
              />
            ) : (
              <p>
                {previewError
                  ? "Page preview unavailable"
                  : ex.pages?.length
                    ? "Rendering source…"
                    : "No preview available yet"}
              </p>
            )}
          </div>
          {field && (
            <p className="focus-field">
              {ex.sources?.[field]?.box ? "Highlighted" : "Selected"} ·{" "}
              {fieldName(field)} · {ex.sources?.[field]?.raw}
            </p>
          )}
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
            <p className="attention" key={warning}>
              {clean(warning)}
            </p>
          ))}
          <details>
            <summary>Extracted text</summary>
            <pre>{ex.pages?.map((p) => p.text).join("\n")}</pre>
          </details>
        </section>
      </div>
      <div>
        <section className="structured">
          <div className="bar">
            <h3>Extracted fields</h3>
            <small>Select a value to locate it on the PDF</small>
          </div>
          {Object.entries(ex.sources || {}).map(([k, v]) => (
            <button
              key={k}
              className="fact"
              aria-label={
                fieldName(k) +
                " " +
                (v.value ?? v.raw ?? "") +
                " " +
                (ex.evidence?.[k]?.[1] || "")
              }
              aria-pressed={k === field}
              onClick={() => locate(k)}
            >
              <span>
                {fieldName(k)}
                <small>
                  {v.method} · Page {v.page}
                  {v.confidence != null ? " · Confidence " + v.confidence : ""}
                </small>
              </span>
              <span>
                {String(v.value ?? v.raw ?? "—")}
                {v.raw && String(v.raw) !== String(v.value) && (
                  <small>Original: {v.raw}</small>
                )}
              </span>
            </button>
          ))}
          {!ex.data && <p>No structured values reported yet.</p>}
        </section>
      </div>
    </div>
  );
}
