"use client";

import { API_BASE_URL } from "@/lib/apiBase";
import type { Bar, Symbol_ } from "@/pine/run";

const BASE = `${API_BASE_URL}/charts/v1`;

export class Refused extends Error { status: number; constructor(m: string, status: number) { super(m); this.status = status; } }
/** A request to the chart service; a refusal throws its reason. One that is turned away for coming too fast waits its turn. */
export async function ask<T>(path: string, method = "GET", body?: unknown): Promise<T> {
  const go = () => fetch(`${BASE}${path}`, { method, headers: body === undefined ? undefined : { "Content-Type": "application/json" }, body: body === undefined ? undefined : JSON.stringify(body) }); let r = await go();
  for (const wait of [700, 2000, 5000]) { if (r.status !== 429) break; await new Promise((ok) => setTimeout(ok, wait)); r = await go(); }
  const j = (await r.json().catch(() => ({}))) as { detail?: unknown }; if (!r.ok) throw new Refused(typeof j.detail === "string" ? j.detail : `The chart service answered ${r.status}`, r.status); return j as T;
}

export type About = { symbol: string; name: string; kind: string; zone: string; session: string; extended: string | null; tick?: number; intervals?: string[]; volume?: boolean; one?: boolean; sector?: string; currency?: string; exchange?: string };
export type Name = { symbol: string; name: string; kind: string; sector?: string };
export type Quote = { symbol: string; name?: string; price: number | null; change: number | null; share: number | null; volume?: number | null; [k: string]: unknown };
type Columns = { t: number[]; o: number[]; h: number[]; l: number[]; c: number[]; v: (number | null)[] };
export const rows = (d: Columns): Bar[] => d.t.map((time, i) => ({ time, open: d.o[i]!, high: d.h[i]!, low: d.l[i]!, close: d.c[i]!, volume: d.v[i] ?? undefined }));
const query = (o: Record<string, unknown>) => new URLSearchParams(Object.entries(o).filter(([, v]) => v !== undefined && v !== "").map(([k, v]) => [k, String(v)])).toString();

/** The last day the charts may show. Build sets it, so nothing on the chart of a strategy shows what its hold-out keeps sealed: no bar, no compared name, no other series a script asks for. */
export const seal = { until: null as string | null };
const DAY = 864e5, LONG: Record<string, number> = { D: 1, W: 7, M: 31 };
/** When a bar has surely closed; intraday ones close within their day. */
const closed = (t: number, tf: string) => { const m = /^(\d*)([DWM])$/i.exec(tf); return m ? t + (Number(m[1] || 1) * LONG[m[2]!.toUpperCase()]! - 1) * DAY : t; };
export const getBars = async (symbol: string, tf: string, o: { session?: string; start?: number; end?: number; limit?: number; adjusted?: boolean } = {}) => {
  const last = seal.until ? Date.parse(seal.until) + DAY - 1 : null, got = rows(await ask<Columns>(`/bars?${query({ symbol, tf, ...o, ...(last === null ? {} : { end: Math.min(o.end ?? last, last) }) })}`)); return last === null ? got : got.filter((b) => closed(b.time, tf) <= last);
};
const told = new Map<string, Promise<About>>();
export const about = (symbol: string): Promise<About> => { const k = symbol.toUpperCase(); let p = told.get(k); if (!p) { p = ask<About>(`/about?${query({ symbol })}`); told.set(k, p); p.catch(() => told.delete(k)); } return p; };
let names: Promise<Name[]> | null = null;
export const everyName = () => (names ??= ask<{ names: Name[] }>("/names").then((r) => r.names).catch((e) => { names = null; throw e; }));
/** What a script may know of a symbol. */
export const forScripts = (a: About): Symbol_ => ({ ticker: a.symbol, name: a.name, kind: a.kind, currency: a.currency, exchange: a.exchange, zone: a.zone, session: a.session === "24x7" ? undefined : a.session, tick: a.tick });

export type Kept<T = Record<string, unknown>> = { id: string; name: string; doc: T; updated?: number; made?: number; version?: number; note?: string };
export const kept = {
  list: <T,>(kind: string, whole = true) => ask<{ kept: Kept<T>[] }>(`/kept/${kind}?whole=${whole}`).then((r) => r.kept),
  make: <T,>(kind: string, name: string, doc: T, note = "") => ask<Kept<T>>(`/kept/${kind}`, "POST", { name, doc, note }),
  save: <T,>(kind: string, id: string, name: string, doc: T, note = "") => ask<Kept<T>>(`/kept/${kind}/${id}`, "PUT", { name, doc, note }),
  one: <T,>(id: string) => ask<Kept<T>>(`/one/${id}`), drop: (id: string) => ask(`/one/${id}`, "DELETE"), versions: <T,>(id: string) => ask<{ versions: Kept<T>[] }>(`/one/${id}/versions`).then((r) => r.versions), back: (id: string) => ask(`/one/${id}/back`, "POST"),
};
