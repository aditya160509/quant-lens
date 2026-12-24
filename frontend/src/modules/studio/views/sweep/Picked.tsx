"use client";

import { useRouter } from "next/navigation";
import { useMemo } from "react";
import toast from "react-hot-toast";
import { TimeSeries } from "@/charts/TimeSeries";
import { MoreHorizontal, Star, X, ZoomIn } from "@/kit/icons";
import { isNum } from "@/modules/research/format";
import type { FeatureResult } from "@/modules/research/types";
import { Pop } from "../../chart/Pop";
import { middleOf } from "./calc";
import { Fan } from "./Fan";
import { backtest, fmt, groupedStats, indexOf, labelOf, metaOf, paramsOf, paramText, save, signOf, statsOf, SWEEP_SPACE, type Cell, type Space } from "./shared";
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
                {m.strategy?.id ? <button type="button" role="menuitem" onClick={() => void save(result, paramsOf(result, c))}>Save to strategy</button> : null}
                <button type="button" role="menuitem" onClick={() => marks.set(c, { star: !star })}>{star ? "Remove star" : "Star"}</button>
                {region ? null : <button type="button" role="menuitem" onClick={() => setPicked(toggled(picked, t))}>Take out</button>}
              </Pop></td></tr>); })}</tbody></table></div>
    </section>
  );
}

export function StarButton({ result, cell }: { result: FeatureResult; cell: Cell }) {
  const marks = useMarks(result), on = marks.of(cell).star === true;
  return <button type="button" className="sw-star" aria-pressed={on} aria-label={`Star ${paramText(paramsOf(result, cell))}`} onClick={() => marks.set(cell, { star: !on })}><Star size={14} weight={on ? "fill" : "regular"} /></button>;
}
