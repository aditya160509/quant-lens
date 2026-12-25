"use client";

import { create } from "zustand";
import { persist } from "zustand/middleware";
import { titleOf } from "../scripts";

export type Tab = { lang?: "python"; id: string; name: string; source: string; /** As last saved; empty when never. */ saved: string; kept?: string; /** Its place on the chart, when it is there. */ on?: string; breaks?: { line: number; when?: string; log?: string; hits?: number }[] };
export type Pane = "test" | "trades" | "optimise" | "list" | "logs" | "debug" | "profile" | "words";
type Store = { tabs: Tab[]; at: string; side: "right" | "bottom"; size: { right: number; bottom: number }; split: number; pane: Pane | null; watch: string[]; font: number; wrap: boolean; map: boolean; live: boolean;
  set: (p: Partial<Store>) => void; open: (t: { source: string; name?: string; kept?: string; on?: string; lang?: "python" }) => string; edit: (id: string, p: Partial<Tab>) => void; close: (id: string) => void };
export const FRESH = `//@version=6\nindicator("My script", overlay = true)\nlength = input.int(20, "Length", minval = 1)\nsrc = input.source(close, "Source")\nplot(ta.ema(src, length), "Average", color.blue, 2)\n`;
export const FRESH_PYTHON = `title("My script", overlay=True)\nlength = param.int("Length", 20, low=1)\nsrc = param.price("Source", "close")\navg = ema(src, length)\nplot(avg, "Average", colours(avg > avg.shift(), "green", "red"), 2)\n`;
const nid = () => Math.random().toString(36).slice(2, 9);
export const useTabs = create<Store>()(persist((set, get) => ({
  tabs: [], at: "", side: "right", size: { right: 46, bottom: 44 }, split: 52, pane: null, watch: [], font: 13, wrap: false, map: false, live: false, set: (p) => set(p),
  open: ({ source, name, kept, on, lang }) => { const had = get().tabs.find((t) => (kept && t.kept === kept) || (on && t.on === on) || (!kept && t.source === source)); if (had) { set((s) => ({ at: had.id, tabs: on ? s.tabs.map((t) => (t.id === had.id ? { ...t, on } : t)) : s.tabs })); return had.id; } const id = nid(); set((s) => ({ tabs: [...s.tabs, { lang, id, name: name || titleOf(source), source, saved: kept ? source : "", kept, on }], at: id })); return id; },
  edit: (id, p) => set((s) => ({ tabs: s.tabs.map((t) => (t.id === id ? { ...t, ...p } : t)) })), close: (id) => set((s) => { const i = s.tabs.findIndex((t) => t.id === id), tabs = s.tabs.filter((t) => t.id !== id); return { tabs, at: s.at === id ? tabs[Math.min(i, tabs.length - 1)]?.id ?? "" : s.at }; }),
}), { name: "atlas:charts:code" }));
