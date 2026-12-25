"use client";

import { useQuery, useQueryClient } from "@tanstack/react-query";
import { scaleLinear } from "d3";
import { useRouter } from "next/navigation";
import { useEffect, useMemo, useRef, useState } from "react";
import toast from "react-hot-toast";
import { AxisLabel, AxisX, GridY, nearest, Readout, ReadoutRow, ReadoutTitle, Svg, useWidth } from "@/charts/core";
import { GitCompareArrows, History, Upload, X } from "@/kit/icons";
import { isNum } from "@/modules/research/format";
import type { FeatureRun } from "@/modules/research/ResearchApp";
import { usePresets } from "@/modules/research/store";
import type { FeatureResult } from "@/modules/research/types";
import { Segmented } from "@/workspace/ui";
import { studio } from "../../api";
import { Pop } from "../../chart/Pop";
import { STUDIO_BASE } from "../../base";
import { gridOf, sharedAxes } from "./calc";
import { SmallMap } from "./Map";
import { cellsOf, chosenOf, fmt, indexOf, labelOf, loadSweep, metaOf, paramText, signOf, statsOf, valueText } from "./shared";
import "../run/run.css";
import "./sweep.css";

export type SweepRow = { job_id: string; version: number | null; at: number; method: string | null; goal: string | null; ranges: Record<string, [number, number, number | null]>; tried: number; setting: Record<string, number> | null; score: number | null; sharpe: number | null; unseen_sharpe: number | null; source: { program: string; file: string } | null; changed: string[] };
type Try = { tries: number; at: number; kind: string; effective: number; best: number | null; luck: number | null };
export const useSweepList = (id: string | null) => useQuery({ queryKey: ["studio", "sweeps", id], enabled: !!id, staleTime: 15_000, queryFn: async () => (await studio<{ sweeps: SweepRow[] }>("GET", `/strategies/${id}/sweeps`)).sweeps });
const f2 = (v: number | null | undefined) => (isNum(v) ? v.toFixed(2) : "–"), day = (t: number) => new Date(t * 1000).toLocaleString(undefined, { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });
const rangeText = (r: SweepRow["ranges"]) => Object.entries(r).map(([n, [a, b]]) => `${n} ${valueText(n, a)} to ${valueText(n, b)}`).join(", ");
const WAS: Record<string, string> = { rules: "rules", prices: "prices", costs: "costs" };
export const changedText = (c: string[]) => `${c.map((x) => WAS[x] ?? x).join(" and ").replace(/^./, (x) => x.toUpperCase())} changed since`;

/** Everything about a strategy's sweeps that is not the one on the page: open another, set two side by side, what all the tries cost in luck, and results from other programs. */
export function SweepsDialog({ strategyId, open, onClose }: { strategyId: string; open: string | null; onClose: () => void }) {
  const ref = useRef<HTMLDialogElement>(null), router = useRouter(), client = useQueryClient(), list = useSweepList(strategyId), file = useRef<HTMLInputElement>(null), [less, setLess] = useState(false);
  const [view, setView] = useState<"list" | "luck">("list"), [two, setTwo] = useState<string[]>([]), [comparing, setComparing] = useState(false), rows = list.data ?? [];
  useEffect(() => { ref.current?.showModal(); }, []);
  const go = (id: string) => { ref.current?.close(); router.push(`/studio/optimise?run=${id}`); };
  const bring = async (f: File) => {
    const res = await fetch(`${STUDIO_BASE}/sweeps/import?${new URLSearchParams({ name: f.name, strategy_id: strategyId, less_is_better: String(less) })}`, { method: "POST", body: f }), got = (await res.json().catch(() => ({}))) as { job_id?: string; headline?: string; detail?: string };
    if (!res.ok || !got.job_id) { toast.error(typeof got.detail === "string" ? got.detail : `The file could not be read (${res.status})`); return; }
    void client.invalidateQueries({ queryKey: ["studio", "sweeps", strategyId] }); toast.success(got.headline ?? "Results read"); go(got.job_id);
  };
  const ask = (lower: boolean) => { setLess(lower); setTimeout(() => file.current?.click()); };
  return (
    <dialog ref={ref} className="sh-compare sw-hist" aria-label="Sweeps" onClose={onClose} onClick={(e) => { if (e.target === e.currentTarget) e.currentTarget.close(); }}>
      <div className="sh-compare-head"><b>Sweeps</b>
        {comparing ? <button type="button" className="btn sm ghost" onClick={() => setComparing(false)}>Back to the list</button> : <Segmented label="Show" value={view} onChange={(v) => setView(v as "list" | "luck")} options={[{ value: "list", label: "List" }, { value: "luck", label: "Luck" }]} />}
        {comparing || view === "luck" ? null : two.length === 2 ? <button type="button" className="btn sm" onClick={() => setComparing(true)}><GitCompareArrows size={12} />Compare</button>
          : <Pop label="Bring in results" icon={<Upload size={13} />} text="Bring in" end><div className="hd">TradingView, MetaTrader 5, NinjaTrader, Optuna</div><button type="button" role="menuitem" onClick={() => ask(false)}>More is better</button><button type="button" role="menuitem" onClick={() => ask(true)}>Less is better</button></Pop>}
        <button type="button" className="btn sm ghost icon" aria-label="Close" onClick={() => ref.current?.close()}><X size={13} /></button>
        <input ref={file} type="file" hidden accept=".csv,.xml,.txt,.tsv" onChange={(e) => { const f = e.target.files?.[0]; e.target.value = ""; if (f) void bring(f).catch((x: Error) => toast.error(x.message)); }} />
      </div>
      <div className="sh-compare-body">
        {comparing ? <Compared a={rows.find((r) => r.job_id === two[0])!} b={rows.find((r) => r.job_id === two[1])!} /> : view === "luck" ? <Luck strategyId={strategyId} />
          : list.isLoading ? <p className="dv-empty">Loading</p> : list.error ? <p className="bd-find error" role="alert">{(list.error as Error).message}</p> : !rows.length ? <p className="dv-empty">No sweep of this strategy yet</p> : <div className="rs-scroll"><table className="sw-side sw-runs">
            <thead><tr><th scope="col" aria-label="Compare" /><th scope="col">When</th><th scope="col">Goal</th><th scope="col">Search</th><th scope="col">Setting</th><th scope="col">Tried</th><th scope="col">Score</th><th scope="col">Unseen</th></tr></thead>
            <tbody>{rows.map((r) => <tr key={r.job_id} data-now={r.job_id === open || undefined} onClick={(e) => { if (!(e.target as Element).closest("input, button")) go(r.job_id); }}>
              <td><input type="checkbox" aria-label={`Compare the sweep of ${day(r.at)}`} checked={two.includes(r.job_id)} onChange={() => setTwo((t) => (t.includes(r.job_id) ? t.filter((x) => x !== r.job_id) : [...t.slice(-1), r.job_id]))} /></td>
              <th scope="row"><button type="button" onClick={() => go(r.job_id)}>{day(r.at)}</button>{r.changed.length ? <i className="sw-old" title={changedText(r.changed)} aria-label={changedText(r.changed)} /> : null}</th>
              <td>{r.goal}</td><td className="sw-search">{r.source ? r.source.program : r.method}<small className="num" title={rangeText(r.ranges)}>{rangeText(r.ranges)}</small></td><td className="num">{r.setting ? paramText(r.setting) : "–"}</td><td className="num">{r.tried.toLocaleString()}</td><td className="num">{f2(r.score)}</td><td className="num">{f2(r.unseen_sharpe)}</td></tr>)}</tbody></table>
            {rows.some((r) => r.changed.length) ? <p className="sw-foot"><span><i className="sw-old" />Out of date</span></p> : null}</div>}
      </div>
    </dialog>
  );
}

const READY: [string, Record<string, unknown>][] = [
  ["Quick look", { method: "auto", max_cells: 60, unseen: 0.3, tests: [], grade: 0, starts: 1, stress: 1, enough: false, patience: 0 }],
  ["Full search", { method: "auto", max_cells: 2000, unseen: 0.3, tests: [], grade: 0, starts: 3, stress: 1, enough: false, patience: 0 }],
  ["Robust search", { method: "auto", max_cells: 600, unseen: 0.3, tests: ["noise", "histories", "double"], copies: 20, grade: 3, starts: 3, stress: 1.5, rule: "plateau", enough: false, patience: 0 }],
];
/** What a setup remembers: how to search, never which strategy or which prices. */
const KEPT = new Set(["objective", "custom", "mix", "limits", "method", "max_cells", "unseen", "tests", "copies", "low", "grade", "rule", "prefer", "close", "stress", "half_life", "same_dates", "gap", "detrend", "starts", "population", "mutation", "warmup", "explore", "enough", "patience", "budget_s", "radius"]);
const NO_SETUPS: { name: string; values: Record<string, unknown> }[] = [];
/** One menu for a strategy's sweeps: a ready setup for the next one, the reader's own setups, and every sweep before. */
export function SweepsMenu({ run }: { run: FeatureRun }) {
  const id = typeof run.form.strategy_id === "string" ? run.form.strategy_id : null, sweep = run.result ? metaOf(run.result) : null, sid = sweep?.strategy?.id ?? id, saved = usePresets((s) => s.presets.st02) ?? NO_SETUPS, [open, setOpen] = useState(false);
  const use = (name: string, values: Record<string, unknown>) => { run.setForm((cur) => ({ ...cur, ...Object.fromEntries(Object.entries(values).filter(([k]) => KEPT.has(k))) }) as typeof cur); toast.success(`${name} is set up`); };
  const keep = () => { const name = window.prompt("Name of this setup")?.trim(); if (name) usePresets.getState().save("st02", name, Object.fromEntries(Object.entries(run.form).filter(([k]) => KEPT.has(k))) as typeof run.form); };
  return <><Pop label="Sweeps" icon={<History size={13} />} text="Sweeps">
    {sid ? <><button type="button" role="menuitem" onClick={() => setOpen(true)}>All sweeps</button><hr /></> : null}
    <div className="hd">Set up the next one</div>{READY.map(([n, v]) => <button key={n} type="button" role="menuitem" onClick={() => use(n, v)}>{n}</button>)}
    {saved.map((p) => <button key={p.name} type="button" role="menuitem" onClick={() => use(p.name, p.values)}>{p.name}</button>)}<button type="button" role="menuitem" onClick={keep}>Save this setup</button></Pop>
    {open && sid ? <SweepsDialog strategyId={sid} open={sweep?.run?.id ?? null} onClose={() => setOpen(false)} /> : null}</>;
}
type Repeated = { match: boolean; repeated: number; differ: number; cells: number; seconds: number; prices_changed: boolean };
/** Runs every setting of the sweep again and says whether each figure came out the same. */
export function RepeatSweep({ job }: { job: string }) {
  const [state, setState] = useState<Repeated | "running" | null>(null), done = state && state !== "running" ? state : null;
  return <div className="st-limit"><b>Repeat</b>{done ? <span className="num" role="status" data-tone={done.match ? "up" : "down"}>{done.match ? `${done.repeated.toLocaleString()} settings run again, every figure the same` : `${done.differ.toLocaleString()} of ${done.repeated.toLocaleString()} settings differ${done.prices_changed ? "; the prices have changed since" : ""}`}</span>
    : <button type="button" className="btn sm" disabled={state === "running"} onClick={() => { setState("running"); void studio<Repeated>("POST", `/sweeps/${job}/repeat`).then(setState, (e: Error) => { setState(null); toast.error(e.message); }); }}>{state === "running" ? "Running every setting" : "Run it again"}</button>}</div>;
}
/** What is no longer as it was when this sweep ran; nothing while it still holds. */
export function OutOfDate({ strategyId, job }: { strategyId: string; job: string }) {
  const row = useSweepList(strategyId).data?.find((r) => r.job_id === job);
  return row?.changed.length ? <span className="rh-fact"><i className="rh-dot" data-tone="warn" aria-hidden />{changedText(row.changed)}</span> : null;
}

const M = { top: 14, right: 84, bottom: 34, left: 40 }, H = 260;
/** The best Sharpe found against the Sharpe luck alone would have reached by then, over every try on this strategy. */
function Luck({ strategyId }: { strategyId: string }) {
  const q = useQuery({ queryKey: ["studio", "tries", strategyId], queryFn: async () => (await studio<{ tries: Try[] }>("GET", `/strategies/${strategyId}/tries`)).tries });
  const rows = useMemo(() => (q.data ?? []).filter((r) => r.best !== null), [q.data]);
  if (q.isLoading) return <p className="dv-empty">Loading</p>;
  if (q.error) return <p className="bd-find error" role="alert">{(q.error as Error).message}</p>;
  return rows.length < 2 ? <p className="dv-empty">Needs tries on at least two occasions</p> : <LuckChart rows={rows} />;
}
function LuckChart({ rows }: { rows: Try[] }) {
  const [ref, width] = useWidth<HTMLDivElement>(), [at, setAt] = useState<number | null>(null);
  const last = rows[rows.length - 1], x1 = Math.max(120, width - M.right), values = rows.flatMap((r) => [r.best!, r.luck ?? 0]), xs = scaleLinear().domain([0, last.tries]).range([M.left, x1]), ys = scaleLinear().domain([Math.min(0, ...values), Math.max(...values)]).range([H - M.bottom, M.top]).nice();
  const path = (k: "best" | "luck") => { const p = rows.filter((r) => r[k] !== null); return p.map((r, i) => `${i ? `H${xs(r.tries)}V` : `M${xs(r.tries)},`}${ys(r[k]!)}`).join(""); };
  const over = last.best! - (last.luck ?? 0), r = at === null ? null : rows[at], ends = [ys(last.best!), ys(last.luck ?? 0)], gap = Math.abs(ends[0] - ends[1]) < 15 ? (15 - Math.abs(ends[0] - ends[1])) / 2 : 0;
  return <section><h3>{over > 0 ? `The best found is ${over.toFixed(2)} above what luck alone would reach` : "Nothing found is better than luck alone would reach"}</h3>
    <div ref={ref} style={{ position: "relative", minHeight: H }}>{width ? <Svg width={width} height={H} label="Best Sharpe found and the Sharpe luck alone reaches, by number of tries" tabIndex={0} onPointerMove={(e) => setAt(nearest(rows.map((v) => v.tries), xs.invert(e.clientX - e.currentTarget.getBoundingClientRect().left)))} onPointerLeave={() => setAt(null)} onBlur={() => setAt(null)}
      onKeyDown={(e) => { const s = { ArrowRight: 1, ArrowLeft: -1 }[e.key]; if (s) { e.preventDefault(); setAt((k) => Math.max(0, Math.min(rows.length - 1, (k ?? (s > 0 ? -1 : rows.length)) + s))); } }}>
      <GridY scale={ys} x1={M.left} x2={x1} ticks={4} />{ys.ticks(4).map((t) => <text key={t} x={M.left - 6} y={ys(t)} dy=".32em" textAnchor="end" className="sw-tick">{t.toFixed(1)}</text>)}
      <AxisX scale={xs} y={H - M.bottom} ticks={5} format={(v) => v.toLocaleString()} /><AxisLabel x={x1} y={H - 2} anchor="end">Tries</AxisLabel>
      <path d={path("luck")} fill="none" stroke="var(--text-3)" strokeWidth={1.75} strokeDasharray="5 4" /><path d={path("best")} fill="none" stroke="var(--accent)" strokeWidth={2} />
      <text x={x1 + 8} y={ends[0] + (ends[0] <= ends[1] ? -gap : gap)} dy=".32em" className="sw-end" fill="var(--accent)">Best {last.best!.toFixed(2)}</text>{last.luck !== null ? <text x={x1 + 8} y={ends[1] + (ends[0] <= ends[1] ? gap : -gap)} dy=".32em" className="sw-end" fill="var(--text-3)">Luck {last.luck.toFixed(2)}</text> : null}
      {r ? <line x1={xs(r.tries)} x2={xs(r.tries)} y1={M.top} y2={H - M.bottom} stroke="var(--line-3)" /> : null}
    </Svg> : null}
    {r ? <Readout x={xs(r.tries)} y={20} width={width} w={200}><ReadoutTitle>{day(r.at)}</ReadoutTitle><ReadoutRow label="Tries" value={r.tries.toLocaleString()} /><ReadoutRow label="Really different" value={Math.round(r.effective).toLocaleString()} /><ReadoutRow label="Best Sharpe" value={f2(r.best)} swatch="var(--accent)" /><ReadoutRow label="Luck alone" value={f2(r.luck)} swatch="var(--text-3)" /></Readout> : null}</div></section>;
}

const COLUMNS = ["score", "sharpe", "unseen_sharpe", "cagr", "max_drawdown", "profit_factor", "trades"];
/** Two sweeps on one colour scale, the change between them, and each one's chosen setting. */
function Compared({ a, b }: { a: SweepRow; b: SweepRow }) {
  const both = useQuery({ queryKey: ["studio", "sweeps", "pair", a.job_id, b.job_id], staleTime: Infinity, queryFn: () => Promise.all([loadSweep(a.job_id), loadSweep(b.job_id)]) });
  if (both.error) return <p className="bd-find error" role="alert">{(both.error as Error).message}</p>;
  return both.data ? <Pair a={both.data[0]} b={both.data[1]} names={[day(a.at), day(b.at)]} /> : <p className="dv-empty">Loading both sweeps</p>;
}
const span = (v: (number | null)[][]): [number, number] => v.flat().filter(isNum).reduce(([lo, hi], x) => [Math.min(lo, x), Math.max(hi, x)] as [number, number], [Infinity, -Infinity] as [number, number]);
/** The statistics both sweeps have; the score only when it means the same in both. */
const shared = (a: FeatureResult, b: FeatureResult) => statsOf(a).filter((k) => statsOf(b).includes(k) && (k !== "score" || metaOf(a).objective === metaOf(b).objective));
function Pair({ a, b, names }: { a: FeatureResult; b: FeatureResult; names: [string, string] }) {
  const sameGoal = metaOf(a).objective === metaOf(b).objective, stats = shared(a, b), [picked, setPicked] = useState(""), stat = stats.includes(picked) ? picked : stats[0];
  const maps = useMemo(() => {
    const axes = sharedAxes(cellsOf(a), cellsOf(b), metaOf(a).ranges, metaOf(b).ranges);
    const all = shared(a, b), stat = all.includes(picked) ? picked : all[0];
    if (!axes || !stat) return null;
    const value = (r: FeatureResult) => gridOf(cellsOf(r), axes.ranges, axes.x, axes.y, stat, "best", {}, signOf(stat, r)).top.map((row) => row.map((c) => (c ? (c[stat] as number) : null))), va = value(a), vb = value(b);
    return { axes, va, vb, change: vb.map((row, i) => row.map((v, j) => (v === null || va[i][j] === null ? null : v - va[i][j]!))) };
  }, [a, b, picked]);
  const show = stat ? fmt(stat, a) : f2, use = [a, b].map((r) => indexOf(r).cells.get(chosenOf(r) ?? -1)), columns = COLUMNS.filter((k) => use.some((c) => isNum(c?.[k])) && (k !== "score" || (sameGoal && !use.every((c) => c?.score === c?.sharpe))));
  return <>
    {maps ? <section><div className="rs-bar"><select className="input" aria-label="Statistic" value={stat} onChange={(e) => setPicked(e.target.value)}>{stats.map((k) => <option key={k} value={k}>{labelOf(k, a)}</option>)}</select></div>
      <div className="sw-trio">{([[names[0], maps.va, false], [names[1], maps.vb, false], ["Change", maps.change, true]] as const).map(([title, v, centred]) => <SmallMap key={title} title={title} x={maps.axes.x} y={maps.axes.y} ranges={maps.axes.ranges} v={v} span={centred ? span(maps.change) : span([...maps.va, ...maps.vb])} centred={centred} sign={signOf(stat, a)} show={show} scale />)}</div></section>
      : <p className="dv-empty">The two sweeps moved different parameters, so there is no shared map</p>}
    <div className="rs-scroll"><table className="sw-side"><thead><tr><th scope="col">Chosen setting</th>{columns.map((k) => <th key={k} scope="col">{labelOf(k, a)}</th>)}</tr></thead>
      <tbody>{use.map((c, i) => <tr key={names[i]}><th scope="row" className="num">{c ? paramText(Object.fromEntries(metaOf([a, b][i]).parameters.map((n) => [n, c[n] as number]))) : "–"}<small>{names[i]}</small></th>{columns.map((k) => <td key={k} className="num">{isNum(c?.[k]) ? fmt(k, a)(c[k] as number) : "–"}</td>)}</tr>)}</tbody></table></div>
  </>;
}
