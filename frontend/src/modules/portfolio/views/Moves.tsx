"use client";

import { useEffect, useState } from "react";
import { TimeSeries } from "@/charts/TimeSeries";
import { XYPlot } from "@/charts/XYPlot";
import { Plus, X } from "@/kit/icons";
import { isNum } from "@/modules/research/format";
import type { ViewProps } from "@/modules/research/outputs/types";
import { useOptions } from "../card";
import { Card, day, f2, found, Grid, Leads, odds, pct, pts, Say, signed } from "./parts";

const times = (v: number) => `${v.toFixed(2)}×`;
type Rule = { if: string; of: string; is: "above" | "below"; value: number | string; days: number; move: number; into: string; text: string };
const WHEN: [string, string][] = [["average", "Against its average"], ["return", "Return"], ["fall", "Below its high"], ["volatility", "Volatility"], ["month", "Month"], ["formula", "Formula"]];
const NEW: Record<string, Partial<Rule>> = { average: { is: "below", value: 0, days: 200 }, return: { is: "below", value: 0, days: 126 }, fall: { is: "above", value: 10, days: 0 }, volatility: { is: "above", value: 20, days: 21 }, month: { value: "5, 6, 7, 8, 9, 10" }, formula: { text: "close < sma(close, 200)" } };

/** A box that hands its value on when it is left or Enter is pressed. */
export function Box({ label, value, onChange, unit, width = 58, text }: { label: string; value: string | number; onChange: (v: string) => void; unit?: string; width?: number; text?: boolean }) {
  const [typed, set] = useState(String(value));
  useEffect(() => set(String(value)), [value]);
  const send = () => { if (typed.trim() !== String(value)) onChange(typed.trim()); };
  return <span className="pf-box"><input className={text ? "input sm" : "input sm num"} style={{ width }} aria-label={label} inputMode={text ? undefined : "decimal"} value={typed} onChange={(e) => set(e.target.value)} onBlur={send} onKeyDown={(e) => { if (e.key === "Enter") send(); }} />{unit ? <i>{unit}</i> : null}</span>;
}
/** The market, the mix itself, cash, or a symbol typed in. */
function Of({ label, value, fixed, onChange }: { label: string; value: string; fixed: [string, string][]; onChange: (v: string) => void }) {
  const own = !fixed.some(([k]) => k === value);
  return <><select className="input sm" aria-label={label} value={own ? "*" : value} onChange={(e) => onChange(e.target.value === "*" ? "SPY" : e.target.value)}>{fixed.map(([k, t]) => <option key={k} value={k}>{t}</option>)}<option value="*">A symbol</option></select>{own ? <Box text label={`${label}, symbol`} value={value} width={72} onChange={(v) => onChange(v.toUpperCase())} /> : null}</>;
}

type Judged = { apart: number; luck: number; verdict: string };
type Own = { rules: Rule[]; said: string[]; in_force: number[]; ruled: Record<string, number>; plain: Record<string, number>; judged: Judged; switches: number; a_year: number; away: number; right: number | null; now: string };
export function OwnRules({ rows, result }: ViewProps) {
  const d = found<Own>(result, "own_rules"), [now, set] = useOptions("own_rules", result), kept = d?.rules ?? (() => { try { return JSON.parse(String(now.rules || "[]")) as Rule[]; } catch { return []; } })();
  const save = (rules: Rule[]) => set({ rules: JSON.stringify(rules) }), change = (i: number, part: Partial<Rule>) => save(kept.map((r, k) => (k === i ? { ...r, ...part } : r)));
  const on = rows.map((r) => ({ from: String(r.date), k: Number(r.on) })), spans = on.reduce<{ from: string; to: string; label: string }[]>((out, r, i) => { if (r.k && (i === 0 || on[i - 1].k !== r.k)) out.push({ from: r.from, to: r.from, label: "" }); if (r.k) out[out.length - 1].to = on[i + 1]?.from ?? r.from; return out; }, []);
  return <>
    <ol className="pf-rules">{kept.map((r, i) => (
      <li key={i}>
        <select className="input sm" aria-label="When" value={r.if} onChange={(e) => change(i, { ...NEW[e.target.value], if: e.target.value })}>{WHEN.map(([k, t]) => <option key={k} value={k}>{t}</option>)}</select>
        {r.if === "month" ? <Box text label="Months" value={String(r.value)} width={132} onChange={(value) => change(i, { value })} /> : <>
          <Of label="Of" value={r.of} fixed={[["market", "The market"], ["mix", "The mix"]]} onChange={(of) => change(i, { of })} />
          {r.if === "formula" ? <Box text label="Formula" value={r.text} width={250} onChange={(text) => change(i, { text })} /> : <>
            <select className="input sm" aria-label="Above or below" value={r.is} onChange={(e) => change(i, { is: e.target.value as Rule["is"] })}><option value="above">{r.if === "fall" ? "by at least" : "above"}</option><option value="below">{r.if === "fall" ? "by less than" : "below"}</option></select>
            <Box label="Amount" value={r.value} unit="%" onChange={(v) => change(i, { value: Number(v) || 0 })} />{r.if === "fall" ? null : <Box label="Days" value={r.days} unit="days" onChange={(v) => change(i, { days: Number(v) || 0 })} />}</>}</>}
        <b>Move</b><Box label="Part moved" value={r.move} unit="%" onChange={(v) => change(i, { move: Number(v) || 100 })} /><b>to</b><Of label="Into" value={r.into} fixed={[["cash", "Cash"]]} onChange={(into) => change(i, { into })} />
        {kept.length > 1 ? <button type="button" className="icon-btn" aria-label={`Remove rule ${i + 1}`} title="Remove" onClick={() => save(kept.filter((_, k) => k !== i))}><X size={13} /></button> : null}
      </li>))}
      {kept.length < 6 ? <li><button type="button" className="btn sm ghost" onClick={() => save([...kept, { if: "fall", of: "market", is: "above", value: 10, days: 0, move: 50, into: "cash", text: "" }])}><Plus size={13} />Add a rule</button></li> : null}
    </ol>
    <Card result={result} card="own_rules">{() => d ? <>
      <Leads items={[[pct(d.ruled.yearly, 1), `A year, ${pct(d.plain.yearly, 1)} without`], [pct(d.ruled.fall, 0), `Worst fall, ${pct(d.plain.fall, 0)} without`], [f2(d.ruled.sharpe), `Sharpe, ${f2(d.plain.sharpe)} without`], [d.judged.verdict, `${odds(d.judged.luck)} chance it is luck`, d.judged.verdict === "Better" ? "up" : d.judged.verdict === "Worse" ? "down" : undefined], [d.a_year.toFixed(1), "Switches a year"], isNum(d.right) ? [pct(d.right, 0), "Of moves away paid off"] : null]} />
      <TimeSeries data={rows} height={280} log format={times} directLabels regions={spans} series={[{ key: "plain", label: "The plain mix", color: "var(--text-3)" }, { key: "ruled", label: "With the rules", color: "var(--s1)", width: 2 }]} />
      <Say>{`Now: ${d.now === "The plain mix" ? "no rule is in force." : `${d.now}.`}`}</Say>
    </> : null}</Card>
  </>;
}
export const SwitchList = ({ rows, result, spec }: ViewProps) => <Card result={result} card="own_rules">{() => rows.length ? <div className="pf-tall"><Grid rows={rows} fields={spec?.fields} cols={["date", { key: "to", wide: true }, "days", { key: "turnover", write: (v) => pct(v, 0) }, { key: "ruled", tone: true, write: (v) => signed(v, 1) }, { key: "plain", write: (v) => signed(v, 1) }, { key: "apart", tone: true, write: (v) => pts(v) }]} /></div> : <Say>The rules never switched.</Say>}</Card>;

type Level = { times: number; yearly: number; volatility: number; sharpe: number; fall: number; calls: number; chance: number };
type Borrow = { times: number; how: string; own: Level; plain: Level; best: number; calls: string[]; called: number; chance: number | null; half: number | null; years: number; lost: boolean };
export function BorrowView({ rows, result }: ViewProps) {
  const d = found<Borrow>(result, "borrowing");
  return <Card result={result} card="borrowing">{() => d ? <>
    <Leads items={[[d.lost ? "All lost" : pct(d.own.yearly, 1), `A year at ${times(d.times)}, ${pct(d.plain.yearly, 1)} without a loan`, d.lost ? "down" : undefined], [pct(d.own.fall, 0), `Worst fall, ${pct(d.plain.fall, 0)} without`], d.how === "fixed" ? [d.called ? String(d.called) : "None", d.called ? `Margin calls, first ${day(d.calls[0])}` : "Margin calls in this past", d.called ? "down" : undefined] : null, isNum(d.chance) ? [odds(d.chance), `Chance of a call within ${d.years} years`, d.chance > 0.05 ? "down" : undefined] : null]} />
    <TimeSeries data={rows} height={280} log format={times} directLabels markers={d.calls.map((date) => ({ date, label: "Call", color: "var(--down)" }))} series={[{ key: "plain", label: "Own money only", color: "var(--text-3)" }, { key: "borrowed", label: "Borrowed", color: "var(--s1)", width: 2 }]} />
  </> : null}</Card>;
}
export function BorrowLevels({ rows, result }: ViewProps) {
  const d = found<Borrow>(result, "borrowing"), line = (k: string) => rows.map((r) => ({ x: Number(r.times), y: Number(r[k]) }));
  return <Card result={result} card="borrowing">{() => d ? <XYPlot height={300} points={[]} xLabel="Times your money" yLabel="" formatX={times} formatY={(v) => pct(v, 0)} refX={[{ x: d.times, label: "Yours" }]} refY={[{ y: 0 }]}
    lines={[{ label: "Return a year", color: "var(--s1)", width: 2, points: line("yearly") }, { label: "Worst fall", color: "var(--down)", width: 2, points: line("fall") }, ...(d.how === "fixed" ? [{ label: "Chance of a call", color: "var(--s2)", width: 2, dash: true, points: line("chance") }] : [])]} /> : null}</Card>;
}

type Way = { way: string; yearly: number; fall: number; sharpe: number; size: number; cuts: number; apart: number; luck: number; verdict: string };
type Cut = { own: Way; plain: Way; now: number; cuts: number; years: number };
export function CutView({ rows, result }: ViewProps) {
  const d = found<Cut>(result, "cutting");
  return <Card result={result} card="cutting">{() => d ? <>
    <Leads items={[[pct(d.own.fall, 0), `Worst fall, ${pct(d.plain.fall, 0)} left alone`], [pct(d.own.yearly, 1), `A year, ${pct(d.plain.yearly, 1)} left alone`], [d.own.verdict, `${odds(d.own.luck)} chance it is luck`, d.own.verdict === "Better" ? "up" : d.own.verdict === "Worse" ? "down" : undefined], [String(d.cuts), `Cuts in ${d.years.toFixed(0)} years`], [pct(d.now, 0), "Invested now"]]} />
    <TimeSeries data={rows} height={260} log format={times} directLabels series={[{ key: "plain", label: "Left alone", color: "var(--text-3)" }, { key: "cut", label: "Cut", color: "var(--s1)", width: 2 }]} />
    <TimeSeries data={rows} height={130} zeroFill format={(v) => pct(v, 0)} legend={false} series={[{ key: "size", label: "Invested", color: "var(--s2)", kind: "step" }]} />
  </> : null}</Card>;
}
export const CutWays = ({ rows, result, spec }: ViewProps) => <Card result={result} card="cutting">{() => <Grid rows={rows} fields={spec?.fields} on={(r) => r.way === "Yours"} cols={["way", { key: "yearly", write: (v) => pct(v, 1) }, { key: "volatility", write: (v) => pct(v, 1) }, "sharpe", { key: "fall", write: (v) => pct(v, 0) }, { key: "size", write: (v) => pct(v, 0) }, "cuts", { key: "apart", tone: true, write: (v) => pts(v) }, { key: "luck", write: (v) => (isNum(v) ? odds(v) : "") }]} />}</Card>;
