"use client";

import { useState } from "react";
import { SERIES } from "@/charts/core";
import { XYPlot } from "@/charts/XYPlot";
import { isNum } from "@/modules/research/format";
import type { ViewProps } from "@/modules/research/outputs/types";
import { Dial } from "@/modules/studio/views/validate/ask";
import { useOptions } from "../card";
import { Amount, Card, dollars, found, Grid, Leads, odds, pct, Pick, Say } from "./parts";

type Outlook = { fails: number; gap: number; gap_years: number; out_year: number | null; middle: number; low: number; start: number; take_out: number; pay_in: number; pay_years: number; years: number; yearly: number; vol: number; past: number; returns: string; sharpe: number; goal: number; goal_chance: number | null; cut_low: number | null; safe: string };
const years = (v: number) => `${v.toFixed(v < 3 ? 1 : 0)} years`;
/** The fan of futures, with the chance of running out beside how much would be missing. */
export function PlanView({ rows, result }: ViewProps) {
  const d = found<Outlook>(result, "outlook"), line = (k: string) => rows.map((r) => ({ x: Number(r.year), y: Number(r[k]) }));
  return <Card result={result} card="outlook">{() => d ? <>
    <Leads items={[d.take_out ? [odds(d.fails), "Chance it runs out", d.fails > 0.2 ? "down" : undefined] : null, d.take_out && d.fails > 0 ? [years(d.gap_years), "Of spending missing when it does"] : null, [dollars(d.middle), `Middle after ${d.years} years`], [dollars(d.low), "In a poor future, 1 in 20"], d.goal_chance !== null ? [pct(d.goal_chance, 0), `Reach ${dollars(d.goal)}`] : null]} />
    <XYPlot points={[]} height={320} xLabel="Years from now" yLabel="Today's money" formatX={(v) => v.toFixed(0)} formatY={dollars} limits={[0, Math.max(...rows.map((r) => Number(r.upper))) * 1.25]} band={rows.map((r) => ({ x: Number(r.year), lo: Number(r.lower), hi: Number(r.upper) }))}
      lines={[{ label: "Middle", color: "var(--s1)", width: 2, points: line("middle") }, { label: "1 in 20 worse", color: "var(--down)", dash: true, points: line("low") }]} />
    <Say>{`${d.take_out ? `Takes out ${dollars(d.take_out)} a month${d.pay_years ? ` from year ${d.pay_years}` : ""}. ` : `Pays in ${dollars(d.pay_in)} a month. `}Assumes ${pct(d.yearly, 1)} a year before inflation at ${pct(d.vol, 0)} volatility${d.returns === "steady" ? `, a Sharpe ratio of ${d.sharpe}` : ""}. ${d.returns === "past" ? "Few mixes earn for decades what they did before you chose them." : `At today's weights these holdings made ${pct(d.past, 1)} in the past.`} Shaded: half of all futures.`}</Say>
  </> : null}</Card>;
}
export const PlanOut = ({ rows, result }: ViewProps) => <Card result={result} card="outlook">{() => <XYPlot points={[]} height={400} xLabel="Years from now" yLabel="Has run out" formatX={(v) => v.toFixed(0)} formatY={(v) => pct(v, 0)} limits={[0, null]} lines={[{ label: "Has run out", color: "var(--down)", width: 2, points: rows.map((r) => ({ x: Number(r.year), y: Number(r.chance) })) }]} />}</Card>;

export function SpendingView({ rows, result, spec }: ViewProps) {
  const [o, set] = useOptions("spending", result), d = found<{ monthly: number; rate: number | null; risk: number; years: number; now: number }>(result, "spending");
  return <Card result={result} card="spending">{() => d ? <>
    <Leads items={[[dollars(d.monthly), `A month, with a ${pct(d.risk, 0)} chance of running out`], isNum(d.rate) ? [pct(d.rate, 1), "Of the start, a year"] : null, d.now ? [dollars(d.now), "In your plan"] : null]} />
    <Dial label="Chance you accept" value={Number(o.risk)} min={1} max={50} step={1} times={100} unit="%" onChange={(risk) => set({ risk })} />
    <Grid rows={rows} fields={spec?.fields} on={(r) => r.asked === true} cols={["risk", "monthly", { key: "rate", write: (v) => pct(v, 1) }]} />
  </> : null}</Card>;
}
export function SpendRates({ rows, result }: ViewProps) {
  const d = found<{ now: number; monthly: number; rate: number | null }>(result, "spending"), mine = d?.rate && d.monthly ? (d.now / d.monthly) * d.rate : 0;
  return <Card result={result} card="spending">{() => <XYPlot points={[]} height={260} xLabel="Taken out a year, of the start" yLabel="Chance it runs out" formatX={(v) => pct(v, 1)} formatY={(v) => pct(v, 0)} limits={[0, null]} refX={mine >= 0.02 && mine <= 0.08 ? [{ x: mine, label: "Your plan" }] : []} lines={[{ label: "Chance it runs out", color: "var(--down)", width: 2, points: rows.map((r) => ({ x: Number(r.rate), y: Number(r.chance) })) }]} />}</Card>;
}

export function SavingView({ rows, result, spec }: ViewProps) {
  const [o, set] = useOptions("saving", result), d = found<{ monthly: number; chance: number; goal: number; years: number; start: number }>(result, "saving");
  return <Card result={result} card="saving">{() => d ? <>
    <Leads items={[[d.monthly > 0 ? dollars(d.monthly) : "Nothing", `A month, for a ${pct(d.chance, 0)} chance of ${dollars(d.goal)}`]]} />
    <Amount label="Goal" value={Number(o.goal)} least={1000} onChange={(goal) => set({ goal })} />
    <Dial label="Within" value={Number(o.years)} min={1} max={60} step={1} unit=" years" onChange={(y) => set({ years: y })} />
    <Grid rows={rows} fields={spec?.fields} on={(r) => r.asked === true} cols={["chance", { key: "monthly", write: (v) => (Number(v) > 0 ? dollars(v) : "Nothing") }]} />
  </> : null}</Card>;
}
export const PlanGuards = ({ rows, result, spec }: ViewProps) => <Card result={result} card="guards">{() => <Grid rows={rows} fields={spec?.fields} cols={["plan", "chance", { key: "gap", write: (v) => (Number(v) > 0 ? years(Number(v)) : "None") }, "usual", "lowest", "left"]} />}</Card>;

type Ways = { wish: number; start: number; years: number; asked: number; real: boolean; paths: number; best: string; from: string; hardest?: string | null };
/** Ways to take money out, each over the same futures. */
export function SpendWays({ rows, result, spec }: ViewProps) {
  const [o, set] = useOptions("ways", result), d = found<Ways>(result, "ways");
  return <Card result={result} card="ways">{() => d ? <>
    <div className="pf-top"><Leads items={[[dollars(d.wish), "A month wished for"], [d.best, "Paid most of it"], d.real && d.hardest ? [d.hardest, "Hardest month to start in"] : null]} /><Pick label="Futures" value={String(o.futures) as "drawn" | "real"} options={[["drawn", "Drawn"], ["real", "Real starts"]]} onChange={(futures) => set({ futures })} /></div>
    <Grid rows={rows} fields={spec?.fields} on={(r) => r.rule === d.best} cols={["rule", { key: "paid", write: (v) => pct(v, 0) }, { key: "short", write: (v) => Number(v).toFixed(1) }, { key: "out", write: odds }, { key: "usual", write: dollars }, { key: "lowest", write: dollars }, { key: "left", write: dollars }]} />
    {d.real && d.years < d.asked ? <Say>{`The past here allows ${d.years} years, not ${d.asked}. Starts overlap, so they are far fewer than ${d.paths} separate lives.`}</Say> : null}
  </> : null}</Card>;
}
export function SpendLines({ rows, result }: ViewProps) {
  const names = [...new Set(rows.map((r) => String(r.rule)))], [low, setLow] = useState(false);
  return <Card result={result} card="ways">{() => <>
    <Pick label="Shown" value={low ? "low" : "middle"} options={[["middle", "Middle future"], ["low", "1 in 20 worse"]]} onChange={(v) => setLow(v === "low")} />
    <XYPlot points={[]} height={280} xLabel="Year" yLabel="A month" formatX={(v) => v.toFixed(0)} formatY={dollars} limits={[0, null]} lines={names.map((n, i) => ({ label: n, color: SERIES[i], width: 2, points: rows.filter((r) => r.rule === n).map((r) => ({ x: Number(r.year), y: Number(r[low ? "low" : "middle"]) })) }))} />
  </>}</Card>;
}
