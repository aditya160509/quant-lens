"use client";

import type { VelaWorkspace } from "@luxalgo/vela/workspace";
import { create } from "zustand";
import type { FeatureSpec } from "@/modules/research/types";

/** What the parts of the chart page share: the workspace itself, where its side panels live, and what is open. */

export type Window_ = "indicators" | "symbols" | "numbers" | "layouts" | "alert" | "replay" | null;
export type Script = { id: string; name: string; source: string; saved: string; kept?: string };
type Desk = {
  ws: VelaWorkspace | null; /** The bodies the workspace gave our side panels. */ bodies: Record<string, HTMLElement>; symbol: string; tf: string; /** Goes up when the active chart changes. */ turn: number;
  open: Window_; at: { x: number; y: number } | null; seed: unknown; dock: "editor" | "tester" | "screener" | null; features: FeatureSpec[]; layout: { id: string; name: string } | null; changed: boolean;
  set: (p: Partial<Desk>) => void; show: (w: Window_, at?: { x: number; y: number } | null, seed?: unknown) => void;
};
export const useDesk = create<Desk>((set) => ({ ws: null, bodies: {}, symbol: "", tf: "1D", turn: 0, open: null, at: null, seed: null, dock: null, features: [], layout: null, changed: false, set: (p) => set(p), show: (open, at = null, seed = null) => set({ open, at, seed }) }));
export const desk = () => useDesk.getState();
/** The active chart. */
export const chart = () => desk().ws?.chart;
/** Puts a symbol on the active chart. Its source is named so that formulas, factors and names beyond our list are found too. */
export const visit = (symbol: string) => desk().ws?.active.setSymbol(`atlas:${symbol.replace(/^atlas:/, "")}`);
