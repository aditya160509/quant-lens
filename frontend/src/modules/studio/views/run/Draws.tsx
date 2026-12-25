"use client";

import { Bars } from "@/charts/Bars";
import { TimeSeries } from "@/charts/TimeSeries";
import { DataTable } from "@/kit/DataTable";
import { ChevronLeft, ChevronRight } from "@/kit/icons";
import { isNum, pct } from "@/modules/research/format";
import type { Fields } from "@/modules/research/outputs/columns";
import { written } from "@/modules/research/outputs/tables";
import type { ViewProps } from "@/modules/research/outputs/types";
import { useAskSettings } from "../validate/card";
import { Accounts, Answer, Beside, Leads, cash, f2, found, n, share, table, tone, whole, type Measured } from "./answer";
import { STAT, formatStat } from "./stats";

const fieldsOf = (spec: ViewProps["spec"], result: ViewProps["result"], key: string): Fields | undefined => (spec as { fields?: Fields } | undefined)?.fields ?? (result as { fields?: Record<string, Fields> }).fields?.[key];
const TESTED = { key: "tested", label: "As tested", color: "var(--text-3)" };
const said = (k: unknown, v: unknown) => { const d = STAT[String(k)]; return isNum(v) ? (d ? formatStat(d, v) : String(v)) : "–"; };
const nameOf = (k: unknown) => STAT[String(k)]?.label ?? ({ ahead: "Ahead of the benchmark", volatility: "Volatility", average_trade: "Average trade" } as Record<string, string>)[String(k)] ?? String(k);

/** The run made many times more with its accidents drawn again. */
export function Copies({ result }: ViewProps) {
  return <Answer result={result} height={300}>{() => {
    const d = found<{ runs: number; losing: number }>(result, "copies")!;
    return (
      <div className="ch-split"><TimeSeries height={270} data={table(result, "copy_band")} format={cash} band={{ lo: "low", hi: "high", label: "9 copies in 10" }} series={[{ key: "tested", label: "As tested", color: "var(--accent)", width: 2 }, { key: "middle", label: "Middle copy", color: "var(--text-3)", dash: true }]} />
        <div className="rs"><table className="ch-rows"><thead><tr><th scope="col" /><th scope="col">As tested</th><th scope="col">Middle copy</th><th scope="col">9 in 10 between</th></tr></thead><tbody>{table(result, "copy_ranges").map((r) => <tr key={String(r.metric)}><th scope="row">{nameOf(r.metric)}</th><td>{said(r.metric, r.value)}</td><td>{said(r.metric, r.middle)}</td><td>{said(r.metric, r.low)} to {said(r.metric, r.high)}</td></tr>)}</tbody></table>
          <Leads items={[[whole(d.runs), "copies"], [pct(d.losing, 0), "lost money", d.losing > 0.1 ? "down" : undefined]]} /></div></div>
    );
  }}</Answer>;
}

type Fork = { symbol: string; entry_date: string; pnl: number; was: Measured; now: Measured; parts: string | null; changed: number; end_gap: number };
/** The run without one trade, and what followed from it. */
export function ForkRun({ result }: ViewProps) {
  const [, set] = useAskSettings("fork"), trades = (result.tables.trades ?? []) as ViewProps["rows"], top = [...trades].sort((a, b) => Math.abs(n(b.pnl)) - Math.abs(n(a.pnl))).slice(0, 40);
  return <Answer result={result}>{() => {
    const d = found<Fork>(result, "fork")!, rows = table(result, "fork_trades"), at = `${d.symbol}|${d.entry_date}`;
    return (
      <div className="rs"><div className="as-pick"><select className="input sm" aria-label="Trade left out" value={at} onChange={(e) => { const [symbol, date] = e.target.value.split("|"); set({ symbol, date }); }}>{top.some((t) => `${String(t.symbol)}|${String(t.entry_date)}` === at) ? null : <option value={at}>{d.symbol}, {d.entry_date}: {cash(d.pnl)}</option>}{top.map((t) => <option key={`${String(t.symbol)}|${String(t.entry_date)}|${String(t.exit_date)}`} value={`${String(t.symbol)}|${String(t.entry_date)}`}>{String(t.symbol)}, {String(t.entry_date)}: {cash(t.pnl)}</option>)}</select></div>
        <Leads items={[[cash(d.pnl), "the trade made", tone(d.pnl)], [cash(d.end_gap), "on the final account, without it", tone(d.end_gap)], [whole(d.changed), "later trades changed"]]} />
        <div className="ch-split"><TimeSeries height={240} data={table(result, "fork_line")} format={cash} markers={d.parts ? [{ date: d.parts, label: "Parts here" }] : undefined} series={[{ key: "without", label: `Without ${d.symbol}`, color: "var(--accent)", width: 2 }, TESTED]} /><Beside was={d.was} now={d.now} nowLabel="Without it" /></div>
        {rows.length ? <div className="rs-scroll" style={{ maxHeight: 240, overflowY: "auto" }}><table className="ch-rows"><thead><tr><th scope="col">Changed</th><th scope="col">Bought</th><th scope="col">As tested</th><th scope="col">Without it</th></tr></thead><tbody>{rows.slice(0, 100).map((r, i) => <tr key={`${String(r.symbol)}${String(r.entry_date)}${i}`}><th scope="row">{String(r.symbol)}</th><td>{String(r.entry_date)}</td><td data-tone={tone(r.pnl)}>{isNum(r.pnl) ? cash(r.pnl) : "not taken"}</td><td data-tone={tone(r.other_pnl)}>{isNum(r.other_pnl) ? cash(r.other_pnl) : "not taken"}</td></tr>)}</tbody></table></div> : null}</div>
    );
  }}</Answer>;
}

type Choice = { date: string; before: string; after: string; signals: number; bought: number; free: number | null; symbol: string | null; why: string | null; fails: string[]; rules: string[] };
/** Every candidate on one evening and what became of it. */
export function DayChoices({ result }: ViewProps) {
  const [now, set] = useAskSettings("choices");
  return <Answer result={result}>{() => {
    const d = found<Choice>(result, "choices")!, rows = table(result, "day_choices"), go = (date: string) => set({ date });
    return (
      <div className="rs"><div className="as-day"><button type="button" className="icon-btn" aria-label="The day before" title="The day before" onClick={() => go(d.before)}><ChevronLeft size={15} /></button><input type="date" className="input sm" aria-label="Day" value={d.date} onChange={(e) => { if (e.target.value) go(e.target.value); }} /><button type="button" className="icon-btn" aria-label="The day after" title="The day after" onClick={() => go(d.after)}><ChevronRight size={15} /></button>
        <input className="input sm" aria-label="Why not this name" placeholder="Why not" defaultValue={String(now.symbol ?? "")} onKeyDown={(e) => { if (e.key === "Enter") set({ symbol: e.currentTarget.value.trim().toUpperCase(), date: d.date }); }} onBlur={(e) => { const v = e.target.value.trim().toUpperCase(); if (v !== String(now.symbol ?? "")) set({ symbol: v, date: d.date }); }} /></div>
        {d.why ? <p className="as-sum"><b>{d.symbol}</b>: {d.why.toLowerCase()}{d.fails.length ? <>. Failed: {d.fails.map((q, i) => <span key={q}>{i ? ", " : ""}<code className="as-rule">{q}</code></span>)}</> : null}</p> : null}
        <Leads items={[[whole(d.signals), "signals"], [whole(d.bought), "taken"], isNum(d.free) ? [whole(d.free), "places free"] : null]} />
        {rows.length ? <div className="rs-scroll" style={{ maxHeight: 420, overflowY: "auto" }}><table className="ch-rows"><thead><tr><th scope="col">Name</th><th scope="col">Place</th><th scope="col">Ranking</th>{d.rules.map((q) => <th key={q} scope="col"><code>{q}</code></th>)}<th scope="col">What became of it</th></tr></thead>
          <tbody>{rows.map((r) => <tr key={String(r.symbol)} data-on={r.symbol === d.symbol || undefined}><th scope="row">{String(r.symbol)}</th><td>{whole(r.place)}</td><td>{f2(r.score)}</td>{d.rules.map((q) => <td key={q}>{r[q] ? "yes" : "no"}</td>)}<td>{String(r.outcome)}</td></tr>)}</tbody></table></div> : <p className="chart-empty">No name had a price that day.</p>}</div>
    );
  }}</Answer>;
}

type Doubt = { trades: number; of: number; pnl: number; total: number; was?: Measured; now?: Measured };
/** Trades that rest on prices that may never have traded. */
export function DoubtfulPrices({ result }: ViewProps) {
  return <Answer result={result}>{() => {
    const d = found<Doubt>(result, "doubtful")!, rows = table(result, "doubtful_trades"), days = table(result, "doubtful_days");
    return (
      <div className="rs"><Leads items={[[`${whole(d.trades)} of ${whole(d.of)}`, "trades on a doubtful price", d.trades ? "down" : undefined], d.trades ? [cash(d.pnl), "came from them", tone(d.pnl)] : null]} />
        <div className="ch-split">{d.now && d.was ? <TimeSeries height={230} data={table(result, "doubtful_line")} format={cash} series={[{ key: "without", label: "Without them", color: "var(--accent)", width: 2 }, TESTED]} /> : null}
          <div className="rs"><table className="ch-rows"><thead><tr><th scope="col">Looked for, in the names traded</th><th scope="col">Days</th><th scope="col">Names</th></tr></thead><tbody>{days.map((r) => <tr key={String(r.check)}><th scope="row">{String(r.check)}</th><td>{whole(r.days)}</td><td>{whole(r.names)}</td></tr>)}</tbody></table>{d.now && d.was ? <Beside was={d.was} now={d.now} nowLabel="Without them" /> : null}</div></div>
        {rows.length ? <div className="rs-scroll" style={{ maxHeight: 260, overflowY: "auto" }}><table className="ch-rows"><thead><tr><th scope="col">Trade</th><th scope="col">Bought</th><th scope="col">Sold</th><th scope="col">Profit</th><th scope="col">Doubt</th></tr></thead><tbody>{rows.slice(0, 200).map((r, i) => <tr key={`${String(r.symbol)}${String(r.entry_date)}${i}`}><th scope="row">{String(r.symbol)}</th><td>{String(r.entry_date)}</td><td>{String(r.exit_date)}</td><td data-tone={tone(r.pnl)}>{cash(r.pnl)}</td><td>{String(r.reason)}</td></tr>)}</tbody></table></div> : null}</div>
    );
  }}</Answer>;
}

/** Every main statistic on both sides of a date. */
export function BeforeAfter({ result }: ViewProps) {
  const [, set] = useAskSettings("before_after");
  return <Answer result={result}>{() => {
    const d = found<{ date: string }>(result, "split")!, rows = table(result, "before_after");
    return (
      <div className="rs"><div className="as-day"><input type="date" className="input sm" aria-label="Split on" value={d.date} onChange={(e) => { if (e.target.value) set({ date: e.target.value }); }} /></div>
        <div className="ch-split"><TimeSeries height={250} log data={table(result, "split_line")} format={cash} markers={[{ date: d.date, label: d.date }]} series={[{ key: "before", label: "Before", color: "var(--text-3)", width: 2 }, { key: "after", label: "After", color: "var(--accent)", width: 2 }]} />
          <table className="ch-rows"><thead><tr><th scope="col" /><th scope="col">Before</th><th scope="col">After</th><th scope="col">Gap by luck</th></tr></thead><tbody>{rows.map((r) => <tr key={String(r.metric)}><th scope="row">{nameOf(r.metric)}</th>{["before", "after"].map((k) => <td key={k}>{STAT[String(r.metric)] ? said(r.metric, r[k]) : share(r[k], 1)}</td>)}<td>{isNum(r.p) ? pct(r.p, 0) : "–"}</td></tr>)}</tbody></table></div></div>
    );
  }}</Answer>;
}

/** How near the run came to the reader's limits, and when it passed them. */
export function LimitUse({ result, spec }: ViewProps) {
  return <Answer result={result}>{() => {
    const rows = table(result, "limit_use"), over = table(result, "limit_breaches"), sectors = rows.some((r) => r.limit === "One sector");
    return (
      <div className="rs"><div className="ch-split"><TimeSeries height={230} data={table(result, "limit_line")} format={(v) => pct(v, 0)} series={[{ key: "gross", label: "Invested", color: "var(--accent)" }, { key: "name", label: "Largest name", color: "var(--s2)" }, ...(sectors ? [{ key: "sector", label: "Largest sector", color: "var(--s4)" }] : []), { key: "fall", label: "Fall from the high", color: "var(--down)" }]} />
        <table className="ch-rows"><thead><tr><th scope="col">Limit</th><th scope="col">Set at</th><th scope="col">Usual</th><th scope="col">Highest</th><th scope="col">Days over</th></tr></thead><tbody>{rows.map((r) => <tr key={String(r.limit)}><th scope="row">{String(r.limit)}</th><td>{share(r.bound, 0)}</td><td>{share(r.usual, 1)}</td><td data-tone={n(r.days_over) ? "down" : undefined}>{share(r.highest, 1)}</td><td>{whole(r.days_over)}</td></tr>)}</tbody></table></div>
        {over.length ? <DataTable rows={over} opts={{ max: 200, maxHeight: 280, viewKey: "studio-breaches", ...written(fieldsOf(spec, result, "limit_breaches") ?? BREACH) }} /> : null}</div>
    );
  }}</Answer>;
}
const BREACH: Fields = { limit: { label: "Limit", unit: "text", part: "group" }, from: { label: "From", unit: "date", part: "x" }, to: { label: "To", unit: "date", part: "x" }, days: { label: "Days", unit: "days", part: "value" }, highest: { label: "Highest", unit: "pct", part: "value" }, cause: { label: "Cause", unit: "text", part: "group" } };

/** The account each year could have carried. */
export function RoomYears({ result }: ViewProps) {
  return <Answer result={result}>{() => <Bars height={230} valueLabels signed={false} yLabel="Account" format={cash} bars={table(result, "room_years").map((r) => ({ label: String(r.year), value: n(r.room), detail: [["Middle order", cash(r.middle)], ["Orders", whole(r.orders)]] }))} />}</Answer>;
}

type Shorts = { was: Measured; now: Measured; refused: number; shorts: number; fees: number };
/** Shorts charged by how hard the name would have been to borrow. */
export function ShortCosts({ result }: ViewProps) {
  return <Answer result={result}>{() => {
    const d = found<Shorts>(result, "shorts")!;
    return (
      <div className="ch-split"><TimeSeries height={240} data={table(result, "short_line")} format={cash} series={[{ key: "charged", label: "Charged by name", color: "var(--accent)", width: 2 }, TESTED]} />
        <div className="rs"><table className="ch-rows"><thead><tr><th scope="col">Names</th><th scope="col">Shorts</th><th scope="col">Rate a year</th><th scope="col">Profit</th><th scope="col">After the rate</th></tr></thead><tbody>{table(result, "short_names").map((r) => <tr key={String(r.names)}><th scope="row">{String(r.names)}</th><td>{whole(r.trades)}</td><td>{share(r.rate, 1)}</td><td>{cash(r.pnl)}</td><td>{r.refused ? "refused" : cash(r.after)}</td></tr>)}</tbody></table><Beside was={d.was} now={d.now} nowLabel="Charged by name" /></div></div>
    );
  }}</Answer>;
}

/** The settings around this one, traded together. */
export function BlendSettings({ result }: ViewProps) {
  return <Answer result={result}>{() => {
    const d = found<{ was: Measured; now: Measured; settings: number; crossed: number; saved: number }>(result, "blend")!, rows = table(result, "blend_settings");
    return (
      <div className="ch-split"><TimeSeries height={260} data={table(result, "blend_line")} format={cash} band={{ lo: "low", hi: "high", label: "Every setting" }} series={[{ key: "blend", label: `${d.settings} together`, color: "var(--accent)", width: 2 }, { key: "tested", label: "This setting", color: "var(--text-3)" }]} />
        <div className="rs"><Beside was={d.was} now={d.now} wasLabel="This setting" nowLabel="All together" />{d.saved > 0 ? <Leads items={[[share(d.crossed, 0), "of orders cancel out"], [cash(d.saved), "saved by it"]]} /> : null}<div className="rs-scroll" style={{ maxHeight: 190, overflowY: "auto" }}><Accounts rows={rows} name="setting" head="Setting" /></div></div></div>
    );
  }}</Answer>;
}

