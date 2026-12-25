"use client";

import { useQuery } from "@tanstack/react-query";
import { create } from "zustand";
import { createJSONStorage, persist } from "zustand/middleware";
import { API_BASE_URL } from "@/lib/apiBase";
import { caller } from "@/modules/portfolio/api";
import { metaOf, type Meta } from "@/modules/portfolio/card";
import type { FeatureResult } from "@/modules/research/types";

export const FACTORS_BASE = `${API_BASE_URL}/labs/factors/v3`;
export const ask = caller(FACTORS_BASE);

export type Listed = { key: string; name: string; theme: string; paper: string; ours: boolean; ready: boolean };
export type About = { key: string; name: string; theme: string; says: string; formula: string; paper: string; year: number; sample: [number, number]; ours: boolean; source: string; downloaded?: string; twin: string | null; twin_key: string | null };
export const metaFor = (r: FeatureResult) => metaOf(r) as Meta & { factor: About };

/** The factor the Factor page is about, kept in this browser. */
export const useFactor = create<{ id: string; set: (id: string) => void }>()(persist((set) => ({ id: "mom_12", set: (id) => set({ id }) }), { name: "factors-active", storage: createJSONStorage(() => localStorage) }));

/** Every factor that can be opened, ours first. */
export const useFactors = (where: "usa" | "india", on = true) => useQuery({ queryKey: ["factors", where], enabled: on, staleTime: Infinity, queryFn: () => ask<{ factors: Listed[] }>("GET", `/factors?where=${where}`).then((r) => r.factors) });

export type Payload = Record<string, unknown>;
export type Change = { key: string; was: unknown; now: unknown };
/** A factor of the reader's own. `frozen` is when it began to be followed. */
export type Idea = { id: string; name: string; updated: number; frozen: number | null; version: number; payload: Payload; tries: number; versions?: { n: number; payload: Payload; changed: Change[]; at: number }[] };
export const useIdeas = () => useQuery({ queryKey: ["factors", "ideas"], queryFn: () => ask<{ ideas: Idea[] }>("GET", "/ideas").then((r) => r.ideas) });
export type ScoreFile = { id: string; name: string; kind: "scores" | "returns"; rows: number; names: number; from: string; to: string; problems: { row: number | null; why: string }[]; problem_count: number };
export const useFiles = () => useQuery({ queryKey: ["factors", "files"], queryFn: () => ask<{ files: ScoreFile[] }>("GET", "/files").then((r) => r.files) });

/** Which saved factor Test is about. Kept beside its settings, so that saving is not a change to run again. */
export const useOwn = create<{ id: string; set: (id: string) => void }>()(persist((set) => ({ id: "", set: (id) => set({ id }) }), { name: "factors-own", storage: createJSONStorage(() => localStorage) }));
