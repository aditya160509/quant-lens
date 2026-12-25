"use client";

import { useState } from "react";
import { Heatmap } from "@/charts/Heatmap";
import { TimeSeries } from "@/charts/TimeSeries";
import type { ViewProps } from "@/modules/research/outputs/types";
import { useDo } from "../api";
import { useOptions } from "../card";
import { Box } from "./Moves";
import { Card, day, dollars, f2, found, gained, Grid, Leads, Pairs, pct, pts, rowsOf, Say, signed, tone } from "./parts";

type Look = { volatility: number; yearly: number; fall: number };
type Neutral = { split: string; to: string; plain: Look; hedged: Look; left: number; gross: number };
export function NeutralView({ rows, result, spec }: ViewProps) {
  const d = found<Neutral>(result, "neutral"), [o, set] = useOptions("neutral", result);
  return <><div className="pf-rules"><div className="pf-foot"><span>Take away</span><Box text label="Take away" value={String(o.own)} width={170} onChange={(own) => set({ own })} /><span>with</span><Box text label="With" value={String(o.with_ || o.own)} width={170} onChange={(v) => set({ with_: v === o.own ? "" : v })} /></div></div>
    <Card result={result} card="neutral">{() => d ? <>
      <Leads items={[[pct(d.hedged.volatility, 1), `Volatility, ${pct(d.plain.volatility, 1)} without`], [pct(d.hedged.fall, 0), `Worst fall, ${pct(d.plain.fall, 0)} without`], [signed(d.hedged.yearly, 1), `A year, ${signed(d.plain.yearly, 1)} without`], [pct(d.left, 0), "Of the risk is left"]]} />
      <div className="pf-halves"><Grid rows={rows} fields={spec?.fields} cols={["name", { key: "size", write: (v) => `${Number(v) < 0 ? "Short" : "Buy"} ${pct(Math.abs(Number(v)), 0)}` }, { key: "money", write: (v) => dollars(Math.abs(Number(v))) }]} />
        <Grid rows={rowsOf(result, "neutral_drivers")} fields={{}} cols={[{ key: "driver", label: "Moves with" }, { key: "before", label: "Before", write: f2 }, { key: "after", label: "After", write: f2 }]} /></div>
      <Say>{`Sized on the days before ${day(d.split)}. Every figure is from the days after.`}</Say>
    </> : null}</Card></>;
}

type Hidden = { first: number; enough: number; holdings: number; largest: string };
export function HiddenView({ rows, result, spec }: ViewProps) {
  const d = found<Hidden>(result, "hidden"), loads = rowsOf(result, "hidden_loads"), names = [...new Set(loads.map((r) => String(r.name)))], of = rows.map((r) => String(r.driver));
  return <Card result={result} card="hidden">{() => d ? <>
    <Leads items={[[pct(d.first, 0), "Of the risk is one driver", d.first > 0.8 ? "down" : undefined], [String(d.enough), `Drivers make 90% of it, from ${d.holdings} holdings`]]} />
    <Grid rows={rows} fields={spec?.fields} cols={["driver", { key: "of", write: (v) => pct(v, 0) }, { key: "of_all", write: (v) => pct(v, 0) }, { key: "like", wide: true }, "alike", { key: "up", wide: true }, { key: "down", wide: true }]} />
    <Heatmap rows={of} cols={names} values={of.map((x) => names.map((n) => (loads.find((r) => r.driver === x && r.name === n)?.load as number) ?? null))} centered format={(v) => v.toFixed(1)} rowTitle="Moves" />
  </> : null}</Card>;
}

type Pair = { first: string; second: string; refs: [string, string]; what: string; now: number; low: number; high: number; whole: number; outside: boolean; days_out: number };
export function PairView({ rows, result }: ViewProps) {
  const d = found<Pair>(result, "pair"), [, set] = useOptions("pair", result), say = (v: number) => (d?.what === "ratio" ? signed(v, 0) : f2(v));
  return <Card result={result} card="pair">{() => d ? <>
    <div className="pf-top"><Leads items={[[say(d.now), `Now, usually ${say(d.low)} to ${say(d.high)}`, d.outside ? "down" : undefined], [f2(d.whole), "Correlation over all days"], [String(d.days_out), "Days out of its range this year"]]} />
      <div className="pf-foot"><Box text label="First" value={d.refs[0]} width={84} onChange={(first) => set({ first: first.toUpperCase(), second: d.refs[1] })} /><span>and</span><Box text label="Second" value={d.refs[1]} width={84} onChange={(second) => set({ first: d.refs[0], second: second.toUpperCase() })} /></div></div>
    <TimeSeries data={rows} height={240} format={say} band={{ lo: "low", hi: "high", label: "9 days in 10 until then" }} series={[{ key: "value", label: d.what === "beta" ? `${d.first} for 1 of ${d.second}` : d.what === "ratio" ? `${d.first} over ${d.second}, from its usual` : "Correlation", color: "var(--s1)", width: 2 }]} />
  </> : null}</Card>;
}

type Between = { from: string; to: string; days: number; result: number; money: number; market: number; own: number; market_move: number };
export function BetweenView({ rows, result }: ViewProps) {
  const d = found<Between>(result, "between"), [, set] = useOptions("between", result);
  return <Card result={result} card="between">{() => d ? <>
    <div className="pf-top"><Leads items={[[signed(d.result, 1), gained(d.money), tone(d.result)], [signed(d.market, 1), `From the market, which made ${signed(d.market_move, 1)}`, tone(d.market)], [signed(d.own, 1), "The holdings' own", tone(d.own)]]} />
      <div className="pf-foot"><input type="date" className="input sm" aria-label="From" value={d.from} onChange={(e) => { if (e.target.value) set({ start: e.target.value, end: d.to }); }} /><span>to</span><input type="date" className="input sm" aria-label="To" value={d.to} onChange={(e) => { if (e.target.value) set({ start: d.from, end: e.target.value }); }} /></div></div>
    <Pairs tones a="From the market" b="In all" format={(v) => pts(v)} rows={rows.map((r) => ({ label: String(r.name), a: r.market as number, b: r.part as number, note: `${pct(r.weight, 0)} of the money, moved ${signed(r.move, 0)}` }))} />
  </> : null}</Card>;
}

type Inside = { funds: { ref: string; name: string; weight: number; named: number; count: number }[]; lists: Record<string, string>; known: number; twice: number; largest: string | null };
/** Every company added up across the funds that hold it, from lists the reader pastes. */
export function LookInside({ rows, result, spec }: ViewProps) {
  const d = found<Inside>(result, "look_inside"), act = useDo(), [open, setOpen] = useState<string | null>(null), [text, setText] = useState(""), fund = d?.funds.find((f) => f.ref === open), some = Object.keys(d?.lists ?? {}).length > 0;
  const start = (ref: string) => { setOpen(open === ref ? null : ref); setText(d?.lists[ref] ?? ""); };
  return <Card result={result} card="look_inside">{() => d ? <>
    {some ? <Leads items={[[pct(d.known, 0), "Of the portfolio seen through funds"], [String(d.twice), "Held in more than one place"], d.largest ? [d.largest, "Largest in all"] : null]} /> : null}
    <div className="pf-foot"><span>What a fund holds</span>{d.funds.map((f) => <button key={f.ref} type="button" className="pf-tick" aria-pressed={open === f.ref} onClick={() => start(f.ref)}>{f.name}{f.count ? ` ${pct(f.named, 0)}` : ""}</button>)}</div>
    {fund ? <form className="pf-view" onSubmit={(e) => { e.preventDefault(); void act.inside(fund.ref, text).then((ok) => { if (ok) setOpen(null); }); }}><label>{`What ${fund.name} holds, a name and its share on each line`}<textarea className="input mono" rows={7} spellCheck={false} placeholder={"AAPL 7.1\nMSFT 6.4\nNVDA 5.9"} value={text} onChange={(e) => setText(e.target.value)} /></label><div className="pf-foot"><button className="btn sm primary">Save</button><button type="button" className="btn sm ghost" onClick={() => setOpen(null)}>Cancel</button></div></form> : null}
    {some ? <div className="pf-tall"><Grid rows={rows} fields={spec?.fields} cols={["name", { key: "total", write: (v) => pct(v, 2) }, { key: "direct", write: (v) => (Number(v) ? pct(v, 2) : "") }, { key: "through", write: (v) => (Number(v) ? pct(v, 2) : "") }, { key: "money", write: dollars }, { key: "funds", wide: true }]} /></div> : null}
  </> : null}</Card>;
}
