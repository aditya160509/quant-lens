"use client";

import { useMemo, useState } from "react";
import { Bars } from "@/charts/Bars";
import { Distribution } from "@/charts/Distribution";
import { TimeSeries } from "@/charts/TimeSeries";
import { XYPlot } from "@/charts/XYPlot";
import { isNum, pct } from "@/modules/research/format";
import type { ViewProps } from "@/modules/research/outputs/types";
import { Segmented } from "@/workspace/ui";
import { Skipped } from "../BacktestViews";
import { f2, tab, testOf, vmeta, type Row } from "./shared";
import "../run/run.css";
import "../sweep/choice.css";
import "./validate.css";

const nums = (rows: Record<string, unknown>[] | undefined, key: string) => (rows ?? []).map((r) => r[key]).filter(isNum);
const Say = ({ result, test }: { result: ViewProps["result"]; test: string }) => { const t = testOf(result, test); return t && t.status !== "skipped" ? <p className="ch-say va-say" data-tone={t.status === "pass" ? "up" : t.status === "fail" ? "down" : undefined}>{t.finding.replace(/^./, (c) => c.toUpperCase())}</p> : null; };

/** Skill on the real past beside the same rule, or the whole search, on shuffled ones. */
export function Shuffled({ result }: ViewProps) {
  const [what, setWhat] = useState<"rule" | "search">("rule"), one = nums(tab(result, "mcpt"), "sharpe"), all = nums(tab(result, "search"), "sharpe"), best = (testOf(result, "search") as unknown as { best?: number } | undefined)?.best, use = what === "search" && all.length ? "search" : "rule";
  if (one.length < 5) return <Skipped reason={testOf(result, "mcpt")?.reason || "not run"} />;
  return (
    <div className="rs">{all.length ? <div className="rs-bar"><Segmented label="Shuffled" value={use} onChange={(v) => setWhat(v as "rule" | "search")} options={[{ value: "rule", label: "This setting" }, { value: "search", label: "Best of the search" }]} /></div> : null}
      <Say result={result} test={use === "rule" ? "mcpt" : "search"} /><Distribution values={use === "rule" ? one : all} observed={use === "rule" ? vmeta(result).edge.skill_sharpe : best ?? 0} xLabel="Skill Sharpe on shuffled prices" observedLabel="Real" height={200} /></div>
  );
}

export function RandomEntries({ result }: ViewProps) {
  const rows = (result.charts.vs_random ?? []) as Row[];
  const t = ((tab(result, "vs_random"))[0] ?? {}) as Record<string, number>;
  if (!rows.length) return <Skipped reason={testOf(result, "vs_random")?.reason || "not run"} />;
  return <div className="rs"><Say result={result} test="vs_random" /><Bars bars={rows.map((r) => ({ label: pct(r.bin as number, 2), value: r.count as number, color: (r.bin as number) >= t.real_mean_trade ? "var(--accent)" : "var(--text-4)" }))} format={(v) => String(Math.round(v))} signed={false} yLabel={`Average trade; blue beats yours, ${pct(t.real_mean_trade, 2)}`} height={200} /></div>;
}

export function WalkForward({ rows, result }: ViewProps) {
  const w = tab(result, "windows");
  if (rows.length < 2) return <Skipped reason={testOf(result, "walk_forward")?.reason || "not run"} />;
  const params = Object.keys(w[0] ?? {}).filter((k) => k.startsWith("param_"));
  return (
    <div className="rs"><Say result={result} test="walk_forward" />
      <div className="ch-split"><TimeSeries data={rows} height={220} refLines={[{ y: 1 }]} format={(v) => `${v.toFixed(2)}×`} series={[{ key: "oos", label: "Strategy", color: "var(--text-4)", width: 1.4 }, { key: "skill", label: "Skill", color: "var(--accent)", width: 2.2 }]} />
        <div className="rs-scroll"><table className="ch-rows"><thead><tr><th scope="col">Window</th>{params.map((k) => <th key={k} scope="col">{k.slice(6)}</th>)}<th scope="col">Before</th><th scope="col">After</th></tr></thead><tbody>{w.map((r) => <tr key={String(r.window)}><th scope="row">{String(r.window)}</th>{params.map((k) => <td key={k}>{isNum(r[k]) ? Number((r[k] as number).toFixed(3)) : "–"}</td>)}<td>{f2(r.is_sharpe as number)}</td><td data-tone={(r.oos_sharpe as number) > 0 ? "up" : "down"}>{f2(r.oos_sharpe as number)}</td></tr>)}</tbody></table></div></div></div>
  );
}

export function Splits({ rows, result }: ViewProps) {
  const v = nums(rows, "unseen"), folds = tab(result, "folds");
  if (v.length < 5) return <Skipped reason={testOf(result, "splits")?.reason || "not run"} />;
  return (
    <div className="rs"><Say result={result} test="splits" /><Distribution values={v} observed={0} tail="left" xLabel="Skill Sharpe on the unseen part" observedLabel="None" height={190} />
      <table className="ch-rows"><thead><tr><th scope="col">Held back</th><th scope="col">Rest</th><th scope="col">Held back</th></tr></thead><tbody>{folds.map((r) => <tr key={String(r.fold)}><th scope="row">Fifth {String(r.fold)}</th><td>{f2(r.seen as number)}</td><td data-tone={(r.unseen as number) > 0 ? "up" : "down"}>{f2(r.unseen as number)}</td></tr>)}</tbody></table></div>
  );
}

export function Luck({ rows, result }: ViewProps) {
  const l = (result.meta as unknown as { luck: { sharpe: number; raw_trials: number; effective_trials: number; track_record_years: number | null } }).luck, spa = testOf(result, "spa");
  if (!rows.length) return <Skipped reason="not run" />;
  return (
    <div className="rs"><Say result={result} test="dsr" />
      <Bars bars={rows.map((r) => ({ label: f2(r.bin as number), value: r.count as number, color: (r.bin as number) >= l.sharpe ? "var(--accent)" : "var(--text-4)" }))} format={(v) => String(Math.round(v))} signed={false} yLabel={`Best Sharpe by luck; blue beats yours, ${f2(l.sharpe)}`} height={180} />
      <dl className="rs-tiles"><div><dt>Tries</dt><dd className="num">{l.raw_trials.toLocaleString()}</dd></div><div><dt>Truly different</dt><dd className="num">{Math.round(l.effective_trials).toLocaleString()}</dd></div><div><dt>Years needed</dt><dd className="num">{isNum(l.track_record_years) ? l.track_record_years.toFixed(0) : "–"}</dd></div>
        {spa?.value != null ? <div><dt>Best of the settings</dt><dd className="num">p {spa.value.toFixed(2)}</dd></div> : null}</dl></div>
  );
}

/** The return without its best days, year or name, and whether the skill is running out. */
export function Hangs({ rows, result }: ViewProps) {
  const f = vmeta(result).fading, m = (v: number, unit: unknown) => (unit === "money" ? Math.round(v).toLocaleString("en-US") : pct(v, 0));
  return (
    <div className="ch-split">
      <table className="ch-rows"><thead><tr><th scope="col">Without</th><th scope="col">Left</th><th scope="col">Of</th></tr></thead><tbody>{rows.map((r) => <tr key={String(r.without)}><th scope="row">{String(r.without).replace(/^./, (c) => c.toUpperCase())}</th><td data-tone={(r.left as number) <= 0 ? "down" : undefined}>{m(r.left as number, r.unit)}</td><td>{m(r.of as number, r.unit)}</td></tr>)}</tbody></table>
      {f ? <div className="rs"><p className="ch-say va-say" data-tone={f.p < 0.1 ? "down" : undefined}>{f.p < 0.1 ? `Skill is fading: ${f2(f.first)} in the first half, ${f2(f.second)} in the second` : `No sign of fading: ${f2(f.first)} in the first half, ${f2(f.second)} in the second`}</p>
        <Bars bars={f.years.map((y) => ({ label: String(y.year), value: y.skill }))} format={(v) => pct(v, 0)} height={180} yLabel="Skill" /></div> : null}</div>
  );
}

const FAN = { band: { lo: "p5", hi: "p95", label: "Nine runs in ten" }, series: [{ key: "p50", label: "Middle", color: "var(--accent)", width: 2 }, { key: "original", label: "As tested", color: "var(--text)", width: 1.4 }] };
/** The strategy on prices changed a little, or on pasts made again from the real days. */
export function OtherPasts({ result }: ViewProps) {
  const [what, setWhat] = useState<"noise" | "redrawn">("noise"), rows = (result.charts[what] ?? []) as Row[], t = testOf(result, "noise");
  return (
    <div className="rs"><div className="rs-bar"><Segmented label="Past" value={what} onChange={(v) => setWhat(v as "noise" | "redrawn")} options={[{ value: "noise", label: "Altered prices" }, { value: "redrawn", label: "Redrawn history" }]} /></div>
      <Say result={result} test={what} />
      {rows.length < 2 ? <Skipped reason="not run" /> : <TimeSeries key={what} data={rows} band={FAN.band} series={FAN.series} height={250} format={(v) => `${v.toFixed(2)}×`} />}
      {what === "noise" && isNum(t?.above) ? <span className="bd-meta">The real result beats {pct(t!.above!, 0)} of the altered runs{t!.above! > 0.9 ? ", so it owes something to the exact prices" : ""}</span> : null}</div>
  );
}

/** Each setting moved on its own, 30% either way. */
export function Sensitivity({ rows, result }: ViewProps) {
  const names = useMemo(() => [...new Set(rows.map((r) => String(r.parameter)))], [rows]);
  if (!rows.length) return <Skipped reason="there is no number to move" />;
  const colors = ["var(--accent)", "var(--s2)", "var(--s3)", "var(--s4)", "var(--s5)", "var(--s6)"], table = [-0.3, -0.2, -0.1, 0, 0.1, 0.2, 0.3].map((mv) => rows.filter((r) => r.move === mv));
  return (
    <div className="rs"><Say result={result} test="nudge" /><div className="rs-scroll"><table className="ch-rows va-sens"><thead><tr><th scope="col">Moved</th>{table.map((r, i) => <th key={i} scope="col">{i === 3 ? "As set" : `${i < 3 ? "−" : "+"}${Math.abs(i - 3) * 10}%`}</th>)}</tr></thead>
      <tbody>{names.map((n, j) => { const v = table.map((r) => r.find((x) => x.parameter === n)), hi = Math.max(0.01, ...v.map((x) => (x?.sharpe as number) ?? 0)); return <tr key={n}><th scope="row"><i style={{ background: colors[j % 6] }} />{n}</th>{v.map((x, i) => <td key={i} data-now={i === 3 || undefined} title={x ? `${n} ${x.value}` : undefined}><span style={{ height: `${Math.max(0, ((x?.sharpe as number) ?? 0) / hi) * 26}px`, background: colors[j % 6] }} />{f2(x?.sharpe as number)}</td>)}</tr>; })}</tbody></table></div></div>
  );
}

/** Costs from none to eight times, and every way the fills could differ. */
export function Execution({ rows, result }: ViewProps) {
  const sweep = tab(result, "cost_sweep"), base = rows[0]?.sharpe as number;
  return (
    <div className="ch-split"><div className="rs"><Say result={result} test="costs" /><XYPlot points={[]} lines={[{ points: sweep.map((r) => ({ x: r.multiple as number, y: r.skill as number })), label: "Skill Sharpe", color: "var(--accent)" }, { points: sweep.map((r) => ({ x: r.multiple as number, y: r.sharpe as number })), label: "Sharpe", color: "var(--text-4)" }]} xLabel="Times the costs" yLabel="Sharpe" refY={[{ y: 0 }]} height={220} formatX={(v) => `${v}×`} formatY={f2} /></div>
      <table className="ch-rows"><thead><tr><th scope="col">Fills</th><th scope="col">Sharpe</th><th scope="col">Kept</th></tr></thead><tbody>{rows.map((r) => { const k = base > 0.05 ? (r.sharpe as number) / base : null; return <tr key={String(r.case)}><th scope="row">{String(r.case)}</th><td>{f2(r.sharpe as number)}</td><td data-tone={k !== null && k < 0.5 ? "down" : undefined}>{k === null ? "–" : pct(k, 0)}</td></tr>; })}</tbody></table></div>
  );
}

/** The trade list: exits moved, wins taken away, order changed. */
export function TradeLuck({ result }: ViewProps) {
  const x = nums(tab(result, "exits"), "mean_trade"), w = vmeta(result).fewer_wins, mc = tab(result, "mc_trades");
  if (!x.length && !mc.length) return <Skipped reason={testOf(result, "exits")?.reason || "not run"} />;
  return (
    <div className="rs"><Say result={result} test="exits" /><Say result={result} test="stops" /><div className="ch-split">
      {x.length ? <Distribution values={x} observed={0} tail="left" xLabel="Average trade with exits moved" observedLabel="Nothing" height={200} /> : <span />}
      <div className="rs">
        {w ? <table className="ch-rows"><thead><tr><th scope="col">Trades won</th><th scope="col">Middle return</th><th scope="col">Near worst</th></tr></thead><tbody>{w.rows.map((r) => <tr key={r.win_rate}><th scope="row">{pct(r.win_rate, 0)}</th><td data-tone={r.median < 0 ? "down" : undefined}>{pct(r.median, 0)}</td><td data-tone={r.p5 < 0 ? "down" : undefined}>{pct(r.p5, 0)}</td></tr>)}</tbody><tfoot><tr><th scope="row">Nothing left at {pct(w.break_even, 0)}</th><td /><td /></tr></tfoot></table> : null}
        <table className="ch-rows"><thead><tr><th scope="col">Trades</th><th scope="col">Sure to</th><th scope="col">Worst fall</th><th scope="col">Return</th></tr></thead><tbody>{mc.filter((r) => r.confidence === 95 || r.confidence === 99).map((r) => <tr key={`${r.method}${r.confidence}`}><th scope="row">{String(r.method)}</th><td>{String(r.confidence)}%</td><td>{pct(-(r.max_drawdown as number), 0)}</td><td>{pct(r.final_return as number, 0)}</td></tr>)}</tbody></table>
      </div></div></div>
  );
}

export function States({ rows, result }: ViewProps) {
  if (!rows.length) return <Skipped reason="needs a benchmark" />;
  return <div className="rs"><Say result={result} test="regimes" /><table className="ch-rows"><thead><tr><th scope="col">Market</th><th scope="col">Days</th><th scope="col">Return</th><th scope="col">Sharpe</th><th scope="col">Skill</th></tr></thead><tbody>{rows.map((r) => <tr key={String(r.regime)}><th scope="row">{String(r.regime).replace(/^./, (c) => c.toUpperCase())}</th><td>{String(r.days)}</td><td>{pct(r.total_return as number, 0)}</td><td>{f2(r.sharpe as number)}</td><td data-tone={isNum(r.skill) ? (r.skill > 0 ? "up" : "down") : undefined}>{f2(r.skill as number)}</td></tr>)}</tbody></table></div>;
}

/** Shocks, later starts, other names and halves of the names in one table. */
export function Elsewhere({ result }: ViewProps) {
  const rel = tab(result, "related")[0], rows: [string, string, number | null, number | null][] = [
    ...tab(result, "shocks").map((r) => [String(r.shock), isNum(r.worst) ? `Down ${pct(Math.abs(r.worst), 0)}, ${r.days_back === null ? "not won back" : `won back in ${r.days_back} days`}` : `Worst fall ${pct(r.max_drawdown as number, 0)}`, null, r.total_return as number] as [string, string, number | null, number | null]),
    ...tab(result, "shifted").filter((r) => r.months_later).map((r) => [`Started ${r.months_later} months later`, String(r.start), r.sharpe as number, r.total_return as number] as [string, string, number | null, number | null]),
    ...tab(result, "unseen").map((r) => [`Half ${r.half} of the names`, `${r.names} names`, r.sharpe as number, r.total_return as number] as [string, string, number | null, number | null]),
    ...tab(result, "markets").map((r) => [String(r.name), r.reason ? String(r.reason) : `${r.names} names`, (r.sharpe as number) ?? null, (r.total_return as number) ?? null] as [string, string, number | null, number | null]),
    ...(rel ? [[`${rel.names} names it was not built on`, `${rel.first} to ${rel.last}`, rel.sharpe as number, rel.total_return as number] as [string, string, number | null, number | null]] : [])];
  if (!rows.length) return <Skipped reason="not run" />;
  return <div className="rs-scroll"><table className="ch-rows"><thead><tr><th scope="col">Case</th><th scope="col" className="ch-set">Detail</th><th scope="col">Sharpe</th><th scope="col">Return</th></tr></thead><tbody>{rows.map(([a, b, c, d]) => <tr key={a}><th scope="row">{a}</th><td className="ch-set">{b}</td><td data-tone={isNum(c) && c < 0 ? "down" : undefined}>{c === null ? "" : f2(c)}</td><td data-tone={isNum(d) && d < 0 ? "down" : undefined}>{pct(d, 0)}</td></tr>)}</tbody></table></div>;
}

export function DataFaults({ rows }: ViewProps) {
  return <table className="ch-rows"><thead><tr><th scope="col">Check</th><th scope="col">Names</th><th scope="col">Worst</th></tr></thead><tbody>{rows.map((r) => <tr key={String(r.check)}><th scope="row">{String(r.check)}</th><td data-tone={r.ok ? "up" : "down"}>{r.ok ? "None" : String(r.names)}</td><td>{r.ok ? "" : `${r.worst}, ${Number((r.size as number).toFixed(1))} ${r.unit}`}</td></tr>)}</tbody></table>;
}
