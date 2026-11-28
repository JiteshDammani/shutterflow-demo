import { queryClient } from "@/src/query-client";

const BASE = `${process.env.EXPO_PUBLIC_BACKEND_URL}/api`;

let token: string | null = null;
let onUnauthorized: (() => void) | null = null;
export const setApiToken = (t: string | null) => (token = t);
export const setUnauthorizedHandler = (fn: () => void) => (onUnauthorized = fn);

export class ApiError extends Error {
  constructor(public status: number, public code: string, message: string, public data?: any) {
    super(message);
  }
}

export async function api<T = any>(path: string, opts: { method?: string; body?: any } = {}): Promise<T> {
  let res: Response;
  try {
    res = await fetch(BASE + path, {
      method: opts.method ?? "GET",
      headers: { "Content-Type": "application/json", ...(token ? { Authorization: `Bearer ${token}` } : {}) },
      body: opts.body !== undefined ? JSON.stringify(opts.body) : undefined,
    });
  } catch {
    throw new ApiError(0, "network", "No connection to the server. Check your internet and retry.");
  }
  const data = await res.json().catch(() => null);
  if (!res.ok) {
    if (res.status === 401 && token) onUnauthorized?.();
    const d = data?.detail;
    const msg =
      d && typeof d === "object" && !Array.isArray(d) && d.message
        ? d.message
        : Array.isArray(d)
          ? d.map((x: any) => `${(x.loc || []).slice(-1)[0] ?? ""}: ${String(x.msg).replace("Value error, ", "")}`).join("\n")
          : "Something went wrong. Please retry.";
    throw new ApiError(res.status, d?.code ?? "error", msg, d);
  }
  return data as T;
}

/** Mutations change linked records (balances, capacity, availability) so refresh every cached query. */
export async function mutate<T = any>(path: string, method: string, body?: any): Promise<T> {
  const out = await api<T>(path, { method, body });
  await queryClient.invalidateQueries();
  return out;
}
