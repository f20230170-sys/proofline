export const money = (x: any, c = "INR") =>
  x !== undefined && x !== null && x !== ""
    ? (c === "INR" ? "₹" : c + " ") +
      Number(x).toLocaleString("en-IN", { maximumFractionDigits: 2 })
    : "—";
export function estimated(calls: any[]) {
  let cost = 0;
  for (const c of calls) {
    if (
      ["GLiNER2.5-Decide", "nuextract3", "nuextract3-image"].includes(c.model)
    )
      continue;
    if (
      !Number.isFinite(c.usage?.prompt_tokens) ||
      !Number.isFinite(c.usage?.completion_tokens) ||
      !["gpt-5.4-mini", "gpt-5.4-nano"].includes(c.model)
    )
      return "Unpriced";
    const mini = c.model.endsWith("mini");
    cost +=
      (c.usage.prompt_tokens * (mini ? 0.75 : 0.2) +
        c.usage.completion_tokens * (mini ? 4.5 : 1.25)) /
      1000000;
  }
  return calls.length ? "$" + cost.toFixed(5) : "—";
}
export const time = (t: number) =>
  new Date(t * 1000).toLocaleTimeString("en-IN", {
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
  });
export const stamp = (t: number) =>
  new Date(t * 1000).toLocaleString("en-GB", {
    day: "2-digit",
    month: "short",
    hour: "2-digit",
    minute: "2-digit",
  });
export const human = (s?: string) =>
  s ? s.replaceAll("_", " ") : "Not recorded";
export const duration = (ms: number | null) =>
  ms == null || ms < 0
    ? "—"
    : ms < 1000
      ? Math.round(ms) + " ms"
      : (ms / 1000).toFixed(2) + " s";
export const average = (rows: number[]) =>
  rows.length ? rows.reduce((a, b) => a + b, 0) / rows.length : null;
export const active = (s: string) => ["QUEUED", "RUNNING"].includes(s);
export const median = (rows: number[]) => {
  const v = rows.filter(Number.isFinite).sort((a, b) => a - b);
  return v.length
    ? (v[Math.floor(v.length / 2)] + v[Math.floor((v.length - 1) / 2)]) / 2
    : null;
};
