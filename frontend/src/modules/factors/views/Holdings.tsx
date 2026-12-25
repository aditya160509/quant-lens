"use client";

import { useState } from "react";
import { Forest } from "@/charts/Forest";
import { Heatmap } from "@/charts/Heatmap";
import { TimeSeries } from "@/charts/TimeSeries";
import { useOptions } from "@/modules/portfolio/card";
import { Card, day, dollars, f2, found, Grid, Leads, Pairs, pct, Pick, Say, signed, tone } from "@/modules/portfolio/views/parts";
import type { ViewProps } from "@/modules/research/outputs/types";
import { useOpenFactor } from "../FactorPick";

type Rows = ViewProps["rows"];
const p0 = (v: unknown) => pct(v, 0), p1 = (v: unknown) => pct(v, 1), p2 = (v: unknown) => (v === null ? "–" : pct(v, 2)), s1 = (v: unknown) => signed(v, 1), s2 = (v: number) => `${v > 0.004 ? "+" : ""}${v.toFixed(2).replace(/^-(?=0\.00$)/, "")}`;
const sure = (lo: unknown, hi: unknown) => (Number(lo) > 0 ? "up" as const : Number(hi) < 0 ? "down" as const : "muted" as const);
const grid = (rows: Rows, r: string, c: string, v: string) => { const rs = [...new Set(rows.map((x) => String(x[r])))], cs = [...new Set(rows.map((x) => String(x[c])))], at = new Map(rows.map((x) => [`${x[r]}|${x[c]}`, x[v] as number | null])); return { rows: rs, cols: cs, values: rs.map((a) => cs.map((b) => at.get(`${a}|${b}`) ?? null)) }; };
const Choose = ({ label, value, options, onChange }: { label: string; value: string; options: string[]; onChange: (v: string) => void }) => <select className="input sm" aria-label={label} value={value} onChange={(e) => onChange(e.target.value)}>{options.map((n) => <option key={n}>{n}</option>)}</select>;

export function LedgerView({ rows, result }: ViewProps) {
  const [o, set] = useOptions("fe_ledger", result), d = found<{ whole: number; own: number }>(result, "fe_ledger");
  return <Card result={result} card="fe_ledger">{() => d ? <><div className="pf-top"><Leads items={[[s1(d.whole), "In all", tone(d.whole)], [s1(d.own), "From names by themselves", tone(d.own)]]} /><Pick label="Over" value={String(o.span)} options={[["q", "3 months"], ["1", "Year"], ["3", "3 years"], ["5", "5 years"]]} onChange={(span) => set({ span })} /></div>
    <Pairs tones b="Added to the return" format={s1} rows={rows.filter((r) => r.kind !== "all" && (Math.abs(Number(r.made)) >= 0.0005 || r.kind === "own")).slice(0, 16).map((r) => ({ label: String(r.name), b: Number(r.made) }))} /></> : null}</Card>;
}
export function LedgerLine({ rows, result }: ViewProps) {
  return <Card result={result} card="fe_ledger">{() => <TimeSeries data={rows} height={340} directLabels format={p0} refLines={[{ y: 0 }]} series={[{ key: "total", label: "In all", color: "var(--text)", width: 2 }, { key: "market", label: "The market", color: "var(--s1)" }, { key: "sectors", label: "Sectors", color: "var(--s2)" }, { key: "styles", label: "Styles", color: "var(--s3)" }, { key: "own", label: "Names", color: "var(--s4)" }]} />}</Card>;
}

type Names = { most: string; most_risk: number; most_money: number; own: number; bets: number; of: number };
export function RiskNames({ rows, result }: ViewProps) {
  const d = found<Names>(result, "fe_names");
  return <Card result={result} card="fe_names">{() => d ? <><Leads items={[[pct(d.most_risk), `Of the risk is ${d.most}, with ${pct(d.most_money)} of the money`], [d.bets.toFixed(1), `Holdings it really rests on, of ${d.of}`]]} />
    <Pairs a="Of the money" b="Of the risk" format={(v) => pct(v)} rows={rows.map((r) => ({ label: String(r.name), a: Number(r.money), b: Number(r.risk), note: `${p0(r.factors)} through factors, ${p0(r.own)} by itself. Swings ${p0(r.swing)} a year` }))} /></> : null}</Card>;
}
export function FromView({ rows, result }: ViewProps) {
  return <Card result={result} card="fe_names">{() => <Heatmap {...grid(rows, "factor", "name", "adds")} format={rows.every((r) => Math.abs(Number(r.adds)) < 0.05) ? (v) => v.toFixed(3) : s2} />}</Card>;
}
export function WithinView({ rows, result }: ViewProps) {
  const d = found<{ factor: string; lean: number; sector: string; adds: number }>(result, "fe_sector");
  return <Card result={result} card="fe_sector">{() => d ? <><Leads items={[[s2(d.lean), `Lean on ${d.factor.toLowerCase()}, the largest`], [d.sector, `Gives ${s2(d.adds)} of it`]]} /><Heatmap {...grid(rows, "sector", "factor", "adds")} format={s2} totals /></> : null}</Card>;
}

type Bets = { far: number; meant: number; largest: string | null; largest_risk: number | null };
export function BetsView({ rows, result }: ViewProps) {
  const [o, set] = useOptions("fe_bets", result), d = found<Bets>(result, "fe_bets"), meant = new Set(String(o.meant).split(",").map((x) => x.trim()).filter(Boolean)), flip = (n: string) => { const next = new Set(meant); if (!next.delete(n)) next.add(n); set({ meant: [...next].join(", ") }); };
  const top = Math.max(...rows.map((r) => Math.abs(Number(r.risk))), 0.01);
  return <Card result={result} card="fe_bets">{() => d ? <><Leads items={[[p1(d.far), "Likely distance from the market in a year"], d.largest ? [d.largest, `The largest you have not marked, ${p0(d.largest_risk)} of it`] : ["None", "Left unmarked"]]} />
    <table className="fa-bets"><thead><tr><th scope="col">Meant</th><th scope="col">Bet</th><th scope="col">Exposure</th><th scope="col" colSpan={2}>Of the risk against the market</th></tr></thead><tbody>{rows.map((r) => { const n = String(r.name); return <tr key={n} data-meant={meant.has(n) || undefined}><td><input type="checkbox" aria-label={`${n} is meant`} checked={meant.has(n)} onChange={() => flip(n)} /></td><th scope="row">{n}</th><td className="num">{r.exposure === null ? "" : s2(Number(r.exposure))}</td><td className="fa-bar"><i data-tone={Number(r.risk) < 0 ? "less" : undefined} style={{ width: `${(Math.abs(Number(r.risk)) / top) * 100}%` }} /></td><td className="num">{p0(r.risk)}</td></tr>; })}</tbody></table></> : null}</Card>;
}

type Off = { factor: string; choices: string[]; before: number; after: number; swing: number; swing_after: number; cost: number; yearly: number; was: number | null; held: number | null };
export function OffView({ rows, result }: ViewProps) {
  const [, set] = useOptions("fe_off", result), d = found<Off>(result, "fe_off");
  return <Card result={result} card="fe_off">{() => d ? <><div className="pf-top"><Leads items={[[`${s2(d.before)} to ${s2(d.after)}`, `Exposure to ${d.factor}`], [pct(d.cost + d.yearly, 2), "Cost in the first year"], [`${p1(d.swing)} to ${p1(d.swing_after)}`, "Volatility"]]} /><Choose label="Bet to take off" value={d.factor} options={d.choices} onChange={(factor) => set({ factor })} /></div>
    <Pairs tones b="Of the money" format={s1} rows={rows.map((r) => ({ label: `${r.side} ${r.name}`, b: Number(r.weight), note: `Its exposure is ${s2(Number(r.exposure))}` }))} /></> : null}</Card>;
}
export function OffLeft({ rows, result }: ViewProps) {
  return <Card result={result} card="fe_off">{() => <Pairs a="Before" b="After" format={s2} rows={rows.map((r) => ({ label: String(r.name), a: Number(r.before), b: Number(r.after) }))} />}</Card>;
}
export function OffLine({ rows, result }: ViewProps) {
  const d = found<Off>(result, "fe_off");
  return <Card result={result} card="fe_off">{() => d && rows.length ? <><Leads items={[[`${f2(d.was)} to ${f2(d.held)}`, "Average size of the exposure, before and after"]]} /><TimeSeries data={rows} height={240} directLabels format={f2} refLines={[{ y: 0 }]} series={[{ key: "before", label: "Before", color: "var(--text-3)" }, { key: "after", label: "After", color: "var(--s1)", width: 2 }]} /></> : <p className="pf-why">Too short a record to check it on days not seen.</p>}</Card>;
}

const WHY: Record<string, string> = { prices: "Mostly prices", trades: "Mostly trades", scores: "Mostly the names' own scores" };
export function MovedView({ rows, result, spec }: ViewProps) {
  const d = found<{ top: string; by: number; why: string; traded: boolean; from: string }>(result, "fe_moved");
  return <Card result={result} card="fe_moved">{() => d ? <><Leads items={[[s2(d.by), `${d.top}, the most, since ${day(d.from)}`], [WHY[d.why], "Why"]]} />
    <Grid rows={rows} fields={spec?.fields} cols={["name", { key: "was", write: (v) => s2(Number(v)) }, { key: "now", write: (v) => s2(Number(v)) }, { key: "prices", heat: true, write: (v) => s2(Number(v)) }, { key: "trades", heat: true, write: (v) => s2(Number(v)) }, { key: "scores", heat: true, write: (v) => s2(Number(v)) }]} />{d.traded ? null : <Say>No trades are known, so the holdings are taken to have been left alone.</Say>}</> : null}</Card>;
}
export function FundsView({ rows, result, spec }: ViewProps) {
  const d = found<{ nearest: string; apart: number; pays: number | null }>(result, "fe_funds"), [o, set] = useOptions("fe_funds", result);
  return <Card result={result} card="fe_funds">{() => d ? <>{d.pays === null ? null : <div className="pf-top"><button type="button" className="btn sm" aria-pressed={Boolean(o.cheap)} onClick={() => set({ cheap: !o.cheap })}>Only cheaper</button></div>}<Leads items={[[d.nearest, `Likely to end ${p1(d.apart)} away in a year`], ...(d.pays === null ? [] : [[p2(d.pays), "Yours costs a year"] as [string, string]])]} /><Grid rows={rows} fields={spec?.fields} cols={["name", { key: "apart", write: p1 }, { key: "cost", write: p2 }, { key: "together", heat: true, write: f2 }, { key: "made", tone: true, write: s1 }]} /></> : null}</Card>;
}

type Share = { name: string; company: string; sector: string; themes: string[]; choices: string[] };
export function ShareView({ rows, result, spec }: ViewProps) {
  const [, set] = useOptions("fe_share", result), d = found<Share>(result, "fe_share"), [typed, setTyped] = useState<string | null>(null), go = useOpenFactor(), take = (t: string) => { setTyped(null); if (t.trim()) set({ name: t.trim().toUpperCase() }); }, whole = (v: unknown) => (v === null ? "–" : Number(v).toFixed(0));
  return <div className="rs"><div className="pf-top"><span className="fa-share-is"><b>{d?.company || d?.name}</b>{d?.sector ? <span>{d.sector}</span> : null}</span>
    <input className="input sm fa-ticker" aria-label="Ticker of a share" list="fa-share-list" placeholder="Ticker" value={typed ?? d?.name ?? ""} onFocus={(e) => e.target.select()} onChange={(e) => setTyped(e.target.value)} onBlur={(e) => take(e.target.value)} onKeyDown={(e) => { if (e.key === "Enter") take(e.currentTarget.value); }} /><datalist id="fa-share-list">{d?.choices.map((c) => <option key={c} value={c} />)}</datalist></div>
    <Card result={result} card="fe_share">{() => <Grid rows={rows} fields={spec?.fields} label="Factors" onRow={(r) => go(String(r.key))} cols={["name", { key: "all", heat: true, write: whole }, { key: "sector", heat: true, write: whole }, "figure"]} />}</Card></div>;
}
export function ShareLine({ rows, result }: ViewProps) {
  const d = found<Share>(result, "fe_share"), [on, setOn] = useState<string | null>(null), at = d ? Math.max(0, d.themes.indexOf(on ?? d.themes[0])) : 0;
  return <Card result={result} card="fe_share">{() => d ? <><div className="pf-top"><span /><Choose label="Theme" value={d.themes[at]} options={d.themes} onChange={setOn} /></div><TimeSeries data={rows} height={320} directLabels zeroFill={false} format={(v) => v.toFixed(0)} refLines={[{ y: 50.5, label: "The middle" }]} limits={[0, 100]} series={d.themes.map((label, i) => ({ key: `t${i}`, label, color: i === at ? "var(--s1)" : "var(--text-4)", width: i === at ? 2.5 : 1, muted: i !== at }))} /></> : null}</Card>;
}

export function DryView({ rows, result }: ViewProps) {
  const d = found<{ effect: number; clear: boolean; last: number }>(result, "fe_dry");
  return <Card result={result} card="fe_dry">{() => d ? <><Leads items={[[s1(d.effect), d.clear ? "In a month when trading dries up" : "In a month when trading dries up, too little to tell from nothing", d.clear ? tone(d.effect) : undefined], [d.last > 0.5 ? "Harder" : d.last < -0.5 ? "Easier" : "As expected", "Trading this month"]]} />
    <Forest format={(v) => signed(v, 2)} formatX={(v) => pct(v, 1)} rows={rows.map((r, i) => ({ label: String(r.name), estimate: Number(r.effect), lo: Number(r.low), hi: Number(r.high), tone: sure(r.low, r.high), bold: i === 0 }))} /></> : null}</Card>;
}
export function BasketsView({ rows, result }: ViewProps) {
  const [o, set] = useOptions("fe_baskets", result), [text, setText] = useState(String(o.baskets ?? ""));
  return <div className="rs"><form className="fa-many" onSubmit={(e) => { e.preventDefault(); set({ baskets: text }); }}><textarea className="input" rows={3} aria-label="Themes, one on each line: name, tickers, start, reason, with bars between" placeholder="Weight loss | LLY, NVO | 2023-06-01 | New drugs" value={text} onChange={(e) => setText(e.target.value)} /><span><button className="btn sm primary">Measure these</button></span></form>
    {o.baskets ? <Card result={result} card="fe_baskets">{() => <Forest format={f2} rows={rows.map((r) => ({ label: String(r.name), sub: [r.why, r.since ? `since ${day(r.since)}` : "", `${p0(r.held)} of the money in it`, `made ${s1(r.made)} against the market`].filter(Boolean).join(", "), estimate: Number(r.beta), lo: Number(r.low), hi: Number(r.high), tone: sure(r.low, r.high) }))} />}</Card> : null}</div>;
}
export function SeveralView({ rows, result }: ViewProps) {
  return <Card result={result} card="fe_several">{() => <Heatmap {...grid(rows, "name", "factor", "lean")} format={s2} />}</Card>;
}
export function SeveralRisk({ rows, result, spec }: ViewProps) {
  return <Card result={result} card="fe_several">{() => <Grid rows={rows} fields={spec?.fields} on={(r) => r.name === "All together"} cols={["name", { key: "value", write: (v) => dollars(v) }, { key: "swing", write: p1 }, { key: "beta", write: f2 }, { key: "own", write: p0 }]} />}</Card>;
}

type Goal = { traded: number; names: number; added: number; far: number };
export function GoalView({ rows, result, spec }: ViewProps) {
  const [o, set] = useOptions("fe_goal", result), d = found<Goal>(result, "fe_goal"), styles = found<Off>(result, "fe_off")?.choices.slice(12) ?? [], m = /^(.+?)\s+(-?[\d.]+)$/.exec(String(o.want)), [style, setStyle] = useState(m?.[1] ?? ""), [to, setTo] = useState(m?.[2] ?? "0");
  const now = style || styles[1] || "Momentum";
  return <div className="rs"><form className="fa-parts" onSubmit={(e) => { e.preventDefault(); if (Number.isFinite(Number(to))) set({ want: `${now} ${Number(to)}` }); }}><Choose label="Style" value={now} options={styles.length ? styles : [now]} onChange={setStyle} />to<input className="input sm num fa-to" aria-label="Wanted exposure against the market" inputMode="text" value={to} onFocus={(e) => e.target.select()} onChange={(e) => setTo(e.target.value)} /><button className="btn sm primary">Find the smallest change</button></form>
    {o.want ? <Card result={result} card="fe_goal">{() => d ? <><Leads items={[[p0(d.traded), "Of the money moves"], [String(d.names), `Trades, ${d.added} in new names`], [p1(d.far), "Likely distance from today's in a year"]]} /><Grid rows={rows} fields={spec?.fields} label="Changes" cols={["name", { key: "now", write: p1 }, { key: "then", write: p1 }, { key: "change", tone: true, write: s1 }]} /></> : null}</Card> : null}</div>;
}
export function GoalLeft({ rows, result }: ViewProps) {
  return <Card result={result} card="fe_goal">{() => <Pairs a="Before" b="After" format={s2} rows={rows.map((r) => ({ label: `${r.name}${r.wanted === null ? "" : `, wanted ${s2(Number(r.wanted))}`}`, a: Number(r.before), b: Number(r.after) }))} />}</Card>;
}
