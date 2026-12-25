"use client";

import { useState } from "react";
import { Dumbbell } from "@/charts/Dumbbell";
import { Forest } from "@/charts/Forest";
import { Heatmap } from "@/charts/Heatmap";
import { TimeSeries } from "@/charts/TimeSeries";
import { SERIES } from "@/charts/core";
import { useOptions } from "@/modules/portfolio/card";
import { Card, day, f2, found, Grid, Leads, odds, Pairs, pct, Pick, Say, signed, tone } from "@/modules/portfolio/views/parts";
import type { ViewProps } from "@/modules/research/outputs/types";

const p0 = (v: unknown) => pct(v, 0), s1 = (v: unknown) => signed(v, 1), s2 = (v: unknown) => signed(v, 2);

type Turn = "none" | "varimax" | "promax";
export function LoadsView({ rows, result }: ViewProps) {
  const [o, set] = useOptions("fh_loads", result), d = found<{ turn: Turn; factors: number; few: number; plain: number }>(result, "fh_loads"), sectors = [...new Set(rows.map((r) => String(r.sector)))], [sector, setSector] = useState("");
  const shown = rows.filter((r) => !sector || r.sector === sector), names = [...new Set(shown.map((r) => String(r.name)))], at = new Map(shown.map((r) => [`${r.name}|${r.factor}`, Number(r.load)])), of = new Map(shown.map((r) => [String(r.name), String(r.sector)]));
  return <Card result={result} card="fh_loads">{() => d ? <>
    <div className="pf-top"><Pick<Turn> label="Turned" value={d.turn} options={[["none", "As found"], ["varimax", "Easier to read"], ["promax", "Leaning on each other"]]} onChange={(turn) => set({ turn })} />
      <label className="fa-inline">Sector<select className="input sm" value={sector} onChange={(e) => setSector(e.target.value)}><option value="">All</option>{sectors.map((s) => <option key={s}>{s}</option>)}</select></label></div>
    {o.turn !== "none" ? <Say>The same moves, seen from another side. No turned factor is a finding by itself.</Say> : null}
    <div className="fa-tall"><Heatmap rows={names.map((n) => (sector ? n : `${n}, ${of.get(n)}`))} cols={Array.from({ length: d.factors }, (_, i) => String(i + 1))} values={names.map((n) => Array.from({ length: d.factors }, (_, i) => at.get(`${n}|${i + 1}`) ?? null))} format={f2} /></div></> : null}</Card>;
}

export function TracedLines({ rows, result }: ViewProps) {
  const d = found<{ whole: number; of: number; from: string }>(result, "fh_lines");
  return <Card result={result} card="fh_lines">{() => d ? <><Leads items={[[`${d.whole} of ${d.of}`, `Were there since ${day(d.from)}`]]} />
    <TimeSeries data={rows} height={280} directLabels format={p0} series={Array.from({ length: d.of }, (_, i) => ({ key: `f${i + 1}`, label: `Factor ${i + 1}`, color: SERIES[i % SERIES.length] }))} /></> : null}</Card>;
}
export function SinceTable({ rows, result, spec }: ViewProps) {
  return <Card result={result} card="fh_lines">{() => <Grid rows={rows} fields={spec?.fields} cols={[{ key: "factor", write: (v) => `Factor ${v}` }, { key: "since", write: (v, r) => (r.whole ? `Before ${day(v)}` : day(v)) }, { key: "alike", write: f2 }, { key: "now", write: p0 }, { key: "usual", write: p0 }]} />}</Card>;
}

type Change = { date: string; real: boolean; before: number; after: number; lost: number; of: number };
export function ChangeView({ rows, result }: ViewProps) {
  const d = found<Change>(result, "fh_change");
  return <Card result={result} card="fh_change">{() => d ? <><Leads items={[[day(d.date), d.real ? "Changed most, by more than chance" : "Changed most, no more than chance"], [`${d.lost} of ${d.of}`, "Factors not found after it"]]} />
    <Dumbbell shared aLabel="Before" bLabel="After" rows={rows.map((r) => ({ label: Number(r.same) < 0.6 ? `${r.factor}, another one after` : String(r.factor), a: Number(r.before), b: Number(r.after), format: p0, neutral: true }))} />
    <Say>{`Held ${p0(d.before)} of all moves before, ${p0(d.after)} after.`}</Say></> : null}</Card>;
}

export function SectorFirst({ rows, result }: ViewProps) {
  const d = found<{ better: number; of: number; lost: string; lost_plain: number; lost_first: number }>(result, "fh_sector_first");
  return <Card result={result} card="fh_sector_first">{() => d ? <><Leads items={[[d.lost, "Seen least by the plain factors"], [`${d.better} of ${d.of}`, "Sectors seen better with sectors first"]]} />
    <Pairs a="Plain" b="Sectors first" format={p0} top={1} rows={rows.map((r) => ({ label: String(r.sector), a: Number(r.plain), b: Number(r.first), note: `${r.names} names` }))} /></> : null}</Card>;
}

type Priced = { kept: string[]; best: string; from: string; months: number };
export function PricedView({ rows, result }: ViewProps) {
  const d = found<Priced>(result, "fh_priced");
  return <Card result={result} card="fh_priced">{() => d ? <><Leads items={[[d.kept.length ? d.kept.join(" and ") : "Plain slopes", d.kept.length ? "Beat plain slopes on unseen months" : "Nothing beat them on unseen months"]]} />
    <Forest format={f2} rows={rows.map((r) => ({ label: String(r.way), sub: r.ahead === null ? undefined : `Chance it is only luck: ${odds(r.ahead).toLowerCase()}`, estimate: Number(r.sharpe), lo: r.low as number, hi: r.high as number, tone: Number(r.low) > 0 ? "up" : Number(r.high) < 0 ? "down" : "muted" }))} />
    <Say>{`Sharpe ratio before costs, ${d.months} months from ${day(d.from)}, over all shares here.`}</Say></> : null}</Card>;
}
export function PricedLine({ rows, result }: ViewProps) {
  return <Card result={result} card="fh_priced">{() => <TimeSeries data={rows} height={280} log directLabels format={f2} refLines={[{ y: 1 }]} series={[{ key: "slopes", label: "Plain slopes", color: "var(--s1)", width: 2 }, { key: "reward", label: "Also earn", color: "var(--s2)" }, { key: "ipca", label: "Tied to figures", color: "var(--s3)" }, { key: "pca", label: "Strongest", color: "var(--text-3)" }]} />}</Card>;
}

type News = { date: string; moved: number; size: number; busy: number | null; filed: boolean | null; likely: boolean };
type One = { name: string; now: number | null; in: boolean; trades: number; back: number; average: number | null; won: number | null; enter: number; leave: number; stop: number; news: News | null };
export function OneView({ rows, result }: ViewProps) {
  const [o, set] = useOptions("fh_one", result), d = found<One>(result, "fh_one"), [text, setText] = useState<string | null>(null), n = d?.news;
  const take = () => { if (text !== null && text.trim().toUpperCase() !== o.name) set({ name: text.trim().toUpperCase() }); setText(null); };
  return <Card result={result} card="fh_one">{() => d ? <>
    <div className="pf-top"><Leads items={[[d.name, d.now === null ? "Not pulled back to its factors now" : `${d.now > 0 ? "+" : ""}${d.now.toFixed(1)} from its middle`], [d.average === null ? "None" : s1(d.average), `Made on average, ${d.trades} trades after costs`, tone(d.average)], ...(d.won === null ? [] : [[p0(d.won), "Of them gained"] as [string, string]])]} />
      <input className="input sm fa-ticker" aria-label="Name" placeholder="Name" value={text ?? (String(o.name) || d.name)} onChange={(e) => setText(e.target.value)} onBlur={take} onKeyDown={(e) => { if (e.key === "Enter") take(); }} /></div>
    <TimeSeries data={rows} height={260} format={(v) => v.toFixed(1)} refLines={[{ y: 0 }, { y: d.enter, label: "Sell" }, { y: -d.enter, label: "Buy" }, { y: d.stop, label: "Give up" }, { y: -d.stop, label: "Give up" }]} series={[{ key: "score", label: "Distance", color: "var(--s1)" }]} />
    {n ? <Say>{`${n.likely ? "News probably moved it, so it may be right to stay there." : "No sign of news."} Its largest day beyond its factors was ${day(n.date)}, ${s1(n.moved)}${n.busy ? `, on ${n.busy.toFixed(1)} times its usual trading` : ""}${n.filed ? ", around its filing" : ""}.`}</Say> : null}</> : null}</Card>;
}
export function OneTrades({ rows, result, spec }: ViewProps) {
  return <Card result={result} card="fh_one">{() => rows.length ? <Grid rows={rows} fields={spec?.fields} label="Trades" cols={["entered", "side", { key: "made", tone: true, write: s2 }, "days", "how"]} /> : <p className="pf-why" role="status">It never went far enough</p>}</Card>;
}

export function KnotsView({ rows, result, spec }: ViewProps) {
  const d = found<{ groups: number; names: number; of: number }>(result, "fh_groups");
  return <Card result={result} card="fh_groups">{() => d ? <><Leads items={[[String(d.groups), `Groups, ${d.names} of ${d.of} names`]]} />
    <Grid rows={rows} fields={spec?.fields} label="Groups" cols={[{ key: "names", wide: true }, "count", { key: "link", heat: true, write: f2 }, "since"]} /></> : null}</Card>;
}

export function NamedView({ rows, result }: ViewProps) {
  const d = found<{ least: string; least_held: number; factors: number }>(result, "fh_named");
  return <Card result={result} card="fh_named">{() => d ? <><Leads items={[[d.least, `Seen least, ${p0(d.least_held)} of it`]]} />
    <Pairs b={`Held by the ${d.factors} used`} format={p0} top={1} rows={rows.map((r) => ({ label: String(r.name), b: Number(r.held), note: `${r.best}. Noise would hold ${p0(r.chance)}` }))} /></> : null}</Card>;
}

export function KindsView({ rows, result, spec }: ViewProps) {
  const d = found<{ missing: string[]; raw: string[]; asked: number; used: number }>(result, "fh_kinds");
  return <Card result={result} card="fh_kinds">{() => d ? <><Leads items={[[`${d.used} of ${d.asked}`, "Have enough days"]]} />
    <Grid rows={rows} fields={spec?.fields} label="Kinds" cols={["kind", "count", { key: "names", wide: true }]} />
    {d.missing.length ? <Say>{`Not on this computer: ${d.missing.join(", ")}.${d.raw.length ? ` Raw futures: ${d.raw.join(", ")}.` : ""}`}</Say> : null}</> : null}</Card>;
}
