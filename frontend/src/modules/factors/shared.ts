"use client";

import { create } from "zustand";
import { createJSONStorage, persist } from "zustand/middleware";
import { syncPart } from "@/modules/research/cardSync";
import { useStudies } from "@/modules/research/store";
import type { FeatureSpec } from "@/modules/research/types";

/** Which names and days every page looks at. Nothing set: all of them. */
export type View = { start?: string; end?: string; names?: "list" | "screen"; list?: string; screen?: string; price?: number; size?: number };
/** Settings that start the same on every page that has them. */
export const STARTS = { cost: ["Cost of a trade", "bps"], dollars: ["Least traded a day", "$M"], most: ["Only the names that trade most", ""], model: ["Exposure against", ""] } as const;
export type Starts = Partial<Record<keyof typeof STARTS, number | string>>;

type Store = { view: View; starts: Starts; open: boolean; setOpen: (open: boolean) => void; set: (view: View, starts: Starts) => void };
export const useCommon = create<Store>()(persist((set) => ({ view: {}, starts: {}, open: false, setOpen: (open) => set({ open }), set: (view, starts) => set({ view, starts }) }), { name: "factors-common", storage: createJSONStorage(() => localStorage), partialize: ({ view, starts }) => ({ view, starts }) }));
syncPart("factors_common", { get: () => { const { view, starts } = useCommon.getState(); return { view, starts }; }, set: (v: never) => useCommon.setState(v), subscribe: useCommon.subscribe, empty: (v: { view: View; starts: Starts }) => !Object.keys(v.view ?? {}).length && !Object.keys(v.starts ?? {}).length });

/** The pages as the API lists them, filled when they are read. */
export const FEATURES: { all: FeatureSpec[] } = { all: [] };

/** What goes with every request, left out where nothing is set. */
export const viewNow = () => { const { view } = useCommon.getState(); return Object.keys(view).length ? { view } : {}; };
export const viewKey = (v: unknown) => JSON.stringify(Object.entries((v ?? {}) as View).filter(([, x]) => x !== undefined && x !== "").sort());

/** Puts the starting settings on every page that has them. One that was cleared goes back to the page's own. */
export function spread(was: Starts, now: Starts) {
  for (const f of FEATURES.all) {
    const own = Object.fromEntries(f.inputs.map((i) => [i.key, i.default])), keys = (Object.keys(STARTS) as (keyof Starts)[]).filter((k) => k in own && was[k] !== now[k]);
    if (keys.length) useStudies.getState().setForm(f.id, (form) => ({ ...form, ...Object.fromEntries(keys.map((k) => [k, now[k] ?? own[k]])) }), own);
  }
}

/** In a few words, for the button. */
export function said(v: View, screen?: string) {
  const day = (d: string) => new Date(`${d}T00:00:00Z`).toLocaleDateString("en-GB", { month: "short", year: "numeric", timeZone: "UTC" });
  const names = v.names === "list" ? `${(v.list ?? "").split(/[,;\s]+/).filter(Boolean).length} names` : v.names === "screen" ? screen ?? "Your list" : "All names";
  const days = v.start && v.end ? `${day(v.start)} to ${day(v.end)}` : v.start ? `from ${day(v.start)}` : v.end ? `to ${day(v.end)}` : "";
  return [names, v.price ? `$${v.price} or more` : "", v.size ? `worth $${v.size} m or more` : "", days].filter(Boolean).join(", ");
}
