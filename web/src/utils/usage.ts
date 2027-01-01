export function usage(c: any) {
  const u = c.usage || {};
  const a = u.prompt_tokens ?? u.prompt_eval_count,
    b = u.completion_tokens ?? u.eval_count;
  const count = (value: unknown): value is number =>
    typeof value === "number" && Number.isSafeInteger(value) && value >= 0;
  if (count(a) && count(b)) return a + b;
  return count(u.total_tokens) ? u.total_tokens : null;
}
