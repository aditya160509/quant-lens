"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import { SERIES } from "@/charts/core";
import { TimeSeries } from "@/charts/TimeSeries";
import { minMax, tradeSummary } from "./devStats";
import type { CellPlot } from "./devTypes";
import { MIN_TRADES, type Stat, StatStrip } from "./RunSummary";

export const show = (v: unknown) => (v === null || v === undefined ? "—" : typeof v === "number" ? (Number.isInteger(v) ? String(v) : v.toFixed(4)) : typeof v === "object" ? JSON.stringify(v) : String(v));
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
  const [d, setD] = useState("");
  useEffect(() => { const on = (e: Event) => setD((e as CustomEvent<string>).detail); window.addEventListener("studio:cursor-date", on); return () => window.removeEventListener("studio:cursor-date", on); }, []);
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

/** The preview at a glance: figures, then P&L trade by trade. After a re-run the figures that moved show by how much. */
export function PreviewSummary({ trades, totalReturn }: { trades: Record<string, unknown>[]; totalReturn?: number }) {
  const s = useMemo(() => tradeSummary(trades), [trades]);
  const last = useRef<typeof s | null>(null);
  const [diff, setDiff] = useState<Record<string, string>>({});
  useEffect(() => {
    const p = last.current; last.current = s;
    if (!p?.trades || !s.trades) return;
    const sign = (v: number, f: (x: number) => string) => (v ? `${v > 0 ? "+" : "−"}${f(Math.abs(v))}` : "");
    setDiff({
      "Net P&L": sign(s.net - p.net, money), "Max drawdown": sign(s.maxdd - p.maxdd, money), Trades: sign(s.trades - p.trades, String),
      "Win rate": s.win !== null && p.win !== null ? sign(Math.round((s.win - p.win) * 100), (x) => `${x} pts`) : "",
    });
    const t = setTimeout(() => setDiff({}), 3000); return () => clearTimeout(t);
  }, [s]);
  const few = s.trades < MIN_TRADES, thin = (v: Omit<Stat, "label">): Omit<Stat, "label"> => (few ? { value: "n/a", muted: true, title: `${s.trades} trade${s.trades === 1 ? "" : "s"}: too few for this ratio` } : v);
  const stats: Stat[] = [
    ...(totalReturn == null ? [] : [{ label: "Return", value: pct(totalReturn), tone: totalReturn >= 0 ? "up" as const : "down" as const, title: "On the whole account" }]),
    { label: "Net P&L", value: money(s.net), tone: s.net >= 0 ? "up" : "down", sub: diff["Net P&L"] }, { label: "Max drawdown", value: money(s.maxdd), tone: s.maxdd < 0 ? "down" : null, sub: diff["Max drawdown"], title: "Of closed P&L" },
    { label: "Trades", value: String(s.trades), sub: diff.Trades },
    { label: "Win rate", ...thin({ value: s.win === null ? "–" : `${(s.win * 100).toFixed(0)}%`, sub: diff["Win rate"] }) },
    { label: "Profit factor", ...thin({ value: s.pf === null ? "–" : s.pf.toFixed(2), tone: s.pf === null ? null : s.pf >= 1 ? "up" : "down" }) },
    { label: "Average trade", ...thin({ value: s.avg === null ? "–" : money(s.avg), tone: s.avg === null ? null : s.avg >= 0 ? "up" : "down" }) },
  ];
  return <>
    <StatStrip stats={stats} />
    {s.curve.length > 1 ? <div className="dv-plot"><TimeSeries data={s.curve} series={[{ key: "net", label: "Closed P&L", color: "var(--s1)" }, { key: "dd", label: "Drawdown", color: "var(--down)" }]} height={170} /></div> : null}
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
