"use client";

import { keepPreviousData, useQuery, useQueryClient } from "@tanstack/react-query";
import { useDeferredValue, useEffect, useState, type ReactNode } from "react";
import toast from "react-hot-toast";
import { Save, X } from "@/kit/icons";
import type { ViewProps } from "@/modules/research/outputs/types";
import { studio } from "../../api";
import { payloadOf, vmeta, type Work } from "./shared";

/** What the reader last set on a panel, kept in this browser. */
export function useKept<T extends object>(key: string, start: T): [T, (change: Partial<T>) => void, (() => void) | null] {
  const at = `studio:try:${key}`, [mine, setMine] = useState<Partial<T>>(() => { try { return JSON.parse(localStorage.getItem(at) ?? "{}") as Partial<T>; } catch { return {}; } });
  const write = (v: Partial<T>) => { setMine(v); try { localStorage.setItem(at, JSON.stringify(v)); } catch { /* storage blocked */ } };
  const now = { ...start, ...mine };
  return [now, (c) => write({ ...mine, ...c }), JSON.stringify(now) === JSON.stringify(start) ? null : () => write({})];
}

/** Asks one question about the run. It waits for a slider to rest, and the last answer stays up until the next one is in. */
export function useAsk<T>(kind: string, result: ViewProps["result"], options: object, on = true) {
  const [asked, setAsked] = useState(options), text = JSON.stringify(options), id = vmeta(result).run?.id;
  useEffect(() => { const t = setTimeout(() => setAsked(JSON.parse(text) as object), 160); return () => clearTimeout(t); }, [text]);
  return useDeferredValue(useQuery({ queryKey: ["studio", "ask", kind, id, asked], enabled: on && !!id && JSON.stringify(asked) === text, staleTime: Infinity, retry: false, placeholderData: keepPreviousData, queryFn: () => studio<T>("POST", `/validation/ask/${kind}`, { payload: payloadOf(result), options: asked }) }));
}

/** A job of this page: started here, followed until it ends, and found again after the page is left. */
export function useWork<T>(key: string) {
  const at = `studio:work:${key}`, [job, setJob] = useState<string | null>(() => { try { return sessionStorage.getItem(at); } catch { return null; } });
  const q = useQuery({ queryKey: ["studio", "work", job], enabled: !!job, queryFn: () => studio<Work<T>>("GET", `/validation/work/${job}`), refetchInterval: (s) => (["queued", "running"].includes(s.state.data?.status ?? "queued") && !s.state.error ? 900 : false) });
  const start = (path: string, body: unknown) => void studio<{ job_id: string }>("POST", path, body).then((r) => { setJob(r.job_id); try { sessionStorage.setItem(at, r.job_id); } catch { /* storage blocked */ } }, (e: Error) => toast.error(e.message));
  const state = q.data?.status, busy = !!job && !q.error && (!state || state === "queued" || state === "running");
  return { start, busy, result: q.data?.result ?? null, note: q.data?.message, progress: q.data?.progress ?? 0, error: q.data?.error ?? (state === "cancelled" ? "Stopped" : null), stop: () => void studio("POST", `/jobs/${job}/cancel`).then(() => q.refetch(), (e: Error) => toast.error(e.message)) };
}

type Kept = { name: string } & Record<string, unknown>;
export type KeptAll = { shocks: Kept[]; markets: (Kept & { symbols: string[] })[]; challenges: (Kept & { rules: Record<string, number | string> })[]; rounds: Kept[]; tests: Kept[]; statistics: string[] };
export function useKeptLists() {
  const client = useQueryClient(), key = ["studio", "kept"], q = useQuery({ queryKey: key, staleTime: 60_000, queryFn: () => studio<KeptAll>("GET", "/validation/kept") });
  const done = (say: string) => () => { toast.success(say); void client.invalidateQueries({ queryKey: key }); }, no = (e: Error) => { toast.error(e.message); };
  return { data: q.data, keep: (kind: keyof KeptAll, item: object, say = "Kept") => studio("PUT", `/validation/kept/${kind}`, item).then(done(say), no), forget: (kind: keyof KeptAll, name: string) => studio("DELETE", `/validation/kept/${kind}/${encodeURIComponent(name)}`).then(done("Removed"), no) };
}

/** One number by slider or by typing. `show` turns the stored value into the one read, for example a share into percent. */
export function Dial({ label, value, min, max, step, times = 1, unit = "", mark, onChange }: { label: string; /** Changed from its start. */ mark?: boolean; value: number; min: number; max: number; step: number; times?: number; unit?: string; onChange: (v: number) => void }) {
  const shown = Number((value * times).toFixed(4)), [typed, setTyped] = useState<string | null>(null);
  const take = (raw: string) => { const v = Number(raw); setTyped(null); if (raw.trim() && Number.isFinite(v)) onChange(Math.min(max, Math.max(min, v)) / times); };
  return (
    <div className="tr-dial"><span data-changed={mark || undefined}>{label}</span>
      <input type="range" className="range" aria-label={label} min={min} max={max} step={step} value={shown} style={{ ["--fill" as string]: `${((shown - min) / (max - min)) * 100}%` }} onChange={(e) => onChange(Number(e.target.value) / times)} />
      <label><input className="input sm num" inputMode="decimal" aria-label={`${label}, typed`} value={typed ?? shown} onChange={(e) => setTyped(e.target.value)} onBlur={(e) => take(e.target.value)} onKeyDown={(e) => { if (e.key === "Enter") take(e.currentTarget.value); }} />{unit}</label></div>
  );
}

/** Dials above, the answer below. */
export function Panel({ dials, busy, error, chart, children }: { dials: ReactNode; busy?: boolean; error?: Error | null; /** The reader's own chart of the answer. */ chart?: ReactNode; children: ReactNode }) {
  return <div className="tr"><div className="tr-dials">{dials}</div><div className="rs tr-out" aria-busy={busy || undefined}>{error ? <p className="bd-find error" role="alert">{error.message}</p> : chart ?? children}</div></div>;
}

/** Ready and kept setups to start from, with a way to keep the one on screen. */
export function Setups({ ready, mine, on, onPick, onKeep, onForget, onReset, keepLabel }: { ready: string[]; mine: string[]; on?: string; onPick: (name: string) => void; onKeep: (name: string) => void; onForget: (name: string) => void; onReset: (() => void) | null; keepLabel: string }) {
  const [name, setName] = useState<string | null>(null);
  return (
    <div className="tr-setups">{[...ready, ...mine].map((n) => <span key={n} className="tr-chip" data-on={n === on || undefined}><button type="button" onClick={() => onPick(n)}>{n}</button>{mine.includes(n) ? <button type="button" aria-label={`Remove ${n}`} title="Remove" onClick={() => onForget(n)}><X size={11} /></button> : null}</span>)}
      {name === null ? <button type="button" className="icon-btn" aria-label={keepLabel} title={keepLabel} onClick={() => setName("")}><Save size={14} /></button>
        : <form className="tr-name" onSubmit={(e) => { e.preventDefault(); if (name.trim()) { onKeep(name.trim()); setName(null); } }}><input className="input sm" autoFocus aria-label="Name" placeholder="Name" value={name} onChange={(e) => setName(e.target.value)} onKeyDown={(e) => { if (e.key === "Escape") setName(null); }} /><button className="btn sm" disabled={!name.trim()}>{keepLabel}</button></form>}
      {onReset ? <button type="button" className="btn sm ghost" onClick={onReset}>Reset</button> : null}</div>
  );
}
