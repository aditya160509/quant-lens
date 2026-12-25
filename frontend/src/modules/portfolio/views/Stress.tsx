"use client";

import { useState } from "react";
import { Save, X } from "@/kit/icons";
import { Heatmap } from "@/charts/Heatmap";
import { TimeSeries } from "@/charts/TimeSeries";
import { XYPlot } from "@/charts/XYPlot";
import { isNum } from "@/modules/research/format";
import type { ViewProps } from "@/modules/research/outputs/types";
import { Dial } from "@/modules/studio/views/validate/ask";
import { useDo } from "../api";
import { SETTINGS, useOptions } from "../card";
import { Card, day, dollars, f2, found, gained, Grid, Leads, Pairs, pct, pts, Say, signed, tone, type Row } from "./parts";

type Crises = { worst: Row; benchmark: string; missing: string[] };
export function CrisesView({ rows, result }: ViewProps) {
  const [, set] = useOptions("crisis_path", result), d = found<Crises>(result, "crises"), guess = rows.filter((r) => Number(r.estimated) > 0.005);
  return <Card result={result} card="crises">{() => d ? <>
    <Leads items={[[signed(d.worst.portfolio, 0), `Worst, ${String(d.worst.crisis)}`, "down"], [dollars(d.worst.money), "In money"], [signed(d.worst.benchmark, 0), `${d.benchmark}, same days`]]} />
    <Pairs a={d.benchmark} b="Portfolio" format={(v) => signed(v, 0)} onPick={(crisis) => { set({ crisis }); window.dispatchEvent(new CustomEvent("research:jump", { detail: "crisis_path" })); }} rows={rows.map((r) => ({ label: String(r.crisis), a: r.benchmark as number, b: r.portfolio as number, note: String(r.by) }))} />
    {guess.length ? <Say>{`In ${guess.length === rows.length ? "every crisis" : `${guess.length} of ${rows.length}`}, up to ${pct(Math.max(...guess.map((r) => Number(r.estimated))), 0)} of the money is in holdings that had no prices yet, estimated from the market.`}</Say> : null}
  </> : null}</Card>;
}

export function CrisisHoldings({ rows, result }: ViewProps) {
  const when = [...new Set(rows.map((r) => String(r.crisis)))], names = [...new Set(rows.map((r) => String(r.name)))], at = new Map(rows.map((r) => [`${String(r.name)}|${String(r.crisis)}`, Number(r.part)]));
  return <Card result={result} card="crises">{() => <Heatmap rows={names} cols={when} values={names.map((n) => when.map((c) => at.get(`${n}|${c}`) ?? null))} format={(v) => (v * 100).toFixed(1)} rowTitle="Points" />}</Card>;
}

type Path = { crisis: string; from: string; to: string; end: number; worst: number; back: number | null; after: number; benchmark: string };
export function CrisisPath({ rows, result }: ViewProps) {
  const [o, set] = useOptions("crisis_path", result), d = found<Path>(result, "crisis_path"), names = SETTINGS.crisis_path?.find((x) => x.key === "crisis")?.choices ?? [];
  return <Card result={result} card="crisis_path">{() => d ? <>
    <div className="pf-top"><Leads items={[[signed(d.worst, 0), "Lowest point", "down"], [d.back ? `${d.back} days` : `Over ${d.after} days`, "To win it back"]]} /><select className="input sm" aria-label="Crisis" value={String(o.crisis)} onChange={(e) => set({ crisis: e.target.value })}>{names.map(([k, n]) => <option key={k} value={k}>{n}</option>)}</select></div>
    <TimeSeries data={rows} height={330} format={(v) => pct(v, 0)} directLabels regions={[{ from: d.from, to: d.to, label: d.crisis }]} refLines={[{ y: 0 }]} series={[{ key: "portfolio", label: "Portfolio", color: "var(--s1)", width: 2 }, { key: "benchmark", label: d.benchmark, color: "var(--text-3)" }]} />
  </> : null}</Card>;
}

type Scenario = { result: number; money: number; shocks: Record<string, number>; refs: [string, string][]; outside: [string, string][]; groups: string[] };
/** Move the market, a holding or a group; the rest follows as it usually does, or stands still. */
export function ScenarioView({ rows, result }: ViewProps) {
  const [o, set, reset] = useOptions("scenario", result), d = found<Scenario>(result, "scenario"), act = useDo(), [name, setName] = useState<string | null>(null);
  const mine = (() => { try { return JSON.parse(String(o.shocks)) as Record<string, number>; } catch { return {}; } })();
  const put = (k: string, v: number | null) => { const next = { ...mine }; if (v === null) delete next[k]; else next[k] = v; if (Object.keys(next).length) set({ shocks: JSON.stringify(next) }); };
  const label = (k: string) => (k === "market" ? "Market" : k === "largest" ? "Largest holding" : k.startsWith("group:") ? k.slice(6) : [...(d?.refs ?? []), ...(d?.outside ?? [])].find(([r]) => r === k)?.[1] ?? k);
  const free = d ? [["market", "Market"], ...d.groups.map((g) => [`group:${g}`, g]), ...d.refs, ...d.outside].filter(([k]) => !(k in mine)) : [];
  return <Card result={result} card="scenario">{() => d ? (
    <>
      <div className="pf-dials">{Object.entries(mine).map(([k, v]) => <div key={k}><Dial label={label(k)} value={v} min={-90} max={90} step={1} times={100} unit="%" onChange={(n) => put(k, n)} />{Object.keys(mine).length > 1 ? <button type="button" className="icon-btn" aria-label={`Take ${label(k)} out`} onClick={() => put(k, null)}><X size={12} /></button> : null}</div>)}</div>
      <div className="pf-foot">
          <select className="input sm" aria-label="Also move" value="" onChange={(e) => put(e.target.value, -0.2)}><option value="">Also move…</option>{free.map(([k, n]) => <option key={k} value={k}>{n}</option>)}</select>
          <select className="input sm" aria-label="Correlations" value={String(o.level)} onChange={(e) => set({ level: Number(e.target.value) })}><option value="0">Correlations as usual</option>{[0.3, 0.5, 0.7, 0.9].map((x) => <option key={x} value={x}>Correlations at {x}</option>)}</select>
          <label className="pf-check">The rest follows<input type="checkbox" className="switch" checked={Boolean(o.follow)} onChange={(e) => set({ follow: e.target.checked })} /></label>
          {name === null ? <button type="button" className="icon-btn" aria-label="Keep this scenario" title="Keep this scenario" onClick={() => setName("")}><Save size={14} /></button>
            : <form className="tr-name" onSubmit={(e) => { e.preventDefault(); if (name.trim()) void act.keepScenario({ name: name.trim(), shocks: mine, follow: Boolean(o.follow), level: Number(o.level) }).then(() => setName(null)); }}><input className="input sm" autoFocus aria-label="Name" placeholder="Name" value={name} onChange={(e) => setName(e.target.value)} onKeyDown={(e) => { if (e.key === "Escape") setName(null); }} /><button className="btn sm" disabled={!name.trim()}>Keep</button></form>}
          {reset ? <button type="button" className="btn sm ghost" onClick={reset}>Reset</button> : null}</div>
      <Leads items={[[signed(d.result, 1), "Portfolio", tone(d.result)], [gained(d.money), "In money", tone(d.money)]]} />
        <Pairs tones b="Of the result" format={(v) => pts(v)} rows={rows.map((r) => ({ label: String(r.name), b: r.part as number, note: `Moves ${signed(r.move, 0)}, ${gained(r.money)}` }))} />
    </>) : null}</Card>;
}

export function ScenariosView({ rows, result, spec }: ViewProps) {
  const [, set] = useOptions("scenario", result), act = useDo();
  return <Card result={result} card="scenarios">{() => <Grid rows={rows} fields={spec?.fields} onRow={(r) => { set({ shocks: String(r.shocks), follow: Boolean(r.follow), level: Number(r.level) }); window.dispatchEvent(new CustomEvent("research:jump", { detail: "scenario" })); }}
    cols={["name", { key: "result", tone: true, write: (v) => signed(v, 1) }, { key: "money", tone: true, write: (v) => gained(v) }, "worst", ...(rows.some((r) => r.mine) ? [{ key: "mine", label: " ", write: (v: unknown, r: Row) => (v ? <button type="button" className="icon-btn" aria-label={`Remove ${String(r.name)}`} onClick={(e) => { e.stopPropagation(); void act.forgetScenario(String(r.name)); }}><X size={12} /></button> : null) }] : [])]} />}</Card>;
}

type Reverse = { loss: number; money: number; days: number; sigmas: number; hits: number; spans: number; years: number; market: number };
export function ReverseView({ rows, result }: ViewProps) {
  const [o, set] = useOptions("reverse", result), d = found<Reverse>(result, "reverse");
  return <Card result={result} card="reverse">{() => d ? <>
    <div className="pf-two"><Dial label="Lose" value={Number(o.loss)} min={1} max={90} step={1} times={100} unit="%" onChange={(loss) => set({ loss })} /><Dial label="Within" value={Number(o.days)} min={1} max={252} step={1} unit=" days" onChange={(days) => set({ days })} /></div>
    <Leads items={[[d.sigmas.toFixed(1), "Standard deviations"], [d.hits ? `${d.hits} time${d.hits > 1 ? "s" : ""}` : "Never", `In the past ${Math.round(d.years)} years`], [signed(d.market, 0), "The market, usually"]]} />
    <Pairs tones b="Move" format={(v) => signed(v, 0)} rows={rows.map((r) => ({ label: String(r.name), b: r.move as number, note: `${pct(r.part, 0)} of the loss, ${f2(r.sigmas)} of its own standard deviations` }))} />
  </> : null}</Card>;
}

type Jump = { now: number; volatility: number; level: number; then: number; none: number };
export function JumpView({ rows, result }: ViewProps) {
  const [o, set] = useOptions("jump", result), d = found<Jump>(result, "jump");
  return <Card result={result} card="jump">{() => d ? <>
    <Leads items={[[pct(d.then, 1), `Volatility at ${f2(d.level)}`], [pct(d.volatility, 1), `Now, at ${f2(d.now)}`]]} />
    <Dial label="Average correlation" value={Number(o.level)} min={0} max={0.99} step={0.01} onChange={(level) => set({ level })} />
    <XYPlot points={[{ x: d.now, y: d.volatility, label: "Now", emphasis: true }, { x: d.level, y: d.then, label: "Then", emphasis: true }]} labelPoints height={220} xLabel="Average correlation" yLabel="Volatility" formatX={f2} formatY={(v) => pct(v, 0)} limits={[0, null]} lines={[{ label: "Volatility", color: "var(--s1)", width: 2, points: rows.map((r) => ({ x: Number(r.level), y: Number(r.volatility) })) }]} />
  </> : null}</Card>;
}

export function WorstView({ rows, result, spec }: ViewProps) {
  const d = found<{ benchmark: string }>(result, "worst");
  return <Card result={result} card="worst">{() => <Grid rows={rows} fields={spec?.fields} cols={["span", { key: "return", write: (v) => signed(v, 1) }, "money", { key: "benchmark", label: `${d?.benchmark}'s worst`, write: (v) => signed(v, 1) }, { key: "usual_bad", write: (v) => signed(v, 1) }, { key: "to", label: "When", write: (v, r) => (r.span === "Day" ? day(v) : `${day(r.from)} to ${day(v)}`) }]} />}</Card>;
}

type Hedge = { split: string; from: string; worked: number; tried: number; fall: number };
export function HedgeView({ rows, result, spec }: ViewProps) {
  const d = found<Hedge>(result, "hedge");
  return <Card result={result} card="hedge">{() => d ? <>
    <Grid rows={rows} fields={spec?.fields} on={(r) => r.fund === "Cash"} cols={["fund", { key: "size", write: (v) => (isNum(v) ? `${v < 0 ? "Short" : "Buy"} ${pct(Math.abs(v), 0)}` : "–") }, { key: "cut_after", tone: true, write: (v) => pct(v, 0) }, { key: "cut_before", write: (v) => pct(v, 0) }, { key: "return_change", tone: true, write: (v) => pts(v) }, { key: "fall_with", write: (v) => pct(v, 0) }]} />
    <Say>{`Each takes the place of an even part of what is held, at the size that worked best before ${day(d.split)}, and is judged on the days after. The worst fall without one was ${pct(d.fall, 0)}. A hedge should beat cash.`}</Say>
  </> : null}</Card>;
}
