"use client";

import { useRouter } from "next/navigation";
import { SERIES } from "@/charts/core";
import { BarList } from "@/charts/BarList";
import { Heatmap } from "@/charts/Heatmap";
import { StackedArea } from "@/charts/StackedArea";
import { TimeSeries } from "@/charts/TimeSeries";
import { XYPlot } from "@/charts/XYPlot";
import { featureHref } from "@/modules/research/catalog";
import { isNum } from "@/modules/research/format";
import type { ViewProps } from "@/modules/research/outputs/types";
import { EMPTY, useDo } from "../api";
import { metaOf, useOptions } from "../card";
import { said } from "../edit/Measures";
import { Card, change, day, f2, found, gained, Grid, Leads, odds, Pairs, pct, pts, rowsOf, Say, type Row } from "./parts";

type Stats = { volatility: number; return: number; sharpe: number | null };
type Weights = { method: string; cash: number; was: Stats; then: Stats; turnover: number; raised: boolean; estimated: string[]; count: number; gave: { limit: string; at: number; needs: number }[] };
export function WeightsView({ rows, result }: ViewProps) {
  const d = found<Weights>(result, "weights"), act = useDo(), router = useRouter(), id = metaOf(result).portfolio.id;
  const use = () => void act.targets(id, Object.fromEntries(rows.map((r) => [String(r.ref), Number(r.then)])), d?.cash, () => router.push(featureHref("pfrebalance")));
  return <Card result={result} card="weights">{() => d ? <>
    <div className="pf-top"><Leads items={[[pct(d.then.volatility, 1), `Volatility, now ${pct(d.was.volatility, 1)}`], [f2(d.then.sharpe), `Expected Sharpe, now ${f2(d.was.sharpe)}`], [pct(d.turnover, 0), "To trade"], d.cash > 0.001 ? [pct(d.cash, 0), "Kept in cash"] : null]} />
      <button type="button" className="btn sm" onClick={use}>Use as targets</button></div>
    <Pairs a="Now" b={d.method} format={(v) => pct(v, 1)} rows={rows.map((r) => ({ label: String(r.name), a: r.now as number, b: r.then as number, note: `${pct(r.risk, 0)} of the risk, ${gained(r.trade)} to trade` }))} />
    {d.gave?.length ? <Say>{`Not every limit could hold. ${d.gave.map((g) => `${g.limit} ${pct(g.at, 1)} became ${pct(g.needs, 1)}`).join("; ")}.`}</Say> : null}
    {d.raised ? <Say>The most in one holding is too low for this many holdings, so it was raised to fit.</Say> : null}
  </> : null}</Card>;
}

/** A colour for each holding, with lighter ones after the first six so that no two are the same. */
const shades = (names: string[]) => Object.fromEntries(names.map((n, i) => [n, i < SERIES.length ? SERIES[i] : `color-mix(in oklab, ${SERIES[i % SERIES.length]} ${i < 12 ? 55 : 30}%, var(--text-4))`]));

const grid = (rows: Row[], row: string, col: string, value: string) => {
  const a = [...new Set(rows.map((r) => String(r[row])))], b = [...new Set(rows.map((r) => String(r[col])))], at = new Map(rows.map((r) => [`${String(r[row])}|${String(r[col])}`, r[value] as number]));
  return { a, b, values: a.map((x) => b.map((y) => at.get(`${x}|${y}`) ?? null)) };
};
export function MethodWeights({ rows, result }: ViewProps) {
  const g = grid(rows, "method", "name", "weight");
  return <Card result={result} card="weights">{() => <Heatmap rows={g.a} cols={g.b} values={g.values} centered={false} format={(v) => (Math.abs(v) < 0.0005 ? "" : `${(v * 100).toFixed(0)}`)} rowTitle="Percent" />}</Card>;
}

export function BindingView({ rows, result, spec }: ViewProps) {
  return <Card result={result} card="binding">{() => rows.length ? <Grid rows={rows} fields={spec?.fields} cols={["limit", "at", { key: "volatility", write: (v) => pct(v, 1) }, { key: "volatility_change", write: (v) => pts(v) }, "sharpe", { key: "sharpe_change", write: change }]} /> : <Say>No limit changes this answer.</Say>}</Card>;
}

export function FrontierView({ rows, result }: ViewProps) {
  const pts_ = rowsOf(result, "frontier_points"), d = found<{ means: string }>(result, "frontier"), kind: Record<string, string> = { now: "Now", method: "Methods", holding: "Holdings" };
  return <Card result={result} card="frontier">{() => <>
    <XYPlot height={320} xLabel="Volatility" yLabel="Expected return a year" formatX={(v) => pct(v, 0)} formatY={(v) => pct(v, 0)} labelPoints
      band={rows.filter((r) => isNum(r.low) && isNum(r.high)).map((r) => ({ x: Number(r.volatility), lo: Number(r.low), hi: Number(r.high) }))}
      lines={[{ label: "Best for its risk", color: "var(--s1)", width: 2, points: rows.map((r) => ({ x: Number(r.volatility), y: Number(r.return) })) }]}
      groupColors={{ Now: "var(--accent)", Methods: "var(--s2)", Holdings: "var(--text-4)" }}
      points={[...pts_].sort((a, b) => Number(a.kind === "now" || a.chosen === true) - Number(b.kind === "now" || b.chosen === true)).map((r) => ({ x: Number(r.volatility), y: Number(r.return), label: r.kind === "method" && !r.chosen ? undefined : r.kind === "now" ? "Now" : String(r.name), group: kind[String(r.kind)], size: r.kind === "now" || r.chosen === true ? 6.5 : 4, detail: [["Mix", String(r.name)], ["Sharpe", f2(r.sharpe)]] as [string, string][] }))} />
    <Say>{`Shaded: what the best mixes really make in 8 of 10 redraws of this past. Returns: ${d?.means.toLowerCase()}.`}</Say>
  </>}</Card>;
}

type Methods = { own?: { key: string; label: string; unit: string }[]; best: string; best_name: string; luck: number; equal_wins: boolean; equal_rank: number; ranked: number; from: string; to: string; tries: number; sure: number | null; years_needed: number | null; years: number; chosen: string; benchmark: string; failed: Record<string, number> };
/** Every method on years it had not seen, after costs, with equal weight as the one to beat. */
export function MethodsView({ rows, result, spec }: ViewProps) {
  const d = found<Methods>(result, "methods");
  return <Card result={result} card="methods">{() => d ? <>
    <Leads items={[[d.equal_wins ? "Equal weight" : d.best_name, `Best of ${d.ranked} by Sharpe ratio, ${day(d.from)} to ${day(d.to)}`], d.equal_wins ? null : [odds(d.luck), "Chance the best one is luck", d.luck < 0.05 ? "up" : undefined], [`${d.equal_rank} of ${d.ranked}`, "Place of equal weight"], [String(d.tries), "Mixes tried for this portfolio"]]} />
    <Grid rows={rows} fields={spec?.fields} on={(r) => r.key === d.chosen} cols={["method", { key: "yearly", write: (v) => pct(v, 1) }, { key: "volatility", write: (v) => pct(v, 1) }, "sharpe", { key: "fall", write: (v) => pct(v, 0) }, { key: "apart", tone: true, write: (v, r) => (r.key === "equal" ? "" : pts(v)) }, { key: "same_risk", tone: true, write: (v) => (isNum(v) ? pts(v) : "") }, { key: "luck", write: (v, r) => (isNum(v) && Number(r.same_risk) > 0 ? odds(v) : "") }, { key: "turnover", write: (v) => (isNum(v) ? pct(v, 0) : "") }, { key: "cost", write: (v) => (isNum(v) ? pct(v, 2) : "") }, ...(d.own ?? []).map((m) => ({ key: m.key, label: m.label, write: (v: unknown) => said(m.unit, v) }))]} />
    {d.equal_wins && !Object.keys(d.failed).length ? null : <Say>{d.equal_wins ? "" : d.luck < 0.05 ? `${d.best_name} beat equal weight by more than chance.` : `${d.best_name} did not beat equal weight by more than chance${d.years_needed && d.years_needed < 300 ? `; it would take about ${Math.ceil(d.years_needed)} years to tell` : ""}.`}{Object.keys(d.failed).length ? ` ${Object.keys(d.failed).join(", ")} could not be solved every time and kept the last weights.` : ""}</Say>}
  </> : null}</Card>;
}
export function MethodLines({ rows, result }: ViewProps) {
  const d = found<Methods>(result, "methods"), keys = [...new Set(rows.map((r) => String(r.key)))], name = new Map(rows.map((r) => [String(r.key), String(r.method)])), by = new Map<string, Row>();
  rows.forEach((r) => { const x = by.get(String(r.date)) ?? { date: r.date }; x[String(r.key)] = r.value; by.set(String(r.date), x); });
  const lit: Record<string, string> = { [d?.chosen ?? ""]: "var(--s1)", equal: "var(--s2)", benchmark: "var(--text-3)" }, order = [...keys.filter((k) => !lit[k]), ...keys.filter((k) => lit[k])];
  return <Card result={result} card="methods">{() => <TimeSeries data={[...by.values()]} height={300} log format={(v) => `${v.toFixed(1)}×`} directLabels series={order.map((k) => ({ key: k, label: name.get(k) ?? k, color: lit[k] ?? "var(--text-4)", width: lit[k] ? 2 : 1, muted: !lit[k] }))} />}</Card>;
}

export function WeightsTime({ rows, result, keys }: ViewProps) {
  const bt = keys[0] === "bt_weights", card = bt ? "weights_time" : "over_time", [, set] = useOptions("over_time", result), d = found<{ method: string }>(result, card), names = [...new Set(rows.map((r) => String(r.name)))], by = new Map<string, Row>();
  rows.forEach((r) => { const x = by.get(String(r.date)) ?? { date: r.date }; x[String(r.name)] = r.weight; by.set(String(r.date), x); });
  const methods = rowsOf(result, "jumps");
  return <Card result={result} card={card}>{() => <>
    {bt ? null : <select className="input sm pf-self" aria-label="Method" value={d?.method} onChange={(e) => set({ method: e.target.value })}>{methods.map((m) => <option key={String(m.key)} value={String(m.key)}>{String(m.method)}</option>)}</select>}
    <StackedArea data={[...by.values()]} keys={names} colors={shades(names)} normalize={false} format={(v) => pct(v, 0)} height={260} title="Weights" />
  </>}</Card>;
}
export const JumpsView = ({ rows, result }: ViewProps) => <Card result={result} card="over_time">{() => <BarList format={(v) => pct(v, 0)} bars={rows.map((r) => ({ label: String(r.method), value: Number(r.change), tone: r.key === found<{ method: string }>(result, "over_time")?.method ? "accent" as const : "muted" as const }))} />}</Card>;

export function EstimatesView({ rows, result, spec }: ViewProps) {
  const d = found<{ used: string; best: string; periods: number }>(result, "estimates"), best = rows.find((r) => r.key === d?.best);
  return <Card result={result} card="estimates">{() => d ? <>
    <Grid rows={rows} fields={spec?.fields} on={(r) => r.key === d.used} cols={["estimate", { key: "volatility", write: (v) => pct(v, 2) }, { key: "bias", write: (v, r) => <span data-bad={isNum(v) && (v < Number(r.low) || v > Number(r.high)) ? true : undefined} className="pf-verdict">{f2(v)}</span> }, { key: "change", write: (v) => pct(v, 1) }]} />
    <Say>{`${String(best?.estimate)} gave the calmest mix over ${d.periods} periods it had not seen. Real over forecast is right at 1.`}</Say>
  </> : null}</Card>;
}

type Best = { tried: number; complete: boolean; split: string; from: string; to: string; says: number; place: number; pool: number; usual_after: number };
export function BestMix({ rows, result, spec }: ViewProps) {
  const d = found<Best>(result, "best_mix"), act = useDo();
  const save = (r: Row) => { const refs = String(r.refs).split(","); void act.create({ ...EMPTY, name: String(r.mix).slice(0, 80), holdings: refs.map((ref) => ({ ref, weight: 1 / refs.length, target: 1 / refs.length, group: "", account: "" })) }); };
  return <Card result={result} card="best_mix">{() => d ? <>
    <Leads items={[[f2(rows[0]?.after), `Sharpe since ${day(d.split)}, ${f2(rows[0]?.before)} before`], [pct(d.place, 0), "Of all mixes did worse since than these", d.place > 0.6 ? "up" : undefined], [d.tried.toLocaleString("en-US"), d.complete ? "Mixes tried, all there are" : "Mixes tried"]]} />
    <Grid rows={rows} fields={spec?.fields} cols={[{ key: "mix", wide: true }, "before", "after", { key: "fall_before", write: (v) => pct(v, 0) }, { key: "fall_after", write: (v) => pct(v, 0) }, { key: "place", write: (v) => pct(v, 0) }, { key: "refs", label: " ", write: (_, r) => <button type="button" className="btn sm ghost" onClick={() => save(r)}>Save</button> }]} />
    <Say>{d.says > 0.3 ? "Mixes that did well before mostly did well after." : d.says > 0.1 ? "How a mix did before said a little about how it did after." : "How a mix did before said nothing about how it did after, so the best of the past is no guide here."}</Say>
  </> : null}</Card>;
}
export const MixPoints = ({ rows, result }: ViewProps) => <Card result={result} card="best_mix">{() => <XYPlot height={420} xLabel="Sharpe, years chosen on" yLabel="Sharpe, unseen years" formatX={f2} formatY={f2} diagonal groupColors={{ "": "var(--text-4)", Best: "var(--accent)" }} points={[...rows].sort((a, b) => String(a.picked).localeCompare(String(b.picked))).map((r) => ({ x: Number(r.before), y: Number(r.after), group: String(r.picked) }))} />}</Card>;

type Add = { size: number; sharpe: number; volatility: number; tried: number; both: number };
export function AddOne({ rows, result, spec }: ViewProps) {
  const d = found<Add>(result, "add");
  return <Card result={result} card="add">{() => d ? <>
    <Grid rows={rows} fields={spec?.fields} cols={["name", { key: "sharpe", tone: true, write: change }, { key: "first", write: change }, { key: "second", write: change }, { key: "volatility", write: (v) => pts(v) }, { key: "fall", write: (v) => pts(v) }, "correlation"]} />
    <Say>{`Each is added at ${pct(d.size, 0)}, taken evenly from what is held. ${d.both} of ${d.tried} helped in both halves of the past.`}</Say>
  </> : null}</Card>;
}

type Bet = { returns: string; earns: number; past: number; best: number; best_low: number; best_high: number; now: number; growth_now: number; growth_best: number; part: number; size: number; growth: number; volatility: number; edge: boolean };
export function BetSize({ rows, result }: ViewProps) {
  const d = found<Bet>(result, "bet");
  return <Card result={result} card="bet">{() => d ? <>
    <Leads items={[[`${(d.size * 100).toFixed(0)}%`, `Invested at ${pct(d.part, 0)} of the best size`], [pct(d.growth, 1), `Growth a year, now ${pct(d.growth_now, 1)}`], [`${(d.best_low * 100).toFixed(0)} to ${(d.best_high * 100).toFixed(0)}%`, "Where the best size could be"], [pct(d.volatility, 0), "Volatility at this size"]]} />
    <XYPlot height={260} points={[]} xLabel="Money in the mix" yLabel="Growth a year" formatX={(v) => pct(v, 0)} formatY={(v) => pct(v, 0)} refX={[{ x: d.now, label: Math.abs(d.size - d.now) > Number(rows.at(-1)?.size) / 7 ? "Now" : undefined, color: "var(--text-3)" }, { x: d.size, label: "This size", color: "var(--accent)" }]}
      band={rows.map((r) => ({ x: Number(r.size), lo: Number(r.low), hi: Number(r.high) }))} lines={[{ label: "Growth", color: "var(--s1)", width: 2, points: rows.map((r) => ({ x: Number(r.size), y: Number(r.growth) })) }]} />
    <Say>{`Assumes the mix earns ${pct(d.earns, 1)} a year; it made ${pct(d.past, 1)} in the past. ${d.size > 1.005 ? `At this size you borrow ${pct(d.size - 1, 0)} of your own money. ` : ""}Shaded: 8 of 10 redraws of its days.`}</Say>
  </> : null}</Card>;
}
