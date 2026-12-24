"use client";

import { useQuery } from "@tanstack/react-query";
import { Settings2 } from "lucide-react";
import { useDeferredValue, useMemo, useState } from "react";
import { useChartScope } from "@/charts/ChartScope";
import { PopMenu, Segmented, type MenuAt } from "@/workspace/ui";
import type { ViewProps } from "@/modules/research/outputs/types";
import { studio } from "../../api";
import { metaOf } from "../../types";
import { DEFAULT_STATS, formatStat, GROUPS, MAX_STATS, savedStats, saveStats, STAT, STATS, toneOf } from "./stats";
import "./run.css";

type Side = "all" | "long" | "short";
type Slice = { from: string; to: string; sessions: number; metrics: Record<string, number | null> };
const DAY = 864e5;
const iso = (t: number) => new Date(t).toISOString().slice(0, 10);

/** The run in numbers: any statistics you pick, for the dates zoomed on any chart of this page and for one side or both. */
export function RunStats({ result }: ViewProps) {
  const m = metaOf(result), job = (result.meta as { run?: { id?: string } }).run?.id;
  const scope = useChartScope();
  const [side, setSide] = useState<Side>("all");
  const [picked, setPicked] = useState(savedStats);
  const [every, setEvery] = useState(false);
  const [menu, setMenu] = useState<MenuAt | null>(null);
  const [first, last] = m.period, t0 = Date.parse(first), t1 = Date.parse(last);
  const range = useDeferredValue(scope?.range ?? null);
  const start = range ? iso(Math.max(range[0], t0)) : null, end = range ? iso(Math.min(range[1], t1)) : null;
  const whole = side === "all" && !range;
  const slice = useQuery({
    queryKey: ["studio", "stats", job, start, end, side], enabled: !whole && !!job, staleTime: Infinity, retry: false, placeholderData: (old) => old,
    queryFn: () => studio<Slice>("GET", `/jobs/${job}/stats?${new URLSearchParams({ side, ...(start && end ? { start, end } : {}) })}`),
  });
  const values = whole ? m.metrics : slice.data?.metrics ?? {};
  const split = (result.tables.side_stats ?? []) as { side: string; count?: number }[];
  const count = (s: string) => Number(split.find((r) => r.side === s)?.count ?? 0);
  const spans = useMemo(() => [["All", null], ["10Y", 10], ["5Y", 5], ["3Y", 3], ["1Y", 1]].filter(([, y]) => y === null || (t1 - t0) / DAY / 365.25 > Number(y)) as [string, number | null][], [t0, t1]);
  const span = !range ? "All" : spans.find(([, y]) => y !== null && Math.abs(range[1] - t1) < DAY && Math.abs(range[0] - (t1 - y * 365.25 * DAY)) < 2 * DAY)?.[0] ?? "";
  const toggle = (key: string) => { const next = picked.includes(key) ? picked.filter((k) => k !== key) : picked.length < MAX_STATS ? [...picked, key] : picked; if (next.length) { setPicked(next); saveStats(next); } };
  const cell = (key: string) => {
    const d = STAT[key], v = values[key];
    return <div key={key} title={d.how}><dt>{d.label}</dt><dd className="num" data-tone={toneOf(d, v) ?? undefined}>{formatStat(d, v)}</dd>{whole ? null : <dd className="rs-was num">{formatStat(d, m.metrics[key])}</dd>}</div>;
  };
  return (
    <div className="rs" aria-busy={slice.isFetching || undefined}>
      <div className="rs-bar">
        {count("long") && count("short") ? <Segmented label="Side" value={side} onChange={(v) => setSide(v)} options={[{ value: "all", label: "All" }, { value: "long", label: "Long" }, { value: "short", label: "Short" }]} /> : null}
        {scope && spans.length > 1 ? <Segmented label="Dates" value={span} onChange={(v) => { const y = spans.find(([l]) => l === v)?.[1]; scope.setRange(y ? [t1 - y * 365.25 * DAY, t1] : null); }} options={spans.map(([l]) => ({ value: l, label: l }))} /> : null}
        <span className="rs-dates num">{start ?? first} to {end ?? last}</span>
        <button type="button" className="btn sm ghost" aria-pressed={every} onClick={() => setEvery((v) => !v)}>Every statistic</button>
        <button type="button" className="btn sm ghost" aria-label="Choose statistics" title="Choose statistics" onClick={(e) => { const r = e.currentTarget.getBoundingClientRect(); setMenu({ x: r.right - 280, y: r.bottom + 4 }); }}><Settings2 size={14} /></button>
      </div>
      {slice.error && !whole ? <p className="st-skip" role="status">{(slice.error as Error).message}</p> : null}
      {every ? <div className="rs-all">{GROUPS.map((g) => <section key={g}><h4>{g}</h4><dl>{STATS.filter((d) => d.group === g && (d.key in values || d.key in m.metrics)).map((d) => cell(d.key))}</dl></section>)}</div>
        : <dl className="rs-tiles">{picked.map(cell)}</dl>}
      <PopMenu at={menu} onClose={() => setMenu(null)} width={280} sticky>
        <div className="rs-pick">
          {GROUPS.map((g) => <fieldset key={g}><legend>{g}</legend>{STATS.filter((d) => d.group === g).map((d) => (
            <label key={d.key} title={d.how}><input type="checkbox" checked={picked.includes(d.key)} disabled={!picked.includes(d.key) && picked.length >= MAX_STATS} onChange={() => toggle(d.key)} />{d.label}</label>
          ))}</fieldset>)}
          <button type="button" className="btn sm" onClick={() => { setPicked(DEFAULT_STATS); saveStats(DEFAULT_STATS); }}>Reset</button>
        </div>
      </PopMenu>
    </div>
  );
}

const LEVEL: Record<string, string> = { high: "var(--down)", medium: "var(--warn)", low: "var(--text-4)" };
/** Every reason to doubt this run in one list, worst first. */
export function RunWarnings({ rows }: ViewProps) {
  if (!rows.length) return <p className="st-skip" role="status">Nothing to flag</p>;
  return <ul className="rs-warn">{rows.map((r) => <li key={String(r.warning)}><i style={{ background: LEVEL[String(r.level)] }} aria-label={String(r.level)} /><b>{String(r.warning)}</b><span>{String(r.detail)}</span></li>)}</ul>;
}
