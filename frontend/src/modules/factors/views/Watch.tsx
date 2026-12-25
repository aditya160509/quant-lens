"use client";

import { useEffect, useState } from "react";
import toast from "react-hot-toast";
import { Heatmap } from "@/charts/Heatmap";
import { PointRange } from "@/charts/PointRange";
import { TimeSeries } from "@/charts/TimeSeries";
import { X } from "@/kit/icons";
import { useActive, useCards } from "@/modules/portfolio/api";
import { useOptions } from "@/modules/portfolio/card";
import { Card, day, f2, found, Grid, Leads, Pairs, pct, Pick, Say, signed, tone } from "@/modules/portfolio/views/parts";
import type { ViewProps } from "@/modules/research/outputs/types";
import { ask, useVisit } from "../api";
import { useOpenFactor } from "../FactorPick";

const p0 = (v: unknown) => pct(v, 0), p1 = (v: unknown) => pct(v, 1), s1 = (v: unknown) => signed(v, 1), sd = (v: unknown) => (typeof v === "number" ? `${v > 0 ? "+" : ""}${v.toFixed(1)}` : "");

/** Keeps a card on the portfolio open in Portfolio, or the first one saved. */
function useMine(card: string, result: ViewProps["result"]) {
  const [o, set] = useOptions(card, result), active = useActive((s) => s.id), cards = useCards().data?.filter((c) => c.holdings) ?? [], id = cards.find((c) => c.id === active)?.id ?? cards[0]?.id ?? "";
  useEffect(() => { if (id && o.portfolio !== id) set({ portfolio: id }); }, [id, o.portfolio, set]);
  return [o, set, cards] as const;
}

type Spell = { name: string; start: string; days: number; made: number };
export function LeadsView({ rows, result }: ViewProps) {
  const [side, setSide] = useState<"Leads" | "Trails">("Leads"), d = found<{ leader: Spell; laggard: Spell }>(result, "f_lead"), now = side === "Leads" ? d?.leader : d?.laggard, go = useOpenFactor(), its = rows.filter((r) => r.side === side).reverse(), long = Math.max(...its.map((r) => Number(r.days)), 1);
  return <Card result={result} card="f_lead">{() => now ? <><Pick<"Leads" | "Trails"> label="Place" value={side} options={[["Leads", "Leading"], ["Trails", "Trailing"]]} onChange={setSide} /><Leads items={[[now.name, `For ${now.days} trading day${now.days === 1 ? "" : "s"}, ${s1(now.made)} meanwhile`]]} />
    <ol className="fa-spells">{its.slice(0, 12).map((r) => <li key={`${r.start}`}><button type="button" onClick={() => go(String(r.key))}><span>{String(r.name)}</span><i style={{ width: `${Math.max((Number(r.days) / long) * 100, 1)}%` }} /><span className="num">{day(r.start)}</span><span className="num">{Number(r.days)} days</span><b className="num" data-tone={tone(r.made)}>{s1(r.made)}</b></button></li>)}</ol></> : null}</Card>;
}
export function LengthsView({ rows, result }: ViewProps) {
  const names = [...new Set(rows.map((r) => String(r.name)))], cols = [...new Set(rows.map((r) => String(r.length)))], at = new Map(rows.map((r) => [`${r.name}|${r.length}`, r]));
  return <Card result={result} card="f_lengths">{() => <><Say>Share of its past that was calmer.</Say><Heatmap rows={names} cols={cols} centered={false} values={names.map((n) => cols.map((x) => (at.get(`${n}|${x}`)?.share as number | undefined) ?? null))} format={p0} /></>}</Card>;
}

type Cheap = { cheapest: string; cheapest_share: number; dearest: string; dearest_share: number; factor: string; choices: [string, string][] };
export function CheapView({ rows, result, spec }: ViewProps) {
  const [, set] = useOptions("f_cheap", result), d = found<Cheap>(result, "f_cheap");
  return <Card result={result} card="f_cheap">{() => d ? <><Leads items={[[d.cheapest, `Cheaper than in ${p0(d.cheapest_share)} of its past`], [d.dearest, `Dearer than in ${p0(1 - d.dearest_share)}`]]} />
    <Grid rows={rows} fields={spec?.fields} label="Factors" on={(r) => r.key === d.factor} onRow={(r) => set({ factor: String(r.key) })} cols={["name", { key: "share", label: "Cheaper than its past", heat: true, write: p0 }, { key: "inside", heat: true, write: p0 }, { key: "after", tone: true, write: (v, r) => (v === null ? "–" : <span title={`${r.cases} months`}>{s1(v)}</span>) }]} /></> : null}</Card>;
}
export function CheapLine({ rows, result }: ViewProps) {
  const d = found<Cheap>(result, "f_cheap");
  return <Card result={result} card="f_cheap">{() => d ? <><Leads items={[[d.choices.find(([k]) => k === d.factor)?.[1] ?? "", "Above the line, what it buys is cheaper than what it sells"]]} /><TimeSeries data={rows} height={300} directLabels format={f2} refLines={[{ y: 0 }]} series={[{ key: "value", label: "All names", color: "var(--s1)", width: 2 }, { key: "inside", label: "Inside sectors", color: "var(--s2)" }]} /></> : null}</Card>;
}

export function MineView({ rows, result }: ViewProps) {
  const [o, set, cards] = useMine("f_mine", result), d = found<{ name: string; all: number; said: string[] }>(result, "f_mine");
  if (!cards.length) return <p className="pf-why">Save a portfolio in Portfolio to see what factors did to it.</p>;
  return <Card result={result} card="f_mine">{() => d ? <><div className="pf-top"><Leads items={[[s1(d.all), `Added to ${d.name} by the factors it holds`, tone(d.all)]]} /><Pick label="Over" value={String(o.days)} options={[["1", "Day"], ["5", "Week"], ["21", "Month"], ["63", "3 months"]]} onChange={(days) => set({ days: Number(days) })} /></div>
    <Pairs tones b="It added" format={(v) => signed(v, 2)} rows={rows.map((r) => ({ label: `${r.name} ${s1(r.moved)}`, b: Number(r.made), note: String(r.said) }))} /><Say>{`${d.said[0]}. ${d.said[1]}.`}</Say></> : null}</Card>;
}
export function NewsView({ rows, result }: ViewProps) {
  const [o, set] = useOptions("f_news", result), before = useVisit((s) => s.before), d = found<{ since: string; days: number }>(result, "f_news"), go = useOpenFactor();
  useEffect(() => { useVisit.getState().come(); }, []);
  useEffect(() => { if (before && o.since !== before) set({ since: before }); }, [before, o.since, set]);
  return <Card result={result} card="f_news">{() => d ? rows.length ? <><Leads items={[[String(rows.length), `Since ${day(d.since)}`]]} /><ul className="fa-news">{rows.map((r) => <li key={String(r.what)}><button type="button" onClick={() => go(String(r.key))}><span>{String(r.what)}</span><b className="num" data-tone={tone(r.value)}>{r.value === null ? "" : s1(r.value)}</b></button></li>)}</ul></> : <p className="pf-why">{d.days ? `Nothing out of the ordinary since ${day(d.since)}.` : "No new prices since you were here."}</p> : null}</Card>;
}

type Rule = { what: string; key: string; days: number; line: number; portfolio?: string; made?: string };
const WHAT: [string, string][] = [["move", "Return"], ["swing", "Volatility"], ["fade", "Rank agreement"], ["exposure", "My exposure"]];
/** A line in words of its own, and what is crossed now. */
export function AlertsView({ rows, result, spec }: ViewProps) {
  const [, set] = useOptions("f_alerts", result), d = found<{ rules: Rule[]; choices: [string, string][]; styles: string[]; on: number }>(result, "f_alerts"), active = useActive((s) => s.id), cards = useCards().data ?? [];
  const [what, setWhat] = useState("move"), [key, setKey] = useState("mom_12"), [days, setDays] = useState("21"), [line, setLine] = useState("-5"), share = what === "move" || what === "swing";
  const keep = async (rules: Rule[]) => { try { await ask("PUT", "/alerts", { rules }); set({ kept: Date.now() }); } catch (e) { toast.error((e as Error).message); } };
  const add = () => { const n = Number(line); if (!line.trim() || !Number.isFinite(n)) return void toast.error("Give the line a number"); void keep([...(d?.rules ?? []), { what, key: what === "exposure" ? (d?.styles.includes(key) ? key : d?.styles[1] ?? "Momentum") : key, days: Number(days) || 21, line: share ? n / 100 : n, portfolio: cards.find((c) => c.id === active)?.id ?? cards[0]?.id ?? "" }]); };
  return <div className="rs"><form className="fa-parts" onSubmit={(e) => { e.preventDefault(); add(); }}>
    <select className="input sm" aria-label="What" value={what} onChange={(e) => setWhat(e.target.value)}>{WHAT.map(([k, n]) => <option key={k} value={k}>{n}</option>)}</select>
    <select className="input sm" aria-label="Of" value={key} onChange={(e) => setKey(e.target.value)}>{what === "exposure" ? d?.styles.map((n) => <option key={n}>{n}</option>) : d?.choices.map(([k, n]) => <option key={k} value={k}>{n}</option>)}</select>
    {share ? <label className="fa-inline">over<input className="input sm num" aria-label="Days" inputMode="numeric" value={days} onChange={(e) => setDays(e.target.value)} />days</label> : null}
    <label className="fa-inline">{what === "fade" ? "under" : "past"}<input className="input sm num" aria-label="Line" value={line} onChange={(e) => setLine(e.target.value)} />{share ? "%" : ""}</label><button className="btn sm primary">Set a line</button></form>
    <Card result={result} card="f_alerts">{() => rows.length ? <Grid rows={rows} fields={spec?.fields} label="Lines" on={(r) => Boolean(r.on)} cols={["line", { key: "on", write: (v) => (v ? "Yes" : "No") }, "times", { key: "after", tone: true, write: s1 }, { key: "right", write: p0 }, { key: "last", write: (v) => (v ? day(v) : "–") }, "since", { key: "i", label: "", write: (v, r) => <button type="button" className="icon-btn" aria-label={`Remove ${String(r.line)}`} onClick={() => void keep((d?.rules ?? []).filter((_, i) => i !== v))}><X size={12} /></button> }]} /> : <p className="pf-why">No lines yet. One you set is watched here and in what is new since your last visit.</p>}</Card></div>;
}

type Before = { high: number | null; low: number | null; tells: boolean; more: number; of: number };
export function BeforeView({ rows, result }: ViewProps) {
  const d = found<Before>(result, "f_before");
  return <Card result={result} card="f_before">{() => d ? <><Leads items={[[d.tells ? "Yes" : "Not clearly", "High scores came before falls"], [`${d.more} of ${d.of}`, "Factors fell more often after a high score"]]} />
    <PointRange height={230} robust={false} xLabel="Crowding score" yLabel="Fell within a year" format={p0} formatX={(v) => String(rows[Math.round(v)]?.score ?? "")} series={[{ label: "Fell", points: rows.map((r, i) => ({ x: i, y: Number(r.fell), lo: Number(r.low), hi: Number(r.high) })) }]} /></> : null}</Card>;
}
export function BeforeEach({ rows, result }: ViewProps) {
  return <Card result={result} card="f_before">{() => <Pairs a="After a low score" b="After a high one" format={p0} rows={rows.slice(0, 14).map((r) => ({ label: String(r.name), a: Number(r.low), b: Number(r.high), note: `${r.cases} months with a high score` }))} />}</Card>;
}
export function CaughtView({ rows, result, spec }: ViewProps) {
  const [, , cards] = useMine("f_caught", result), d = found<{ hot: string[]; share: number; longest: number | null; slowest: string | null; count: number }>(result, "f_caught"), many = (v: unknown) => (Number(v) < 0.1 ? "Under 0.1" : Number(v).toFixed(1));
  if (!cards.length) return <p className="pf-why">Save a portfolio in Portfolio to see which of its holdings crowded factors buy.</p>;
  return <Card result={result} card="f_caught">{() => d ? <><Leads items={[[p0(d.share), "Of the money is in names that crowded factors buy"], ...(d.longest === null ? [] : [[`${d.longest.toFixed(0)} days`, `To sell ${d.slowest} if others sell too`] as [string, string]])]} />
    {rows.length ? <Grid rows={rows} fields={spec?.fields} label="Holdings" cols={["name", { key: "weight", write: p1 }, { key: "factors", wide: true }, { key: "score", heat: true, write: sd }, { key: "alone", write: many }, { key: "crowd", write: many }]} /> : null}</> : null}</Card>;
}

export function HeldView({ rows, result }: ViewProps) {
  const d = found<{ end: string; managers: number; most: string; least: string }>(result, "f_held"), go = useOpenFactor();
  return <Card result={result} card="f_held">{() => d ? <><Leads items={[[d.most, "Large managers lean towards it most"], [d.least, "Against it most"]]} />
    <Pairs a="What it sells" b="What it buys" format={(v) => pct(v, 0)} onPick={(name) => { const r = rows.find((x) => x.name === name); if (r) go(String(r.key)); }} rows={rows.map((r) => ({ label: String(r.name), a: Number(r.sells), b: Number(r.buys), note: r.moved === null ? undefined : `Apart ${signed(r.gap, 1)}, a year before ${signed(r.moved, 1)}` }))} />
    <Say>{`Share of ${d.managers.toLocaleString("en-US")} managers who hold the usual name, on ${day(d.end)}. Reported up to 45 days later.`}</Say></> : null}</Card>;
}
