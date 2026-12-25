"use client";

import { useState } from "react";
import { SERIES } from "@/charts/core";
import { TimeSeries } from "@/charts/TimeSeries";
import { XYPlot } from "@/charts/XYPlot";
import { Plus, X } from "@/kit/icons";
import { isNum } from "@/modules/research/format";
import type { ViewProps } from "@/modules/research/outputs/types";
import { useDo } from "../api";
import { metaOf, useOptions } from "../card";
import { TickerField } from "../edit/TickerField";
import { Box } from "./Moves";
import { Card, day, dollars, f2, found, Grid, Leads, odds, Pairs, pct, pts, rowsOf, Say, signed, tone } from "./parts";

const KINDS: Record<string, string> = { holding: "limits on holdings", group: "limits on groups", risk: "limits on the risk", trading: "limits on trading", few: "how many and how small" };
export function WhyView({ rows, result, spec }: ViewProps) {
  const d = found<{ moved: Record<string, number>; stats: Record<string, { volatility: number; sharpe: number | null }> }>(result, "why"), on = Object.entries(d?.moved ?? {}).filter(([, v]) => v > 5e-4).sort((a, b) => b[1] - a[1]), first = d?.stats.wanted, last = d && Object.values(d.stats).at(-1), move = (v: unknown) => (isNum(v) && Math.abs(v) > 5e-4 ? pts(v) : "");
  return <Card result={result} card="why">{() => d ? <>
    <Leads items={[on.length ? [pct(on[0][1], 0), `Moved by ${KINDS[on[0][0]]}`] : ["None", "Limits that moved a weight"], first && last && on.length ? [`${pct(first.volatility, 1)} to ${pct(last.volatility, 1)}`, "Volatility, without limits and with"] : null, first && last && on.length && isNum(first.sharpe) && isNum(last.sharpe) ? [`${f2(first.sharpe)} to ${f2(last.sharpe)}`, "Expected Sharpe ratio"] : null]} />
    <Grid rows={rows} fields={spec?.fields} cols={["name", { key: "wanted", write: (v) => pct(v, 1) }, ...on.map(([k]) => ({ key: k, tone: true, write: move })), { key: "then", write: (v) => pct(v, 1) }]} />
  </> : null}</Card>;
}

type Far = { best: number; net: number; all: number; better: number; cost: number; taxed: boolean; years: number; weights: Record<string, number>; cash: number };
export function HowFar({ rows, result }: ViewProps) {
  const d = found<Far>(result, "how_far"), act = useDo(), id = metaOf(result).portfolio.id, line = (k: string, f = 1) => rows.map((r) => ({ x: Number(r.part), y: Number(r[k]) * f }));
  return <Card result={result} card="how_far">{() => d ? <>
    <div className="pf-top"><Leads items={[[d.best > 0 ? pct(d.best, 0) : "Stay", d.best > 0 ? "Of the way leaves the most" : "No part of the move pays for itself", d.best > 0 ? "up" : undefined], [dollars(d.net), `Left over ${d.years} years`], [dollars(d.all), "Going all the way", tone(d.all)]]} />
      {d.best > 0 ? <button type="button" className="btn sm" onClick={() => void act.targets(id, d.weights, d.cash)}>Use this part as targets</button> : null}</div>
    <XYPlot points={[]} height={250} xLabel="Of the way" yLabel="Money" formatX={(v) => pct(v, 0)} formatY={dollars} lines={[{ label: `Worth over ${d.years} years`, color: SERIES[0], points: line("better", d.years) }, { label: d.taxed ? "Costs and tax" : "Costs", color: "var(--text-3)", points: line("cost") }, { label: "Left", color: SERIES[2], width: 2.5, points: line("net") }]} />
  </> : null}</Card>;
}

type World = { name: string; returns: Record<string, number>; market?: number | null; swings: number; together: number };
type Worlds = { sets: World[]; names: string[]; robust: Record<string, number>; cash: number; worst: number; held: number };
export function WorldsView({ rows, result }: ViewProps) {
  const [, set] = useOptions("worlds", result), d = found<Worlds>(result, "worlds"), act = useDo(), id = metaOf(result).portfolio.id, [open, setOpen] = useState<number | null>(null);
  if (!d) return <Card result={result} card="worlds">{() => null}</Card>;
  const put = (sets: World[]) => set({ sets: JSON.stringify(sets) }), change = (i: number, c: Partial<World>) => put(d.sets.map((w, k) => (k === i ? { ...w, ...c } : w))), mixes = [...new Set(rows.map((r) => String(r.mix)))], at = new Map(rows.map((r) => [`${r.mix}|${r.world}`, r])), w = open === null ? null : d.sets[open];
  return <Card result={result} card="worlds">{() => <>
    <div className="pf-top"><Leads items={[[signed(d.worst, 1), "Its worst set, a year", tone(d.worst)], [signed(d.held, 1), "The worst for what you hold", tone(d.held)]]} /><button type="button" className="btn sm" onClick={() => void act.targets(id, d.robust, d.cash)}>Use the first as targets</button></div>
    <div className="rs-scroll"><table className="ch-rows pf-grid"><thead><tr><th scope="col">Worth a year, if</th>{d.sets.map((s, i) => <th key={i} scope="col"><button type="button" className="pf-setname" aria-expanded={open === i} onClick={() => setOpen(open === i ? null : i)}>{s.name}</button></th>)}<th scope="col">{d.sets.length < 8 ? <button type="button" className="icon-btn" aria-label="Add a set" onClick={() => { put([...d.sets, { name: `Set ${d.sets.length + 1}`, returns: {}, swings: 1, together: 0 }]); setOpen(d.sets.length); }}><Plus size={13} /></button> : null}</th></tr></thead>
      <tbody>{mixes.map((m, i) => <tr key={m} data-on={i === 0 || undefined}><th scope="row">{m}</th>{d.sets.map((s) => { const r = at.get(`${m}|${s.name}`); return <td key={s.name} data-tone={r?.worst ? tone(r.worth) : undefined}>{signed(r?.worth, 1)}</td>; })}<td /></tr>)}</tbody></table></div>
    {w && open !== null ? <div className="pf-view"><div className="pf-foot"><Box text label="Name of the set" value={w.name} width={190} onChange={(name) => change(open, { name: name.trim().slice(0, 40) || w.name })} />
      <span>Market makes</span><Box label="Market return a year" value={isNum(w.market) ? Number((w.market * 100).toFixed(2)) : ""} width={56} unit="%" onChange={(t) => change(open, { market: t.trim() === "" ? null : Number(t) / 100 })} /><span>Swings times</span><Box label="Swings times" value={w.swings} width={52} onChange={(t) => change(open, { swings: Number(t) || 1 })} /><span>Correlations moved to 1 by</span><Box label="Correlations moved" value={Math.round(w.together * 100)} width={48} unit="%" onChange={(t) => change(open, { together: Number(t) / 100 || 0 })} />
      {d.sets.length > 1 ? <button type="button" className="btn sm ghost" onClick={() => { put(d.sets.filter((_, k) => k !== open)); setOpen(null); }}>Remove this set</button> : null}</div>
      <div className="pf-foot"><span>Own returns, a year</span>{Object.entries(w.returns).map(([n, v]) => <span key={n} className="pf-own">{n}<Box label={`Return of ${n}`} value={Number((v * 100).toFixed(2))} width={52} unit="%" onChange={(t) => { const r = { ...w.returns }; if (t.trim() === "") delete r[n]; else r[n] = Number(t) / 100; change(open, { returns: r }); }} /></span>)}
        <select className="input sm pf-self" aria-label="Add a return" value="" onChange={(e) => { if (e.target.value) change(open, { returns: { ...w.returns, [e.target.value.toUpperCase()]: 0.05 } }); }}><option value="">Add a holding</option>{d.names.filter((n) => w.returns[n.toUpperCase()] === undefined).map((n) => <option key={n} value={n}>{n}</option>)}</select></div></div> : null}
  </>}</Card>;
}
export function WorldWeights({ rows, result }: ViewProps) {
  const held = new Map(rows.filter((r) => r.mix === "Held now").map((r) => [String(r.ref), Number(r.weight)]));
  return <Card result={result} card="worlds">{() => <Pairs a="Held" b="Holds up in all" format={(v) => pct(v, 1)} rows={rows.filter((r) => r.mix === "Holds up in all" && (Number(r.weight) > 5e-4 || (held.get(String(r.ref)) ?? 0) > 5e-4)).map((r) => ({ label: String(r.name), a: held.get(String(r.ref)) ?? 0, b: Number(r.weight) }))} />}</Card>;
}

type Copy = { fund: string; ref: string; unseen: number; learned: number; correlation: number; yearly: number; fund_yearly: number; from: string; pool: number; weights: Record<string, number> };
export function CopyView({ rows, result }: ViewProps) {
  const [o, set] = useOptions("copy", result), d = found<Copy>(result, "copy"), act = useDo(), id = metaOf(result).portfolio.id;
  return <Card result={result} card="copy">{() => d ? <>
    <Leads items={[[pct(d.unseen, 1), `From ${d.fund} a year, on unseen days`], [pct(d.learned, 1), "While learning"], [f2(d.correlation), "Correlation"]]} />
    <div className="pf-foot"><TickerField label={`Copy ${d.fund}`} onPick={(fund) => set({ fund })} /><span>with</span><Box label="Names" value={String(o.count)} width={46} unit="names" onChange={(t) => set({ count: Math.max(1, Math.min(40, Math.round(Number(t)) || 5)) })} /><button type="button" className="btn sm" onClick={() => void act.targets(id, d.weights, 0)}>Use as targets</button></div>
    <Pairs b="Weight" format={(v) => pct(v, 1)} rows={rows.map((r) => ({ label: String(r.name), b: Number(r.weight) }))} />
  </> : null}</Card>;
}
export const CopyCount = ({ rows, result }: ViewProps) => <Card result={result} card="copy">{() => <XYPlot points={[]} height={230} xLabel="Names" yLabel="Tracking error" formatX={(v) => v.toFixed(0)} formatY={(v) => pct(v, 0)} limits={[0, null]} lines={[{ label: "While learning", color: "var(--text-3)", points: rows.map((r) => ({ x: Number(r.count), y: Number(r.learned) })) }, { label: "On unseen days", color: "var(--s1)", width: 2.5, points: rows.map((r) => ({ x: Number(r.count), y: Number(r.unseen) })) }]} />}</Card>;
export function CopyLine({ rows, result }: ViewProps) {
  const d = found<Copy>(result, "copy");
  return <Card result={result} card="copy">{() => <><TimeSeries data={rows} height={230} format={(v) => `${v.toFixed(2)}×`} directLabels series={[{ key: "fund", label: d?.fund ?? "Fund", color: "var(--text-3)" }, { key: "copy", label: "Copy", color: "var(--s1)", width: 2 }]} />{d ? <Say>{`Weights set before ${day(d.from)} and left alone.`}</Say> : null}</>}</Card>;
}

/** Slide from the calmest mix to the one with the most return and watch what it holds. */
export function Slide({ rows, result }: ViewProps) {
  const act = useDo(), id = metaOf(result).portfolio.id, held = new Map(rowsOf(result, "weights").map((r) => [String(r.ref), r])), start = Math.max(0, rows.findIndex((r) => Number(r.sharpe) === Math.max(...rows.map((q) => Number(q.sharpe))))), [at, setAt] = useState<number | null>(null), i = Math.min(at ?? start, rows.length - 1), r = rows[i];
  if (!r) return <Card result={result} card="frontier">{() => null}</Card>;
  const weights = r.weights as unknown as Record<string, number>, every = [...new Set(rows.flatMap((q) => Object.keys(q.weights as unknown as Record<string, number>)))], order = every.sort((a, b) => Number(held.get(b)?.now ?? 0) - Number(held.get(a)?.now ?? 0));
  return <Card result={result} card="frontier">{() => <>
    <input type="range" className="range" aria-label="From the calmest to the most return" min={0} max={rows.length - 1} step={1} value={i} style={{ ["--fill" as string]: `${(i / Math.max(1, rows.length - 1)) * 100}%` }} onChange={(e) => setAt(Number(e.target.value))} />
    <div className="pf-top"><Leads items={[[pct(r.volatility, 1), "Volatility"], [pct(r.return, 1), "Expected a year"], [f2(r.sharpe), "Sharpe ratio"], [pct(r.past, 1), "Made in the past"], [pct(r.fall, 0), "Worst fall then"]]} /><button type="button" className="btn sm" onClick={() => void act.targets(id, weights, Math.max(0, 1 - Object.values(weights).reduce((s, v) => s + v, 0)))}>Use as targets</button></div>
    <Pairs a="Held" b="On the line" top={Math.max(...rows.flatMap((q) => Object.values(q.weights as unknown as Record<string, number>)))} format={(v) => pct(v, 0)} rows={order.map((k) => ({ label: String(held.get(k)?.name ?? k.replace(/_/g, "-")), a: Number(held.get(k)?.now ?? 0), b: weights[k] ?? 0 }))} />
  </>}</Card>;
}

type Pace = { best: number; used: number; method: string; every: string; from: string; sharpe: number; whole: number; luck: number | null; weights: Record<string, number>; cash: number };
/** Going part of the way each time against going all of it, on unseen years. */
export function PaceView({ rows, result, spec }: ViewProps) {
  const d = found<Pace>(result, "pace"), act = useDo(), id = metaOf(result).portfolio.id, p1 = (v: unknown) => pct(v, 1);
  return <Card result={result} card="pace">{() => d ? <>
    <div className="pf-top"><Leads items={[[d.best === 1 ? "All the way" : pct(d.best, 0), d.best === 1 ? "Did best" : "Of the way each time did best"], [`${f2(d.sharpe)} against ${f2(d.whole)}`, "Sharpe ratio, and going all the way"], isNum(d.luck) ? [odds(d.luck), "Chance that is luck", d.luck < 0.05 ? "up" : undefined] : null]} /><button type="button" className="btn sm" onClick={() => void act.targets(id, d.weights, d.cash)}>Use the next step as targets</button></div>
    <Grid rows={rows} fields={spec?.fields} on={(r) => r.part === d.best} cols={[{ key: "part", write: (v) => pct(v, 0) }, { key: "yearly", write: p1 }, { key: "volatility", write: p1 }, "sharpe", { key: "fall", write: (v) => pct(v, 0) }, { key: "turnover", write: (v) => pct(v, 0) }, { key: "cost", write: (v) => pct(v, 2) }, { key: "apart", tone: true, write: (v) => (isNum(v) ? pts(v) : "") }, { key: "luck", write: (v) => (isNum(v) ? odds(v) : "") }]} />
    <Say>{`${d.method}, on days it had not seen since ${day(d.from)}.`}</Say>
  </> : null}</Card>;
}
