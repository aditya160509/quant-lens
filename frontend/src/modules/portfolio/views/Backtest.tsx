"use client";

import { Streams } from "./Streams";
import { Bars } from "@/charts/Bars";
import { Forest } from "@/charts/Forest";
import { Heatmap } from "@/charts/Heatmap";
import { TimeSeries } from "@/charts/TimeSeries";
import { XYPlot } from "@/charts/XYPlot";
import { isNum } from "@/modules/research/format";
import type { ViewProps } from "@/modules/research/outputs/types";
import { useOptions } from "../card";
import { Amount, Card, day, dollars, f2, found, Grid, Leads, odds, pct, Pick, pts, Say, signed, type Row } from "./parts";

type Result = { from: string; to: string; years: number; benchmark: string; targets: boolean; names: { beside: string | null }; estimated: number };
export function BacktestLine({ rows, result }: ViewProps) {
  const d = found<Result>(result, "result"), last = rows.at(-1);
  return <Card result={result} card="result">{() => d && last ? <TimeSeries data={rows} height={320} log format={(v) => `${v.toFixed(2)}×`} directLabels
    series={[{ key: "benchmark", label: d.benchmark, color: "var(--text-3)" }, { key: "equal", label: "Equal weight", color: "var(--s2)" }, ...(d.names.beside ? [{ key: "beside", label: d.names.beside, color: "var(--s3)" }] : []), { key: "portfolio", label: "Portfolio", color: "var(--s1)", width: 2 }]} /> : null}</Card>;
}
const FIGURES = [{ key: "yearly", write: (v: unknown) => pct(v, 1) }, { key: "volatility", write: (v: unknown) => pct(v, 1) }, "sharpe", { key: "fall", write: (v: unknown) => pct(v, 0) }];
const TRADED = [{ key: "turnover", write: (v: unknown) => (isNum(v) ? pct(v, 0) : "") }, { key: "trades", write: (v: unknown) => (isNum(v) ? v.toFixed(1) : "") }, { key: "cost", write: (v: unknown) => (isNum(v) ? pct(v, 2) : "") }];
export const StatsView = ({ rows, result, spec }: ViewProps) => <Card result={result} card="result">{() => <Grid rows={rows} fields={spec?.fields} on={(r) => r.key === "portfolio"} cols={["name", ...FIGURES, { key: "worst_year", write: (v) => signed(v, 0) }, TRADED[0], TRADED[2]]} />}</Card>;

type Verdict = { tries: number; sure: number | null; years: number; sharpe: number };
export function VerdictView({ rows, result }: ViewProps) {
  const d = found<Verdict>(result, "verdict");
  return <Card result={result} card="verdict">{() => d ? <>
    <Forest format={(v) => pts(v / 100)} refLabel="The same" rows={rows.map((r) => ({ label: String(r.against), estimate: Number(r.apart) * 100, lo: Number(r.low) * 100, hi: Number(r.high) * 100, tone: r.verdict === "Better" ? "up" : r.verdict === "Worse" ? "down" : "muted" }))} />
    <ul className="pf-lines">{rows.map((r) => <li key={String(r.against)}><b>{`${r.verdict === "Better" ? "Better than" : r.verdict === "Worse" ? "Worse than" : r.verdict === "The same" ? "The same as" : "Not proven against"} ${String(r.against).replace("Equal weight", "equal weight")}`}</b>
      <span>{r.verdict === "The same" ? "Every day matches." : `${odds(r.luck)} chance of a gap this size by luck${r.verdict === "Not proven" && isNum(r.years_needed) ? r.years_needed < 300 ? `; about ${Math.ceil(r.years_needed)} years would settle it, there are ${d.years.toFixed(0)}` : "; no length of record would settle it" : ""}.`}</span></li>)}</ul>
    <Say>Compared at the same risk: the calmer one is scaled up.</Say>
    {isNum(d.sure) ? <Say>{d.tries > 1 ? `${odds(d.sure)} sure that its Sharpe ratio of ${f2(d.sharpe)} is more than the best of ${d.tries} tries would show by luck.` : `${odds(d.sure)} sure that its Sharpe ratio of ${f2(d.sharpe)} is really above zero.`}</Say> : null}
  </> : null}</Card>;
}

export function RulesView({ rows, result, spec }: ViewProps) {
  const d = found<{ spread: number; best: string }>(result, "rules");
  return <Card result={result} card="rules">{() => d ? <>
    <Grid rows={rows} fields={spec?.fields} on={(r) => r.used === true} cols={["rule", ...FIGURES, ...TRADED, { key: "apart", tone: true, write: (v) => pts(v) }]} />
    <Say>{`The rules differ by ${(d.spread * 100).toFixed(1)} points a year. ${d.best} had the best Sharpe ratio.`}</Say>
  </> : null}</Card>;
}

type Timing = { spread: number; low: number; high: number; used: number; place: number; days: number; money: number };
export function TimingView({ rows, result }: ViewProps) {
  const d = found<Timing>(result, "timing");
  return <Card result={result} card="timing">{() => d ? <>
    <Leads items={[[`${(d.spread * 100).toFixed(1)} points`, "A year between the luckiest and unluckiest day"], [`${pct(d.low, 1)} to ${pct(d.high, 1)}`, "Return a year"]]} />
    <Bars height={200} signed={false} hideLabels valueLabels={false} limits={[Math.max(0, d.low - (d.high - d.low)), null]} format={(v) => pct(v, 1)} bars={rows.map((r) => ({ label: `${String(r.offset)} days after the period ends`, value: Number(r.yearly), color: r.offset === 0 ? "var(--accent)" : "var(--ctl)" }))} />
  </> : null}</Card>;
}

export function StartEnd({ rows, result }: ViewProps) {
  const [o, set] = useOptions("start_end", result), d = found<{ above: number; best: number; worst: number; stretches: number; show: string }>(result, "start_end");
  const from = [...new Set(rows.map((r) => Number(r.from)))], to = [...new Set(rows.map((r) => Number(r.to)))].sort((a, b) => a - b), at = new Map(rows.map((r) => [`${r.from}|${r.to}`, Number(r.yearly)]));
  return <Card result={result} card="start_end">{() => d ? <>
    <div className="pf-top"><Leads items={[[pct(d.above, 0), d.show === "own" ? "Of stretches made money" : "Of stretches were ahead"], [pts(d.worst), "Worst, points a year"], [pts(d.best), "Best"]]} /><Pick label="Show" value={String(o.show)} options={[["own", "Return"], ["benchmark", "Above benchmark"], ["equal", "Above equal weight"]]} onChange={(show) => set({ show })} /></div>
    <Heatmap rows={from.map(String)} cols={to.map(String)} values={from.map((a) => to.map((b) => at.get(`${a}|${b}`) ?? null))} format={(v) => (v * 100).toFixed(0)} rowTitle="From" colTitle="To the end of" />
  </> : null}</Card>;
}

type Costs = { used: number; per_10: number; gone_equal: number | null; gone_benchmark: number | null; ahead_equal: boolean; ahead_benchmark: boolean; benchmark: string };
export function CostsView({ rows, result }: ViewProps) {
  const d = found<Costs>(result, "costs"), bps = (v: number | null, name: string, ahead: boolean) => (!ahead ? `It is behind ${name} at any cost.` : v === null ? `Costs do not undo its lead on ${name}.` : `Its lead on ${name} is gone at ${v > 500 ? "more than 500" : Math.round(v)} bps.`);
  return <Card result={result} card="costs">{() => d ? <>
    <XYPlot points={[]} height={230} xLabel="Cost of a trade, bps" yLabel="Return a year" formatX={(v) => v.toFixed(0)} formatY={(v) => pct(v, 1)} refX={[{ x: d.used, label: "Used" }]} lines={[{ label: "Portfolio", color: "var(--s1)", width: 2, points: rows.map((r) => ({ x: Number(r.cost), y: Number(r.portfolio) })) }, { label: "Equal weight", color: "var(--s2)", points: rows.map((r) => ({ x: Number(r.cost), y: Number(r.portfolio) - Number(r.apart) })) }]} />
    <Say>{`${bps(d.gone_equal, "equal weight", d.ahead_equal)} ${bps(d.gone_benchmark, d.benchmark, d.ahead_benchmark)}`}</Say>
  </> : null}</Card>;
}

export function TaxView({ rows, result, spec }: ViewProps) {
  const d = found<{ least: { rule: string; drag: number } }>(result, "after_tax");
  return <Card result={result} card="after_tax">{() => d ? <>
    <Grid rows={rows} fields={spec?.fields} on={(r) => r.rule === "This backtest"} cols={["rule", { key: "before", write: (v) => pct(v, 1) }, { key: "after", write: (v) => pct(v, 1) }, { key: "sold", write: (v) => pct(v, 1) }, { key: "drag", write: (v) => pts(-Number(v)) }, "paid"]} />
    <Say>{`An estimate at the rates in this card's settings, on price gains. Of the rules that trade, “${d.least.rule}” loses the least to tax: ${(d.least.drag * 100).toFixed(1)} points a year.`}</Say>
  </> : null}</Card>;
}

type Money = { end: number; paid: number; benchmark_end: number; benchmark: string; rate: number | null; ran_out: string | null; monthly: number };
export function MoneyView({ rows, result }: ViewProps) {
  const [o, set] = useOptions("money", result), d = found<Money>(result, "money");
  return <Card result={result} card="money">{() => d ? <>
    <div className="pf-row"><Amount label="Start with" value={Number(o.start)} onChange={(start) => set({ start })} /><Amount label="Each month" value={Number(o.monthly)} least={-1e6} onChange={(monthly) => set({ monthly })} /></div>
    <Streams value={o.streams} onChange={(streams) => set({ streams })} />
    <Leads items={[[dollars(d.end), d.ran_out ? `Ran out on ${day(d.ran_out)}` : "At the end", d.ran_out ? "down" : undefined], [dollars(d.paid), "Put in, less taken out"], [dollars(d.benchmark_end), `In ${d.benchmark}`], [signed(d.rate, 1), "A year on that money"]]} />
    <TimeSeries data={rows} height={240} format={dollars} directLabels series={[{ key: "paid", label: "Put in", color: "var(--text-4)", dash: true }, { key: "benchmark", label: d.benchmark, color: "var(--text-3)" }, { key: "portfolio", label: "Portfolio", color: "var(--s1)", width: 2 }]} />
  </> : null}</Card>;
}

export const SwitchesView = ({ rows, result, spec }: ViewProps) => <Card result={result} card="switches">{() => <Grid rows={rows} fields={spec?.fields} on={(r) => r.rule === "The plain mix"} cols={[{ key: "rule", wide: true }, ...FIGURES, { key: "cost", write: (v) => pct(v, 2) }, { key: "apart", tone: true, write: (v) => pts(v) }, { key: "luck", write: (v) => (isNum(v) ? odds(v) : "") }, { key: "verdict", write: (v) => (v ? <span className="pf-verdict">{String(v)}</span> : "") }]} />}</Card>;
export function SwitchLines({ rows, result }: ViewProps) {
  const names = [...new Set(rows.map((r) => String(r.rule)))], by = new Map<string, Row>(), colors = ["var(--text-3)", "var(--s1)", "var(--s2)", "var(--s3)", "var(--s4)"];
  rows.forEach((r) => { const x = by.get(String(r.date)) ?? { date: r.date }; x[String(r.rule)] = r.value; by.set(String(r.date), x); });
  return <Card result={result} card="switches">{() => <TimeSeries data={[...by.values()]} height={260} log legend format={(v) => `${v.toFixed(2)}×`} series={names.map((k, i) => ({ key: k, label: k, color: colors[i % 5] }))} />}</Card>;
}
