"use client";

import { useQueryClient } from "@tanstack/react-query";
import { useRouter } from "next/navigation";
import { useState } from "react";
import toast from "react-hot-toast";
import { Forest } from "@/charts/Forest";
import { Heatmap } from "@/charts/Heatmap";
import { TimeSeries } from "@/charts/TimeSeries";
import { XYPlot } from "@/charts/XYPlot";
import { call, EMPTY, type Saved } from "@/modules/portfolio/api";
import { useOptions } from "@/modules/portfolio/card";
import { Card, day, dollars, f2, found, Grid, Leads, odds, Pairs, pct, Pick, Say, shares, signed, TakeOrders, tone } from "@/modules/portfolio/views/parts";
import type { ViewProps } from "@/modules/research/outputs/types";
import { metaFor } from "../api";

type Rows = ViewProps["rows"];
const p0 = (v: unknown) => pct(v, 0), p1 = (v: unknown) => pct(v, 1), s1 = (v: unknown) => signed(v, 1), times = (v: unknown) => `${Number(v).toFixed(1)} times`, hue = (i: number) => `var(--s${(i % 6) + 1})`;
const sure = (lo: unknown, hi: unknown) => (Number(lo) > 0 ? "up" as const : Number(hi) < 0 ? "down" as const : "muted" as const);
/** Money in words short enough for an axis. */
const sum = (v: number) => (v >= 1e9 ? `$${Number((v / 1e9).toPrecision(2))} bn` : v >= 1e6 ? `$${Number((v / 1e6).toPrecision(2))} m` : `$${Math.round(v / 1e3)} k`);
const days = (v: unknown) => { const n = Number(v); return n < 0.1 ? "Under 0.1" : n.toFixed(1); };

type Mix = { names: string[]; yearly: number; low: number; high: number; sharpe: number; fall: number; alone: number };
export function MixView({ rows, result }: ViewProps) {
  const d = found<Mix>(result, "fc_mix");
  return <Card result={result} card="fc_mix">{() => d ? <><Leads items={[[s1(d.yearly), `A year, ${s1(d.low)} to ${s1(d.high)}`, tone(d.yearly)], [f2(d.sharpe), `Sharpe ratio, ${f2(d.alone)} for the best factor alone`], [p0(d.fall), "Worst fall"]]} />
    <TimeSeries data={rows} height={340} log directLabels format={(v) => v.toFixed(v < 10 ? 1 : 0)} series={[...d.names.map((label, i) => ({ key: `f${i}`, label, color: hue(i + 1), muted: true })), { key: "mix", label: "The mix", color: "var(--s1)", width: 2.5 }]} /></> : null}</Card>;
}
export function FixedView({ rows, result, spec }: ViewProps) {
  return <Card result={result} card="fc_mix">{() => <Grid rows={rows} fields={spec?.fields} on={(r) => Boolean(r.mine)} cols={["way", { key: "sharpe", heat: true, write: f2 }, { key: "yearly", tone: true, write: s1 }, { key: "volatility", write: p1 }, { key: "fall", write: p0 }, { key: "wait", write: (v) => `${Number(v).toFixed(1)} years` }]} />}</Card>;
}
export function MixNow({ rows, result }: ViewProps) {
  return <Card result={result} card="fc_mix">{() => <Pairs a="Of the money" b="Of the risk" format={p0} rows={rows.map((r) => ({ label: String(r.name), a: Number(r.weight), b: Number(r.risk), note: `Alone: ${s1(r.yearly)} a year, Sharpe ratio ${f2(r.sharpe)}` }))} />}</Card>;
}

type Timing = { ways: string[]; best: string; lead: number; luck: number; beat: number; of: number; lost: Record<string, string> };
export function TimingView({ rows, result }: ViewProps) {
  const d = found<Timing>(result, "fc_timing");
  return <Card result={result} card="fc_timing">{() => d ? <><Leads items={[[`${d.beat} of ${d.of}`, "Ways beat the fixed mix by more than luck, all tries counted"], [s1(d.lead), `A year at the same risk, ${d.best.charAt(0).toLowerCase()}${d.best.slice(1)}`, tone(d.lead)]]} />
    <Forest format={(v) => signed(v, 2)} formatX={(v) => signed(v, 1)} rows={rows.map((r) => ({ label: String(r.way), sub: `Luck ${odds(r.picked)}, last ten years ${signed(r.after, 2)}`, estimate: Number(r.lead), lo: r.low as number, hi: r.high as number, tone: Number(r.picked) < 0.05 ? sure(r.low, r.high) : "muted" }))} />
    {Object.keys(d.lost).length ? <Say>{Object.entries(d.lost).map(([k, v]) => `${k}: ${v}.`).join(" ")}</Say> : null}</> : null}</Card>;
}
export function TimingTable({ rows, result, spec }: ViewProps) {
  return <Card result={result} card="fc_timing">{() => <Grid rows={rows} fields={spec?.fields} cols={["way", { key: "lead", tone: true, write: (v) => signed(v, 2) }, { key: "sharpe", write: f2 }, { key: "luck", write: odds }, { key: "picked", write: odds }, { key: "tilt", tone: true, write: (v) => signed(v, 2) }, { key: "after", tone: true, write: (v) => signed(v, 2) }, { key: "traded", write: times }]} />}</Card>;
}
export function LeadView({ rows, result }: ViewProps) {
  const d = found<Timing>(result, "fc_timing");
  return <Card result={result} card="fc_timing">{() => d ? <TimeSeries data={rows} height={280} directLabels format={p0} refLines={[{ y: 0, label: "The fixed mix" }]} series={d.ways.map((label, i) => ({ key: `w${i}`, label, color: hue(i), width: label === d.best ? 2.5 : 1.25, muted: label !== d.best }))} /> : null}</Card>;
}
const grid = (rows: Rows, r: string, c: string, v: string, less = 0) => { const rs = [...new Set(rows.map((x) => String(x[r])))], cs = [...new Set(rows.map((x) => String(x[c])))], at = new Map(rows.map((x) => [`${x[r]}|${x[c]}`, x[v] as number])); return { rows: rs, cols: cs, values: rs.map((a) => cs.map((b) => { const n = at.get(`${a}|${b}`); return n === undefined ? null : n - less; })) }; };
export function TiltNow({ rows, result }: ViewProps) {
  return <Card result={result} card="fc_timing">{() => <Heatmap {...grid(rows, "way", "name", "tilt", 1)} format={(v) => `${(v + 1).toFixed(1)}x`} />}</Card>;
}

type Scaling = { gain: number; gain_capped: number; now: number };
export function ScalingView({ rows, result, spec }: ViewProps) {
  const d = found<Scaling>(result, "fc_swings");
  return <Card result={result} card="fc_swings">{() => d ? <><Leads items={[[signed100(d.gain_capped), "Sharpe ratio gained without borrowing", tone(d.gain_capped)], [signed100(d.gain), "With it", tone(d.gain)], [`${d.now.toFixed(1)} times`, "Would be held now"]]} />
    <Grid rows={rows} fields={spec?.fields} cols={["way", { key: "sharpe", heat: true, write: f2 }, { key: "yearly", tone: true, write: s1 }, { key: "volatility", write: p1 }, { key: "fall", write: p0 }, { key: "times", write: f2 }, { key: "borrowed", write: p0 }]} /></> : null}</Card>;
}
const signed100 = (v: number) => `${v > 0 ? "+" : ""}${v.toFixed(2)}`;
export function ScaleView({ rows, result }: ViewProps) {
  return <Card result={result} card="fc_swings">{() => <TimeSeries data={rows} height={260} directLabels zeroFill={false} format={(v) => `${v.toFixed(1)}x`} refLines={[{ y: 1 }]} series={[{ key: "free", label: "With borrowing", color: "var(--s2)" }, { key: "capped", label: "Without", color: "var(--s1)", width: 2 }]} />}</Card>;
}

type States = { now: number; state: string; spells: number };
export function StatesView({ rows, result }: ViewProps) {
  return <Card result={result} card="fc_states">{() => <Heatmap {...grid(rows, "name", "state", "yearly")} format={s1} />}</Card>;
}
export function ChanceView({ rows, result }: ViewProps) {
  const d = found<States>(result, "fc_states");
  return <Card result={result} card="fc_states">{() => d ? <><Leads items={[[p0(d.now), "Chance that the market is wild now"], [d.state, "The likeliest state"]]} /><TimeSeries data={rows} height={240} directLabels format={p0} series={[{ key: "wild", label: "Wild", color: "var(--s1)" }]} /></> : null}</Card>;
}
export function SpellsView({ rows, result, spec }: ViewProps) {
  return <Card result={result} card="fc_states">{() => <Grid rows={rows} fields={spec?.fields} cols={["state", { key: "days", write: p0 }, "spells", { key: "length", write: (v) => `${Number(v)} days` }, { key: "late", write: (v) => (v === null ? "–" : `${Number(v)} days`) }]} />}</Card>;
}

type Events = { events: string[]; after: number; error: number | null; up: number; of: number; name: string; choices: [string, string][] };
export function EventsView({ rows, result }: ViewProps) {
  const [o, set] = useOptions("fc_events", result), d = found<Events>(result, "fc_events"), [typed, setTyped] = useState<string | null>(null), line = (k: string) => rows.filter((r) => typeof r[k] === "number").map((r) => ({ x: Number(r.day), y: Number(r[k]) }));
  return <div className="rs"><div className="pf-top"><Pick label="Around" value={String(o.what)} options={[["peaks", "Last rate rise"], ["start", "Recession starts"], ["end", "Recession ends"], ["start_said", "Recession announced"], ["end_said", "Its end announced"], ["own", "My dates"]]} onChange={(what) => set({ what })} />
    {d ? <select className="input sm" aria-label="Factor" value={String(o.factor)} onChange={(e) => set({ factor: e.target.value })}>{d.choices.map(([k, n]) => <option key={k} value={k}>{n}</option>)}</select> : null}</div>
    {o.what === "own" ? <input className="input sm" aria-label="My dates" placeholder="2020-02-19, 2008-09-15" value={typed ?? String(o.dates)} onChange={(e) => setTyped(e.target.value)} onBlur={(e) => { set({ dates: e.target.value }); setTyped(null); }} onKeyDown={(e) => { if (e.key === "Enter") e.currentTarget.blur(); }} /> : null}
    <Card result={result} card="fc_events">{() => d ? <><Leads items={[[s1(d.after), `After, on average${d.error === null ? "" : `, give or take ${p1(d.error * 1.645)}`}`, tone(d.after)], [`${d.up} of ${d.of}`, "Times it rose"]]} />
      <XYPlot height={300} points={[]} xLabel="Months from the event" yLabel={d.name} formatX={(v) => v.toFixed(0)} formatY={p0} refX={[{ x: 0 }]} refY={[{ y: 0, color: "var(--line-3)" }]} lines={[...d.events.map((label, i) => ({ label: day(label), points: line(`e${i}`), color: "var(--text-4)", width: 1, muted: true })), { label: "Average", points: line("average"), color: "var(--s1)", width: 2.5 }, { label: "Up to now", points: line("now"), color: "var(--s2)", width: 2 }]} /></> : null}</Card></div>;
}
export function CasesView({ rows, result }: ViewProps) {
  return <Card result={result} card="fc_events">{() => <Pairs tones a="Before" b="After" format={s1} rows={rows.map((r) => ({ label: day(r.event), a: Number(r.before), b: Number(r.after) }))} />}</Card>;
}
export function EconomyView({ rows, result }: ViewProps) {
  const d = found<{ now: string; clear: number; of: number }>(result, "fc_economy");
  return <Card result={result} card="fc_economy">{() => d ? <><Leads items={[[d.now, "Now"], [`${d.clear} of ${d.of}`, "Told apart from zero"]]} /><Heatmap {...grid(rows, "name", "corner", "yearly")} format={s1} /></> : null}</Card>;
}
export function CornersView({ rows, result, spec }: ViewProps) {
  return <Card result={result} card="fc_economy">{() => <Grid rows={rows} fields={spec?.fields} on={(r) => Boolean(r.now)} cols={["corner", "months", "spells"]} />}</Card>;
}

type Hold = { names: number; swing: number; far: number; reach: number; cash: number | null; mode: string };
export function HoldView({ rows, result, spec }: ViewProps) {
  const [o, set] = useOptions("fc_hold", result), d = found<Hold>(result, "fc_hold"), router = useRouter(), qc = useQueryClient(), [busy, setBusy] = useState(false), pid = String(metaFor(result).run.payload.portfolio_id ?? "");
  const make = async () => {
    setBusy(true);
    try { const p = await call<Saved>("POST", "/portfolios", { ...EMPTY, name: "Factor mix", holdings: rows.map((r) => ({ ref: String(r.ref), weight: Number(r.weight), target: Number(r.weight), group: String(r.sector), account: "" })) }); await qc.invalidateQueries(); router.push(`/portfolio?p=${p.id}`); } catch (e) { toast.error((e as Error).message); } finally { setBusy(false); }
  };
  const aim = async () => { setBusy(true); try { await call("POST", `/portfolios/${pid}/targets`, { targets: Object.fromEntries(rows.map((r) => [String(r.ref), Number(r.weight)])) }); toast.success("Targets set"); router.push(`/portfolio/rebalance?p=${pid}`); } catch (e) { toast.error((e as Error).message); } finally { setBusy(false); } };
  return <div className="rs"><div className="pf-top"><Pick label="Book" value={String(o.mode)} options={[["long", "Long only"], ["some", "130/30"], ["neutral", "Neutral"]]} onChange={(mode) => set({ mode })} />
    {rows.length ? <span className="fa-parts">{pid && o.mode === "long" ? <button type="button" className="btn sm" disabled={busy} onClick={() => void aim()}>Set as its targets</button> : null}<button type="button" className="btn sm" disabled={busy} onClick={() => void make()}>Make a portfolio</button></span> : null}</div>
    <Card result={result} card="fc_hold">{() => d ? <><Leads items={[[String(d.names), "Names"], [p1(d.far), o.mode === "neutral" ? "Likely swing in a year" : "Likely distance from the market in a year"], [p0(d.reach), "Of the lean a book without limits would reach"], ...(d.cash !== null ? [[dollars(d.cash), "Left in cash by whole shares"] as [string, string]] : [])]} />
      <Grid rows={rows} fields={spec?.fields} label="Names" first={(r) => <span className="fa-co"><b>{String(r.name)}</b>{r.company ? <span>{String(r.company)}</span> : null}</span>} cols={["name", "sector", { key: "weight", tone: o.mode !== "long", write: (v) => pct(v, 2) }, { key: "apart", tone: true, write: (v) => signed(v, 2) }, { key: "shares", write: shares }, { key: "money", write: dollars }, { key: "days", write: days }, { key: "score", write: f2 }]} /></> : null}</Card></div>;
}
export function LeanView({ rows, result }: ViewProps) {
  return <Card result={result} card="fc_hold">{() => <Pairs tones b="Exposure" format={f2} rows={rows.map((r) => ({ label: String(r.name), b: Number(r.lean) }))} />}</Card>;
}
export function ModesView({ rows, result, spec }: ViewProps) {
  return <Card result={result} card="fc_hold">{() => <Grid rows={rows} fields={spec?.fields} on={(r) => Boolean(r.mine)} cols={["mode", { key: "reach", heat: true, write: p0 }, { key: "swing", write: p1 }, { key: "gross", write: p0 }, { key: "borrow", write: (v) => pct(v, 2) }, "names"]} />}</Card>;
}
type Orders = { buys: number; sells: number; cost: number; cash: number; count: number };
export function OrdersView({ rows, result, spec }: ViewProps) {
  const d = found<Orders>(result, "fc_orders");
  return <Card result={result} card="fc_orders">{() => d ? <><div className="pf-top"><Leads items={[[String(d.count), "Orders"], [dollars(d.buys), "Bought"], [dollars(d.sells), "Sold"], [dollars(d.cost), "Cost"]]} />
    <TakeOrders rows={rows.map((r) => ({ side: String(r.side), name: String(r.name), shares: Number(r.shares), price: Number(r.price), money: Number(r.money) }))} /></div>
    <Grid rows={rows} fields={spec?.fields} label="Orders" first={(r) => <span className="fa-co"><b>{String(r.name)}</b><span>{String(r.side)}</span></span>} cols={["name", { key: "shares", write: shares }, { key: "price", write: (v) => dollars(v) }, { key: "money", write: (v) => dollars(v) }, { key: "days", write: days }]} /></> : null}</Card>;
}

export function OrderView({ rows, result }: ViewProps) {
  const d = found<{ won: string; lead: number; luck: number }>(result, "fc_order");
  return <Card result={result} card="fc_order">{() => d ? <><Leads items={[[d.won, `Won by ${p1(d.lead)} a year at the same risk`], [odds(d.luck), "Chance it is luck"]]} /><TimeSeries data={rows} height={260} log directLabels format={f2} refLines={[{ y: 1 }]} series={[{ key: "mixed", label: "Mix first", color: "var(--s1)", width: 2 }, { key: "picked", label: "Pick first", color: "var(--s2)" }]} /></> : null}</Card>;
}
export function OrderTable({ rows, result, spec }: ViewProps) {
  return <Card result={result} card="fc_order">{() => <Grid rows={rows} fields={spec?.fields} cols={["way", { key: "sharpe", write: f2 }, { key: "yearly", tone: true, write: s1 }, { key: "fall", write: p0 }, { key: "traded", write: times }]} />}</Card>;
}
type Money = { gross: number; most: number | null; best: number; small: number };
export function MoneyView({ rows, result }: ViewProps) {
  const d = found<Money>(result, "fc_money");
  return <Card result={result} card="fc_money">{() => d ? <><Leads items={[[d.most === null ? "Over $10 bn" : d.most ? sum(d.most) : "None", d.most === 0 ? "Its trades cost more than it earns at any size" : "Can follow it before nothing is left"], [s1(d.gross), "A year before any cost", tone(d.gross)], [s1(d.small), "After costs, with $1 m", tone(d.small)]]} />
    <XYPlot height={280} logX points={rows.map((r) => ({ x: Number(r.money), y: Number(r.net), label: sum(Number(r.money)), detail: [["Return a year", s1(r.net)], ["Days to get out", days(r.out)]] }))} limits={[-0.2, null]} xLabel="Money that follows it" yLabel="Return a year" formatX={sum} formatY={p0} refY={[{ y: 0, color: "var(--line-3)" }]} lines={[{ label: "After costs", points: rows.map((r) => ({ x: Number(r.money), y: Number(r.net) })), color: "var(--s1)" }]} /></> : null}</Card>;
}
