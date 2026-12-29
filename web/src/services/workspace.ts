export const base = "/api/v1";
export const key = sessionStorage.getItem("key") || "";
export class SignInRequired extends Error {
  constructor(
    message: string,
    readonly demo: boolean,
  ) {
    super(message);
  }
}
export class ReviewConflict extends Error {}
let namedWorkspace = false;
export function setWorkspace(staff: boolean) {
  namedWorkspace = staff;
}
export function switchUser(nextKey = "") {
  sessionStorage.removeItem("key");
  sessionStorage.removeItem("manager");
  if (nextKey) sessionStorage.setItem("key", nextKey);
  location.reload();
}
export async function api(
  path: string,
  body?: any,
  method = "POST",
  group?: string,
) {
  const form = body instanceof FormData;
  const res = await fetch(base + path, {
    headers: {
      ...(group ? { "Idempotency-Key": group } : {}),
      "X-Workspace-Key": key,
      "X-Manager-Key": sessionStorage.getItem("manager") || "",
      ...(!form ? { "Content-Type": "application/json" } : {}),
    },
    method: body ? method : "GET",
    body: body ? (form ? body : JSON.stringify(body)) : undefined,
  });
  if (!res.ok) {
    const failure = await res.json().catch(() => null);
    const detail =
      typeof failure?.detail === "string"
        ? failure.detail
        : "Request failed (" + res.status + ")";
    if (res.status === 401)
      throw new SignInRequired(
        detail,
        res.headers.get("X-Proofline-Login") === "demo",
      );
    if (
      res.status === 403 &&
      detail === "Manager permission required" &&
      !namedWorkspace
    ) {
      window.dispatchEvent(new Event("proofline:manager"));
    }
    if (res.status === 409) throw new ReviewConflict(detail);
    throw Error(detail);
  }
  return res.json();
}
