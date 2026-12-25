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
import { SETTINGS, metaOf, useOptions } from "../card";
import { Box } from "./Moves";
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

type Fan = { days: number; back_days: number; bad: number; lowest: number; lowest_bad: number; end: number; under: number };
export function ScenarioFan({ rows, result }: ViewProps) {
  const [o, set] = useOptions("scenario", result), f = found<{ fan: Fan }>(result, "scenario")?.fan, line = (k: string) => rows.map((r) => ({ x: Number(r.day), y: Number(r[k]) }));
  return <Card result={result} card="scenario">{() => f ? <>
    <Leads items={[[signed(f.lowest, 0), "Usual lowest point", "down"], [signed(f.lowest_bad, 0), "Lowest in 1 of 20", "down"], [signed(f.bad, 0), `1 in 20 worse after ${f.days} days`, "down"], f.back_days ? [pct(f.under, 0), `Still down after ${f.days + f.back_days} days`] : null]} />
    <XYPlot points={[]} height={250} xLabel="Days" yLabel="" formatX={(v) => v.toFixed(0)} formatY={(v) => pct(v, 0)} refY={[{ y: 0 }]} refX={f.back_days ? [{ x: f.days, label: "Recovery" }] : []} band={rows.map((r) => ({ x: Number(r.day), lo: Number(r.low), hi: Number(r.high) }))} lines={[{ label: "Middle", color: "var(--s1)", width: 2, points: line("middle") }, { label: "Lower quarter", color: "var(--down)", points: line("lower") }, { label: "Upper quarter", color: "var(--up)", points: line("upper") }]} />
    <div className="pf-dials"><Dial label="Swings" value={Number(o.swings)} min={0.5} max={6} step={0.1} unit="×" onChange={(swings) => set({ swings })} /><Dial label="It takes" value={Number(o.length)} min={1} max={504} step={1} unit=" days" onChange={(length) => set({ length })} /><Dial label="Then wins back" value={Number(o.back)} min={0} max={150} step={5} times={100} unit="%" onChange={(back) => set({ back })} /><Dial label="Over" value={Number(o.back_days)} min={0} max={756} step={21} unit=" days" onChange={(back_days) => set({ back_days })} /></div>
  </> : null}</Card>;
}

type Replay = { chain: string[]; starts: string[]; end: number; benchmark_end: number; benchmark: string; worst: number; days: number; from: string; to: string };
/** Today's holdings through any stretch, every large fall, or several of them in a row. */
export function ReplayView({ rows, result, spec }: ViewProps) {
  const [o, set] = useOptions("replay", result), d = found<Replay>(result, "replay"), chain = String(o.chain || "").split(",").filter(Boolean), flip = (s: string) => set({ chain: (chain.includes(s) ? chain.filter((x) => x !== s) : [...chain, s]).join(",") });
  return <Card result={result} card="replay">{() => d ? <>
    <div className="pf-foot"><input type="date" className="input sm" aria-label="From" min={d.from} max={d.to} value={String(o.start || "")} onChange={(e) => set({ start: e.target.value })} /><span>to</span><input type="date" className="input sm" aria-label="To" min={d.from} max={d.to} value={String(o.end || "")} onChange={(e) => set({ end: e.target.value })} /></div>
    <Grid rows={rows} fields={spec?.fields} on={(r) => d.starts.includes(String(r.start))} onRow={(r) => flip(String(r.start))} first={(r) => { const at = chain.indexOf(String(r.start)); return at >= 0 && chain.length > 1 ? `${at + 1}. ${String(r.stretch)}` : String(r.stretch); }} cols={["stretch", "days", { key: "portfolio", tone: true, write: (v) => signed(v, 1) }, { key: "money", tone: true, write: (v) => gained(v) }, { key: "benchmark", write: (v) => signed(v, 1) }, { key: "worst", write: (v) => signed(v, 1) }, "by"]} />
  </> : null}</Card>;
}
export function ReplayPath({ rows, result }: ViewProps) {
  const d = found<Replay>(result, "replay"), line = (k: string) => rows.map((r) => ({ x: Number(r.day), y: Number(r[k]) }));
  return <Card result={result} card="replay">{() => d ? <>
    <Leads items={[[signed(d.end, 0), d.chain.length > 1 ? `After ${d.chain.length} in a row` : d.chain[0], tone(d.end)], [signed(d.benchmark_end, 0), d.benchmark], [signed(d.worst, 0), "Lowest point"]]} />
    <XYPlot points={[]} height={300} xLabel="Trading days" yLabel="" formatX={(v) => v.toFixed(0)} formatY={(v) => pct(v, 0)} refY={[{ y: 0 }]} lines={[{ label: "Portfolio", color: "var(--s1)", width: 2, points: line("portfolio") }, { label: d.benchmark, color: "var(--text-3)", points: line("benchmark") }]} />
  </> : null}</Card>;
}

type Chances = { chances: number; expected: number; money: number; worst: string; best?: number; volatility?: number };
export function ScenarioMix({ rows, result }: ViewProps) {
  const d = found<Chances>(result, "scenarios"), act = useDo(), id = metaOf(result).portfolio.id;
  return <Card result={result} card="scenarios">{() => d?.chances ? <>
    <div className="pf-top"><Leads items={[[signed(d.expected, 1), "Expected with your chances", tone(d.expected)], isNum(d.best) ? [signed(d.best, 1), "For the mix below, at the same volatility", tone(d.best)] : null]} />{rows.length ? <button type="button" className="btn sm" onClick={() => void act.targets(id, Object.fromEntries(rows.map((r) => [String(r.ref), Number(r.then)])), undefined)}>Use as targets</button> : null}</div>
    {rows.length ? <Pairs a="Now" b="Best over them" format={(v) => pct(v, 0)} rows={rows.map((r) => ({ label: String(r.name), a: r.now as number, b: r.then as number }))} /> : null}
  </> : null}</Card>;
}

export function ScenariosView({ rows, result, spec }: ViewProps) {
  const [, set] = useOptions("scenario", result), [own, setOwn] = useOptions("scenarios", result), act = useDo(), odds = (() => { try { return JSON.parse(String(own.chances || "{}")) as Record<string, number>; } catch { return {}; } })();
  const chance = (r: Row) => <span onClick={(e) => e.stopPropagation()} role="presentation"><Box label={`Chance of ${String(r.name)}`} width={48} unit="%" value={odds[String(r.name)] ? Math.round(odds[String(r.name)] * 100) : ""} onChange={(v) => { const next = { ...odds }, n = Number(v) / 100; if (n > 0) next[String(r.name)] = n; else delete next[String(r.name)]; setOwn({ chances: Object.keys(next).length ? JSON.stringify(next) : "" }); }} /></span>;
  return <Card result={result} card="scenarios">{() => <Grid rows={rows.map((r) => ({ ...r, chance: odds[String(r.name)] ?? 0 }))} fields={spec?.fields} onRow={(r) => { set({ shocks: String(r.shocks), follow: Boolean(r.follow), level: Number(r.level) }); window.dispatchEvent(new CustomEvent("research:jump", { detail: "scenario" })); }}
    cols={["name", { key: "result", tone: true, write: (v) => signed(v, 1) }, { key: "money", tone: true, write: (v) => gained(v) }, "worst", { key: "chance", label: "Chance", write: (_: unknown, r: Row) => chance(r) }, ...(rows.some((r) => r.mine) ? [{ key: "mine", label: " ", write: (v: unknown, r: Row) => (v ? <button type="button" className="icon-btn" aria-label={`Remove ${String(r.name)}`} onClick={(e) => { e.stopPropagation(); void act.forgetScenario(String(r.name)); }}><X size={12} /></button> : null) }] : [])]} />}</Card>;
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
