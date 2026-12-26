"use client";

import { useQuery, useQueryClient } from "@tanstack/react-query";
import toast from "react-hot-toast";
import { create } from "zustand";
import { createJSONStorage, persist } from "zustand/middleware";
import { API_BASE_URL } from "@/lib/apiBase";
import { caller } from "@/lib/request";

export const BASE = `${API_BASE_URL}/labs/research`;
export const call = caller(BASE);

export type Kind = "number" | "scale" | "group" | "yesno" | "date" | "text" | "id";
export type Column = { key: string; label: string; kind: Kind; missing: number; different: number; counts?: [string, number][]; bins?: [number[], [number, number]]; mean?: number; sd?: number; dp?: number; min?: number | string; median?: number; max?: number | string; words?: Record<string, string>; many?: boolean; from?: string[]; formula?: string; reversed?: boolean };
export type Step = { op: string; off?: boolean; why?: string; did?: { said: string; code: string; error?: string; rows?: number; lost?: number; off?: boolean } } & Record<string, unknown>;
export type Aim = { said: string; study: string; settings: Record<string, unknown> };
export type Table = { id: string; project: string; name: string; source: string; sheets: string[]; sheet: string; file: boolean; rows: number; raw_rows: number; columns: Column[]; steps: Step[]; faults: { level: number; col: string | null; said: string; steps: { label: string; step: Step }[]; rows: number[] }[]; shape: { kind: string; said: string; time: string | null; unit: string | null; pages: string[] }; aims: Aim[]; print: string };

export type Input = { key: string; label: string; kind: "column" | "columns" | "choice" | "number" | "flag" | "text" | "date" | "names"; default: unknown; options: [string, string][]; takes: Kind[]; optional: boolean; more: boolean; lo: number | null; hi: number | null; step: number | null; help: string; when: [string, unknown[]] | null };
export type Study = { id: string; page: PageId; group: string; question: string; method: string; about: string; needs_data: boolean; mistakes: string[]; words: string; inputs: Input[] };
export type Coef = { b?: number | null; se?: number | null; p?: number | null; t?: number | null };
export type Cell = string | number | boolean | null | Coef | undefined;
export type AnswerTable = { id: string; title: string; cols: { key: string; label: string; as: string }[]; rows: Record<string, Cell>[]; note: string; kind?: string };
export type AnswerChart = { id: string; title: string; kind: string } & Record<string, unknown>;
export type Check = { name: string; ok: boolean | null; said: string; instead: string; to: string; settings: Record<string, unknown> };
export type Fact = { label: string; value: number | string | null; as: string };
export type Answer = { said: string; write: string; limits: string[]; tables: AnswerTable[]; charts: AnswerChart[]; checks: Check[]; facts: Record<string, Fact>; code: string; sources: string[]; more: Record<string, unknown> };
type RunHead = { id: string; project: string; study: string; options: Record<string, unknown>; title: string; note: string; mark: string; seconds: number; created: number; table: string | null; table_name: string; name: string; question: string; method: string; page: PageId; stale: boolean };
export type Run = RunHead & { answer: Answer; moved?: { label: string; as: string; was: number; now: number }[] };
export type RunRow = RunHead & { said: string; p: number | null; tables: { id: string; title: string }[]; charts: { id: string; title: string }[]; facts: Record<string, Fact> };
export type Next = { said: string; why: string; go: string; do?: string; settings?: Record<string, unknown> };
export type Comment = { id: string; place: string; who: string; text: string; done: number; at: number };
export type Card = { id: string; name: string; kind: string; updated: number; tables: number; runs: number; words: number | null };
export type Project = { id: string; name: string; kind: string; state: Record<string, unknown>; created: number; updated: number; tables: { id: string; name: string; source: string; rows: number; created: number }[]; runs: RunRow[]; words: number; refs: number; next: Next; diary: { what: string; said: string; place: string; at: number }[]; comments: Comment[]; groups: { code: string; secret: string; name: string; task: string; exercise: number }[]; links: { token: string; role: string; name: string; created: number; seen: number }[] };
export type PageId = "home" | "library" | "data" | "notebook" | "regression" | "survey" | "events" | "causal" | "timeseries" | "signals" | "paper";
export type Meta = { examples: { id: string; name: string; about: string; data: string }[]; studies: Study[]; goals: { id: string; said: string }[]; shelf: { id: string; name: string; about: string; source: string; asks: string[] }[]; templates: { id: string; name: string }[]; alarms: Record<string, { rate?: number; found?: number; of?: number; when?: string; draws: number; note: string }> };

/** The project every page is about, and the table each project was last working on. Kept in this browser. */
export const useOpen = create<{ project: string | null; table: Record<string, string>; open: (project: string | null) => void; pick: (project: string, table: string) => void }>()(persist((set) => ({
  project: null, table: {},
  open: (project) => set({ project }),
  pick: (project, table) => set((s) => ({ table: { ...s.table, [project]: table } })),
}), { name: "research-open", storage: createJSONStorage(() => localStorage) }));

const KEY = "research";
export const useMeta = () => useQuery({ queryKey: [KEY, "meta"], queryFn: () => call<Meta>("GET", "/studies"), staleTime: Infinity });
export const useProjects = () => useQuery({ queryKey: [KEY, "projects"], queryFn: () => call<{ projects: Card[] }>("GET", "/projects").then((d) => d.projects), staleTime: 30_000 });
export const useProject = (id: string | null) => useQuery({ queryKey: [KEY, "project", id], enabled: Boolean(id), queryFn: () => call<Project>("GET", `/projects/${id}`), staleTime: 30_000, retry: false });
export const useTable = (id: string | null | undefined) => useQuery({ queryKey: [KEY, "table", id], enabled: Boolean(id), queryFn: () => call<Table>("GET", `/tables/${id}`), staleTime: 60_000, retry: false });
export const useRun = (id: string | null | undefined) => useQuery({ queryKey: [KEY, "run", id], enabled: Boolean(id), queryFn: () => call<Run>("GET", `/runs/${id}`), staleTime: 60_000, retry: false });

/** The table in use: the one last worked on, else the newest. */
export function useCurrentTable(project: Project | undefined): string | null {
  const picked = useOpen((s) => (project ? s.table[project.id] : undefined));
  if (!project) return null;
  return project.tables.find((t) => t.id === picked)?.id ?? project.tables.at(-1)?.id ?? null;
}

/** Everything a reader changes. Each says what went wrong and refreshes what shows it. */
export function useDo() {
  const client = useQueryClient();
  const fresh = (...what: string[]) => Promise.all(what.map((w) => client.invalidateQueries({ queryKey: [KEY, ...w.split(":")] })));
  const tell = (e: unknown) => { toast.error(e instanceof Error ? e.message : "That did not work"); return null; };
  const table = async (work: Promise<Table>, say?: string) => {
    try {
      const t = await work;
      client.setQueryData([KEY, "table", t.id], t);
      void fresh("project", "projects");
      if (say) toast.success(say);
      return t;
    } catch (e) { return tell(e); }
  };
  return {
    client, fresh, tell,
    create: async (name: string, kind: string) => { try { const p = await call<Card>("POST", "/projects", { name, kind }); useOpen.getState().open(p.id); await fresh("projects"); return p; } catch (e) { return tell(e); } },
    example: async (which = "survey") => { try { const p = await call<Card>("POST", `/example?which=${which}`); useOpen.getState().open(p.id); await fresh("projects"); return p; } catch (e) { return tell(e); } },
    change: async (id: string, body: Record<string, unknown>) => { try { await call("PATCH", `/projects/${id}`, body); await fresh("project", "projects"); return true; } catch (e) { return tell(e); } },
    remove: async (id: string) => { try { await call("DELETE", `/projects/${id}`); if (useOpen.getState().project === id) useOpen.getState().open(null); await fresh("projects"); return true; } catch (e) { return tell(e); } },
    upload: (project: string, file: File, sheet?: string) => { const f = new FormData(); f.append("file", file); return table(call<Table>("POST", `/projects/${project}/tables${sheet ? `?sheet=${encodeURIComponent(sheet)}` : ""}`, f)); },
    paste: (project: string, text: string) => table(call<Table>("POST", `/projects/${project}/paste`, { text })),
    take: (project: string, body: Record<string, unknown>) => table(call<Table>("POST", `/projects/${project}/shelf`, body)),
    steps: (id: string, steps: Step[], say?: string) => table(call<Table>("PUT", `/tables/${id}/steps`, { steps }), say),
    rename: (id: string, name: string) => table(call<Table>("PATCH", `/tables/${id}`, { name })),
    dropTable: async (id: string) => { try { await call("DELETE", `/tables/${id}`); await fresh("project"); return true; } catch (e) { return tell(e); } },
    run: async (project: string, study: string, t: string | null, options: Record<string, unknown>) => { const r = await call<Run>("POST", `/projects/${project}/runs`, { study, table: t, options }); client.setQueryData([KEY, "run", r.id], r); void fresh("project"); return r; },
    again: async (id: string) => { try { const r = await call<Run>("POST", `/runs/${id}/again`); client.setQueryData([KEY, "run", id], r); void fresh("project"); return r; } catch (e) { return tell(e); } },
    allAgain: async (project: string) => { try { const r = await call<{ runs: { question: string; moved: { label: string }[] }[]; failed: { question: string; why: string }[] }>("POST", `/projects/${project}/again`); await fresh("project", "run"); return r; } catch (e) { return tell(e); } },
    side: async (project: string, runs: string[]) => { try { const r = await call<Run>("POST", `/projects/${project}/side`, { runs }); client.setQueryData([KEY, "run", r.id], r); await fresh("project"); return r; } catch (e) { return tell(e); } },
    mark: async (id: string, body: Record<string, unknown>) => { try { const r = await call<Run>("PATCH", `/runs/${id}`, body); client.setQueryData([KEY, "run", id], r); void fresh("project"); return r; } catch (e) { return tell(e); } },
    comment: async (project: string, text: string, place = "") => { try { await call("POST", `/projects/${project}/comments`, { text, place, who: "Me" }); await fresh("project"); return true; } catch (e) { return tell(e); } },
    settle: async (id: string, done: boolean) => { try { await call("PATCH", `/comments/${id}?done=${done}`); await fresh("project"); return true; } catch (e) { return tell(e); } },
    link: async (project: string, role: string, name: string) => { try { const l = await call<{ token: string }>("POST", `/projects/${project}/links`, { role, name }); await fresh("project"); return l; } catch (e) { return tell(e); } },
    unlink: async (token: string) => { try { await call("DELETE", `/links/${token}`); await fresh("project"); return true; } catch (e) { return tell(e); } },
  };
}

/** Opens a file the server makes, as a download. */
export async function save(path: string) {
  const wait = toast.loading("Making the file");
  try {
    const res = await fetch(BASE + path);
    if (!res.ok) throw new Error(((await res.json().catch(() => null)) as { detail?: string } | null)?.detail ?? "The file could not be made");
    const name = /filename="([^"]+)"/.exec(res.headers.get("Content-Disposition") ?? "")?.[1] ?? path.split("/").at(-1) ?? "file";
    const url = URL.createObjectURL(await res.blob()), a = document.createElement("a");
    a.href = url; a.download = name; a.click();
    setTimeout(() => URL.revokeObjectURL(url), 10_000);
    toast.success(name, { id: wait });
  } catch (e) { toast.error(e instanceof Error ? e.message : "The file could not be made", { id: wait }); }
}
