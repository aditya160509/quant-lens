"use client";

import { useState } from "react";
import { Distribution } from "@/charts/Distribution";
import { Forest } from "@/charts/Forest";
import { Heatmap } from "@/charts/Heatmap";
import { TimeSeries } from "@/charts/TimeSeries";
import { Plus, X } from "@/kit/icons";
import { useOptions } from "@/modules/portfolio/card";
import { Card, day, f2, found, Grid, Leads, odds, Pairs, pct, Say, signed, tone } from "@/modules/portfolio/views/parts";
import type { ViewProps } from "@/modules/research/outputs/types";

const p0 = (v: unknown) => pct(v, 0), p1 = (v: unknown) => pct(v, 1), s1 = (v: unknown) => signed(v, 1);
/** 1 is right. Far from it is marked, by the width chance alone would give. */
const near = (v: number, band: number) => (Math.abs(v - 1) <= band ? "muted" as const : "accent" as const);
/** Newest years first, so that a narrow screen shows them. */
const across = (rows: ViewProps["rows"], r: string, c: string, v: string, as = (n: number) => n) => {
  const rs = [...new Set(rows.map((x) => String(x[r])))], cs = c === "year" ? [...new Set(rows.map((x) => String(x[c])))].sort().reverse() : [...new Set(rows.map((x) => String(x[c])))], at = new Map(rows.map((x) => [`${x[r]}|${x[c]}`, x[v] as number | null]));
  return { rows: rs, cols: cs, values: rs.map((a) => cs.map((b) => { const n = at.get(`${a}|${b}`); return n === null || n === undefined ? null : as(n); })) };
};

type Now = { yearly: number; bad_day: number; short: number; long: number; covered: number; own: number };
export function RiskNow({ rows, result }: ViewProps) {
  const d = found<Now>(result, "fr_now");
  return <Card result={result} card="fr_now">{() => d ? <>
    <Leads items={[[p1(d.yearly), "Likely swing in a year"], [p1(d.bad_day), "Lost or more on one day in twenty"], [p1(d.short), "By the last weeks alone", d.short > d.long * 1.15 ? "down" : undefined], [p1(d.long), "By the last years"]]} />
    <Pairs b="Share of the risk" format={p0} rows={rows.map((r) => ({ label: String(r.name), b: Number(r.share), note: r.exposure === null ? undefined : `Exposure ${f2(r.exposure)}, the factor swings ${p0(r.factor)} a year` }))} />
    {d.covered < 0.98 ? <Say>{`The model knows ${p0(d.covered)} of the money.`}</Say> : null}</> : null}</Card>;
}
type Right = { bias: number; low: number; high: number; hits: number | null; periods: number; together: number };
export function RiskRight({ rows, result }: ViewProps) {
  const d = found<Right>(result, "fr_right");
  return <Card result={result} card="fr_right">{() => d ? <>
    <Leads items={[[f2(d.bias), `Bias. 1 is right, chance alone gives ${f2(d.low)} to ${f2(d.high)}`], [d.hits === null ? "–" : p1(d.hits), "Of days lost more than it said one in twenty would"], [f2(d.together), "Forecast and outcome move together"]]} />
    <TimeSeries data={rows} height={320} directLabels zeroFill={false} format={p0} series={[{ key: "was", label: "What followed", color: "var(--text-3)" }, { key: "said", label: "Forecast", color: "var(--s1)", width: 2 }]} /></> : null}</Card>;
}

type Check = { mean: number; worst: string; worst_bias: number; band: number; periods: number; mine: boolean };
export function RiskCheck({ rows, result }: ViewProps) {
  const d = found<Check>(result, "fr_check");
  return <Card result={result} card="fr_check">{() => d ? <>
    <Leads items={[[f2(d.mean), "Bias on average. 1 is right"], [f2(d.worst_bias), `At its worst, ${d.worst.toLowerCase()}`]]} />
    <Forest refX={1} format={f2} rows={rows.map((r) => ({ label: String(r.kind), sub: `${f2(r.plain)} without the corrections${d.mine ? `, ${f2(r.ours)} by our own model` : ""}`, estimate: Number(r.bias), lo: r.low as number, hi: r.high as number, tone: near(Number(r.bias), d.band) }))} /></> : null}</Card>;
}
/** Red where it moved more than was said, green where less. Twice as much and half as much are equally far from right. */
const Bias = ({ rows, r, c }: { rows: ViewProps["rows"]; r: string; c: string }) => <Heatmap {...across(rows, r, c, "bias", (n) => -Math.log(n))} format={(v) => Math.exp(-v).toFixed(2)} />;
export function RiskYears({ rows, result }: ViewProps) { return <Card result={result} card="fr_check">{() => <Bias rows={rows} r="kind" c="year" />}</Card>; }
export function RiskCrises({ rows, result }: ViewProps) { return <Card result={result} card="fr_check">{() => <Bias rows={rows} r="crisis" c="kind" />}</Card>; }

type Contest = { best: string; calmest: string; calmest_swing: number; ours: number; tied: boolean; of: number; periods: number };
export function RiskModels({ rows, result, spec }: ViewProps) {
  const d = found<Contest>(result, "fr_models");
  return <Card result={result} card="fr_models">{() => d ? <><Leads items={[[`${d.ours} of ${d.of}`, d.tied && d.ours > 1 ? "Our model's place, level with the best" : "Our model's place"], [p1(d.calmest_swing), `Swing of the calmest mix, by ${d.calmest.charAt(0).toLowerCase()}${d.calmest.slice(1)}`]]} />
    <Grid rows={rows} fields={spec?.fields} on={(r) => r.model === "Our model"} cols={["model", { key: "loss", write: (v) => Number(v).toFixed(3) }, { key: "behind", write: (v, r) => (Number(v) ? `${Number(v).toFixed(3)} ± ${Number(r?.chance).toFixed(3)}` : "–") }, { key: "bias", write: f2 }, { key: "picked", write: f2 }, { key: "least", write: p1 }]} /></> : null}</Card>;
}

export function RiskExplains({ rows, result }: ViewProps) {
  return <Card result={result} card="fr_explains">{() => <Heatmap {...across(rows, "name", "year", "clear")} centered={false} format={p0} />}</Card>;
}
export function RiskSaid({ rows, result }: ViewProps) {
  const d = found<{ said: number; usual: number; names: number; factors: number }>(result, "fr_explains");
  return <Card result={result} card="fr_explains">{() => d ? <><Leads items={[[p0(d.said), `Of the moves of ${d.names.toLocaleString("en-US")} names explained by ${d.factors} factors`], [p0(d.usual), "Usually"]]} /><TimeSeries data={rows} height={240} directLabels format={p0} series={[{ key: "value", label: "Explained", color: "var(--s1)", width: 2 }]} /></> : null}</Card>;
}
export function RiskFactors({ rows, result, spec }: ViewProps) {
  const d = found<{ faded: string[] }>(result, "fr_explains");
  return <Card result={result} card="fr_explains">{() => <>{d ? <Leads items={[[d.faded.length ? d.faded.join(", ") : "None", "Stopped explaining"]]} /> : null}<Grid rows={rows} fields={spec?.fields} label="Factors" cols={["name", { key: "month", tone: true, write: s1 }, { key: "year", tone: true, write: s1 }, { key: "yearly", tone: true, write: s1 }, { key: "swing", write: p1 }, { key: "usual", write: p1 }, { key: "clear", heat: true, write: p0 }, { key: "before", write: p0 }]} /></>}</Card>;
}

type Misses = { groups: number; average: number; chance: number; names: number };
export function RiskMisses({ rows, result, spec }: ViewProps) {
  const d = found<Misses>(result, "fr_misses");
  return <Card result={result} card="fr_misses">{() => d ? <><Leads items={[[String(d.groups), "Groups still move together after the factors"], [d.average.toFixed(3), `Average link left between names, ${d.chance.toFixed(3)} from chance`]]} />
    {rows.length ? <Grid rows={rows} fields={spec?.fields} cols={["names", "sector", { key: "strength", heat: true, write: f2 }, { key: "link", write: f2 }]} /> : null}</> : null}</Card>;
}

type Move = { name: string; move: string };
const movesOf = (text: unknown): Move[] => String(text ?? "").split(/[,;]/).map((p) => /^\s*(.+?)\s+([+-]?\d+(?:\.\d+)?)\s*%?\s*$/.exec(p)).filter((m): m is RegExpExecArray => Boolean(m)).map((m) => ({ name: m[1], move: m[2] }));
/** Factors, each with a number beside it, kept as text: "Momentum -5, Market -10". */
function Moves({ value, names, unit, onChange }: { value: unknown; names: string[]; unit: string; onChange: (text: string) => void }) {
  const list = movesOf(value), put = (next: Move[]) => { if (next.length) onChange(next.map((m) => `${m.name} ${m.move}`).join(", ")); };
  return <div className="fa-parts">{list.map((m, i) => <span key={m.name} className="fa-part"><select aria-label="Factor" value={m.name} onChange={(e) => put(list.map((x, j) => (j === i ? { ...x, name: e.target.value } : x)))}>{names.map((n) => <option key={n} disabled={n !== m.name && list.some((x) => x.name === n)}>{n}</option>)}</select>
    <Num label={`${m.name}, ${unit}`} value={m.move} onChange={(move) => put(list.map((x, j) => (j === i ? { ...x, move } : x)))} />{unit}
    {list.length > 1 ? <button type="button" aria-label={`Remove ${m.name}`} onClick={() => put(list.filter((_, j) => j !== i))}><X size={12} /></button> : null}</span>)}
    {list.length < names.length ? <button type="button" className="btn sm ghost" onClick={() => put([...list, { name: names.find((n) => !list.some((m) => m.name === n))!, move: list[0]?.move.startsWith("-") ? "-5" : "10" }])}><Plus size={13} />Factor</button> : null}</div>;
}
function Num({ label, value, onChange }: { label: string; value: string; onChange: (v: string) => void }) {
  const [typed, setTyped] = useState<string | null>(null), take = (t: string) => { setTyped(null); if (t.trim() && Number.isFinite(Number(t))) onChange(String(Number(t))); };
  return <input className="num" inputMode="text" aria-label={label} value={typed ?? value} onFocus={(e) => e.target.select()} onChange={(e) => setTyped(e.target.value)} onBlur={(e) => take(e.target.value)} onKeyDown={(e) => { if (e.key === "Enter") take(e.currentTarget.value); }} />;
}

type Shock = { total: number; factors: string[]; far: number };
export function RiskShock({ rows, result }: ViewProps) {
  const [o, set] = useOptions("fr_shock", result), d = found<Shock>(result, "fr_shock"), rest = rows.find((r) => / others$/.test(String(r.name))), names = d?.factors ?? movesOf(o.moves).map((m) => m.name);
  return <div className="rs"><Moves value={o.moves} names={names} unit="%" onChange={(moves) => set({ moves })} /><Card result={result} card="fr_shock">{() => d ? <>
    <Leads items={[[s1(d.total), "In all", tone(d.total)], [`${d.far.toFixed(1)} times`, "Its usual swing in a month"]]} /><Pairs tones b="Adds" format={(v) => signed(v, 2)} rows={rows.filter((r) => r !== rest).map((r) => ({ label: String(r.name), b: Number(r.made), note: `${p1(r.weight)} of the money` }))} />{rest ? <Say>{`${rest.name} add ${s1(rest.made)}.`}</Say> : null}</> : null}</Card></div>;
}
export function RiskShockBy({ rows, result }: ViewProps) {
  return <Card result={result} card="fr_shock">{() => <Pairs tones b="Adds" format={s1} rows={rows.map((r) => ({ label: `${r.name} ${s1(r.move)}`, b: Number(r.made), note: `Exposure ${f2(r.exposure)}` }))} />}</Card>;
}

export function RiskPast({ rows, result, spec }: ViewProps) {
  const d = found<{ worst: string; worst_made: number }>(result, "fr_past");
  return <Card result={result} card="fr_past">{() => <>{d ? <Leads items={[[s1(d.worst_made), d.worst, tone(d.worst_made)]]} /> : null}<Grid rows={rows} fields={spec?.fields} cols={["crisis", { key: "made", tone: true, write: s1 }, { key: "market", tone: true, write: s1 }, { key: "worst", write: p0 }, { key: "measured", write: p0 }]} /></>}</Card>;
}
export function RiskBack({ rows, result }: ViewProps) {
  const d = found<{ far: number; chance: number; loss: number; days: number }>(result, "fr_back");
  return <Card result={result} card="fr_back">{() => d ? <><Leads items={[[odds(d.chance), `Chance of losing ${p0(d.loss)} in ${d.days} days, at least`], [`${d.far.toFixed(1)} times`, "Its usual swing in that time"]]} />
    <Pairs tones b="Adds" format={s1} rows={rows.map((r) => ({ label: r.move === null ? String(r.name) : `${r.name} ${s1(r.move)}`, b: Number(r.made), note: r.swings === null ? undefined : `${f2(r.swings)} of its own swings` })).filter((r) => Math.abs(r.b) >= 0.0005)} /></> : null}</Card>;
}

type Like = { middle: number; low: number; high: number; up: number; usual: number; usual_up: number; count: number; ahead: number };
export function RiskDays({ rows, result }: ViewProps) {
  const d = found<Like>(result, "fr_days");
  return <Card result={result} card="fr_days">{() => d ? <Pairs tones a="The market" b="Yours" format={s1} rows={rows.map((r) => ({ label: day(r.date), a: Number(r.market), b: Number(r.after) }))} /> : null}</Card>;
}
export function RiskAfter({ rows, result }: ViewProps) {
  const d = found<Like>(result, "fr_days");
  return <Card result={result} card="fr_days">{() => d ? <><Leads items={[[s1(d.middle), `The middle of ${d.count} days like now, ${d.ahead} days on. Eight in ten lay between ${s1(d.low)} and ${s1(d.high)}`, tone(d.middle)], [p0(d.up), `Were up, ${p0(d.usual_up)} of all days`]]} />
    <Distribution own values={rows.map((r) => Number(r.after))} observed={d.middle} observedLabel="Days like now" tail="two" xLabel={`Return after ${d.ahead} days, all days`} format={p0} height={260} /></> : null}</Card>;
}

export function RiskBudget({ rows, result }: ViewProps) {
  const [o, set] = useOptions("fr_budget", result), d = found<{ over: string[]; names: string[] }>(result, "fr_budget");
  return <div className="rs"><Moves value={o.budget} names={d?.names ?? movesOf(o.budget).map((m) => m.name)} unit="%" onChange={(budget) => set({ budget })} /><Card result={result} card="fr_budget">{() => d ? <>
    <Leads items={[[d.over.length ? d.over.join(", ") : "None", "Over budget", d.over.length ? "down" : undefined]]} /><Pairs a="Allowed" b="Takes" format={p0} rows={rows.map((r) => ({ label: String(r.name), a: Number(r.allowed), b: Number(r.takes) }))} /></> : null}</Card></div>;
}
