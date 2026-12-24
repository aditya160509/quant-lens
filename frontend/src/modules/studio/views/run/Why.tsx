"use client";

import { useMemo } from "react";
import { Bars } from "@/charts/Bars";
import { Distribution } from "@/charts/Distribution";
import { Diverging } from "@/charts/Diverging";
import { Heatmap } from "@/charts/Heatmap";
import { TimeSeries } from "@/charts/TimeSeries";
import { XYPlot } from "@/charts/XYPlot";
import { ChevronLeft, ChevronRight } from "@/kit/icons";
import { isNum, pct } from "@/modules/research/format";
import type { ViewProps } from "@/modules/research/outputs/types";
import { Segmented } from "@/workspace/ui";
import { metaOf } from "../../types";
import { useKept } from "../validate/ask";
import { useAskSettings } from "../validate/card";
import { Mark } from "../validate/Mark";
import { Answer, Beside, Leads, Way, cash, f2, fig, found, n, share, signed, table, tone, whole, type Measured } from "./answer";

const usd = (v: number) => `${v < 0 ? "-" : ""}$${Math.abs(Math.round(v)).toLocaleString("en-US")}`;
const ACCOUNT = { tested: { key: "tested", label: "As tested", color: "var(--text-3)" }, now: (key: string, label: string) => ({ key, label, color: "var(--accent)", width: 2 }) };

/** The strategy with one thing taken out each time: what every part is worth. */
export function RuleValue({ result }: ViewProps) {
  return <Answer result={result}>{() => {
    const rows = table(result, "rule_value"), d = found<{ full: Measured; reads: keyof Measured }>(result, "rules")!, write = d.reads === "sharpe" ? f2 : (v: unknown) => share(v, 1), most = Math.max(...rows.map((r) => Math.abs(n(r.adds))), 1e-9);
    return (
      <div className="rs-scroll"><table className="ch-rows"><thead><tr><th scope="col">Taken out</th><th scope="col" colSpan={2}>Adds</th><th scope="col">Chance it helps</th><th scope="col">Sharpe</th><th scope="col">Return a year</th><th scope="col">Worst fall</th><th scope="col">Trades</th></tr></thead>
        <tbody><tr data-on><th scope="row">Nothing</th><td colSpan={3} /><td>{f2(d.full.sharpe)}</td><td>{share(d.full.cagr, 1)}</td><td>{share(d.full.max_drawdown, 0)}</td><td>{whole(d.full.trades)}</td></tr>
          {rows.map((r) => <tr key={`${String(r.part)}${String(r.rule)}`} data-idle={r.same === true || undefined}><th scope="row" className="as-name"><code className="as-rule">{String(r.rule)}</code><span>{String(r.part)}</span></th>
            <td><Way v={n(r.adds)} most={most} /></td><td data-tone={r.same ? undefined : tone(r.adds)}>{r.same ? "Nothing" : `${n(r.adds) > 0 ? "+" : ""}${write(r.adds)}`}</td><td>{r.same ? "–" : pct(r.chance, 0)}</td><td>{f2(r.without_sharpe)}</td><td>{share(r.without_cagr, 1)}</td><td>{share(r.without_max_drawdown, 0)}</td><td>{whole(r.without_trades)}</td></tr>)}</tbody></table></div>
    );
  }}</Answer>;
}

/** Forty things a chart shows on the signal day, by how well each tells winners from losers. Picking one opens it in the card beside. */
export function Separators({ result }: ViewProps) {
  const [entry, setEntry] = useAskSettings("entry_value");
  return <Answer result={result}>{() => {
    const rows = table(result, "separators"), all = rows.flatMap((r) => [n(r.low_third), n(r.high_third)]).filter(isNum), lo = Math.min(...all, 0), hi = Math.max(...all, 0), at = (v: number) => `${((v - lo) / (hi - lo || 1)) * 100}%`;
    return (
      <div className="rs-scroll"><table className="ch-rows"><thead><tr><th scope="col">On the signal day</th><th scope="col">Lowest third</th><th scope="col" aria-label="Lowest and highest third" /><th scope="col">Highest third</th><th scope="col">Best of all by luck</th></tr></thead>
        <tbody>{rows.map((r) => { const a = n(r.low_third), b = n(r.high_third), p = n(r.p_any); return (
          <tr key={String(r.formula)} data-on={entry.formula === r.formula || undefined}><th scope="row"><button type="button" className="as-link" title={String(r.formula)} onClick={() => setEntry({ formula: r.formula })}>{String(r.what)}</button></th><td>{signed(a, 1)}</td>
            <td><span className="as-gap" aria-hidden="true"><u style={{ left: at(0) }} /><i style={{ left: at(Math.min(a, b)), width: `calc(${at(Math.max(a, b))} - ${at(Math.min(a, b))})` }} /><b style={{ left: at(a) }} /><b style={{ left: at(b) }} /></span></td>
            <td>{signed(b, 1)}</td><td><Mark status={p < 0.05 ? "pass" : p < 0.2 ? "warn" : "fail"} /> {p < 0.01 ? "under 1%" : pct(p, 0)}</td></tr>); })}</tbody></table></div>
    );
  }}</Answer>;
}

type Entry = { formula: string; rho: number; p: number; kept?: Measured & { from: number; to: number; was: Measured } };
/** Trades grouped by any value read on their signal day. */
export function EntryValue({ result }: ViewProps) {
  return <Answer result={result}>{() => {
    const groups = table(result, "entry_groups"), points = table(result, "entry_points"), d = found<Entry>(result, "entry")!, line = table(result, "entry_range");
    return (
      <div className="rs"><div className="as-pair">
        <Bars height={230} valueLabels yLabel="Average trade" format={(v) => pct(v, 1)} bars={groups.map((g) => ({ label: groups.length > 6 ? fig(g.from) : `${fig(g.from)} to ${fig(g.to)}`, value: n(g.average_trade), detail: [["Trades", whole(g.trades)], ["Won", pct(g.win_rate, 0)], ["Profit", cash(g.pnl)]] }))} />
        <XYPlot height={230} robust xLabel={d.formula} yLabel="Trade" formatX={fig} formatY={(v) => pct(v, 0)} refY={[{ y: 0 }]} groupColors={{ Won: "var(--up)", Lost: "var(--down)" }} points={points.map((p) => ({ x: n(p.value), y: n(p.return), group: n(p.return) > 0 ? "Won" : "Lost", label: `${String(p.symbol)} ${String(p.date)}` }))} /></div>
        {d.kept ? <div className="ch-split"><TimeSeries height={220} data={line} format={usd} series={[ACCOUNT.now("kept", "Only this range"), ACCOUNT.tested]} /><Beside was={d.kept.was} now={d.kept} nowLabel={`${fig(d.kept.from)} to ${fig(d.kept.to)}`} /></div> : null}</div>
    );
  }}</Answer>;
}

/** The signals taken beside those the account had no room for. */
export function LeftBehind({ result }: ViewProps) {
  return <Answer result={result}>{() => {
    const groups = table(result, "skipped_groups"), draws = table(result, "random_picks").map((r) => n(r.sharpe)), real = metaOf(result).metrics.sharpe;
    return (
      <div className="ch-split">{draws.length ? <Distribution values={draws} observed={isNum(real) ? real : null} xLabel="Sharpe with signals picked at random" observedLabel="Yours" height={210} /> : null}
        <div className="rs-scroll"><table className="ch-rows"><thead><tr><th scope="col">Signals</th>{groups.map((g) => <th key={String(g.signals)} scope="col">{String(g.signals)}</th>)}</tr></thead>
          <tbody>{([["Trades", "trades", whole], ["Won", "win_rate", (v: unknown) => share(v, 0)], ["Average trade", "average_trade", (v: unknown) => signed(v, 1)], ["Middle trade", "median", (v: unknown) => signed(v, 1)], ["Profit factor", "profit_factor", f2]] as [string, string, (v: unknown) => string][]).map(([l, k, w]) => <tr key={k}><th scope="row">{l}</th>{groups.map((g) => <td key={String(g.signals)}>{w(g[k])}</td>)}</tr>)}</tbody></table></div></div>
    );
  }}</Answer>;
}

type Span = { from: string; to: string; days: number; return: number; benchmark: number | null; profit: number; rest: number; invested: number; losers: number; names: number };
/** Who made and who lost the money over a stretch of the run. */
export function MadeBy({ result }: ViewProps) {
  const bench = metaOf(result).benchmark;
  return <Answer result={result}>{() => {
    const rows = table(result, "made_by"), d = found<Span>(result, "between")!, ends = rows.length > 14 ? [...rows.slice(0, 7), ...rows.slice(-7)] : rows;
    return (
      <div className="rs"><Leads items={[[signed(d.return, 1), `${d.from} to ${d.to}`, tone(d.return)], isNum(d.benchmark) ? [signed(d.benchmark, 1), bench ?? "Benchmark", tone(d.benchmark)] : null, [pct(d.invested, 0), "invested"], [`${d.losers} of ${d.names}`, "names lost money"]]} />
        <div className="ch-split"><Diverging rows={ends.map((r) => ({ label: String(r.symbol), value: n(r.profit), note: `${signed(r.share, 1)} of the account, its price ${signed(r.price_move, 0)}` }))} format={cash} labelWidth={72} rowHeight={26} />
          <TimeSeries height={Math.max(200, Math.min(380, ends.length * 26))} data={table(result, "made_line")} format={(v) => `${v.toFixed(2)}×`} refLines={[{ y: 1, dash: false, color: "var(--line-3)" }]} series={[{ key: "strategy", label: "Strategy", color: "var(--accent)", width: 2 }, ...(isNum(d.benchmark) ? [{ key: "benchmark", label: bench ?? "Benchmark", color: "var(--text-3)" }] : [])]} /></div></div>
    );
  }}</Answer>;
}

type OneDay = { date: string; before: string; after: string; equity: number; cash: number; invested: number; return: number; benchmark: number | null; below_high: number; worst: boolean };
/** The book after one close, what was traded that day and what the rules read that evening. */
export function BookDay({ result }: ViewProps) {
  const [, set] = useAskSettings("day");
  return <Answer result={result}>{() => {
    const d = found<OneDay>(result, "day")!, book = table(result, "book_day"), fills = table(result, "fills_day"), reads = table(result, "reads_day"), look = Object.keys(reads[0] ?? {}).filter((k) => !["symbol", "signal", "outcome"].includes(k)), go = (date: string) => set({ date });
    return (
      <div className="rs"><div className="as-day"><button type="button" className="icon-btn" aria-label="The day before" title="The day before" onClick={() => go(d.before)}><ChevronLeft size={15} /></button><input type="date" className="input sm" aria-label="Day" value={d.date} onChange={(e) => { if (e.target.value) go(e.target.value); }} /><button type="button" className="icon-btn" aria-label="The day after" title="The day after" onClick={() => go(d.after)}><ChevronRight size={15} /></button></div>
        <Leads items={[[signed(d.return, 1), d.worst ? "the worst day" : "that day", tone(d.return)], isNum(d.benchmark) ? [signed(d.benchmark, 1), metaOf(result).benchmark ?? "Benchmark", tone(d.benchmark)] : null, [cash(d.equity), "account"], [pct(d.invested, 0), "invested"], [cash(d.cash), "cash"], [share(d.below_high, 1), "from the high"]]} />
        {book.length ? <div className="rs-scroll"><table className="ch-rows"><thead><tr><th scope="col">Held</th><th scope="col">Since</th><th scope="col">Shares</th><th scope="col">Entry</th><th scope="col">Price</th><th scope="col">Of the account</th><th scope="col">Since entry</th><th scope="col">That day</th></tr></thead>
          <tbody>{book.map((r) => <tr key={`${String(r.symbol)}${String(r.entry_date)}`}><th scope="row">{String(r.symbol)}{r.side === "short" ? ", short" : ""}</th><td>{String(r.entry_date)}</td><td>{fig(r.shares)}</td><td>{f2(r.entry)}</td><td>{f2(r.price)}</td><td>{share(r.weight, 1)}</td><td data-tone={tone(r.gain)}>{signed(r.gain, 1)}</td><td data-tone={tone(r.today)}>{cash(r.today)}</td></tr>)}</tbody></table></div> : <p className="chart-empty">Nothing was held.</p>}
        <div className={fills.length && reads.length ? "as-pair" : undefined}>{fills.length ? <table className="ch-rows"><thead><tr><th scope="col">Traded</th><th scope="col">Shares</th><th scope="col">Price</th><th scope="col">Why</th></tr></thead><tbody>{fills.map((r, i) => <tr key={`${String(r.symbol)}${String(i)}`}><th scope="row">{String(r.what)} {String(r.symbol)}</th><td>{fig(r.shares)}</td><td>{f2(r.price)}</td><td>{String(r.why)}</td></tr>)}</tbody></table> : null}
          {reads.length ? <div className="rs-scroll"><table className="ch-rows"><thead><tr><th scope="col">Read that evening</th><th scope="col">Signal</th>{look.map((k) => <th key={k} scope="col"><code>{k}</code></th>)}</tr></thead><tbody>{reads.slice(0, 40).map((r) => <tr key={String(r.symbol)}><th scope="row">{String(r.symbol)}</th><td>{r.signal === "none" ? "–" : `${String(r.signal)}, ${String(r.outcome)}`}</td>{look.map((k) => <td key={k}>{fig(r[k])}</td>)}</tr>)}</tbody></table></div> : null}</div></div>
    );
  }}</Answer>;
}

/** The average trade by days held, with winners and losers apart. */
export function InsideTrade({ result }: ViewProps) {
  return <Answer result={result}>{() => {
    const rows = table(result, "trade_path"), line = (k: string, label: string, color: string, width = 1.6) => ({ label, color, width, points: rows.filter((r) => isNum(r[k])).map((r) => ({ x: n(r.day), y: n(r[k]) })) });
    return <XYPlot height={280} points={[]} band={rows.filter((r) => isNum(r.low)).map((r) => ({ x: n(r.day), lo: n(r.low), hi: n(r.high) }))} lines={[line("winners", "Winners", "var(--up)"), line("all", "Every trade", "var(--accent)", 2.4), line("losers", "Losers", "var(--down)")]} refY={[{ y: 0 }]} xLabel="Days held" yLabel="Since entry" formatX={(v) => String(Math.round(v))} formatY={(v) => pct(v, 0)} />;
  }}</Answer>;
}
/** How far prices went for the trade against how far against it, beside entries on random days. */
export function EdgeRatio({ result }: ViewProps) {
  return <Answer result={result}>{() => {
    const rows = table(result, "edge_ratio"), line = (k: string, label: string, color: string, width: number, dash = false) => ({ label, color, width, dash, points: rows.map((r) => ({ x: n(r.day), y: n(r[k]) })) });
    if (!rows.length) return <p className="chart-empty">Fewer than 10 trades have that many days after them.</p>;
    return <XYPlot height={280} points={[]} band={rows.map((r) => ({ x: n(r.day), lo: n(r.low), hi: n(r.high) }))} lines={[line("ratio", "This run", "var(--accent)", 2.4), line("middle", "Random days in the same names", "var(--text-3)", 1.4, true)]} refY={[{ y: 1 }]} xLabel="Days after entry" yLabel="Best move over worst move" formatX={(v) => String(Math.round(v))} formatY={(v) => v.toFixed(1)} />;
  }}</Answer>;
}

const MAP = { pnl: ["Profit", cash], profit_factor: ["Profit factor", f2], win_rate: ["Won", (v: unknown) => share(v, 0)], worst_trade: ["Worst trade", cash] } as const;
/** The run's trades under every pair of stop and target. */
export function ExitMap({ result }: ViewProps) {
  const [o, set] = useKept<{ read: keyof typeof MAP }>("exit-map", { read: "pnl" }), rows = table(result, "exit_map");
  const map = useMemo(() => { const axis = (k: string) => [...new Set(rows.map((r) => n(r[k])))].sort((a, b) => a - b), s = axis("stop"), t = axis("target"), at = new Map(rows.map((r) => [`${String(r.stop)}|${String(r.target)}`, r])); return { s, t, v: s.map((a) => t.map((b) => { const x = at.get(`${String(a)}|${String(b)}`)?.[o.read]; return isNum(x) ? x : null; })) }; }, [rows, o.read]);
  return <Answer result={result}>{() => <div className="rs"><div><Segmented label="Read" value={o.read} onChange={(read) => set({ read: read as keyof typeof MAP })} options={Object.entries(MAP).map(([value, [label]]) => ({ value, label }))} /></div>
    <Heatmap rowTitle="Stop" colTitle="Target" rows={map.s.map((x) => (x ? pct(x, 1) : "None"))} cols={map.t.map((x) => (x ? pct(x, 0) : "None"))} values={map.v} centered={false} format={(v) => MAP[o.read][1](v)} outline={(r, c) => r === 0 && c === 0} /></div>}</Answer>;
}

type Timing = { entry: number; exit: number; kept: number; outliers: number; outlier_pnl: number; pnl: number; up: number };
/** How much of each trade's own range its entry and exit caught. */
export function TradeTiming({ result }: ViewProps) {
  return <Answer result={result}>{() => {
    const d = found<Timing>(result, "timing")!, rows = table(result, "timing"), far = rows.filter((r) => r.outlier === true);
    return (
      <div className="ch-split"><XYPlot height={260} xLabel="Entry caught" yLabel="Exit caught" formatX={(v) => pct(v, 0)} formatY={(v) => pct(v, 0)} refX={[{ x: d.entry, label: "Average" }]} refY={[{ y: d.exit }]} groupColors={{ Won: "var(--up)", Lost: "var(--down)" }} points={rows.map((r) => ({ x: n(r.entry_part), y: n(r.exit_part), group: n(r.pnl) > 0 ? "Won" : "Lost", label: `${String(r.symbol)} ${String(r.entry_date)}`, detail: [["Trade", signed(r.return, 1)]] }))} />
        <div className="rs"><Leads items={[[pct(d.entry, 0), "of the range left to run at entry"], [pct(d.exit, 0), "of it kept at exit"]]} />
          {far.length ? <table className="ch-rows"><thead><tr><th scope="col">Outliers</th><th scope="col">Trade</th><th scope="col">Of the profit</th></tr></thead><tbody>{far.slice(0, 6).map((r, i) => <tr key={`${String(r.symbol)}${String(r.entry_date)}${i}`}><th scope="row">{String(r.symbol)}, {String(r.entry_date).slice(0, 7)}</th><td data-tone={tone(r.return)}>{signed(r.return, 0)}</td><td>{d.pnl > 0 ? pct(n(r.pnl) / d.pnl, 0) : "–"}</td></tr>)}</tbody></table> : null}</div></div>
    );
  }}</Answer>;
}
