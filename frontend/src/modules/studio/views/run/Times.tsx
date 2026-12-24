"use client";

import { Bars } from "@/charts/Bars";
import { diverging } from "@/charts/core";
import { TimeSeries } from "@/charts/TimeSeries";
import { XYPlot } from "@/charts/XYPlot";
import { minMax } from "../../build/devStats";
import { isNum, pct } from "@/modules/research/format";
import type { ViewProps } from "@/modules/research/outputs/types";
import { metaOf } from "../../types";
import { Answer, Leads, cash, f2, found, n, share, signed, table, tone, whole, type Rows } from "./answer";

const nameOf = (result: ViewProps["result"]) => metaOf(result).benchmark ?? "Benchmark";

function Spark({ rows, bench }: { rows: Rows; bench: boolean }) {
  const all = rows.flatMap((r) => [n(r.strategy), ...(bench ? [n(r.benchmark)] : [])]).filter(isNum), [lo, hi] = minMax([...all, 1]), days = Math.max(1, n(rows.at(-1)?.day)), y = (v: number) => 62 - ((v - lo) / (hi - lo || 1)) * 60, path = (k: string) => rows.map((r, i) => `${i ? "L" : "M"}${((n(r.day) / days) * 200).toFixed(1)},${y(n(r[k])).toFixed(1)}`).join("");
  return <svg viewBox="0 0 200 64" preserveAspectRatio="none" aria-hidden="true"><line x1="0" x2="200" y1={y(1)} y2={y(1)} stroke="var(--line-2)" vectorEffect="non-scaling-stroke" />{bench ? <path d={path("benchmark")} fill="none" stroke="var(--text-4)" strokeWidth="1.3" vectorEffect="non-scaling-stroke" /> : null}<path d={path("strategy")} fill="none" stroke="var(--accent)" strokeWidth="1.8" vectorEffect="non-scaling-stroke" /></svg>;
}
/** Named stretches and the reader's own, each as a small chart beside the benchmark. */
export function Stretches({ result }: ViewProps) {
  return <Answer result={result} height={300}>{() => {
    const rows = table(result, "stretches"), lines = table(result, "stretch_lines"), bench = rows.some((r) => isNum(r.benchmark)), name = nameOf(result);
    return <div className="as-many">{rows.map((r) => <figure key={`${String(r.period)}${String(r.from)}`} title={`${String(r.from)} to ${String(r.to)}`}><figcaption>{String(r.period)}<span>{String(r.from).slice(0, 7)}</span></figcaption><Spark rows={lines.filter((x) => x.period === r.period)} bench={bench} />
      <dl><div><dt style={{ ["--k" as string]: "var(--accent)" }}>Strategy</dt><dd data-tone={tone(r.strategy)}>{signed(r.strategy, 1)}</dd></div>{bench ? <div><dt style={{ ["--k" as string]: "var(--text-4)" }}>{name}</dt><dd data-tone={tone(r.benchmark)}>{signed(r.benchmark, 1)}</dd></div> : null}</dl></figure>)}</div>;
  }}</Answer>;
}
export function StretchTable({ result }: ViewProps) {
  return <Answer result={result}>{() => <div className="rs-scroll"><table className="ch-rows"><thead><tr><th scope="col">Period</th><th scope="col">From</th><th scope="col">To</th><th scope="col">Strategy</th><th scope="col">{nameOf(result)}</th><th scope="col">Worst fall</th><th scope="col">{nameOf(result)}</th><th scope="col">Invested</th><th scope="col">Days to win back</th></tr></thead>
    <tbody>{table(result, "stretches").map((r) => <tr key={`${String(r.period)}${String(r.from)}`}><th scope="row">{String(r.period)}</th><td>{String(r.from)}</td><td>{String(r.to)}</td><td data-tone={tone(r.strategy)}>{signed(r.strategy, 1)}</td><td>{signed(r.benchmark, 1)}</td><td>{share(r.max_drawdown, 1)}</td><td>{share(r.benchmark_fall, 1)}</td><td>{share(r.invested, 0)}</td><td>{isNum(r.days_back) ? whole(r.days_back) : "not yet"}</td></tr>)}</tbody></table></div>}</Answer>;
}

/** The strategy's days split by a condition on the market. */
export function WhenTrue({ result }: ViewProps) {
  return <Answer result={result}>{() => {
    const rows = table(result, "when_true"), d = found<{ truth: boolean; formula: string; symbol: string }>(result, "when")!, line = table(result, "when_line");
    return (
      <div className="ch-split"><TimeSeries height={230} data={d.truth ? line.map((r) => ({ ...r, state: r.on === null ? null : r.on ? "True" : "False" })) : line} format={cash} series={[{ key: "strategy", label: "Net", color: "var(--accent)", width: 2 }, ...(d.truth ? [] : [{ key: "on", label: d.formula, color: "var(--text-3)", left: true, width: 1.2, format: (v: number) => v.toPrecision(3) }])]} ribbon={d.truth ? { key: "state", label: d.formula, colors: { True: "var(--up)", False: "var(--down)" } } : undefined} />
        <div className="rs-scroll"><table className="ch-rows"><thead><tr><th scope="col">{d.truth ? "It is" : "It reads"}</th><th scope="col">Of all days</th><th scope="col">Return a year</th><th scope="col">Sharpe</th><th scope="col">Volatility</th><th scope="col">Of the growth</th></tr></thead><tbody>{rows.map((r) => <tr key={String(r.when)}><th scope="row">{String(r.when)}</th><td>{share(r.share_of_days, 0)}</td><td data-tone={tone(r.annual_return)}>{signed(r.annual_return, 1)}</td><td>{f2(r.sharpe)}</td><td>{share(r.volatility, 0)}</td><td>{share(r.share_of_profit, 0)}</td></tr>)}</tbody></table></div></div>
    );
  }}</Answer>;
}

/** The average day by its place in the calendar. */
export function CalendarDays({ result }: ViewProps) {
  return <Answer result={result}>{() => { const rows = table(result, "calendar_days"); return <Bars height={250} yLabel="Average day" format={(v) => pct(v, 2)} valueLabels={rows.length <= 12} rangeLabel="19 times in 20" bars={rows.map((r) => ({ label: String(r.when), value: n(r.average), lo: isNum(r.low) ? r.low : null, hi: isNum(r.high) ? r.high : null, detail: [["Days", whole(r.days)], ["Up", share(r.hit_rate, 0)], ["Together", signed(r.total, 0)], ...(isNum(r.benchmark) ? [[nameOf(result), pct(r.benchmark, 2)] as [string, string]] : [])] }))} />; }}</Answer>;
}

/** Each year of the run in one table, coloured by return. */
export function Years({ rows, result }: ViewProps) {
  const most = Math.max(...rows.flatMap((r) => [Math.abs(n(r.return)), Math.abs(n(r.benchmark))]).filter(isNum), 1e-9), bench = rows.some((r) => isNum(r.benchmark)), heat = (v: unknown) => (isNum(v) ? <span className="as-heat" style={{ background: diverging(v / most) }}>{signed(v, 1)}</span> : "–");
  return (
    <div className="rs-scroll"><table className="ch-rows as-year"><thead><tr><th scope="col">Year</th><th scope="col">Return</th>{bench ? <><th scope="col">{nameOf(result)}</th><th scope="col">Ahead</th></> : null}<th scope="col">Sharpe</th><th scope="col">Worst fall</th><th scope="col">Trades</th><th scope="col">Won</th><th scope="col">Invested</th><th scope="col">Turnover</th><th scope="col">Costs</th></tr></thead>
      <tbody>{rows.map((r) => <tr key={String(r.year)}><th scope="row">{String(r.year)}</th><td>{heat(r.return)}</td>{bench ? <><td>{heat(r.benchmark)}</td><td data-tone={tone(n(r.return) - n(r.benchmark))}>{signed(n(r.return) - n(r.benchmark), 1)}</td></> : null}<td>{f2(r.sharpe)}</td><td>{share(r.max_drawdown, 1)}</td><td>{whole(r.trades)}</td><td>{share(r.win_rate, 0)}</td><td>{share(r.invested, 0)}</td><td>{isNum(r.turnover) ? `${r.turnover.toFixed(1)}×` : "–"}</td><td>{cash(r.costs)}</td></tr>)}</tbody></table></div>
  );
}

/** A straight line through the months on one side of zero. */
function fit(points: { x: number; y: number }[]) {
  if (points.length < 4) return null;
  const mx = points.reduce((a, p) => a + p.x, 0) / points.length, my = points.reduce((a, p) => a + p.y, 0) / points.length, xx = points.reduce((a, p) => a + (p.x - mx) ** 2, 0);
  const b = xx > 0 ? points.reduce((a, p) => a + (p.x - mx) * (p.y - my), 0) / xx : 0;
  return { b, a: my - b * mx };
}
/** The strategy's months against the benchmark's, with its share of the market in months up and months down. */
export function MonthsAgainst({ rows, result }: ViewProps) {
  const points = rows.map((r) => ({ x: n(r.benchmark), y: n(r.strategy), label: String(r.month) })).filter((p) => isNum(p.x) && isNum(p.y)), up = fit(points.filter((p) => p.x > 0)), down = fit(points.filter((p) => p.x < 0)), [lo, hi] = minMax(points.map((p) => p.x)), name = nameOf(result), at = (f: { a: number; b: number }, x: number) => ({ x, y: f.a + f.b * x });
  if (points.length < 12) return <p className="chart-empty">Fewer than 12 months to compare.</p>;
  return (
    <div className="ch-split"><XYPlot height={300} points={points} diagonal xLabel={name} yLabel="Strategy" formatX={(v) => pct(v, 0)} formatY={(v) => pct(v, 0)} refX={[{ x: 0 }]} refY={[{ y: 0 }]} lines={[...(up ? [{ label: "Months up", color: "var(--up)", points: [at(up, 0), at(up, hi)] }] : []), ...(down ? [{ label: "Months down", color: "var(--down)", points: [at(down, lo), at(down, 0)] }] : [])]} />
      <Leads items={[up ? [up.b.toFixed(2), `beta when ${name} rises`] : null, down ? [down.b.toFixed(2), `beta when ${name} falls`] : null, [pct(points.filter((p) => p.y > p.x).length / points.length, 0), "of months ahead"], [pct(points.filter((p) => p.x < 0 && p.y > 0).length / Math.max(1, points.filter((p) => p.x < 0).length), 0), `of its down months made money`]]} /></div>
  );
}
