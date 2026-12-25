"use client";

import { useMemo, useState } from "react";
import { StackedArea } from "@/charts/StackedArea";
import { TimeSeries } from "@/charts/TimeSeries";
import { X } from "@/kit/icons";
import { isNum } from "@/modules/research/format";
import type { ViewProps } from "@/modules/research/outputs/types";
import { metaOf, useOptions } from "../card";
import { said } from "../edit/Measures";
import { Box } from "./Moves";
import { Card, day, dollars, f2, found, gained, Grid, Leads, pct, Pick, pts, Say, shades, signed, tone, type Row } from "./parts";

/** Each period a column, best at the top. Pointing at a name follows it through the periods. */
export function Quilt({ rows, whole }: { rows: { at: string; place: number; name: string; value: number }[]; /** The name that stands out from the rest. */ whole?: string }) {
  const [lit, setLit] = useState<string | null>(null), cols = [...new Set(rows.map((r) => r.at))], color = shades([...new Set(rows.map((r) => r.name))].filter((n) => n !== whole).sort()), deep = Math.max(...rows.map((r) => r.place)), at = new Map(rows.map((r) => [`${r.at}|${r.place}`, r]));
  return <div className="rs-scroll"><table className="pf-quilt" onMouseLeave={() => setLit(null)}><thead><tr>{cols.map((y) => <th key={y} scope="col">{y}</th>)}</tr></thead>
    <tbody>{Array.from({ length: deep }, (_, i) => <tr key={i}>{cols.map((y) => { const r = at.get(`${y}|${i + 1}`), n = r?.name ?? ""; return <td key={y}>{r ? <button type="button" data-whole={n === whole || undefined} data-dim={(lit && lit !== n) || undefined} style={n === whole ? undefined : { ["--c" as string]: color[n] }} onMouseEnter={() => setLit(n)} onFocus={() => setLit(n)} onClick={() => setLit(lit === n ? null : n)}><b>{n}</b><span>{signed(r.value, 0)}</span></button> : null}</td>; })}</tr>)}</tbody></table></div>;
}
export function QuiltView({ rows, result }: ViewProps) {
  return <Card result={result} card="quilt">{() => <Quilt whole="Portfolio" rows={rows.map((r) => ({ at: String(r.year), place: Number(r.rank), name: String(r.name), value: Number(r.value) })).sort((a, b) => a.at.localeCompare(b.at))} />}</Card>;
}

export function BesideView({ rows, result, spec }: ViewProps) {
  const d = found<{ from: string; late: string[] }>(result, "beside"), p1 = (v: unknown) => pct(v, 1), p0 = (v: unknown) => signed(v, 0);
  return <Card result={result} card="beside">{() => <>
    <Grid rows={rows} fields={spec?.fields} on={(r) => r.whole === true} cols={["name", { key: "yearly", write: p1 }, { key: "volatility", write: p1 }, "sharpe", { key: "fall", write: (v) => pct(v, 0) }, { key: "best", write: p0 }, { key: "worst", write: p0 }, "beta", { key: "correlation", write: (v) => (isNum(v) ? f2(v) : "") }, { key: "up", write: (v) => pct(v, 0) }]} />
    {d ? <Say>{`All from ${day(d.from)}, when the last of them began.${d.late.length ? ` ${d.late.join(", ")} started too late to compare.` : ""}`}</Say> : null}
  </>}</Card>;
}

const span = (m: unknown) => { const n = Number(m); return n < 12 ? `${n} month${n > 1 ? "s" : ""}` : `${n / 12} year${n > 12 ? "s" : ""}`; };
export function WaitingView({ rows, result, spec }: ViewProps) {
  const [o, set] = useOptions("waiting", result), d = found<{ never: number | null; from: string; benchmark: string; years: number }>(result, "waiting"), p = (v: unknown) => signed(v, 0);
  return <Card result={result} card="waiting">{() => d ? <>
    <div className="pf-top"><Leads items={[[d.never ? `${(d.never / 252).toFixed(1)} years` : "None", d.never ? "No day of buying had lost after this long" : "No wait was always long enough"]]} /><Pick label="Shown" value={o.yearly ? "year" : "all"} options={[["all", "In all"], ["year", "A year"]]} onChange={(v) => set({ yearly: v === "year" })} /></div>
    <Grid rows={rows} fields={spec?.fields} first={(r) => span(r.months)} cols={["months", { key: "worst", tone: true, write: p }, { key: "low", tone: true, write: p }, { key: "middle", tone: true, write: p }, { key: "best", tone: true, write: p }, { key: "lost", write: (v) => <span className="pf-cellbar"><i style={{ width: `${Number(v) * 100}%` }} />{pct(v, 0)}</span> }, { key: "behind", write: (v) => pct(v, 0) }]} />
    <Say>{`From every day since ${day(d.from)}. Long waits overlap, so ${d.years.toFixed(0)} years hold only ${Math.max(1, Math.floor(d.years / 10))} separate one${d.years >= 20 ? "s" : ""} of ten years.`}</Say>
  </> : null}</Card>;
}

type Through = { what: string; now: number; usual: number; high: number; low: number; benchmark: string; own: boolean };
export function ThroughView({ rows, result }: ViewProps) {
  const [o, set] = useOptions("through", result), d = found<Through>(result, "through"), share = d?.what === "volatility" || d?.what === "largest", w = (v: number) => (share ? pct(v, 0) : v.toFixed(1)), w1 = (v: unknown) => (share ? pct(v, 1) : f2(v));
  return <Card result={result} card="through">{() => <>
    <div className="pf-top">{d ? <Leads items={[[w1(d.now), "Now"], [w1(d.usual), "Usually"], [`${w1(d.low)} to ${w1(d.high)}`, "Lowest to highest"]]} /> : null}
      <Pick label="Show" value={String(o.what)} options={[["volatility", "Volatility"], ["beta", "Beta"], ["bets", "Bets"], ["largest", "Largest share"]]} onChange={(what) => set({ what })} /></div>
    <TimeSeries data={rows} height={250} format={w} limits={d?.what === "beta" ? undefined : [0, null]} directLabels series={[...(rows.some((r) => isNum(r.benchmark)) ? [{ key: "benchmark", label: d?.benchmark ?? "Benchmark", color: "var(--text-3)" }] : []), { key: "portfolio", label: "Portfolio", color: "var(--s1)", width: 2 }]} />
    <Pick label="Weights" value={String(o.as_)} options={[["now", "Weights of today"], ["then", "As they were"]]} onChange={(as_) => set({ as_ })} />
  </>}</Card>;
}
export function ThroughShares({ rows, result }: ViewProps) {
  const total = new Map<string, number>();
  rows.forEach((r) => total.set(String(r.name), (total.get(String(r.name)) ?? 0) + Math.abs(Number(r.share))));
  const names = [...total.entries()].sort((a, b) => b[1] - a[1]).map(([n]) => n), top = names.slice(0, 7), by = new Map<string, Row>();
  rows.forEach((r) => { const x = by.get(String(r.date)) ?? { date: r.date }, k = top.includes(String(r.name)) ? String(r.name) : "Others"; x[k] = Number(x[k] ?? 0) + Math.max(0, Number(r.share)); by.set(String(r.date), x); });
  const keys = names.length > 7 ? [...top, "Others"] : top;
  return <Card result={result} card="through">{() => <StackedArea data={[...by.values()]} keys={keys} colors={shades(keys)} normalize format={(v) => pct(v, 0)} height={300} title="Share of the risk" />}</Card>;
}

type Lead = { benchmark: string; rising: number; rises: number; falling: number; falls: number; months: number; own: boolean };
export function LeadLine({ rows, result }: ViewProps) {
  const [o, set] = useOptions("lead", result), d = found<Lead>(result, "lead");
  return <Card result={result} card="lead">{() => d ? <>
    <div className="pf-top"><Leads items={[[`${d.rising} of ${d.rises}`, "Rising markets it led in"], [`${d.falling} of ${d.falls}`, "Falling markets it led in"]]} /><Pick label="Over" value={String(o.months)} options={[["0", "Since the start"], ["12", "1 year"], ["36", "3 years"], ["60", "5 years"]]} onChange={(m) => set({ months: Number(m) })} /></div>
    <TimeSeries data={rows} height={250} format={(v) => pts(v)} yLabel={d.months ? "Points a year" : "Points"} zeroFill series={[{ key: "lead", label: `Lead over ${d.benchmark}`, color: "var(--s1)", kind: "area" }]} />
  </> : null}</Card>;
}
export const LeadPhases = ({ rows, result, spec }: ViewProps) => <Card result={result} card="lead">{() => <div className="pf-tall"><Grid rows={rows} fields={spec?.fields} cols={["phase", "from_", "to", { key: "portfolio", write: (v) => signed(v, 1) }, { key: "benchmark", write: (v) => signed(v, 1) }, { key: "apart", tone: true, write: (v) => pts(v) }]} /></div>}</Card>;
export const LeadHoldings = ({ rows, result, spec }: ViewProps) => <Card result={result} card="lead">{() => <Grid rows={rows} fields={spec?.fields} cols={["name", { key: "lead", tone: true, write: (v) => pts(v) }, { key: "added", tone: true, write: (v) => pts(v, 2) }]} />}</Card>;

/** A line for each figure, from the lowest holding to the highest, with the portfolio, its benchmark and the reader's own marks on it. */
export function ScalesView({ rows, result }: ViewProps) {
  const [o, set] = useOptions("scales", result), d = found<{ benchmark: string; days: number }>(result, "scales"), [open, setOpen] = useState<string | null>(null);
  const marks = useMemo(() => { try { return JSON.parse(String(o.marks || "{}")) as Record<string, (number | null)[]>; } catch { return {}; } }, [o.marks]);
  const mark = (k: string, i: 0 | 1, t: string, share: boolean) => { const now = [...(marks[k] ?? [null, null])]; now[i] = t.trim() === "" || !Number.isFinite(Number(t)) ? null : Number(t) / (share ? 100 : 1); const next = { ...marks, [k]: now }; if (now.every((x) => x === null)) delete next[k]; set({ marks: Object.keys(next).length ? JSON.stringify(next) : "" }); };
  return <Card result={result} card="scales">{() => <>
    <div className="pf-pairs-key"><span><i className="b" />Portfolio</span><span><i className="a" />{d?.benchmark}</span><span><i className="band" />All holdings</span></div>
    <ul className="pf-scales">{rows.map((r) => {
      const k = String(r.key), share = r.unit === "pct", all = [r.portfolio, r.benchmark, r.low, r.high, r.good, r.bad].filter(isNum), lo = Math.min(...all), hi = Math.max(...all), x = (v: unknown) => `${((Number(v) - lo) / (hi - lo || 1)) * 100}%`, w = (v: unknown) => said(String(r.unit), v), shown = (v: unknown) => (isNum(v) ? String(Number((v * (share ? 100 : 1)).toFixed(2))) : "");
      return <li key={k} data-state={r.state ?? undefined}><button type="button" aria-expanded={open === k} onClick={() => setOpen(open === k ? null : k)}><span>{String(r.measure)}</span>
        <span className="pf-scale" aria-hidden="true"><s style={{ left: x(r.low), width: `calc(${x(r.high)} - ${x(r.low)})` }} />{isNum(r.good) ? <u data-good style={{ left: x(r.good) }} /> : null}{isNum(r.bad) ? <u style={{ left: x(r.bad) }} /> : null}{isNum(r.benchmark) ? <i className="a" style={{ left: x(r.benchmark) }} /> : null}<i className="b" style={{ left: x(r.portfolio) }} /></span>
        <span className="num">{w(r.portfolio)}</span><span className="num" data-was>{isNum(r.benchmark) ? w(r.benchmark) : ""}</span></button>
        {open === k ? <div className="pf-foot"><span>Good {r.less ? "at or under" : "at or over"}</span><Box label="Good" value={shown(r.good)} width={64} unit={share ? "%" : undefined} onChange={(t) => mark(k, 0, t, share)} /><span>Bad {r.less ? "at or over" : "at or under"}</span><Box label="Bad" value={shown(r.bad)} width={64} unit={share ? "%" : undefined} onChange={(t) => mark(k, 1, t, share)} /></div> : null}</li>;
    })}</ul>
  </>}</Card>;
}

type Income = { year: number; all: number; on_cost: number | null; guessed: boolean; before: number };
export function IncomeView({ rows, result }: ViewProps) {
  const [o, set] = useOptions("income", result), d = found<Income>(result, "income"), names = [...new Set(rows.map((r) => String(r.name)))], by = new Map<string, Row>(), colors = shades(names);
  rows.forEach((r) => { const x = by.get(String(r.month)) ?? { month: r.month, total: 0 }; x[String(r.name)] = r.money; x.total = Number(x.total) + Number(r.money); by.set(String(r.month), x); });
  const list = [...by.values()].slice(-40), top = Math.max(...list.map((r) => Number(r.total)), 1), write = (m: unknown) => { const t = new Date(`${String(m)}T00:00Z`); return o.by === "year" ? String(t.getUTCFullYear()) : o.by === "month" ? t.toLocaleDateString("en-GB", { month: "short", year: "2-digit", timeZone: "UTC" }) : `Q${Math.floor(t.getUTCMonth() / 3) + 1} ${t.getUTCFullYear()}`; };
  return <Card result={result} card="income">{() => d ? <>
    <div className="pf-top"><Leads items={[[dollars(d.year), "Last 12 months", tone(d.year - d.before)], isNum(d.on_cost) ? [pct(d.on_cost, 1), "Of what you paid"] : null, [dollars(d.all), "In all"]]} /><Pick label="By" value={String(o.by)} options={[["month", "Month"], ["quarter", "Quarter"], ["year", "Year"]]} onChange={(v) => set({ by: v })} /></div>
    <div className="pf-columns" role="img" aria-label="Income by period">{list.map((r) => <div key={String(r.month)} title={`${write(r.month)}: ${dollars(r.total)}`}><span style={{ height: `${(Number(r.total) / top) * 100}%` }}>{names.filter((n) => isNum(r[n])).map((n) => <i key={n} title={`${n}, ${write(r.month)}: ${dollars(r[n])}`} style={{ flexGrow: Number(r[n]), background: colors[n] }} />)}</span></div>)}</div>
    <div className="pf-ends"><span>{write(list[0]?.month)}</span><span>{write(list.at(-1)?.month)}</span></div>
    {d.guessed ? <Say>Your file has no dividends, so these are told from the prices paid.</Say> : null}
  </> : null}</Card>;
}
export const IncomeBy = ({ rows, result, spec }: ViewProps) => <Card result={result} card="income">{() => <Grid rows={rows} fields={spec?.fields} cols={["name", { key: "year", write: dollars }, { key: "on_cost", write: (v) => (isNum(v) ? pct(v, 1) : "") }, { key: "on_value", write: (v) => (isNum(v) ? pct(v, 1) : "") }, { key: "all", write: gained }]} />}</Card>;

/** Up to ten benchmarks at once: tickers, blends, cash with a spread, a rate a year or a portfolio of the reader's own. */
export function Yardsticks({ rows, result, spec }: ViewProps) {
  const [, set] = useOptions("yardsticks", result), d = found<{ asked: string[]; from: string; beat: number; of: number }>(result, "yardsticks"), [text, setText] = useState(""), why = metaOf(result).refused.yardsticks;
  const put = (list: string[]) => set({ list: list.join(", ") }), add = () => { const t = text.replace(/,/g, " ").trim(); if (t && d) put([...d.asked, t].slice(0, 10)); setText(""); };
  if (why) return <div className="pf-none"><Say>{why}</Say><button type="button" className="btn sm" onClick={() => set({ list: "" })}>Start again</button></div>;
  return <Card result={result} card="yardsticks">{() => d ? <>
    <Leads items={[[`${d.beat} of ${d.of}`, `Beaten since ${day(d.from)}`]]} />
    <Grid rows={rows} fields={spec?.fields} on={(r) => r.own === true} cols={["name", { key: "yearly", write: (v) => pct(v, 1) }, { key: "volatility", write: (v) => pct(v, 1) }, "sharpe", { key: "fall", write: (v) => pct(v, 0) }, { key: "apart", tone: true, write: (v) => (isNum(v) ? pts(v) : "") }, { key: "tracking", write: (v) => (isNum(v) ? pct(v, 1) : "") }]} />
    <div className="pf-foot">{d.asked.map((a, i) => <button key={`${a}${i}`} type="button" className="pf-tick" aria-label={`Remove ${a}`} onClick={() => put(d.asked.filter((_, k) => k !== i))}>{a}<X size={11} /></button>)}
      <form onSubmit={(e) => { e.preventDefault(); add(); }}><input className="input sm" aria-label="Add a benchmark" placeholder="60 SPY 40 AGG, cash + 2, 5%" value={text} onChange={(e) => setText(e.target.value)} /></form></div>
  </> : null}</Card>;
}
export function YardstickLines({ rows, result }: ViewProps) {
  const names = [...new Set(rows.map((r) => String(r.name)))], by = new Map<string, Row>(), color = shades(names.filter((n) => n !== "Portfolio"));
  rows.forEach((r) => { const x = by.get(String(r.date)) ?? { date: r.date }; x[String(r.name)] = r.value; by.set(String(r.date), x); });
  return <Card result={result} card="yardsticks">{() => <TimeSeries data={[...by.values()]} height={300} log format={(v) => `${v.toFixed(1)}×`} series={[...names.filter((n) => n !== "Portfolio"), "Portfolio"].map((n) => ({ key: n, label: n, color: n === "Portfolio" ? "var(--text)" : color[n], width: n === "Portfolio" ? 2.25 : 1.4 }))} />}</Card>;
}
