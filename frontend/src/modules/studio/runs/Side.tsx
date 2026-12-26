"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { useState } from "react";
import { SERIES } from "@/charts/core";
import { TimeSeries } from "@/charts/TimeSeries";
import { type Block, Diff } from "@/kit/Diff";
import { ArrowLeft, X } from "@/kit/icons";
import { studio } from "../api";
import { title, write, type Value } from "./shared";

type Line = { name: string; values: Value[] };
type Got = { ids: string[]; runs: { job_id: string; name: string | null; version: number | null; kind: string; label?: string }[]; settings: Line[]; params: Line[]; made_with: Line[]; metrics: Line[]; same: number; lines: Record<string, number | string>[]; drawn: string[]; together: (number | null)[][]; code: { run: string; file: string; old: string; new: string; blocks: Block[] }[]; trades: { run: string; all: number; shared: number; only: number; parts: { symbol: string; date: string; side: string; by: "first" | "this" } | null }[] };
const FEW = ["total_return", "cagr", "sharpe", "sortino", "max_drawdown", "annual_vol", "trades", "win_rate", "profit_factor", "fees_total"];

/** Two to ten runs beside each other. A row stands only where they differ. */
export function Side({ ids, back, drop }: { ids: string[]; back: () => void; drop: (id: string) => void }) {
  const q = useQuery({ queryKey: ["studio", "runs", "compare", ...ids], queryFn: () => studio<Got>("POST", "/runs/compare", { ids }), retry: false }), d = q.data, [all, setAll] = useState(false), head = (i: number) => { const r = d!.runs[i]!; return `${i + 1}. ${r.label ?? r.name ?? "Unsaved"}${r.version ? ` v${r.version}` : ""}`; }, hue = (i: number) => SERIES[i % SERIES.length]!;
  const best = (name: string, v: Value[]) => { const n = v.map((x) => (typeof x === "number" ? x : NaN)); if (!/sharpe|return|cagr|sortino|calmar|profit_factor|win_rate|drawdown/.test(name) || n.every(Number.isNaN)) return -1; const top = Math.max(...n.filter((x) => !Number.isNaN(x))); return n.filter((x) => x === top).length === 1 ? n.indexOf(top) : -1; };
  const block = (name: string, rows: Line[], part: string) => (rows.length ? <tbody><tr className="rn-group"><td colSpan={ids.length + 1}><h3>{name}</h3></td></tr>{rows.map((r) => { const top = part === "m" ? best(r.name, r.values) : -1; return <tr key={r.name}><th scope="row">{title(`${part}.${r.name}`)}</th>{r.values.map((v, i) => <td key={i} className="num" data-best={i === top || undefined}>{write(`${part}.${r.name}`, v)}</td>)}</tr>; })}</tbody> : null);
  return <div className="rn-side"><div className="rn-bar"><button type="button" className="btn ghost" onClick={back}><ArrowLeft size={13} />All runs</button></div>{q.error ? <p className="rn-none">{(q.error as Error).message}</p> : !d ? null : <div className="rn-scroll">
    {d.lines.length > 1 ? <TimeSeries data={d.lines as never} series={d.drawn.map((id) => ({ key: id, label: head(d.ids.indexOf(id)), color: hue(d.ids.indexOf(id)) }))} height={280} refLines={[{ y: 1, label: "" }]} format={(v) => `${v.toFixed(2)}×`} /> : null}
    <table className="rn-table rn-against"><thead><tr><th />{d.runs.map((r, i) => <th key={r.job_id} scope="col" className="num"><i style={{ background: hue(i) }} />{head(i)}{ids.length > 2 ? <button type="button" className="icon-btn" aria-label={`Take ${head(i)} out`} onClick={() => drop(r.job_id)}><X size={11} /></button> : null}</th>)}</tr></thead>
      {block("Settings", d.settings, "s")}{block("Parameters", d.params, "p")}{block("Made with", d.made_with, "w")}{block("Result", all ? d.metrics : d.metrics.filter((m) => FEW.includes(m.name)), "m")}
      <tbody>{d.metrics.length > FEW.length ? <tr><td colSpan={ids.length + 1}><button type="button" className="btn sm ghost" onClick={() => setAll(!all)}>{all ? "Fewer numbers" : "Every number"}</button></td></tr> : null}<tr className="rn-group"><td colSpan={ids.length + 1}><h3>Trades</h3></td></tr><tr><th scope="row">Same as the first</th>{d.trades.map((t) => <td key={t.run} className="num">{t.shared.toLocaleString()}</td>)}</tr><tr><th scope="row">Only here</th>{d.trades.map((t) => <td key={t.run} className="num">{t.only.toLocaleString()}</td>)}</tr><tr><th scope="row">Part ways at</th>{d.trades.map((t) => <td key={t.run} className="num">{t.parts ? <Link href={`/studio/chart?symbol=${t.parts.symbol}&at=${t.parts.date}`} title={t.parts.by === "first" ? "Only the first bought here" : "Only this one bought here"}>{t.parts.symbol}, {t.parts.date}</Link> : "–"}</td>)}</tr>{d.together.length ? <tr><th scope="row">Moves with the first</th>{d.ids.map((id) => { const k = d.drawn.indexOf(id), v = k < 0 ? null : d.together[0]![k]; return <td key={id} className="num">{v == null ? "–" : v.toFixed(2)}</td>; })}</tr> : null}</tbody></table>
    {!d.settings.length && !d.params.length && !d.code.length ? <p className="rn-none">Same strategy and settings</p> : null}
    {d.code.map((c) => <details key={`${c.run}${c.file}`} className="rn-code" open={d.code.length < 3}><summary>{c.file === "rules" ? "Rules" : c.file}<span>1 against {d.ids.indexOf(c.run) + 1}</span></summary><Diff old={c.old} now={c.new} blocks={c.blocks} /></details>)}</div>}</div>;
}
