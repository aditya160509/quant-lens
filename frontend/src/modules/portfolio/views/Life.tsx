"use client";

import { XYPlot } from "@/charts/XYPlot";
import { Plus, X } from "@/kit/icons";
import { isNum } from "@/modules/research/format";
import type { ViewProps } from "@/modules/research/outputs/types";
import { useOptions } from "../card";
import { Box } from "./Moves";
import { Card, dollars, found, Leads, odds, pct, tone } from "./parts";

type Phase = { name: string; years: number; monthly: number; mix: string };
/** Each phase of life with its own mix and money, changed in place. */
export function PhasesView({ rows, result }: ViewProps) {
  const [, set] = useOptions("phases", result), d = found<{ rows: Phase[]; fails: number; gap: number; start: number }>(result, "phases");
  if (!d) return <Card result={result} card="phases">{() => null}</Card>;
  const put = (next: Phase[]) => set({ rows: JSON.stringify(next) }), change = (i: number, c: Partial<Phase>) => put(d.rows.map((r, k) => (k === i ? { ...r, ...c } : r)));
  return <Card result={result} card="phases">{() => <>
    <Leads items={[[odds(d.fails), "Chance the money runs out", d.fails > 0.2 ? "down" : undefined], d.fails > 0.001 ? [dollars(d.gap), "Missing when it does, on average"] : null, [dollars(rows.at(-1)?.middle), "Left at the end, in the middle future"]]} />
    <div className="rs-scroll"><table className="ch-rows pf-edit"><thead><tr><th scope="col">Phase</th><th scope="col">Years</th><th scope="col">A month, out below zero</th><th scope="col" className="ch-set">Holds</th><th scope="col">At its end, 1 in 20 worse</th><th scope="col">Middle</th><th scope="col">Run out by then</th><th scope="col" /></tr></thead>
      <tbody>{d.rows.map((r, i) => <tr key={i}><th scope="row"><Box text label="Name" value={r.name} width={110} onChange={(name) => change(i, { name })} /></th><td><Box label="Years" value={r.years} width={48} onChange={(t) => change(i, { years: Math.max(1, Math.round(Number(t)) || 1) })} /></td><td><Box label="A month" value={r.monthly} width={80} onChange={(t) => change(i, { monthly: Number(t.replace(/,/g, "")) || 0 })} /></td>
        <td className="ch-set"><Box text label="What it holds" value={r.mix || "This portfolio"} width={150} onChange={(t) => change(i, { mix: /^this portfolio$/i.test(t.trim()) ? "" : t.trim() })} /></td><td>{dollars(rows[i]?.low)}</td><td>{dollars(rows[i]?.middle)}</td><td>{odds(rows[i]?.broke)}</td>
        <td>{d.rows.length > 1 ? <button type="button" className="icon-btn" aria-label={`Remove ${r.name}`} onClick={() => put(d.rows.filter((_, k) => k !== i))}><X size={12} /></button> : null}</td></tr>)}</tbody></table></div>
    <button type="button" className="btn sm ghost pf-self" onClick={() => put([...d.rows, { name: "Later", years: 5, monthly: 0, mix: "60 SPY 40 AGG" }])}><Plus size={13} />Another phase</button>
  </>}</Card>;
}
export function PhasePaths({ rows, result }: ViewProps) {
  const line = (k: string) => rows.map((r) => ({ x: Number(r.year), y: Number(r[k]) }));
  return <Card result={result} card="phases">{() => <XYPlot points={[]} height={320} xLabel="Years from now" yLabel="Today's money" formatX={(v) => v.toFixed(0)} formatY={dollars} limits={[0, Math.max(...rows.map((r) => Number(r.upper))) * 1.25]} band={rows.map((r) => ({ x: Number(r.year), lo: Number(r.lower), hi: Number(r.upper) }))} lines={[{ label: "Middle", color: "var(--s1)", width: 2, points: line("middle") }, { label: "1 in 20 worse", color: "var(--down)", dash: true, points: line("low") }]} />}</Card>;
}

type Goal = { name: string; year: number; amount: number; rank: number };
export function GoalsView({ rows, result }: ViewProps) {
  const [o, set] = useOptions("goals", result), d = found<{ rows: Goal[]; all: number; left: number; monthly: number }>(result, "goals");
  if (!d) return <Card result={result} card="goals">{() => null}</Card>;
  const put = (next: Goal[]) => set({ rows: JSON.stringify(next) }), change = (i: number, c: Partial<Goal>) => put(d.rows.map((r, k) => (k === i ? { ...r, ...c } : r)));
  return <Card result={result} card="goals">{() => <>
    <div className="pf-top"><Leads items={[[odds(d.all), "Chance of meeting them all", tone(d.all - 0.5)], [dollars(d.left), "Left after the last, in the middle future"]]} /><span className="pf-foot"><span>Paid in each month</span><Box label="Paid in each month" value={Number(o.monthly)} width={80} unit="$" onChange={(t) => set({ monthly: Math.max(0, Number(t.replace(/,/g, "")) || 0) })} /></span></div>
    <div className="rs-scroll"><table className="ch-rows pf-edit"><thead><tr><th scope="col">Goal</th><th scope="col">In years</th><th scope="col">Costs today</th><th scope="col">Importance</th><th scope="col">Paid in full</th><th scope="col">Of it paid</th><th scope="col">Pay in for 80%</th><th scope="col" /></tr></thead>
      <tbody>{d.rows.map((r, i) => { const g = rows[i]; return <tr key={i}><th scope="row"><Box text label="Name" value={r.name} width={120} onChange={(name) => change(i, { name })} /></th><td><Box label="In years" value={r.year} width={50} onChange={(t) => change(i, { year: Number(t) || 1 })} /></td><td><Box label="Costs today" value={r.amount} width={92} onChange={(t) => change(i, { amount: Number(t.replace(/,/g, "")) || 0 })} /></td>
        <td><select className="input sm" aria-label={`Importance of ${r.name}`} value={r.rank} onChange={(e) => change(i, { rank: Number(e.target.value) })}>{[1, 2, 3, 4].map((k) => <option key={k} value={k}>{["Must", "Should", "Would like", "If there is money"][k - 1]}</option>)}</select></td>
        <td data-tone={Number(g?.chance) >= 0.8 ? "up" : Number(g?.chance) < 0.5 ? "down" : undefined}>{odds(g?.chance)}</td><td>{pct(g?.part, 0)}</td><td>{isNum(g?.need) ? dollars(g.need) : "Out of reach"}</td><td>{d.rows.length > 1 ? <button type="button" className="icon-btn" aria-label={`Remove ${r.name}`} onClick={() => put(d.rows.filter((_, k) => k !== i))}><X size={12} /></button> : null}</td></tr>; })}</tbody></table></div>
    <button type="button" className="btn sm ghost pf-self" onClick={() => put([...d.rows, { name: "Another", year: 10, amount: 50_000, rank: 2 }])}><Plus size={13} />Another goal</button>
  </>}</Card>;
}
