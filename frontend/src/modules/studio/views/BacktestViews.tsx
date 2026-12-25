"use client";

import { useQuery } from "@tanstack/react-query";
import { useMemo } from "react";
import { SlidersHorizontal } from "@/kit/icons";
import { Bars } from "@/charts/Bars";
import { DrawdownStrip } from "@/charts/Backtest";
import { Distribution } from "@/charts/Distribution";
import { TimeSeries } from "@/charts/TimeSeries";
import { Treemap } from "@/charts/Treemap";
import { XYPlot } from "@/charts/XYPlot";
import { DataTable } from "@/kit/DataTable";
import { isNum, pct } from "@/modules/research/format";
import { written } from "@/modules/research/outputs/tables";
import type { ViewProps } from "@/modules/research/outputs/types";
import { Segmented } from "@/workspace/ui";
import { Pop } from "../chart/Pop";
import { money } from "../leads";
import { metaOf } from "../types";
import { useKept } from "./validate/ask";
import { useAskSettings } from "./validate/card";
import "./sweep/choice.css";
import "./validate/validate.css";
import "./run/run.css";
import "./run/asks.css";
import { studio } from "../api";
import "../studio.css";

/** A card that could not be computed says why; it is never blank. */
export function Skipped({ reason }: { reason: string }) {
  return <p className="st-skip" role="status">{reason.replace(/^./, (c) => c.toUpperCase()).replace(/([^.!?…])$/, "$1.")}</p>;
}

const REGIME_COLORS: Record<string, string> = { "trend up, low vol": "var(--up)", "trend up, high vol": "var(--s3)", "trend down, low vol": "var(--warn)", "trend down, high vol": "var(--down)", "warm-up": "var(--line-2)" };
/** The equity curve with each day's fall from the peak before it. */
const underwater = (rows: ViewProps["rows"]) => { let peak = 0; return rows.map((r) => { peak = Math.max(peak, Number(r.strategy)); return { ...r, drawdown: peak > 0 ? Number(r.strategy) / peak - 1 : 0 }; }); };
const usd = (v: number) => `${v < 0 ? "-" : ""}$${Math.abs(Math.round(v)).toLocaleString()}`;

type Look = { as: "money" | "pct" | "flat" | "ratio"; log: boolean; market: boolean; trades: boolean; risk: boolean; gross: boolean; versions: boolean };
const LOOK: Look = { as: "money", log: false, market: false, trades: false, risk: false, gross: true, versions: true };
/** A line of values as if every day's return were earned on the same sum, with profits left aside. */
const flat = (v: number[]) => { let sum = 1; return v.map((x, i) => (i ? (sum += x / v[i - 1] - 1) : sum)); };
/** The benchmark borrowed or diluted until it moves as much as the strategy. */
function atRisk(bench: number[], own: number[]) {
  const daily = (v: number[]) => v.slice(1).map((x, i) => x / v[i] - 1), sd = (r: number[]) => { const m = r.reduce((x, y) => x + y, 0) / r.length; return Math.sqrt(r.reduce((x, y) => x + (y - m) ** 2, 0) / r.length); }, r = daily(bench), k = sd(daily(own)) / (sd(r) || 1);
  let v = bench[0]; return bench.map((_, i) => (i ? (v *= Math.max(0, 1 + k * r[i - 1])) : v));
}

/** Net against gross and the benchmark: in money, in per cent, at a constant size or as one over the other, with the drawdown beneath. */
export function Equity({ rows, result, scope, keys }: ViewProps) {
  const m = metaOf(result), [o, set] = useKept<Look>("equity", LOOK), bench = rows.every((r) => isNum(r.benchmark)), as = o.as === "ratio" && !bench ? "money" : o.as, fallen = useMemo(() => underwater(rows), [rows]);
  const data = useMemo(() => {
    const line = (k: string) => rows.map((r) => Number(r[k])), own = line("strategy"), other = bench ? (o.risk ? atRisk(line("benchmark"), own) : line("benchmark")) : null, before = rows.every((r) => isNum(r.gross)) ? line("gross") : null;
    const shape = (v: number[] | null) => (v ? (as === "money" ? v : as === "flat" ? flat(v) : v.map((x) => x / v[0])) : null), a = shape(own)!, b = shape(other), g = shape(before);
    return rows.map((r, i) => ({ date: r.date, regime: r.regime, strategy: as === "ratio" && b ? a[i] / b[i] : a[i], benchmark: b?.[i], gross: g?.[i] }));
  }, [rows, as, o.risk, bench]);
  const sid = m.strategy?.id, first = String(rows[0]?.date), last = String(rows.at(-1)?.date), saved = useQuery({ queryKey: ["studio", "versions", sid], enabled: !!sid, staleTime: 60_000, retry: false, queryFn: async () => (await studio<{ versions: { version: number; created: number }[] }>("GET", `/strategies/${sid}`)).versions }).data;
  const versions = useMemo(() => (saved ?? []).map((v) => ({ date: new Date(v.created * 1000).toISOString().slice(0, 10), label: `Version ${v.version}` })).filter((v) => v.date >= first && v.date <= last), [saved, first, last]);
  const marks = useMemo(() => {
    const own = o.versions ? versions : [];
    if (!o.trades) return own.length ? own : undefined;
    const best = [...((result.tables.trades ?? []) as ViewProps["rows"])].sort((a, b) => Math.abs(b.pnl as number) - Math.abs(a.pnl as number)).slice(0, 25);
    return [...own, ...best.map((t) => ({ date: String(t.exit_date), label: `${String(t.symbol)} ${usd(t.pnl as number)}`, color: (t.pnl as number) > 0 ? "var(--up)" : "var(--down)" }))];
  }, [o.trades, o.versions, versions, result]);
  const ratio = as === "ratio", name = m.benchmark ?? "Benchmark", series = [{ key: "strategy", label: ratio ? `Strategy over ${name}` : "Net", color: "var(--accent)", width: 2 }, ...(m.costs_off || ratio || !o.gross ? [] : [{ key: "gross", label: "Before costs", color: "var(--s3)", dash: true }]), ...(m.benchmark && bench && !ratio ? [{ key: "benchmark", label: o.risk ? `${name}, same risk` : name, color: "var(--text-3)" }] : [])];
  const show = (v: number) => (as === "money" ? (Math.abs(v) >= 1e6 ? `$${(v / 1e6).toFixed(2)}M` : usd(v)) : ratio ? `${v.toFixed(2)}×` : pct(v - 1, 0)), tick = (key: "log" | "market" | "trades" | "risk" | "gross" | "versions", label: string) => <label key={key} className="tr-pick">{label}<input type="checkbox" className="switch" checked={o[key]} onChange={(e) => set({ [key]: e.target.checked })} /></label>;
  return (
    <div className="rs">
      <div className="rs-bar"><Segmented label="Show as" value={as} onChange={(v) => set({ as: v as Look["as"] })} options={[{ value: "money", label: "Money" }, { value: "pct", label: "Per cent" }, { value: "flat", label: "Constant size" }, ...(bench ? [{ value: "ratio", label: `Over ${name}` }] : [])]} />
        <Pop panel label="Show" icon={<SlidersHorizontal size={14} />} bare end on={o.log || o.market || o.trades || o.risk || !o.gross}><div className="vs-set" role="group" aria-label="Show">{as === "flat" ? null : tick("log", "Log scale")}{m.costs_off || ratio ? null : tick("gross", "Before costs")}{bench ? tick("risk", `${name} at the same risk`) : null}{rows.some((r) => r.regime) ? tick("market", "Market states") : null}{tick("trades", "25 largest trades")}{versions.length ? tick("versions", "Versions saved") : null}</div></Pop></div>
      <TimeSeries data={data} series={series} height={300} log={o.log && as !== "flat"} format={show} notesKey={m.strategy?.id ? `st01:${m.strategy.id}` : `${scope}:${keys[0]}`} markers={marks} refLines={ratio ? [{ y: 1, dash: false, color: "var(--line-3)" }] : undefined} ribbon={o.market ? { key: "regime", label: "Market", colors: REGIME_COLORS } : undefined} />
      <DrawdownStrip rows={fallen} />
    </div>
  );
}

/** The return a year from each start date. */
export function StartDates({ rows }: ViewProps) {
  if (rows.length < 2) return <Skipped reason="the period is too short to move the start date" />;
  return <Bars bars={rows.map((r) => ({ label: new Date(`${String(r.start)}T00:00Z`).toLocaleDateString("en-US", { month: "short", year: "2-digit", timeZone: "UTC" }), value: isNum(r.cagr) ? r.cagr : 0,
    detail: [["Total return", pct(r.total_return)], ["Worst fall", pct(r.max_drawdown)], ["Trades", String(r.trades)], ...(r.passes === null ? [] : [["Drawdown limit", r.passes ? "kept" : "broken"] as [string, string]])] }))}
    format={(v) => pct(v, 0)} valueLabels yLabel="Return a year" height={220} />;
}

export function Survivorship({ rows, result }: ViewProps) {
  const s = metaOf(result).survivorship;
  if (s.status !== "ok") return <Skipped reason={s.reason} />;
  return <TimeSeries data={rows} series={[{ key: "strategy", label: "Delisted kept", color: "var(--accent)", width: 2 }, { key: "survivors_only", label: "Survivors only", color: "var(--warn)" }]} height={220} format={usd} />;
}

/** Share of net profit from the best 1, 5 and 10 trades, and the CAGR left without them. */
export function CarriedBy({ rows }: ViewProps) {
  if (!rows.length || !rows.some((r) => isNum(r.share))) return <Skipped reason="no net profit to share out" />;
  return (
    <div className="st-pairs">
      {rows.map((r) => (
        <div key={String(r.top)} className="st-pair">
          <span>Best {String(r.top)}</span>
          <div className="bar"><i style={{ width: `${Math.min(100, Math.max(0, (r.share as number) * 100))}%` }} /></div>
          <b className="num">{pct(r.share, 0)}</b>
          <span />
          <span style={{ color: "var(--text-3)" }}>CAGR without them</span>
          <b className={`num ${isNum(r.cagr_without) && r.cagr_without < 0 ? "st-down" : ""}`}>{isNum(r.cagr_without) ? pct(r.cagr_without) : "–"}</b>
        </div>
      ))}
    </div>
  );
}

/** How far each trade went against and for the position before it closed. */
export function TradeShape({ rows }: ViewProps) {
  const pts = rows.filter((r) => isNum(r.mae) && isNum(r.mfe)).map((r) => ({ x: r.mae as number, y: r.mfe as number, group: (r.pnl as number) >= 0 ? "Winners" : "Losers", label: String(r.symbol),
    detail: [["Return", pct(r.return, 1)], ["Exit", String(r.exit_reason)], ["Entry", String(r.entry_date)]] as [string, string][] }));
  if (!pts.length) return <Skipped reason="no trades" />;
  return <XYPlot points={pts} xLabel="Worst move against (MAE)" yLabel="Best move for (MFE)" groupColors={{ Winners: "var(--up)", Losers: "var(--down)" }} formatX={(v) => pct(v, 0)} formatY={(v) => pct(v, 0)} height={300} />;
}

export function TradeReturns({ rows }: ViewProps) {
  const v = rows.map((r) => r.return).filter(isNum);
  return v.length < 5 ? <Skipped reason={`only ${v.length} trades`} /> : <Distribution values={v} observed={0} tail="two" xLabel="Return per trade" observedLabel="Break even" format={(x) => pct(x, 1)} />;
}

export function HoldTime({ rows }: ViewProps) {
  const w = rows.filter((r) => (r.pnl as number) >= 0).map((r) => r.bars).filter(isNum), l = rows.filter((r) => (r.pnl as number) < 0).map((r) => r.bars).filter(isNum);
  if (w.length + l.length < 5) return <Skipped reason={`only ${w.length + l.length} trades`} />;
  const q = (a: number[], p: number) => { const s = [...a].sort((x, y) => x - y); return s.length ? s[Math.min(s.length - 1, Math.floor(p * s.length))] : 0; };
  return <Bars bars={[["Winners", w], ["Losers", l]].map(([label, a]) => ({ label: label as string, value: q(a as number[], 0.5), lo: q(a as number[], 0.25), hi: q(a as number[], 0.75), color: label === "Winners" ? "var(--up)" : "var(--down)" }))}
    format={(v) => `${v.toFixed(0)} bars`} signed={false} yLabel="Median bars held (25th to 75th)" height={220} />;
}

/** Each fall from a high, deepest first. Picking one asks the card below who caused it. */
export function Drawdowns({ rows, result }: ViewProps) {
  const curve = (result.charts.equity_curve ?? []) as ViewProps["rows"], [at, ask] = useAskSettings("between"), chosen = (r: ViewProps["rows"][number]) => at.when === "dates" && at.start === r.peak && at.end === r.trough;
  return (
    <div className="rs"><DrawdownStrip rows={underwater(curve)} />
      <div className="rs-scroll"><table className="ch-rows"><thead><tr><th scope="col">Peak</th><th scope="col">Low</th><th scope="col">Recovered</th><th scope="col">Depth</th><th scope="col">Months</th></tr></thead>
        <tbody>{rows.map((r) => <tr key={String(r.peak)} data-on={chosen(r) || undefined}><th scope="row"><button type="button" className="as-link" title="Who caused it" onClick={() => ask({ when: "dates", start: r.peak, end: r.trough })}>{String(r.peak)}</button></th><td>{String(r.trough)}</td><td>{r.recovered ? String(r.recovered) : "not yet"}</td><td data-tone="down">{pct(r.depth, 1)}</td><td>{isNum(r.months) ? r.months.toFixed(1) : "–"}</td></tr>)}</tbody></table></div></div>
  );
}

/** Return and trade count per market regime at entry. */
export function ByRegime({ rows }: ViewProps) {
  if (!rows.length) return <Skipped reason="needs a benchmark to label regimes" />;
  return <Bars bars={rows.map((r) => ({ label: String(r.regime), value: r.pnl as number, detail: [["Trades", String(r.trades)], ["Win rate", pct(r.win_rate, 0)], ["Average return", pct(r.avg_return, 1)], ["Share of profit", pct(r.share, 0)], ["Days in regime", String(r.days)]] }))}
    format={(v) => money(v)} height={240} />;
}

export function Seasonality({ rows }: ViewProps) {
  if (rows.length < 12) return <Skipped reason="needs at least a full year of months" />;
  return <Bars bars={rows.map((r) => ({ label: String(r.month), value: r.mean as number, detail: [["Positive in", `${pct(r.hit_rate, 0)} of ${String(r.years)} years`]] }))} format={(v) => pct(v, 1)} height={220} />;
}

export function PerName({ rows, spec }: ViewProps) {
  return <DataTable rows={rows} opts={{ maxHeight: 520, max: 100000, viewKey: "studio-names", ...written(spec?.fields) }} />;
}

/** Daily results split by market conditions known the night before. */
export function Conditions({ rows }: ViewProps) {
  if (!rows.length) return <Skipped reason="no market series for this period" />;
  return (
    <table className="vt-table">
      <thead><tr><th>When</th><th className="num">Days</th><th className="num">Annual return</th><th className="num">Sharpe</th><th className="num">Up days</th></tr></thead>
      <tbody>{rows.map((r) => (
        <tr key={String(r.condition)}>
          <td>{String(r.condition)}</td><td className="num">{pct(r.share_of_days, 0)}</td>
          <td className={`num ${isNum(r.annual_return) && r.annual_return < 0 ? "st-down" : ""}`}>{pct(r.annual_return, 1)}</td>
          <td className={`num ${isNum(r.sharpe) && r.sharpe < 0 ? "st-down" : ""}`}>{isNum(r.sharpe) ? r.sharpe.toFixed(2) : "–"}</td><td className="num">{pct(r.hit_rate, 0)}</td>
        </tr>
      ))}</tbody>
    </table>
  );
}

/** Prop-style rules from every monthly start date: how often the target is reached before a rule breaks. */
export function RuleCheck({ rows, result }: ViewProps) {
  const c = metaOf(result).rule_check;
  if (!c?.starts) return <Skipped reason="the period is too short for a start-date sweep" />;
  const parts: [string, number, string][] = [["Passed", c.pass, "var(--up)"], ["Daily loss", c.fail_daily_loss, "var(--down)"], ["Drawdown", c.fail_drawdown, "var(--warn)"], ["Still open", c.open, "var(--line-2)"]];
  const R = 46, C = 2 * Math.PI * R;
  let acc = 0;
  return (
    <div className="bt-rule">
      <svg viewBox="0 0 120 120" width={140} height={140} role="img" aria-label={`Passed from ${c.pass} of ${c.starts} start dates`}>
        {parts.map(([k, v, col]) => { const len = (v / c.starts) * C, el = <circle key={k} cx={60} cy={60} r={R} fill="none" stroke={col} strokeWidth={12} strokeDasharray={`${len} ${C - len}`} strokeDashoffset={-acc} transform="rotate(-90 60 60)" />; acc += len; return el; })}
        <text x={60} y={58} textAnchor="middle" className="bt-rule-n">{pct(c.pass_share ?? 0, 0)}</text>
        <text x={60} y={74} textAnchor="middle" className="bt-rule-l">passed</text>
      </svg>
      <div className="bt-rule-t">
        {parts.map(([k, v, col]) => <div key={k} className="bt-row"><i className="bt-dot" style={{ background: col }} /><span>{k}</span><b className="num">{v}</b></div>)}
        {isNum(c.median_days_to_pass) ? <div className="bt-row"><i className="bt-dot" style={{ background: "none" }} /><span>Middle days to pass</span><b className="num">{c.median_days_to_pass.toFixed(0)}</b></div> : null}
        <div className="tr-dates"><div className="tr-when">{rows.map((r) => <i key={String(r.start)} data-end={r.outcome === "pass" ? 0 : r.outcome === "fail: daily loss" ? 2 : r.outcome === "open" ? undefined : 3} title={`${String(r.start)}: ${String(r.outcome)} after ${String(r.days)} days`} />)}</div><span>{String(rows[0]?.start ?? "")}</span><span>{String(rows.at(-1)?.start ?? "")}</span></div>
      </div>
    </div>
  );
}

/** Where the profit sat: names sized by P&L, and how many were held over time. */
export function NameMap({ rows }: ViewProps) {
  const items = rows.filter((r) => isNum(r.pnl) && r.pnl !== 0).slice(0, 200).map((r) => ({ label: String(r.symbol), group: String(r.symbol), size: Math.abs(r.pnl as number), colorValue: r.pnl as number }));
  if (!items.length) return <Skipped reason="no closed trades" />;
  return <Treemap title="Profit by name" sizeLabel="profit" colorLabel="profit" items={items} format={usd} colorFormat={usd} bare />;
}

/** Realised equity of all trades, longs and shorts, with the same trade statistics split by side. */
export function SideEquity({ rows, result }: ViewProps) {
  const stats = (result.tables.side_stats ?? []) as ViewProps["rows"];
  if (rows.length < 2) return <Skipped reason="no closed trades" />;
  const both = ["long", "short"].every((side) => stats.some((r) => r.side === side && Number(r.count) > 0)); // one side only: its line is the All line
  return (
    <div style={{ display: "grid", gap: 8 }}>
      <TimeSeries data={rows} series={[{ key: "all", label: "All", color: "var(--accent)", width: 2 }, ...(both ? [{ key: "long", label: "Long", color: "var(--up)" }, { key: "short", label: "Short", color: "var(--down)" }] : [])]} height={220} format={usd} />
      <table className="vt-table">
        <thead><tr><th>Side</th><th className="num">Trades</th><th className="num">Net P&amp;L</th><th className="num">Win rate</th><th className="num">Avg win</th><th className="num">Avg loss</th><th className="num">Profit factor</th><th className="num">Expectancy</th></tr></thead>
        <tbody>{stats.map((r) => (
          <tr key={String(r.side)}>
            <td>{String(r.side)}</td><td className="num">{String(r.count)}</td><td className={`num ${isNum(r.net_pnl) && r.net_pnl < 0 ? "st-down" : ""}`}>{isNum(r.net_pnl) ? usd(r.net_pnl) : "–"}</td><td className="num">{isNum(r.win_rate) ? pct(r.win_rate, 0) : "–"}</td>
            <td className="num">{isNum(r.avg_win) ? usd(r.avg_win) : "–"}</td><td className="num">{isNum(r.avg_loss) ? usd(r.avg_loss) : "–"}</td>
            <td className="num">{isNum(r.profit_factor) ? r.profit_factor.toFixed(2) : "–"}</td><td className="num">{isNum(r.expectancy) ? pct(r.expectancy, 2) : "–"}</td>
          </tr>
        ))}</tbody>
      </table>
    </div>
  );
}

/** What the run used: inputs, engine, and the data it ran on. */
export function RunSettings({ rows }: ViewProps) {
  return <DataTable rows={rows} opts={{ maxHeight: 360, max: 1000, viewKey: "studio-run-settings" }} />;
}

/** Average side-signed move from 20 bars before each entry to 20 after, and how many entries each bar rests on. */
export function EventStudy({ rows }: ViewProps) {
  if (!rows.some((r) => isNum(r.mean))) return <Skipped reason="no entries with bars around them" />;
  const pts = rows.filter((r) => isNum(r.mean)).map((r) => ({ x: r.offset as number, y: r.mean as number }));
  return <XYPlot points={[]} lines={[{ label: "Average move", color: "var(--accent)", points: pts }]} xLabel="Bars from entry" yLabel="Move since entry bar" height={240} formatX={(v) => `${v > 0 ? "+" : ""}${Math.round(v)}`} formatY={(v) => pct(v, 1)} />;
}
