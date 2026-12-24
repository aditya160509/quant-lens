"use client";

import { useRouter } from "next/navigation";
import { useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import toast from "react-hot-toast";
import { TimeSeries } from "@/charts/TimeSeries";
import { GitCompareArrows as ArrowRightLeft, MoreHorizontal, Star, X, ZoomIn } from "@/kit/icons";
import { isNum } from "@/modules/research/format";
import type { FeatureResult, Row } from "@/modules/research/types";
import { DataTable } from "@/kit/DataTable";
import { studio } from "../../api";
import { Pop } from "../../chart/Pop";
import { middleOf } from "./calc";
import { Fan } from "./Fan";
import { backtest, failed, fmt, groupedStats, indexOf, labelOf, metaOf, paramsOf, paramText, save, signOf, statsOf, SWEEP_SPACE, type Cell, type Space } from "./shared";
import { MAX_COMPARED, pickColour, toggled, useGoal, useMarks, usePicked } from "./state";

/** The statistic every view on the page ranks and colours by. */
export function GoalSelect({ result }: { result: FeatureResult }) {
  const [goal, setGoal] = useGoal(result);
  return <StatSelect label="Rank by" result={result} value={goal} onChange={setGoal} />;
}
export function StatSelect({ label, result, value, onChange }: { label: string; result: FeatureResult; value: string; onChange: (k: string) => void }) {
  return <select className="input" aria-label={label} title={label} value={value} onChange={(e) => onChange(e.target.value)}>{groupedStats(result).map(([g, keys]) => <optgroup key={g} label={g}>{keys.map((k) => <option key={k} value={k}>{labelOf(k, result)}</option>)}</optgroup>)}</select>;
}

export function useBacktest(result: FeatureResult) {
  const router = useRouter();
  return (c: Cell) => { const wait = toast.loading("Starting the backtest"); void backtest(result, paramsOf(result, c)).then((href) => { toast.dismiss(wait); router.push(href); }, (e: Error) => toast.error(e.message, { id: wait })); };
}

const COLUMNS = ["score", "sharpe", "unseen_sharpe", "cagr", "unseen_return", "max_drawdown", "profit_factor", "win_rate", "trades"];
/** What is picked, under whichever view it was picked in: up to four settings line by line, or the middle of a region. */
export function Picked({ result }: { result: FeatureResult }) {
  const [picked, setPicked] = usePicked(result), [goal] = useGoal(result), marks = useMarks(result), run = useBacktest(result), m = metaOf(result), { curves } = indexOf(result);
  const cells = useMemo(() => picked.map((t) => indexOf(result).cells.get(t)).filter((c): c is Cell => !!c), [picked, result]), region = cells.length > MAX_COMPARED;
  const rows = useMemo(() => (region ? [middleOf(cells, metaOf(result).ranges)!] : cells), [cells, region, result]), drawn = rows.filter((c) => curves.has(c.trial as number));
  const data = (m.curve_dates ?? []).map((date, i) => ({ date, ...Object.fromEntries(drawn.map((c) => [`t${c.trial}`, curves.get(c.trial as number)![i]])) }));
  if (!cells.length) return null;
  const has = statsOf(result), columns = [...new Set([goal, ...COLUMNS])].filter((k) => has.includes(k)), scores = cells.map((c) => c[goal]).filter(isNum), show = fmt(goal, result);
  const top = Object.fromEntries(columns.map((k) => { const v = rows.map((c) => c[k]).filter(isNum); return [k, v.length > 1 && k !== "trades" && Math.min(...v) < Math.max(...v) ? (signOf(k, result) > 0 ? Math.max(...v) : Math.min(...v)) : null]; }));
  const zoom = () => {
    const next: Space = Object.fromEntries(m.parameters.map((n) => { const v = cells.map((c) => c[n] as number), step = m.ranges[n][2], pad = step ? 0 : (m.ranges[n][1] - m.ranges[n][0]) / 20; return [n, { on: true, min: Math.min(...v) - pad, max: Math.max(...v) + pad, ...(step ? { step: step > 1 ? Math.max(1, Math.round(step / 2)) : step } : {}) }]; }));
    window.dispatchEvent(new CustomEvent(SWEEP_SPACE, { detail: next })); toast.success("Ranges set to this region. Run the sweep again.");
  };
  return (
    <section className="sw-picked" aria-label="Picked settings">
      <header><h4>{region ? `Middle of ${cells.length.toLocaleString()} settings` : cells.length > 1 ? "Side by side" : "Picked"}</h4>
        {region && scores.length ? <span className="num">{labelOf(goal, result)} {show(Math.min(...scores))} to {show(Math.max(...scores))}</span> : null}
        {cells.length > 1 ? <button type="button" className="btn sm ghost" onClick={zoom}><ZoomIn size={12} />Search here</button> : null}
        <button type="button" className="btn sm ghost icon" aria-label="Clear the selection" title="Clear (Esc)" onClick={() => setPicked([])}><X size={12} /></button></header>
      {region ? <Fan result={result} trials={picked} mark={rows} height={200} /> : drawn.length ? <TimeSeries data={data} height={200} legend={false} series={drawn.map((c) => ({ key: `t${c.trial}`, label: paramText(paramsOf(result, c)), color: pickColour(picked, c.trial as number), width: 2 }))} refLines={[{ y: 1 }]} markers={m.unseen_from ? [{ date: m.unseen_from, label: "Unseen from here", color: "var(--text-3)" }] : undefined} format={(v) => `${v.toFixed(2)}x`} /> : null}
      <div className="rs-scroll"><table className="sw-side"><thead><tr><th scope="col">Setting</th>{columns.map((k) => <th key={k} scope="col">{labelOf(k, result)}</th>)}<th /></tr></thead>
        <tbody>{rows.map((c) => { const t = c.trial as number, star = marks.of(c).star === true; return (
          <tr key={t}><th scope="row" className="num"><i style={{ background: pickColour(picked, t) }} />{paramText(paramsOf(result, c))}</th>
            {columns.map((k) => <td key={k} className="num" data-top={(top[k] !== null && c[k] === top[k]) || undefined}>{isNum(c[k]) ? fmt(k, result)(c[k]) : "–"}</td>)}
            <td><button type="button" className="btn sm" onClick={() => run(c)}>Backtest</button>
              <Pop label={`More for ${paramText(paramsOf(result, c))}`} icon={<MoreHorizontal size={14} />} end bare>
                {m.strategy?.id && !failed(c) ? <button type="button" role="menuitem" onClick={() => void save(result, paramsOf(result, c))}>Save to strategy</button> : null}
                <button type="button" role="menuitem" onClick={() => marks.set(c, { star: !star })}>{star ? "Remove star" : "Star"}</button>
                {region ? null : <button type="button" role="menuitem" onClick={() => setPicked(toggled(picked, t))}>Take out</button>}
              </Pop></td></tr>); })}</tbody></table></div>
      {rows.length === 2 && !region && !m.source && !rows.some(failed) ? <TradesApart key={picked.join()} result={result} a={rows[0]} b={rows[1]} colours={[pickColour(picked, picked[0]), pickColour(picked, picked[1])]} /> : null}
    </section>
  );
}

type Differing = { same: number; a: { trades: number; pnl: number }; b: { trades: number; pnl: number }; rows: (Row & { in: "a" | "b" })[] };
/** Two settings run again through the engine, and the trades only one of them made. */
function TradesApart({ result, a, b, colours }: { result: FeatureResult; a: Cell; b: Cell; colours: [string, string] }) {
  const job = metaOf(result).run?.id, sides = [a, b].map((c) => paramsOf(result, c)), names = sides.map((p, i) => paramText(Object.fromEntries(Object.entries(p).filter(([k, v]) => sides[1 - i][k] !== v)))), [on, setOn] = useState(false);
  const q = useQuery({ queryKey: ["studio", "trades-apart", job, a.trial, b.trial], enabled: on, staleTime: Infinity, retry: false, queryFn: () => studio<Differing>("POST", `/sweeps/${job}/trades`, { a: sides[0], b: sides[1] }) });
  const rows = useMemo(() => (q.data?.rows ?? []).map(({ in: only, ...r }) => ({ only: names[only === "a" ? 0 : 1], ...r })), [q.data]); // eslint-disable-line react-hooks/exhaustive-deps
  if (!on || q.isLoading) return <button type="button" className="btn sm ghost sw-apart" disabled={on} onClick={() => setOn(true)}><ArrowRightLeft size={12} />{on ? "Running both" : "Trades that differ"}</button>;
  if (q.error || !q.data) return <p className="bd-find error" role="alert">{(q.error as Error).message}</p>;
  const d = q.data, money = (v: number) => `${v < 0 ? "-" : ""}$${Math.abs(Math.round(v)).toLocaleString()}`;
  return <div className="rs"><p className="sw-foot num"><span>{d.same.toLocaleString()} trades are the same</span>{([d.a, d.b]).map((x, i) => <span key={i}><i data-key="dot" style={{ background: colours[i] }} />{x.trades.toLocaleString()} only with {names[i]}, {money(x.pnl)}</span>)}</p>{rows.length ? <DataTable rows={rows} opts={{ maxHeight: 280, max: 400, viewKey: "studio-trades-apart" }} /> : null}</div>;
}

export function StarButton({ result, cell }: { result: FeatureResult; cell: Cell }) {
  const marks = useMarks(result), on = marks.of(cell).star === true;
  return <button type="button" className="sw-star" aria-pressed={on} aria-label={`Star ${paramText(paramsOf(result, cell))}`} onClick={() => marks.set(cell, { star: !on })}><Star size={14} weight={on ? "fill" : "regular"} /></button>;
}
