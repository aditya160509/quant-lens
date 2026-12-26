"use client";

import { create } from "zustand";
import { createJSONStorage, persist } from "zustand/middleware";
import type { Options } from "./Form";

/** What was last set for each study of each project, kept in this browser, and the run on show. */
export const useForms = create<{ forms: Record<string, Options>; runs: Record<string, string>; set: (key: string, o: Options) => void; show: (key: string, run: string | null) => void }>()(persist((set) => ({
  forms: {}, runs: {},
  set: (key, o) => set((s) => ({ forms: { ...s.forms, [key]: o } })),
  show: (key, run) => set((s) => { const runs = { ...s.runs }; if (run) runs[key] = run; else delete runs[key]; return { runs }; }),
}), { name: "research-forms", storage: createJSONStorage(() => localStorage) }));

export const formKey = (project: string, study: string) => `${project}:${study}`;
