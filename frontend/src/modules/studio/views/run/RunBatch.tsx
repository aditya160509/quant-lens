"use client";

import { useQueries } from "@tanstack/react-query";
import { Play, Plus, X } from "@/kit/icons";
import Link from "next/link";
import { useMemo, useState } from "react";
import toast from "react-hot-toast";
import { TimeSeries } from "@/charts/TimeSeries";
import { downloadCsv } from "@/charts/export";
import type { ViewProps } from "@/modules/research/outputs/types";
import { studio } from "../../api";
import { metaOf } from "../../types";
import { formatStat, savedStats, STAT, toneOf } from "./stats";
import "./run.css";

type Payload = Record<string, unknown>;
type Variant = { name: string; names: string; start: string; end: string; cost_profile: string; fill: string };
type Launched = { job: string; name: string };
type Summary = { status: string; error?: string | null; progress?: { percent?: number } | null; summary?: { metrics: Record<string, number | null>; total_return: number; period: [string, string]; curve: { date: string; value: number }[] } };
const FILLS = [["next_open", "Next open"], ["next_close", "Next close"], ["next_average", "Next average"], ["same_close", "Same close"]];
const COSTS = ["US retail", "By order size", "US per share", "Small caps", "Crypto taker", "Zero (costs off)"];
const MAX = 24;

const variantOf = (p: Payload, period: [string, string]): Variant => ({ name: "This run", names: Array.isArray(p.symbols) && p.symbols.length ? p.symbols.join(" ") : `top ${String(p.top_n ?? 100)}`, start: String(p.start || period[0]), end: String(p.end || ""), cost_profile: String(p.cost_profile ?? "US retail"), fill: String(p.fill ?? "next_open") });
function payloadOf(base: Payload, v: Variant): Payload {
  const top = /^top\s+(\d+)$/i.exec(v.names.trim());
  return { ...base, symbols: top ? [] : v.names.split(/[\s,]+/).filter(Boolean).map((s) => s.toUpperCase()), ...(top ? { top_n: Number(top[1]) } : {}), start: v.start || null, end: v.end || null, cost_profile: v.cost_profile, fill: v.fill };
}

/** Several runs of this strategy at once: other names, dates, costs or fills, compared in one table and on one chart. */
export function RunBatch({ result }: ViewProps) {
  const m = metaOf(result), base = ((result.meta as { run?: { payload?: Payload } }).run?.payload ?? {}) as Payload, key = `studio:batch:${m.strategy?.id ?? "draft"}`;
  const first = useMemo(() => variantOf(base, m.period), [base, m.period]);
  const [list, setList] = useState<Variant[]>([first]);
  const [jobs, setJobs] = useState<Launched[]>(() => { try { return JSON.parse(localStorage.getItem(key) ?? "[]") as Launched[]; } catch { return []; } });
  const [busy, setBusy] = useState(false);
  const keep = (next: Launched[]) => { setJobs(next); try { localStorage.setItem(key, JSON.stringify(next)); } catch { /* storage blocked */ } };
  const set = (i: number, patch: Partial<Variant>) => setList(list.map((v, k) => (k === i ? { ...v, ...patch } : v)));
  const split = (by: string) => {
    const [a, b] = [first.start || m.period[0], first.end || m.period[1]], years = Array.from({ length: Number(b.slice(0, 4)) - Number(a.slice(0, 4)) + 1 }, (_, i) => Number(a.slice(0, 4)) + i);
    const next = by === "year" ? years.map((y) => ({ ...first, name: String(y), start: `${y}-01-01` < a ? a : `${y}-01-01`, end: `${y}-12-31` > b ? b : `${y}-12-31` }))
      : by === "name" ? (/^top/i.test(first.names) ? [...new Set(((result.tables.per_name ?? []) as { symbol: string }[]).map((r) => r.symbol))] : first.names.split(" ")).map((s) => ({ ...first, name: s, names: s }))
      : by === "cost" ? COSTS.map((c) => ({ ...first, name: c, cost_profile: c })) : FILLS.map(([fill, name]) => ({ ...first, name, fill }));
    setList(next.slice(0, MAX));
  };
  const launch = async () => {
    setBusy(true);
    try { keep(await Promise.all(list.map(async (v) => ({ name: v.name, job: (await studio<{ job_id: string }>("POST", "/feature/st01/jobs", { payload: payloadOf(base, v) })).job_id })))); }
    catch (e) { toast.error((e as Error).message); }
    setBusy(false);
  };
  const runs = useQueries({ queries: jobs.map((j) => ({ queryKey: ["studio", "job-summary", j.job], queryFn: () => studio<Summary>("GET", `/jobs/${j.job}?summary=true`), retry: 1,
    refetchInterval: (q: { state: { data?: Summary } }) => (["queued", "running"].includes(q.state.data?.status ?? "queued") ? 1000 : false as const) })) });
  const done = jobs.map((j, i) => ({ ...j, ...runs[i]?.data, failed: runs[i]?.error ? (runs[i].error as Error).message : runs[i]?.data?.error }));
  const stats = savedStats().slice(0, 7), ready = done.filter((r) => r.summary);
  const drawn = ready.map((r) => r.job).join();
  const curves = useMemo(() => {
    const byDate = new Map<string, Record<string, unknown>>();
    ready.slice(0, 8).forEach((r, k) => { const c = r.summary!.curve, b = c[0]?.value || 1; for (const p of c) { const row = byDate.get(p.date) ?? { date: p.date }; row[`r${k}`] = (p.value / b) * 100; byDate.set(p.date, row); } });
    return [...byDate.values()].sort((a, b) => String(a.date).localeCompare(String(b.date)));
  }, [drawn]); // eslint-disable-line react-hooks/exhaustive-deps
  return (
    <div className="rs">
      <div className="rs-bar">
        <span className="rs-field">One run per</span>
        {[["year", "Year"], ["name", "Name"], ["cost", "Cost profile"], ["fill", "Fill"]].map(([k, l]) => <button key={k} type="button" className="btn sm" onClick={() => split(k)}>{l}</button>)}
        <button type="button" className="btn sm primary" style={{ marginInlineStart: "auto" }} disabled={busy || !list.length} onClick={() => void launch()}><Play size={12} />Run {list.length === 1 ? "one" : `all ${list.length}`}</button>
      </div>
      <div className="rs-scroll"><table className="rs-batch">
        <thead><tr><th>Run</th><th>Names</th><th>From</th><th>To</th><th>Costs</th><th>Fill</th><th aria-label="Remove" /></tr></thead>
        <tbody>{list.map((v, i) => (
          <tr key={i}>
            <td><input className="input sm" aria-label="Run name" value={v.name} onChange={(e) => set(i, { name: e.target.value })} /></td>
            <td><input className="input sm" aria-label="Names" title="Tickers, or top 100 for the most liquid" value={v.names} onChange={(e) => set(i, { names: e.target.value })} /></td>
            <td><input className="input sm" aria-label="From" type="date" value={v.start} onChange={(e) => set(i, { start: e.target.value })} /></td>
            <td><input className="input sm" aria-label="To" type="date" value={v.end} onChange={(e) => set(i, { end: e.target.value })} /></td>
            <td><select className="input sm" aria-label="Costs" value={v.cost_profile} onChange={(e) => set(i, { cost_profile: e.target.value })}>{[...new Set([...COSTS, v.cost_profile])].map((c) => <option key={c}>{c}</option>)}</select></td>
            <td><select className="input sm" aria-label="Fill" value={v.fill} onChange={(e) => set(i, { fill: e.target.value })}>{FILLS.map(([k, l]) => <option key={k} value={k}>{l}</option>)}</select></td>
            <td><button type="button" className="btn sm ghost" aria-label={`Remove ${v.name}`} disabled={list.length === 1} onClick={() => setList(list.filter((_, k) => k !== i))}><X size={12} /></button></td>
          </tr>
        ))}</tbody>
      </table></div>
      <div><button type="button" className="btn sm ghost" disabled={list.length >= MAX} onClick={() => setList([...list, { ...list[list.length - 1], name: `Run ${list.length + 1}` }])}><Plus size={12} />Add a run</button></div>
      {done.length ? <section className="rs-by">
        <div className="rs-scroll"><table className="vt-table">
          <thead><tr><th>Run</th>{stats.map((k) => <th key={k} className="num" title={STAT[k].how}>{STAT[k].label}</th>)}</tr></thead>
          <tbody>{done.map((r) => <tr key={r.job}><td>{r.summary ? <Link href={`/studio/backtest?run=${r.job}`}>{r.name}</Link> : r.name}</td>
            {r.summary ? stats.map((k) => <td key={k} className="num" data-tone={toneOf(STAT[k], r.summary!.metrics[k]) ?? undefined}>{formatStat(STAT[k], r.summary!.metrics[k])}</td>)
              : <td colSpan={stats.length}>{r.failed ?? (r.status === "running" ? `Running, ${Math.round(r.progress?.percent ?? 0)}%` : r.status === "cancelled" ? "Cancelled" : "Waiting")}</td>}</tr>)}</tbody>
        </table></div>
        {ready.length > 1 ? <TimeSeries height={260} data={curves} format={(v) => v.toFixed(0)} series={ready.slice(0, 8).map((r, k) => ({ key: `r${k}`, label: r.name, color: `var(--c${k + 1})` }))} yLabel="Start = 100" /> : null}
        <div className="rs-bar">
          <button type="button" className="btn sm ghost" disabled={!ready.length} onClick={() => downloadCsv(ready.map((r) => ({ run: r.name, from: r.summary!.period[0], to: r.summary!.period[1], ...r.summary!.metrics })), "runs")}>CSV, every statistic</button>
          <button type="button" className="btn sm ghost" onClick={() => keep([])}>Clear</button>
        </div>
      </section> : null}
    </div>
  );
}
