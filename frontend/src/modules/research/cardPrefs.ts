"use client";

import { create } from "zustand";
import { createJSONStorage, persist } from "zustand/middleware";
import type { Item } from "./layouts";

/** Per-feature card customisation: which outputs show, how wide, and in what order. Survives new runs. */
export type CardPref = { hidden?: boolean; span?: number; order?: number; copies?: number };
/** An output the reader built from nothing: its chart is kept with the other charts, under this id. */
export type Added = { id: string; section: string; span: number };
export type Arrangement = { prefs: Record<string, CardPref>; added: Added[] };
type Store = {
  prefs: Record<string, Record<string, CardPref>>;
  added: Record<string, Added[]>;
  /** Arrangements kept by name, for each feature. */
  layouts: Record<string, Record<string, Arrangement>>;
  set: (feature: string, card: string, p: Partial<CardPref>) => void;
  reset: (feature: string) => void;
  add: (feature: string, a: Added) => void;
  drop: (feature: string, id: string) => void;
  keep: (feature: string, name: string) => void;
  forget: (feature: string, name: string) => void;
  use: (feature: string, name: string) => void;
};

export const cardId = (i: Item) => i.keys.join("+") + (i.view ? `:${i.view}` : "") + (i.copy ? `#${i.copy}` : "");
export const isOwn = (id: string) => id.startsWith("own:");
export const newOwn = () => `own:${Math.random().toString(36).slice(2, 12)}`;
export const ownItem = (id: string, span = 6): Item => ({ keys: [id], span, always: true });
const without = <T,>(all: Record<string, T>, key: string) => Object.fromEntries(Object.entries(all).filter(([k]) => k !== key));

export const useCardPrefs = create<Store>()(persist((set) => ({
  prefs: {}, added: {}, layouts: {},
  set: (feature, card, p) => set((s) => ({ prefs: { ...s.prefs, [feature]: { ...s.prefs[feature], [card]: { ...s.prefs[feature]?.[card], ...p } } } })),
  reset: (feature) => set((s) => ({ prefs: without(s.prefs, feature) })),
  add: (feature, a) => set((s) => ({ added: { ...s.added, [feature]: [...(s.added[feature] ?? []), a] } })),
  drop: (feature, id) => set((s) => ({ added: { ...s.added, [feature]: (s.added[feature] ?? []).filter((a) => a.id !== id) } })),
  keep: (feature, name) => set((s) => ({ layouts: { ...s.layouts, [feature]: { ...s.layouts[feature], [name]: { prefs: s.prefs[feature] ?? {}, added: s.added[feature] ?? [] } } } })),
  forget: (feature, name) => set((s) => ({ layouts: { ...s.layouts, [feature]: without(s.layouts[feature] ?? {}, name) } })),
  use: (feature, name) => set((s) => { const l = s.layouts[feature]?.[name]; return l ? { prefs: { ...s.prefs, [feature]: l.prefs }, added: { ...s.added, [feature]: l.added } } : {}; }),
}), { name: "research-card-prefs", storage: createJSONStorage(() => localStorage) }));

const NONE: Record<string, CardPref> = {}, NO_ADDED: Added[] = [], NO_LAYOUTS: Record<string, Arrangement> = {};
export const useFeaturePrefs = (feature: string) => useCardPrefs((s) => s.prefs[feature] ?? NONE);
export const useAdded = (feature: string) => useCardPrefs((s) => s.added[feature] ?? NO_ADDED);
export const useLayouts = (feature: string) => useCardPrefs((s) => s.layouts[feature] ?? NO_LAYOUTS);

/** Items in the reader's order with their chosen widths; hidden ones removed unless asked for. */
export function arrange(items: Item[], prefs: Record<string, CardPref>, keepHidden = false): Item[] {
  return items
    .flatMap((it) => [it, ...Array.from({ length: prefs[cardId(it)]?.copies ?? 0 }, (_, c) => ({ ...it, copy: c + 1 }))])
    .map((it, i) => ({ it, i, p: prefs[cardId(it)] ?? {} }))
    .filter(({ p }) => keepHidden || !p.hidden)
    .sort((a, b) => (a.p.order ?? a.i) - (b.p.order ?? b.i))
    .map(({ it, p }) => (p.span ? { ...it, span: p.span } : it));
}
/** The list with one card put before or after another. */
export function placed<T>(list: T[], from: T, to: T, after: boolean): T[] {
  const rest = list.filter((x) => x !== from), at = rest.indexOf(to);
  return at < 0 || from === to ? list : [...rest.slice(0, at + (after ? 1 : 0)), from, ...rest.slice(at + (after ? 1 : 0))];
}

/** Outputs pinned to a board, each tied to the run it came from. A pin without a board belongs to the first one, called Board. */
export type Pin = { featureId: string; card: string; jobId: string; at: number; board?: string; span?: number };
export const FIRST_BOARD = "Board";
export const boardOf = (p: Pin) => p.board ?? FIRST_BOARD;
type PinStore = { pins: Pin[]; toggle: (p: Omit<Pin, "at">) => void; remove: (card: string, featureId: string, board?: string) => void; move: (from: Pin, to: Pin, after?: boolean) => void; change: (p: Pin, c: Partial<Pin>) => void; rename: (from: string, to: string) => void; clear: (board: string) => void };
const same = (a: Omit<Pin, "at">, b: Omit<Pin, "at">) => a.featureId === b.featureId && a.card === b.card && (a.board ?? FIRST_BOARD) === (b.board ?? FIRST_BOARD);
export const usePins = create<PinStore>()(persist((set) => ({
  pins: [],
  toggle: (p) => set((s) => (s.pins.some((x) => same(x, p)) ? { pins: s.pins.filter((x) => !same(x, p)) } : { pins: [{ ...p, at: Date.now() }, ...s.pins].slice(0, 120) })),
  remove: (card, featureId, board) => set((s) => ({ pins: s.pins.filter((x) => !(x.featureId === featureId && x.card === card && (board === undefined || boardOf(x) === board))) })),
  move: (from, to, after) => set((s) => ({ pins: placed(s.pins, from, to, after ?? s.pins.indexOf(from) < s.pins.indexOf(to)) })),
  change: (p, c) => set((s) => ({ pins: s.pins.map((x) => (x === p ? { ...x, ...c } : x)) })),
  rename: (from, to) => set((s) => ({ pins: s.pins.map((x) => (boardOf(x) === from ? { ...x, board: to } : x)) })),
  clear: (board) => set((s) => ({ pins: s.pins.filter((x) => boardOf(x) !== board) })),
}), { name: "research-pins", storage: createJSONStorage(() => localStorage) }));
