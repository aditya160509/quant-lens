"use client";

import { useQuery } from "@tanstack/react-query";
import { Bug, Download } from "@/kit/icons";
import Link from "next/link";
import { useMemo, useState } from "react";
import { Bars } from "@/charts/Bars";
import { useChartScope } from "@/charts/ChartScope";
import { downloadCsv } from "@/charts/export";
import { PriceChart, type Bar } from "@/charts/PriceChart";
import { TimeSeries } from "@/charts/TimeSeries";
import { DataTable } from "@/kit/DataTable";
import { isNum, pct } from "@/modules/research/format";
import { written } from "@/modules/research/outputs/tables";
import type { ViewProps } from "@/modules/research/outputs/types";
import type { FeatureResult, Row } from "@/modules/research/types";
import { Segmented } from "@/workspace/ui";
import { studio } from "../../api";
import { STUDIO_BASE } from "../../base";
import { money } from "../../leads";
import { metaOf } from "../../types";
import "./run.css";

const COLUMNS = ["symbol", "side", "entry_date", "exit_date", "entry", "exit", "shares", "pnl", "return", "bars", "mae", "mfe", "exit_reason", "rule", "tag", "note", "costs", "signal_date"];
const jobOf = (r: FeatureResult) => (r.meta as { run?: { id?: string } }).run?.id;
const DAYS = ["Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"];
const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
const HELD: [number, string][] = [[1, "1 day"], [5, "2 to 5"], [20, "6 to 20"], [60, "21 to 60"], [250, "61 to 250"], [Infinity, "Over 250"]];
const GROUPS: Record<string, { label: string; of: (t: Row) => string; order?: string[] }> = {
  symbol: { label: "Symbol", of: (t) => String(t.symbol) }, tag: { label: "Tag", of: (t) => String(t.tag || "No tag") }, rule: { label: "Rule", of: (t) => String(t.rule || "Another rule") }, exit_reason: { label: "Exit", of: (t) => String(t.exit_reason) }, side: { label: "Side", of: (t) => String(t.side) },
  weekday: { label: "Entry weekday", of: (t) => DAYS[new Date(`${t.entry_date}T00:00Z`).getUTCDay()], order: DAYS }, month: { label: "Entry month", of: (t) => MONTHS[Number(String(t.entry_date).slice(5, 7)) - 1], order: MONTHS },
  year: { label: "Exit year", of: (t) => String(t.exit_date).slice(0, 4), order: [] }, held: { label: "Days held", of: (t) => HELD.find(([n]) => Number(t.bars) <= n)![1], order: HELD.map(([, l]) => l) },
};

const GROUP_WORDS = written({ group: { label: "Group", unit: "text", part: "group" }, trades: { label: "Trades", unit: "count", part: "value" }, pnl: { label: "Profit", unit: "money", part: "value" }, win_rate: { label: "Won", unit: "pct", part: "value" }, profit_factor: { label: "Profit factor", unit: "ratio", part: "value" }, avg_return: { label: "Average trade", unit: "pct", part: "value" }, avg_bars: { label: "Days held", unit: "days", part: "value" } });
type Filter = { result: "all" | "won" | "lost"; side: string; exit: string; tag: string };
const NONE: Filter = { result: "all", side: "", exit: "", tag: "" };

/** The trades with quick filters, following the dates zoomed on the charts; each opens on its own bars. Below, the same trades grouped any way. */
export function RunTrades({ rows, result, spec }: ViewProps) {
  const scope = useChartScope(), job = jobOf(result), strategy = metaOf(result).strategy?.id;
  const [f, setF] = useState<Filter>(NONE);
  const all = useMemo(() => rows.map((r, number) => ({ ...r, number }) as Row & { number: number }), [rows]);
  const options = useMemo(() => Object.fromEntries((["side", "exit_reason", "tag"] as const).map((k) => [k, [...new Set(rows.map((r) => String(r[k] ?? "")))].filter(Boolean).sort()])), [rows]);
  const range = scope?.range;
  const shown = useMemo(() => all.filter((t) => (f.result === "all" || (f.result === "won" ? Number(t.pnl) > 0 : Number(t.pnl) <= 0)) && (!f.side || t.side === f.side) && (!f.exit || t.exit_reason === f.exit) && (!f.tag || t.tag === f.tag)
    && (!range || (Date.parse(String(t.exit_date)) >= range[0] && Date.parse(String(t.exit_date)) <= range[1]))), [all, f, range]);
  const pick = (key: keyof Filter, label: string, values: string[]) => (values.length > 1 ? (
    <select className="input sm" aria-label={label} value={f[key]} onChange={(e) => setF({ ...f, [key]: e.target.value })}><option value="">{label}</option>{values.map((v) => <option key={v}>{v}</option>)}</select>
  ) : null);
  return (
    <div className="rs">
      <div className="rs-bar">
        <Segmented label="Result" value={f.result} onChange={(v) => setF({ ...f, result: v })} options={[{ value: "all", label: "All" }, { value: "won", label: "Won" }, { value: "lost", label: "Lost" }]} />
        {pick("side", "Side", options.side)}{pick("exit", "Exit", options.exit_reason)}{pick("tag", "Tag", options.tag)}
        <span className="rs-dates num">{shown.length < rows.length ? `${shown.length.toLocaleString()} of ${rows.length.toLocaleString()}` : null}</span>
        {shown.length < rows.length ? <button type="button" className="btn sm ghost" onClick={() => { setF(NONE); scope?.setRange(null); }}>Clear</button> : null}
        <button type="button" className="btn sm ghost" onClick={() => downloadCsv(shown.map(({ number: _, ...t }) => t), "trades")}><Download size={12} />CSV</button>
        {job ? <a className="btn sm ghost" href={`${STUDIO_BASE}/jobs/${job}/trades.parquet`} download><Download size={12} />Parquet</a> : null}
      </div>
      <DataTable rows={shown} opts={{ max: 100_000, maxHeight: 520, columns: COLUMNS, hide: ["number", "risk", "stop", "target"], viewKey: "studio-trades", ...written(spec?.fields),
        detail: job ? (r: Row) => <OneTrade key={String(r.number)} job={job} number={Number(r.number)} strategy={strategy} /> : undefined }} />
      <Breakdown trades={shown} />
    </div>
  );
}

function Breakdown({ trades }: { trades: Row[] }) {
  const [by, setBy] = useState("symbol");
  const keys = Object.keys(GROUPS).filter((k) => (k !== "tag" && k !== "rule") || trades.some((t) => t[k]));
  const groups = useMemo(() => {
    const g = GROUPS[by], map = new Map<string, Row[]>();
    for (const t of trades) { const k = g.of(t); const list = map.get(k); if (list) list.push(t); else map.set(k, [t]); }
    const out = [...map].map(([group, ts]) => {
      const p = ts.map((t) => Number(t.pnl)), won = p.filter((v) => v > 0), lost = p.filter((v) => v < 0), sum = (v: number[]) => v.reduce((a, b) => a + b, 0);
      return { group, trades: ts.length, pnl: sum(p), win_rate: won.length / ts.length, profit_factor: lost.length ? sum(won) / -sum(lost) : null, avg_return: sum(ts.map((t) => Number(t.return))) / ts.length, avg_bars: sum(ts.map((t) => Number(t.bars))) / ts.length };
    });
    return g.order ? out.sort((a, b) => (g.order!.length ? g.order!.indexOf(a.group) - g.order!.indexOf(b.group) : a.group.localeCompare(b.group))) : out.sort((a, b) => b.pnl - a.pnl);
  }, [trades, by]);
  if (!trades.length) return null;
  const bars = groups.length > 40 ? [...groups.slice(0, 20), ...groups.slice(-20)] : groups;
  return (
    <section className="rs-by">
      <div className="rs-bar"><Segmented label="Group by" value={by} onChange={(v) => setBy(v)} options={keys.map((k) => ({ value: k, label: GROUPS[k].label }))} /></div>
      <Bars height={200} format={money} hideLabels={bars.length > 26} bars={bars.map((g) => ({ label: g.group, value: g.pnl, detail: [["Trades", String(g.trades)], ["Win rate", pct(g.win_rate, 0)], ["Average return", pct(g.avg_return, 2)]] }))} />
      <DataTable rows={groups} opts={{ maxHeight: 260, max: 5000, viewKey: "studio-trade-groups", ...GROUP_WORDS }} />
    </section>
  );
}

type Detail = { trade: Row; bars: { date: string; open: number | null; high: number | null; low: number | null; close: number | null; volume: number | null }[]; readings: { role: string; date: string; expression: string; value: number | null }[]; rules: { role: string; rule: string; date: string }[] };
const px = (v: unknown) => (isNum(v) ? v.toFixed(2) : "–");

function OneTrade({ job, number, strategy }: { job: string; number: number; strategy?: string | null }) {
  const q = useQuery({ queryKey: ["studio", "trade", job, number], staleTime: Infinity, retry: false, queryFn: () => studio<Detail>("GET", `/jobs/${job}/trades/${number}`) });
  if (q.error) return <p className="st-skip" role="status">{(q.error as Error).message}</p>;
  if (!q.data) return <div aria-busy="true" style={{ minHeight: 320 }} />;
  const { trade: t, bars, readings, rules } = q.data, won = Number(t.pnl) > 0;
  const candles = bars.filter((b) => b.open !== null && b.high !== null && b.low !== null && b.close !== null).map((b) => ({ ...b, time: b.date }) as Bar);
  return (
    <div className="rs">
      <PriceChart height={260} averages={[]} bars={candles} marks={[{ time: String(t.entry_date), side: "entry", label: px(t.entry) }, { time: String(t.exit_date), side: "exit", label: `${px(t.exit)}, ${pct(t.return, 1)}` }]} />
      <dl className="rs-tiles">
        <div><dt>Profit</dt><dd className="num" data-tone={won ? "up" : "down"}>{money(Number(t.pnl))}</dd></div>
        <div><dt>Return</dt><dd className="num" data-tone={won ? "up" : "down"}>{pct(t.return, 1)}</dd></div>
        <div title="Furthest it went against the trade"><dt>Worst point</dt><dd className="num">{pct(t.mae, 1)}</dd></div>
        <div title="Furthest it went in the trade's favour"><dt>Best point</dt><dd className="num">{pct(t.mfe, 1)}</dd></div>
        <div><dt>Held</dt><dd className="num">{String(t.bars)}d</dd></div>
        <div><dt>Exit</dt><dd>{String(t.exit_reason)}</dd></div>
      </dl>
      {rules.map((r) => <section key={r.role} className="rs-read"><h4>{r.role === "entry" ? "Entry" : "Exit"} rule on {r.date}</h4><code>{r.rule}</code>
        <dl>{readings.filter((x) => x.role === r.role).map((x) => <div key={x.expression}><dt>{x.expression}</dt><dd className="num">{x.value === null ? "–" : Math.abs(x.value) < 1 ? x.value.toFixed(4) : x.value.toFixed(2)}</dd></div>)}</dl></section>)}
      {strategy ? <Link className="btn sm" href={`/studio/build/${strategy}?ui=dev&symbol=${encodeURIComponent(String(t.symbol))}&debug=${String(t.signal_date ?? t.entry_date)}`}><Bug size={13} />Debug the signal</Link> : null}
    </div>
  );
}

const pctIn = (v: string) => (v === "" ? null : Number(v) / 100);
type IfSide = { pnl: number; win_rate: number; profit_factor: number | null; worst_trade: number; max_drawdown: number };
type If = { actual: IfSide; changed: IfSide; moved: { stop: number; target: number; time: number }; trades: number; curve: Row[] };

/** The same entries with a tighter stop, target or time limit. */
export function WhatIfExits({ result }: ViewProps) {
  const job = jobOf(result);
  const [stop, setStop] = useState("5"), [target, setTarget] = useState(""), [held, setHeld] = useState("");
  const body = { stop: pctIn(stop), target: pctIn(target), max_bars: held === "" ? null : Number(held) }, valid = (body.stop || body.target || body.max_bars) && (body.stop ?? 0) < 1;
  const q = useQuery({ queryKey: ["studio", "whatif", job, body], enabled: !!job && !!valid, staleTime: Infinity, retry: false, placeholderData: (old) => old, queryFn: () => studio<If>("POST", `/jobs/${job}/what-if`, body) });
  const field = (label: string, value: string, set: (v: string) => void, unit: string) => <label className="rs-field">{label}<input className="input sm num" type="number" min={0} step="any" value={value} onChange={(e) => set(e.target.value)} />{unit}</label>;
  const a = q.data?.actual, b = q.data?.changed;
  const row = (label: string, v: (s: IfSide) => string) => <tr key={label}><td>{label}</td><td className="num">{v(a!)}</td><td className="num">{v(b!)}</td></tr>;
  return (
    <div className="rs">
      <div className="rs-bar">{field("Stop", stop, setStop, "%")}{field("Target", target, setTarget, "%")}{field("At most", held, setHeld, "days")}<span className="chip" title="Sizes, later entries and the cash an earlier exit frees stay as they were">Approximate</span></div>
      {q.error ? <p className="st-skip" role="status">{(q.error as Error).message}</p> : q.data && a && b ? <>
        <TimeSeries height={200} format={money} data={q.data.curve} series={[{ key: "changed", label: "With these exits", color: "var(--accent)", width: 2 }, { key: "actual", label: "This run", color: "var(--text-3)" }]} />
        <table className="vt-table"><thead><tr><th>Closed trades</th><th className="num">This run</th><th className="num">With these exits</th></tr></thead><tbody>
          {row("Profit", (s) => money(s.pnl))}{row("Win rate", (s) => pct(s.win_rate, 0))}{row("Profit factor", (s) => s.profit_factor?.toFixed(2) ?? "–")}{row("Worst trade", (s) => money(s.worst_trade))}{row("Max drawdown", (s) => pct(s.max_drawdown, 1))}
          <tr><td>Closed earlier</td><td className="num">–</td><td className="num">{(q.data.moved.stop + q.data.moved.target + q.data.moved.time).toLocaleString()} of {q.data.trades.toLocaleString()}</td></tr>
        </tbody></table></> : <div aria-busy={valid ? "true" : undefined} style={{ minHeight: 200 }} />}
    </div>
  );
}
