"use client";

import { useQuery, useQueryClient } from "@tanstack/react-query";
import toast from "react-hot-toast";
import { create } from "zustand";
import { createJSONStorage, persist } from "zustand/middleware";
import type { FeatureResult } from "@/modules/research/types";
import { PORTFOLIO_BASE } from "./base";

export type Call = <T>(method: string, path: string, body?: unknown) => Promise<T>;
/** Requests to one lab's API; a failed one throws the server's own message. */
export const caller = (base: string): Call => async <T,>(method: string, path: string, body?: unknown): Promise<T> => {
  const form = body instanceof FormData;
  const res = await fetch(`${base}${path}`, { method, headers: body === undefined || form ? undefined : { "Content-Type": "application/json" }, body: body === undefined ? undefined : form ? body : JSON.stringify(body) });
  const json = (await res.json().catch(() => ({}))) as { detail?: unknown };
  if (!res.ok) throw new Error(typeof json.detail === "string" ? json.detail : Array.isArray(json.detail) ? String((json.detail[0] as { msg?: string })?.msg ?? "Not accepted") : `Request failed (${res.status})`);
  return json as T;
};
export const call = caller(PORTFOLIO_BASE);

export type Holding = { ref: string; shares?: number | null; amount?: number | null; weight?: number | null; cost?: number | null; target?: number | null; group: string; account: string; tags?: string[]; rule?: "" | "never_sell" | "never_buy" | "leave"; start?: string | null; off?: boolean; vol?: number | null };
export type Trade = { id: string; date: string; kind: string; ref: string; shares: number; price: number; amount: number; fee: number; split: number; account: string };
export type Guard = { holding?: number | null; group?: number | null; vol?: number | null; loss?: number | null; fall?: number | null; beta?: number | null; band: number; own?: Record<string, number> };
export type Doc = { name: string; value: number; cash: number; cash_target?: number | null; benchmark: string; holdings: Holding[]; trades: Trade[]; limits: Guard; paper?: unknown; views?: Record<string, View>; decisions?: unknown[] };
/** What the reader expects of a holding. */
export type View = { good: number | null; likely: number | null; bad: number | null; p_good: number; p_bad: number; months: number; why: string; wrong: string; look: string | null; at?: string };
export type Saved = Doc & { id: string; updated: number; created: number; names?: Record<string, string>; benchmark_name?: string };
export type Card = { id: string; name: string; /** Set on one account of a portfolio. */ parent?: string | null; updated: number; holdings: number; trades: number; value: number | null; day: number | null; as_of?: string; error: string | null };
export type Template = { name: string; holdings: Holding[] };

export const EMPTY: Doc = { name: "", value: 100_000, cash: 0, benchmark: "SPY", holdings: [], trades: [], limits: { band: 0.05 } };

/** The portfolio every page is about, kept in this browser. */
export const useActive = create<{ id: string | null; set: (id: string | null) => void }>()(persist((set) => ({ id: null, set: (id) => set({ id }) }), { name: "portfolio-active", storage: createJSONStorage(() => localStorage) }));

/** The portfolio an account belongs to; a whole portfolio is its own. */
export const wholeOf = (id: string) => id.split("@")[0];

/** What is open over the page: the editor, the import, or nothing. */
export type Panel = { kind: "edit"; id: string | null; start?: Partial<Doc> } | { kind: "import"; into: string | null; file?: File } | { kind: "measures" } | { kind: "line" } | { kind: "presets" } | null;
export const usePanel = create<{ panel: Panel; open: (panel: Panel) => void }>()((set) => ({
  panel: null,
  // An account is changed in the portfolio it belongs to.
  open: (p) => set({ panel: p?.kind === "edit" ? { ...p, id: p.id && wholeOf(p.id) } : p?.kind === "import" ? { ...p, into: p.into && wholeOf(p.into) } : p }),
}));

const NO_EXTRA: Record<string, string> = {};
export const KEY = "portfolio-saved";
export const useCards = () => useQuery({ queryKey: [KEY, "cards"], queryFn: () => call<{ portfolios: Card[] }>("GET", "/portfolios").then((d) => d.portfolios), staleTime: 60_000 });
export const useSaved = (id: string | null) => useQuery({ queryKey: [KEY, "one", id], enabled: Boolean(id), queryFn: () => call<Saved>("GET", `/portfolios/${id}`), staleTime: 60_000, retry: false });
export const useOverview = (id: string | null, extra: Record<string, string> = NO_EXTRA) => useQuery({ queryKey: [KEY, "overview", id, extra], enabled: Boolean(id), queryFn: () => call<FeatureResult>("GET", `/portfolios/${id}/overview${Object.keys(extra).length ? `?${new URLSearchParams(extra)}` : ""}`), staleTime: 60_000, retry: false });
export const useTemplates = () => useQuery({ queryKey: [KEY, "templates"], queryFn: () => call<{ templates: Template[] }>("GET", "/templates").then((d) => d.templates), staleTime: Infinity });
export const useSeries = () => useQuery({ queryKey: [KEY, "series"], queryFn: () => call<{ series: { id: string; name: string }[] }>("GET", "/series").then((d) => d.series), staleTime: 60_000 });
export const searchTickers = (q: string, limit = 8) => call<{ symbols: { symbol: string; name: string }[] }>("GET", `/symbols?q=${encodeURIComponent(q)}&limit=${limit}`).then((d) => d.symbols);

/** Everything a reader does to a saved portfolio. Each one refreshes what shows it and says what went wrong. */
export function useDo() {
  const client = useQueryClient(), setActive = useActive((s) => s.set);
  const fresh = () => client.invalidateQueries({ queryKey: [KEY] });
  const wrap = async <T,>(work: Promise<T>, say?: string): Promise<T | null> => {
    try { const out = await work; await fresh(); if (say) toast.success(say); return out; } catch (e) { toast.error(e instanceof Error ? e.message : "Failed"); return null; }
  };
  const save = (id: string, doc: Doc, seen?: number, say?: string) => wrap(call<Saved>("PUT", `/portfolios/${id}${seen ? `?seen=${seen}` : ""}`, doc), say);
  return {
    fresh, save,
    create: async (given: Doc, say = "Portfolio saved") => { const mine = client.getQueryData<Record<string, number | string>>([KEY, "presets"]) ?? {}, doc = { ...given, benchmark: given.benchmark === EMPTY.benchmark && mine.benchmark ? String(mine.benchmark) : given.benchmark, limits: { ...given.limits, ...(given.limits.band === EMPTY.limits.band && mine.band ? { band: Number(mine.band) } : {}), ...(given.limits.holding == null && mine.holding ? { holding: Number(mine.holding) } : {}) } }; const p = await wrap(call<Saved>("POST", "/portfolios", doc), say); if (p) setActive(p.id); return p; },
    view: (id: string, ref: string, view: View | null) => wrap(call<Saved>("PUT", `/portfolios/${id}/views/${encodeURIComponent(ref)}`, view)),
    inside: (ref: string, text: string) => wrap(call("PUT", `/inside/${encodeURIComponent(ref)}`, { text }), "Saved"),
    undo: (id: string) => wrap(call<Saved>("POST", `/portfolios/${wholeOf(id)}/undo`), "Undone"),
    redo: (id: string) => wrap(call<Saved>("POST", `/portfolios/${wholeOf(id)}/redo`), "Brought back"),
    mend: (id: string, fix: unknown) => wrap(call<Saved>("POST", `/portfolios/${id}/mend`, fix), "Mended"),
    happened: (id: string, body: unknown) => wrap(call<Saved>("POST", `/portfolios/${id}/happened`, body), "Recorded"),
    decide: (id: string, text: string) => wrap(call<Saved>("POST", `/portfolios/${id}/decisions`, { text }), "Written down"),
    undecide: (id: string, did: string) => wrap(call<Saved>("DELETE", `/portfolios/${id}/decisions/${did}`)),
    /** Save, and offer the way back. */
    edit: async (was: Saved, doc: Doc) => {
      const p = await save(was.id, doc, was.updated);
      if (p) toast((t) => <span className="pf-toast">Saved<button type="button" className="btn sm" onClick={() => { toast.dismiss(t.id); void save(was.id, was, undefined, "Undone"); }}>Undo</button></span>, { duration: 6000 });
      return p;
    },
    copy: async (id: string, name: string) => { const p = await wrap(call<Saved>("POST", `/portfolios/${id}/copy`, { name }), "Copied"); if (p) setActive(p.id); return p; },
    remove: async (id: string, name: string, next: string | null) => {
      if (await wrap(call("DELETE", `/portfolios/${id}`)) === null) return;
      setActive(next);
      toast((t) => <span className="pf-toast">{name} deleted<button type="button" className="btn sm" onClick={() => { toast.dismiss(t.id); void wrap(call("POST", `/portfolios/${id}/restore`)).then(() => setActive(id)); }}>Undo</button></span>, { duration: 8000 });
    },
    trades: async (id: string, trades: Trade[]) => {
      const was = await wrap(call<Saved>("GET", `/portfolios/${id}`)), got = was && await wrap(call<{ added: number; known: number }>("POST", `/portfolios/${id}/trades`, { trades })), n = (k: number) => `${k} trade${k === 1 ? "" : "s"}`;
      if (got && !got.added) toast("Nothing new. These trades were there already.");
      else if (got) toast((t) => <span className="pf-toast">{`${n(got.added)} added${got.known ? `, ${got.known} there already` : ""}`}<button type="button" className="btn sm" onClick={() => { toast.dismiss(t.id); void save(id, was, undefined, "Undone"); }}>Undo</button></span>, { duration: 8000 });
      return got;
    },
    targets: async (id: string, targets: Record<string, number>, cash: number | undefined, orders?: () => void) => {
      const was = await wrap(call<Saved>("GET", `/portfolios/${id}`));
      if (was && await wrap(call<Saved>("POST", `/portfolios/${id}/targets`, { targets, cash }))) toast((t) => <span className="pf-toast">Saved as targets
        {orders ? <button type="button" className="btn sm primary" onClick={() => { toast.dismiss(t.id); orders(); }}>See orders</button> : null}<button type="button" className="btn sm" onClick={() => { toast.dismiss(t.id); void save(id, was, undefined, "Undone"); }}>Undo</button></span>, { duration: 8000 });
    },
    done: (id: string, body: { orders: { ref: string; shares: number; price: number }[]; cost: number; money: number }) => wrap(call<Saved>("POST", `/portfolios/${id}/done`, body), "Holdings updated"),
    paper: (id: string, since: string | null, stop = false) => wrap(call<Saved>(stop ? "DELETE" : "POST", `/portfolios/${id}/paper`, stop ? undefined : { since }), stop ? "Stopped" : "Started on paper"),
    series: (name: string, dates: string[], returns: number[]) => wrap(call<{ id: string }>("POST", "/series", { name, dates, returns }), "Series saved"),
    keepScenario: (body: { name: string; shocks: Record<string, number>; follow: boolean; level: number }) => wrap(call("PUT", "/scenarios", body), "Scenario kept"),
    forgetScenario: (name: string) => wrap(call("DELETE", `/scenarios/${encodeURIComponent(name)}`), "Scenario removed"),
  };
}
