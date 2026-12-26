"use client";

import type { VelaWorkspace } from "@luxalgo/vela/workspace";
import { create } from "zustand";
import type { FeatureSpec } from "@/modules/research/types";

/** What the parts of the chart page share: the workspace itself, where its side panels live, and what is open. */

export type Window_ = "indicators" | "symbols" | "numbers" | "layouts" | "alert" | "replay" | null;
export type Script = { id: string; name: string; source: string; saved: string; kept?: string };
/** A study the code of a strategy can use. */
export type InCode = { name: string; title: string; overlay: boolean; inputs: Record<string, [number, number, number, number]>; outputs: string[] };
export type Build = { add?: (x: InCode) => void; max?: () => void };
type Desk = {
  dark: boolean;
  ws: VelaWorkspace | null; /** The bodies the workspace gave our side panels. */ bodies: Record<string, HTMLElement>; symbol: string; tf: string; /** Goes up when the active chart changes. */ turn: number;
  open: Window_; at: { x: number; y: number } | null; seed: unknown; dock: "editor" | "tester" | "screener" | null; features: FeatureSpec[]; /** What Build adds to the chart of a strategy. */ build: Build | null; layout: { id: string; name: string } | null; changed: boolean;
  set: (p: Partial<Desk>) => void; show: (w: Window_, at?: { x: number; y: number } | null, seed?: unknown) => void;
};
export const useDesk = create<Desk>((set) => ({ dark: true, ws: null, bodies: {}, symbol: "", tf: "1D", turn: 0, open: null, at: null, seed: null, dock: null, features: [], build: null, layout: null, changed: false, set: (p) => set(p), show: (open, at = null, seed = null) => set({ open, at, seed }) }));
export const desk = () => useDesk.getState();
/** The active chart. */
export const chart = () => desk().ws?.chart;
/** Puts a symbol on the active chart. Its source is named so that formulas, factors and names beyond our list are found too. */
export const visit = (symbol: string) => desk().ws?.active.setSymbol(`atlas:${symbol.replace(/^atlas:/, "")}`);
type Saved = { charts?: unknown[]; ground?: string };
/** Colours that belong to the theme, by the part of a chart's settings that holds them. */
const GROUND: Record<string, string[]> = { layout: ["background", "textColor"], crosshair: ["color", "labelBackground"], priceScale: ["borderColor"], panes: ["separatorColor"], candles: ["upColor", "downColor", "borderUpColor", "borderDownColor", "wickUpColor", "wickDownColor"], bars: ["upColor", "downColor"], columns: ["upColor", "downColor"], line: ["color"] };
type Look = Record<string, Record<string, unknown>> & { grid?: Record<string, Record<string, unknown>> };
const bare = (o: Record<string, unknown> | undefined, keys: string[]) => o && Object.fromEntries(Object.entries(o).filter(([k]) => !keys.includes(k)));
/** An arrangement as it is saved: with the theme it was made in, and without the studies a strategy brings, which come from its code each time. */
export const packed = <T extends Saved>(state: T): T => ({ ...state, ground: desk().dark ? "dark" : "light", charts: state.charts?.map((c) => { const x = c as { indicators?: { natives?: unknown[] } }, ours = (n: unknown) => (typeof n === "string" ? n : String((n as { type?: string })?.type ?? "")).startsWith("atlas."); return x.indicators?.natives ? { ...x, indicators: { ...x.indicators, natives: x.indicators.natives.filter((n) => !ours(n)) } } : x; }) });
/** An arrangement as it is opened: one made in the other theme leaves the colours of the ground to this one. */
export const fitted = <T extends Saved>(state: T): T => {
  const first = (state.charts?.[0] as { rendererConfig?: Look } | undefined)?.rendererConfig?.layout?.background, m = /^#(..)(..)(..)/.exec(String(first ?? "")), was = state.ground ?? (m ? (parseInt(m[1]!, 16) + parseInt(m[2]!, 16) + parseInt(m[3]!, 16) > 384 ? "light" : "dark") : null); if (!was || was === (desk().dark ? "dark" : "light")) return state;
  return { ...state, charts: state.charts?.map((c) => { const x = c as { rendererConfig?: Look }, r = x.rendererConfig; if (!r) return x; const { grid, ...rest } = r; return { ...x, rendererConfig: { ...Object.fromEntries(Object.entries(rest).map(([k, v]) => [k, GROUND[k] ? bare(v, GROUND[k]!) : v])), ...(grid ? { grid: Object.fromEntries(Object.entries(grid).map(([k, v]) => [k, bare(v as Record<string, unknown>, ["color"])])) } : {}) } }; }) };
};
