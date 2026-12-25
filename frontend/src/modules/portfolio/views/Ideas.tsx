"use client";

import { useState } from "react";
import { TimeSeries } from "@/charts/TimeSeries";
import { X } from "@/kit/icons";
import { isNum } from "@/modules/research/format";
import type { ViewProps } from "@/modules/research/outputs/types";
import { useDo, type View } from "../api";
import { metaOf } from "../card";
import { Box } from "./Moves";
import { Card, day, dollars, f2, found, gained, Grid, Leads, odds, pct, pts, Say, signed, type Row } from "./parts";

const NEW: View = { good: null, likely: null, bad: null, p_good: 0.3, p_bad: 0.2, months: 12, why: "", wrong: "", look: null };
const price = (v: unknown) => (isNum(v) ? v.toFixed(2) : "");

/** One holding's view, changed in place. */
function Form({ row, id }: { row: Row; id: string }) {
  const act = useDo(), v = (row.view as View | null) ?? NEW, ref = String(row.ref), put = (part: Partial<View>) => void act.view(id, ref, { ...v, ...part }), num = (k: "good" | "likely" | "bad") => (t: string) => put({ [k]: Number(t) > 0 ? Number(t) : null });
  return (
    <div className="pf-view">
      <div className="pf-foot"><span>If wrong</span><Box label="Price if wrong" value={price(v.bad)} width={76} onChange={num("bad")} /><Box label="Chance it is wrong" value={Math.round(v.p_bad * 100)} width={46} unit="%" onChange={(t) => put({ p_bad: Number(t) / 100 || 0 })} />
        <span>Likely</span><Box label="Likely price" value={price(v.likely)} width={76} onChange={num("likely")} /><span className="num">{pct(Math.max(0, 1 - v.p_good - v.p_bad), 0)}</span>
        <span>If right</span><Box label="Price if right" value={price(v.good)} width={76} onChange={num("good")} /><Box label="Chance it is right" value={Math.round(v.p_good * 100)} width={46} unit="%" onChange={(t) => put({ p_good: Number(t) / 100 || 0 })} />
        <span>within</span><Box label="Months" value={v.months} width={46} unit="months" onChange={(t) => put({ months: Math.min(120, Math.max(1, Math.round(Number(t)) || 12)) })} /></div>
      <label>Why<textarea className="input" rows={2} defaultValue={v.why} onBlur={(e) => { if (e.target.value.trim() !== v.why) put({ why: e.target.value.trim() }); }} /></label>
      <div className="pf-foot"><span>Wrong when</span><Box text label="Wrong when" value={v.wrong} width={250} onChange={(wrong) => put({ wrong })} /><span>Look again on</span><input type="date" className="input sm" aria-label="Look again on" value={v.look ?? ""} onChange={(e) => put({ look: e.target.value || null })} />
        {row.view ? <button type="button" className="btn sm ghost" onClick={() => void act.view(id, ref, null)}>Forget this view</button> : null}</div>
    </div>
  );
}

type Ideas = { views: number; of: number; old: number; old_money: number; stale: number; broken: string[]; due: string[]; cash: number | null; now: number | null; then: number | null };
export function IdeasView({ rows, result, spec }: ViewProps) {
  const d = found<Ideas>(result, "ideas"), act = useDo(), id = metaOf(result).portfolio.id, [open, setOpen] = useState<string | null>(null), row = rows.find((r) => r.ref === open);
  const state = (r: Row) => (r.broken ? "Proven wrong" : r.due ? "Look again" : d && isNum(r.age) && r.age > d.stale ? "Old" : "");
  return <Card result={result} card="ideas">{() => d ? <>
    <div className="pf-top"><Leads items={[[`${d.views} of ${d.of}`, "Holdings with a view"], d.old ? [pct(d.old_money, 0), "Of the money rests on old views", "down"] : null, d.broken.length ? [d.broken.join(", "), "Proven wrong", "down"] : null, d.due.length ? [d.due.join(", "), "To look at again"] : null, isNum(d.cash) && d.cash > 0.005 ? [pct(d.cash, 0), "Left in cash"] : null]} />
      {d.views ? <button type="button" className="btn sm" onClick={() => void act.targets(id, Object.fromEntries(rows.map((r) => [String(r.ref), Number(r.size ?? 0)])), d.cash ?? undefined)}>Use sizes as targets</button> : null}</div>
    <Grid rows={rows.map((r) => ({ ...r, state: state(r) }))} fields={spec?.fields} on={(r) => r.ref === open} onRow={(r) => setOpen(r.ref === open ? null : String(r.ref))} cols={["name", { key: "price", write: price }, { key: "bad", write: price }, { key: "likely", write: price }, { key: "good", write: price }, { key: "expected", tone: true, write: (v) => (isNum(v) ? signed(v, 0) : "") }, { key: "reward", write: (v) => (isNum(v) ? f2(v) : "") }, { key: "held", write: (v) => pct(v, 1) }, { key: "size", write: (v) => pct(v, 1) }, { key: "gap", tone: true, write: (v) => pts(v) }, { key: "state", label: "" }]} />
    {row ? <Form key={`${String(row.ref)}${String((row.view as { at?: string } | null)?.at)}`} row={row} id={id} /> : <Say>Pick a holding to write down what you expect of it.</Say>}
  </> : null}</Card>;
}

type Skill = { purchases: number; sales: number; won: number; beat: number; payoff: number | null; good: string[]; bad: string[]; benchmark: string };
export function TradeSkill({ rows, result, spec }: ViewProps) {
  const d = found<Skill>(result, "trade_skill");
  return <Card result={result} card="trade_skill">{() => d ? <>
    <Leads items={[[pct(d.beat, 0), `Of ${d.purchases} purchases beat ${d.benchmark}`], [pct(d.won, 0), "Made money"], isNum(d.payoff) ? [f2(d.payoff), "Average gain for average loss"] : null]} />
    <Grid rows={rows} fields={spec?.fields} first={(r) => <span className="pf-lead">{String(r.decision)}<i>{String(r.against)}</i></span>} cols={["decision", { key: "added", tone: true, write: gained }, { key: "right", write: (v) => pct(v, 0) }, "made", { key: "luck", write: (v) => (isNum(v) ? odds(v) : "Too few") }]} />
  </> : null}</Card>;
}
export const TradeList = ({ rows, result, spec }: ViewProps) => <Card result={result} card="trade_skill">{() => <div className="pf-tall"><Grid rows={rows} fields={spec?.fields} cols={["name", "bought", { key: "sold", write: (v) => (v ? day(v) : "Held") }, { key: "money", write: dollars }, { key: "gain", tone: true, write: gained }, { key: "names", tone: true, write: gained }, { key: "buy_day", tone: true, write: gained }, { key: "sell_day", tone: true, write: (v) => (isNum(v) ? gained(v) : "") }, { key: "after", write: (v) => (isNum(v) ? signed(v, 0) : "") }]} /></div>}</Card>;

type Sizes = { held: number; even: number; vol: number; even_vol: number; judged: { apart: number; luck: number; verdict: string }; from: string; top: number };
export function SizesView({ rows, result }: ViewProps) {
  const d = found<Sizes>(result, "sizes");
  return <Card result={result} card="sizes">{() => d ? <>
    <Leads items={[[pct(d.held, 1), `A year, ${pct(d.even, 1)} in equal sizes`], [pct(d.vol, 1), `Volatility, ${pct(d.even_vol, 1)} in equal sizes`], [d.judged.verdict, `${odds(d.judged.luck)} chance it is luck`, d.judged.verdict === "Better" ? "up" : d.judged.verdict === "Worse" ? "down" : undefined]]} />
    <TimeSeries data={rows} height={240} log format={(v) => `${v.toFixed(1)}×`} directLabels series={[{ key: "even", label: "Equal sizes", color: "var(--text-3)" }, { key: "held", label: "Your sizes", color: "var(--s1)", width: 2 }]} />
  </> : null}</Card>;
}

export function DecisionsView({ rows, result, spec }: ViewProps) {
  const act = useDo(), id = metaOf(result).portfolio.id, [text, setText] = useState(""), send = () => { if (text.trim()) void act.decide(id, text.trim()).then((ok) => { if (ok) setText(""); }); };
  return <Card result={result} card="decisions">{() => <>
    <form className="pf-foot" onSubmit={(e) => { e.preventDefault(); send(); }}><input className="input sm pf-write" aria-label="What you decided" placeholder="What you decided, and why" maxLength={2000} value={text} onChange={(e) => setText(e.target.value)} /><button type="submit" className="btn sm" disabled={!text.trim()}>Write down</button></form>
    {rows.length ? <Grid rows={rows} fields={spec?.fields} cols={["date", { key: "text", wide: true }, { key: "kept", tone: true, write: (v) => (isNum(v) ? signed(v, 1) : "") }, { key: "now", tone: true, write: (v) => (isNum(v) ? signed(v, 1) : "") }, { key: "market", write: (v) => (isNum(v) ? signed(v, 1) : "") }, { key: "changed", write: (v) => pct(v, 0) }, { key: "id", label: " ", write: (v) => <button type="button" className="icon-btn" aria-label="Remove this decision" onClick={() => void act.undecide(id, String(v))}><X size={12} /></button> }]} /> : null}
  </>}</Card>;
}
