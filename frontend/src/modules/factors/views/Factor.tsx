"use client";

import { useState } from "react";
import { BarList } from "@/charts/BarList";
import { Bars } from "@/charts/Bars";
import { Forest } from "@/charts/Forest";
import { PointRange } from "@/charts/PointRange";
import { SpecCurve } from "@/charts/SpecCurve";
import { TimeSeries } from "@/charts/TimeSeries";
import { XYPlot } from "@/charts/XYPlot";
import { useOptions } from "@/modules/portfolio/card";
import { Card, day, f2, found, Grid, Leads, odds, Pairs, pct, Pick, rowsOf, Say, signed, tone } from "@/modules/portfolio/views/parts";
import type { ViewProps } from "@/modules/research/outputs/types";
import { metaFor } from "../api";
import { useOpenFactor } from "../FactorPick";

const p0 = (v: unknown) => pct(v, 0), p1 = (v: unknown) => pct(v, 1), s1 = (v: unknown) => signed(v, 1), bps = (v: unknown) => `${Math.round(Number(v))} bps`, held = (n: unknown) => { const d = Number(n); return d < 21 ? `${d} day${d === 1 ? "" : "s"}` : `${Math.round(d / 21)} month${Math.round(d / 21) === 1 ? "" : "s"}`; };
/** The range of an estimate says whether it can be told from nothing. */
const sure = (lo: unknown, hi: unknown) => (Number(lo) > 0 ? "up" as const : Number(hi) < 0 ? "down" as const : "muted" as const);

type Growth = { downloaded: string; sample: [number, number] | null; year: number | null; from: string; to: string; source: string; yearly: number; sharpe: number; fall: number; wait: number; volatility: number };
export function GrowthView({ rows, result }: ViewProps) {
  const [o, set] = useOptions("fl_growth", result), d = found<Growth>(result, "fl_growth"), has = (k: string) => rows.some((r) => r[k] !== null && r[k] !== undefined);
  return <Card result={result} card="fl_growth">{() => d ? <>
    <div className="pf-top"><Leads items={[[s1(d.yearly), "A year on average", tone(d.yearly)], [f2(d.sharpe), "Sharpe ratio"], [p0(d.fall), "Worst fall"], [`${d.wait < 1 ? "Under 1" : d.wait.toFixed(0)} years`, "Longest wait for a new high"]]} />
      <Pick label="From" value={String(o.since)} options={[["all", "All"], ["sample", "Its paper's years"], ["year", "Publication"], ["2000", "2000"], ["10", "10 years"]]} onChange={(since) => set({ since })} /></div>
    <TimeSeries data={rows} height={320} log directLabels format={(v) => (v < 0.1 ? String(Number(v.toPrecision(2))) : v.toFixed(v < 10 ? 2 : 0))} refLines={[{ y: 1 }]}
      regions={d.sample ? [{ from: `${Math.max(d.sample[0], Number(d.from.slice(0, 4)))}-01-01`, to: `${d.sample[1]}-12-31`, label: "Its paper's years" }] : []} markers={d.year ? [{ date: `${d.year}-07-01`, label: `Published ${d.year}` }] : []}
      series={[...(has("published") ? [{ key: "published", label: d.source, color: "var(--s1)", width: 2 }] : []), ...(has("built") ? [{ key: "built", label: "Built here", color: "var(--s2)" }, { key: "net", label: "After costs", color: "var(--text-3)" }] : [])]} />
    {d.downloaded ? <Say>{`${d.source}, downloaded ${day(d.downloaded)}.`}</Say> : null}
  </> : null}</Card>;
}

export function RecordView({ rows, result }: ViewProps) {
  return <Card result={result} card="fl_record">{() => <Forest format={p1} formatX={p0} rows={rows.map((r) => ({ label: String(r.period), sub: `Sharpe ${f2(r.sharpe)}`, estimate: Number(r.yearly), lo: r.low as number, hi: r.high as number, tone: sure(r.low, r.high), bold: r.period === "All" }))} />}</Card>;
}
export function RecordTable({ rows, result, spec }: ViewProps) {
  return <Card result={result} card="fl_record">{() => <Grid rows={rows} fields={spec?.fields} cols={["period", { key: "yearly", tone: true, write: s1 }, { key: "low", write: s1 }, { key: "high", write: s1 }, { key: "net", tone: true, write: s1 }, { key: "volatility", write: p1 }, "sharpe", { key: "fall", write: p0 }, { key: "luck", write: odds }, { key: "years", write: (v) => Number(v).toFixed(0) }]} />}</Card>;
}

const BY: [string, string][] = [["sector", "Sector"], ["size", "Dollars traded"], ["market", "Market"], ["years", "Years"]];
export function WhereView({ rows, result }: ViewProps) {
  const [o, set] = useOptions("fl_where", result), d = found<{ by: string; up: number; of: number }>(result, "fl_where"), ours = metaFor(result).factor.ours;
  return <Card result={result} card="fl_where">{() => <><Pick label="By" value={d?.by ?? String(o.by)} options={ours ? BY : BY.slice(2)} onChange={(by) => set({ by })} />
    <Forest format={p1} formatX={p0} rows={rows.map((r) => ({ label: String(r.part), sub: r.names ? `${r.names} names` : undefined, estimate: Number(r.yearly), lo: r.low as number, hi: r.high as number, tone: sure(r.low, r.high) }))} />
    {d ? <Say>{`Above zero in ${d.up} of ${d.of}.`}</Say> : null}</>}</Card>;
}

export function GroupsView({ rows, result }: ViewProps) {
  const d = found<{ rises: boolean; luck: number; gap: number; gap_luck: number; from: string; ic: number; ic_up: number }>(result, "fl_groups");
  return <Card result={result} card="fl_groups">{() => d ? <><Leads items={[[s1(d.gap), "A year, bought less sold", tone(d.gap)], [d.rises ? "Yes" : "No", "Rises from group to group"], [d.ic.toFixed(3), "Rank agreement with the next return"]]} />
    <Bars height={230} format={p1} valueLabels bars={rows.map((r) => ({ label: String(r.group), value: Number(r.above), detail: [["Return a year", p1(r.yearly)], ["Volatility", p1(r.volatility)], ["Sharpe ratio", f2(r.sharpe)], ["Names", String(r.names)]] }))} yLabel="A year above all names" />
    <Say>{`Built here from ${day(d.from)}.`}</Say></> : null}</Card>;
}
export function SidesView({ rows, result }: ViewProps) {
  const d = found<{ long: number; short: number; long_luck: number; short_luck: number }>(result, "fl_sides");
  return <Card result={result} card="fl_sides">{() => d ? <><Leads items={[[s1(d.long), "A year, what it buys", tone(d.long)], [s1(d.short), "A year, what it sells", tone(d.short)]]} />
    <TimeSeries data={rows} height={230} log directLabels format={f2} refLines={[{ y: 1 }]} series={[{ key: "long", label: "What it buys", color: "var(--s1)", width: 2 }, { key: "short", label: "What it sells", color: "var(--s2)" }]} /></> : null}</Card>;
}

export function FadingView({ rows, result }: ViewProps) {
  const d = found<{ sure: boolean; best: number | null; half: number | null; begins: boolean }>(result, "fl_fading");
  return <Card result={result} card="fl_fading">{() => <><Leads items={[d?.sure && d.best ? [held(d.best), "Where it tells the most"] : ["None", "No span where it tells more than luck"], ...(d?.begins ? [[d.half ? held(Math.round(d.half)) : "Over a year", "Until it is half as strong"] as [string, string]] : [])]} />
    <PointRange height={260} robust={false} xLabel="Days later" yLabel="Rank agreement" format={(v) => v.toFixed(3)} series={[{ label: "Rank agreement", bandStyle: "ribbon", points: rows.map((r) => ({ x: Number(r.days), y: Number(r.ic), lo: Number(r.low), hi: Number(r.high) })) }]} /></>}</Card>;
}

type Side = "Buys" | "Sells";
export function NamesView({ rows, result, spec }: ViewProps) {
  const [side, setSide] = useState<Side>("Buys"), d = found<{ changed: string; buys: number; sells: number; new: number; made: number }>(result, "fl_names");
  return <Card result={result} card="fl_names">{() => d ? <><Leads items={[[p0(d.new), `New on ${day(d.changed)}`], [s1(d.made), "Since then", tone(d.made)]]} />
    <Pick<Side> label="Side" value={side} options={[["Buys", `Buys ${d.buys}`], ["Sells", `Sells ${d.sells}`]]} onChange={setSide} />
    <Grid key={side} rows={rows.filter((r) => r.side === side)} fields={spec?.fields} label={side} first={(r) => <span className="fa-co"><b>{String(r.name)}</b>{r.company ? <span>{String(r.company)}</span> : null}</span>} cols={["name", "sector", { key: "days", write: held }, { key: "weight", write: (v) => pct(v, 2) }, { key: "made", tone: true, write: s1 }]} /></> : null}</Card>;
}
export function CameView({ rows, result }: ViewProps) {
  const did = [...new Set(rows.map((r) => String(r.did)))].sort((a, b) => Number(a.endsWith("sells")) - Number(b.endsWith("sells")) || a.localeCompare(b));
  return <Card result={result} card="fl_names">{() => did.map((k) => { const its = rows.filter((r) => r.did === k); return <section key={k} className="fa-came"><h4>{k}<span>{its.length}</span></h4><p>{its.map((r) => <span key={String(r.name)}>{String(r.name)}</span>)}</p></section>; })}</Card>;
}

type Ways = { count: number; low: number; middle: number; high: number; above: number; mine: number; chance: number | null; choices: number; place: number };
const DIMS = [["groups", "Groups"], ["weight", "Weights"], ["neutral", "Taken out"], ["every", "Changes"], ["delay", "Trades"], ["most", "Names"]];
export function WaysView({ rows, result }: ViewProps) {
  const [o] = useOptions("fl_ways", result), what = o.net ? "net" : "yearly", d = found<Ways>(result, "fl_ways"), mine = rows.find((r) => r.mine) ? String(rows.find((r) => r.mine)?.way).split(", ") : undefined;
  return <Card result={result} card="fl_ways">{() => d ? <><Leads items={[[`${s1(d.low)} to ${s1(d.high)}`, `A year, over ${d.count} ways`], [p0(d.above), "Of them earned something"], [s1(d.mine), "Yours", tone(d.mine)], [`±${p1(d.choices)}`, d.chance === null ? "From the choices" : `From the choices, ±${p1(d.chance)} from chance`]]} />
    <SpecCurve yLabel={o.net ? "A year, after costs" : "A year"} formatValue={p1} dimensions={DIMS.map(([key, label], j) => ({ key, label, base: mine?.[j] }))}
      specs={rows.map((r, i) => { const parts = String(r.way).split(", "); return { id: String(i), estimate: Number(r[what]), lo: null, hi: null, significant: true, choices: Object.fromEntries(DIMS.map(([key], j) => [key, parts[j] ?? ""])), extra: [["Sharpe", f2(r.sharpe)] as [string, string]] }; })} /></> : null}</Card>;
}
export function ChoiceView({ rows, result }: ViewProps) {
  return <Card result={result} card="fl_ways">{() => <BarList format={p1} bars={rows.map((r) => ({ label: String(r.choice), value: Number(r.apart), note: `${r.best} did best, ${String(r.worst).toLowerCase()} worst` }))} />}</Card>;
}

type Trading = { traded: number; nothing: number | null; net: number; cost: number; best: string | null };
export function TradingView({ rows, result }: ViewProps) {
  const d = found<Trading>(result, "fl_trading");
  return <Card result={result} card="fl_trading">{() => d ? <><Leads items={[[`${d.traded.toFixed(1)} times`, "What it holds, traded in a year"], [d.nothing ? bps(d.nothing) : "None", d.nothing ? "A trade can cost this before nothing is left" : "Nothing to trade for, before any cost"]]} />
    <XYPlot height={230} points={[]} xLabel="Cost of a trade" yLabel="Return a year" formatX={bps} formatY={p1} refY={[{ y: 0, color: "var(--line-3)" }]} refX={d.nothing && d.nothing < 50 ? [{ x: d.nothing }] : []} lines={[{ label: "Return a year", points: rows.map((r) => ({ x: Number(r.cost), y: Number(r.yearly) })), color: "var(--s1)" }]} /></> : null}</Card>;
}
export function LessView({ rows, result }: ViewProps) {
  const d = found<Trading>(result, "fl_trading");
  return <Card result={result} card="fl_trading">{() => <><Pairs tones a="Before costs" b={`After ${bps(d?.cost)} a trade`} format={p1} rows={rows.map((r) => ({ label: String(r.way), a: Number(r.gross), b: Number(r.net), note: `Traded ${Number(r.traded).toFixed(1)} times a year` }))} /></>}</Card>;
}

type Adds = { left: number; low: number; high: number; total: number; explained: number; without: number; with: number; model: string; months: number; from: string; grs: { luck: number; groups: number } | null };
export function AddsView({ rows, result }: ViewProps) {
  const d = found<Adds>(result, "fl_adds");
  return <Card result={result} card="fl_adds">{() => d ? <><Leads items={[[s1(d.left), `A year the others do not explain, ${s1(d.low)} to ${s1(d.high)}`, d.low > 0 ? "up" : d.high < 0 ? "down" : undefined], [`${f2(d.without)} to ${f2(d.with)}`, "Best Sharpe ratio without it, and with it"]]} />
    <Forest format={f2} rows={rows.map((r) => ({ label: String(r.driver), estimate: Number(r.beta), lo: Number(r.low), hi: Number(r.high), tone: sure(r.low, r.high) }))} />
    <Say>{`${d.model}. They explain ${p0(d.explained)} of its moves over ${Math.round(d.months / 12)} years.${d.grs ? ` The chance that they explain all ${d.grs.groups} groups built here: ${odds(d.grs.luck).toLowerCase()}.` : ""}`}</Say></> : null}</Card>;
}

export function AlikeView({ rows, result }: ViewProps) {
  const d = found<{ copies: number; of: number }>(result, "fl_alike"), go = useOpenFactor();
  return <Card result={result} card="fl_alike">{() => <>{d ? <Leads items={[[`${d.copies} of ${d.of}`, "Move with it more than 0.7, or against it"]]} /> : null}
    <Pairs tones b="Move together" format={f2} onPick={(name) => { const r = rowsOf(result, "fl_alike").find((x) => x.name === name); if (r) go(String(r.key)); }} rows={rows.map((r) => ({ label: String(r.name), b: Number(r.together), note: `${r.theme}, ${s1(r.yearly)} a year` }))} /></>}</Card>;
}
export function ThemesView({ rows, result }: ViewProps) {
  return <Card result={result} card="fl_alike">{() => <Pairs tones b="Average link" format={f2} rows={[...rows].reverse().map((r) => ({ label: String(r.theme), b: Number(r.together) }))} />}</Card>;
}

type Twin = { close: boolean; together: number; ours: number; theirs: number; name: string; source: string; from: string };
export function TwinView({ rows, result }: ViewProps) {
  const d = found<Twin>(result, "fl_twin");
  return <Card result={result} card="fl_twin">{() => d ? <><Leads items={[[f2(d.together), d.close ? "Move together" : "Move together, below 0.9", d.close ? undefined : "down"], [s1(d.ours), "A year, built here", tone(d.ours)], [s1(d.theirs), "A year, published", tone(d.theirs)]]} />
    <XYPlot height={260} square diagonal xLabel={`${d.name}, ${d.source}`} yLabel="Built here" formatX={p0} formatY={p0} points={rows.map((r) => ({ x: Number(r.theirs), y: Number(r.ours), label: new Date(`${r.date}T00:00:00Z`).toLocaleDateString("en-GB", { month: "short", year: "numeric", timeZone: "UTC" }) }))} /></> : null}</Card>;
}
export function TwinYears({ rows, result }: ViewProps) {
  return <Card result={result} card="fl_twin">{() => <TimeSeries data={rows.map((r) => ({ ...r, date: `${r.year}-12-31` }))} height={220} directLabels format={p0} refLines={[{ y: 0 }]} series={[{ key: "theirs", label: "Published", color: "var(--s1)" }, { key: "ours", label: "Built here", color: "var(--s2)" }]} />}</Card>;
}
