"use client";

import { useMemo } from "react";
import { Bars } from "@/charts/Bars";
import { Distribution } from "@/charts/Distribution";
import { Heatmap } from "@/charts/Heatmap";
import { XYPlot } from "@/charts/XYPlot";
import { isNum, pct } from "@/modules/research/format";
import type { ViewProps } from "@/modules/research/outputs/types";
import { Segmented } from "@/workspace/ui";
import { useKept } from "../validate/ask";
import { Mark } from "../validate/Mark";
import { Answer, Leads, Way, cash, f2, fig, found, n, share, signed, table, tone, whole } from "./answer";

const luck = (p: unknown) => (isNum(p) ? (p < 0.01 ? "under 1%" : pct(p, 0)) : "–");
const LINES = ["var(--accent)", "var(--s2)", "var(--s3)", "var(--s4)", "var(--s5)", "var(--s6)"];

/** What each kind of decision added, against a neutral choice for it. */
export function Decisions({ result }: ViewProps) {
  return <Answer result={result}>{() => {
    const rows = table(result, "decision_skill"), most = Math.max(...rows.map((r) => Math.abs(n(r.added))), 1);
    return (
      <div className="rs-scroll"><table className="ch-rows"><thead><tr><th scope="col">Decision</th><th scope="col" colSpan={2}>Added</th><th scope="col">Right</th><th scope="col">Gain over loss</th><th scope="col">By luck</th></tr></thead>
        <tbody>{rows.map((r) => <tr key={String(r.decision)}><th scope="row" className="as-name">{String(r.decision)}<span>against {String(r.against)}</span></th><td><Way v={n(r.added)} most={most} /></td><td data-tone={tone(r.added)}>{cash(r.added)}</td><td>{share(r.right, 0)}</td><td>{f2(r.payoff)}</td>
          <td>{r.own ? <><Mark status={n(r.p) < 0.05 ? (n(r.added) > 0 ? "pass" : "fail") : "warn"} /> {luck(r.p)}</> : luck(r.p)}</td></tr>)}</tbody></table></div>
    );
  }}</Answer>;
}

/** What the price did once each trade was over, by why it ended. */
export function AfterExit({ result }: ViewProps) {
  return <Answer result={result}>{() => {
    const rows = table(result, "after_exit"), lines = table(result, "after_lines"), at = [5, 10, 20, 60, 120].filter((k) => rows.some((r) => `after_${k}` in r)), fine = Math.max(...lines.map((r) => Math.abs(n(r.move)))) < 0.01 ? 2 : 1;
    return (
      <div className="ch-split"><XYPlot height={260} points={[]} lines={rows.map((r, i) => ({ label: String(r.exit), color: LINES[i % LINES.length], width: i ? 1.5 : 2.4, points: lines.filter((q) => q.exit === r.exit).map((q) => ({ x: n(q.day), y: n(q.move) })) }))} refY={[{ y: 0 }]} xLabel="Days after the exit" yLabel="In the trade's direction" formatX={(v) => String(Math.round(v))} formatY={(v) => pct(v, fine)} />
        <div className="rs-scroll"><table className="ch-rows"><thead><tr><th scope="col">Exit</th><th scope="col">Trades</th>{at.map((k) => <th key={k} scope="col">{k} days</th>)}<th scope="col">By luck</th></tr></thead><tbody>{rows.map((r) => <tr key={String(r.exit)}><th scope="row">{String(r.exit)}</th><td>{whole(r.trades)}</td>{at.map((k) => <td key={k} data-tone={tone(r[`after_${k}`])}>{signed(r[`after_${k}`], fine)}</td>)}<td>{luck(r.p)}</td></tr>)}</tbody></table></div></div>
    );
  }}</Answer>;
}

type Life = { peak: number; top: number; end: number; was: number; at_peak: number; trades: number };
/** The average trade's lead over the other names, from its first day to its last. */
export function TradeLife({ result }: ViewProps) {
  return <Answer result={result}>{() => {
    const d = found<Life>(result, "life")!, rows = table(result, "trade_life"), years = table(result, "life_years");
    return (
      <div className="ch-split"><XYPlot height={260} points={[]} band={rows.map((r) => ({ x: n(r.part), lo: n(r.low), hi: n(r.high) }))} lines={[{ label: "Ahead of the other names", color: "var(--accent)", width: 2.4, points: rows.map((r) => ({ x: n(r.part), y: n(r.ahead) })) }]} refX={d.top > 0 ? [{ x: d.peak, label: "Peak" }] : []} refY={[{ y: 0 }]} xLabel="Of the trade's life" yLabel="" formatX={(v) => pct(v, 0)} formatY={(v) => pct(v, 1)} />
        <div className="rs">{years.length ? <><Leads items={[[cash(d.was), "as traded, those years"], [cash(d.at_peak), "ended at the best day known by then", d.at_peak > d.was ? "up" : "down"]]} />
          <div className="rs-scroll" style={{ maxHeight: 200, overflowY: "auto" }}><table className="ch-rows"><thead><tr><th scope="col">Year</th><th scope="col">Best day so far</th><th scope="col">Ended early</th><th scope="col">Profit</th><th scope="col">At the peak</th></tr></thead><tbody>{years.map((r) => <tr key={String(r.year)}><th scope="row">{String(r.year)}</th><td>{whole(r.best_day)}</td><td>{whole(r.ended_early)}</td><td>{cash(r.pnl)}</td><td data-tone={tone(n(r.at_peak) - n(r.pnl))}>{cash(r.at_peak)}</td></tr>)}</tbody></table></div></> : <p className="chart-empty">No year has 20 finished trades before it.</p>}</div></div>
    );
  }}</Answer>;
}

/** Trades from the smallest bet to the largest. */
export function BetSizes({ result }: ViewProps) {
  return <Answer result={result}>{() => {
    const rows = table(result, "bet_sizes"), d = found<{ even: number; real: number; added: number; p: number }>(result, "bets")!;
    return (
      <div className="ch-split"><Bars height={220} valueLabels yLabel="Average trade" format={(v) => pct(v, 1)} bars={rows.map((r) => ({ label: `${share(r.from, 1)} to ${share(r.to, 1)}`, value: n(r.average_trade), detail: [["Trades", whole(r.trades)], ["Won", share(r.win_rate, 0)], ["Profit", cash(r.pnl)]] }))} />
        <Leads items={[[cash(d.real), "as sized"], [cash(d.even), "every trade the same size"], [cash(d.added), "what sizing added", tone(d.added)], [luck(d.p), "by luck"]]} /></div>
    );
  }}</Answer>;
}

/** One average trade from the signal to the bank. */
export function Capture({ result }: ViewProps) {
  return <Answer result={result}>{() => {
    const rows = table(result, "capture");
    return (
      <div className="ch-split"><Bars height={220} valueLabels yLabel="Average trade" format={(v) => pct(v, 2)} bars={rows.map((r, i) => ({ label: ["Every signal", "Found room", "Own exits", "After costs"][i], value: n(r.average), detail: [["Trades", whole(r.count)], ["Won", share(r.won, 0)]] }))} />
        <table className="ch-rows"><thead><tr><th scope="col">Step</th><th scope="col">Trades</th><th scope="col">Won</th><th scope="col">Average</th><th scope="col">Change</th></tr></thead><tbody>{rows.map((r) => <tr key={String(r.step)}><th scope="row">{String(r.step)}</th><td>{whole(r.count)}</td><td>{share(r.won, 0)}</td><td>{signed(r.average, 2)}</td><td data-tone={tone(r.change)}>{signed(r.change, 2)}</td></tr>)}</tbody></table></div>
    );
  }}</Answer>;
}

/** The same trades with their sides dealt at random. */
export function RandomSides({ result }: ViewProps) {
  return <Answer result={result}>{() => {
    const d = found<{ real: number; middle: number; adds: number; p: number }>(result, "sides")!;
    return <div className="ch-split"><Distribution values={table(result, "random_sides").map((r) => n(r.pnl))} observed={d.real} observedLabel="Yours" xLabel="Profit" format={cash} height={220} /><Leads items={[[cash(d.adds), "choosing the side adds", tone(d.adds)], [cash(d.middle), "with sides at random"], [luck(d.p), "by luck"]]} /></div>;
  }}</Answer>;
}

const READ = { average_trade: ["Average trade", (v: unknown) => signed(v, 1)], win_rate: ["Won", (v: unknown) => share(v, 0)], trades: ["Trades", whole], pnl: ["Profit", cash] } as const;
/** Trades sorted by two values on their signal day. */
export function TwoValues({ result }: ViewProps) {
  const [o, set] = useKept<{ read: keyof typeof READ }>("two-values", { read: "average_trade" }), rows = table(result, "two_values");
  const map = useMemo(() => { const axis = (k: string) => [...new Map(rows.map((r) => [n(r[`${k}_from`]), n(r[`${k}_to`])])).entries()].sort((a, b) => a[0] - b[0]), x = axis("across"), y = axis("down"), at = new Map(rows.map((r) => [`${String(r.down_from)}|${String(r.across_from)}`, r])); return { x, y, v: y.map(([a]) => x.map(([b]) => { const q = at.get(`${String(a)}|${String(b)}`)?.[o.read]; return isNum(q) ? q : null; })) }; }, [rows, o.read]);
  return <Answer result={result}>{() => { const d = found<{ across: string; down: string }>(result, "two")!; return <div className="rs"><div><Segmented label="Read" value={o.read} onChange={(read) => set({ read: read as keyof typeof READ })} options={Object.entries(READ).map(([value, [label]]) => ({ value, label }))} /></div>
    <Heatmap rowTitle={d.down} colTitle={d.across} rows={map.y.map(([a, b]) => `${fig(a)} to ${fig(b)}`)} cols={map.x.map(([a, b]) => `${fig(a)} to ${fig(b)}`)} values={map.v} centered={o.read === "average_trade" || o.read === "pnl"} format={(v) => READ[o.read][1](v)} /></div>; }}</Answer>;
}

type Claim = { formula: string; events: number; ahead: number; low: number; high: number; hit: number; p: number; peak: number; days: number };
/** What followed every day a condition held. */
export function ClaimPath({ result }: ViewProps) {
  return <Answer result={result}>{() => {
    const d = found<Claim>(result, "claim")!, rows = table(result, "claim_path");
    return (
      <div className="rs"><Leads items={[[signed(d.ahead, 2), `ahead after ${d.days} days`, tone(d.ahead)], [`${signed(d.low, 2)} to ${signed(d.high, 2)}`, "19 times in 20"], [pct(d.hit, 0), "of events ahead"], [whole(d.events), "events"], [luck(d.p), "by luck"]]} />
        <XYPlot height={250} points={[]} band={rows.map((r) => ({ x: n(r.day), lo: n(r.low), hi: n(r.high) }))} lines={[{ label: d.formula, color: "var(--accent)", width: 2.4, points: rows.map((r) => ({ x: n(r.day), y: n(r.ahead) })) }]} refX={[{ x: 0, label: "Entry" }]} refY={[{ y: 0 }]} xLabel="Days from entry" yLabel="Ahead of the same names" formatX={(v) => String(Math.round(v))} formatY={(v) => pct(v, 1)} /></div>
    );
  }}</Answer>;
}
