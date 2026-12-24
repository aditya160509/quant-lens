"use client";

import { useMemo, type ReactNode } from "react";
import { Bars } from "@/charts/Bars";
import { Distribution } from "@/charts/Distribution";
import { Dumbbell } from "@/charts/Dumbbell";
import { Forest } from "@/charts/Forest";
import { Heatmap } from "@/charts/Heatmap";
import { Spread } from "@/charts/Spread";
import { TimeSeries } from "@/charts/TimeSeries";
import { XYPlot } from "@/charts/XYPlot";
import { Th, useSort } from "@/kit/useSort";
import { isNum, pct } from "@/modules/research/format";
import type { ViewProps } from "@/modules/research/outputs/types";
import { Skipped } from "../BacktestViews";
import { Mark } from "./Mark";
import { Missing, Say } from "./Say";
import { f2, nums, tab, testOf, vmeta, type Row } from "./shared";
import "../run/run.css";
import "../sweep/choice.css";
import "./validate.css";

const times = (v: number) => `${v.toFixed(2)}×`, gap = (v: number) => pct(v, Math.abs(v) < 0.1 ? 1 : 0);
const Part = ({ title, children }: { title: string; children: ReactNode }) => <section className="rs va-part"><h4>{title}</h4>{children}</section>;
const some = (n: number, what: string) => `${n.toLocaleString("en-US")} ${what}${n === 1 ? "" : "s"}`;
const cap = (s: string) => s.replace(/^./, (c) => c.toUpperCase());

/** Every run on altered prices, against the result as tested. */
export function Altered({ result }: ViewProps) {
  const v = nums(tab(result, "noise_runs"), "value"), t = testOf(result, "noise");
  if (v.length < 4) return <Missing result={result} test="noise" />;
  return <div className="rs"><Say result={result} test="noise" /><Distribution values={v} observed={vmeta(result).noise?.level ?? null} tail="left" xLabel="Result on altered prices" observedLabel="As tested" height={210} />{isNum(t?.above) && t!.above! > 0.9 ? <span className="bd-meta">Better than {pct(t!.above!, 0)} of the altered runs, so it owes something to the exact prices</span> : null}</div>;
}
export function Redrawn({ result }: ViewProps) {
  const v = nums(tab(result, "redrawn_runs"), "value");
  if (v.length < 4) return <Missing result={result} test="redrawn" />;
  return <div className="rs"><Say result={result} test="redrawn" /><Distribution own values={v} observed={0} tail="left" xLabel="Return in another past" observedLabel="Nothing made" format={(x) => pct(x, 0)} height={210} /></div>;
}
/** How far the altered runs drift from the tested account: the two lines lie on each other, their distance does not. */
const Drift = ({ rows, result, test }: Pick<ViewProps, "rows" | "result"> & { test: string }) => (rows.length < 2 ? <Missing result={result} test={test} /> : <div className="rs"><Say result={result} test={test} /><TimeSeries data={rows} band={{ lo: "low_gap", hi: "high_gap", label: "Nine runs in ten" }} series={[{ key: "middle_gap", label: "Middle run", color: "var(--accent)", width: 2 }]} refLines={[{ y: 0, dash: false, color: "var(--line-3)" }]} yLabel="Against the test" height={230} format={gap} /></div>);
export const AlteredDrift = ({ result }: ViewProps) => <Drift rows={(result.charts.noise ?? []) as Row[]} result={result} test="noise" />;
export const RedrawnPaths = ({ result }: ViewProps) => { const rows = (result.charts.redrawn ?? []) as Row[]; return rows.length < 2 ? <Missing result={result} test="redrawn" /> : <div className="rs"><Say result={result} test="redrawn" /><TimeSeries data={rows} log band={{ lo: "p5", hi: "p95", label: "Nine runs in ten" }} series={[{ key: "original", label: "As tested", color: "var(--accent)", width: 2 }, { key: "p50", label: "Middle run", color: "var(--text-3)", width: 1.4 }]} height={230} format={times} /></div>; };

/** Each setting moved on its own, with everything else as set. */
export function Sensitivity({ result }: ViewProps) {
  const rows = tab(result, "sensitivity"), names = useMemo(() => [...new Set(rows.map((r) => String(r.parameter)))], [rows]);
  if (!rows.length) return <Skipped reason="there is no number to move" />;
  const all = nums(rows, "result"), lo = Math.min(0, ...all), hi = Math.max(0, ...all), pad = (hi - lo || 1) * 0.08;
  return <div className="rs"><Say result={result} test="nudge" /><div className="va-small">{names.map((n) => { const mine = rows.filter((r) => r.parameter === n), now = mine.find((r) => r.move === 0); return <Part key={n} title={n}><XYPlot points={[]} height={170} lines={[{ label: "Result", color: "var(--accent)", points: mine.map((r) => ({ x: r.value as number, y: r.result as number })) }]} refX={now ? [{ x: now.value as number, label: "As set", color: "var(--text-3)" }] : []} refY={[{ y: 0, color: "var(--line-3)" }]} limits={[lo - pad, hi + pad]} xLabel="" yLabel="" formatX={(v) => String(Number(v.toPrecision(3)))} formatY={f2} /></Part>; })}</div></div>;
}
/** Two settings moved together. A lone bright cell is luck; a bright area is not. */
export function PairMap({ result }: ViewProps) {
  const rows = tab(result, "pair"), p = vmeta(result).pair;
  if (!rows.length || !p) return <Skipped reason="needs two numbers to move" />;
  const xs = [...new Set(rows.map((r) => r[p.x] as number))].sort((a, b) => a - b), ys = [...new Set(rows.map((r) => r[p.y] as number))].sort((a, b) => b - a), at = new Map(rows.map((r) => [`${r[p.x]}|${r[p.y]}`, r])), show = (v: number) => String(Number(v.toPrecision(4)));
  return <div className="rs"><Say result={result} test="nudge" /><Heatmap rows={ys.map(show)} cols={xs.map(show)} values={ys.map((y) => xs.map((x) => (at.get(`${x}|${y}`)?.result as number) ?? null))} rowTitle={p.y} colTitle={p.x} format={f2} outline={(r, c) => { const cell = at.get(`${xs[c]}|${ys[r]}`); return cell?.x_move === 0 && cell?.y_move === 0; }} /></div>;
}
export function Nudged({ result }: ViewProps) {
  const v = nums(tab(result, "nudge"), "value"), now = tab(result, "sensitivity").find((r) => r.move === 0)?.result as number | undefined;
  if (v.length < 4) return <Missing result={result} test="nudge" />;
  return <div className="rs"><Say result={result} test="nudge" /><Distribution values={v} observed={now ?? null} tail="left" xLabel="Result with every setting moved a little" observedLabel="As set" height={230} /></div>;
}
export function Combinations({ result }: ViewProps) {
  const v = nums(tab(result, "parameters"), "skill"), now = vmeta(result).edge.skill_sharpe;
  if (v.length < 2) return <Missing result={result} test="parameters" />;
  return <div className="rs"><Say result={result} test="parameters" /><Bars bars={[...v].sort((a, b) => b - a).map((x, i) => ({ label: String(i + 1), value: x, color: x > 0 ? "var(--accent)" : "var(--text-4)" }))} refLines={[{ y: now, label: "Yours", color: "var(--text-2)" }]} hideLabels valueLabels={false} format={f2} yLabel="Skill Sharpe, best first" height={240} /></div>;
}

/** What it costs, how much more it could bear, and every way the fills could differ. */
export function Execution({ rows, result }: ViewProps) {
  const sweep = tab(result, "cost_sweep"), c = vmeta(result).costs, base = rows[0]?.result as number | undefined;
  if (!sweep.length) return <Missing result={result} test="costs" />;
  return (
    <div className="ch-split va-even">
      <Part title="Costs"><Say result={result} test="costs" />
        <XYPlot points={[]} lines={[{ points: sweep.filter((r) => (r.multiple as number) > 0).map((r) => ({ x: r.multiple as number, y: r.result as number })), label: "Result", color: "var(--accent)" }]} logX xLabel="Times the costs" yLabel="Result" refY={[{ y: 0, color: "var(--line-3)" }]} refX={[{ x: 1, label: "Now", color: "var(--text-3)" }, ...(c?.break_even ? [{ x: c.break_even, label: `Gone at ${c.break_even}×`, color: "var(--down)" }] : [])]} height={220} formatX={(v) => ([1, 2, 5, 10, 20, 50].includes(v) ? `${v}×` : "")} formatY={f2} />
        {c ? <dl className="rs-tiles"><div><dt>Costs a year</dt><dd className="num">{pct(c.a_year, c.a_year < 0.01 ? 2 : 1)}</dd></div><div><dt>It can bear</dt><dd className="num">{c.break_even === null ? `Over ${c.tested_to}×` : `${c.break_even}×`}</dd></div><div><dt>That is a year</dt><dd className="num">{c.break_even === null ? `Over ${pct(c.a_year * c.tested_to, 1)}` : pct(c.a_year * c.break_even, 1)}</dd></div></dl> : null}</Part>
      <Part title="Fills"><Say result={result} test="delay" /><Say result={result} test="fills" />
        <Forest refX={base ?? 0} refLabel="As tested" format={f2} rows={rows.slice(1).map((r) => ({ label: String(r.case), estimate: r.result as number, lo: isNum(r.low) ? r.low : null, hi: isNum(r.high) ? r.high : null, tone: (r.result as number) <= 0 ? "down" as const : "accent" as const }))} /></Part>
    </div>
  );
}

/** The trade list put through chance: order and choice, exits moved, stops moved, wins taken away. */
export function TradeLuck({ result }: ViewProps) {
  const exits = nums(tab(result, "exits"), "average_trade"), stops = nums(tab(result, "stops"), "value"), w = vmeta(result).fewer_wins, mc = tab(result, "mc_runs"), was = vmeta(result).exits?.was;
  if (!exits.length && !mc.length) return <Missing result={result} test="exits" />;
  const ways = [...new Set(mc.map((r) => String(r.method)))], one = (key: string) => ways.map((m) => ({ label: m, values: nums(mc.filter((r) => r.method === m), key) }));
  return (
    <div className="va-parts">
      {mc.length ? <Part title="Worst fall"><Spread kind="violin" groups={one("worst_fall")} format={(v) => pct(v, 0)} colors={Object.fromEntries(ways.map((m) => [m, "var(--accent)"]))} /></Part> : null}
      {mc.length ? <Part title="Return"><Spread kind="violin" groups={one("return")} format={(v) => pct(v, 0)} colors={Object.fromEntries(ways.map((m) => [m, "var(--accent)"]))} /></Part> : null}
      {exits.length ? <Part title="Exits moved"><Say result={result} test="exits" /><Distribution values={exits} observed={was ?? null} tail="left" xLabel="Average trade" observedLabel="Yours" format={gap} height={180} /></Part> : null}
      {stops.length ? <Part title="Stops and targets moved"><Say result={result} test="stops" /><Distribution own values={stops} observed={0} tail="left" xLabel="Result" observedLabel="None" height={180} /></Part> : null}
      {w ? <Part title="Fewer wins"><p className="va-say">Wins {pct(w.win_rate, 0)} of trades; nothing is left at {pct(w.break_even, 0)}</p><XYPlot points={[]} height={180} lines={[{ label: "Middle return", color: "var(--accent)", points: w.rows.map((r) => ({ x: r.win_rate, y: r.median })) }, { label: "Near worst", color: "var(--text-4)", points: w.rows.map((r) => ({ x: r.win_rate, y: r.p5 })) }]} refY={[{ y: 0, color: "var(--line-3)" }]} xLabel="Trades won" yLabel="Return" formatX={(v) => pct(v, 0)} formatY={(v) => pct(v, 0)} /></Part> : null}
    </div>
  );
}

export function States({ rows, result }: ViewProps) {
  const [sorted, sort] = useSort(rows, { regime: (r) => String(r.regime), days: (r) => r.days as number, total_return: (r) => r.total_return as number, sharpe: (r) => r.sharpe as number, skill: (r) => r.skill as number });
  if (!rows.length) return <Missing result={result} test="regimes" />;
  const most = Math.max(0.01, ...rows.map((r) => Math.abs((r.skill as number) ?? 0)));
  return <div className="rs"><Say result={result} test="regimes" /><div className="rs-scroll"><table className="ch-rows"><thead><tr><Th s={sort} k="regime">Market</Th><Th s={sort} k="days">Days</Th><Th s={sort} k="total_return">Return</Th><Th s={sort} k="sharpe">Sharpe</Th><Th s={sort} k="skill">Skill</Th><th /></tr></thead><tbody>{sorted.map((r) => <tr key={String(r.regime)}><th scope="row">{cap(String(r.regime))}</th><td>{(r.days as number).toLocaleString("en-US")}</td><td>{pct(r.total_return as number, 0)}</td><td>{f2(r.sharpe as number)}</td><td>{f2(r.skill as number)}</td><td className="va-pm"><i data-neg={(r.skill as number) < 0 || undefined} style={{ ["--w" as string]: `${(Math.abs((r.skill as number) ?? 0) / most) * 50}%` }} /></td></tr>)}</tbody></table></div></div>;
}

/** The account around each shock, against the same days as tested. */
export function Shocks({ rows, result }: ViewProps) {
  const lines = (result.charts.shock_lines ?? []) as Row[];
  if (!rows.length) return <Skipped reason="not run" />;
  return <div className="va-small" data-wide>{rows.map((r) => { const mine = lines.filter((l) => l.shock === r.shock), worst = r.worst as number; return (
    <Part key={String(r.shock)} title={String(r.shock)}><p className="va-say">{worst < 0 ? <>Down {pct(Math.abs(worst), 1)}, {r.days_back === null ? "not won back" : r.days_back === 0 ? "won back at once" : `back in ${some(r.days_back as number, "day")}`}</> : "No loss"}</p>
      {mine.length > 1 ? <TimeSeries data={mine} height={150} legend={false} format={times} markers={[{ date: String(r.on), label: "Shock" }]} series={[{ key: "shocked", label: "With the shock", color: "var(--accent)", width: 2 }, { key: "tested", label: "As tested", color: "var(--text-4)", width: 1.3 }]} /> : null}</Part>); })}</div>;
}
export function Starts({ rows }: ViewProps) {
  if (rows.length < 2) return <Skipped reason="the history is too short" />;
  return <Bars bars={rows.map((r) => ({ label: r.months_later ? `+${r.months_later} months` : "As tested", value: (r.sharpe as number) ?? 0, color: r.months_later ? "var(--text-4)" : "var(--accent)", detail: [["From", String(r.start)], ["Return", pct(r.total_return as number, 0)]] }))} format={f2} yLabel="Sharpe" height={230} />;
}

/** Halves of the names, the next names by size, and the reader's own markets. */
export function Elsewhere({ result }: ViewProps) {
  const halves = tab(result, "unseen"), rel = tab(result, "related")[0], mine = tab(result, "other_markets"), splits = [...new Set(halves.map((r) => r.split as number))], one = (s: number, h: string) => (halves.find((r) => r.split === s && r.half === h)?.result as number) ?? null;
  const other: [string, string, number | null, number | null][] = [...(rel ? [[`Next ${rel.names} by size`, `${rel.first} to ${rel.last}`, rel.sharpe as number, rel.total_return as number] as [string, string, number, number]] : []), ...mine.map((r) => [String(r.name), r.reason ? String(r.reason) : `${r.names} names`, (r.sharpe as number) ?? null, (r.total_return as number) ?? null] as [string, string, number | null, number | null])];
  if (!halves.length && !other.length) return <Missing result={result} test="unseen" />;
  return <div className="rs"><Say result={result} test="unseen" />{splits.length ? <Dumbbell shared aLabel="Weaker" bLabel="Stronger" rows={splits.slice(0, 8).map((s) => { const a = one(s, "A"), b = one(s, "B"); return { label: `Split ${s}`, a: a === null || b === null ? null : Math.min(a, b), b: a === null || b === null ? null : Math.max(a, b), format: f2, neutral: true }; })} /> : null}
    {other.length ? <table className="ch-rows"><thead><tr><th scope="col">Other names</th><th scope="col">Sharpe</th><th scope="col">Return</th></tr></thead><tbody>{other.map(([a, b, c, d]) => <tr key={a} title={b}><th scope="row">{a}</th><td data-tone={isNum(c) && c < 0 ? "down" : undefined}>{c === null ? "–" : f2(c)}</td><td data-tone={isNum(d) && d < 0 ? "down" : undefined}>{pct(d, 0)}</td></tr>)}</tbody></table> : null}</div>;
}

export function DataFaults({ rows, result }: ViewProps) {
  return <div className="rs"><Say result={result} test="data" /><Say result={result} test="survivors" /><table className="ch-rows"><tbody>{rows.map((r) => <tr key={String(r.check)}><th scope="row"><Mark status={r.ok ? "pass" : "fail"} /> {String(r.check)}</th><td title={r.ok ? undefined : `Worst: ${r.worst}, ${Number((r.size as number).toFixed(1))} ${r.unit}`}>{r.ok ? "" : (r.names as number) > 1 ? `${some(r.names as number, "name")}, worst ${r.worst}` : String(r.worst)}</td></tr>)}</tbody></table></div>;
}
/** The same decisions with every later price hidden. */
export function LookAhead({ rows, result }: ViewProps) {
  return <div className="rs"><Say result={result} test="lookahead" /><Say result={result} test="sample" /><Say result={result} test="one_trade" /><table className="ch-rows"><tbody>{rows.map((r, i) => <tr key={i}><th scope="row"><Mark status={r.ok ? "pass" : "fail"} /> Hidden after {String(r.check).replace("cut at ", "")}</th><td>{r.ok ? "The same" : "Changed"}</td></tr>)}</tbody></table></div>;
}
