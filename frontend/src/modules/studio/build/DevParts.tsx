"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import { useCursorDate } from "./trace";
import { SERIES } from "@/charts/core";
import { TimeSeries } from "@/charts/TimeSeries";
import { minMax, tradeSummary } from "./devStats";
import type { DevPreview, CellPlot } from "./devTypes";
import { MIN_TRADES, type Stat, StatStrip } from "./RunSummary";

export const show = (v: unknown) => (v === null || v === undefined ? "–" : typeof v === "number" ? v.toLocaleString("en-US", { maximumFractionDigits: Math.abs(v) >= 1000 ? 2 : 4 }).replace("-", "−") : typeof v === "object" ? JSON.stringify(v) : String(v));
export const pct = (v?: number) => (v === undefined ? "–" : `${v >= 0 ? "+" : "−"}${Math.abs(v * 100).toFixed(1)}%`);
export const money = (v: number) => `${v < 0 ? "−" : ""}$${Math.abs(v).toLocaleString(undefined, { maximumFractionDigits: 0 })}`;
/** Icicle chart: one row per stack depth, width = inclusive seconds; callees sit inside their caller's span. */
export function Flame({ stacks }: { stacks: { path: string[]; seconds: number }[] }) {
  type N = { name: string; sec: number; kids: Map<string, N> };
  const root: N = { name: "", sec: 0, kids: new Map() };
  for (const { path, seconds } of stacks) {
    let n = root; // stacks are inclusive per path: a node's width is its own entry
    for (const f of path) { let k = n.kids.get(f); if (!k) { k = { name: f, sec: 0, kids: new Map() }; n.kids.set(f, k); } n = k; }
    n.sec = seconds;
  }
  const rows: { name: string; left: number; width: number; sec: number }[][] = [];
  const total = [...root.kids.values()].reduce((a, k) => a + k.sec, 0) || 1;
  const walk = (n: N, depth: number, left: number) => { let x = left; for (const k of [...n.kids.values()].sort((a, b) => b.sec - a.sec)) { (rows[depth] ??= []).push({ name: k.name, left: x, width: k.sec / total, sec: k.sec }); walk(k, depth + 1, x); x += k.sec / total; } };
  walk(root, 0, 0);
  return <div className="dv-flame">{rows.map((row, d) => <div key={d} className="dv-flame-row">{row.map((c, i) => <div key={i} title={`${c.name}  ${c.sec.toFixed(4)} s`} style={{ left: `${c.left * 100}%`, width: `${Math.max(c.width * 100, 0.2)}%` }}>{c.name}</div>)}</div>)}</div>;
}
/** The chart's crosshair date in the status bar (listens to studio:cursor-date, so DevIDE does not re-render on mouse moves). */
export function CursorDate() {
  const d = useCursorDate();
  return d ? <span title="Chart cursor date">{d}</span> : null;
}
/** plot() output from a cell or the Console's Python session. */
export function CellPlots({ plots }: { plots?: CellPlot[] }) {
  return <>{(plots ?? []).map((p, i) => {
    const keys = Object.keys(p.series);
    return <div key={i} className="dv-plot"><b>{p.name}</b><TimeSeries data={p.x.map((d, j) => ({ date: d, ...Object.fromEntries(keys.map((k) => [k, p.series[k]![j]])) }))} series={keys.map((k, j) => ({ key: k, label: k, color: SERIES[j % SERIES.length]! }))} height={180} legend={keys.length > 1} /></div>;
  })}</>;
}
/** What a pane shows when it has nothing yet: one line and the button that fills it. */
export function Empty({ text, action, onAction }: { text: string; action?: string; onAction?: () => void }) {
  return <div className="dv-none"><p>{text}</p>{action && onAction ? <button type="button" className="btn sm" onClick={onAction}>{action}</button> : null}</div>;
}

const thin = (n: number, s: Omit<Stat, "label">): Omit<Stat, "label"> => (n < MIN_TRADES ? { value: "n/a", muted: true, title: `${n} trade${n === 1 ? "" : "s"}: too few for this ratio` } : s);
/** The preview at a glance: the account over the window, against holding the name. After a re-run the figures that moved show by how much. */
export function PreviewSummary({ prev }: { prev: DevPreview }) {
  const now = useMemo(() => {
    const t = tradeSummary(prev.trades), first = prev.bars?.[0]?.close, close = new Map(prev.bars?.map((b) => [b.date, b.close])), one = (prev.symbols?.length ?? 1) === 1 && first;
    let peak = 1, fall = 0, held = 1;
    const curve = (prev.equity ?? []).map((e) => { peak = Math.max(peak, e.strategy); fall = Math.min(fall, e.strategy / peak - 1); held = one ? (close.get(e.date) ?? held * first) / first : 1; return { date: e.date, strategy: e.strategy - 1, ...(one ? { hold: held - 1 } : {}) }; });
    const each = prev.trades.map((x) => Number(x.return)).filter(Number.isFinite);
    return { t, curve, fall, hold: one ? held - 1 : null, total: prev.total_return ?? 0, avg: each.length ? each.reduce((a, b) => a + b, 0) / each.length : 0 };
  }, [prev]);
  const last = useRef<typeof now | null>(null);
  const [diff, setDiff] = useState<Record<string, string>>({});
  useEffect(() => {
    const was = last.current; last.current = now;
    if (!was) return;
    const pts = (a: number, b: number) => (Math.abs(a - b) < 5e-4 ? "" : `${a > b ? "+" : "−"}${Math.abs((a - b) * 100).toFixed(1)} pts`), n = now.t.trades - was.t.trades;
    setDiff({ Return: pts(now.total, was.total), "Max drawdown": pts(now.fall, was.fall), Trades: n ? `${n > 0 ? "+" : "−"}${Math.abs(n)}` : "" });
    const t = setTimeout(() => setDiff({}), 3000); return () => clearTimeout(t);
  }, [now]);
  const { t, curve } = now, name = prev.symbols?.[0] ?? "the name";
  const stats: Stat[] = [
    { label: "Return", value: pct(now.total), tone: now.total >= 0 ? "up" : "down", sub: diff.Return, title: "The account over this window" },
    ...(now.hold === null ? [] : [{ label: `Holding ${name}`, value: pct(now.hold) }]),
    { label: "Max drawdown", value: pct(now.fall), tone: now.fall < 0 ? "down" : null, sub: diff["Max drawdown"] },
    { label: "Trades", value: String(t.trades), sub: diff.Trades },
    { label: "Win rate", ...thin(t.trades, { value: `${((t.win ?? 0) * 100).toFixed(0)}%` }) },
    { label: "Profit factor", ...thin(t.trades, { value: t.pf === null ? "–" : t.pf.toFixed(2) }) },
    { label: "Average trade", ...thin(t.trades, { value: pct(now.avg), tone: now.avg >= 0 ? "up" : "down" }) },
  ];
  return <>
    <StatStrip stats={stats} />
    {curve.length > 1 ? <div className="dv-plot"><TimeSeries data={curve} series={[{ key: "strategy", label: "Strategy", color: SERIES[0] }, ...(now.hold === null ? [] : [{ key: "hold", label: `Holding ${name}`, color: "var(--text-3)" }])]} height={190} format={(v) => `${(v * 100).toFixed(0)}%`.replace("-", "−")} /></div> : null}
  </>;
}
type VarTable = { shape: number[]; columns: string[]; dtypes: string[]; summary: ({ min?: number; max?: number; mean?: number; missing: number } | null)[]; spark: ((number | null)[] | null)[];
  head: unknown[][]; head_index: (string | number)[]; index: (string | number)[]; rows: unknown[][] };
export const tableOf = (v: unknown) => (v && typeof v === "object" && "__table__" in v ? (v as { __table__: VarTable }).__table__ : null);
/** Variable explorer: a DataFrame, Series or array local with types, a summary, a sparkline, and its first and last rows. */
export function VarGrid({ t, open }: { t: VarTable; open?: boolean }) {
  const row = (r: unknown[], i: string | number) => <tr key={`r${i}`}><th>{i}</th>{r.map((x, j) => <td key={j}>{show(x)}</td>)}</tr>;
  return (
    <details className="dv-vgrid" open={open}><summary>{t.shape.join(" × ")}</summary>
      <div><table>
        <thead><tr><th />{t.columns.map((c, j) => <th key={c} title={t.dtypes[j]}>{c}<small>{t.dtypes[j]}</small></th>)}</tr></thead>
        {t.shape[0] > 10 ? <tbody className="dv-vsum">
          <tr><th>min · max</th>{t.summary.map((m, j) => <td key={j}>{m?.min !== undefined ? `${show(m.min)} · ${show(m.max)}` : "—"}</td>)}</tr>
          <tr><th>mean</th>{t.summary.map((m, j) => <td key={j}>{show(m?.mean)}</td>)}</tr>
          <tr><th>missing</th>{t.summary.map((m, j) => <td key={j}>{m ? m.missing : "—"}</td>)}</tr>
          <tr><th />{t.spark.map((v, j) => <td key={j}>{(v?.filter((x) => x !== null).length ?? 0) > 1 ? <Spark values={v!.filter((x): x is number => x !== null)} /> : null}</td>)}</tr>
        </tbody> : null}
        <tbody>{t.head.map((r, i) => row(r, t.head_index[i]))}{t.head.length ? <tr className="dv-vgap"><th>…</th>{t.columns.map((c) => <td key={c} />)}</tr> : null}{t.rows.map((r, i) => row(r, t.index[i]))}</tbody>
      </table></div>
    </details>
  );
}
export function KV({ rows }: { rows: Record<string, unknown> }) {
  return <dl className="dv-kv">{Object.entries(rows).map(([k, v]) => { const t = tableOf(v); return <div key={k}><dt>{k}</dt><dd data-num={typeof v === "number" || undefined}>{t ? <VarGrid t={t} /> : show(v)}</dd></div>; })}</dl>;
}
export function Spark({ values }: { values: number[] }) {
  const [lo, hi] = minMax(values), w = 120, h = 22;
  const d = values.map((v, i) => `${i ? "L" : "M"}${(i / (values.length - 1)) * w},${h - ((v - lo) / (hi - lo || 1)) * h}`).join("");
  return <svg className="dv-spark" width={w} height={h} viewBox={`0 0 ${w} ${h}`} aria-hidden><path d={d} fill="none" stroke={values.at(-1)! >= values[0] ? "var(--up)" : "var(--down)"} strokeWidth="1.5" /></svg>;
}
/** Find every match of a query in the project files. */
export function finder(query: string, opt: { regex: boolean; caseSensitive: boolean; word: boolean }): RegExp | null {
  if (!query) return null;
  try {
    const body = opt.regex ? query : query.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
    return new RegExp(opt.word ? `\\b(?:${body})\\b` : body, opt.caseSensitive ? "g" : "gi");
  } catch { return null; }
}
