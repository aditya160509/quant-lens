"use client";

import { useQuery, useQueryClient } from "@tanstack/react-query";
import toast from "react-hot-toast";
import { create } from "zustand";
import { createJSONStorage, persist } from "zustand/middleware";
import { API_BASE_URL } from "@/lib/apiBase";
import { caller } from "@/modules/portfolio/api";
import { metaOf, type Meta } from "@/modules/portfolio/card";
import type { FeatureResult, FeatureSpec } from "@/modules/research/types";

export const FACTORS_BASE = `${API_BASE_URL}/labs/factors/v3`;
export const ask = caller(FACTORS_BASE);

/** Asks for a file with these settings and saves it. */
export async function saveFile(path: string, body: unknown, name: string) {
  const r = await fetch(`${FACTORS_BASE}${path}`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
  if (!r.ok) throw new Error(((await r.json().catch(() => ({}))) as { detail?: string }).detail ?? "The file could not be made");
  const a = document.createElement("a"); a.href = URL.createObjectURL(await r.blob()); a.download = name; a.click(); URL.revokeObjectURL(a.href);
}

export type Listed = { key: string; name: string; theme: string; paper: string; ours: boolean; ready: boolean };
export type About = { key: string; name: string; theme: string; says: string; formula: string; paper: string; year: number; sample: [number, number]; ours: boolean; source: string; downloaded?: string; twin: string | null; twin_key: string | null };
export const metaFor = (r: FeatureResult) => metaOf(r) as Meta & { factor: About };

/** The factor the Factor page is about, kept in this browser. */
export const useFactor = create<{ id: string; set: (id: string) => void }>()(persist((set) => ({ id: "mom_12", set: (id) => set({ id }) }), { name: "factors-active", storage: createJSONStorage(() => localStorage) }));

/** Every factor that can be opened, ours first. */
export const useFactors = (where: "usa" | "india", on = true) => useQuery({ queryKey: ["factors", where], enabled: on, staleTime: Infinity, queryFn: () => ask<{ factors: Listed[] }>("GET", `/factors?where=${where}`).then((r) => r.factors) });

const today = () => new Date().toISOString().slice(0, 10);
/** The day of the visit before this one. A new visit begins on another day. */
export const useVisit = create<{ now: string; before: string; come: () => void }>()(persist((set) => ({ now: "", before: "", come: () => set((s) => (s.now === today() ? s : { now: today(), before: s.now })) }), { name: "factors-visit", storage: createJSONStorage(() => localStorage) }));

export type Payload = Record<string, unknown>;
export type Change = { key: string; was: unknown; now: unknown };
/** A factor of the reader's own. `frozen` is when it began to be followed. */
export type Idea = { id: string; name: string; updated: number; frozen: number | null; version: number; payload: Payload; tries: number; versions?: { n: number; payload: Payload; changed: Change[]; at: number }[] };
export const useIdeas = () => useQuery({ queryKey: ["factors", "ideas"], queryFn: () => ask<{ ideas: Idea[] }>("GET", "/ideas").then((r) => r.ideas) });
export type ScoreFile = { id: string; name: string; kind: "scores" | "returns"; rows: number; names: number; from: string; to: string; problems: { row: number | null; why: string }[]; problem_count: number };
export const useFiles = () => useQuery({ queryKey: ["factors", "files"], queryFn: () => ask<{ files: ScoreFile[] }>("GET", "/files").then((r) => r.files) });

/** Which saved factor Test is about. Kept beside its settings, so that saving is not a change to run again. */
export const useOwn = create<{ id: string; set: (id: string) => void }>()(persist((set) => ({ id: "", set: (id) => set({ id }) }), { name: "factors-own", storage: createJSONStorage(() => localStorage) }));

/** Keeps a hidden factor by name. It is then among the factors of every page, and a symbol in Studio and Portfolio. */
export function useKeep(r: FeatureResult) {
  const cache = useQueryClient();
  return async (factor: number, name: string) => {
    try {
      const got = await ask<{ key: string; name: string }>("POST", "/hidden", { payload: (metaOf(r) as Meta & { run: { payload: Payload } }).run.payload, factor, name });
      await cache.invalidateQueries({ queryKey: ["factors"] });
      toast.success(`${got.name} is kept. Find it by name among the factors`);
    } catch (e) { toast.error((e as Error).message); }
  };
}

/** Keeps a file of scores or of one factor's returns, and says how it was read. */
export function sendFile(file: File) {
  const body = new FormData(); body.append("file", file);
  return ask<ScoreFile>("POST", "/files", body);
}

/** An answer in plain text. */
export async function askText(path: string, body: unknown) {
  const r = await fetch(`${FACTORS_BASE}${path}`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
  if (!r.ok) throw new Error(((await r.json().catch(() => null)) as { detail?: string } | null)?.detail ?? "Not answered");
  return r.text();
}

/** The pages of Factors for another lab that shows their cards. */
export function useFactorPages(): FeatureSpec[] {
  return useQuery({ queryKey: ["factors", "pages"], staleTime: Infinity, retry: false, queryFn: async () => { const [{ FACTORS_LAB }, raw] = await Promise.all([import("./factorsLab"), ask<unknown>("GET", "/features")]); return FACTORS_LAB.manifest(raw); } }).data ?? NONE;
}
const NONE: FeatureSpec[] = [];
