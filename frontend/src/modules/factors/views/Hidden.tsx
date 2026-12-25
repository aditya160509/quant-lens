"use client";

import { Bars } from "@/charts/Bars";
import { Heatmap } from "@/charts/Heatmap";
import { TimeSeries } from "@/charts/TimeSeries";
import { XYPlot } from "@/charts/XYPlot";
import { metaOf, useOptions } from "@/modules/portfolio/card";
import { Card, day, f2, found, Grid, Leads, odds, Pairs, pct, Say, shades, signed, tone, type Row } from "@/modules/portfolio/views/parts";
import type { ViewProps } from "@/modules/research/outputs/types";
import { useKeep } from "../api";

const p0 = (v: unknown) => pct(v, 0), p1 = (v: unknown) => pct(v, 1), s1 = (v: unknown) => signed(v, 1);

type Strength = { fair: number; textbook: number; bai_ng: number; ratio: number; onatski: number; used: number; names: number; days: number; line: number; book: number; held: number };
export function StrengthView({ rows, result }: ViewProps) {
  const d = found<Strength>(result, "fh_strength"), top = d ? Math.min(Math.max(d.book * 5, Number(rows[1]?.value ?? 0) * 1.15), Number(rows[0]?.value ?? 1)) : 1;
  return <Card result={result} card="fh_strength">{() => d ? <><Leads items={[[String(d.fair), "Stand above noise"], [String(d.textbook), "By the textbook line"], [`${d.bai_ng}, ${d.onatski} and ${d.ratio}`, "By Bai and Ng, Onatski, and largest drop"], [p0(d.held), `Of all moves, held by the ${d.used} used`]]} />
    <Bars height={270} signed={false} valueLabels={false} limits={[0, top]} format={(v) => v.toFixed(1)} yLabel="Strength, in names" refLines={[{ y: d.line, label: "Noise, fair line", color: "var(--warn)" }, { y: d.book, label: Math.abs(d.book - d.line) > top * 0.08 ? "Textbook line" : undefined, color: "var(--text-3)" }]}
      bars={rows.map((r) => ({ label: String(r.factor), value: Math.min(Number(r.value), top), color: Number(r.factor) <= d.used ? "var(--accent)" : "var(--text-4)", detail: [["Strength", Number(r.value).toFixed(1)], ["Of all moves", p1(r.share)], ["With those before it", p1(r.total)]] }))} />
    {top < Number(rows[0]?.value) ? <Say>{`The first bar is cut: its strength is ${Number(rows[0].value).toFixed(0)}.`}</Say> : null}</> : null}</Card>;
}

export function WhatView({ rows, result, spec }: ViewProps) {
  const keep = useKeep(result), shares = metaOf(result).run?.payload?.who !== "assets", d = found<{ firm: number; of: number }>(result, "fh_what");
  return <Card result={result} card="fh_what">{() => <>{d ? <Leads items={[[`${d.firm} of ${d.of}`, "Come back in four of five redrawn histories"]]} /> : null}
    <Grid rows={rows.map((r) => ({ ...r, keep: 1 }))} fields={spec?.fields} label="Hidden factors" cols={[{ key: "name", wide: true, write: (v, r) => `${r.factor}  ${v}` }, { key: "share", write: p1 }, { key: "up", wide: true }, { key: "down", wide: true }, "like", { key: "named", write: p0 }, { key: "stays", heat: true, write: p0 }, ...(shares ? [{ key: "keep", label: "Keep", write: (_: unknown, r: Row) => <button type="button" className="btn sm" onClick={(e) => { e.stopPropagation(); void keep(Number(r.factor), String(r.name)); }}>Keep</button> }] : [])]} /></>}</Card>;
}
export function SectorsView({ rows, result }: ViewProps) {
  const names = [...new Set(rows.map((r) => String(r.sector)))], cols = [...new Set(rows.map((r) => Number(r.factor)))], at = new Map(rows.map((r) => [`${r.sector}|${r.factor}`, Number(r.load)]));
  return <Card result={result} card="fh_what">{() => <Heatmap rows={names} cols={cols.map(String)} values={names.map((n) => cols.map((c) => at.get(`${n}|${c}`) ?? null))} format={f2} />}</Card>;
}
export function NamesMap({ rows, result }: ViewProps) {
  const d = found<{ across: number; up: number }>(result, "fh_map");
  return <Card result={result} card="fh_map">{() => d ? <XYPlot height={420} groupColors={shades([...new Set(rows.map((r) => String(r.sector)))].sort())} xLabel={`Factor ${d.across}`} yLabel={`Factor ${d.up}`} refX={[{ x: 0, color: "var(--line-3)" }]} refY={[{ y: 0, color: "var(--line-3)" }]} points={rows.map((r) => ({ x: Number(r.x), y: Number(r.y), label: String(r.name), group: String(r.sector), size: 2 + 5 * Number(r.explained), detail: [["Explained", p0(r.explained)]] }))} /> : null}</Card>;
}

export function FewView({ rows, result }: ViewProps) {
  const d = found<{ best: string; five: number | null; best_volatility: number; days: number; equal: number }>(result, "fh_few"), said = (u: unknown) => (u === "all" ? "Every link" : u === "equal" ? "Equal weights" : String(u));
  return <Card result={result} card="fh_few">{() => d ? <><Leads items={[[said(d.best), "Swings least on unseen days"], ...(d.five ? [[p1(d.five), `With five, against ${p1(d.best_volatility)}`] as [string, string]] : [])]} />
    <Pairs b="Volatility, unseen days" format={p1} rows={rows.map((r) => ({ label: said(r.used), b: Number(r.volatility), note: `Sharpe ${f2(r.sharpe)}, ${s1(r.yearly)} a year` }))} /><Say>{`The mix with the least risk, over ${d.days.toLocaleString("en-US")} days it had not seen.`}</Say></> : null}</Card>;
}
export function GripView({ rows, result }: ViewProps) {
  const d = found<{ now: number; usual: number; share: number; break: string | null }>(result, "fh_grip");
  return <Card result={result} card="fh_grip">{() => d ? <><Leads items={[[p0(d.now), `Held by the first now, usually ${p0(d.usual)}`], ...(d.break ? [[day(d.break), "When they had turned the most"] as [string, string]] : [])]} />
    <TimeSeries data={rows} height={260} directLabels format={p0} limits={[0, 1]} series={[{ key: "first", label: "The first", color: "var(--s1)", width: 2 }, { key: "used", label: "All used", color: "var(--s2)" }, { key: "turned", label: "Turned in a year", color: "var(--text-3)" }]} /></> : null}</Card>;
}

export function StretchedView({ rows, result, spec }: ViewProps) {
  const d = found<{ cheap: number; dear: number; of: number; expected: number | null; factors: number }>(result, "fh_left");
  return <Card result={result} card="fh_left">{() => d ? <><Leads items={[[`${d.cheap + d.dear} of ${d.of}`, d.expected ? `This far out, where chance alone gives ${Math.round(d.expected)}` : "This far out"], [String(d.cheap), "Cheap"], [String(d.dear), "Dear"]]} />
    <Grid rows={rows} fields={spec?.fields} label="Stretched names" cols={["name", "sector", { key: "score", heat: true, write: (v) => signedNumber(v) }, "side", { key: "half", write: (v) => Number(v).toFixed(1) }, { key: "gap", tone: true, write: s1 }, { key: "after", tone: true, write: s1 }, { key: "explained", write: p0 }]} /></> : null}</Card>;
}
const signedNumber = (v: unknown) => `${Number(v) > 0 ? "+" : ""}${Number(v).toFixed(1)}`;

type Traded = { yearly: number; sharpe: number; sharpe_low: number; sharpe_high: number; fall: number; luck: number; before: number; held: number; from: string };
export function TradedView({ rows, result }: ViewProps) {
  const d = found<Traded>(result, "fh_traded");
  return <Card result={result} card="fh_traded">{() => d ? <><Leads items={[[s1(d.yearly), "A year, after costs", tone(d.yearly)], [f2(d.sharpe), `Sharpe ratio, ${f2(d.sharpe_low)} to ${f2(d.sharpe_high)}`], [f2(d.before), "Before costs"], [p0(d.fall), "Worst fall"]]} />
    <TimeSeries data={rows} height={260} directLabels format={f2} refLines={[{ y: 1 }]} series={[{ key: "net", label: "After costs", color: "var(--s1)", width: 2 }, { key: "gross", label: "Before costs", color: "var(--text-3)" }]} />
    <Say>{`${Math.round(d.held)} names held on a usual day. ${d.luck < 0.05 ? "More than luck explains." : "Luck explains it."}`}</Say></> : null}</Card>;
}
export function TradedYears({ rows, result }: ViewProps) {
  return <Card result={result} card="fh_traded">{() => <Pairs tones a="Before costs" b="After costs" format={s1} rows={rows.map((r) => ({ label: String(r.year), a: Number(r.gross), b: Number(r.net) }))} />}</Card>;
}
export function LeftPairs({ rows, result, spec }: ViewProps) {
  const d = found<{ left: number; was: number; factors: number }>(result, "fh_pairs");
  return <Card result={result} card="fh_pairs">{() => d ? <><Leads items={[[f2(d.left), `Average link left between two names, ${f2(d.was)} before`]]} />
    <Grid rows={rows} fields={spec?.fields} label="Pairs" cols={[{ key: "pair", wide: true }, { key: "sector", wide: true }, { key: "link", heat: true, write: f2 }, { key: "plain", write: f2 }, "began", { key: "chance", write: odds }]} /></> : null}</Card>;
}
