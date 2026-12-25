"use client";

import { useQuery } from "@tanstack/react-query";
import { useRouter } from "next/navigation";
import { create } from "zustand";
import { createJSONStorage, persist } from "zustand/middleware";
import { API_BASE_URL } from "@/lib/apiBase";
import { caller } from "@/modules/portfolio/api";
import { metaOf, type Meta } from "@/modules/portfolio/card";
import { syncPart } from "@/modules/research/cardSync";
import type { FeatureResult, FeatureSpec } from "@/modules/research/types";

export const VOL_BASE = `${API_BASE_URL}/labs/volatility/v3`;
export const ask = caller(VOL_BASE);

/** How every page measures a day and writes volatility, and what it can say about the reader's own money. */
export type Common = { measure?: string; unit?: string; hold?: number; portfolio?: string };
type Store = { name: string; chain: string; common: Common; setChain: (chain: string) => void; open: boolean; setName: (name: string) => void; set: (common: Common) => void; setOpen: (open: boolean) => void };
export const useVol = create<Store>()(persist((set) => ({ name: "SPY", chain: "NIFTY", setChain: (chain) => set({ chain }), common: {}, open: false, setName: (name) => set({ name }), set: (common) => set({ common }), setOpen: (open) => set({ open }) }), { name: "volatility", storage: createJSONStorage(() => localStorage), partialize: ({ name, chain, common }) => ({ name, chain, common }) }));
syncPart("volatility_common", { get: () => useVol.getState().common, set: (common: never) => useVol.setState({ common }), subscribe: useVol.subscribe, empty: (v: Common) => !Object.keys(v ?? {}).length });

/** Pages about one name. The others have cards that take it too, and are run again when it changes. */
export const ONE = new Set(["voname", "voforecast", "voevents", "vosize"]);
export const payloadOf = (form: Record<string, unknown>) => { const s = useVol.getState(); return { ...form, name: s.name, chain: s.chain, common: s.common }; };

export type Subject = { name: string; label: string; family: string; sector: string; currency: string; from: string; price: number; text: string };
export type VolMeta = Meta & { subject: Subject | null; headline: string };
export const metaFor = (r: FeatureResult) => metaOf(r) as VolMeta;

export type Found = { name: string; said: string; family: string };
export const useNames = (q: string, on = true, limit = 30) => useQuery({ queryKey: ["volatility", "names", q, limit], enabled: on, staleTime: Infinity, queryFn: () => ask<{ names: Found[] }>("GET", `/names?q=${encodeURIComponent(q)}&limit=${limit}`).then((r) => r.names) });
/** What can be chosen for every page, filled when the pages are read. */
export const CHOICES: { measures: [string, string][]; units: [string, string][] } = { measures: [], units: [] };

export type Chain = { key: string; name: string; group: string };
export const useChains = (on: boolean) => useQuery({ queryKey: ["volatility", "chains"], enabled: on, staleTime: 300_000, queryFn: () => ask<{ chains: Chain[] }>("GET", "/chains").then((r) => r.chains) });

/** Opens the Name page on a name. */
export function useOpenName() {
  const router = useRouter(), set = useVol((s) => s.setName);
  return (name: string) => { set(name); router.push(`/volatility/name?n=${encodeURIComponent(name)}`); };
}

/** The pages of Volatility for another lab that shows their cards. */
export function useVolPages(): FeatureSpec[] {
  return useQuery({ queryKey: ["volatility", "pages"], staleTime: Infinity, retry: false, queryFn: async () => { const [{ VOL_LAB }, raw] = await Promise.all([import("./volLab"), ask<unknown>("GET", "/features")]); return VOL_LAB.manifest(raw); } }).data ?? NONE;
}
const NONE: FeatureSpec[] = [];
