"use client";

import { X } from "@/kit/icons";
import { Dendrogram } from "@/charts/Dendrogram";
import { Forest } from "@/charts/Forest";
import { Heatmap } from "@/charts/Heatmap";
import { TimeSeries } from "@/charts/TimeSeries";
import { XYPlot } from "@/charts/XYPlot";
import { isNum } from "@/modules/research/format";
import type { ViewProps } from "@/modules/research/outputs/types";
import { Dial } from "@/modules/studio/views/validate/ask";
import { useOptions } from "../card";
import { TickerField } from "../edit/TickerField";
import { Card, dollars, f2, found, Grid, Leads, odds, Pairs, pct, Pick, rowsOf, Say, type Row, day } from "./parts";

type Shares = { volatility: number; beta: number | null; bets_money: number; bets_risk: number; bets_independent: number; holdings: number };
/** The money beside the risk, one line for each holding. */
export function SharesView({ rows, result }: ViewProps) {
  const [o, set] = useOptions("shares", result), d = found<Shares>(result, "shares");
  return <Card result={result} card="shares">{() => d ? <>
    <div className="pf-top"><Leads items={[[pct(d.volatility, 1), "Volatility a year"], [f2(d.beta), "Market beta"], [d.bets_risk?.toFixed(1) ?? "–", `Bets by risk, of ${d.holdings}`]]} /><Pick label="By" value={String(o.by)} options={[["name", "Holding"], ["group", "Group"]]} onChange={(by) => set({ by })} /></div>
    <Pairs a="Of the money" b="Of the risk" format={(v) => pct(v, 0)} rows={rows.map((r) => ({ label: String(r.name), a: r.weight as number, b: r.risk as number, note: isNum(r.without) ? `${pct(r.without, 1)} volatility without it` : undefined }))} />
  </> : null}</Card>;
}
export const SharesTable = ({ rows, result, spec }: ViewProps) => <Card result={result} card="shares">{() => <Grid rows={rows} fields={spec?.fields} cols={["name", "weight", "risk", { key: "volatility", write: (v) => pct(v, 1) }, "beta", "correlation", { key: "without", write: (v) => pct(v, 1) }]} />}</Card>;

/** Change, add or take out holdings and see what it does before trading. */
export function WhatIf({ rows, result }: ViewProps) {
  const [o, set, reset] = useOptions("whatif", result), tried = rowsOf(result, "whatif_weights"), d = found<{ bought: number; sold: number; changed: boolean }>(result, "whatif");
  const mine = (() => { try { return JSON.parse(String(o.weights || "{}")) as Record<string, number>; } catch { return {}; } })();
  const put = (ref: string, v: number | null) => { const next = { ...mine }; if (v === null) delete next[ref]; else next[ref] = v; set({ weights: Object.keys(next).length ? JSON.stringify(next) : "" }); };
  const list = [...tried.map((r) => ({ ref: String(r.ref), name: String(r.name), now: Number(r.now) })), ...Object.keys(mine).filter((k) => !tried.some((r) => r.ref === k)).map((ref) => ({ ref, name: ref.replace("_", "-"), now: 0 }))];
  const at = (r: { ref: string; now: number }) => mine[r.ref] ?? r.now, cash = 1 - list.reduce((s, r) => s + at(r), 0), most = Math.max(...list.map(at)) > 0.45 ? 100 : 50;
  const text = (r: Row, v: unknown) => (r.unit === "ratio" ? f2(v) : pct(v, 1)), good = (r: Row) => { const a = Number(r.now), b = Number(r.then); if (!isNum(r.now) || !isNum(r.then) || Math.abs(a - b) < 5e-4 || r.key === "cash" || r.key === "beta") return undefined; return (["fall", "crisis", "bets"].includes(String(r.key)) ? b > a : b < a) ? "up" : "down"; };
  return <Card result={result} card="whatif">{() => (
    <div className="ch-split pf-whatif">
      <div><div className="pf-dials">{list.map((r) => <div key={r.ref}><Dial label={r.name} mark={mine[r.ref] !== undefined} value={Number(at(r).toFixed(3))} min={0} max={most} step={0.5} times={100} unit="%" onChange={(v) => put(r.ref, Math.abs(v - r.now) < 5e-4 ? null : Number(v.toFixed(5)))} />{r.now === 0 ? <button type="button" className="icon-btn" aria-label={`Take ${r.name} out`} onClick={() => put(r.ref, null)}><X size={12} /></button> : null}</div>)}</div>
        <div className="pf-foot"><TickerField label="Add a holding" onPick={(s) => put(s, 0.05)} /><span className="num" data-tone={cash < -0.001 ? "down" : undefined}>{cash < -0.001 ? `${pct(-cash, 1)} borrowed` : `${pct(cash, 1)} in cash`}</span>{reset ? <button type="button" className="btn sm ghost" onClick={reset}>Reset</button> : null}</div></div>
      <div><table className="ch-rows pf-few"><thead><tr><th scope="col" /><th scope="col">Now</th><th scope="col">After</th></tr></thead>
        <tbody>{rows.map((r) => <tr key={String(r.key)}><th scope="row">{String(r.measure)}{r.why ? <em className="pf-em">{String(r.why)}</em> : null}</th><td>{text(r, r.now)}</td><td data-tone={good(r)}>{text(r, r.then)}</td></tr>)}</tbody></table>
        {d?.changed ? <Say>{`${dollars(d.bought)} to buy, ${dollars(d.sold)} to sell.`}</Say> : null}</div>
    </div>)}</Card>;
}

export function DriversView({ rows, result }: ViewProps) {
  const [o, set] = useOptions("drivers", result), d = found<{ explained: number; days: number; choices: [string, string][]; by: string; to: string; behind: number }>(result, "drivers");
  return <Card result={result} card="drivers">{() => d ? <>
    <div className="pf-top"><Leads items={[[pct(d.explained, 0), "Of its moves explained by these"], [pct(1 - d.explained, 0), "Its own"]]} />
      <select className="input sm" aria-label="Of" value={String(o.of ?? "")} onChange={(e) => set({ of: e.target.value })}><option value="">The whole portfolio</option>{d.choices.map(([k, n]) => <option key={k} value={k}>{n}</option>)}</select></div>
    <div className="rs-scroll"><table className="ch-rows pf-ways"><thead><tr><th scope="col">When this moves {d.by === "macro" ? "1 point" : "1%"}</th><th scope="col">It moves</th><th scope="col">Range</th><th scope="col">Of the risk</th><th scope="col" aria-hidden="true" /></tr></thead>
      <tbody>{rows.map((r) => <tr key={String(r.driver)} data-idle={r.clear === false || undefined}><th scope="row">{String(r.driver)}</th><td>{f2(r.beta)}%</td><td>{f2(r.low)} to {f2(r.high)}</td><td>{pct(r.share, 0)}</td><td aria-hidden="true"><span className="pf-bar"><i style={{ width: `${Math.max(0, Math.min(100, Number(r.share) * 100))}%` }} /></span></td></tr>)}</tbody></table></div>
    {d.behind > 10 ? <Say>{`These end on ${day(d.to)}.`}</Say> : null}
  </> : null}</Card>;
}

type Vol = { method: string; now: number | null; best: string | null; horizon: number };
export function VolatilityView({ rows, result }: ViewProps) {
  const d = found<Vol>(result, "volatility"), used = rows.find((r) => r.key === d?.method), best = rows.find((r) => r.key === d?.best);
  return <Card result={result} card="volatility">{() => d ? <>
    <Leads items={[[pct(d.now, 1), `A year, over the next ${d.horizon} days`]]} />
    <Forest rows={rows.filter((r) => isNum(r.bias)).map((r) => ({ label: String(r.method), sub: pct(r.forecast, 1), estimate: Number(r.bias), lo: Number(r.bias) * (Number(r.low)), hi: Number(r.bias) * Number(r.high), bold: r.key === d.method, tone: r.right ? "muted" : "down" }))} format={f2} refX={1} refLabel="Exact" />
    {used && best ? <Say>{`What followed over what was forecast. ${String(best.method)} has been the closest.`}{used.right === false ? `${used.key === best.key ? " It" : ` ${String(used.method)}`} has been too ${Number(used.bias) > 1 ? "low" : "high"}.` : ""}</Say> : null}
  </> : null}</Card>;
}
export const VolLine = ({ rows, result }: ViewProps) => <Card result={result} card="volatility">{() => <TimeSeries data={rows} height={250} format={(v) => pct(v, 0)} limits={[0, null]} directLabels series={[{ key: "real", label: "What followed", color: "var(--text-4)" }, { key: "forecast", label: "Forecast", color: "var(--s1)", width: 2 }]} />}</Card>;

type Loss = { method: string; confidence: number; horizon: number; window: number; days: number };
export function LossView({ rows, result, spec }: ViewProps) {
  const [, set] = useOptions("loss", result), d = found<Loss>(result, "loss"), used = rows.find((r) => r.key === d?.method);
  return <Card result={result} card="loss">{() => d && used ? <>
    <Leads items={[[pct(used.loss, 1), `Lost on 1 ${d.horizon > 1 ? `stretch of ${d.horizon} days` : "day"} in ${Math.round(1 / (1 - d.confidence))}, or more`], [dollars(used.money), "In money"], [pct(used.short, 1), "On average when it is worse"]]} />
    <Grid rows={rows} fields={spec?.fields} on={(r) => r.key === d.method} onRow={(r) => set({ method: String(r.key) })} cols={["method", { key: "loss", write: (v) => pct(v, 2) }, { key: "breaks" }, { key: "expected", write: (v) => String(Math.round(Number(v))) }, { key: "beyond", label: "Beyond", write: (v) => (isNum(v) ? `${v.toFixed(2)}×` : "–") }, { key: "verdict", write: (v) => <span data-bad={v !== "Holds" || undefined} className="pf-verdict">{String(v)}</span> }]} />
  </> : null}</Card>;
}
export const LossLine = ({ rows, result }: ViewProps) => <Card result={result} card="loss">{() => <TimeSeries data={rows} height={250} format={(v) => pct(v, 1)} bars={{ key: "move", label: "Day" }} highlight="broken" legend series={[{ key: "limit", label: "Loss limit", color: "var(--warn)", kind: "step" }]} />}</Card>;

type Chance = { chance: number; fall: number; years: number; usual: number; bad: number; loss: number };
export function FallChance({ rows, result }: ViewProps) {
  const [o, set] = useOptions("fall_chance", result), d = found<Chance>(result, "fall_chance");
  return <Card result={result} card="fall_chance">{() => d ? <>
    <Leads items={[[odds(d.chance), `Chance of falling ${pct(d.fall, 0)} or more within ${d.years === 1 ? "a year" : `${d.years} years`}`], [pct(d.usual, 0), "Usual worst fall"], [pct(d.bad, 0), "1 in 20"]]} />
    <Dial label="A fall of" value={Number(o.fall)} min={2} max={80} step={1} times={100} unit="%" onChange={(fall) => set({ fall })} />
    <XYPlot points={[]} height={230} xLabel="Fall" yLabel="Chance" formatX={(v) => pct(v, 0)} formatY={(v) => pct(v, 0)} refX={[{ x: d.fall }]} limits={[0, 1]} lines={[{ label: "Chance", color: "var(--s1)", width: 2, points: rows.map((r) => ({ x: Number(r.fall), y: Number(r.chance) })) }]} />
  </> : null}</Card>;
}

type Corr = { order: string[]; link: number[][]; leaves: number[]; average: number };
const matrix = (rows: Row[], names: string[]) => { const at = new Map(rows.map((r) => [`${String(r.a)}|${String(r.b)}`, Number(r.correlation)])); return names.map((a) => names.map((b) => at.get(`${a}|${b}`) ?? null)); };
export function CorrelationView({ rows, result }: ViewProps) {
  const d = found<Corr>(result, "correlation");
  return <Card result={result} card="correlation">{() => d ? <><Leads items={[[f2(d.average), "Average"]]} /><Heatmap rows={d.order} cols={d.order} values={matrix(rows, d.order)} format={f2} outline={(i, j) => i !== j && Math.abs(matrix(rows, d.order)[i][j] ?? 0) > 0.8} /></> : null}</Card>;
}
export function TreeView({ result }: ViewProps) {
  const d = found<Corr>(result, "correlation"), names: string[] = [];
  d?.leaves.forEach((at, i) => { names[at] = d.order[i]; });
  return <Card result={result} card="correlation">{() => d && d.link.length ? <Dendrogram leaves={names} merges={d.link.map(([left, right, distance, count]) => ({ left, right, distance, count }))} /> : <Say>A tree needs three holdings.</Say>}</Card>;
}

type Tail = { all: number; worst: number; best: number; normal: number; days: number; excess: number };
export function TailView({ rows, result }: ViewProps) {
  const d = found<Tail>(result, "tail_correlation"), all = rows.find((r) => r.when === "All days"), worst = rows.find((r) => r.when === "Market's worst days");
  return <Card result={result} card="tail_correlation">{() => d ? <>
    <Pairs b="Average correlation" top={0.5} format={f2} rows={rows.map((r) => ({ label: String(r.when), b: r.correlation as number }))} />
    <Say>{`Spreading takes ${pct(all?.kept, 0)} off the volatility on all days and ${pct(worst?.kept, 0)} on the ${d.days} worst.`}</Say>
  </> : null}</Card>;
}

/** How each holding moves with everything else, on all days and on the market's worst. */
export const TailHoldings = ({ rows, result }: ViewProps) => <Card result={result} card="tail_correlation">{() => <Pairs a="All days" b="Worst days" format={f2} top={0.5} rows={rows.map((r) => ({ label: String(r.name), a: r.all as number, b: r.worst as number }))} />}</Card>;

export const OneBet = ({ rows, result, spec }: ViewProps) => { const d = found<{ above: number; found: number }>(result, "one_bet"); return <Card result={result} card="one_bet">{() => rows.length ? <Grid rows={rows} fields={spec?.fields} cols={["a", { key: "b", label: "And" }, { key: "correlation", write: (v, r) => `${f2(v)} (${f2(r.low)} to ${f2(r.high)})` }, "weight", { key: "falls", label: "Down on the same days" }]} /> : <Say>{`No two holdings have a correlation above ${f2(d?.above)}.`}</Say>}</Card>; };

type Sell = { longest: number; day: number; week: number; month: number; cost: number; value: number; left_out: string[] };
export function Selling({ rows, result, spec }: ViewProps) {
  const d = found<Sell>(result, "selling"), days = (v: unknown) => (Number(v) < 0.1 ? "Under a day" : Number(v) < 1 ? `${(Number(v) * 6.5).toFixed(0)} hours` : `${Number(v).toFixed(1)} days`);
  return <Card result={result} card="selling">{() => d ? <>
    <Leads items={[[pct(d.day, 0), "Sold within a day"], [days(d.longest), "For the slowest holding"], [dollars(d.cost), "Lost by selling it all in one day"]]} />
    <Grid rows={rows} fields={spec?.fields} cols={["name", "value", "traded", { key: "days", write: days }, { key: "hurry", write: (v) => pct(v, 2) }]} />
    {d.left_out.length ? <Say>{`${d.left_out.join(", ")} have no traded volume.`}</Say> : null}
  </> : null}</Card>;
}
