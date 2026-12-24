"use client";

import { useState } from "react";
import { Bars } from "@/charts/Bars";
import { Distribution } from "@/charts/Distribution";
import { Dumbbell } from "@/charts/Dumbbell";
import { Heatmap } from "@/charts/Heatmap";
import { TimeSeries } from "@/charts/TimeSeries";
import { XYPlot } from "@/charts/XYPlot";
import { isNum, pct } from "@/modules/research/format";
import type { ViewProps } from "@/modules/research/outputs/types";
import { Segmented } from "@/workspace/ui";
import { Skipped } from "../BacktestViews";
import { Missing, Say } from "./Say";
import { f2, nums, tab, testOf, vmeta } from "./shared";
import "../run/run.css";
import "../sweep/choice.css";
import "./validate.css";

const times = (v: number) => `${v.toFixed(2)}×`;
const Tiles = ({ items }: { items: [label: string, value: string, title?: string][] }) => <dl className="rs-tiles">{items.map(([k, v, title]) => <div key={k} title={title}><dt>{k}</dt><dd className="num">{v}</dd></div>)}</dl>;

function useShuffled({ result }: Pick<ViewProps, "result">) {
  const [what, setWhat] = useState<"rule" | "search">("rule"), one = nums(tab(result, "mcpt"), "sharpe"), all = nums(tab(result, "search"), "sharpe"), search = what === "search" && all.length > 0;
  const bar = all.length ? <Segmented label="Shuffled" value={search ? "search" : "rule"} onChange={(v) => setWhat(v as "rule" | "search")} options={[{ value: "rule", label: "This setting" }, { value: "search", label: "Whole search" }]} /> : null;
  return { one, all, search, bar, real: search ? vmeta(result).best_setting ?? 0 : vmeta(result).edge.skill_sharpe };
}
/** Skill on the real past beside the same rule, or the whole search, on shuffled ones. */
export function Shuffled({ result }: ViewProps) {
  const { one, all, search, bar, real } = useShuffled({ result });
  if (one.length < 5) return <Missing result={result} test="mcpt" />;
  return <div className="rs"><div className="va-row"><Say result={result} test={search ? "search" : "mcpt"} />{bar}</div><Distribution values={search ? all : one} observed={real} xLabel="Skill Sharpe on shuffled prices" observedLabel="Yours" height={210} /></div>;
}
/** The p value as shuffled markets are added: a line that has settled needs no more of them. */
export function ShuffledP({ result }: ViewProps) {
  const rows = tab(result, "mcpt"), bar = testOf(result, "mcpt")?.good ?? 0.05;
  if (rows.length < 5) return <Missing result={result} test="mcpt" />;
  return <div className="rs"><Say result={result} test="mcpt" /><XYPlot points={[]} lines={[{ label: "p value", color: "var(--accent)", points: rows.map((r) => ({ x: r.run as number, y: r.p_so_far as number })) }]} refY={[{ y: bar, label: `Pass, ${bar}` }]} xLabel="Shuffled markets" yLabel="p value" height={230} formatX={(v) => String(Math.round(v))} formatY={(v) => v.toFixed(2)} limits={[0, null]} /></div>;
}

export function RandomEntries({ result }: ViewProps) {
  const v = nums(tab(result, "vs_random"), "average_trade"), real = vmeta(result).random?.real;
  if (v.length < 5) return <Missing result={result} test="vs_random" />;
  return <div className="rs"><Say result={result} test="vs_random" /><Distribution values={v} observed={real ?? null} xLabel="Average trade from random entries" observedLabel="Yours" format={(x) => pct(x, Math.abs(x) < 0.1 ? 1 : 0)} height={210} /></div>;
}

export function WalkForward({ rows, result }: ViewProps) {
  if (rows.length < 2) return <Missing result={result} test="walk_forward" />;
  return <div className="rs"><Say result={result} test="walk_forward" /><div className="ch-split"><TimeSeries data={rows} height={240} refLines={[{ y: 1, dash: false, color: "var(--line-3)" }]} format={times} series={[{ key: "skill", label: "Skill", color: "var(--accent)", width: 2.2 }, { key: "oos", label: "Strategy", color: "var(--text-4)", width: 1.4 }]} /><Windows result={result} /></div></div>;
}
function Windows({ result }: Pick<ViewProps, "result">) {
  const w = tab(result, "windows"), params = Object.keys(w[0] ?? {}).filter((k) => k.startsWith("param_"));
  return <div className="rs-scroll"><table className="ch-rows"><thead><tr><th scope="col">Traded from</th>{params.map((k) => <th key={k} scope="col">{k.slice(6)}</th>)}<th scope="col">Before</th><th scope="col">After</th></tr></thead><tbody>{w.map((r) => <tr key={String(r.window)} title={`Chosen on ${r.is_from} to ${r.is_to}`}><th scope="row">{String(r.oos_from).slice(0, 7)}</th>{params.map((k) => <td key={k}>{isNum(r[k]) ? Number((r[k] as number).toFixed(3)) : "–"}</td>)}<td>{f2(r.is_sharpe as number)}</td><td data-tone={(r.oos_sharpe as number) > 0 ? "up" : "down"}>{f2(r.oos_sharpe as number)}</td></tr>)}</tbody></table></div>;
}
export function WalkBefore({ result }: ViewProps) {
  const w = tab(result, "windows");
  if (!w.length) return <Missing result={result} test="walk_forward" />;
  return <div className="rs"><Say result={result} test="walk_forward" /><Dumbbell shared aLabel="Before" bLabel="After" rows={w.map((r) => ({ label: `${String(r.oos_from).slice(0, 7)} to ${String(r.oos_to).slice(0, 7)}`, a: r.is_sharpe as number, b: r.oos_sharpe as number, format: f2 }))} /></div>;
}
/** Where each window's setting was chosen, and where it was then traded. */
export function WalkTimeline({ result }: ViewProps) {
  const w = tab(result, "windows");
  if (!w.length) return <Missing result={result} test="walk_forward" />;
  const t = (d: unknown) => Date.parse(String(d)), a = Math.min(...w.map((r) => t(r.is_from))), b = Math.max(...w.map((r) => t(r.oos_to))), at = (d: unknown) => ((t(d) - a) / (b - a)) * 100, bar = (from: unknown, to: unknown) => ({ left: `${at(from)}%`, width: `${Math.max(0.5, at(to) - at(from))}%` });
  const years = Array.from({ length: new Date(b).getUTCFullYear() - new Date(a).getUTCFullYear() + 1 }, (_, i) => new Date(a).getUTCFullYear() + i).filter((y, _, all) => y % Math.ceil(all.length / 8) === 0 && t(`${y}-01-01`) >= a);
  return (
    <div className="rs"><Say result={result} test="walk_forward" />
      <div className="va-line" role="table" aria-label="Windows">
        <div className="va-key" aria-hidden><i />Chosen on<i data-after />Traded on</div>
        {w.map((r) => <div key={String(r.window)} role="row"><span role="rowheader" className="num">{String(r.window)}</span><div role="cell"><i style={bar(r.is_from, r.is_to)} title={`Chosen on ${r.is_from} to ${r.is_to}`} /><i data-after style={bar(r.oos_from, r.oos_to)} title={`Traded on ${r.oos_from} to ${r.oos_to}`} /></div><b role="cell" className="num" data-tone={(r.oos_sharpe as number) > 0 ? "up" : "down"}>{f2(r.oos_sharpe as number)}</b></div>)}
        <div className="va-years" aria-hidden><span /><div>{years.map((y) => <span key={y} style={{ left: `${at(`${y}-01-01`)}%` }}>{y}</span>)}</div><span /></div>
      </div></div>
  );
}

/** Walk-forward across window counts and training lengths: skill kept, with a mark on every one that passes. */
export function WfMatrix({ rows, result }: ViewProps) {
  const n = vmeta(result).matrix, ws = [...new Set(rows.map((r) => r.windows as number))], xs = [...new Set(rows.map((r) => r.in_sample_x as number))], at = (w: number, x: number) => rows.find((r) => r.windows === w && r.in_sample_x === x);
  if (!rows.length) return <Skipped reason="needs at least two settings to choose from" />;
  return <div className="rs">{n ? <p className="va-say">{n.passed} of {n.of} ways to cut the history pass</p> : null}<Heatmap rows={ws.map(String)} cols={xs.map((x) => `${x}×`)} values={ws.map((w) => xs.map((x) => (at(w, x)?.wfe as number | null) ?? null))} format={(v) => pct(v, 0)} centered={false} rowTitle="Windows" colTitle="Earlier part, times a window" outline={(r, c) => at(ws[r], xs[c])?.pass === true} /></div>;
}

export function Splits({ rows, result }: ViewProps) {
  const v = nums(rows, "unseen"), folds = tab(result, "folds");
  if (v.length < 5) return <Missing result={result} test="splits" />;
  return (
    <div className="rs"><Say result={result} test="splits" /><Distribution own values={v} observed={0} tail="left" xLabel="Skill Sharpe on the unseen part" observedLabel="None" height={200} />
      {folds.length ? <table className="ch-rows"><thead><tr><th scope="col">Skill</th>{folds.map((r) => <th key={String(r.fold)} scope="col">Fifth {String(r.fold)}</th>)}</tr></thead><tbody><tr><th scope="row">Held back</th>{folds.map((r) => <td key={String(r.fold)} data-tone={(r.unseen as number) > 0 ? "up" : "down"}>{f2(r.unseen as number)}</td>)}</tr><tr><th scope="row">The rest</th>{folds.map((r) => <td key={String(r.fold)}>{f2(r.seen as number)}</td>)}</tr></tbody></table> : null}</div>
  );
}

export function Luck({ rows, result }: ViewProps) {
  const l = vmeta(result).luck, spa = testOf(result, "spa"), v = nums(rows, "sharpe");
  if (!l || v.length < 5) return <Missing result={result} test="dsr" />;
  return (
    <div className="rs"><Say result={result} test="dsr" /><Distribution values={v} observed={l.sharpe} xLabel="Best Sharpe by luck alone" observedLabel="Yours" height={220} />
      <Tiles items={[["Tries", (l.raw_trials ?? 1).toLocaleString("en-US"), "Every version and setting tested so far"], ["That differ", Math.round(l.effective_trials ?? 1).toLocaleString("en-US"), "Tries whose results move alike count as one"], ["Years needed", isNum(l.track_record_years) ? l.track_record_years.toFixed(0) : "–", "History it takes to rule out luck at this skill"], ...(spa?.value != null ? [["Best setting", `p ${spa.value.toFixed(2)}`, "Chance that the best of the settings is luck"] as [string, string, string]] : [])]} /></div>
  );
}

/** Every recombined unseen path, with the middle one and the range drawn over them. */
export function Cpcv({ rows, result }: ViewProps) {
  const c = vmeta(result).cpcv;
  if (!c || rows.length < 2) return <Skipped reason="needs at least two settings and six groups of 40 days" />;
  return <div className="rs"><p className="va-say">{c.share_positive === 1 ? "Every path" : `${Math.round(c.share_positive * c.paths)} of ${c.paths} paths`} above zero, middle Sharpe {c.median.toFixed(2)}</p>
    <TimeSeries data={rows} band={{ lo: "low", hi: "high", label: "Every path" }} height={300} refLines={[{ y: 1, dash: false, color: "var(--line-3)" }]} format={times} series={[{ key: "middle", label: "Middle path", color: "var(--accent)", width: 2.2 }]} /></div>;
}

/** How the setting that won one half of the past did in the other half, against all the settings it beat. */
export function Overfit({ rows, result }: ViewProps) {
  const v = nums(rows, "share_beaten"), pbo = vmeta(result).pbo;
  if (v.length < 4 || !isNum(pbo)) return <Skipped reason="needs at least eight settings" />;
  return <div className="rs"><p className="va-say">The winner fell into the worse half in {pct(pbo, 0)} of splits</p><Distribution own values={v} observed={0.5} tail="left" xLabel="Settings it still beat, unseen" observedLabel="Half" format={(x) => pct(x, 0)} height={290} /></div>;
}
export function OverfitPairs({ rows }: ViewProps) {
  if (rows.length < 4) return <Skipped reason="needs at least eight settings" />;
  return <XYPlot points={rows.map((r) => ({ x: r.is_sharpe as number, y: r.oos_sharpe as number }))} xLabel="Winner's Sharpe where it was chosen" yLabel="Unseen" refY={[{ y: 0 }]} diagonal height={250} formatX={f2} formatY={f2} />;
}

/** The chance that this much history shows a strategy that really has each Sharpe. */
export function Power({ result }: ViewProps) {
  const p = vmeta(result).power, rows = tab(result, "power"), years = result.charts.power_years as Record<string, number>[] | undefined;
  if (!p || !years?.length) return <Skipped reason="not run" />;
  const keys = Object.keys(years[0]).filter((k) => k.startsWith("sharpe_")), mid = rows[Math.min(1, rows.length - 1)];
  return (
    <div className="rs">{mid ? <p className="va-say">A true Sharpe of {f2(mid.true_sharpe as number)} shows in {pct(mid.detected as number, 0)} of {p.years.toFixed(0)}-year histories</p> : null}
      <XYPlot points={[]} height={210} lines={keys.map((k, i) => ({ label: `Sharpe ${k.slice(7)}`, color: i === Math.min(1, keys.length - 1) ? "var(--accent)" : ["var(--text-4)", "var(--s2)", "var(--s3)", "var(--s4)"][i % 4], points: years.map((r) => ({ x: r.years, y: r[k] })) }))} refX={[{ x: p.years, label: "Yours", color: "var(--text-2)" }]} refY={[{ y: 0.8, color: "var(--text-4)" }]} xLabel="Years of history" yLabel="Chance to see it" limits={[0, 1]} formatX={(v) => String(Math.round(v))} formatY={(v) => pct(v, 0)} />
      <Tiles items={rows.slice(0, 4).map((r) => [`Sharpe ${r.true_sharpe}`, `${Math.ceil(r.years_needed as number)} years`, "History needed to see it four times in five"])} /></div>
  );
}

/** The result without its best days, year or name, and whether the skill is running out. */
export function Hangs({ rows, result }: ViewProps) {
  const f = vmeta(result).fading, say = (v: number, unit: unknown) => (unit === "money" ? Math.round(v).toLocaleString("en-US") : pct(v, 0)), most = Math.max(1, ...rows.map((r) => Math.abs(r.kept as number)));
  return (
    <div className="ch-split va-even">
      <table className="ch-rows va-kept"><thead><tr><th scope="col">Without</th><th scope="col" className="ch-set">Kept</th><th /></tr></thead><tbody>{rows.map((r) => { const k = r.kept as number; return <tr key={String(r.without)} title={`${say(r.left as number, r.unit)} of ${say(r.of as number, r.unit)}`}><th scope="row">{String(r.without).replace(/^./, (c) => c.toUpperCase())}</th><td><i data-lost={k <= 0 || undefined} style={{ width: `${Math.max(1, (Math.max(0, k) / most) * 100)}%` }} /></td><td data-tone={k <= 0 ? "down" : undefined}>{pct(k, 0)}</td></tr>; })}</tbody></table>
      {f ? <div className="rs"><p className="va-say">{f.p < 0.1 ? "Skill is fading" : "No sign of fading"}: {f2(f.first)}, then {f2(f.second)}{(f as { cut?: string }).cut ? ` from ${(f as { cut?: string }).cut!.slice(0, 7)}` : ""}</p><Bars bars={f.years.map((y) => ({ label: String(y.year), value: y.skill }))} format={(v) => pct(v, 0)} height={190} yLabel="Skill" valueLabels={false} /></div> : null}</div>
  );
}
