"use client";

import { useMemo, useState } from "react";
import { isNum } from "@/modules/research/format";
import type { ViewProps } from "@/modules/research/outputs/types";
import { usePanel } from "../api";
import { metaOf, useOptions } from "../card";
import { said } from "../edit/Measures";
import { Box } from "./Moves";
import { Card, day, dollars, found, gained, Grid, Leads, pct, Say, shares, tone, type Row } from "./parts";

const STATE: Record<string, string> = { broken: "Broken", near: "Near", fine: "Fine" };
export function CheckView({ rows, result, spec }: ViewProps) {
  const d = found<{ broken: number; near: number; fine: number }>(result, "check"), open = usePanel((s) => s.open), id = metaOf(result).portfolio.id, w = (v: unknown, r: Row) => said(String(r.unit), v);
  if (metaOf(result).refused.check) return <div className="pf-none"><Say>{metaOf(result).refused.check}</Say><button type="button" className="btn sm" onClick={() => open({ kind: "edit", id })}>Set limits</button></div>;
  return <Card result={result} card="check">{() => d ? <>
    <Leads items={[[String(d.broken), "Broken by these orders or left broken", d.broken ? "down" : "up"], d.near ? [String(d.near), "Near"] : null]} />
    <Grid rows={rows.map((r) => ({ ...r, say: STATE[String(r.state)] }))} fields={spec?.fields} cols={["name", { key: "say", label: "After", write: (v, r) => <span data-state={r.state} className="pf-state">{String(v)}</span> }, { key: "now", label: "Now", write: w }, { key: "then", label: "With the orders", write: w }, { key: "set", write: w }, "who"]} />
  </> : null}</Card>;
}

export function ScheduleView({ rows, result, spec }: ViewProps) {
  const d = found<{ longest: number; over: number; count: number }>(result, "schedule");
  return <Card result={result} card="schedule">{() => d ? d.over ? <>
    <Leads items={[[`${d.longest} days`, "For the slowest order"], [`${d.over} of ${d.count}`, "Take more than a day"]]} />
    <Grid rows={rows} fields={spec?.fields} cols={["name", "side", { key: "money", write: dollars }, { key: "part", write: (v) => pct(v, 1) }, "days", { key: "each", write: dollars }, { key: "shares", write: shares }]} /></> : <Say>{`All ${d.count} orders fit in a day.`}</Say> : null}</Card>;
}

type Sale = { ref: string; name: string; choices: [string, string][]; money: number; all: boolean; tax: number; gain: number; best: string; saved: number };
export function SaleView({ rows, result, spec }: ViewProps) {
  const [, set] = useOptions("sale", result), d = found<Sale>(result, "sale");
  return <Card result={result} card="sale">{() => d ? <>
    <div className="pf-foot"><span>Sell</span><Box label="Money to raise" value={d.all ? "" : Math.round(d.money)} width={96} unit="$" onChange={(t) => set({ money: Math.max(0, Number(t.replace(/[,$]/g, "")) || 0) })} /><span>{d.all ? "all of" : "of"}</span>
      <select className="input sm pf-self" aria-label="Holding" value={d.ref} onChange={(e) => set({ holding: e.target.value, money: 0 })}>{d.choices.map(([k, n]) => <option key={k} value={k}>{n}</option>)}</select></div>
    <Leads items={[[dollars(d.money - d.tax), "Left after tax"], [dollars(d.tax), "Tax"], [gained(d.gain), "Gain", tone(d.gain)]]} />
    <Grid rows={rows} fields={spec?.fields} cols={[{ key: "bought", write: (v) => (v ? day(v) : "Not known") }, { key: "shares", write: shares }, { key: "money", write: dollars }, { key: "gain", tone: true, write: gained }, "term", { key: "tax", write: dollars }, { key: "left", write: dollars }]} />
  </> : null}</Card>;
}
export function SaleWays({ rows, result, spec }: ViewProps) {
  const d = found<Sale>(result, "sale");
  return <Card result={result} card="sale">{() => <Grid rows={rows} fields={spec?.fields} on={(r) => Number(r.tax) === Math.min(...rows.map((q) => Number(q.tax))) && (d?.saved ?? 0) > 0.5} cols={["way", { key: "gain", tone: true, write: gained }, { key: "tax", write: dollars }, { key: "left", write: dollars }]} />}</Card>;
}
export const BuyBack = ({ rows, result, spec }: ViewProps) => <Card result={result} card="harvest">{() => <Grid rows={rows} fields={spec?.fields} cols={["name", "sold", { key: "loss", write: dollars }, "from_"]} />}</Card>;

type Term = { income: number; gains: number; cannot: string };
type Accounts = { names: string[]; terms: Record<string, Term>; tax: number; yearly_now: number; yearly_then: number; yearly_even: number; trades: number; turnover: number; left_out: number };
export function AccountsView({ rows, result, spec }: ViewProps) {
  const [o, set] = useOptions("accounts", result), d = found<Accounts>(result, "accounts"), [open, setOpen] = useState(false);
  const mine = useMemo(() => { try { return JSON.parse(String(o.terms || "{}")) as Record<string, Partial<Term>>; } catch { return {}; } }, [o.terms]);
  const put = (n: string, c: Partial<Term>) => set({ terms: JSON.stringify({ ...mine, [n]: { ...d?.terms[n], ...mine[n], ...c } }) });
  return <Card result={result} card="accounts">{() => d ? <>
    <Leads items={[[dollars(d.tax), "Tax on these sales"], [dollars(d.yearly_then), `Tax a year after, ${dollars(d.yearly_even)} if every account held the same mix`, tone(d.yearly_even - d.yearly_then)], [String(d.trades), "Orders"]]} />
    <div><button type="button" className="btn sm ghost pf-self" aria-expanded={open} onClick={() => setOpen(!open)}>How each account is taxed</button></div>
    {open ? <div className="pf-view">{d.names.map((n) => { const t = d.terms[n]; return <div key={n} className="pf-foot"><b>{n || "No account"}</b><span>Income</span><Box label={`Tax on income in ${n}`} value={Number((t.income * 100).toFixed(1))} width={50} unit="%" onChange={(v) => put(n, { income: Number(v) / 100 || 0 })} /><span>Gains</span><Box label={`Tax on gains in ${n}`} value={Number((t.gains * 100).toFixed(1))} width={50} unit="%" onChange={(v) => put(n, { gains: Number(v) / 100 || 0 })} /><span>Cannot hold</span><Box text label={`What ${n} cannot hold`} value={t.cannot} width={120} onChange={(cannot) => put(n, { cannot })} /></div>; })}
      <div className="pf-foot"><span>Income each pays, a year</span><Box text label="Income each pays" value={String(o.yields ?? "")} width={260} onChange={(yields) => set({ yields })} /></div></div> : null}
    {rows.length ? <Grid rows={rows} fields={spec?.fields} cols={["account", "side", "name", { key: "money", write: dollars }, { key: "shares", label: "Shares", write: shares }, { key: "tax", write: (v) => (Number(v) > 0.5 ? dollars(v) : "") }]} /> : <Say>Every account is where it should be.</Say>}
    {d.left_out > 1 ? <Say>{`${dollars(d.left_out)} in cash is left where it is.`}</Say> : null}
  </> : null}</Card>;
}
export function AccountMix({ rows, result }: ViewProps) {
  const names = [...new Set(rows.map((r) => String(r.account)))];
  return <Card result={result} card="accounts">{() => names.map((n) => { const mine = rows.filter((r) => r.account === n), total = mine.reduce((s, r) => s + Number(r.now), 0); return <section key={n} className="pf-acct"><h4>{n}<span className="num">{dollars(total)}</span></h4><Grid rows={mine} cols={[{ key: "name", label: "Holding" }, { key: "now", label: "Now", write: (v) => pct(Number(v) / total, 0) }, { key: "then", label: "After", write: (v) => pct(Number(v) / total, 0) }]} /></section>; })}</Card>;
}

export function ConductView({ rows, result, spec }: ViewProps) {
  const d = found<{ broken: number; cost: number }>(result, "conduct");
  return <Card result={result} card="conduct">{() => d ? <>
    <Leads items={[[String(d.broken), "Times a rule was broken"], d.broken ? [gained(d.cost), "Made by those trades, beyond the market", tone(d.cost)] : null]} />
    <Grid rows={rows} fields={spec?.fields} cols={["rule", "broken", "of", { key: "cost", tone: true, write: (v) => (isNum(v) ? gained(v) : "") }, { key: "kept", tone: true, write: gained }, { key: "last", write: (v) => (v ? day(v) : "") }]} />
  </> : null}</Card>;
}
export const SellingDry = ({ rows, result, spec }: ViewProps) => <Card result={result} card="selling">{() => <Grid rows={rows} fields={spec?.fields} cols={[{ key: "volume", write: (v) => pct(v, 0) }, { key: "in_1", write: (v) => pct(v, 0) }, { key: "in_5", write: (v) => pct(v, 0) }, { key: "in_20", write: (v) => pct(v, 0) }]} />}</Card>;
