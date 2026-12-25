"use client";

import { useQuery } from "@tanstack/react-query";
import { useMemo, useRef, useState } from "react";
import { Bars } from "@/charts/Bars";
import { TimeSeries } from "@/charts/TimeSeries";
import { XYPlot } from "@/charts/XYPlot";
import { DatePick } from "@/kit/DatePick";
import { Pencil, X } from "@/kit/icons";
import { Th, useSort } from "@/kit/useSort";
import { isNum, pct } from "@/modules/research/format";
import type { ViewProps } from "@/modules/research/outputs/types";
import { Segmented } from "@/workspace/ui";
import { studio } from "../../api";
import { usePublish } from "./card";
import { Dial, Panel, Setups, useAsk, useKept, useKeptLists } from "./ask";
import { f2, payloadOf, vmeta, whole, type Row } from "./shared";
import "../run/run.css";
import "../sweep/choice.css";
import "./validate.css";

const times = (v: number) => `${Number(v.toFixed(2))}×`;
const chance = (v: number) => (v > 0 && v < 0.01 ? "under 1%" : v > 0.99 && v < 1 ? "over 99%" : pct(v, 0));

type Horizon = { years: number; fall_10: number; fall_20: number; fall_30: number; fall_50: number; loss: number; median: number };
type MoneyAnswer = { size: number; capital: number; needed: number | null; chance_as_tested: number; as_tested: Horizon[]; at_size: Horizon[]; curve: { size: number; chance: number }[]; one_share_each: number | null; positions: number; paths: Row[]; paths_size: number };
/** The size that keeps a fall unlikely, and the money it takes to hold the tested positions at that size. */
export function Money({ result, chart }: ViewProps) {
  const [o, set, reset] = useKept("money", { fall: 0.2, chance: 0.05, years: 3, kept: 1 }), q = useAsk<MoneyAnswer>("money", result, o), r = q.data;
  usePublish(result, useMemo(() => (r ? { money: r.curve, money_paths: r.paths, money_years: [...r.as_tested.map((h) => ({ ...h, size: "As tested" })), ...r.at_size.map((h) => ({ ...h, size: times(r.size) }))] } : null), [r]));
  return (
    <Panel chart={chart} busy={q.isFetching} error={r ? null : q.error} dials={<>
      <Dial label="Deepest fall I accept" value={o.fall} min={2} max={80} step={1} times={100} unit="%" onChange={(fall) => set({ fall })} />
      <Dial label="Chance I accept" value={o.chance} min={0.5} max={30} step={0.5} times={100} unit="%" onChange={(v) => set({ chance: v })} />
      <Dial label="Over" value={o.years} min={1} max={10} step={1} unit="years" onChange={(v) => set({ years: Math.round(v) })} />
      <Dial label="Live earns, of the test" value={o.kept} min={0} max={100} step={5} times={100} unit="%" onChange={(kept) => set({ kept })} />
      {reset ? <button type="button" className="btn sm ghost" onClick={reset}>Reset</button> : null}</>}>
      {!r ? <span className="bd-meta">Working it out</span> : <>
        <div className="tr-lead"><div><b className="num">{r.size > 0 ? times(r.size) : "None"}</b><span>the tested size</span></div>
          {r.needed ? <div><b className="num">{whole(r.needed)}</b><span>to hold what {whole(r.capital)} held</span></div> : null}
          {r.one_share_each ? <div><b className="num">{whole(r.one_share_each)}</b><span>for one share of {r.positions === 1 ? "a position" : `${r.positions} positions`}</span></div> : null}</div>
        <div className="ch-split"><XYPlot points={[]} lines={[{ points: r.curve.map((c) => ({ x: c.size, y: c.chance })), label: "Chance", color: "var(--accent)" }]} refX={[{ x: r.size, label: times(r.size) }]} refY={[{ y: o.chance }]} xLabel="Size" yLabel={`Falls ${pct(o.fall, 0)} within ${o.years} years`} height={220} formatX={times} formatY={(v) => pct(v, 0)} />
          <XYPlot points={[]} logY band={r.paths.map((p) => ({ x: (p.day as number) / 252, lo: p.p5 as number, hi: p.p95 as number }))} lines={[{ label: "Middle", color: "var(--accent)", points: r.paths.map((p) => ({ x: (p.day as number) / 252, y: p.p50 as number })) }]} refY={[{ y: 1, color: "var(--line-3)" }, { y: 1 - o.fall, label: `Down ${pct(o.fall, 0)}` }]} xLabel="Years" yLabel={`Nine paths in ten at ${times(r.paths_size)}`} height={220} formatX={(v) => String(Number(v.toFixed(1)))} formatY={(v) => `${v.toFixed(2)}×`} /></div>
          <div className="rs-scroll"><table className="ch-rows"><thead><tr><th scope="col">At {times(r.size)}</th><th scope="col">Falls 20%</th><th scope="col">Falls 30%</th><th scope="col">Ends down</th><th scope="col">Middle</th></tr></thead>
            {([["", r.at_size], ["As tested", r.as_tested]] as const).map(([label, rows]) => rows.length ? <tbody key={label}>{label ? <tr className="va-group"><th scope="rowgroup" colSpan={5}>{label}</th></tr> : null}{rows.filter((h) => [1, 3, 5].includes(h.years) || h.years === o.years).map((h) => <tr key={h.years}><th scope="row">{h.years === 1 ? "1 year" : `${h.years} years`}</th><td>{chance(h.fall_20)}</td><td>{chance(h.fall_30)}</td><td>{chance(h.loss)}</td><td data-tone={h.median < 0 ? "down" : undefined}>{pct(h.median, 0)}</td></tr>)}</tbody> : null)}</table></div></>}
    </Panel>
  );
}

type Design = { gap: number; slide: number; volatility: number; together: number; days: number; who: string; when: string; path?: number[] };
type Hit = { on: string; during: number; was: number; worst: number; days_back: number | null; max_drawdown: number; base_drawdown: number; total_return: number; base_return: number };
const CALM: Design = { gap: 0, slide: 0, volatility: 1, together: 0, days: 20, who: "all", when: "most" };
const SHOCKS: Record<string, Partial<Design>> = { "Crash": { gap: -0.2, volatility: 2, together: 1, days: 10 }, "Slow bear": { slide: -0.4, volatility: 1.3, days: 250 }, "Whipsaw": { volatility: 4, days: 40 }, "Largest holding fails": { gap: -0.6, days: 1, who: "largest" } };
const same = (a: Design, b: Partial<Design>) => (Object.keys(CALM) as (keyof Design)[]).every((k) => k === "when" || a[k] === ({ ...CALM, ...b })[k]);
/** A stretch of prices the reader draws up, put into the tested history on a day of their choosing. */
export function Shock({ result, chart }: ViewProps) {
  const [d, set] = useKept<Design>("shock", { ...CALM, ...SHOCKS.Crash }), lists = useKeptLists(), mine = lists.data?.shocks ?? [], q = useAsk<{ rows: Hit[]; line: Row[]; worst: Hit }>("shock", result, d), r = q.data, w = r?.worst, dated = !["most", "best", "anywhere"].includes(d.when), [from, to] = vmeta(result).period;
  usePublish(result, useMemo(() => (r ? { shock: r.line, shock_dates: r.rows } : null), [r]));
  const pick = (name: string) => { const s = SHOCKS[name] ?? mine.find((m) => m.name === name); if (s) { const { name: _n, ...rest } = s as Partial<Design> & { name?: string }; void _n; set({ ...CALM, path: undefined, ...rest }); } };
  return (
    <div className="rs">
      <Setups ready={Object.keys(SHOCKS)} mine={mine.map((m) => m.name)} on={Object.keys(SHOCKS).find((n) => same(d, SHOCKS[n])) ?? mine.find((m) => same(d, m as Partial<Design>))?.name} onPick={pick} onReset={null} keepLabel="Use in every validation" onKeep={(name) => void lists.keep("shocks", { name, ...d }, "Every validation will run it")} onForget={(name) => void lists.forget("shocks", name)} />
      <Panel chart={chart} busy={q.isFetching} error={q.error} dials={<>
        <Draw path={d.path} days={d.days} onChange={(path) => set({ path })} />
        {d.path ? null : <><Dial label="Opens with a jump of" value={d.gap} min={-80} max={50} step={1} times={100} unit="%" onChange={(gap) => set({ gap })} />
        <Dial label="Then drifts by" value={d.slide} min={-80} max={100} step={1} times={100} unit="%" onChange={(slide) => set({ slide })} />
        <Dial label="Daily moves" value={d.volatility} min={0} max={8} step={0.1} unit="×" onChange={(volatility) => set({ volatility })} />
        <Dial label="Names move as one" value={d.together} min={0} max={100} step={5} times={100} unit="%" onChange={(together) => set({ together })} />
        <Dial label="Lasts" value={d.days} min={1} max={500} step={1} unit="days" onChange={(days) => set({ days: Math.round(days) })} /></>}
        <label className="tr-pick">Hits<select className="input sm" value={d.who} onChange={(e) => set({ who: e.target.value })}><option value="all">Every name</option><option value="largest">The largest holding</option></select></label>
        <label className="tr-pick">When<select className="input sm" value={dated ? "date" : d.when} onChange={(e) => set({ when: e.target.value === "date" ? from : e.target.value })}><option value="most">It held the most</option><option value="best">After its best run</option><option value="anywhere">24 dates, worst shown</option><option value="date">On a date</option></select></label>
        {dated ? <label className="tr-pick">Date<DatePick sm label="Date" empty={null} min={from} max={to} value={d.when} onChange={(when) => set({ when })} /></label> : null}</>}>
        {!r || !w ? <span className="bd-meta">Working it out</span> : <>
          <div className="ch-split va-even">{([["Prices", "price", "price_tested"], ["Account", "shocked", "tested"]] as const).map(([name, a, b]) => <section key={name} className="rs va-part"><h4>{name}</h4><TimeSeries data={r.line} height={220} markers={[{ date: w.on, label: "Shock" }]} series={[{ key: a, label: "With the shock", color: "var(--accent)", width: 2.2 }, { key: b, label: "As tested", color: "var(--text-4)", width: 1.4 }]} format={(v) => `${v.toFixed(2)}×`} /></section>)}</div>
          <dl className="rs-tiles"><div><dt>Deepest loss</dt><dd className="num" data-tone={w.worst < 0 ? "down" : undefined}>{pct(w.worst, 1)}</dd></div><div><dt>Over the shock</dt><dd className="num">{pct(w.during, 1)}</dd></div><div><dt>Same days, as tested</dt><dd className="num">{pct(w.was, 1)}</dd></div><div><dt>Won back in</dt><dd className="num">{w.days_back === null ? "Never" : w.worst >= 0 ? "–" : `${w.days_back} days`}</dd></div>
            {r.rows.length > 1 ? <div><dt>Middle of 24 dates</dt><dd className="num">{pct([...r.rows].sort((a, b) => a.worst - b.worst)[r.rows.length >> 1].worst, 1)}</dd></div> : <div><dt>Return, whole period</dt><dd className="num">{pct(w.total_return, 0)}</dd></div>}</dl></>}
      </Panel></div>
  );
}

/** Prices drawn by hand, as a level against the day before. Each column is a stretch of the days chosen. */
function Draw({ path, days, onChange }: { path?: number[]; days: number; onChange: (path: number[] | undefined) => void }) {
  const box = useRef<SVGSVGElement>(null), last = useRef<number | null>(null), n = path?.length ?? Math.max(5, Math.min(120, days)), W = 280, H = 120, LO = 0.3, HI = 1.5, x = (i: number) => ((i + 0.5) / n) * W, y = (v: number) => H - ((Math.min(HI, Math.max(LO, v)) - LO) / (HI - LO)) * H;
  if (!path) return <button type="button" className="btn sm ghost" style={{ justifySelf: "start" }} onClick={() => onChange(Array.from({ length: n }, (_, i) => Number((1 - 0.2 * Math.min(1, (i + 1) / Math.max(1, n * 0.4))).toFixed(3))))}><Pencil size={13} />Draw it</button>;
  const at = (e: { clientX: number; clientY: number }) => {
    const r = box.current!.getBoundingClientRect(), i = Math.min(n - 1, Math.max(0, Math.floor(((e.clientX - r.left) / r.width) * n))), v = Number((LO + (1 - Math.min(1, Math.max(0, (e.clientY - r.top) / r.height))) * (HI - LO)).toFixed(3)), from = last.current ?? i, next = [...path];
    for (let k = Math.min(from, i); k <= Math.max(from, i); k++) next[k] = i === from ? v : Number((path[from] + ((v - path[from]) * (k - from)) / (i - from)).toFixed(3));
    last.current = i; onChange(next);
  };
  const nudge = (i: number, by: number) => onChange(path.map((v, k) => (k === i ? Number(Math.min(HI, Math.max(LO, v + by)).toFixed(3)) : v)));
  return (
    <div className="tr-draw">
      <svg ref={box} viewBox={`0 0 ${W} ${H}`} preserveAspectRatio="none" role="slider" tabIndex={0} aria-label="Prices during the shock, drawn; arrow keys move the last day" aria-valuemin={30} aria-valuemax={150} aria-valuenow={Math.round(path[n - 1] * 100)} onKeyDown={(e) => { const by = e.key === "ArrowUp" ? 0.02 : e.key === "ArrowDown" ? -0.02 : 0; if (by) { e.preventDefault(); nudge(n - 1, by); } }}
        onPointerDown={(e) => { last.current = null; e.currentTarget.setPointerCapture(e.pointerId); at(e); }} onPointerMove={(e) => { if (e.buttons) at(e); }} onPointerUp={() => { last.current = null; }}>
        <line x1={0} x2={W} y1={y(1)} y2={y(1)} stroke="var(--line-3)" vectorEffect="non-scaling-stroke" /><path d={`M0,${y(1)}L${path.map((v, i) => `${x(i)},${y(v)}`).join("L")}`} fill="none" stroke="var(--accent)" strokeWidth={2} vectorEffect="non-scaling-stroke" strokeLinejoin="round" /></svg>
      <div><label className="rs-field">Days<input className="input sm num" type="number" min={2} max={250} value={n} onChange={(e) => { const m = Math.min(250, Math.max(2, Math.round(Number(e.target.value)) || 2)); onChange(Array.from({ length: m }, (_, i) => path[Math.min(n - 1, Math.floor((i / m) * n))])); }} /></label><span className="num">Ends at {pct(path[n - 1] - 1, 0)}</span><button type="button" className="btn sm ghost" onClick={() => onChange(undefined)}>Use sliders</button></div>
    </div>
  );
}

type Rules = { target: number; target2: number; daily: number; total: number; trailing: string; days: number; min_days: number; best_day: number; fee: number; account: number; split: number; pay_every: number; size: number };
type Passed = { pass: number; payout: number; net: number | null; days: number | null; lost: number | null; paid: number | null };
type ChallengeAnswer = Passed & { starts: number; ends: { outcome: string; share: number }[]; by_size: (Passed & { size: number })[]; best_size: number; days_taken: number[] | null; when: { date: string; outcome: number }[]; separate: number; tried: { attempt: number; day: number; balance: number; outcome: string }[]; lines: { target: number; loss: number }; worst_day: number };
const FIRM: Rules = { target: 0.08, target2: 0, daily: 0.05, total: 0.1, trailing: "no", days: 0, min_days: 5, best_day: 0, fee: 500, account: 100_000, split: 0.8, pay_every: 21, size: 1 };
const FIRMS: Record<string, Partial<Rules>> = { "One step": {}, "Two steps": { target2: 0.05 }, "Trailing loss": { target: 0.06, daily: 0, total: 0.04, trailing: "until start", best_day: 0.5, fee: 150 } };
const ENDS = ["Passed", "Daily loss", "Total loss", "Out of time", "Still going"];
const sameRules = (a: Rules, b: Partial<Rules>) => (Object.keys(FIRM) as (keyof Rules)[]).every((k) => k === "size" || a[k] === { ...FIRM, ...b }[k]);
/** A funded-account challenge from every start date, then a year of the account it wins. */
export function Challenge({ result, chart }: ViewProps) {
  const [c, set] = useKept<Rules>("challenge", FIRM), [o, setO] = useKept("challenge-how", { kept: 1, past: "real" }), lists = useKeptLists(), mine = lists.data?.challenges ?? [], q = useAsk<ChallengeAnswer>("challenge", result, { rules: c, ...o }), r = q.data;
  usePublish(result, useMemo(() => (r ? { challenge: r.by_size, challenge_ends: r.ends, challenge_paths: r.tried.map((t) => ({ ...t, attempt: String(t.attempt) })) } : null), [r]));
  const tries = useMemo(() => { const by = new Map<number, ChallengeAnswer["tried"]>(); for (const t of r?.tried ?? []) by.set(t.attempt, [...(by.get(t.attempt) ?? []), t]); return [...by.values()]; }, [r]);
  const pick = (name: string) => { const s = FIRMS[name] ?? mine.find((m) => m.name === name)?.rules; if (s) set({ ...FIRM, ...(s as Partial<Rules>), size: c.size }); };
  return (
    <div className="rs">
      <Setups ready={Object.keys(FIRMS)} mine={mine.map((m) => m.name)} on={Object.keys(FIRMS).find((n) => sameRules(c, FIRMS[n])) ?? mine.find((m) => sameRules(c, m.rules as Partial<Rules>))?.name} onPick={pick} onReset={null} keepLabel="Keep these rules" onKeep={(name) => void lists.keep("challenges", { name, rules: c })} onForget={(name) => void lists.forget("challenges", name)} />
      <Panel chart={chart} busy={q.isFetching} error={q.error} dials={<>
        <Dial label="Size" value={c.size} min={0.1} max={8} step={0.05} unit="×" onChange={(size) => set({ size })} />
        <Dial label="Target" value={c.target} min={1} max={30} step={0.5} times={100} unit="%" onChange={(target) => set({ target })} />
        <Dial label="Most lost in a day" value={c.daily} min={0} max={15} step={0.5} times={100} unit="%" onChange={(daily) => set({ daily })} />
        <Dial label="Most lost in all" value={c.total} min={1} max={30} step={0.5} times={100} unit="%" onChange={(total) => set({ total })} />
        <label className="tr-pick">The loss line<select className="input sm" value={c.trailing} onChange={(e) => set({ trailing: e.target.value })}><option value="no">Stays put</option><option value="until start">Rises to the start</option><option value="yes">Follows the best</option></select></label>
        <details className="tr-more"><summary>More rules</summary><div>
          <Dial label="Second target" value={c.target2} min={0} max={30} step={0.5} times={100} unit="%" onChange={(target2) => set({ target2 })} />
          <Dial label="Days allowed" value={c.days} min={0} max={252} step={1} onChange={(v) => set({ days: Math.round(v) })} />
          <Dial label="Days at least" value={c.min_days} min={0} max={60} step={1} onChange={(v) => set({ min_days: Math.round(v) })} />
          <Dial label="Best day at most" value={c.best_day} min={0} max={100} step={5} times={100} unit="%" onChange={(best_day) => set({ best_day })} />
          <Dial label="Kept by you" value={c.split} min={0} max={100} step={5} times={100} unit="%" onChange={(split) => set({ split })} />
          <Dial label="Paid out every" value={c.pay_every} min={1} max={63} step={1} unit="days" onChange={(v) => set({ pay_every: Math.round(v) })} />
          <Dial label="Fee" value={c.fee} min={0} max={3000} step={10} onChange={(fee) => set({ fee })} />
          <Dial label="Account" value={c.account} min={5000} max={500_000} step={5000} onChange={(account) => set({ account })} />
          <Dial label="Live earns, of the test" value={o.kept} min={0} max={100} step={5} times={100} unit="%" onChange={(kept) => setO({ kept })} />
          <label className="tr-pick">Past<select className="input sm" value={o.past} onChange={(e) => setO({ past: e.target.value })}><option value="real">As it happened</option><option value="redrawn">40 years redrawn</option></select></label></div></details></>}>
        {!r ? <span className="bd-meta">Working it out</span> : <>
          <div className="tr-lead"><div><b className="num">{chance(r.pass)}</b><span>pass</span></div><div><b className="num">{chance(r.payout)}</b><span>get a payout</span></div><div><b className="num" data-tone={isNum(r.net) ? (r.net > 0 ? "up" : "down") : undefined}>{isNum(r.net) ? whole(r.net) : "–"}</b><span>a try, after the fee</span></div><div><b className="num">{r.days === null ? "–" : whole(r.days)}</b><span>days to pass</span></div></div>
          {tries.length ? <XYPlot points={[]} height={230} lines={tries.map((t) => ({ label: t[0].outcome, muted: true, width: 1.3, color: t[0].outcome === "Passed" ? "var(--up)" : t[0].outcome === "Out of time" ? "var(--warn)" : "var(--down)", points: t.map((p) => ({ x: p.day, y: p.balance })) }))} refY={[{ y: r.lines.target, label: "Target", color: "var(--up)" }, ...(c.trailing === "no" ? [{ y: r.lines.loss, label: "Loss line", color: "var(--down)" }] : [])]} xLabel="Days" yLabel={`${tries.length} tries, first step`} formatX={(v) => String(Math.round(v))} formatY={(v) => pct(v, 0)} /> : null}
          <div className="ch-split"><div className="rs"><Bars bars={r.by_size.map((s) => ({ label: times(s.size), value: s.net ?? 0, color: s.size === Number(c.size.toFixed(2)) ? "var(--accent)" : "var(--text-4)", detail: [["Pass", chance(s.pass)], ["Payout", chance(s.payout)]] }))} format={whole} signed={false} yLabel="Money a try, by size" height={210} />
              {r.best_size !== Number(c.size.toFixed(2)) ? <button type="button" className="btn sm ghost" style={{ justifySelf: "start" }} onClick={() => set({ size: r.best_size })}>Use {times(r.best_size)}</button> : null}</div>
            <table className="ch-rows"><thead><tr><th scope="col">How it ends</th><th scope="col">Share</th><th /></tr></thead><tbody>{r.ends.map((e) => <tr key={e.outcome}><th scope="row">{e.outcome}</th><td>{chance(e.share)}</td><td className="tr-share"><i data-end={ENDS.indexOf(e.outcome)} style={{ width: `${e.share * 100}%` }} /></td></tr>)}
              {r.lost !== null ? <tr><th scope="row">Funded account lost in a year</th><td>{chance(r.lost)}</td><td className="tr-share"><i data-end={2} style={{ width: `${r.lost * 100}%` }} /></td></tr> : null}</tbody></table></div>
          {r.when.length ? <div className="tr-dates"><div className="tr-when" role="img" aria-label="How a try from each start date ends">{r.when.map((w) => <i key={w.date} data-end={w.outcome} title={`${w.date}: ${ENDS[w.outcome]}`} />)}</div><span>{r.when[0].date.slice(0, 4)}</span><span>{r.when[r.when.length - 1].date.slice(0, 4)}</span></div> : null}
          </>}
      </Panel></div>
  );
}

type Market = { name: string; symbols: string[] };
type MarketRow = { name: string; names: number; reason?: string; trades?: number; sharpe?: number; skill?: number; p?: number; total_return?: number; max_drawdown?: number };
const NO_MARKETS: MarketRow[] = [];
/** The rule unchanged on names of the reader's choosing. */
export function Markets({ result, chart }: ViewProps) {
  const lists = useKeptLists(), mine = lists.data?.markets ?? [], [off, setOff] = useKept<Record<string, boolean>>("markets", {}), [typed, setTyped] = useState(""), [view, setView] = useState<"markets" | "names">("markets"), [one, setOne] = useState<string | null>(null);
  const ready = useQuery({ queryKey: ["studio", "places", vmeta(result).run?.id], staleTime: Infinity, queryFn: () => studio<Market[]>("POST", "/validation/places", { payload: payloadOf(result) }) }).data ?? [];
  const all: Market[] = [...ready, ...mine], used = all.filter((m) => !off[m.name]).slice(0, 12), name = one && all.some((m) => m.name === one) ? one : all[0]?.name, chosen = view === "names" ? all.filter((m) => m.name === name) : used;
  const q = useAsk<{ rows: MarketRow[]; alone: { symbol: string; sharpe: number; skill: number }[] }>("markets", result, { markets: chosen.map(({ name: n, symbols }) => ({ name: n, symbols })), each: view === "names" }, chosen.length > 0), r = q.data;
  usePublish(result, useMemo(() => (r ? { markets: r.rows.map(({ name: n, names, trades, skill, sharpe, total_return, max_drawdown, p }) => ({ name: n, names, trades, skill, sharpe, total_return, max_drawdown, p })), ...(r.alone.length ? { market_names: r.alone } : {}) } : null), [r]));
  const [sorted, sort] = useSort(r?.rows ?? NO_MARKETS, { name: (m) => m.name, names: (m) => m.names, trades: (m) => m.trades, skill: (m) => m.skill, sharpe: (m) => m.sharpe, total_return: (m) => m.total_return, max_drawdown: (m) => m.max_drawdown });
  const add = () => { const symbols = typed.toUpperCase().split(/[\s,;]+/).filter(Boolean); if (!symbols.length) return; void lists.keep("markets", { name: symbols.length > 3 ? `${symbols.slice(0, 2).join(", ")} and ${symbols.length - 2} more` : symbols.join(", "), symbols }, "Every validation will test it"); setTyped(""); };
  return (
    <div className="rs">
      <div className="rs-bar"><Segmented label="Show" value={view} onChange={(v) => setView(v as "markets" | "names")} options={[{ value: "markets", label: "Markets" }, { value: "names", label: "Each name alone" }]} />
        {view === "names" ? <select className="input sm" aria-label="Market" value={name} onChange={(e) => setOne(e.target.value)}>{all.map((m) => <option key={m.name}>{m.name}</option>)}</select> : null}
        <form className="tr-name" onSubmit={(e) => { e.preventDefault(); add(); }}><input className="input sm" aria-label="Symbols" placeholder="Symbols: QQQ, DIA, IWM" value={typed} onChange={(e) => setTyped(e.target.value)} /><button className="btn sm" disabled={!typed.trim()}>Add</button></form></div>
      {view === "markets" ? <div className="tr-setups">{all.map((m) => <span key={m.name} className="tr-chip" data-on={!off[m.name] || undefined}><button type="button" aria-pressed={!off[m.name]} title={m.symbols.slice(0, 30).join(", ")} onClick={() => setOff({ [m.name]: !off[m.name] })}>{m.name}</button>{mine.some((x) => x.name === m.name) ? <button type="button" aria-label={`Remove ${m.name}`} onClick={() => void lists.forget("markets", m.name)}><X size={11} /></button> : null}</span>)}</div> : null}
      {chart ?? (q.error ? <p className="bd-find error" role="alert">{q.error.message}</p> : !chosen.length ? <span className="bd-meta">Add symbols to test on them</span> : !r ? <span className="bd-meta">Working it out</span>
        : view === "names" ? (r.alone.length ? <div aria-busy={q.isFetching || undefined} className="rs"><p className="ch-say va-say">Skill on {r.alone.filter((a) => a.skill > 0).length} of {r.alone.length} names</p><Bars bars={r.alone.map((a) => ({ label: a.symbol, value: a.skill, detail: [["Sharpe", f2(a.sharpe)]] }))} format={f2} height={230} yLabel="Skill Sharpe" hideLabels={r.alone.length > 24} /></div> : <span className="bd-meta">It never traded there</span>)
          : <div className="rs-scroll" aria-busy={q.isFetching || undefined}><table className="ch-rows"><thead><tr><Th s={sort} k="name">Market</Th><Th s={sort} k="names">Names</Th><Th s={sort} k="trades">Trades</Th><Th s={sort} k="skill">Skill</Th><Th s={sort} k="sharpe">Sharpe</Th><Th s={sort} k="total_return">Return</Th><Th s={sort} k="max_drawdown">Worst fall</Th></tr></thead><tbody>{sorted.map((m) => <tr key={m.name} data-on={m === r.rows[0] || undefined}><th scope="row">{m.name}</th><td>{m.names}</td>{m.reason ? <td colSpan={5} className="ch-set">{m.reason}</td> : <><td>{m.trades}</td><td data-tone={(m.skill ?? 0) > 0 ? "up" : "down"} title={`Chance it is luck ${pct(m.p ?? 1, 0)}`}>{f2(m.skill)}</td><td>{f2(m.sharpe)}</td><td>{pct(m.total_return, 0)}</td><td>{pct(m.max_drawdown, 0)}</td></>}</tr>)}</tbody></table></div>)}
    </div>
  );
}
