"use client";

import { useQuery } from "@tanstack/react-query";
import { useDeferredValue, useMemo, useState } from "react";
import { Bars } from "@/charts/Bars";
import { Distribution } from "@/charts/Distribution";
import { StackedArea } from "@/charts/StackedArea";
import { TimeSeries } from "@/charts/TimeSeries";
import { XYPlot } from "@/charts/XYPlot";
import { DataTable } from "@/kit/DataTable";
import { isNum, pct } from "@/modules/research/format";
import type { ViewProps } from "@/modules/research/outputs/types";
import type { Row } from "@/modules/research/types";
import { Segmented } from "@/workspace/ui";
import { studio } from "../../api";
import { money } from "../../leads";
import { metaOf } from "../../types";
import { Skipped } from "../BacktestViews";
import { formatStat, STAT, toneOf } from "./stats";
import "./run.css";

const Fig = ({ label, value, tone, title }: { label: string; value: string; tone?: "up" | "down" | null; title?: string }) => <div title={title}><dt>{label}</dt><dd className="num" data-tone={tone ?? undefined}>{value}</dd></div>;
const Stat = ({ k, m }: { k: string; m: Record<string, number | null> }) => <Fig label={STAT[k].label} title={STAT[k].how} value={formatStat(STAT[k], m[k])} tone={toneOf(STAT[k], m[k])} />;

/** Net equity at any multiple of the costs paid. Each day's cost is the gap the run recorded between gross and net growth, so 1× is the run itself. */
export function CostLab({ rows, result }: ViewProps) {
  const m = metaOf(result), steps = (result.tables.attribution ?? []) as { step: string; value: number }[];
  const [times, setTimes] = useState(1);
  const at = useDeferredValue(times);
  const curve = useMemo(() => {
    const net = rows.map((r) => Number(r.strategy)), gross = rows.map((r) => Number(r.gross));
    return (x: number) => { let v = net[0]; const out = [v]; for (let i = 1; i < net.length; i++) { const n = net[i] / net[i - 1], paid = (gross[i] - gross[i - 1] - (net[i] - net[i - 1])) / net[i - 1]; v = Math.max(0, v * (n + paid * (1 - x))); out.push(v); } return out; };
  }, [rows]);
  const line = useMemo(() => curve(at), [curve, at]);
  const even = useMemo(() => { // the multiple at which the run ends flat
    const end = (x: number) => { const c = curve(x); return c[c.length - 1] - c[0]; };
    if (end(0) <= 0) return 0; if (end(50) > 0) return null;
    let lo = 0, hi = 50; for (let i = 0; i < 30; i++) { const mid = (lo + hi) / 2; if (end(mid) > 0) lo = mid; else hi = mid; } return lo;
  }, [curve]);
  if (rows.length < 3) return <Skipped reason="no bars" />;
  if (m.costs_off) return <Skipped reason="costs are off in this run" />;
  const r = line.slice(1).map((v, i) => v / line[i] - 1), mean = r.reduce((a, b) => a + b, 0) / r.length, sd = Math.sqrt(r.reduce((a, b) => a + (b - mean) ** 2, 0) / (r.length - 1));
  let peak = 0, worst = 0; for (const v of line) { peak = Math.max(peak, v); worst = Math.min(worst, v / peak - 1); }
  const growth = line[line.length - 1] / line[0], costs = [...steps.filter((s) => ["Commissions", "Borrow", "Slippage"].includes(s.step)), { step: "Interest", value: -(m.costs.financing ?? 0) }].filter((s) => s.value !== 0);
  return (
    <div className="rs">
      <div className="rs-bar">
        <label className="rs-field rs-slide">Costs<input type="range" className="range" style={{ ["--fill" as string]: `${(times / 3) * 100}%` }} min={0} max={3} step={0.1} value={times} onChange={(e) => setTimes(Number(e.target.value))} /><b className="num">{times.toFixed(1)}×</b></label>
        {times !== 1 ? <button type="button" className="btn sm ghost" onClick={() => setTimes(1)}>As run</button> : null}
      </div>
      <dl className="rs-tiles">
        <Fig label="Total return" value={pct(growth - 1, 1)} tone={growth >= 1 ? "up" : "down"} />
        <Fig label="CAGR" value={pct(growth ** (1 / m.years) - 1, 1)} tone={growth >= 1 ? "up" : "down"} />
        <Fig label="Sharpe" value={sd ? ((mean / sd) * Math.sqrt(252)).toFixed(2) : "–"} />
        <Fig label="Max drawdown" value={pct(worst, 1)} tone="down" />
        <Fig label="Breaks even at" title="The multiple of these costs at which the run ends flat" value={even === null ? "Over 50×" : `${even.toFixed(1)}×`} />
        <Fig label="Paid" title={`Turnover ${m.costs.turnover_per_year.toFixed(1)}× a year`} value={money(m.costs.total)} />
        {isNum(m.capacity) ? <Fig label="Room to grow" title="Starting capital at which one trade in ten passes 1% of its day's volume" value={money(m.capacity)} /> : null}
      </dl>
      <TimeSeries height={240} format={money} data={rows.map((x, i) => ({ date: x.date, now: line[i], run: x.strategy, gross: x.gross }))}
        series={[{ key: "now", label: `At ${at.toFixed(1)}×`, color: "var(--accent)", width: 2 }, ...(at === 1 ? [] : [{ key: "run", label: "As run", color: "var(--text-3)" }]), { key: "gross", label: "Before costs", color: "var(--s3)", dash: true }]} />
      {costs.length ? <Bars height={150} format={money} bars={costs.map((s) => ({ label: s.step, value: -s.value }))} signed={false} /> : null}
    </div>
  );
}

const METHODS = [{ value: "resample", label: "Resample" }, { value: "shuffle", label: "Reshuffle" }, { value: "blocks", label: "Blocks" }, { value: "skip", label: "Miss 10%" }];
type Paths = { fan: Row[]; ruin: Row[]; drawdown_p95: number; drawdown_median: number; streak_p95: number; streak_actual: number; return_p5: number; return_median: number; return_p95: number; loss_probability: number; paths: number };

/** The closed trades with different luck, four ways. */
export function MonteCarlo({ result }: ViewProps) {
  const job = (result.meta as { run?: { id?: string } }).run?.id, m = metaOf(result);
  const [method, setMethod] = useState("resample"), [runs, setRuns] = useState(1000);
  const q = useQuery({ queryKey: ["studio", "mc", job, method, runs], enabled: !!job && m.metrics.trades >= 10, staleTime: Infinity, retry: false, placeholderData: (old) => old, queryFn: () => studio<Paths>("GET", `/jobs/${job}/monte-carlo?method=${method}&runs=${runs}`) });
  if (m.metrics.trades < 10) return <Skipped reason="fewer than 10 closed trades" />;
  const p = q.data, line = (k: string, label: string, color: string, dash?: boolean) => ({ label, color, dash, points: p!.fan.map((r) => ({ x: r.trade as number, y: r[k] as number })) });
  return (
    <div className="rs">
      <div className="rs-bar"><Segmented label="Method" value={method} onChange={(v) => setMethod(v)} options={METHODS} /><Segmented label="Paths" value={runs} onChange={(v) => setRuns(v)} options={[250, 1000, 2500].map((n) => ({ value: n, label: n.toLocaleString() }))} /></div>
      {q.error ? <Skipped reason={(q.error as Error).message} /> : !p ? <div aria-busy="true" style={{ minHeight: 320 }} /> : <>
        <dl className="rs-tiles">
          <Fig label="Bad luck, 1 in 20" title="5th percentile final return" value={pct(p.return_p5, 0)} tone={p.return_p5 >= 0 ? "up" : "down"} />
          <Fig label="Middle path" value={pct(p.return_median, 0)} tone={p.return_median >= 0 ? "up" : "down"} />
          <Fig label="Ends in loss" value={pct(p.loss_probability, 0)} />
          <Fig label="Drawdown, 1 in 20" title="One path in twenty falls at least this far" value={pct(p.drawdown_p95, 0)} tone="down" />
          <Fig label="Drawdown in this run" value={pct(m.metrics.max_drawdown, 0)} tone="down" />
          <Fig label="Losing streak, 1 in 20" value={`${p.streak_p95} trades`} title={`This run: ${p.streak_actual}`} />
        </dl>
        <XYPlot points={[]} height={260} xLabel="Trade" yLabel="Equity" formatX={(v) => String(Math.round(v))} formatY={money} lines={[line("p5", "5th", "var(--text-4)", true), line("p25", "25th", "var(--text-3)"), line("p50", "Median", "var(--accent)"), line("p75", "75th", "var(--text-3)"), line("p95", "95th", "var(--text-4)", true)]} />
        <Bars height={150} signed={false} format={(v) => pct(v, 0)} yLabel="Chance" bars={p.ruin.map((r) => ({ label: `Falls ${pct(r.drawdown, 0)}`, value: r.probability as number }))} />
      </>}
    </div>
  );
}

/** Daily returns against a normal curve of the same mean and spread, with the days that made and broke the run. */
export function ReturnShape({ rows, result }: ViewProps) {
  const m = metaOf(result), d = (result.meta as { distribution?: { best?: Row[]; worst?: Row[] } }).distribution;
  const daily = useMemo(() => rows.slice(1).flatMap((r, i) => { const a = rows[i].strategy, b = r.strategy; return isNum(a) && isNum(b) && a > 0 ? [b / a - 1] : []; }), [rows]);
  if (daily.length < 20) return <Skipped reason="needs 20 sessions" />;
  return (
    <div className="rs">
      <Distribution values={daily} xLabel="Daily return" height={240} normal format={(v) => pct(v, 1)} />
      <dl className="rs-tiles">{["var_95", "cvar_95", "var_99", "cvar_99", "var_95_normal", "tail_ratio", "skew", "kurtosis"].map((k) => <Stat key={k} k={k} m={m.metrics} />)}</dl>
      <div className="rs-two">{([["Best days", d?.best], ["Worst days", d?.worst]] as const).map(([title, list]) => list?.length ? <section key={title}><h4>{title}</h4><DataTable rows={list} opts={{ maxHeight: 420 }} /></section> : null)}</div>
    </div>
  );
}

const WINDOWS = [{ value: "6m", label: "6 months" }, { value: "12m", label: "1 year" }, { value: "36m", label: "3 years" }];
const ROLLING = [{ value: "sharpe", label: "Sharpe" }, { value: "return", label: "Return" }, { value: "vol", label: "Volatility" }, { value: "beta", label: "Beta" }];
/** One rolling measure over one window at a time. */
export function Rolling({ rows, result }: ViewProps) {
  const [w, setW] = useState("12m"), [k, setK] = useState("sharpe");
  const has = (key: string) => rows.some((r) => isNum(r[key])), key = `${k}_${w}`;
  if (rows.length < 2) return <Skipped reason="needs at least six months of bars" />;
  const share = k === "return" || k === "vol";
  return (
    <div className="rs">
      <div className="rs-bar"><Segmented label="Measure" value={k} onChange={(v) => setK(v)} options={ROLLING.filter((o) => o.value !== "beta" || has("beta_6m"))} /><Segmented label="Window" value={w} onChange={(v) => setW(v)} options={WINDOWS} /></div>
      {has(key) ? <TimeSeries height={220} data={rows} series={[{ key, label: `${ROLLING.find((o) => o.value === k)!.label}${k === "beta" ? ` to ${metaOf(result).benchmark}` : ""}`, color: "var(--accent)", width: 2 }]} refLines={[{ y: 0 }]} format={(v) => (share ? pct(v, 0) : v.toFixed(1))} /> : <Skipped reason="the run is shorter than this window" />}
    </div>
  );
}

/** What was held and how the money was used: weight per name, exposure, idle cash, borrowing, turnover. */
export function Holdings({ rows, result }: ViewProps) {
  const [view, setView] = useState("weights");
  const lev = Number((result.meta as { settings?: { leverage?: number } }).settings?.leverage ?? 1);
  const weights = (result.charts.weights ?? []) as Row[], names = useMemo(() => (weights[0] ? Object.keys(weights[0]).filter((k) => k !== "date") : []), [weights]);
  const shades = useMemo(() => Object.fromEntries(names.map((n, i) => [n, n === "Other" ? "var(--text-4)" : `var(--c${(i % 8) + 1})`])), [names]);
  const curve = (result.charts.equity_curve ?? []) as Row[];
  const monthly = useMemo(() => {
    const out = new Map<string, { traded: number; equity: number; n: number }>();
    rows.forEach((r, i) => { const k = String(r.date).slice(0, 7), e = out.get(k) ?? { traded: 0, equity: 0, n: 0 }; e.traded += Number(r.traded ?? 0); e.equity += Number(curve[i]?.strategy ?? 0); e.n++; out.set(k, e); });
    return [...out].map(([date, e]) => ({ date: `${date}-01`, turnover: e.equity ? e.traded / (e.equity / e.n) : 0 }));
  }, [rows, curve]);
  if (rows.length < 2) return <Skipped reason="no bars" />;
  const mean = (f: (r: Row) => number) => rows.reduce((a, r) => a + f(r), 0) / rows.length, gross = (r: Row) => Number(r.gross ?? 0), held = rows.filter((r) => Number(r.positions) > 0);
  const short = weights.some((r) => names.some((n) => Number(r[n]) < 0));
  return (
    <div className="rs">
      <div className="rs-bar"><Segmented label="Show" value={view} onChange={(v) => setView(v)} options={[{ value: "weights", label: "By name" }, { value: "exposure", label: "Exposure" }, { value: "names", label: "Names held" }, { value: "turnover", label: "Turnover" }]} /></div>
      <dl className="rs-tiles">
        <Fig label="Invested" title="Average gross exposure" value={pct(mean(gross), 0)} />
        <Fig label="Idle cash" title="Average share of the account not invested" value={pct(mean((r) => Math.max(0, 1 - gross(r))), 0)} />
        <Fig label="Borrowed" title="Average exposure above the account's own money" value={pct(mean((r) => Math.max(0, gross(r) - 1)), 0)} />
        <Fig label="Room left" title={`Average exposure still allowed under the ${lev}× cap`} value={pct(mean((r) => Math.max(0, lev - gross(r))), 0)} />
        <Fig label="Largest name" title="Highest share of the account in one name" value={pct(Math.max(...rows.map((r) => Number(r.largest ?? 0))), 0)} />
        <Fig label="Effective names" title="1 ÷ the sum of squared shares, averaged over days with a position" value={held.length ? (held.reduce((a, r) => a + Number(r.effective_names ?? 0), 0) / held.length).toFixed(1) : "–"} />
      </dl>
      {view === "weights" ? !names.length ? <Skipped reason="nothing was held" /> : short ? <TimeSeries height={240} data={weights} format={(v) => pct(v, 0)} series={names.map((n) => ({ key: n, label: n, color: shades[n] }))} />
        : <StackedArea height={240} data={weights} keys={names} normalize={false} colors={shades} format={(v) => pct(v, 0)} title="Share of the account" /> : null}
      {view === "exposure" ? <TimeSeries height={240} data={rows} format={(v) => pct(v, 0)} refLines={lev !== 1 ? [{ y: lev, label: "Cap" }] : []} series={[{ key: "gross", label: "Gross", kind: "area", color: "var(--accent)" }, { key: "net", label: "Net", color: "var(--text-2)" }]} /> : null}
      {view === "names" ? <TimeSeries height={240} data={rows} format={(v) => v.toFixed(0)} series={[{ key: "positions", label: "Names held", kind: "step", color: "var(--accent)" }, { key: "effective_names", label: "Effective names", color: "var(--text-3)" }]} /> : null}
      {view === "turnover" ? <TimeSeries height={240} data={monthly} format={(v) => `${v.toFixed(1)}×`} series={[{ key: "turnover", label: "Traded each month ÷ account", kind: "bars", color: "var(--accent)" }]} /> : null}
    </div>
  );
}
