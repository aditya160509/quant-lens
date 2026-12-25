"use client";

import { useRouter } from "next/navigation";
import { SERIES } from "@/charts/core";
import { XYPlot } from "@/charts/XYPlot";
import { featureHref } from "@/modules/research/catalog";
import { isNum } from "@/modules/research/format";
import type { ViewProps } from "@/modules/research/outputs/types";
import { useDo, useOverview, usePanel } from "../api";
import { metaOf, useOptions } from "../card";
import { Card, dollars, f2, found, gained, Grid, Leads, Pairs, pct, pts, Say, shares, TakeOrders, type Row } from "./parts";

type Orders = { sold: number; bought: number; cash: number; cost: number; tax: number; unknown: number; off_before: number; off_after: number; date: string; count: number; by_weight: boolean; big: string[] };
/** Orders need something to aim at, so without targets the card offers three ways to set them. */
function NoTargets({ id, why }: { id: string; why: string }) {
  const act = useDo(), open = usePanel((s) => s.open), router = useRouter(), held = ((useOverview(id).data?.tables.holdings ?? []) as { ref: string; weight: number }[]).filter((r) => r.ref);
  const set = (weight: (r: { weight: number }) => number) => void act.targets(id, Object.fromEntries(held.map((r) => [r.ref, weight(r)])), undefined);
  return <div className="pf-none pf-ask"><Say>{why}</Say><button type="button" className="btn sm" disabled={!held.length} onClick={() => set(() => 1 / held.length)}>Equal weights</button><button type="button" className="btn sm" disabled={!held.length} onClick={() => set((r) => r.weight)}>As held now</button><button type="button" className="btn sm" onClick={() => router.push(featureHref("pfconstruct"))}>Choose a method</button><button type="button" className="btn sm" onClick={() => open({ kind: "edit", id })}>Type them in</button></div>;
}
/** What to trade, with its cost and tax, to take away as text or a file or to mark as done. */
export function OrdersView({ rows, result, spec }: ViewProps) {
  const d = found<Orders>(result, "orders"), act = useDo(), m = metaOf(result), money = Number(m.run.payload.money ?? 0) || 0;
  const done = () => { if (window.confirm(`Change the holdings of ${m.portfolio.name} as if these ${d?.count} orders filled at the last price?`)) void act.done(m.portfolio.id, { orders: rows.map((r) => ({ ref: String(r.ref), shares: Number(r.shares) * (r.side === "Buy" ? 1 : -1), price: Number(r.price) })), cost: d?.cost ?? 0, money }); };
  if (m.refused.orders) return <NoTargets id={m.portfolio.id} why={m.refused.orders} />;
  return <Card result={result} card="orders">{() => d ? d.count ? <>
    <div className="pf-top"><Leads items={[[`${pct(d.off_before, 1)} to ${pct(d.off_after, 1)}`, "Off target"], [dollars(d.sold), "To sell"], [dollars(d.bought), "To buy"], [dollars(d.cash), "Cash left"], [dollars(d.cost), "Costs"], [dollars(d.tax), "Tax, estimate"]]} />
      <span className="pf-btns"><TakeOrders rows={rows.map((r) => ({ side: String(r.side), name: String(r.name), shares: Number(r.shares), price: Number(r.price), money: Number(r.money) }))} /><button type="button" className="btn sm" onClick={done}>Mark as done</button></span></div>
    <Grid rows={rows} fields={spec?.fields} cols={["name", { key: "side" }, { key: "shares", write: shares }, "price", "money", { key: "gain", tone: true, write: (v) => (isNum(v) ? gained(v) : "") }, { key: "tax", write: (v) => (isNum(v) ? dollars(v) : "") }, ...(rows.some((r) => Number(r.of_volume) >= 0.001) ? [{ key: "of_volume", write: (v: unknown, r: Row) => (r.big ? <span className="pf-verdict" data-bad>{pct(v, 1)}</span> : isNum(v) && v >= 0.001 ? pct(v, 1) : "") }] : [])]} />
    {d.unknown > 1 || d.big.length ? <Say>{`${d.unknown > 1 ? `${dollars(d.unknown)} is sold without a cost on record, so its tax is not in the estimate.` : ""}${d.big.length ? ` ${d.big.join(", ")} would be a large part of a day's trading.` : ""}`}</Say> : null}
  </> : <Say>{`Nothing to trade. The portfolio is ${pct(d.off_before, 1)} off its targets.`}</Say> : null}</Card>;
}

/** Each holding on its own line: the band, the target, where it is and where the orders put it. */
export function DriftView({ rows, result }: ViewProps) {
  // A short holding starts the scale below zero.
  const seen = rows.flatMap((r) => [r.now, r.after, r.target, r.high]).filter(isNum), top = Math.max(...seen, 0.01) * 1.05, low = Math.min(0, ...rows.flatMap((r) => [r.now, r.after, r.target]).filter(isNum)) * 1.05, at = (v: unknown) => `${((Math.max(low, Math.min(Number(v), top)) - low) / (top - low)) * 100}%`;
  return <Card result={result} card="drift">{() => (
    <div className="pf-drift" role="table" aria-label="Now, target and after">
      <div className="pf-pairs-key" role="row"><span role="columnheader"><i className="now" />Now</span><span role="columnheader"><i className="aim" />Target</span><span role="columnheader"><i className="end" />After</span><span className="pf-ends" aria-hidden="true"><span>Now</span><span>Target</span></span></div>
      {rows.map((r) => <div key={String(r.name)} role="row" className="pf-pair" data-out={r.outside ? true : undefined}><span role="rowheader">{String(r.name)}</span>
        <span className="pf-drift-track" aria-hidden="true">{isNum(r.low) && isNum(r.high) ? <s style={{ left: at(r.low), width: `${((Math.min(r.high, top) - Math.max(r.low, low)) / (top - low)) * 100}%` }} /> : null}<u style={{ left: at(r.target) }} /><i className="now" style={{ left: at(r.now) }} /><i className="end" style={{ left: at(r.after) }} /></span>
        <span role="cell" className="num">{pct(r.now, 1)}</span><span role="cell" className="num" data-was>{pct(r.target, 1)}</span></div>)}
    </div>)}</Card>;
}

type Worth = { cost: number; tax: number; share: number; saved: number; stray: number; ratio: number | null; trade: boolean; inside: boolean };
export function WorthIt({ rows, result }: ViewProps) {
  const d = found<Worth>(result, "worth_it"), text = (r: Row, v: unknown) => (r.unit === "ratio" ? f2(v) : pct(v, 1));
  return <Card result={result} card="worth_it">{() => d ? <>
    <Leads items={[[dollars(d.cost + Math.max(d.tax, 0)), `Costs and tax, ${pct(d.share, 2)} of the portfolio`], [`${pts(d.saved).replace("+", "")} points`, "Less it can stray from the plan in a year"]]} />
    <table className="ch-rows pf-few"><thead><tr><th scope="col" /><th scope="col">Left alone</th><th scope="col">After the orders</th></tr></thead><tbody>{rows.map((r) => <tr key={String(r.key)}><th scope="row">{String(r.measure)}</th><td>{text(r, r.now)}</td><td>{text(r, r.then)}</td></tr>)}</tbody></table>
    <Say>{!d.trade ? "There is nothing to trade." : d.inside ? "Every holding is inside its band, so doing nothing is fine." : d.saved < d.share ? "The trades cost more than the drift is worth. Waiting, or using new money, is cheaper." : "A holding is outside its band, and the trades cost less than the drift they remove."}</Say>
  </> : null}</Card>;
}

export const LotsSold = ({ rows, result, spec }: ViewProps) => <Card result={result} card="lots_sold">{() => rows.length ? <Grid rows={rows} fields={spec?.fields} cols={["name", "bought", { key: "shares", write: shares }, "cost", "price", { key: "gain", tone: true, write: (v) => (isNum(v) ? gained(v) : "–") }, "term"]} /> : <Say>These orders sell nothing.</Say>}</Card>;
export function HarvestView({ rows, result, spec }: ViewProps) {
  const d = found<{ loss: number; saves: number }>(result, "harvest");
  return <Card result={result} card="harvest">{() => rows.length ? <>
    <Leads items={[[dollars(d?.loss), "Losses held"], [dollars(d?.saves), "Tax they could save, at most"]]} />
    <Grid rows={rows} fields={spec?.fields} cols={["name", "loss", "saves", "bought", { key: "rule", wide: true, write: (v) => (v ? String(v) : "Clear") }, "swap", { key: "like", write: (v) => (isNum(v) ? f2(v) : "") }]} />
  </> : <Say>No lot is held at a loss worth taking.</Say>}</Card>;
}

type Routes = { months: number; near: number; monthly: number; off: number; saved: number; unknown: number; dates: boolean };
/** Four ways to the targets beside each other: what each costs in tax and how long the mix is off. */
export function RoutesView({ rows, result, spec }: ViewProps) {
  const d = found<Routes>(result, "routes");
  return <Card result={result} card="routes">{() => d ? <>
    <Grid rows={rows} fields={spec?.fields} cols={["route", { key: "months", write: (v) => (!isNum(v) ? `Not in ${d.months}` : v === 0 ? "Now" : String(v)) }, { key: "tax", write: dollars }, { key: "gains", write: dollars }, { key: "cost", write: dollars }, { key: "stray", write: (v) => pct(v, 1) }, { key: "off", write: (v) => pct(v, 1) }]} />
    {d.unknown > 0 || d.dates ? <Say>{d.unknown > 0 ? `Tax leaves out ${dollars(d.unknown)} of lots with no cost on record.` : "Without buy dates every gain counts as made within a year."}</Say> : null}
  </> : null}</Card>;
}
export function RouteLines({ rows, result }: ViewProps) {
  const names = [...new Set(rows.map((r) => String(r.route)))];
  return <Card result={result} card="routes">{() => <XYPlot points={[]} height={250} xLabel="Months" yLabel="Off target" formatX={(v) => v.toFixed(0)} formatY={(v) => pct(v, 0)} limits={[0, null]} lines={names.map((n, i) => ({ label: n, color: SERIES[i], width: 2, points: rows.filter((r) => r.route === n).map((r) => ({ x: Number(r.month), y: Number(r.off) })) }))} />}</Card>;
}

type Large = { ref: string; name: string; choices: [string, string][]; share: number; risk: number; to: number; years: number; tax: number; tax_once: number; unknown: number; volatility: number; first: number; end: number; cash: number };
export function LargeView({ rows, result, spec }: ViewProps) {
  const [, set] = useOptions("large", result), d = found<Large>(result, "large");
  return <Card result={result} card="large">{() => d ? <>
    <div className="pf-top"><Leads items={[[pct(d.share, 0), `Of the money, ${pct(d.risk, 0)} of the risk`], [dollars(d.tax), `Tax over ${d.years} year${d.years > 1 ? "s" : ""}, ${dollars(d.tax_once)} at once`], [pct(d.end, 1), `Volatility at the end, now ${pct(d.volatility, 1)}`, "up"]]} />
      <select className="input sm" aria-label="Holding" value={d.ref} onChange={(e) => set({ holding: e.target.value })}>{d.choices.map(([k, n]) => <option key={k} value={k}>{n}</option>)}</select></div>
    <Grid rows={rows} fields={spec?.fields} cols={[{ key: "year", write: (v) => (v === 0 ? "Now" : String(v)) }, { key: "share", write: (v) => pct(v, 1) }, { key: "sold", write: dollars }, { key: "gain", write: dollars }, { key: "tax", write: dollars }, { key: "volatility", write: (v) => pct(v, 1) }]} />
    {d.unknown > 0 ? <Say>{`Tax leaves out ${dollars(d.unknown)} with no cost on record.`}</Say> : null}
  </> : null}</Card>;
}
export function LargeRest({ rows, result }: ViewProps) {
  const act = useDo(), id = metaOf(result).portfolio.id, d = found<Large>(result, "large");
  return <Card result={result} card="large">{() => <>
    <Pairs a="Now" b="In the first year" format={(v) => pct(v, 1)} rows={rows.map((r) => ({ label: String(r.name), a: r.now as number, b: r.then as number }))} />
    <div className="pf-foot"><button type="button" className="btn sm" onClick={() => void act.targets(id, Object.fromEntries(rows.map((r) => [String(r.ref), Number(r.then)])), d?.cash)}>Use as targets</button></div>
  </>}</Card>;
}
