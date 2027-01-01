const sourceLabels: Record<string, string> = {
  vendor: "Vendor ID",
  tax_id: "Vendor tax ID",
  date: "Invoice date",
  name: "Vendor name",
  number: "Invoice number",
  po: "PO",
  currency: "Currency",
  total: "Total",
  subtotal: "Subtotal",
  rate: "Tax rate",
  tax: "Tax",
  inclusive: "Tax included",
  sku: "SKU",
  description: "Description",
  qty: "Quantity",
  price: "Unit price",
  net: "Line net",
};
export function fieldName(path: string) {
  const parts = path.split(".");
  const label = sourceLabels[parts.at(-1)!] || path;
  return parts[0] === "items"
    ? "Line " + (Number(parts[1]) + 1) + " · " + label
    : label;
}
export function clean(message: string) {
  return String(message || "")
    .replace(/items\.(\d+)\.(\w+)/g, (_, n, k) =>
      fieldName("items." + n + "." + k),
    )
    .replaceAll(" • ", " — ")
    .replace(
      /\bOCR (line \d+ · [\w ]+) — low word confidence[^,]*/gi,
      "Check $1 against the scan",
    )
    .replaceAll("verify_source", "Source verification required")
    .replaceAll("unresolved_supplier", "Supplier could not be verified")
    .replaceAll("nuextract3", "NuExtract 3");
}
export function issues(job: any) {
  const failed = (job.checks || []).filter((c: any) => !c.ok);
  const found = new Map<string, string>();
  const add = (name: string, description: string) => {
    if (!found.has(name)) found.set(name, description);
  };
  for (const c of failed) {
    if (c.rule === "R01") {
      const path = job.ex?.routing;
      const uncertain = path?.steps?.[0]?.unconfirmed || [];
      const conflicts = path?.conflicts || [];
      if (uncertain.length)
        add("Check the original", uncertain.map(fieldName).join(", "));
      if (conflicts.length)
        add("Readings disagree", conflicts.map(fieldName).join(", "));
      if (!uncertain.length && !conflicts.length) add(c.label, clean(c.detail));
    } else if (
      ["R08", "R29"].includes(c.rule) &&
      /Existing invoice/.test(c.detail)
    ) {
      add(
        "Possible duplicate",
        "Check the earlier invoice and confirm whether this is a replacement.",
      );
    } else add(c.label, clean(c.detail));
  }
  return [...found];
}
export function draftFor(job: any) {
  const reasons = new Set<string>();
  for (const c of job.checks.filter((c: any) => !c.ok)) {
    const ask: Record<string, string> = {
      R01: "Send a clear copy showing the supplier details, line quantities and totals.",
      R02: "Confirm the invoice number.",
      R03: "Confirm the invoice date.",
      R07: "Confirm why this invoice was resubmitted.",
      R08: "Confirm whether this replaces an earlier invoice and provide its reference.",
      R29: "Confirm whether this replaces an earlier invoice and provide its reference.",
      R15: "Confirm the quantity supplied against the order.",
      R16: "Confirm the agreed unit price and attach any approved amendment.",
    };
    reasons.add(
      ask[c.rule] ||
        "Provide supporting documentation for " + c.label.toLowerCase() + ".",
    );
  }
  return [
    "Dear " + (job.ex?.data?.name || "supplier") + ",",
    "Please help us verify invoice " + (job.ex?.data?.number || job.file) + ".",
    ...Array.from(reasons),
    "Thank you,",
    "Accounts payable",
  ].join("\n");
}
