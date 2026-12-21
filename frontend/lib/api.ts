import type { UpgradeDetail } from "./types";

export const API_URL = (process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000").replace(/\/$/, "");
const UID_KEY = "bearcat.userId";

export function getUserId(): number | null {
  if (typeof window === "undefined") return null;
  const v = window.localStorage.getItem(UID_KEY);
  return v ? Number(v) : null;
}

export function setUserId(id: number | null) {
  if (id == null) window.localStorage.removeItem(UID_KEY);
  else window.localStorage.setItem(UID_KEY, String(id));
}

export class ApiError extends Error {
  status: number;
  detail: unknown;
  constructor(status: number, detail: unknown, message: string) {
    super(message);
    this.status = status;
    this.detail = detail;
  }
}

export const UPGRADE_EVENT = "bearcat:upgrade-required";

export function isUpgrade(detail: unknown): detail is UpgradeDetail {
  return !!detail && typeof detail === "object" && (detail as { error?: string }).error === "upgrade_required";
}

async function toError(res: Response): Promise<ApiError> {
  let detail: unknown = null;
  try {
    const body = await res.json();
    detail = body?.detail ?? body;
  } catch {
    /* non-JSON */
  }
  let msg = `Request failed (${res.status})`;
  if (typeof detail === "string") msg = detail;
  else if (detail && typeof detail === "object" && "message" in detail) msg = String((detail as { message: unknown }).message);
  if ((res.status === 402 || res.status === 403) && isUpgrade(detail)) {
    window.dispatchEvent(new CustomEvent(UPGRADE_EVENT, { detail }));
  }
  return new ApiError(res.status, detail, msg);
}

export async function api<T = unknown>(path: string, init: RequestInit & { json?: unknown } = {}): Promise<T> {
  const headers = new Headers(init.headers);
  const uid = getUserId();
  if (uid) headers.set("X-User-Id", String(uid));
  let body = init.body;
  if (init.json !== undefined) {
    headers.set("Content-Type", "application/json");
    body = JSON.stringify(init.json);
  }
  let res: Response;
  try {
    res = await fetch(`${API_URL}${path}`, { ...init, headers, body });
  } catch {
    throw new ApiError(0, null, `Can't reach the backend at ${API_URL}. Is uvicorn running?`);
  }
  if (!res.ok) throw await toError(res);
  const ct = res.headers.get("content-type") || "";
  return (ct.includes("application/json") ? res.json() : res.text()) as Promise<T>;
}

/** Download a file from an authenticated endpoint (PDF / CSV). */
export async function downloadFile(path: string, fallbackName: string) {
  const uid = getUserId();
  const res = await fetch(`${API_URL}${path}`, { headers: uid ? { "X-User-Id": String(uid) } : {} });
  if (!res.ok) throw await toError(res);
  const blob = await res.blob();
  const cd = res.headers.get("content-disposition") || "";
  const name = /filename="?([^";]+)"?/.exec(cd)?.[1] || fallbackName;
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = name;
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 5000);
}

export function errorMessage(e: unknown): string {
  return e instanceof Error ? e.message : String(e);
}
