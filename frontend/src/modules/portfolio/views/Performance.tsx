"use client";

import { useWidth } from "@/charts/core";
import { CalendarHeatmap } from "@/charts/CalendarHeatmap";
import { TimeSeries } from "@/charts/TimeSeries";
import { DatePick } from "@/kit/DatePick";
import type { ViewProps } from "@/modules/research/outputs/types";
import { usePanel } from "../api";
import { metaOf, useOptions } from "../card";
import { Card, day, dollars, f2, found, gained, Grid, Leads, Pairs, pct, Pick, pts, Say, signed, tone, Unrecorded, type Row } from "./parts";

const TWO = (name: string) => [{ key: "portfolio", label: "Portfolio", color: "var(--s1)", width: 2 }, { key: "benchmark", label: name, color: "var(--text-3)" }];

type Earned = { own: boolean; gain: number; paid: number; same_gain: number; own_rate: number | null; same_rate: number | null; total: number; yearly: number | null; benchmark_total: number; benchmark_yearly: number | null; benchmark: string; from: string; to: string; guessed: boolean; short_sold: string[]; unrecorded?: number };
/** The three returns, each beside what the benchmark did with the same money on the same days. */
export function EarnedView({ rows, result }: ViewProps) {
  const d = found<Earned>(result, "earned"), open = usePanel((s) => s.open), id = metaOf(result).portfolio.id;
  return <Card result={result} card="earned">{() => d ? <>
    <table className="ch-rows pf-three"><thead><tr><th scope="col" /><th scope="col">Portfolio</th><th scope="col">{d.benchmark}</th></tr></thead><tbody>
      <tr><th scope="row">Money gained</th><td data-tone={tone(d.gain)}>{gained(d.gain)}</td><td>{gained(d.same_gain)}</td></tr>
      {d.own ? <tr><th scope="row">Return a year on the money you put in</th><td>{signed(d.own_rate, 1)}</td><td>{signed(d.same_rate, 1)}</td></tr> : null}
      <tr><th scope="row">{d.yearly === null ? "Return of the holdings" : "Return a year of the holdings"}</th><td>{signed(d.yearly ?? d.total, 1)}</td><td>{signed(d.benchmark_yearly ?? d.benchmark_total, 1)}</td></tr>
    </tbody></table>
    <TimeSeries data={rows} height={350} format={dollars} directLabels series={[{ key: "value", label: "Portfolio", color: "var(--s1)", width: 2 }, { key: "benchmark", label: d.benchmark, color: "var(--text-3)" }, ...(d.own ? [{ key: "paid", label: "Paid in", color: "var(--text-4)", kind: "step" as const, dash: true }] : [])]} />
    <Unrecorded cash={d.unrecorded} />
    {d.own ? d.short_sold.length ? <Say>{`More ${d.short_sold.join(", ")} was sold than bought. Some trades are missing.`}</Say> : null
      : <div className="pf-none"><Say>Today&apos;s shares, as if always held.</Say><button type="button" className="btn sm" onClick={() => open({ kind: "import", into: id })}>Add your trades</button></div>}
  </> : null}</Card>;
}

export const GrowthView = ({ rows, result }: ViewProps) => <Card result={result} card="earned">{() => <TimeSeries data={rows} height={270} format={(v) => pct(v, 0)} directLabels series={TWO(found<Earned>(result, "earned")?.benchmark ?? "Benchmark")} />}</Card>;

export function PeriodsView({ rows, result, spec }: ViewProps) {
  const name = found<{ benchmark: string }>(result, "periods")?.benchmark ?? "Benchmark";
  const [box, width] = useWidth<HTMLDivElement>(), lines = [["portfolio", "Portfolio"], ["benchmark", name], ["apart", "Apart"], ["yearly", "A year"]] as const;
  return <Card result={result} card="periods">{() => <div ref={box}>{width < 640 ? <Grid rows={rows} fields={spec?.fields} cols={["period", { key: "portfolio", write: (v) => signed(v, 1) }, { key: "benchmark", label: name, write: (v) => signed(v, 1) }, { key: "apart", tone: true, write: (v) => pts(v) }, { key: "yearly", write: (v) => signed(v, 1) }]} />
    : <table className="ch-rows pf-flat"><thead><tr><th scope="col" />{rows.map((r) => <th key={String(r.period)} scope="col">{String(r.period)}</th>)}</tr></thead>
      <tbody>{lines.map(([k, label]) => <tr key={k}><th scope="row">{label}</th>{rows.map((r) => <td key={String(r.period)} data-tone={k === "apart" ? tone(r[k]) : undefined}>{k === "apart" ? pts(r[k]) : r[k] === null || r[k] === undefined ? "" : signed(r[k], 1)}</td>)}</tr>)}</tbody></table>}</div>}</Card>;
}
export function YearsView({ rows, result }: ViewProps) {
  const name = found<{ benchmark: string }>(result, "periods")?.benchmark ?? "Benchmark";
  return <Card result={result} card="periods">{() => <Pairs a={name} b="Portfolio" format={(v) => signed(v)} rows={[...rows].reverse().map((r) => ({ label: `${String(r.year)}${r.whole ? "" : " (part)"}`, a: r.benchmark as number, b: r.portfolio as number }))} />}</Card>;
}

export function MonthsView({ rows, result, keys }: ViewProps) {
  const card = keys[0] === "bt_months" ? "calendar" : "months", d = found<{ up: number; best: number; worst: number }>(result, card);
  return <Card result={result} card={card}>{() => <>
    {d ? <Leads items={[[pct(d.up, 0), "Months up"], [signed(d.best), "Best month"], [signed(d.worst), "Worst month"]]} /> : null}
    <CalendarHeatmap title="Return by month" aggregate="sum" format={(v) => `${(v * 100).toFixed(1)}`} data={rows.map((r) => ({ date: `${r.year}-${String(r.month).padStart(2, "0")}-15`, value: Number(r.value) }))} />
  </>}</Card>;
}

export function AddedView({ rows, result }: ViewProps) {
  const [o, set] = useOptions("added", result), d = found<{ total: number; money: number }>(result, "added");
  return <Card result={result} card="added">{() => <>
    <div className="pf-top"><Leads items={[[signed(d?.total, 1), "Return"], [gained(d?.money), "Money", tone(d?.money)]]} /><Pick label="By" value={String(o.by)} options={[["name", "Holding"], ["group", "Group"]]} onChange={(by) => set({ by })} /></div>
    <Pairs tones b="Points added" format={(v) => pts(v)} rows={rows.map((r) => ({ label: String(r.name), b: r.added as number, note: `${gained(r.money)}, ${pct(r.weight)} of the money on average` }))} />
  </>}</Card>;
}

export function SourcesView({ rows, result }: ViewProps) {
  const d = found<{ total: number; guessed: boolean }>(result, "sources");
  return <Card result={result} card="sources">{() => <>
    <Leads items={[[gained(d?.total), "Gain", tone(d?.total)]]} />
    <Pairs tones b="Money" format={gained} rows={rows.map((r) => ({ label: String(r.name), b: r.money as number }))} />
    {d?.guessed ? <Say>Dividends are worked out from adjusted prices, because none are in your trades.</Say> : null}
  </>}</Card>;
}

type By = { name: string; portfolio: number; plan: number; allocation: number; selection: number; interaction: number; a_year: boolean; others: [string, string][] };
export function ByGroupView({ rows, result, spec }: ViewProps) {
  const [o, set] = useOptions("by_group", result), d = found<By>(result, "by_group");
  return <Card result={result} card="by_group">{() => d ? <>
    <div className="pf-top"><Leads items={[[pts(d.portfolio - d.plan), `Points ${d.a_year ? "a year " : ""}against ${d.name.replace(/^Your/, "your")}`, tone(d.portfolio - d.plan)], [pts(d.allocation), "From weights"], [pts(d.selection), "From picks"], [pts(d.interaction), "From both"]]} />
      {d.others?.length ? <select className="input sm" aria-label="Against" value={String(o.against)} onChange={(e) => set({ against: e.target.value })}><option value="targets">Your targets</option>{d.others.map(([k, n]) => <option key={k} value={k}>{n}</option>)}</select> : null}</div>
    <Grid rows={rows} fields={spec?.fields} cols={["group", "weight", "plan_weight", { key: "own", write: (v) => signed(v, 1) }, { key: "plan", write: (v) => signed(v, 1) }, ...["allocation", "selection", "interaction", "total"].map((key) => ({ key, tone: true, write: (v: unknown) => pts(v) }))]} />
  </> : null}</Card>;
}

type Skill = { alpha: number; low: number; high: number; beta: number; yearly: number; same_risk: number; te: number; ir: number | null; years: number; years_needed: number | null; benchmark: string; explained: number };
export function SkillView({ rows, result }: ViewProps) {
  const d = found<Skill>(result, "skill");
  return <Card result={result} card="skill">{() => d ? <>
    <Leads items={[[`${pts(d.alpha)}`, `A year beyond the market, ${pts(d.low)} to ${pts(d.high)}`, d.low > 0 ? "up" : d.high < 0 ? "down" : undefined], [f2(d.beta), "Beta"], [`${pts(d.yearly - d.same_risk)}`, `Against ${d.benchmark} at the same risk`], [f2(d.ir), "Information ratio"]]} />
    <Say>{d.low > 0 ? "More than the market explains." : d.high < 0 ? "Less than the market explains." : `Not more than chance would show in ${d.years.toFixed(0)} years${d.years_needed && d.years_needed < 200 ? `; an edge this size needs about ${Math.ceil(d.years_needed)}` : ""}.`}</Say>
    <Pairs a="From the market" b="The rest" format={(v) => pts(v)} rows={[...rows].reverse().map((r) => ({ label: String(r.year), a: r.market as number, b: r.rest as number }))} />
  </> : null}</Card>;
}

type Factors = { explained: number; left: number; low: number; high: number; total: number; to: string; years: number; behind: number };
export function FactorsView({ rows, result }: ViewProps) {
  const d = found<Factors>(result, "factors");
  return <Card result={result} card="factors">{() => d ? <>
    <Leads items={[[pts(d.left), `A year the factors do not explain, ${pts(d.low)} to ${pts(d.high)}`, d.low > 0 ? "up" : d.high < 0 ? "down" : undefined], [pts(d.total), "A year above cash"], [pct(d.explained, 0), "Of its moves explained"]]} />
    <div className="rs-scroll"><table className="ch-rows pf-ways"><thead><tr><th scope="col">Factor</th><th scope="col">Exposure</th><th scope="col">Range</th><th scope="col">Return a year</th><th scope="col">Of the risk</th></tr></thead>
      <tbody>{rows.map((r) => <tr key={String(r.driver)} data-idle={Number(r.low) * Number(r.high) <= 0 || undefined}><th scope="row">{String(r.driver)}</th><td>{f2(r.beta)}</td><td>{f2(r.low)} to {f2(r.high)}</td><td data-tone={/[1-9]/.test(pts(r.made)) ? tone(r.made) : undefined}>{pts(r.made)}</td><td>{pct(r.share, 0)}</td></tr>)}</tbody></table></div>
    <Say>{d.low > 0 ? "More than the factors explain." : d.high < 0 ? "Less than the factors explain." : `Not more than chance would show in ${d.years.toFixed(0)} years.`}{d.behind > 10 ? ` The factors end on ${day(d.to)}.` : ""}</Say>
  </> : null}</Card>;
}

export function UntouchedView({ rows, result }: ViewProps) {
  const [o, set] = useOptions("untouched", result), d = found<{ apart: number; apart_today: number; from: string; trades: number }>(result, "untouched");
  return <Card result={result} card="untouched">{() => d ? <>
    <div className="pf-top"><Leads items={[[gained(d.apart), `What ${d.trades === 1 ? "one trade" : `${d.trades} trades`} since ${day(d.from)} ${d.trades === 1 ? "was" : "were"} worth`, tone(d.apart)], [gained(d.apart_today), "Against holding today's mix all along", tone(d.apart_today)]]} /><DatePick label="Left alone from" value={String(o.start ?? "")} empty="Choose a day" onChange={(start) => set({ start })} /></div>
    <TimeSeries data={rows} height={240} format={dollars} directLabels series={[{ key: "value", label: "As you traded", color: "var(--s1)", width: 2 }, { key: "untouched", label: "Left alone", color: "var(--text-3)" }, { key: "today", label: "Today's mix", color: "var(--s2)" }]} />
  </> : null}</Card>;
}

export const FallsView = ({ rows, result, spec, keys }: ViewProps) => <Card result={result} card={keys[0] === "bt_falls" ? "calendar" : "falls"}>{() => rows.length ? <Grid rows={rows} fields={spec?.fields} cols={["peak", { key: "depth", write: (v) => pct(v, 1) }, "trough", { key: "recovered", write: (v) => (v ? day(v) : "Not yet") }, "days", { key: "benchmark", write: (v) => signed(v, 1) }, { key: "caused", wide: true }]} /> : <Say>No falls in this period.</Say>}</Card>;
export function UnderView({ rows, result }: ViewProps) {
  const d = found<{ benchmark: string }>(result, "falls");
  return <Card result={result} card="falls">{() => <TimeSeries data={rows} height={220} format={(v) => pct(v, 0)} limits={[null, 0]} directLabels series={[{ key: "portfolio", label: "Portfolio", color: "var(--down)", kind: "area" }, { key: "benchmark", label: d?.benchmark ?? "Benchmark", color: "var(--text-3)" }]} />}</Card>;
}

export function RollingView({ rows, result, keys }: ViewProps) {
  const bt = keys[0] === "bt_rolling", card = bt ? "calendar" : "rolling", [o, set] = useOptions("rolling", result), d = found<{ what: string; benchmark: string }>(result, card), ratio = d?.what === "sharpe" || d?.what === "beta";
  return <Card result={result} card={card}>{() => <>
    {bt ? null : <Pick label="Show" value={String(o.what)} options={[["return", "Return"], ["volatility", "Volatility"], ["sharpe", "Sharpe"], ["beta", "Beta"]]} onChange={(what) => set({ what })} />}
    <TimeSeries data={rows} height={240} format={ratio ? f2 : (v) => pct(v, 0)} directLabels refLines={[{ y: d?.what === "beta" ? 1 : 0 }]} series={d?.what === "beta" ? TWO("").slice(0, 1) : TWO(d?.benchmark ?? "Benchmark")} />
  </>}</Card>;
}

export function LotsView({ rows, result, spec }: ViewProps) {
  const [o, set] = useOptions("lots", result), d = found<{ held: number; sold: number }>(result, "lots"), sold = o.show === "sold", many = rows.some((r: Row) => r.account);
  return <Card result={result} card="lots">{() => <>
    <div className="pf-top"><Leads items={[[gained(d?.held), "Gain still held", tone(d?.held)], [gained(d?.sold), "Gain taken", tone(d?.sold)]]} /><Pick label="Lots" value={String(o.show)} options={[["held", "Held"], ["sold", "Sold"]]} onChange={(show) => set({ show })} /></div>
    {rows.length ? <Grid rows={rows} fields={spec?.fields} cols={["name", "bought", ...(sold ? ["sold"] : []), "shares", "cost", { key: "price", label: sold ? "Sold at" : "Price" }, { key: "gain", tone: true, write: (v) => gained(v) }, { key: "gain_share", tone: true, write: (v) => signed(v) }, "days", ...(many ? ["account"] : [])]} /> : <Say>{sold ? "Nothing has been sold." : "Nothing is held."}</Say>}
  </>}</Card>;
}
