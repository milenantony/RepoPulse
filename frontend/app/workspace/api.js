export const analysesUrl = "/api/analyses/";
export const active = new Set(["queued", "running"]);
export const terminal = new Set(["completed", "partial"]);
export const uuidPattern = /^[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}$/i;

export const repoName = (url) => url.replace(/^https:\/\/github\.com\//i, "");
export const label = (value) => String(value ?? "Unknown").replaceAll("_", " ").replace(/^./, (letter) => letter.toUpperCase());
export const dateLabel = (value) => value
  ? new Date(value).toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" })
  : "Unavailable";

export function resultPath(id, view = "report", evidence) {
  const params = new URLSearchParams();
  if (view !== "report") params.set("view", view);
  if (view === "evidence" && evidence) params.set("evidence", evidence);
  const query = params.toString();
  return `/workspace/results/${id}/${query ? `?${query}` : ""}`;
}

export async function request(path, { method = "GET", body, token, signal } = {}) {
  const headers = { Accept: "application/json" };
  if (method !== "GET") {
    headers["Content-Type"] = "application/json";
    headers["X-CSRFToken"] = token;
  }
  const response = await fetch(path, {
    method, headers, signal, cache: "no-store",
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  if (response.status === 204) return null;
  const data = await response.json().catch(() => null);
  if (response.ok && data !== null) return data;
  const message = data?.detail || Object.values(data ?? {}).flat().find((value) => typeof value === "string");
  const error = new Error(message || `Request failed (HTTP ${response.status}).`);
  error.status = response.status;
  throw error;
}
