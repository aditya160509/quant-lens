"use client";

import { TimeSeries } from "@/charts/TimeSeries";
import { DatePick } from "@/kit/DatePick";
import { isNum } from "@/modules/research/format";
import type { ViewProps } from "@/modules/research/outputs/types";
import { Dial } from "@/modules/studio/views/validate/ask";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { useDo } from "../api";
import { validateSet } from "../studio";
import { metaOf, useOptions } from "../card";
import { change, Card, day, dollars, f2, found, Grid, Leads, Pairs, pct, Pick, pts, Say, signed, TakeOrders, tone, type Row } from "./parts";

type Names = { gross: number; net: number; cash: number; borrowed: number; count: number; sectors: boolean };
/** Every name held on the last day, straight or through a strategy or another portfolio. */
export function NamesView({ rows, result }: ViewProps) {
  const [o, set] = useOptions("names", result), d = found<Names>(result, "names");
  return <Card result={result} card="names">{() => d ? <>
    <div className="pf-top"><Leads items={[[String(d.count), "Names"], [pct(d.gross, 0), "Longs plus shorts"], [pct(d.net, 0), "Longs less shorts"], d.borrowed > 0.0005 ? [pct(d.borrowed, 0), "Borrowed"] : [pct(d.cash, 0), "Cash"]]} />
      {d.sectors ? <Pick label="By" value={String(o.by)} options={[["name", "Name"], ["sector", "Sector"]]} onChange={(by) => set({ by })} /> : null}</div>
    <Pairs b="Held" format={(v) => pct(v, 1)} rows={rows.slice(0, 10).map((r) => ({ label: String(r.name), b: r.net as number, note: String(r.through) }))} />
  </> : null}</Card>;
}
export const NamesTable = ({ rows, result, spec }: ViewProps) => <Card result={result} card="names">{() => <Grid rows={rows} fields={spec?.fields} cols={["name", { key: "net", write: (v) => pct(v, 1) }, { key: "long", write: (v) => pct(v, 1) }, { key: "short", write: (v) => pct(v, 1) }, "money", "sector", { key: "through", wide: true }]} />}</Card>;

type Limited = { days: number; keep: number; largest: number; who: string };
export function NameLimits({ rows, result }: ViewProps) {
  const [o, set] = useOptions("name_limits", result), d = found<Limited>(result, "name_limits"), text = (r: Row, v: unknown) => (r.unit === "ratio" ? f2(v) : pct(v, 1));
  return <Card result={result} card="name_limits">{() => d ? <>
    <Dial label="Most in one name" value={Number(o.one)} min={0} max={50} step={1} times={100} unit="%" onChange={(one) => set({ one })} />
    <table className="ch-rows pf-few"><thead><tr><th scope="col" /><th scope="col">Without limits</th><th scope="col">With them</th></tr></thead><tbody>{rows.map((r) => <tr key={String(r.key)}><th scope="row">{String(r.measure)}</th><td>{text(r, r.now)}</td><td>{text(r, r.then)}</td></tr>)}</tbody></table>
    <Say>{`${d.who} has been as much as ${pct(d.largest, 0)}. ${d.days > 0 ? `The limits cut the portfolio on ${pct(d.days, 0)} of days and keep ${pct(d.keep, 0)} of it invested on average.` : "The limits never bind."}`}</Say>
  </> : null}</Card>;
}

type Meet = { apart: number; share: number; saved: number; cost: number; members: { id: string; weight: number }[] };
export function TogetherView({ rows, result, spec }: ViewProps) {
  const d = found<Meet>(result, "together"), router = useRouter();
  return <Card result={result} card="together">{() => d ? <>
    <div className="pf-top"><Leads items={[[pct(d.share, 1), "Of the trading meets its opposite"], [dollars(d.saved), `Costs a year that netting saves, at ${d.cost} bps`], [`${d.apart.toFixed(1)}×`, "Traded a year"]]} /><button type="button" className="btn sm" onClick={() => void validateSet(d.members).then((to) => router.push(to))}>Check in Validate</button></div>
    <Grid rows={rows} fields={spec?.fields} cols={["a", { key: "b", label: "And" }, "correlation", { key: "alike", write: (v) => pct(v, 0) }, { key: "cancels", write: (v) => pct(v, 1) }, { key: "verdict", write: (v) => (v ? <span className="pf-verdict" data-bad>{String(v)}</span> : "") }]} />
  </> : null}</Card>;
}

export function CapacityView({ rows, result, spec }: ViewProps) {
  const d = found<{ most: number | null; value: number; part: number }>(result, "capacity");
  return <Card result={result} card="capacity">{() => d ? <>
    <Leads items={[[isNum(d.most) ? dollars(d.most) : "–", `This portfolio can be, with trades at most ${pct(d.part, 0)} of a day's trading`], [dollars(d.value), "It is now"]]} />
    <Grid rows={rows} fields={spec?.fields} cols={["name", { key: "trades", write: (v) => Number(v).toLocaleString("en-US") }, "size", "volume", "capacity", "portfolio"]} />
  </> : null}</Card>;
}

export function WithoutView({ rows, result, spec }: ViewProps) {
  const d = found<{ most: string; sharpe: number; left: number; better: number }>(result, "without");
  return <Card result={result} card="without">{() => d ? <>
    <Grid rows={rows} fields={spec?.fields} cols={["name", "weight", { key: "yearly", write: (v) => pct(v, 1) }, { key: "volatility", write: (v) => pct(v, 1) }, "sharpe", { key: "sharpe_change", tone: true, write: change }, { key: "fall", write: (v) => pct(v, 0) }, { key: "fall_change", tone: true, write: (v) => pts(v) }]} />
    <Say>{`${d.most} matters most: without it the Sharpe ratio is ${f2(d.left)}, not ${f2(d.sharpe)}.`}</Say>
  </> : null}</Card>;
}

type Paper = { on: boolean; waiting?: boolean; since: string; backdated: boolean; benchmark: string; days: number; return: number; benchmark_return: number; sharpe: number | null; fall: number | null };
/** The portfolio followed from a day on, with the weights it had then. */
export function PaperView({ rows, result }: ViewProps) {
  const d = found<Paper>(result, "paper"), m = metaOf(result), act = useDo(), [since, setSince] = useState("");
  return <Card result={result} card="paper">{() => !d ? null : !d.on ? (
    <div className="pf-none pf-ask"><Say>Follow this portfolio with the weights it has now.</Say><DatePick label="From" value={since} empty="From today" onChange={(v) => setSince(v)} /><button type="button" className="btn sm" onClick={() => void act.paper(m.portfolio.id, since || null)}>Start on paper</button></div>
  ) : <>
    <div className="pf-top">{d.waiting ? <Say>{`Started on ${day(d.since)}. The prices end on ${day(m.as_of)}, so there is no day to show yet.`}</Say> : <Leads items={[[signed(d.return, 1), `Since ${day(d.since)}${d.backdated ? ", backdated" : ""}`, tone(d.return)], [signed(d.benchmark_return, 1), d.benchmark], isNum(d.sharpe) ? [f2(d.sharpe), "Sharpe"] : null, isNum(d.fall) ? [pct(d.fall, 1), "Worst fall"] : null]} />}
      <button type="button" className="btn sm ghost" onClick={() => { if (window.confirm("Stop following this portfolio on paper? Its paper record is removed.")) void act.paper(m.portfolio.id, null, true); }}>Stop</button></div>
    {rows.length > 1 ? <TimeSeries data={rows} height={260} format={(v) => `${v.toFixed(2)}×`} directLabels refLines={[{ y: 1 }]} series={[{ key: "benchmark", label: d.benchmark, color: "var(--text-3)" }, { key: "paper", label: "Portfolio", color: "var(--s1)", width: 2 }]} /> : null}
  </>}</Card>;
}
export const PaperBy = ({ rows, result }: ViewProps) => <Card result={result} card="paper">{() => <Pairs tones b="Added" format={(v) => pts(v)} rows={rows.map((r) => ({ label: String(r.name), b: r.added as number, note: `${signed(r.return, 1)} at ${pct(r.weight, 0)}` }))} />}</Card>;

export function StrategyOrders({ rows, result, spec }: ViewProps) {
  const d = found<{ apart: number; saved: number; date: string }>(result, "strategy_orders");
  return <Card result={result} card="strategy_orders">{() => rows.length ? <>
    <div className="pf-top"><Say>{`For the open after ${day(d?.date)}, from the signals at that close.${d && d.saved > 0.005 ? ` Opposite orders cancelled ${pct(d.saved, 0)} of the trading.` : ""}`}</Say><TakeOrders rows={rows.map((r) => ({ side: String(r.side), name: String(r.symbol), shares: Number(r.shares), price: Number(r.price), money: Number(r.money) }))} /></div>
    <Grid rows={rows} fields={spec?.fields} cols={["symbol", "side", { key: "shares", write: (v) => Number(v).toLocaleString("en-US") }, "price", "money", { key: "through", wide: true }]} />
  </> : <Say>{`The strategies have nothing to trade at the open after ${day(d?.date)}.`}</Say>}</Card>;
}
