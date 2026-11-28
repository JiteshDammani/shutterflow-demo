import { useQuery } from "@tanstack/react-query";
import { useCallback } from "react";

import { api, ApiError } from "@/src/api";

export type Settings = Record<string, any> & {
  studio_name: string;
  currency_symbol: string;
  number_locale: string;
  daily_capacity: number;
  templates: Record<string, string>;
  reminders: Record<string, any>;
};

export function useSettings() {
  return useQuery<Settings>({ queryKey: ["settings"], queryFn: () => api("/settings"), staleTime: 60_000 });
}

export function formatMoney(v: number | undefined | null, s?: Settings) {
  const n = Number(v ?? 0);
  let body: string;
  try {
    body = Math.abs(n).toLocaleString(s?.number_locale || "en-IN", { maximumFractionDigits: 2 });
  } catch {
    body = Math.abs(n).toFixed(2);
  }
  return `${n < 0 ? "-" : ""}${s?.currency_symbol ?? ""}${body}`;
}

export function useMoney() {
  const { data } = useSettings();
  return useCallback((v: number | undefined | null) => formatMoney(v, data), [data]);
}

export const todayISO = () => {
  const d = new Date();
  return toISO(d);
};
export const toISO = (d: Date) =>
  `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
export const fromISO = (s: string) => {
  const [y, m, d] = s.split("-").map(Number);
  return new Date(y, m - 1, d);
};
const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
const DAYS = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"];
export const fmtDate = (s?: string | null, withDay = false) => {
  if (!s) return "—";
  const d = fromISO(s.slice(0, 10));
  if (isNaN(d.getTime())) return s;
  return `${withDay ? DAYS[d.getDay()] + ", " : ""}${d.getDate()} ${MONTHS[d.getMonth()]} ${d.getFullYear()}`;
};
export const fmtTime = (t?: string | null) => {
  if (!t) return "—";
  const [h, m] = t.split(":").map(Number);
  return `${h % 12 || 12}:${String(m).padStart(2, "0")} ${h < 12 ? "AM" : "PM"}`;
};
export const fmtDateTime = (iso?: string) => {
  if (!iso) return "—";
  const d = new Date(iso);
  return `${d.getDate()} ${MONTHS[d.getMonth()]} ${d.getFullYear()}, ${fmtTime(`${d.getHours()}:${d.getMinutes()}`)}`;
};
export { MONTHS, DAYS };

/** Runs a capacity-checked save. Warns (asks to proceed) when the date already has bookings; explains a block when full. */
export async function withCapacity<T>(
  save: (confirmed: boolean) => Promise<T>,
  confirm: (o: { title: string; message: string; confirmText?: string; cancelText?: string | null }) => Promise<boolean>,
): Promise<T | null> {
  try {
    return await save(false);
  } catch (e) {
    if (e instanceof ApiError && e.code === "capacity_warning") {
      const ok = await confirm({ title: "Date already has bookings", message: `${e.message}\n\nDo you want to proceed?`, confirmText: "Proceed" });
      return ok ? await save(true) : null;
    }
    if (e instanceof ApiError && e.code === "capacity_full") {
      await confirm({ title: "Daily limit reached", message: e.message, confirmText: "OK", cancelText: null });
      return null;
    }
    throw e;
  }
}
