"use client";

import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import { Settings2, X } from "@/kit/icons";
import { useDeferredValue, useMemo, useState } from "react";
import { useChartScope } from "@/charts/ChartScope";
import { PopMenu, Segmented, type MenuAt } from "@/workspace/ui";
import { calculate } from "@/modules/research/outputs/columns";
import type { ViewProps } from "@/modules/research/outputs/types";
import { studio } from "../../api";
import { metaOf } from "../../types";
import { useKept } from "../validate/ask";
import { DEFAULT_STATS, formatStat, GROUPS, MAX_STATS, ownKey, savedStats, saveStats, STAT, STATS, toneOf, type OwnStat } from "./stats";
import "./run.css";
import "./asks.css";

type Side = "all" | "long" | "short";
type Slice = { from: string; to: string; sessions: number; metrics: Record<string, number | null> };
const DAY = 864e5;
const iso = (t: number) => new Date(t).toISOString().slice(0, 10);

const RANGED: Record<string, unknown> = { sure: 0.9, runs: 1000, block: 20 };

/** The run in numbers: any statistics you pick or write, for the dates zoomed on any chart of this page and for one side or both. */
export function RunStats({ result }: ViewProps) {
  const m = metaOf(result), job = (result.meta as { run?: { id?: string } }).run?.id;
  const scope = useChartScope();
  const [side, setSide] = useState<Side>("all");
  const [picked, setPicked] = useState(savedStats);
  const [every, setEvery] = useState(false);
  const [menu, setMenu] = useState<MenuAt | null>(null);
  const [o, keep] = useKept<{ own: OwnStat[]; ranges: boolean }>("stats", { own: [], ranges: false });
  const [first, last] = m.period, t0 = Date.parse(first), t1 = Date.parse(last);
  const range = useDeferredValue(scope?.range ?? null);
  const start = range ? iso(Math.max(range[0], t0)) : null, end = range ? iso(Math.min(range[1], t1)) : null;
  const whole = side === "all" && !range;
  const slice = useQuery({
    queryKey: ["studio", "stats", job, start, end, side], enabled: !whole && !!job, staleTime: Infinity, retry: false, placeholderData: (old) => old,
    queryFn: () => studio<Slice>("GET", `/jobs/${job}/stats?${new URLSearchParams({ side, ...(start && end ? { start, end } : {}) })}`),
  });
  const drawn = useQuery({ queryKey: ["studio", "stat-ranges", job], enabled: o.ranges && !!job, staleTime: Infinity, retry: false, queryFn: () => studio<{ tables: { stat_ranges: { metric: string; low: number; high: number }[] } }>("POST", `/jobs/${job}/ask/ranges`, { options: RANGED }) });
  const wide = useMemo(() => (o.ranges && whole ? new Map((drawn.data?.tables.stat_ranges ?? []).map((r) => [r.metric, r])) : null), [o.ranges, whole, drawn.data]);
  const values = whole ? m.metrics : slice.data?.metrics ?? {};
  const split = (result.tables.side_stats ?? []) as { side: string; count?: number }[];
  const count = (s: string) => Number(split.find((r) => r.side === s)?.count ?? 0);
  const spans = ([["All", null], ["10Y", 10], ["5Y", 5], ["3Y", 3], ["1Y", 1]] as [string, number | null][]).filter(([, y]) => y === null || (t1 - t0) / DAY / 365.25 > y);
  const span = !range ? "All" : spans.find(([, y]) => y !== null && Math.abs(range[1] - t1) < DAY && Math.abs(range[0] - (t1 - y * 365.25 * DAY)) < 2 * DAY)?.[0] ?? "";
  const pick = (next: string[]) => { if (next.length) { setPicked(next); saveStats(next); } };
  const toggle = (key: string) => pick(picked.includes(key) ? picked.filter((k) => k !== key) : picked.length < MAX_STATS ? [...picked, key] : picked);
  const own = (key: string) => o.own.find((x) => ownKey(x.name) === key);
  const cell = (key: string) => {
    const d = STAT[key], mine = own(key);
    if (!d) return mine ? <div key={key} title={mine.expr}><dt>{mine.name}</dt><dd className="num">{worked(mine.expr, values)}</dd>{whole ? null : <dd className="rs-was num">{worked(mine.expr, m.metrics)}</dd>}</div> : null;
    const v = values[key], r = wide?.get(key);
    return <div key={key} title={d.how}><dt>{d.label}</dt><dd className="num" data-tone={toneOf(d, v) ?? undefined}>{formatStat(d, v)}</dd>{whole ? null : <dd className="rs-was num">{formatStat(d, m.metrics[key])}</dd>}{r ? <dd className="as-range num">{formatStat(d, r.low)} to {formatStat(d, r.high)}</dd> : null}</div>;
  };
  return (
    <div className="rs as-stats" aria-busy={slice.isFetching || drawn.isFetching || undefined}>
      <div className="rs-bar">
        {count("long") && count("short") ? <Segmented label="Side" value={side} onChange={(v) => setSide(v)} options={[{ value: "all", label: "All" }, { value: "long", label: "Long" }, { value: "short", label: "Short" }]} /> : null}
        {scope && spans.length > 1 ? <Segmented label="Dates" value={span} onChange={(v) => { const y = spans.find(([l]) => l === v)?.[1]; scope.setRange(y ? [t1 - y * 365.25 * DAY, t1] : null); }} options={spans.map(([l]) => ({ value: l, label: l }))} /> : null}
        <span className="rs-dates num">{whole ? null : `${start ?? first} to ${end ?? last}`}</span>
        <button type="button" className="btn sm ghost" aria-pressed={every} onClick={() => setEvery((v) => !v)}>Every statistic</button>
        <button type="button" className="btn sm ghost" aria-label="Choose statistics" title="Choose statistics" onClick={(e) => { const r = e.currentTarget.getBoundingClientRect(); setMenu({ x: r.right - 370, y: r.bottom + 4 }); }}><Settings2 size={14} /></button>
      </div>
      {slice.error && !whole ? <p className="st-skip" role="status">{(slice.error as Error).message}</p> : null}
      {every ? <div className="rs-all">{GROUPS.map((g) => <section key={g}><h4>{g}</h4><dl>{STATS.filter((d) => d.group === g && (d.key in values || d.key in m.metrics)).map((d) => cell(d.key))}</dl></section>)}{o.own.length ? <section><h4>Mine</h4><dl>{o.own.map((x) => cell(ownKey(x.name)))}</dl></section> : null}</div>
        : <dl className="rs-tiles">{picked.map(cell)}</dl>}
      <PopMenu at={menu} onClose={() => setMenu(null)} width={370} sticky>
        <div className="rs-pick">
          <label className="as-switch">Range of each, 9 in 10<input type="checkbox" className="switch" checked={o.ranges} onChange={(e) => keep({ ranges: e.target.checked })} /></label>
          <Write names={Object.keys(m.metrics)} values={m.metrics} own={o.own} picked={picked} toggle={toggle} full={picked.length >= MAX_STATS} onKeep={(x) => { keep({ own: [...o.own.filter((y) => y.name !== x.name), x] }); if (!picked.includes(ownKey(x.name)) && picked.length < MAX_STATS) pick([...picked, ownKey(x.name)]); }} onForget={(name) => { keep({ own: o.own.filter((y) => y.name !== name) }); const left = picked.filter((k) => k !== ownKey(name)); pick(left.length ? left : DEFAULT_STATS); }} />
          {GROUPS.map((g) => <fieldset key={g}><legend>{g}</legend>{STATS.filter((d) => d.group === g).map((d) => (
            <label key={d.key} title={d.how}><input type="checkbox" checked={picked.includes(d.key)} disabled={!picked.includes(d.key) && picked.length >= MAX_STATS} onChange={() => toggle(d.key)} />{d.label}</label>
          ))}</fieldset>)}
          <button type="button" className="btn sm" onClick={() => pick(DEFAULT_STATS)}>Reset</button>
        </div>
      </PopMenu>
    </div>
  );
}

/** A formula over the run's statistics, worked out by the same reader the charts use. */
const answerOf = (expr: string, values: Record<string, number | null>) => calculate(expr, [values])[0];
function worked(expr: string, values: Record<string, number | null>) {
  try { const v = answerOf(expr, values); return v === null ? "–" : Number(v.toPrecision(4)).toLocaleString("en-US", { maximumFractionDigits: 4 }); } catch { return "–"; }
}
/** Statistics of the reader's own: a name, a formula, and what it reads on this run. */
function Write({ names, values, own, picked, full, toggle, onKeep, onForget }: { names: string[]; values: Record<string, number | null>; own: OwnStat[]; picked: string[]; full: boolean; toggle: (key: string) => void; onKeep: (x: OwnStat) => void; onForget: (name: string) => void }) {
  const [name, setName] = useState(""), [expr, setExpr] = useState("");
  let said = "", fine = false;
  if (expr.trim()) { try { said = String(answerOf(expr, values) ?? "–"); fine = true; } catch (e) { said = (e as Error).message; } }
  return (
    <fieldset><legend>Mine</legend>
      {own.map((x) => <label key={x.name} title={x.expr}><input type="checkbox" checked={picked.includes(ownKey(x.name))} disabled={!picked.includes(ownKey(x.name)) && full} onChange={() => toggle(ownKey(x.name))} /><span className="as-grow">{x.name}</span><button type="button" className="icon-btn" aria-label={`Remove ${x.name}`} title="Remove" onClick={() => onForget(x.name)}><X size={12} /></button></label>)}
      <form className="as-write" onSubmit={(e) => { e.preventDefault(); if (fine && name.trim()) { onKeep({ name: name.trim(), expr: expr.trim() }); setName(""); setExpr(""); } }}>
        <input className="input sm" aria-label="Name" placeholder="Name" value={name} maxLength={40} onChange={(e) => setName(e.target.value)} />
        <input className="input sm" aria-label="Formula" placeholder="cagr / ulcer * win_rate" list="stat-names" spellCheck={false} value={expr} onChange={(e) => setExpr(e.target.value)} />
        <datalist id="stat-names">{names.map((n) => <option key={n} value={n} />)}</datalist>
        {said ? <span className={fine ? "num" : "as-bad"} role="status">{fine ? worked(expr, values) : said}</span> : null}<button className="btn sm" disabled={!fine || !name.trim()}>Add</button>
      </form></fieldset>
  );
}

const LEVEL: Record<string, string> = { high: "var(--down)", medium: "var(--warn)", low: "var(--text-4)" };
/** Every reason to doubt this run in one list, worst first. */
export function RunWarnings({ rows }: ViewProps) {
  if (!rows.length) return <p className="st-skip" role="status">Nothing to flag</p>;
  return <ul className="rs-warn">{rows.map((r) => <li key={String(r.warning)}><i style={{ background: LEVEL[String(r.level)] }} aria-label={String(r.level)} /><b>{String(r.warning)}</b><span>{String(r.detail)}{r.fix ? <em>{String(r.fix)}</em> : null}</span>{r.symbol && r.date ? <Link href={`/studio/chart?symbol=${encodeURIComponent(String(r.symbol))}&at=${String(r.date)}`}>{String(r.symbol)}, {String(r.date)}</Link> : null}</li>)}</ul>;
}
