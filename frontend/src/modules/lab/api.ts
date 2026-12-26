"use client";

import { useMutation, useQueries, useQuery } from "@tanstack/react-query";
import { useEffect, useMemo } from "react";
import { create } from "zustand";
import { createJSONStorage, persist } from "zustand/middleware";
import { API_BASE_URL } from "@/lib/apiBase";
import { out } from "./format";
import { lab, owns } from "./lab";

/** Universe and symbol lookups read the shared market data, one address for every lab. */
const DATA_BASE = `${API_BASE_URL}/labs/data`;
import type { FeatureResult, FeatureSpec, Job, Row, RunLogEntry, RunRecord } from "./types";


export class ApiError extends Error {
  constructor(message: string, readonly status = 0) { super(message); }
}

async function request<T>(path: string, init?: RequestInit, base = lab().base): Promise<T> {
  const res = await fetch(`${base}${path}`, init);
  const body = await res.json().catch(() => ({}));
  if (!res.ok) {
    const detail = (body as { detail?: unknown }).detail;
    if (res.status === 429) throw new ApiError("Too many requests right now; retrying shortly.", 429);
    throw new ApiError(typeof detail === "string" ? detail : `Request failed (${res.status})`, res.status);
  }
  return body as T;
}

/** Rate limits (429) and network blips are retried with backoff; real 4xx answers are not. */
const retryTransient = (count: number, err: unknown) => count < 4 && (!(err instanceof ApiError) || err.status === 429 || err.status >= 500);
const backoff = (attempt: number) => Math.min(8000, 500 * 2 ** attempt);

export function useManifest() {
  return useQuery({
    queryKey: [lab().id, "manifest"],
    queryFn: () => request<unknown>("/features").then((d) => lab().manifest(d)),
    staleTime: Infinity,
    retry: retryTransient,
    retryDelay: backoff,
  });
}

export type UniverseSymbol = { ticker: string; sector: string | null; rank: number };

/** Every US common equity with its sector, in data-coverage order. Fetched once per session. */
export function useUniverse(enabled = true) {
  return useQuery({
    queryKey: ["research", "universe"],
    queryFn: () => request<{ symbols: UniverseSymbol[] }>("/universe", undefined, DATA_BASE).then((d) => d.symbols),
    staleTime: Infinity,
    enabled,
  });
}

export type UploadInfo = { upload_id: string; rows: number; columns: string[]; date_range?: [string, string]; warnings?: string[]; nan_share?: Record<string, number> };

export function uploadFile(kind: string, file: File) {
  const form = new FormData();
  form.append("file", file);
  return request<UploadInfo>(`/uploads?kind=${kind}`, { method: "POST", body: form });
}

const TERMINAL = new Set(["completed", "failed", "cancelled"]);

/** Headline numbers of a finished run, by summary-card label. */
export const metricsOf = (result: FeatureResult): Record<string, number> =>
  Object.fromEntries(((result.summary_cards?.length ? result.summary_cards : (result.meta as { figures?: FeatureResult["summary_cards"] }).figures ?? []) ?? []).filter((c) => typeof c.value === "number" && Number.isFinite(c.value)).map((c) => [c.label, c.value as number]));

/** Polls every unfinished run except the one on screen, so sweeps and background jobs complete in the dock. */
export function useBackgroundRuns(features: FeatureSpec[] | undefined, activeJob: string | null, verdict: (f: FeatureSpec, r: FeatureResult) => { headline: string | null; tone: RunRecord["tone"] | null }) {
  const pending = useRuns((s) => s.runs.filter((r) => (r.status === "queued" || r.status === "running") && r.jobId !== activeJob && owns(r.featureId)).map((r) => r.jobId).join(","));
  const ids = pending ? pending.split(",") : [];
  const queries = useQueries({
    queries: ids.map((id) => ({ queryKey: [lab().id, "job", id], queryFn: () => request<Job>(`/jobs/${id}`), refetchInterval: (q: { state: { dataUpdateCount: number } }) => pollEvery(q.state.dataUpdateCount, 2000), refetchIntervalInBackground: true, retry: 1 })),
  });
  const key = queries.map((q) => q.data?.status ?? "").join(",");
  useEffect(() => {
    const { runs, update, log } = useRuns.getState();
    queries.forEach((q, i) => {
      const data = q.data, rec = runs.find((r) => r.jobId === ids[i]);
      if (!data || !rec || data.status === rec.status) return;
      if (data.status === "completed" && data.result) {
        const f = features?.find((x) => x.id === rec.featureId);
        const v = f ? verdict(f, data.result) : { headline: null, tone: null };
        update(rec.jobId, { status: "completed", headline: v.headline ?? undefined, name: nameOf(data.result), tone: v.tone ?? undefined, metrics: metricsOf(data.result) });
        log(rec.jobId, "Completed in the background", "up");
      } else {
        update(rec.jobId, { status: data.status });
        if (data.status === "failed") log(rec.jobId, `Failed: ${data.error ?? "unknown error"}`, "down");
      }
    });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key]);
}

/** What a run was about: the strategy, or the portfolio. */
export const nameOf = (r: FeatureResult) => { const m = r.meta as { strategy?: { name?: string }; portfolio?: { name?: string } }; return m.strategy?.name ?? m.portfolio?.name; };

/** Poll fast while a job is young, then back off (1 s for the first 10 polls, up to 5 s), so long runs stay well under the API rate limit. */
const pollEvery = (polls: number, base = 1000) => Math.min(5000, base * (polls < 10 ? 1 : 1 + (polls - 10) / 5));

export function useJob(jobId: string | null) {
  return useQuery({
    queryKey: [lab().id, "job", jobId],
    queryFn: () => request<Job>(`/jobs/${jobId}`),
    enabled: Boolean(jobId),
    staleTime: (q) => (TERMINAL.has(q.state.data?.status ?? "") ? Infinity : 0),
    refetchInterval: (q) => (TERMINAL.has(q.state.data?.status ?? "") ? false : pollEvery(q.state.dataUpdateCount)),
    // Keep polling in a background tab so a long study finishes while the reader is elsewhere.
    refetchIntervalInBackground: true,
    retry: (count, err) => !(err instanceof ApiError) && count < 2,
  });
}

/** A reader's script on a run's tables. It runs again only when the code or the run changes. */
export function useScript(jobId: string | undefined, code: string | undefined) {
  const run = lab().script;
  return useQuery({ queryKey: [lab().id, "script", jobId, code], enabled: Boolean(run && jobId && jobId !== "draft" && code?.trim()), staleTime: Infinity, retry: false, queryFn: () => run!(jobId!, code!) });
}

/** One output of other finished runs, each named, to draw beside this one. */
export function useRunRows(runs: { id: string; name: string; key?: string }[] | undefined, key: string): { rows: { name: string; rows: Row[] }[]; loading: boolean; missing: string[] } {
  const list = runs ?? NO_RUNS, queries = useQueries({ queries: list.map((r) => ({ queryKey: [lab().id, "job", r.id], queryFn: () => request<Job>(`/jobs/${r.id}`), staleTime: Infinity, retry: false })) });
  const stamp = queries.map((q) => q.dataUpdatedAt).join(","), ids = list.map((r) => `${r.id}:${r.key ?? ""}:${r.name}`).join(",");
  // eslint-disable-next-line react-hooks/exhaustive-deps
  const rows = useMemo(() => list.flatMap((r, i) => { const res = queries[i].data?.result, got = res ? out(res, r.key ?? key) : []; return got.length ? [{ name: r.name, rows: got }] : []; }), [stamp, ids, key]);
  return { rows, loading: queries.some((q) => q.isLoading), missing: list.filter((r, i) => !queries[i].isLoading && !rows.some((x) => x.name === r.name)).map((r) => r.name) };
}
const NO_RUNS: { id: string; name: string; key?: string }[] = [];

export function useSubmitJob(featureId: string) {
  return useMutation({
    mutationFn: (payload: Record<string, unknown>) => {
      const { path, body } = lab().submit(featureId, payload);
      return request<{ job_id: string; status: Job["status"] }>(path, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
    },
  });
}

export function cancelJob(jobId: string) {
  return request<{ status: string }>(`/jobs/${jobId}/cancel`, { method: "POST" });
}

type RunStore = {
  runs: RunRecord[];
  add: (run: RunRecord) => void;
  update: (jobId: string, patch: Partial<RunRecord>) => void;
  remove: (jobId: string) => void;
  log: (jobId: string, text: string, tone?: RunLogEntry["tone"]) => void;
};

/** Local run history: the dock lists it and the feature nav shows each feature's latest verdict. */
export const useRuns = create<RunStore>()(
  persist(
    (set) => ({
      runs: [],
      add: (run) => set((s) => ({ runs: [run, ...s.runs.filter((r) => r.jobId !== run.jobId)].slice(0, 60) })),
      update: (jobId, patch) => set((s) => ({ runs: s.runs.map((r) => (r.jobId === jobId ? { ...r, ...patch } : r)) })),
      remove: (jobId) => set((s) => ({ runs: s.runs.filter((r) => r.jobId !== jobId) })),
      log: (jobId, text, tone) => set((s) => ({ runs: s.runs.map((r) => (r.jobId === jobId ? { ...r, log: [...(r.log ?? []), { t: Date.now(), text, tone }].slice(-40) } : r)) })),
    }),
    { name: "research-runs", storage: createJSONStorage(() => localStorage), version: 1 },
  ),
);

export function latestRun(runs: RunRecord[], featureId: string) {
  return runs.find((r) => r.featureId === featureId && r.status === "completed");
}

export const get = <T,>(path: string) => request<T>(path);
export const post = <T,>(path: string, body: unknown) => request<T>(path, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });

export type Universe = { id: string; label: string; region: string; asset_type: string; count: number };
export const useUniverses = () => useQuery({ queryKey: ["research", "universes"], queryFn: () => request<unknown>("/universes", undefined, DATA_BASE).then((d) => (Array.isArray(d) ? d : Object.values((d ?? {}) as Record<string, unknown>).find(Array.isArray) ?? []) as Universe[]), staleTime: 300_000, retry: false });

/** A run's settings in one form, for "settings changed" checks. */
export const studyPart = (p: Record<string, unknown> | undefined) => {
  if (!p) return p;
  // "12" and 12 are the same setting: compare numbers as numbers, keys in a fixed order.
  const norm = (v: unknown): unknown => (typeof v === "string" && v.trim() !== "" && Number.isFinite(Number(v)) ? Number(v) : Array.isArray(v) ? v.map(norm) : v);
  return Object.fromEntries(Object.keys(p).sort().map((k) => [k, norm(p[k])]));
};
