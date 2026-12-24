import { create } from "zustand";
import { createJSONStorage, persist } from "zustand/middleware";
import type { FeatureResult } from "@/modules/research/types";
import type { Over } from "./calc";
import { metaOf, paramText, paramsOf, statsOf, type Cell } from "./shared";

/** How the reader left the page, kept per strategy on this device. */
export type Prefs = {
  /** The statistic every view ranks and colours by. */
  goal?: string; /** What the map colours by: the goal, "tries", "year" or a statistic taken away from the goal. */ paint?: string; axes?: [string, string]; view?: "map" | "pairs" | "years" | "3d"; over?: Over | "held"; held?: Record<string, number>; smooth?: boolean; plain?: boolean;
  up?: string; colourBy?: string; outcome?: "scatter" | "tenths" | "spread"; wide?: boolean; fan?: "plateau" | "all"; show?: "all" | "robust" | "starred" | "excluded"; apart?: boolean; filter?: string;
};
export type Mark = { star?: boolean; note?: string };
type Store = { prefs: Record<string, Prefs>; marks: Record<string, Record<string, Mark>>; setPrefs: (id: string, p: Partial<Prefs>) => void; mark: (id: string, setting: string, m: Mark) => void };
const useStore = create<Store>()(persist((set) => ({
  prefs: {}, marks: {},
  setPrefs: (id, p) => set((s) => ({ prefs: { ...s.prefs, [id]: { ...s.prefs[id], ...p } } })),
  mark: (id, setting, m) => set((s) => { const { [setting]: old, ...rest } = s.marks[id] ?? {}, next = { ...old, ...m }; return { marks: { ...s.marks, [id]: next.star || next.note ? { ...rest, [setting]: next } : rest } }; }),
}), { name: "studio-sweep", storage: createJSONStorage(() => localStorage), version: 1 }));

const idOf = (r: FeatureResult) => metaOf(r).strategy?.id ?? "draft", NO_PREFS: Prefs = {}, NO_MARKS: Record<string, Mark> = {};
export function usePrefs(r: FeatureResult): [Prefs, (p: Partial<Prefs>) => void] {
  const id = idOf(r), prefs = useStore((s) => s.prefs[id] ?? NO_PREFS), set = useStore((s) => s.setPrefs);
  return [prefs, (p) => set(id, p)];
}
/** The shared goal. A choice this sweep has no numbers for falls back to its own objective. */
export function useGoal(r: FeatureResult): [string, (k: string) => void] {
  const [p, set] = usePrefs(r);
  return [p.goal && statsOf(r).includes(p.goal) ? p.goal : "score", (goal) => set({ goal })];
}
export const settingKey = (r: FeatureResult, c: Cell) => paramText(paramsOf(r, c));
/** Stars and notes belong to the setting, not to the run, so they are still there after the next sweep. */
export function useMarks(r: FeatureResult) {
  const id = idOf(r), marks = useStore((s) => s.marks[id] ?? NO_MARKS), set = useStore((s) => s.mark);
  return { of: (c: Cell): Mark => marks[settingKey(r, c)] ?? {}, set: (c: Cell, m: Mark) => set(id, settingKey(r, c), m), all: marks };
}

const NONE: number[] = [];
/** One selection for the whole page, by trial number. Another run starts with nothing picked. */
const usePicks = create<{ run: string; trials: number[] }>(() => ({ run: "", trials: NONE }));
export function usePicked(r: FeatureResult): [number[], (next: number[]) => void] {
  const run = metaOf(r).run?.id ?? metaOf(r).run_hash ?? "", trials = usePicks((s) => (s.run === run ? s.trials : NONE));
  return [trials, (next) => usePicks.setState({ run, trials: next.length ? next : NONE })];
}
export const toggled = (list: number[], t: number) => (list.includes(t) ? list.filter((x) => x !== t) : [...list, t]);
/** Up to this many picks are compared line by line, each in its own colour; more are read as a region. */
export const MAX_COMPARED = 4;
const COLOURS = ["var(--c2)", "var(--c3)", "var(--c5)", "var(--c4)"];
export const pickColour = (picked: number[], t: number) => COLOURS[picked.length <= MAX_COMPARED ? Math.max(0, picked.indexOf(t)) : 0];

/** What the pointer or the keyboard is on right now; only the small card listens to it. */
export const usePeek = create<{ owner: string | null; trial: number; x: number; y: number }>(() => ({ owner: null, trial: 0, x: 0, y: 0 }));
