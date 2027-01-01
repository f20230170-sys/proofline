// Translate recorded states only for display. Preserve unknown states for troubleshooting.
const descriptions: Record<string, string> = {
  local: "Standard checks without an AI reader",
  cached: "Reused a previous reading",
  cache: "Reused a previous reading",
  review: "Fields need verification",
  offline: "Reader not available",
  complete: "All required fields found",
  escalate: "Some fields need a second read",
  corroborated: "Values supported by the document",
  suggested: "Suggested a purchase order",
  abstained: "No suggestion · not enough evidence",
  none: "No suggestion",
  low_confidence: "Not confident enough to suggest an order",
  ambiguous: "Several possible orders",
  disagreement: "Suggestions disagree",
  unavailable: "Order advice unavailable",
  unresolved_supplier: "Supplier not identified",
  explicit: "Order number provided",
  no_exact_match: "No exact order match",
  consistent: "Advice agrees with the exact match",
  deterministic: "Matched using business rules",
  verify_source: "Check the invoice reference",
  verify_evidence: "Check the original evidence",
  reference: "Printed order reference",
  implied: "Order inferred from line items",
  unresolved_vendor: "Vendor not identified",
  no_reference: "No order reference provided",
  check_source: "Check the original invoice",
  no_match: "No matching order",
  accepted: "Fields accepted for checking",
  confidence: "Field confidence",
  text: "Text read from the PDF",
  "200": "Request succeeded",
  ok: "Completed",
};
export function explain(code?: string | number) {
  if (code == null || code === "") return "Not recorded";
  const key = String(code).toLowerCase();
  if (/cosine|pgvector/.test(key)) return "Search by meaning";
  return (
    descriptions[key] ??
    key.replaceAll("_", " ").replace(/^./, (c) => c.toUpperCase())
  );
}
export function searchName(code?: string, fallback = "Order number lookup") {
  if (!code) return fallback;
  if (/cosine|pgvector/.test(code)) return "Search by meaning";
  if (/fuzzy|rapidfuzz/.test(code)) return "Similar wording";
  if (/reference|explicit/.test(code)) return "Order number lookup";
  return explain(code);
}
export function readerName(name?: string) {
  if (!name) return "Reader not recorded";
  if (name === "openai/gpt-oss-20b") return "Groq · GPT-OSS 20B";
  if (/extract3|nu.?extract/i.test(name))
    return "NuExtract" + (/image/i.test(name) ? " · image" : "");
  if (/^local$/i.test(name)) return "Standard field checks";
  if (/template/i.test(name)) return "Invoice template";
  if (/ocr/i.test(name)) return "Text from a scan";
  return name;
}

export const isInvoiceReader = (c: any) =>
  !c.task &&
  [
    "nuextract3",
    "nuextract3-image",
    "openai/gpt-oss-20b",
    "gpt-5.4-mini",
    "gpt-5.4-nano",
  ].includes(c.model);
