"use client";

import { useState } from "react";
import { Bars } from "@/charts/Bars";
import { SERIES } from "@/charts/core";
import { Forest } from "@/charts/Forest";
import { Heatmap } from "@/charts/Heatmap";
import { TimeSeries } from "@/charts/TimeSeries";
import { XYPlot } from "@/charts/XYPlot";
import { Plus, X } from "@/kit/icons";
import { useOptions } from "@/modules/portfolio/card";
import { Card, day, f2, found, Grid, Leads, Pairs, pct, Say, signed, tone } from "@/modules/portfolio/views/parts";
import type { ViewProps } from "@/modules/research/outputs/types";
import { Find, useOpenFactor } from "../FactorPick";

const p0 = (v: unknown) => pct(v, 0), p1 = (v: unknown) => pct(v, 1), p2 = (v: unknown) => (v === null ? "–" : pct(v, 2)), s1 = (v: unknown) => signed(v, 1);
const sum = (v: number) => (v >= 1e9 ? `$${(v / 1e9).toLocaleString("en", { maximumFractionDigits: 1 })} bn` : `$${(v / 1e6).toLocaleString("en", { maximumFractionDigits: 0 })} m`);
const days = (v: unknown) => (Number(v) < 0.1 ? "Under 0.1" : Number(v).toFixed(1));
const sure = (lo: unknown, hi: unknown) => (Number(lo) > 0 ? "up" as const : Number(hi) < 0 ? "down" as const : "muted" as const);

type Years = { best: [number, number]; worst: [number, number]; up: number; of: number };
export function YearsView({ rows, result }: ViewProps) {
  const d = found<Years>(result, "fl_years");
  return <Card result={result} card="fl_years">{() => d ? <><Leads items={[[s1(d.best[1]), `Best, ${d.best[0]}`, tone(d.best[1])], [s1(d.worst[1]), `Worst, ${d.worst[0]}`, tone(d.worst[1])], [`${d.up} of ${d.of}`, "Years above zero"]]} />
    <Bars height={240} signed format={p0} labelled={(y) => rows.length <= 24 || Number(y) % (rows.length > 60 ? 20 : 5) === 0} bars={rows.map((r) => ({ label: String(r.year), value: Number(r.made), detail: r.kind ? [["When", String(r.kind)]] : [] }))} /></> : null}</Card>;
}

export function CostsView({ rows, result }: ViewProps) {
  const d = found<{ traded: number; alive: number }>(result, "fl_costs");
  return <Card result={result} card="fl_costs">{() => d ? <><Leads items={[[`${d.alive} of ${rows.length - 1}`, "Costs that leave something"]]} />
    <Forest format={p1} formatX={p0} rows={rows.map((r, i) => ({ label: String(r.way), sub: i ? `${Number(r.each).toFixed(1)} bps a trade` : undefined, estimate: Number(r.yearly), lo: r.low as number, hi: r.high as number, tone: sure(r.low, r.high) }))} /></> : null}</Card>;
}

export function RoomView({ rows, result }: ViewProps) {
  const d = found<{ gross: number; most: number | null; small: number }>(result, "fl_room"), none = d && (d.most === 0 || d.gross <= 0);
  return <Card result={result} card="fl_room">{() => d ? <><Leads items={[[none ? "None" : d.most === null ? "Over $10 bn" : sum(d.most ?? 0), none ? "Nothing is left after costs at any size" : "Can follow it before nothing is left"], [s1(d.small), "A year after costs, with $1 m", tone(d.small)]]} />
    <XYPlot height={240} logX points={rows.map((r) => ({ x: Number(r.money), y: Number(r.net), label: sum(Number(r.money)), detail: [["Return a year", s1(r.net)], ["Days to get out", days(r.out)]] }))} limits={[-0.2, null]} xLabel="Money that follows it" yLabel="Return a year" formatX={sum} formatY={p0} refY={[{ y: 0, color: "var(--line-3)" }]} lines={[{ label: "After costs", points: rows.map((r) => ({ x: Number(r.money), y: Number(r.net) })), color: "var(--s1)" }]} /></> : null}</Card>;
}

type Pure = { plain: number; pure: number; plain_sharpe: number; pure_sharpe: number; taken: string[]; together: number };
export function PureView({ rows, result }: ViewProps) {
  const d = found<Pure>(result, "fl_pure");
  return <Card result={result} card="fl_pure">{() => d ? <><Leads items={[[`${s1(d.plain)} to ${s1(d.pure)}`, "A year, plain to pure"], [`${f2(d.plain_sharpe)} to ${f2(d.pure_sharpe)}`, "Sharpe ratio"], [f2(d.together), "Move together"]]} />
    <TimeSeries data={rows} height={260} log directLabels format={f2} refLines={[{ y: 1 }]} series={[{ key: "pure", label: "Pure", color: "var(--s1)", width: 2 }, { key: "plain", label: "Plain", color: "var(--text-3)" }]} />
    <Say>{`Taken out: sector, beta, dollars traded, ${d.taken.map((x) => x.toLowerCase()).join(", ")}.`}</Say></> : null}</Card>;
}
export function PureTable({ rows, result, spec }: ViewProps) {
  return <Card result={result} card="fl_pure">{() => <Grid rows={rows} fields={spec?.fields} cols={["way", { key: "yearly", tone: true, write: s1 }, { key: "low", write: s1 }, { key: "high", write: s1 }, { key: "volatility", write: p1 }, "sharpe", { key: "fall", write: p0 }]} />}</Card>;
}

export function WorldView({ rows, result }: ViewProps) {
  const d = found<{ up: number; clear: number; of: number; from: string; to: string; downloaded: string }>(result, "fl_world"), row = (r: (typeof rows)[number]) => ({ label: String(r.place), sub: `${Math.round(Number(r.years))} years`, estimate: Number(r.yearly), lo: r.low as number, hi: r.high as number, tone: sure(r.low, r.high), bold: Boolean(r.region) });
  return <Card result={result} card="fl_world">{() => d ? <><Leads items={[[`${d.up} of ${d.of}`, "Countries above zero"], [String(d.clear), "Of them by more than luck"]]} />
    <Forest format={p1} formatX={p0} rows={rows.map(row)} />
    <Say>{`${day(d.from)} to ${day(d.to)}, downloaded ${day(d.downloaded)}.`}</Say></> : null}</Card>;
}

export function FollowView({ rows, result }: ViewProps) {
  const d = found<{ best: string; together: number; of: number }>(result, "fl_funds");
  return <Card result={result} card="fl_funds">{() => d ? <><Leads items={[[d.best, `Closest of ${d.of} funds`], [f2(d.together), "Moves with it, market taken out"]]} />
    <Pairs tones b="Moves with it" format={f2} rows={rows.map((r) => ({ label: String(r.name), b: Number(r.together), note: `Exposure ${f2(r.beta)}, ${f2(r.low)} to ${f2(r.high)}. ${s1(r.made)} a year against the market${r.cost === null ? "" : `. Costs ${p2(r.cost)} a year`}` }))} /></> : null}</Card>;
}

export function StoryView({ rows, result }: ViewProps) {
  return <Card result={result} card="fl_story">{() => <dl className="fa-story">{rows.map((r) => <div key={String(r.part)}><dt>{String(r.part)}</dt><dd>{String(r.said)}</dd></div>)}</dl>}</Card>;
}

type Compared = { names: string[]; keys: string[]; from: string; to: string };
const colour = (i: number) => SERIES[i % SERIES.length];
export function CompareView({ rows, result, spec }: ViewProps) {
  const [, set] = useOptions("fl_compare", result), d = found<Compared>(result, "fl_compare"), [open, setOpen] = useState(false), others = d?.keys.slice(1) ?? [];
  const put = (keys: string[]) => set({ with_: keys.join(",") });
  return <Card result={result} card="fl_compare">{() => d ? <>
    <div className="fa-parts">{d.names.map((n, i) => <span key={d.keys[i]} className="fa-part"><i className="fa-dot" style={{ background: colour(i) }} />{n}{i && others.length > 1 ? <button type="button" aria-label={`Leave out ${n}`} onClick={() => put(others.filter((k) => k !== d.keys[i]))}><X size={13} /></button> : null}</span>)}
      {d.keys.length < 6 ? <button type="button" className="btn sm" onClick={() => setOpen(true)}><Plus size={13} />Add</button> : null}</div>
    <Grid rows={rows} fields={spec?.fields} label="Factors side by side" cols={["name", "record", { key: "yearly", tone: true, write: s1 }, { key: "volatility", write: p0 }, "sharpe", { key: "fall", write: p0 }, { key: "wait", write: (v) => `${Number(v).toFixed(0)} years` }, { key: "since", tone: true, write: (v) => (v === null ? "" : s1(v)) }, { key: "ten", tone: true, write: s1 }, { key: "traded", write: (v) => (v === null ? "" : `${Number(v).toFixed(1)} times`) }, { key: "net", tone: true, write: (v) => (v === null ? "" : s1(v)) }, "together"]} />
    {open ? <Find any current={d.keys[0]} onClose={() => setOpen(false)} take={(f) => put([...new Set([...others, f.key])].filter((k) => k !== d.keys[0]))} /> : null}</> : null}</Card>;
}
export function CompareLine({ rows, result }: ViewProps) {
  const d = found<Compared>(result, "fl_compare");
  return <Card result={result} card="fl_compare">{() => d ? <TimeSeries data={rows} height={300} log directLabels format={f2} refLines={[{ y: 1 }]} series={d.names.map((label, i) => ({ key: `f${i}`, label, color: colour(i), width: i ? 1.4 : 2 }))} /> : null}</Card>;
}

export function TwinWhy({ rows, result }: ViewProps) {
  return <Card result={result} card="fl_twin">{() => <Pairs b="Move together" format={f2} top={1} rows={rows.map((r) => ({ label: String(r.way), b: Number(r.together) }))} />}</Card>;
}

type Links = { apart: [string, string, number]; close: [string, string, number]; shown: number };
export function ThemeLinks({ rows, result }: ViewProps) {
  const d = found<Links>(result, "fl_links"), names = [...new Set(rows.map((r) => String(r.a)))], at = new Map(rows.map((r) => [`${r.a}|${r.b}`, Number(r.link)]));
  return <Card result={result} card="fl_links">{() => d ? <><Leads items={[[f2(d.close[2]), `${d.close[0]} and ${d.close[1].toLowerCase()}, closest`], [f2(d.apart[2]), `${d.apart[0]} and ${d.apart[1].toLowerCase()}, furthest apart`]]} />
    <Heatmap rows={names.map((n, i) => `${i + 1}  ${n}`)} cols={names.map((_, i) => String(i + 1))} values={names.map((a) => names.map((b) => (a === b ? null : at.get(`${a}|${b}`) ?? null)))} format={f2} /></> : null}</Card>;
}
export function SpaceView({ rows, result }: ViewProps) {
  const themes = [...new Set(rows.map((r) => String(r.theme)))].sort(), [show, setShow] = useState("Momentum"), go = useOpenFactor();
  return <Card result={result} card="fl_links">{() => <><label className="fa-inline">Theme<select className="input sm" value={show} onChange={(e) => setShow(e.target.value)}>{themes.map((t) => <option key={t}>{t}</option>)}</select></label>
    <XYPlot height={520} square xLabel="" yLabel="" formatX={() => ""} formatY={() => ""} groupColors={{ [show]: "var(--accent)", Others: "var(--text-4)" }} points={rows.map((r) => ({ x: Number(r.x), y: Number(r.y), label: String(r.name), group: r.theme === show ? show : "Others", detail: [["Theme", String(r.theme)], ["Return a year", s1(r.yearly)]] }))} />
    <div className="fa-parts">{rows.filter((r) => r.theme === show).map((r) => <button key={String(r.key)} type="button" className="btn sm" onClick={() => go(String(r.key))}>{String(r.name)}</button>)}</div></>}</Card>;
}

export function FilesView({ rows, result, spec }: ViewProps) {
  return <Card result={result} card="fl_files">{() => <Grid rows={rows} fields={spec?.fields} label="Files" cols={["file", "downloaded", "start", "end", "columns", "kept"]} />}</Card>;
}
export function ChangedView({ rows, result, spec }: ViewProps) {
  return <Card result={result} card="fl_files">{() => rows.length ? <Grid rows={rows} fields={spec?.fields} label="Changes" cols={["name", "before", "after", "year", { key: "by", tone: true, write: s1 }, "days", "when"]} /> : <p className="pf-why" role="status">Nothing yet. The next download is compared with this one</p>}</Card>;
}
export function ChecksView({ rows, result, spec }: ViewProps) {
  return <Card result={result} card="fl_checks">{() => <Grid rows={rows} fields={spec?.fields} label="Checks" cols={["what", "count", "example", "done"]} />}</Card>;
}
export function JumpsView({ rows, result, spec }: ViewProps) {
  const go = useOpenFactor();
  return <Card result={result} card="fl_checks">{() => rows.length ? <Grid rows={rows} fields={spec?.fields} label="Days" onRow={(r) => go(String(r.key))} cols={["name", "date", { key: "made", tone: true, write: s1 }, { key: "who", wide: true }]} /> : <p className="pf-why" role="status">No factor moved so far in a day</p>}</Card>;
}
export function FailedView({ rows, result, spec }: ViewProps) {
  return <Card result={result} card="fl_checks">{() => rows.length ? <Grid rows={rows} fields={spec?.fields} label="Figures" cols={["name", "end", "what", { key: "value", write: (v) => Number(v).toLocaleString("en", { maximumFractionDigits: 0 }) }, "why"]} /> : <p className="pf-why" role="status">No company figure had to be left out</p>}</Card>;
}
