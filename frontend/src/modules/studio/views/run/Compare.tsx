"use client";

import { useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useRef, useState } from "react";
import toast from "react-hot-toast";
import { Dumbbell } from "@/charts/Dumbbell";
import { Spark } from "@/charts/RankList";
import { TimeSeries } from "@/charts/TimeSeries";
import { DataTable } from "@/kit/DataTable";
import { Star, Upload } from "@/kit/icons";
import { isNum, pct } from "@/modules/research/format";
import type { Fields } from "@/modules/research/outputs/columns";
import { written } from "@/modules/research/outputs/tables";
import type { ViewProps } from "@/modules/research/outputs/types";
import type { FeatureResult } from "@/modules/research/types";
import { studio } from "../../api";
import { metaOf } from "../../types";
import { Skipped } from "../BacktestViews";
import { useAskSettings } from "../validate/card";
import { cash, f2, Leads, signed, tone, whole } from "./answer";
import { formatStat, savedStats, STAT } from "./stats";

type Run = { job_id: string; version: number | null; at: number; headline: string; total_return: number; sharpe: number | null; trades: number | null; spark?: number[]; name?: string; note?: string; star?: boolean };
const jobOf = (r: FeatureResult) => (r.meta as { run?: { id?: string } }).run?.id;
const day = (at: number) => new Date(at * 1000).toLocaleString("en-GB", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });
const titleOf = (r: Run) => r.name || `${r.version ? `Version ${r.version}` : "Draft"}, ${day(r.at)}`;
const useRunList = (result: FeatureResult) => { const sid = metaOf(result).strategy.id ?? "imported"; return { sid, q: useQuery({ queryKey: ["studio", "run-list", sid], staleTime: 10_000, queryFn: () => studio<{ runs: Run[]; baseline?: string | null }>("GET", `/strategies/${sid}/runs`) }) }; };

/** Every backtest of this strategy, with a name, a note and a star to find it by, and a way in for records from other tools. */
export function RunList({ result }: ViewProps) {
  const { sid, q } = useRunList(result), client = useQueryClient(), here = jobOf(result), [picked, pick] = useAskSettings("against"), [starred, setStarred] = useState(false), rows = (q.data?.runs ?? []).filter((r) => !starred || r.star), many = (q.data?.runs ?? []).some((r) => r.star);
  const keep = (id: string, change: Partial<Run>) => { client.setQueryData<{ runs: Run[] }>(["studio", "run-list", sid], (d) => (d ? { ...d, runs: d.runs.map((r) => (r.job_id === id ? { ...r, ...change } : r)) } : d)); void studio("PUT", `/jobs/${id}/note`, change).catch((e: Error) => toast.error(e.message)); };
  const base = q.data?.baseline, setBase = (job_id: string) => { client.setQueryData<{ runs: Run[]; baseline?: string | null }>(["studio", "run-list", sid], (d) => (d ? { ...d, baseline: job_id || null } : d)); void studio("PUT", `/strategies/${sid}/baseline`, { job_id }).then(() => client.invalidateQueries({ queryKey: ["studio", "change"] }), (e: Error) => toast.error(e.message)); };
  if (q.error) return <Skipped reason={(q.error as Error).message} />;
  return (
    <div className="rs"><div className="rs-bar">{many ? <button type="button" className="btn sm ghost" aria-pressed={starred} onClick={() => setStarred(!starred)}><Star size={12} weight={starred ? "fill" : "regular"} />Starred</button> : null}<BringIn /></div>
      {rows.length ? <div className="rs-scroll" style={{ maxHeight: 420, overflowY: "auto" }}><table className="ch-rows as-runs"><thead><tr><th scope="col">Run</th><th scope="col" aria-label="Account" /><th scope="col">Return</th><th scope="col">Sharpe</th><th scope="col">Trades</th><th scope="col">Note</th><th scope="col" aria-label="Compare" /></tr></thead>
        <tbody>{rows.map((r) => <tr key={r.job_id} data-on={r.job_id === here || undefined}>
          <th scope="row"><button type="button" className="icon-btn" aria-pressed={!!r.star} aria-label={r.star ? "Remove the star" : "Star"} title={r.star ? "Remove the star" : "Star"} onClick={() => keep(r.job_id, { star: !r.star })}><Star size={13} weight={r.star ? "fill" : "regular"} /></button><Typed label="Name" value={r.name ?? ""} start={titleOf({ ...r, name: undefined })} onDone={(name) => keep(r.job_id, { name })} /></th>
          <td>{r.spark && r.spark.length > 1 ? <Spark values={r.spark} width={84} height={22} color="var(--text-3)" /> : null}</td><td data-tone={tone(r.total_return)}>{signed(r.total_return, 0)}</td><td>{f2(r.sharpe)}</td><td>{whole(r.trades)}</td><td><Typed label="Note" value={r.note ?? ""} start="–" onDone={(note) => keep(r.job_id, { note })} /></td>
          <td>{sid === "imported" ? null : <><button type="button" className="as-link" data-on={r.job_id === base || undefined} title={r.job_id === base ? "Later runs are measured against this one" : "Measure later runs against this one"} onClick={() => setBase(r.job_id === base ? "" : r.job_id)}>Baseline</button> </>}{r.job_id === here ? "this run" : <><Link href={`/studio/backtest?run=${r.job_id}`}>Open</Link> <button type="button" className="as-link" data-on={picked.run === r.job_id || undefined} onClick={() => pick({ run: r.job_id })}>Compare</button></>}</td></tr>)}</tbody></table></div> : <p className="chart-empty">{q.isLoading ? "Loading" : "No runs kept yet."}</p>}</div>
  );
}

/** Text that turns into a field when it is picked. */
function Typed({ label, value, start, onDone }: { label: string; value: string; start: string; onDone: (v: string) => void }) {
  const [draft, setDraft] = useState<string | null>(null), done = () => { if (draft !== null && draft !== value) onDone(draft.trim()); setDraft(null); };
  return draft === null ? <button type="button" className="as-link as-typed" title={value || label} onClick={() => setDraft(value)}>{value || start}</button>
    : <input className="input sm" autoFocus aria-label={label} value={draft} onChange={(e) => setDraft(e.target.value)} onBlur={done} onKeyDown={(e) => { if (e.key === "Enter") done(); if (e.key === "Escape") setDraft(null); }} />;
}

/** A trade list or a line of returns from another tool, opened as a run. */
function BringIn() {
  const file = useRef<HTMLInputElement>(null), [held, setHeld] = useState<{ text: string; name: string } | null>(null), [symbol, setSymbol] = useState(""), [capital, setCapital] = useState("100000"), [said, setSaid] = useState<string | null>(null), [busy, setBusy] = useState(false);
  const go = async () => {
    if (!held) return;
    setBusy(true); setSaid(null);
    try { const r = await studio<{ job_id: string }>("POST", "/backtest/import", { ...held, symbol, capital: Number(capital) || 100_000 }); location.assign(`/studio/backtest?run=${r.job_id}`); } catch (e) { setSaid((e as Error).message); setBusy(false); }
  };
  return (
    <><input ref={file} type="file" accept=".csv,.txt,.tsv,text/csv" hidden onChange={(e) => { const f = e.target.files?.[0]; if (f) void f.text().then((text) => { setSaid(null); setHeld({ text, name: f.name.replace(/\.\w+$/, "") }); }); e.target.value = ""; }} />
      {held ? <form className="as-pick" onSubmit={(e) => { e.preventDefault(); void go(); }}><input className="input sm" aria-label="Name" value={held.name} onChange={(e) => setHeld({ ...held, name: e.target.value })} /><input className="input sm" aria-label="Symbol, if the file has none" placeholder="Symbol, if the file has none" value={symbol} onChange={(e) => setSymbol(e.target.value.toUpperCase())} /><label className="rs-field">Capital<input className="input sm num" inputMode="numeric" value={capital} onChange={(e) => setCapital(e.target.value)} /></label>
        <button className="btn sm primary" disabled={busy}>{busy ? "Reading" : "Open"}</button><button type="button" className="btn sm ghost" onClick={() => { setHeld(null); setSaid(null); }}>Cancel</button></form>
        : <button type="button" className="btn sm ghost" onClick={() => file.current?.click()}><Upload size={12} />Import a record</button>}
      {said ? <p className="bd-find error" role="alert">{said}</p> : null}</>
  );
}

type Against = { settings: { setting: string; this: string; other: string }[]; statistics: { metric: string; this: number | null; other: number | null }[]; trades: Record<string, unknown>[]; groups: { in: string; trades: number; pnl: number; other_pnl: number; gap: number }[]; line: Record<string, unknown>[]; better: number | null; together: number | null; names: [string, string] };
const TRADE: Fields = { symbol: { label: "Name", unit: "text", part: "group" }, side: { label: "Side", unit: "text", part: "group" }, in: { label: "In", unit: "text", part: "group" }, entry_date: { label: "Bought", unit: "date", part: "x" }, exit_date: { label: "Sold", unit: "date", part: "x" }, pnl: { label: "Profit here", unit: "money", part: "value" }, other_pnl: { label: "Profit there", unit: "money", part: "value" }, gap: { label: "Difference", unit: "money", part: "value" }, return: { label: "Trade here", unit: "pct", part: "value" }, other_return: { label: "Trade there", unit: "pct", part: "value" }, other_entry: { label: "Bought there", unit: "date", part: "x" }, other_exit: { label: "Sold there", unit: "date", part: "x" } };
const LESS = new Set(["annual_vol", "ulcer", "max_drawdown_bars", "time_under_water", "beta", "fees_total", "pain_index", "downside_vol", "max_consecutive_losses"]);

/** This run beside another: the settings that differ, the statistics, and the trades only one of them has. */
export function AgainstRun({ result }: ViewProps) {
  const { q: list } = useRunList(result), here = jobOf(result), [picked, pick] = useAskSettings("against"), others = (list.data?.runs ?? []).filter((r) => r.job_id !== here), other = String((picked.run as string | undefined) && picked.run !== here ? picked.run : (others.find((r) => r.job_id === list.data?.baseline) ?? others[0])?.job_id ?? "");
  const q = useQuery({ queryKey: ["studio", "against", here, other], enabled: !!here && !!other, staleTime: Infinity, retry: false, queryFn: () => studio<Against>("GET", `/jobs/${here}/against/${other}`) }), d = q.data;
  if (!other) return <Skipped reason={list.isLoading ? "loading the runs" : "there is no other run to compare with"} />;
  const name = others.find((r) => r.job_id === other), stats = d ? savedStats().filter((k) => k in STAT).concat(["annual_vol", "calmar"]).filter((k, i, a) => a.indexOf(k) === i).flatMap((k) => { const s = d.statistics.find((x) => x.metric === k); return s && isNum(s.this) && isNum(s.other) ? [{ label: STAT[k].label, a: s.other, b: s.this, format: (v: number) => formatStat(STAT[k], v), better: LESS.has(k) ? "low" as const : "high" as const, neutral: ["trades", "volume_traded"].includes(k) }] : []; }) : [];
  return (
    <div className="rs"><div className="as-pick"><select className="input sm" aria-label="Compare with" value={other} onChange={(e) => pick({ run: e.target.value })}>{others.map((r) => <option key={r.job_id} value={r.job_id}>{titleOf(r)}: {signed(r.total_return, 0)}, Sharpe {f2(r.sharpe)}</option>)}{name ? null : <option value={other}>Another strategy's run</option>}</select></div>
      {q.error ? <Skipped reason={(q.error as Error).message} /> : !d ? <div className="as-wait" style={{ height: 240 }} role="status" aria-label="Comparing"><i /><i /><i /></div> : <>
        <Leads items={[isNum(d.better) ? [pct(d.better, 0), "chance this one is better"] : null, isNum(d.together) ? [f2(d.together), "move together"] : null, [whole(d.groups.find((g) => g.in === "This run only")?.trades ?? 0), "trades only here"], [whole(d.groups.find((g) => g.in === "Other run only")?.trades ?? 0), "trades only there"]]} />
        <div className="ch-split">{d.line.length ? <TimeSeries height={260} data={d.line} format={(v) => `${v.toFixed(2)}×`} series={[{ key: "this", label: "This run", color: "var(--accent)", width: 2 }, { key: "other", label: name ? titleOf(name) : "The other run", color: "var(--text-3)" }]} /> : null}<Dumbbell aLabel="There" bLabel="Here" rows={stats} /></div>
        <div className="as-pair"><div className="rs-scroll"><table className="ch-rows"><thead><tr><th scope="col">Trades in</th><th scope="col">Trades</th><th scope="col">Profit here</th><th scope="col">Profit there</th><th scope="col">Difference</th></tr></thead><tbody>{d.groups.map((g) => <tr key={g.in}><th scope="row">{g.in}</th><td>{whole(g.trades)}</td><td>{cash(g.pnl)}</td><td>{cash(g.other_pnl)}</td><td data-tone={tone(g.gap)}>{cash(g.gap)}</td></tr>)}</tbody></table></div>
          <div className="rs-scroll" style={{ maxHeight: 260, overflowY: "auto" }}>{d.settings.length ? <table className="ch-rows as-diff"><thead><tr><th scope="col">Setting</th><th scope="col">Here</th><th scope="col">There</th></tr></thead><tbody>{d.settings.map((s) => <tr key={s.setting}><th scope="row">{s.setting}</th><td>{s.this || "none"}</td><td>{s.other || "none"}</td></tr>)}</tbody></table> : <p className="chart-empty">Every setting is the same.</p>}</div></div>
        <DataTable rows={d.trades} opts={{ max: 5000, maxHeight: 360, viewKey: "studio-against", columns: ["symbol", "in", "side", "entry_date", "exit_date", "pnl", "other_pnl", "gap"], hide: ["return", "other_return", "other_entry", "other_exit"], ...written(TRADE) }} /></>}</div>
  );
}
