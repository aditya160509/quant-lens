"use client";

import { XYPlot } from "@/charts/XYPlot";
import { isNum } from "@/modules/research/format";
import type { ViewProps } from "@/modules/research/outputs/types";
import { useOptions } from "../card";
import { Card, day, dollars, f2, found, Grid, Leads, odds, pct, Pick, Say, signed, tone } from "./parts";

type Spread = { years: number; starts: number; apart: number; waited: number; never: number; best: string; from: string };
export function SpreadView({ rows, result, spec }: ViewProps) {
  const [o, set] = useOptions("spread", result), d = found<Spread>(result, "spread"), p = (v: unknown) => (isNum(v) ? signed(v, 0) : ""), once = rows.filter((r) => isNum(r.wins)), beaten = once.length ? Math.max(...once.map((r) => Number(r.wins))) : 0;
  return <Card result={result} card="spread">{() => d ? <>
    <div className="pf-top"><Leads items={[[pct(1 - beaten, 0), "Of starts, all at once did best against the closest other way"], [`${d.waited.toFixed(0)} months`, "Usual wait for the fall"], [pct(d.never, 0), "Of waits that ended without one"]]} /><Pick label="Judged after" value={String(o.years)} options={[["1", "1 year"], ["3", "3 years"], ["5", "5 years"], ["10", "10 years"]]} onChange={(v) => set({ years: Number(v) })} /></div>
    <Grid rows={rows} fields={spec?.fields} on={(r) => r.way === d.best} cols={["way", { key: "middle", tone: true, write: p }, { key: "low", tone: true, write: p }, { key: "worst", tone: true, write: p }, { key: "wins", write: (v) => (isNum(v) ? pct(v, 0) : "") }, { key: "behind", write: (v) => (isNum(v) ? pct(v, 1) : "") }, { key: "fall", write: (v) => (isNum(v) ? pct(v, 1) : "") }]} />
    <Say>{`${d.starts.toLocaleString("en-US")} starting days since ${day(d.from)}, which overlap: only ${d.apart} stretch${d.apart > 1 ? "es" : ""} of ${d.years} years stand apart.`}</Say>
  </> : null}</Card>;
}

export function IntoView({ rows, result, spec }: ViewProps) {
  const d = found<{ paid: number; monthly: number; from: string }>(result, "into");
  return <Card result={result} card="into">{() => d ? <>
    <Grid rows={rows} fields={spec?.fields} cols={["way", { key: "end", write: dollars }, { key: "yearly", write: (v) => pct(v, 1) }, { key: "volatility", write: (v) => pct(v, 1) }, { key: "fall", write: (v) => pct(v, 0) }, { key: "off", write: (v) => pct(v, 0) }, "last"]} />
    <Say>{`${dollars(d.paid)} put in since ${day(d.from)}, and nothing sold to rebalance.`}</Say>
  </> : null}</Card>;
}

type Beats = { name: string; ten: number; sure: number | null; past: number; others: [string, string][] };
export function BeatsView({ rows, result }: ViewProps) {
  const [o, set] = useOptions("beats", result), d = found<Beats>(result, "beats"), at = (k: string) => rows.map((r) => ({ x: Number(r.years), y: Number(r[k]) }));
  return <Card result={result} card="beats">{() => d ? <>
    <div className="pf-top"><Leads items={[[odds(d.ten), `Chance of beating ${d.name} over 10 years`, d.ten > 0.5 ? "up" : "down"], [d.sure ? `${d.sure} years` : "Over 20 years", "Until 9 in 10 futures agree"], [signed(d.past, 1), "Lead a year in the past", tone(d.past)]]} />
      <select className="input sm pf-self" aria-label="Against" value={String(o.other)} onChange={(e) => set({ other: e.target.value })}>{d.others.map(([k, n]) => <option key={k} value={k}>{n}</option>)}</select></div>
    <div className="pf-halves"><XYPlot points={[]} height={230} xLabel="Years" yLabel="Chance it is ahead" formatX={(v) => v.toFixed(0)} formatY={(v) => pct(v, 0)} limits={[0, 1]} lines={[{ label: "Chance", color: "var(--s1)", width: 2.5, points: at("chance") }, { label: "A coin", color: "var(--text-4)", points: rows.map((r) => ({ x: Number(r.years), y: 0.5 })) }]} />
      <XYPlot points={[]} height={230} xLabel="Years" yLabel="Lead a year" formatX={(v) => v.toFixed(0)} formatY={(v) => pct(v, 0)} lines={[{ label: "1 in 20 better", color: "var(--up)", points: at("high") }, { label: "Middle", color: "var(--s1)", width: 2.5, points: at("middle") }, { label: "1 in 20 worse", color: "var(--down)", points: at("low") }]} /></div>
  </> : null}</Card>;
}

type Contest = { from: string; to: string; years: number; left: string[]; winner: string; by: string; choices: [string, string][]; chosen: string[] };
export function ContestView({ rows, result, spec }: ViewProps) {
  const [o, set] = useOptions("contest", result), d = found<Contest>(result, "contest");
  const flip = (id: string) => { if (!d) return; const now = d.chosen.includes(id) ? d.chosen.filter((x) => x !== id) : [...d.chosen, id]; set({ which: now.slice(0, 10).join(" ") }); };
  return <Card result={result} card="contest">{() => d ? <>
    <div className="pf-top"><Leads items={[[d.winner, d.by === "after" ? "Made most after tax and costs" : "First"], [pct(rows[0]?.after, 1), "A year, after tax and costs"]]} /><Pick label="Ranked by" value={String(o.by)} options={[["after", "After tax"], ["yearly", "Before tax"], ["sharpe", "Sharpe"], ["fall", "Worst fall"]]} onChange={(by) => set({ by })} /></div>
    <Grid rows={rows} fields={spec?.fields} on={(r) => r.here === true} cols={["place", { key: "name", label: "Portfolio" }, { key: "after", write: (v) => pct(v, 1) }, { key: "yearly", write: (v) => pct(v, 1) }, { key: "volatility", write: (v) => pct(v, 1) }, { key: "sharpe", write: f2 }, { key: "fall", write: (v) => pct(v, 0) }, { key: "turnover", write: (v) => pct(v, 0) }]} />
    {d.choices.length > 2 ? <div className="pf-foot">{d.choices.map(([k, n]) => <button key={k} type="button" className="pf-tick" aria-pressed={d.chosen.includes(k)} onClick={() => flip(k)}>{n}</button>)}</div> : null}
    <Say>{`The days they share, ${day(d.from)} to ${day(d.to)}.${d.left.length ? ` Left out: ${d.left.join("; ")}.` : ""}`}</Say>
  </> : null}</Card>;
}
