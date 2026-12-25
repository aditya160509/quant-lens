"use client";

import { create } from "zustand";
import { createJSONStorage, persist } from "zustand/middleware";
import { syncPart } from "@/modules/research/cardSync";

/** A card on a page of the reader's own. It follows the page's portfolio unless it names one. */
export type Put = { id: string; feature: string; card: string; span: number; pid?: string; /** Words of the reader's own in place of a card. */ text?: string };
/** A page of the reader's own: any cards from any page, live. An empty `pid` follows the open portfolio, an empty `benchmark` its own. */
export type Own = { id: string; name: string; cards: Put[]; pid?: string; period?: string; benchmark?: string; /** For paper and links: a picture, a colour and a line under the name. */ logo?: string; colour?: string; line?: string };

export const uid = () => Math.random().toString(36).slice(2, 10);
const put = (feature: string, card: string, span: number): Put => ({ id: uid(), feature, card, span });
/** Pages to start from. */
export const STARTS: [string, () => Put[]][] = [
  ["Empty", () => []],
  ["Every morning", () => [put("pfoverview", "value_line", 8), put("pfoverview", "actions", 4), put("pfoverview", "changes", 6), put("pfoverview", "guard", 6)]],
  ["Risk on one page", () => [put("pfrisk", "risk_shares", 6), put("pfrisk", "loss_methods", 6), put("pfstress", "crises", 6), put("pfrisk", "correlation", 6), put("pfrisk", "fall_chance", 12)]],
  ["For a client", () => [put("pfoverview", "value_line", 12), put("pfperformance", "years", 5), put("pfoverview", "allocation", 7), put("pfperformance", "periods", 12), put("pfperformance", "added", 12)]],
  ["Factors today", () => [put("fanow", "f_ranked", 12), put("fanow", "f_mine", 6), put("fanow", "f_news", 6), put("fanow", "f_cheap", 6), put("fanow", "f_crowd", 6)]],
  ["Volatility today", () => [put("vonow", "vm_barometer", 12), put("vonow", "vm_changed", 6), put("vooptions", "vx_futures", 6), put("voscreen", "vs_woken", 12), put("voevents", "ve_calendar", 12)]],
  ["Before trading", () => [put("pfrebalance", "orders", 12), put("pfrebalance", "drift", 7), put("pfrebalance", "worth_it", 5), put("pfrisk", "selling", 12)]],
];

type Store = { pages: Own[]; add: (p: Own) => void; change: (id: string, c: Partial<Own>) => void; cards: (id: string, f: (c: Put[]) => Put[]) => void; drop: (id: string) => void; back: (p: Own, at: number) => void };
export const usePages = create<Store>()(persist((set) => ({
  pages: [],
  add: (p) => set((s) => ({ pages: [...s.pages, p] })),
  change: (id, c) => set((s) => ({ pages: s.pages.map((p) => (p.id === id ? { ...p, ...c } : p)) })),
  cards: (id, f) => set((s) => ({ pages: s.pages.map((p) => (p.id === id ? { ...p, cards: f(p.cards).slice(0, 40) } : p)) })),
  drop: (id) => set((s) => ({ pages: s.pages.filter((p) => p.id !== id) })),
  back: (p, at) => set((s) => ({ pages: [...s.pages.slice(0, at), p, ...s.pages.slice(at)] })),
}), { name: "portfolio-pages", storage: createJSONStorage(() => localStorage) }));
syncPart("portfolio_pages", { get: () => usePages.getState().pages, set: (pages: never) => usePages.setState({ pages }), subscribe: usePages.subscribe, empty: (v: unknown[]) => !v.length });
