"use client";

import { Bars } from "@/charts/Bars";
import { Distribution } from "@/charts/Distribution";
import { SERIES } from "@/charts/core";
import { TimeSeries } from "@/charts/TimeSeries";
import { XYPlot } from "@/charts/XYPlot";
import { isNum, pct } from "@/modules/research/format";
import type { ViewProps } from "@/modules/research/outputs/types";
import { Accounts, Answer, Beside, Leads, cash, f2, found, n, share, table, whole, type Measured, type Rows } from "./answer";

export const usd = (v: number) => `${v < 0 ? "-" : ""}$${Math.abs(Math.round(v)).toLocaleString("en-US")}`;
/** The accounts of several versions as lines, the run's own on top. */
const Many = ({ rows, own, height = 250 }: { rows: Rows; own?: string; height?: number }) => <TimeSeries height={height} data={rows} format={cash} series={Object.keys(rows[0] ?? {}).filter((k) => k !== "date").sort((a, b) => Number(b === own) - Number(a === own)).map((k, i) => ({ key: k, label: k, color: k === own ? "var(--accent)" : SERIES[(i % (SERIES.length - 1)) + 1], width: k === own ? 2.2 : 1.3 }))} />;

/** The strategy with more and more money, each order moving its own price. */
export function AccountSizes({ result }: ViewProps) {
  return <Answer result={result}>{() => {
    const rows = table(result, "account_sizes"), d = found<{ half: number | null; over: boolean; none: boolean; capital: number }>(result, "sizes")!, line = (k: string, label: string, color: string) => ({ label, color, width: 2, points: rows.map((r) => ({ x: n(r.capital), y: n(r[k]) })) });
    return (
      <div className="ch-split"><XYPlot height={270} logX points={[]} lines={[line("cagr", "Return a year", "var(--accent)")]} xLabel="Account" yLabel="Return a year" formatX={cash} formatY={(v) => pct(v, 0)} refX={[{ x: d.capital, label: "This run" }, ...(d.half ? [{ x: d.half, label: "Half is left", color: "var(--warn)" }] : [])]} refY={[{ y: 0 }]} />
        <div className="rs-scroll"><table className="ch-rows"><thead><tr><th scope="col">Account</th><th scope="col">Return a year</th><th scope="col">Sharpe</th><th scope="col">Slippage</th><th scope="col">Of a day's volume</th></tr></thead><tbody>{rows.map((r) => <tr key={String(r.capital)}><th scope="row">{cash(r.capital)}</th><td>{share(r.cagr, 1)}</td><td>{f2(r.sharpe)}</td><td>{pct(r.slippage, 2)}</td><td>{n(r.share_of_day) < 0.0001 ? "under 0.01%" : pct(r.share_of_day, 2)}</td></tr>)}</tbody></table></div></div>
    );
  }}</Answer>;
}

type Orders = { count: number; median: number; large: number; largest: number; over: number; bar: number; slowest: number };
const thinShare = (v: unknown) => (isNum(v) ? (v < 0.0001 ? "under 0.01%" : pct(v, v < 0.01 ? 2 : 1)) : "–");
/** Every order against the shares its name trades in a day. */
export function OrderSizes({ result }: ViewProps) {
  return <Answer result={result}>{() => {
    const rows = table(result, "order_sizes"), d = found<Orders>(result, "orders")!;
    return (
      <div className="rs"><Leads items={[[thinShare(d.median), "of a day's volume, middle order"], [thinShare(d.large), "1 order in 20 is above"], [thinShare(d.largest), "largest"], [pct(d.over, d.over < 0.1 ? 1 : 0), `above ${pct(d.bar, 1)}`, d.over > 0.05 ? "down" : undefined], [d.slowest < 1 ? "Under a day" : `${whole(Math.ceil(d.slowest))} days`, "to trade the largest"]]} />
        <div className="ch-split"><Distribution values={rows.map((r) => r.share_of_day).filter(isNum).map((v) => Math.log10(Math.max(v, 1e-7)))} observed={Math.log10(d.bar)} observedLabel="Large" xLabel="Order, of a day's volume" format={(v) => { const x = 10 ** v; return pct(x, x < 0.0001 ? 4 : x < 0.01 ? 2 : 0); }} height={210} />
          <table className="ch-rows"><thead><tr><th scope="col">Largest</th><th scope="col">Date</th><th scope="col">Order</th><th scope="col">Of a day</th></tr></thead><tbody>{rows.slice(0, 6).map((r) => <tr key={`${String(r.symbol)}${String(r.date)}${String(r.side)}`}><th scope="row">{String(r.symbol)}, {String(r.side)}</th><td>{String(r.date)}</td><td>{cash(r.traded)}</td><td>{thinShare(r.share_of_day)}</td></tr>)}</tbody></table></div></div>
    );
  }}</Answer>;
}

/** The same strategy filled at other prices. */
export function FillPrices({ result }: ViewProps) {
  return <Answer result={result}>{() => { const rows = table(result, "fill_prices"); return <div className="ch-split"><Many rows={table(result, "fill_lines")} own={String(rows.find((r) => r.used)?.fill ?? "")} /><Accounts rows={rows} name="fill" head="Filled at" /></div>; }}</Answer>;
}

/** The same signals under every way to size them. */
export function OtherSizes({ result }: ViewProps) {
  return <Answer result={result}>{() => { const rows = table(result, "sizing"); return <div className="ch-split"><Many rows={table(result, "sizing_lines")} own={String(rows.find((r) => r.used)?.size ?? "")} /><Accounts rows={rows} name="size" head="Sized by" extra={[["invested", "Invested", (v) => share(v, 0)]]} /></div>; }}</Answer>;
}

type Over = { kind: "lever" | "vol" | "slump"; was: Measured; now: Measured; size: number; changes: number; ruined: boolean; best_times: number; best_cagr: number };
/** The finished account held at another size, all the time or by its own state. */
export function Overlay({ result }: ViewProps) {
  return <Answer result={result}>{() => {
    const d = found<Over>(result, "overlay")!, rows = table(result, "overlay"), levels = table(result, "overlay_levels");
    return (
      <div className="ch-split"><TimeSeries height={260} log data={rows} format={cash} series={[{ key: "changed", label: "Changed", color: "var(--accent)", width: 2 }, { key: "tested", label: "As tested", color: "var(--text-3)" }]} />
        <div className="rs">{d.ruined ? <p className="bd-find error">This loses everything.</p> : <Beside was={d.was} now={d.now} />}
          {d.kind === "lever" ? <XYPlot height={170} points={[]} lines={[{ label: "Return a year", color: "var(--accent)", points: levels.map((r) => ({ x: n(r.times), y: n(r.cagr) })) }, { label: "Worst fall", color: "var(--down)", points: levels.map((r) => ({ x: n(r.times), y: n(r.max_drawdown) })) }]} xLabel="Size" yLabel="" formatX={(v) => `${v}×`} formatY={(v) => pct(v, 0)} refX={[{ x: d.size }]} refY={[{ y: 0 }]} />
            : <Leads items={[[`${d.size.toFixed(2)}×`, "average size"], [whole(d.changes), "changes of size"]]} />}</div></div>
    );
  }}</Answer>;
}

type Flow = { end: number; in: number; out: number; return: number | null; strategy: number; empty: string | null; marks: { date: string; money: number }[] };
/** The account with money added or taken out on a schedule, and the spending it could carry. */
export function Cashflow({ result }: ViewProps) {
  return <Answer result={result}>{() => {
    const d = found<Flow>(result, "cashflow")!, w = table(result, "withdrawals");
    return (
      <div className="rs"><Leads items={[[cash(d.end), d.empty ? `ran out on ${d.empty}` : "at the end", d.empty ? "down" : undefined], [cash(d.in), "put in"], d.out > 0 ? [cash(d.out), "taken out"] : null, isNum(d.return) ? [share(d.return, 1), "a year on the money in it"] : null, [share(d.strategy, 1), "a year for the strategy"]]} />
        <div className="ch-split"><TimeSeries height={250} data={table(result, "cashflow")} format={usd} markers={d.marks.map((m) => ({ date: m.date, label: `${m.money > 0 ? "In" : "Out"} ${cash(Math.abs(m.money))}`, color: m.money > 0 ? "var(--up)" : "var(--down)" }))} series={[{ key: "balance", label: "Account", color: "var(--accent)", width: 2 }, { key: "put_in", label: "Money put in", color: "var(--text-3)", kind: "step" }]} />
          {w.length ? <table className="ch-rows"><thead><tr><th scope="col">Spending a year for</th><th scope="col">Safe</th><th scope="col">Lasting</th><th scope="col">Middle past</th></tr></thead><tbody>{w.map((r) => <tr key={String(r.years)}><th scope="row">{String(r.years)} years</th><td>{share(r.safe, 1)}</td><td>{share(r.lasting, 1)}</td><td>{share(r.middle, 1)}</td></tr>)}</tbody></table> : null}</div></div>
    );
  }}</Answer>;
}

type Tax = { was: Measured; now: Measured; tax: number; fees: number; short: number; long: number; short_share: number | null };
/** What fees and tax leave. */
export function AfterTax({ result }: ViewProps) {
  return <Answer result={result}>{() => {
    const d = found<Tax>(result, "tax")!, years = table(result, "tax_years").filter((r) => n(r.tax) > 0 || n(r.fees) > 0 || n(r.carried) > 0);
    return (
      <div className="rs"><Leads items={[[share(d.now.cagr, 1), "a year kept"], [share(d.was.cagr, 1), "a year before"], [cash(d.tax), "tax"], d.fees > 0 ? [cash(d.fees), "fees"] : null, isNum(d.short_share) ? [pct(d.short_share, 0), "of trades taxed as short"] : null]} />
        <div className="ch-split"><TimeSeries height={250} data={table(result, "after_tax")} format={usd} series={[{ key: "after", label: "After fees and tax", color: "var(--accent)", width: 2 }, { key: "tested", label: "As tested", color: "var(--text-3)" }]} />
          <div className="rs-scroll" style={{ maxHeight: 280, overflowY: "auto" }}><table className="ch-rows"><thead><tr><th scope="col">Year</th><th scope="col">Short gains</th><th scope="col">Long gains</th><th scope="col">Tax</th>{d.fees > 0 ? <th scope="col">Fees</th> : null}<th scope="col">Losses carried</th></tr></thead><tbody>{years.map((r) => <tr key={String(r.year)}><th scope="row">{String(r.year)}</th><td>{cash(r.short_gains)}</td><td>{cash(r.long_gains)}</td><td>{cash(r.tax)}</td>{d.fees > 0 ? <td>{cash(r.fees)}</td> : null}<td>{cash(r.carried)}</td></tr>)}</tbody></table></div></div></div>
    );
  }}</Answer>;
}

type Reb = { week: boolean; tested: number; low: number; high: number; beats: number | null; all: Measured };
/** A strategy that buys once a week or month, moved to every other day, and spread over all of them. */
export function RebalanceDay({ result }: ViewProps) {
  return <Answer result={result}>{() => {
    const d = found<Reb>(result, "rebalance")!, rows = table(result, "rebalance_days");
    return (
      <div className="ch-split"><TimeSeries height={260} data={table(result, "rebalance_lines")} format={cash} band={{ lo: "low", hi: "high", label: "Every day" }} series={[{ key: "all", label: "Spread over all", color: "var(--accent)", width: 2 }, { key: "tested", label: "As tested", color: "var(--text-3)" }]} />
        <Bars height={260} yLabel="Return a year" format={(v) => pct(v, 0)} refLines={[{ y: d.all.cagr, label: "Spread over all" }]} signed={false} bars={rows.map((r) => ({ label: String(r.day), value: n(r.cagr), color: r.used ? "var(--accent)" : "var(--line-3)", detail: [["Sharpe", f2(r.sharpe)], ["Worst fall", share(r.max_drawdown, 0)]] }))} /></div>
    );
  }}</Answer>;
}
