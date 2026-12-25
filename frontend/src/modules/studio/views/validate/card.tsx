"use client";

import { keepPreviousData, useQuery, useQueryClient } from "@tanstack/react-query";
import dynamic from "next/dynamic";
import { useEffect, useMemo, useState } from "react";
import toast from "react-hot-toast";
import { create } from "zustand";
import { createJSONStorage, persist } from "zustand/middleware";
import { SlidersHorizontal } from "@/kit/icons";
import { syncPart } from "@/modules/research/cardSync";
import { DatePick } from "@/kit/DatePick";
import { DatedSums } from "./DatedSums";
import type { Item } from "@/modules/research/layouts";
import type { FeatureResult, FeatureSpec } from "@/modules/research/types";
import { studio } from "../../api";
import { Pop } from "../../chart/Pop";
import { Dial } from "./ask";
import { payloadOf, vmeta, type Row, type Test } from "./shared";

const VerdictTools = dynamic(() => import("./Verdict").then((v) => v.VerdictTools), { ssr: false });

/** One thing a check lets the reader set, as the server declares it. */
export type Opt = { key: string; label: string; default: unknown; lo: number; hi: number; step: number; kind: "number" | "share" | "choice" | "switch" | "text" | "param"; choices: [string, string][]; unit: string; needs: [string, string] | null };
type Values = Record<string, unknown>;
export type Def = { key: string; name: string; question: string; decides: boolean; good: number; warn: number; up: boolean; unit: string };
export type Policy = { bars: Record<string, [number, number]>; decides: Record<string, boolean>; off: string[]; gate: string | null; holdout: number; options: Record<string, Values> };
export type Rate = { kind: string; edge: "none" | "small" | "clear"; markets: number; good: number; grades: Record<string, number> };
type PolicyAnswer = { policy: Policy; settings: Record<string, Opt[]>; measured: Rate[]; questions: Record<string, string>; tests: Def[] };
export const usePolicy = (profile = "quick", on = true) => useQuery({ queryKey: ["studio", "policy", profile], enabled: on, staleTime: 60_000, queryFn: () => studio<PolicyAnswer>("GET", `/validation/policy?profile=${profile}`) });

/** What the reader set on each card, kept between runs, strategies and devices. */
export const useCardSettings = create<{ mine: Record<string, Values>; set: (check: string, v: Values | null) => void }>()(persist((set) => ({
  mine: {}, set: (check, v) => set((s) => ({ mine: v && Object.keys(v).length ? { ...s.mine, [check]: v } : Object.fromEntries(Object.entries(s.mine).filter(([k]) => k !== check)) })),
}), { name: "studio-card-settings", storage: createJSONStorage(() => localStorage) }));

syncPart("settings", { get: () => useCardSettings.getState().mine, set: (mine: never) => useCardSettings.setState({ mine }), subscribe: useCardSettings.subscribe, empty: (v: object) => !Object.keys(v).length });

/** Answers a card worked out on the page, handed over so its rows can be charted, copied, exported and pinned like any other. */
const useWorkedOut = create<{ rows: Record<string, Record<string, Row[]>>; put: (run: string, tables: Record<string, Row[]>) => void }>()((set) => ({ rows: {}, put: (run, tables) => set((s) => ({ rows: { [run]: { ...s.rows[run], ...tables } } })) }));
/** `tables` must keep its identity while the answer is the same. */
export function usePublish(result: FeatureResult, tables: Record<string, Row[]> | null) {
  const run = vmeta(result).run?.id ?? "draft", put = useWorkedOut((s) => s.put);
  useEffect(() => { if (tables) put(run, tables); }, [run, tables, put]);
}

/** Every question a finished backtest can be asked, with what each one takes. */
export const useAsks = (on = true) => useQuery({ queryKey: ["studio", "asks"], enabled: on, staleTime: Infinity, queryFn: () => studio<{ settings: Record<string, Opt[]> }>("GET", "/asks") });
/** The settings of one question from anywhere on the page: a clicked fall sets the dates of the card that explains it. */
export function useAskSettings(ask: string): [Values, (change: Values) => void] {
  const key = `ask:${ask}`, mine = useCardSettings((s) => s.mine[key]) ?? NONE, set = useCardSettings((s) => s.set);
  return [mine, (change) => set(key, { ...useCardSettings.getState().mine[key], ...change })];
}
const NONE: Values = {};
export type Asked = { key: string; ready: boolean; error?: string };

type Answered = { tests: Test[]; tables: Record<string, Row[]>; charts: Record<string, Row[]>; detail: Values; options: Values; took: number };
const same = (a: unknown, b: unknown) => a === b || (typeof a === "number" && typeof b === "number" && Math.abs(a - b) < 1e-9);

/** Every card of Validate and Backtest: its test or question answered with the settings on the card, or the rows it worked out itself. */
export function useStudioCard({ item, feature, result }: { item: Item; feature: FeatureSpec; result: FeatureResult }) {
  const mine_ = feature.id === "st03", check = mine_ ? (item.opts?.check as string | undefined) : undefined, ask = feature.id === "st01" ? (item.opts?.ask as string | undefined) : undefined, key = check ?? (ask ? `ask:${ask}` : undefined), m = vmeta(result), id = m.run?.id ?? "draft";
  const policy = usePolicy(m.profile, Boolean(check)), asks = useAsks(Boolean(ask)), opts = check ? policy.data?.settings[check] : ask ? asks.data?.settings[ask] : undefined, own = useCardSettings((s) => (key ? s.mine[key] : undefined)) ?? NONE, set = useCardSettings((s) => s.set), worked = useWorkedOut((s) => ((mine_ || feature.id === "st01") && !key ? s.rows[id] : undefined));
  const start = useMemo(() => Object.fromEntries((opts ?? []).map((o) => [o.key, o.default])), [opts]), ran = check ? (m.options?.[check] as Values | undefined) : undefined, used = useMemo(() => ({ ...start, ...ran }), [start, ran]);
  const now = useMemo(() => ({ ...used, ...own }), [used, own]), other = Boolean(opts) && (Boolean(ask) || opts!.some((o) => !same(now[o.key], used[o.key]))), wanted = JSON.stringify(now), [asked, setAsked] = useState(wanted);
  useEffect(() => { const t = setTimeout(() => setAsked(wanted), 220); return () => clearTimeout(t); }, [wanted]);
  const q = useQuery({ queryKey: ["studio", "check", id, key, asked], enabled: Boolean(key && other && m.run?.id && asked === wanted), staleTime: Infinity, retry: false, placeholderData: keepPreviousData,
    queryFn: () => (ask ? studio<Answered>("POST", `/jobs/${id}/ask/${ask}`, { options: JSON.parse(asked) as Values }) : studio<Answered>("POST", `/validation/check/${check}`, { payload: { ...payloadOf(result), profile: m.profile }, options: JSON.parse(asked) as Values })) });
  const got = other ? q.data : undefined, error = other ? (q.error as Error | null)?.message : undefined;
  const shown = useMemo<FeatureResult>(() => {
    if (ask) {
      const asked_: Asked = { key: ask, ready: Boolean(got) && !error, error };
      return { ...result, tables: { ...result.tables, ...got?.tables }, charts: { ...result.charts, ...got?.charts }, meta: { ...result.meta, ...got?.detail, asked: asked_ } as FeatureResult["meta"] };
    }
    if (got) {
      const tests = new Map(got.tests.map((t) => [t.test, t])), tiles = m.tiles.map((t) => tests.get(t.test) ?? t);
      return { ...result, tables: { ...result.tables, ...got.tables, tiles }, charts: { ...result.charts, ...got.charts }, meta: { ...result.meta, ...got.detail, tiles } as FeatureResult["meta"] };
    }
    if (worked) { const held = Object.fromEntries(item.keys.filter((k) => worked[k]).map((k) => [k, worked[k]])); if (Object.keys(held).length) return { ...result, tables: { ...result.tables, ...held } }; }
    return result;
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [got, error, worked, result]);
  const busy = other && (q.isFetching || asked !== wanted);
  return {
    result: shown, busy,
    tool: mine_ && item.view === "stVerdict" ? <VerdictTools run={m.run?.id} /> : key && opts?.length ? <CardSettings name={item.title ?? key} check={check} opts={opts} now={now} start={start} used={used} took={got?.took ?? m.took?.[check]} names={(shown.meta as { pair?: { names?: string[] } }).pair?.names ?? []} error={error} onChange={(v) => set(key, v)} kept={check ? policy.data?.policy.options[check] : undefined} /> : undefined,
  };
}

/** The settings of one card. Only what differs from the finished run is kept as the reader's own. */
export function CardSettings({ name, check, opts, now, start, used, took, names, error, kept, onChange }: { name: string; /** The Validate test these belong to; a question of Backtest has none. */ check?: string; opts: Opt[]; now: Values; start: Values; used: Values; took?: number; names: string[]; error?: string; kept?: Values; onChange: (v: Values | null) => void }) {
  const client = useQueryClient(), changed = opts.filter((o) => !same(now[o.key], start[o.key])), differs = opts.some((o) => !same(now[o.key], used[o.key]));
  const put = (part: Values) => { const next = { ...now, ...part }; onChange(Object.fromEntries(opts.filter((o) => !same(next[o.key], used[o.key])).map((o) => [o.key, next[o.key]]))); };
  const everywhere = () => void studio("PUT", `/validation/options/${check}`, now).then(() => { void client.invalidateQueries({ queryKey: ["studio", "policy"] }); toast.success(changed.length ? "Every validation will use these" : "Every validation will use the start values"); }, (e: Error) => toast.error(e.message));
  const runs = opts.find((o) => o.key === "runs"), wait = took && runs ? took * (Number(now.runs) / Math.max(1, Number(used.runs))) : undefined, inUse = opts.every((o) => same(now[o.key], kept?.[o.key] ?? start[o.key]));
  return (
    <Pop panel label={`Settings of ${name}`} icon={<SlidersHorizontal size={14} />} bare end on={changed.length > 0}>
      <div className="vs-set" role="group" aria-label={name}>
        {opts.filter((o) => !o.needs || now[o.needs[0]] === o.needs[1]).map((o) => <Field key={o.key} o={o} v={now[o.key]} names={names} mark={!same(now[o.key], start[o.key])} onChange={(v) => put({ [o.key]: v })} />)}
        {error ? <p className="bd-find error" role="alert">{error}</p> : null}
        <div className="vs-foot">{wait && wait >= 3 ? <span>About {wait < 60 ? `${Math.round(wait)} s` : `${Math.round(wait / 60)} min`}</span> : <span />}
          {changed.length || differs ? <button type="button" className="btn sm ghost" onClick={() => (changed.length ? onChange(Object.fromEntries(opts.filter((o) => !same(start[o.key], used[o.key])).map((o) => [o.key, start[o.key]]))) : onChange(null))}>Reset</button> : null}
          {inUse || !check ? null : <button type="button" className="btn sm" onClick={everywhere}>Use in every validation</button>}</div>
      </div>
    </Pop>
  );
}

function Field({ o, v, names, mark, onChange }: { o: Opt; v: unknown; names: string[]; mark: boolean; onChange: (v: unknown) => void }) {
  const [draft, setDraft] = useState<string | null>(null), label = <span data-changed={mark || undefined}>{o.label}</span>;
  const typed = (done: (s: string) => void, props: object = {}) => <input className="input sm" aria-label={o.label} spellCheck={false} value={draft ?? String(v ?? "")} onChange={(e) => setDraft(e.target.value)} onBlur={() => { if (draft !== null) done(draft); setDraft(null); }} onKeyDown={(e) => { if (e.key === "Enter") { if (draft !== null) done(draft); setDraft(null); } }} {...props} />;
  if (o.kind === "switch") return <label className="tr-pick">{label}<input type="checkbox" className="switch" checked={Boolean(v)} onChange={(e) => onChange(e.target.checked)} /></label>;
  if (o.kind === "choice" || o.kind === "param") { const from = o.kind === "param" ? names.map((n) => [n, n] as [string, string]) : o.choices; return from.length > 1 ? <label className="tr-pick">{label}<select className="input sm" value={String(v || from[o.key === "y" ? 1 : 0]?.[0])} onChange={(e) => onChange(e.target.value)}>{from.map(([k, l]) => <option key={k} value={k}>{l}</option>)}</select></label> : null; }
  if (o.kind === "text" && o.key === "own") return <DatedSums label={o.label} value={String(v ?? "")} onChange={onChange} />;
  if (o.kind === "text" && (o.key === "date" || o.key === "start" || o.key === "end") && !o.choices.length) return <div className="tr-pick">{label}<DatePick sm label={o.label} empty="Any" value={String(v ?? "")} onChange={onChange} /></div>;
  if (o.kind === "text") return <label className={o.choices.length ? "tr-pick tr-wide" : "tr-pick"}>{label}{typed(onChange, o.choices.length ? { list: `opt-${o.key}`, className: "input sm num" } : {})}{o.choices.length ? <datalist id={`opt-${o.key}`}>{o.choices.map(([k, l]) => <option key={k} value={k}>{l}</option>)}</datalist> : null}</label>;
  const times = o.kind === "share" ? 100 : 1, unit = o.kind === "share" ? "%" : o.unit;
  // A slider for a short scale; a long one, like runs, is typed.
  if ((o.hi - o.lo) / o.step <= 420) return <Dial label={o.label} mark={mark} value={Number(v)} min={o.lo * times} max={o.hi * times} step={o.step * times} times={times} unit={unit} onChange={(n) => onChange(Number(n.toFixed(6)))} />;
  return <label className="tr-pick">{label}{typed((s) => { const n = Number(s.replace(/[, ]/g, "")); if (s.trim() && Number.isFinite(n)) onChange(Math.min(o.hi, Math.max(o.lo, Math.round(n)))); }, { inputMode: "numeric", className: "input sm num" })}</label>;
}
