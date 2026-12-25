"use client";

import { useState } from "react";
import { Dumbbell } from "@/charts/Dumbbell";
import { Heatmap } from "@/charts/Heatmap";
import { useOptions } from "@/modules/portfolio/card";
import { Quilt } from "@/modules/portfolio/views/History";
import { Card, day, f2, found, Grid, Leads, pct, Pairs, Pick, Ranges, Say, signed, tone, type Row } from "@/modules/portfolio/views/parts";
import type { ViewProps } from "@/modules/research/outputs/types";
import { useOpenFactor } from "../FactorPick";

const p0 = (v: unknown) => pct(v, 0), z = (v: unknown) => (typeof v === "number" ? `${v > 0 ? "+" : ""}${v.toFixed(1)}` : "");

/** Each factor's move beside where that stands among all its earlier ones. */
export function RankedView({ rows, result, spec }: ViewProps) {
  const [o, set] = useOptions("f_ranked", result), go = useOpenFactor(), top = Math.max(...rows.map((r) => Math.abs(Number(r.made))), 1e-9);
  const bar = (v: unknown) => <span className="fa-move"><span><u /><i data-tone={tone(v)} style={{ width: `${(Math.abs(Number(v)) / top) * 50}%`, [Number(v) < 0 ? "right" : "left"]: "50%" }} /></span><b>{signed(v, 1)}</b></span>;
  const place = (v: unknown, r: Row) => <span className="fa-place" title={`Better than ${p0(v)} of its past`}><span><i style={{ left: `${Number(v) * 100}%` }} data-far={Number(v) < 0.05 || Number(v) > 0.95 || undefined} /></span><b>{String(r.said ?? "")}</b></span>;
  return <Card result={result} card="f_ranked">{() => <>
    <Pick label="Over" value={String(o.span)} options={[["1", "Day"], ["5", "Week"], ["21", "Month"], ["63", "3 months"], ["ytd", "This year"], ["252", "Year"], ["756", "3 years"]]} onChange={(span) => set({ span })} />
    <Grid rows={rows} fields={spec?.fields} label="Factors" onRow={(r) => go(String(r.key))} cols={["name", "theme", { key: "made", write: bar }, { key: "share", label: "Place in its past", write: place }, { key: "since", write: (v) => (v ? day(v) : "") }, { key: "yearly", tone: true, write: (v) => signed(v, 1) }, { key: "published", tone: true, write: (v) => (v === null ? "" : signed(v, 1)) }]} />
  </>}</Card>;
}

export function QuiltView({ rows, result }: ViewProps) {
  const [o, set] = useOptions("f_quilt", result);
  return <Card result={result} card="f_quilt">{() => <><Pick label="By" value={String(o.by)} options={[["month", "Month"], ["quarter", "Quarter"], ["year", "Year"]]} onChange={(by) => set({ by })} />
    <Quilt rows={rows.map((r) => ({ at: String(r.period), place: Number(r.place), name: String(r.name), value: Number(r.made) }))} /></>}</Card>;
}

export function SwingsView({ rows, result }: ViewProps) {
  const d = found<{ wild: number; of: number }>(result, "f_swings");
  return <Card result={result} card="f_swings">{() => <>{d ? <Leads items={[[`${d.wild} of ${d.of}`, "Swing more than on 90% of earlier days"]]} /> : null}
    <Ranges band="Usual range" mark="Now" format={p0} rows={rows.map((r) => ({ label: String(r.name), lo: Number(r.low), hi: Number(r.high), at: Number(r.now) }))} /></>}</Card>;
}

type Show = "now" | "was" | "moved";
export function LinksView({ rows, result }: ViewProps) {
  const [show, setShow] = useState<Show>("now"), d = found<{ names: string[] }>(result, "f_links"), names = d?.names ?? [], at = new Map(rows.map((r) => [`${r.a}|${r.b}`, r]));
  const value = (r?: Row) => (r ? (show === "moved" ? Number(r.now) - Number(r.was) : Number(r[show])) : null);
  return <Card result={result} card="f_links">{() => <><Pick<Show> label="Show" value={show} options={[["now", "Now"], ["was", "Before"], ["moved", "Change"]]} onChange={setShow} />
    <Heatmap rows={names.map((n, i) => `${i + 1}  ${n}`)} cols={names.map((_, i) => String(i + 1))} values={names.map((a) => names.map((b) => (a === b ? null : value(at.get(`${a}|${b}`)))))} format={f2} /></>}</Card>;
}
export function TurnedView({ rows, result }: ViewProps) {
  return <Card result={result} card="f_links">{() => <Dumbbell shared aLabel="Before" bLabel="Now" rows={rows.map((r) => ({ label: String(r.pair), a: Number(r.was), b: Number(r.now), format: f2, neutral: true }))} />}</Card>;
}

const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
export function SeasonView({ rows, result }: ViewProps) {
  const d = found<{ month: string; best: string; best_made: number; stand_out: number }>(result, "f_season"), names = [...new Set(rows.map((r) => String(r.name)))], at = new Map(rows.map((r) => [`${r.name}|${r.month}`, r])), sure = (i: number, j: number) => Number(at.get(`${names[i]}|${MONTHS[j]}`)?.luck) < 0.05;
  return <Card result={result} card="f_season">{() => d ? <><Leads items={[[d.best, `Best in ${d.month}, ${signed(d.best_made, 1)} on average`], [String(d.stand_out), "Outlined, more than luck explains"]]} />
    <Heatmap rows={names} cols={MONTHS} values={names.map((n) => MONTHS.map((x) => (at.get(`${n}|${x}`)?.made as number | undefined) ?? null))} format={(v) => signed(v, 1)} outline={sure} highlightRow={undefined} /></> : null}</Card>;
}

export function RoomView({ rows, result }: ViewProps) {
  const d = found<{ spread: number; spread_usual: number; spread_share: number }>(result, "f_room");
  return <Card result={result} card="f_room">{() => d ? <><Leads items={[[p0(d.spread), `Between a good name and a bad one, usually ${p0(d.spread_usual)}`]]} />
    <Pairs a="Names it needs" b="Names pulling their way" top={1} format={p0} rows={rows.map((r) => ({ label: String(r.name), a: 0.5, b: Number(r.breadth), note: `Gap ${p0(r.now)}, usually ${p0(r.usual)}` }))} /></> : null}</Card>;
}

export function CrowdView({ rows, result, spec }: ViewProps) {
  const d = found<{ shorts: boolean; crowded: string[] }>(result, "f_crowd"), go = useOpenFactor(), n = (key: string) => ({ key, heat: true, write: z });
  return <Card result={result} card="f_crowd">{() => <>
    <Leads items={[[`${d?.crowded.length ?? 0} of ${rows.length}`, "More than one standard deviation above usual"]]} />
    <Grid rows={rows} fields={spec?.fields} label="Crowding" onRow={(r) => go(String(r.key))} cols={["name", n("score"), n("together"), n("swing"), n("ran"), n("shorts")]} />
    {d?.shorts ? null : <Say>Short interest is not on this computer, so the score is the other three.</Say>}
  </>}</Card>;
}
