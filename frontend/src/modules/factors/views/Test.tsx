"use client";

import { useState } from "react";
import { Bars } from "@/charts/Bars";
import { Distribution } from "@/charts/Distribution";
import { Forest } from "@/charts/Forest";
import { Heatmap } from "@/charts/Heatmap";
import { TimeSeries } from "@/charts/TimeSeries";
import { Check, X } from "@/kit/icons";
import { useOptions } from "@/modules/portfolio/card";
import { Card, f2, found, Grid, Leads, odds, Pairs, pct, Pick, Say, signed, tone } from "@/modules/portfolio/views/parts";
import type { ViewProps } from "@/modules/research/outputs/types";
import { useFactors } from "../api";
import { useOpenFactor } from "../FactorPick";

const p0 = (v: unknown) => pct(v, 0), p1 = (v: unknown) => pct(v, 1), s1 = (v: unknown) => signed(v, 1), times = (v: unknown) => `${Number(v).toFixed(1)} times`;
const sure = (lo: unknown, hi: unknown) => (Number(lo) > 0 ? "up" as const : Number(hi) < 0 ? "down" as const : "muted" as const);
const tries = (n: number) => `${n.toLocaleString("en-US")} ${n === 1 ? "try" : "tries"}`;

type Verdict = { word: string; tries: number; sure: number | null; alone: number | null; yearly: number; net: number; sharpe: number };
const TONE: Record<string, "up" | "down" | "warn"> = { Works: "up", Loses: "down", "Gone after costs": "down" };
export function VerdictView({ rows, result }: ViewProps) {
  const d = found<Verdict>(result, "ft_verdict"), ok = rows.filter((r) => r.passed).length;
  return <Card result={result} card="ft_verdict">{() => d ? <>
    <p className="fa-verdict" data-tone={TONE[d.word] ?? "warn"}><b>{d.word}</b><span>{ok} of {rows.length} checks passed</span></p>
    <ul className="fa-checks">{rows.map((r) => <li key={String(r.check)} data-ok={Boolean(r.passed)}>{r.passed ? <Check size={14} aria-label="Passed" /> : <X size={14} aria-label="Failed" />}<span>{String(r.check)}</span><b>{String(r.value)}</b></li>)}</ul>
  </> : null}</Card>;
}

type Groups = { rises: boolean; gap: number; low: number; high: number; tries: number; traded: number };
export function TestGroups({ rows, result }: ViewProps) {
  const d = found<Groups>(result, "ft_groups"), v = found<Verdict>(result, "ft_verdict");
  return <Card result={result} card="ft_groups">{() => d ? <>
    <Leads items={[[s1(d.gap), `A year, bought less sold, ${s1(d.low)} to ${s1(d.high)}`, d.low > 0 ? "up" : d.high < 0 ? "down" : undefined], [d.rises ? "Yes" : "No", "Rises from group to group"], [tries(d.tries), v && v.sure !== null ? `${p0(v.sure)} sure it is more than luck` : "So far"]]} />
    <Bars height={250} format={p1} valueLabels yLabel="A year above all names" rangeLabel="90% range" bars={rows.map((r) => ({ label: String(r.group), value: Number(r.above), lo: r.low as number, hi: r.high as number, detail: [["Return a year", p1(r.yearly)], ["Volatility", p1(r.volatility)], ["Sharpe ratio", f2(r.sharpe)], ["Names", String(r.names)]] }))} />
  </> : null}</Card>;
}

export function StepsView({ rows, result }: ViewProps) {
  return <Card result={result} card="ft_steps">{() => <ol className="fa-steps">{rows.map((r) => <li key={String(r.step)}><b>{String(r.step)}</b><span>{String(r.said)}</span><em className="num">{Number(r.names).toLocaleString("en-US")}</em></li>)}</ol>}</Card>;
}

type Growth = { split: string; first: number; second: number; net: number; sharpe: number; fall: number; up: number; of: number; window: number };
export function TestGrowth({ rows, result }: ViewProps) {
  const [o] = useOptions("ft_growth", result), d = found<Growth>(result, "ft_growth");
  return <Card result={result} card="ft_growth">{() => d ? <>
    <Leads items={[[s1(d.net), "A year after costs", tone(d.net)], [f2(d.sharpe), "Sharpe ratio"], [p0(d.fall), "Worst fall"], [s1(d.first), "A year in the first half", tone(d.first)], [s1(d.second), "In the second", tone(d.second)]]} />
    <TimeSeries data={rows} height={320} log directLabels format={(v) => v.toFixed(2)} refLines={[{ y: 1 }]} markers={[{ date: d.split, label: "Second half" }]}
      series={[{ key: "gross", label: "Before costs", color: "var(--s1)", width: 2 }, { key: "net", label: "After costs", color: "var(--text-3)" }, ...(o.sides ? [{ key: "buys", label: "What it buys", color: "var(--s2)" }, { key: "sells", label: "What it sells", color: "var(--s3)" }] : [])]} />
  </> : null}</Card>;
}
export function TestYears({ rows, result }: ViewProps) {
  const d = found<Growth>(result, "ft_growth");
  return <Card result={result} card="ft_growth">{() => <><Leads items={[[`${d?.up} of ${d?.of}`, "Years above zero"]]} /><Bars signed height={230} format={p0} yLabel="Return" bars={rows.map((r) => ({ label: String(r.year), value: Number(r.made), detail: [["After costs", p1(r.net)]] }))} /></>}</Card>;
}
export function TestRolling({ rows, result }: ViewProps) {
  const d = found<Growth>(result, "ft_growth");
  return <Card result={result} card="ft_growth">{() => <TimeSeries data={rows} height={280} directLabels format={p0} band={{ lo: "low", hi: "high" }} refLines={[{ y: 0 }]} series={[{ key: "value", label: `Over ${((d?.window ?? 756) / 252).toFixed(0)} years`, color: "var(--s1)", width: 2 }]} />}</Card>;
}

export function RandomView({ rows, result }: ViewProps) {
  const d = found<{ mine: number; beats: number; line: number; draws: number }>(result, "ft_random");
  return <Card result={result} card="ft_random">{() => d ? <><Leads items={[[p0(d.beats), `Of ${d.draws.toLocaleString("en-US")} random factors do worse`, d.beats >= 0.95 ? "up" : undefined]]} />
    <Distribution values={rows.map((r) => Number(r.sharpe))} observed={d.mine} observedLabel="Yours" xLabel="Sharpe ratio" height={240} /></> : null}</Card>;
}
export function DaysView({ rows, result }: ViewProps) {
  const d = found<{ low: number; high: number; books: number }>(result, "ft_days");
  return <Card result={result} card="ft_days">{() => d ? <><Leads items={[[`${s1(d.low)} to ${s1(d.high)}`, "A year after costs, by the days waited alone"]]} />
    <Bars signed height={240} format={p1} valueLabels yLabel="A year after costs" bars={rows.map((r) => ({ label: r.late === 0 ? "Usual" : `+${r.late}`, value: Number(r.net), detail: [["Before costs", p1(r.gross)], ["Sharpe ratio", f2(r.sharpe)]] }))} /></> : null}</Card>;
}

export function TestAlike({ rows, result }: ViewProps) {
  const d = found<{ copies: number; of: number; closest: string; by: number }>(result, "ft_alike"), go = useOpenFactor();
  return <Card result={result} card="ft_alike">{() => <>{d ? <Leads items={[[f2(d.by), `With ${d.closest}`, Math.abs(d.by) >= 0.7 ? "down" : undefined], [`${d.copies} of ${d.of}`, "Closer than 0.70"]]} /> : null}
    <Pairs tones b="Move together" top={1} format={f2} onPick={(name) => { const r = rows.find((x) => x.name === name); if (r) go(String(r.key)); }} rows={rows.map((r) => ({ label: String(r.name), b: Number(r.together), note: `${r.theme}, ${r.months} months` }))} /></>}</Card>;
}
type Adds = { left: number; low: number; high: number; better: boolean; months: number };
export function TestAdds({ rows, result }: ViewProps) {
  const d = found<Adds>(result, "ft_adds");
  return <Card result={result} card="ft_adds">{() => d ? <><Leads items={[[s1(d.left), `A year your others do not explain, ${s1(d.low)} to ${s1(d.high)}`, d.low > 0 ? "up" : d.high < 0 ? "down" : undefined], [d.better ? "Yes" : "No", "Helps a mix chosen beforehand"]]} />
    <Pairs a="Without it" b="With it" format={f2} rows={rows.map((r) => ({ label: String(r.way), a: Number(r.without), b: Number(r.with_) }))} /><Say>Sharpe ratio of the mix.</Say></> : null}</Card>;
}
export function BesideView({ rows, result }: ViewProps) {
  return <Card result={result} card="ft_adds">{() => <Forest format={f2} rows={rows.map((r) => ({ label: String(r.name), sub: `Move together ${f2(r.together)}`, estimate: Number(r.beta), lo: Number(r.low), hi: Number(r.high), tone: sure(r.low, r.high) }))} />}</Card>;
}

export function AgreeView({ rows, result }: ViewProps) {
  const [o] = useOptions("ft_agree", result);
  return <Card result={result} card="ft_agree">{() => <TimeSeries data={rows} height={280} directLabels format={(v) => v.toFixed(2)} refLines={[{ y: 0 }]} yLabel={`Average of ${String(o.window)} changes`} series={[{ key: "rank", label: "By rank", color: "var(--s1)", width: 2 }, { key: "plain", label: "Plain", color: "var(--s2)" }, { key: "ends", label: "To the ends", color: "var(--s3)" }]} />}</Card>;
}
export function KindsView({ rows, result }: ViewProps) {
  return <Card result={result} card="ft_agree">{() => <Forest format={(v) => v.toFixed(3)} rows={rows.map((r) => ({ label: String(r.kind), sub: `Above zero ${p0(r.up)} of the time`, estimate: Number(r.mean), lo: Number(r.low), hi: Number(r.high), tone: sure(r.low, r.high) }))} />}</Card>;
}

const BY: [string, string][] = [["size", "Dollars traded"], ["sector", "Sector"], ["beta", "Beta"], ["factor", "A factor"]];
type Two = { up: number; of: number; mean: number; by: string; said: string; gaps: [string, number][] };
export function TwoView({ rows, result }: ViewProps) {
  const [o, set] = useOptions("ft_two", result), d = found<Two>(result, "ft_two"), list = useFactors("usa", o.by === "factor");
  const names = [...new Set(rows.map((r) => String(r.other)))], cols = [...new Set(rows.map((r) => String(r.group)))], at = new Map(rows.map((r) => [`${r.other}|${r.group}`, r]));
  return <Card result={result} card="ft_two">{() => <>
    <div className="pf-top"><Pick label="Inside" value={String(o.by)} options={BY} onChange={(by) => set({ by })} />
      {o.by === "factor" ? <select className="input sm" aria-label="The other factor" value={String(o.factor)} onChange={(e) => set({ factor: e.target.value })}>{list.data?.filter((f) => f.ours && f.ready).map((f) => <option key={f.key} value={f.key}>{f.name}</option>)}</select> : null}</div>
    {d ? <Leads items={[[`${d.up} of ${d.of}`, "Rows where what it buys beats what it sells"], [s1(d.mean), "A year on average, bought less sold", tone(d.mean)]]} /> : null}
    <Heatmap rowTitle={d?.said} rows={names} cols={cols} centered values={names.map((n) => cols.map((c) => (at.get(`${n}|${c}`)?.made as number | undefined) ?? null))} format={p1} /></>}</Card>;
}

type Names = { all: number; without: number; count: number; up: number; names: number };
export function TestNames({ rows, result, spec }: ViewProps) {
  const d = found<Names>(result, "ft_names");
  return <Card result={result} card="ft_names">{() => d ? <><Leads items={[[s1(d.without), `A year without the best ${d.count}, ${s1(d.all)} with them`, tone(d.without)], [p0(d.up), "Of names helped"]]} />
    <Grid rows={rows} fields={spec?.fields} label="Names" first={(r) => <span className="fa-co"><b>{String(r.name)}</b>{r.company ? <span>{String(r.company)}</span> : null}</span>} cols={["name", "sector", { key: "made", tone: true, write: (v) => signed(v, 2) }, { key: "held", write: p0 }, "side"]} /></> : null}</Card>;
}

type Smooth = { best: number; best_net: number; plain_net: number; saved: number };
export function SmoothView({ rows, result, spec }: ViewProps) {
  const d = found<Smooth>(result, "ft_smooth");
  return <Card result={result} card="ft_smooth">{() => d ? <><Leads items={[[d.best ? `${d.best} days` : "None", "Half-life that keeps the most after costs"], ...(d.best ? [[p0(d.saved), "Less trading"] as [string, string]] : [])]} />
    <Grid rows={rows} fields={spec?.fields} on={(r) => Boolean(r.mine)} cols={[{ key: "half", write: (v) => (v ? `${v} days` : "None") }, { key: "net", tone: true, write: s1 }, { key: "gross", tone: true, write: s1 }, { key: "traded", write: times }, { key: "ic", write: (v) => Number(v).toFixed(3) }]} /></> : null}</Card>;
}

export function MixesView({ rows, result, spec }: ViewProps) {
  const d = found<{ best: string }>(result, "ft_mixes");
  return <Card result={result} card="ft_mixes">{() => <>{d ? <Leads items={[[d.best, "The best way so far"]]} /> : null}<Grid rows={rows} fields={spec?.fields} on={(r) => Boolean(r.mine)} cols={["way", { key: "gross", tone: true, write: s1 }, { key: "net", tone: true, write: s1 }, { key: "sharpe", heat: true, write: f2 }, { key: "traded", write: times }]} /></>}</Card>;
}
export function MixWeights({ rows, result }: ViewProps) {
  const names = found<{ names: string[] }>(result, "ft_mixes")?.names ?? [];
  return <Card result={result} card="ft_mixes">{() => rows.length ? <TimeSeries data={rows} height={280} directLabels format={p0} series={names.map((label, i) => ({ key: `w${i}`, label, color: `var(--s${(i % 6) + 1})`, kind: "step" as const }))} /> : <p className="pf-why">The weights are the ones you typed. Put them together by their record to see weights that move.</p>}</Card>;
}

export function ManyView({ rows, result, spec }: ViewProps) {
  const [o, set] = useOptions("ft_many", result), [text, setText] = useState(String(o.list ?? "")), d = found<{ kept: number; of: number }>(result, "ft_many");
  return <><form className="fa-many" onSubmit={(e) => { e.preventDefault(); set({ list: text }); }}><textarea className="input" rows={3} aria-label="Factors or formulas, one on each line" placeholder={"mom_12\n0 - roc(close, 5)"} value={text === "all" ? "" : text} onChange={(e) => setText(e.target.value)} onKeyDown={(e) => { if (e.key === "Enter" && (e.metaKey || e.ctrlKey)) { e.preventDefault(); e.stopPropagation(); set({ list: text }); } }} />
    <span><button className="btn sm primary">Test these</button><button type="button" className="btn sm" onClick={() => { setText("all"); set({ list: "all" }); }}>Test the library</button></span></form>
    {o.list ? <Card result={result} card="ft_many">{() => d ? <><Leads items={[[`${d.kept} of ${d.of}`, "Kept"]]} /><Grid rows={rows} fields={spec?.fields} label="Factors" on={(r) => Boolean(r.kept)} cols={["name", "why", { key: "ic", write: (v) => (v === null ? "–" : Number(v).toFixed(3)) }, { key: "sharpe", heat: true, write: f2 }, { key: "sure", write: odds }, { key: "together", write: f2 }]} /></> : null}</Card> : null}</>;
}

export function SinceView({ rows, result }: ViewProps) {
  const d = found<{ since: string; days: number; made: number; inside: boolean }>(result, "ft_since");
  return <Card result={result} card="ft_since">{() => d ? <><Leads items={[[s1(d.made), `After costs in ${d.days} days`, tone(d.made)], [d.inside ? "Yes" : "No", "Inside the range its record leads one to expect"]]} />
    <TimeSeries data={rows} height={260} directLabels format={f2} band={{ lo: "low", hi: "high" }} refLines={[{ y: 1 }]} series={[{ key: "value", label: "After costs", color: "var(--s1)", width: 2 }]} /></> : null}</Card>;
}
