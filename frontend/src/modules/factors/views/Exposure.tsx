"use client";

import { Dumbbell } from "@/charts/Dumbbell";
import { Forest } from "@/charts/Forest";
import { Heatmap } from "@/charts/Heatmap";
import { TimeSeries } from "@/charts/TimeSeries";
import { useOptions } from "@/modules/portfolio/card";
import { Card, f2, found, Leads, Pairs, pct, Pick, Say, signed, tone } from "@/modules/portfolio/views/parts";
import type { ViewProps } from "@/modules/research/outputs/types";

const p0 = (v: unknown) => pct(v, 0), s1 = (v: unknown) => signed(v, 1);
const sure = (lo: unknown, hi: unknown) => (Number(lo) > 0 ? "up" as const : Number(hi) < 0 ? "down" as const : "muted" as const);

type Returns = { explained: number; left: number; low: number; high: number; luck: number; total: number; own_risk: number; dropped: string[]; needed: number | null; years: number; old_prices: boolean };
export function ExposureView({ rows, result }: ViewProps) {
  const d = found<Returns>(result, "fe_returns");
  return <Card result={result} card="fe_returns">{() => d ? <>
    <Leads items={[[s1(d.left), `A year the factors do not explain, ${s1(d.low)} to ${s1(d.high)}`, d.low > 0 ? "up" : d.high < 0 ? "down" : undefined], [p0(d.explained), "Of its moves explained"]]} />
    <Forest format={f2} rows={rows.map((r) => ({ label: String(r.name), sub: `${s1(r.made)} a year, ${p0(r.risk)} of the risk`, estimate: Number(r.beta), lo: Number(r.low), hi: Number(r.high), tone: sure(r.low, r.high) }))} />
    <Say>{[d.dropped.length ? `Left out: ${d.dropped.join(", ")}.` : "", d.needed && d.needed < 200 ? `At this pace it would take ${Math.round(d.needed)} years to tell the rest from luck.` : "", d.old_prices ? "Value here uses prices six months old, which carries some momentum." : ""].filter(Boolean).join(" ")}</Say>
  </> : null}</Card>;
}

export function StylesView({ rows, result }: ViewProps) {
  const [o, set] = useOptions("fe_styles", result), d = found<{ names: number; of: number; covered: number }>(result, "fe_styles"), whole = (v: number) => v.toFixed(0);
  return <Card result={result} card="fe_styles">{() => <>
    <Pick label="By" value={String(o.by)} options={[["theme", "Theme"], ["factor", "Each factor"]]} onChange={(by) => set({ by })} />
    <Dumbbell shared aLabel="The market" bLabel="Yours" rows={rows.map((r) => ({ label: String(r.name), a: Number(r.usual), b: Number(r.mine), format: whole, neutral: true }))} />
    {d && d.covered < 0.98 ? <Say>{`${d.names} of ${d.of} holdings have a place, ${p0(d.covered)} of the money.`}</Say> : null}</>}</Card>;
}
export function HoldsView({ rows, result }: ViewProps) {
  const names = [...new Set(rows.map((r) => String(r.name)))], cols = [...new Set(rows.map((r) => String(r.factor)))], at = new Map(rows.map((r) => [`${r.name}|${r.factor}`, r.place as number | null])), weight = new Map(rows.map((r) => [String(r.name), Number(r.weight)]));
  return <Card result={result} card="fe_styles">{() => <Heatmap rows={cols} cols={names.map((n) => (names.length < 16 ? `${n} ${p0(weight.get(n))}` : n))} values={cols.map((c) => names.map((n) => { const v = at.get(`${n}|${c}`); return v === null || v === undefined ? null : v - 50.5; }))} format={(v) => (v + 50.5).toFixed(0)} />}</Card>;
}

export function BothView({ rows, result }: ViewProps) {
  const d = found<{ agree: number; of: number }>(result, "fe_both");
  return <Card result={result} card="fe_both">{() => <>{d ? <Leads items={[[`${d.agree} of ${d.of}`, "Point the same way"]]} /> : null}
    <Pairs a="From what is held" b="From returns" format={f2} rows={rows.map((r) => ({ label: String(r.name), a: Number(r.held), b: Number(r.moved) }))} /></>}</Card>;
}

export function SplitView({ rows, result }: ViewProps) {
  const [o, set] = useOptions("fe_split", result), whole = rows.find((r) => r.name === "In all");
  return <Card result={result} card="fe_split">{() => <><div className="pf-top"><Leads items={[[s1(whole?.made), "In all, above cash", tone(whole?.made)]]} /><Pick label="Over" value={String(o.span)} options={[["all", "All"], ["1", "Year"], ["3", "3 years"], ["5", "5 years"]]} onChange={(span) => set({ span })} /></div>
    <Pairs tones b="Added to the return" format={s1} rows={rows.filter((r) => r.name !== "In all").map((r) => ({ label: String(r.name), b: Number(r.made) }))} /></>}</Card>;
}
export function SplitLine({ rows, result }: ViewProps) {
  return <Card result={result} card="fe_split">{() => <TimeSeries data={rows} height={300} directLabels format={p0} refLines={[{ y: 0 }]} series={[{ key: "total", label: "In all", color: "var(--text)", width: 2 }, { key: "market", label: "The market", color: "var(--s1)" }, { key: "styles", label: "Other factors", color: "var(--s2)" }, { key: "left", label: "The rest", color: "var(--s3)" }]} />}</Card>;
}

export function ExposureTime({ rows, result }: ViewProps) {
  const [, set] = useOptions("fe_time", result), d = found<{ factor: string; now: number; whole: number; moved: boolean; choices: [string, string][] }>(result, "fe_time");
  return <Card result={result} card="fe_time">{() => d ? <><div className="pf-top"><Leads items={[[f2(d.now), `Now, ${f2(d.whole)} over all days`], [d.moved ? "Yes" : "No", "Changed more than chance"]]} />
    <select className="input sm" aria-label="Factor" value={d.factor} onChange={(e) => set({ factor: e.target.value })}>{d.choices.map(([k, n]) => <option key={k} value={k}>{n}</option>)}</select></div>
    <TimeSeries data={rows} height={280} directLabels format={f2} band={{ lo: "low", hi: "high" }} refLines={[{ y: 0 }]} series={[{ key: "value", label: "Exposure", color: "var(--s1)", width: 2 }, { key: "all", label: "All days", color: "var(--text-3)", dash: true }]} /></> : null}</Card>;
}

export function MacroView({ rows, result }: ViewProps) {
  const d = found<{ clear: number; months: number; explained: number }>(result, "fe_macro");
  return <Card result={result} card="fe_macro">{() => d ? <><Leads items={[[`${d.clear} of ${rows.length}`, "Matter more than chance"]]} />
    <Forest format={(v) => signed(v, 2)} formatX={(v) => pct(v, 1)} rows={rows.map((r) => ({ label: String(r.name), sub: `When up ${r.usual}`, estimate: Number(r.effect), lo: Number(r.low), hi: Number(r.high), tone: sure(r.low, r.high) }))} />
    <Say>{`Return in a month when each rises by its usual move, over ${d.months} months.`}</Say></> : null}</Card>;
}
