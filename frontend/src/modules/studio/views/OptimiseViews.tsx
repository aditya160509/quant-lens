"use client";

import Link from "next/link";
import { useEffect, useMemo, useState } from "react";
import { Bars } from "@/charts/Bars";
import { Distribution } from "@/charts/Distribution";
import { TimeSeries } from "@/charts/TimeSeries";
import { DataTable } from "@/kit/DataTable";
import { Play, Save, SlidersHorizontal } from "@/kit/icons";
import { useTableViews } from "@/kit/tableView";
import { isNum, pct } from "@/modules/research/format";
import type { ViewProps } from "@/modules/research/outputs/types";
import type { Row } from "@/modules/research/types";
import { Segmented } from "@/workspace/ui";
import { Pop } from "../chart/Pop";
import { Skipped } from "./BacktestViews";
import { bandOf, frontOf, rowFilter, sameTrades, tenths } from "./sweep/calc";
import { Curve } from "./sweep/Curve";
import { Dots } from "./sweep/Dots";
import { Fan } from "./sweep/Fan";
import { Peek, usePeeking } from "./sweep/Peek";
import { GoalSelect, Picked, StarButton, StatSelect, useBacktest } from "./sweep/Picked";
import { cellsOf, chosenOf, fmt, indexOf, labelOf, metaOf, minusOf, paramText, presentOf, save, signOf, statOf, statsOf, type Cell } from "./sweep/shared";
import { settingKey, useGoal, useMarks, usePicked, usePrefs, type Mark, type Prefs } from "./sweep/state";
import "./run/run.css";
import "./sweep/sweep.css";

export { ParallelLines } from "./sweep/Lines";
export { ParamMap } from "./sweep/Map";

const f2 = (v: number) => v.toFixed(2);

/** The answer: the setting to use, how it scored where the search looked and where it did not, and what the search cost. */
export function SweepAnswer({ result }: ViewProps) {
  const run = useBacktest(result), m = metaOf(result), p = m.plateau, cells = cellsOf(result), use = p.status === "plateau" ? p.centre : p.best;
  const cell = use ? cells.find((c) => m.parameters.every((n) => c[n] === use[n])) : undefined;
  if (!use || !cell) return <Skipped reason={p.reason ?? "no setting has a result"} />;
  const label = m.objective_label, tile = (l: string, v: string, title?: string, tone?: "up" | "down" | null) => <div key={l} title={title}><dt>{l}</dt><dd className="num" data-tone={tone ?? undefined}>{v}</dd></div>;
  const num = (v: unknown, f: (x: number) => string) => (isNum(v) ? f(v) : "–"), held = isNum(cell.unseen_sharpe) ? cell.unseen_sharpe > 0 : null;
  return (
    <div className="rs">
      <div className="rs-bar"><b className="sw-pick num">{paramText(use)}</b><button type="button" className="btn sm" onClick={() => run(cell)}><Play size={12} />Backtest</button>{m.strategy?.id ? <button type="button" className="btn sm ghost" onClick={() => void save(result, use)}><Save size={12} />Save to strategy</button> : null}
        {m.strategy?.id ? <Link className="btn sm ghost" href="/studio/validate">Validate</Link> : null}
        <span className="rs-dates num">{m.cells.toLocaleString()} settings in {m.seconds < 1 ? "under a second" : `${m.seconds.toFixed(0)} s`}{m.stopped_early ? `, stopped: ${m.stopped_early}` : ""}</span></div>
      <dl className="rs-tiles">
        {tile(p.status === "plateau" ? `${label}, neighbours` : `${label}, best`, num(p.status === "plateau" ? p.centre_score : p.best_score, fmt("score", result)), "Middle score of the settings around it")}
        {tile("Best single setting", num(p.best_score, fmt("score", result)), p.best ? paramText(p.best) : undefined)}
        {m.objective !== "sharpe" ? tile("Sharpe", num(cell.sharpe, f2)) : null}
        {isNum(m.hurdle) ? tile("Luck alone", f2(m.hurdle), "Sharpe the best of this many tries would reach with no edge at all", isNum(cell.sharpe) ? (cell.sharpe > m.hurdle ? null : "down") : null) : null}
        {m.unseen_from ? tile("Unseen Sharpe", num(cell.unseen_sharpe, f2), `From ${m.unseen_from}, which the search never saw`, held === null ? null : held ? "up" : "down") : null}
        {m.unseen_from ? tile("Unseen return", num(cell.unseen_return, (v) => pct(v, 1)), `From ${m.unseen_from}`, isNum(cell.unseen_return) ? (cell.unseen_return >= 0 ? "up" : "down") : null) : null}
        {tile("Max drawdown", num(cell.max_drawdown, (v) => pct(v, 1)), undefined, "down")}
        {tile("Trades", num(cell.trades, (v) => v.toLocaleString()))}
        {m.stability ? tile("Nearby within 20%", pct(m.stability.within_20pct, 0), `Of ${m.stability.cells} settings up to ${m.stability.radius} step${m.stability.radius > 1 ? "s" : ""} away`) : null}
      </dl>
    </div>
  );
}

/** The goal against any other statistic; the ranking in ten groups; and what a random pick would have given. */
export function SweepScatter({ result }: ViewProps) {
  const m = metaOf(result), has = statsOf(result), [prefs, set] = usePrefs(result), [goal] = useGoal(result);
  const [up, by] = useMemo(() => {
    const { parameters } = metaOf(result), against = [prefs.up, "unseen_sharpe", "max_drawdown", "score"].find((k) => k && k !== goal && statsOf(result).includes(k)) ?? goal;
    return [against, prefs.colourBy && parameters.includes(prefs.colourBy) ? prefs.colourBy : parameters[0]];
  }, [result, goal, prefs.up, prefs.colourBy]);
  const { dots, front } = useMemo(() => {
    const cells = cellsOf(result), values = [...new Set(cells.map((c) => c[by] as number))].sort((a, b) => a - b), rank = new Map(values.map((v, i) => [v, i / values.length])), group = (v: number) => `${rank.get(v)! < 1 / 3 ? "Low" : rank.get(v)! < 2 / 3 ? "Middle" : "High"} ${by}`;
    const dots = cells.filter((c) => isNum(c[goal]) && isNum(c[up])).map((c) => ({ x: c[goal] as number, y: c[up] as number, trial: c.trial as number, group: group(c[by] as number) }));
    return { dots, front: frontOf(dots, signOf(goal, result), signOf(up, result)) };
  }, [goal, up, by, result]);
  const groups = useMemo(() => tenths(cellsOf(result), goal, "unseen_sharpe", signOf(goal, result)), [goal, result]), view = prefs.outcome === "tenths" && !has.includes("unseen_sharpe") ? "scatter" : prefs.outcome ?? "scatter";
  const colours = useMemo(() => ({ [`Low ${by}`]: "var(--q4)", [`Middle ${by}`]: "var(--q6)", [`High ${by}`]: "var(--q9)" }), [by]);
  if (dots.length < 3) return <Skipped reason="needs at least 3 settings" />;
  return (
    <div className="rs">
      <div className="rs-bar"><GoalSelect result={result} />
        <Segmented label="View" value={view} onChange={(k) => set({ outcome: k })} options={[{ value: "scatter", label: "Scatter" }, ...(has.includes("unseen_sharpe") ? [{ value: "tenths" as const, label: "Ten groups" }] : []), { value: "spread", label: "Spread" }]} />
        {view === "scatter" ? <StatSelect label="Against" result={result} value={up} onChange={(k) => set({ up: k })} /> : null}
        {view === "scatter" && m.parameters.length > 1 ? <Pop label="Colour by" icon={<SlidersHorizontal size={14} />} text="Colour">{m.parameters.map((n) => <button key={n} type="button" role="menuitemradio" aria-checked={n === by} onClick={() => set({ colourBy: n })}>{n}</button>)}</Pop> : null}
      </div>
      {view === "scatter" ? <Dots result={result} dots={dots} colours={colours} lines={front.length > 1 ? [{ label: "Best trade-offs", points: front, colour: "var(--text-2)" }] : []} xLabel={labelOf(goal, result)} yLabel={labelOf(up, result)} formatX={fmt(goal, result)} formatY={fmt(up, result)} height={320} diagonal={minusOf(goal, result).includes(up)} />
        : view === "tenths" ? (groups.length ? <Bars height={260} signed={false} yLabel="Average unseen Sharpe" format={f2} bars={groups.map((g) => ({ label: g.group === 1 ? "Best tenth" : g.group === 10 ? "Worst tenth" : String(g.group), value: g.mean, color: g.group === 1 ? "var(--accent)" : "var(--text-4)", detail: [["Settings", String(g.n)], [labelOf(goal, result), `${fmt(goal, result)(g.from)} to ${fmt(goal, result)(g.to)}`]] }))} /> : <Skipped reason="needs at least 10 settings" />)
        : <Distribution values={cellsOf(result).map((c) => c[goal]).filter(isNum)} height={260} xLabel={`${labelOf(goal, result)} of every setting tried`} format={fmt(goal, result)} observed={(indexOf(result).cells.get(chosenOf(result) ?? -1)?.[goal] as number | null | undefined) ?? null} observedLabel="Chosen" />}
      <Picked result={result} />
    </div>
  );
}

/** The sweep as it would have been traded: re-choose the best setting at each step, then trade it on the next stretch. */
export function SweepForward({ rows, result }: ViewProps) {
  const f = metaOf(result).forward, windows = (result.tables.forward_windows ?? []) as Row[];
  if (f?.status !== "ok" || rows.length < 2) return <Skipped reason={f?.reason ?? "too few settings"} />;
  return (
    <div className="rs">
      <dl className="rs-tiles">
        <div title="Return kept out of sample ÷ return in sample. Under 50% is a warning"><dt>Efficiency</dt><dd className="num" data-tone={(f.wfe ?? 0) >= 0.5 ? "up" : "down"}>{f.wfe == null ? "–" : pct(f.wfe, 0)}</dd></div>
        <div><dt>Sharpe</dt><dd className="num">{f.oos_sharpe?.toFixed(2)}</dd></div>
        <div><dt>Steps in profit</dt><dd className="num">{f.profitable} of {windows.length}</dd></div>
      </dl>
      <TimeSeries height={220} data={rows} series={[{ key: "oos", label: "Traded with the setting chosen before it", color: "var(--accent)", width: 2 }]} refLines={[{ y: 1 }]} format={f2} />
      <DataTable rows={windows} opts={{ maxHeight: 240, hide: ["is_from", "is_to"] }} />
    </div>
  );
}

const TABLE = ["sharpe", "unseen_sharpe", "cagr", "unseen_return", "max_drawdown", "unseen_drawdown", "profit_factor", "win_rate", "trades", "same_trades", "neighbourhood", "robust", "note", "excluded", "trial"], VIEW = "studio-sweep";
/** The settings the table shows, best on the goal first; the ones that traded alike are one row when joined. */
function tableRows(result: ViewProps["result"], goal: string, show: NonNullable<Prefs["show"]>, passes: ((c: Cell) => boolean) | undefined, joined: boolean, marks: Record<string, Mark>): Row[] {
  const { objective } = metaOf(result), kept = cellsOf(result).filter((c) => (show === "robust" ? c.robust === true : show === "excluded" ? !!c.excluded : show === "starred" ? marks[settingKey(result, c)]?.star : true) && (passes?.(c) ?? true));
  const one = joined ? sameTrades(kept) : kept.map((cell) => ({ cell, trials: [cell.trial as number] })), twins = one.some((g) => g.trials.length > 1);
  // A setting a limit ruled out has no score, but still a value of the statistic the score is.
  const rank = (c: Cell) => { const v = c[goal] ?? (goal === "score" ? c[objective] : null); return isNum(v) ? signOf(goal, result) * v : -Infinity; };
  return one.sort((a, b) => rank(b.cell) - rank(a.cell))
    .map(({ cell, trials }) => { const { score, plateau: _p, ...c } = cell, note = marks[settingKey(result, cell)]?.note; void _p; return { ...c, ...(objective in cell ? {} : { score }), ...(twins ? { same_trades: trials.length } : {}), ...(note ? { note } : {}) } as Row; });
}
/** Every setting tried, best on the goal first. Rows can be starred, noted, filtered by a formula and picked together. */
export function SweepTable({ result }: ViewProps) {
  const m = metaOf(result), [prefs, set] = usePrefs(result), [goal] = useGoal(result), [picked, setPicked] = usePicked(result), { all: marks } = useMarks(result), peek = usePeeking(), run = useBacktest(result), cells = cellsOf(result);
  const [text, setText] = useState(prefs.filter ?? ""), show = prefs.show ?? "all", names = useMemo(() => [...metaOf(result).parameters.map((n) => [n, n] as [string, string]), ...["score", ...statsOf(result), metaOf(result).objective].map((k) => [k, labelOf(k, result)] as [string, string]), ["trial", "Trial"] as [string, string]], [result]);
  // Half-typed text keeps the last filter that worked.
  const filter = useMemo(() => rowFilter(text, names), [text, names]), passes = useMemo(() => rowFilter(text, names).test ?? rowFilter(prefs.filter ?? "", names).test, [text, prefs.filter, names]);
  const rows = useMemo(() => tableRows(result, goal, show, passes, !prefs.apart, marks), [result, goal, show, passes, prefs.apart, marks]);
  // The statistic the page ranks by is always a column, also when it was hidden before.
  useEffect(() => { const t = useTableViews.getState(), v = t.live[VIEW]; if (v?.hidden.includes(goal)) t.set(VIEW, { ...v, hidden: v.hidden.filter((k) => k !== goal) }); }, [goal]);
  // Picks this filter hides stay picked, and a new one goes last so the others keep their colours.
  const pick = useMemo(() => ({ key: "trial", value: picked, onChange: (k: unknown[]) => { const here = new Set(rows.map((r) => r.trial)); setPicked(k.length ? [...picked.filter((t) => !here.has(t) || k.includes(t)), ...(k as number[]).filter((t) => !picked.includes(t))] : []); } }), [picked, rows]); // eslint-disable-line react-hooks/exhaustive-deps
  const columns = useMemo(() => { const { parameters, objective } = metaOf(result); return [...new Set([...parameters, goal === "score" && objective in (cellsOf(result)[0] ?? {}) ? objective : goal, ...TABLE])]; }, [result, goal]);
  // The table opens on the columns it always had; every other statistic waits in its column menu, already in its own unit.
  const [labels, start] = useMemo(() => { const keys = [...new Set([...statsOf(result), m.objective])]; return [Object.fromEntries(keys.map((k) => [k, labelOf(k, result)])), { hidden: keys.filter((k) => !TABLE.includes(k) && k !== m.objective && k !== goal), num: Object.fromEntries(keys.map((k) => [k, statOf(k, result).kind]).filter(([, u]) => u !== "int").map(([k, u]) => [k, { style: u === "pct" ? "percent" : "fixed", dp: u === "pct" ? 1 : 2 }])) }]; }, [result, m.objective, goal]);
  const kinds: [NonNullable<Prefs["show"]>, string][] = [["all", "Every setting"], ["robust", "Robust"], ["starred", "Starred"], ...(cells.some((c) => c.excluded) ? [["excluded", "Ruled out"] as [NonNullable<Prefs["show"]>, string]] : [])];
  const star = useMemo(() => function Star(r: Row) { const c = indexOf(result).cells.get(r.trial as number); return c ? <StarButton result={result} cell={c} /> : null; }, [result]);
  const bar = <>
    <GoalSelect result={result} />
    <label className="dt-q sw-filter" data-bad={filter.error ? "" : undefined} title={filter.error}><input type="search" spellCheck={false} placeholder="sharpe > 1 & trades > 40" aria-label="Filter by formula" aria-invalid={!!filter.error} value={text} onChange={(e) => { setText(e.target.value); if (rowFilter(e.target.value, names).test) set({ filter: e.target.value }); }} />{filter.error ? <span role="status">{filter.error}</span> : null}</label>
    <Pop label="Which settings" icon={<SlidersHorizontal size={14} />} text={kinds.find(([k]) => k === show)?.[1] ?? "Every setting"} on={show !== "all"}>
      {kinds.map(([k, l]) => <button key={k} type="button" role="menuitemradio" aria-checked={show === k} onClick={() => set({ show: k })}>{l}</button>)}
      <hr /><button type="button" role="menuitemcheckbox" aria-checked={!prefs.apart} onClick={() => set({ apart: !prefs.apart })}>One row for the same trades</button>
    </Pop></>;
  const seen = (e: React.SyntheticEvent) => { const tr = (e.target as Element).closest<HTMLElement>("tr[data-key]"); return tr ? Number(tr.dataset.key) : null; };
  return (
    <div className="rs sw-table">
      <div onPointerMove={(e) => { if (e.pointerType !== "touch") peek.show((e.target as Element).closest(".dt-chk, .ra, .dt-drawer") ? null : seen(e), { x: e.clientX, y: e.clientY }); }} onPointerLeave={peek.hide} onPointerDown={peek.hide}>
        <DataTable key={goal} rows={rows} opts={{ max: 100_000, maxHeight: picked.length ? 360 : 560, columns, lead: m.parameters.slice(0, 1), viewKey: VIEW, labels, view: start, pick, bar, rowActions: star, detail: (r: Row) => <Detail key={r.trial as number} result={result} cell={indexOf(result).cells.get(r.trial as number)!} run={run} /> }} />
      </div>
      <Peek result={result} owner={peek.owner} />
      <Picked result={result} />
    </div>
  );
}

function Detail({ result, cell, run }: { result: ViewProps["result"]; cell: Cell; run: (c: Cell) => void }) {
  const marks = useMarks(result), m = metaOf(result);
  return <div className="sw-detail">
    <div className="rs-bar"><button type="button" className="btn sm" onClick={() => run(cell)}><Play size={12} />Backtest</button>{m.strategy?.id ? <button type="button" className="btn sm ghost" onClick={() => void save(result, Object.fromEntries(m.parameters.map((n) => [n, cell[n] as number])))}><Save size={12} />Save to strategy</button> : null}</div>
    <textarea className="input" rows={2} aria-label="Note" placeholder="Note" defaultValue={marks.of(cell).note ?? ""} onBlur={(e) => marks.set(cell, { note: e.target.value.trim() || undefined })} />
  </div>;
}

/** The goal of each try and the best found so far: where the search stopped improving. */
export function History({ result }: ViewProps) {
  const [goal] = useGoal(result), cells = cellsOf(result), label = labelOf(goal, result);
  const { dots, line } = useMemo(() => {
    const dots = cells.filter((c) => isNum(c[goal])).map((c) => ({ x: c.trial as number, y: c[goal] as number, trial: c.trial as number, group: "Setting" })).sort((a, b) => a.x - b.x);
    const sign = signOf(goal, result); let best = -sign * Infinity; const line: { x: number; y: number }[] = [];
    for (const d of dots) { if (sign * (d.y - best) > 0) { if (line.length) line.push({ x: d.x, y: best }); best = d.y; line.push({ x: d.x, y: best }); } }
    if (dots.length) line.push({ x: dots[dots.length - 1].x, y: best });
    return { dots, line };
  }, [cells, goal, result]);
  if (dots.length < 2) return <Skipped reason="needs at least 2 settings" />;
  return <Dots result={result} dots={dots} colours={GREY} lines={[{ label: "Best so far", points: line, colour: "var(--accent)" }]} xLabel="Try" yLabel={label} formatX={(v) => String(Math.round(v))} formatY={fmt(goal, result)} height={240} />;
}
const GREY = { Setting: "var(--text-4)" };

export function Importance({ rows }: ViewProps) {
  if (!rows.length) return <Skipped reason="needs at least 3 settings that differ" />;
  return <Bars bars={rows.map((r) => ({ label: String(r.parameter), value: r.share as number }))} format={(v) => pct(v, 0)} signed={false} yLabel="Share of the score's variance" height={220} />;
}

/** Each parameter on its own: the middle over all the others with its band, and the chosen setting's own line where the search tried it. Flat is safe, a spike is fragile. */
export function Sensitivity({ result }: ViewProps) {
  const m = metaOf(result), [goal] = useGoal(result), [prefs, set] = usePrefs(result), cells = cellsOf(result), centre = indexOf(result).cells.get(chosenOf(result) ?? -1);
  const curves = useMemo(() => m.parameters.map((n) => ({ n, band: bandOf(cells, n, goal, m.ranges[n]), own: centre ? cells.filter((c) => isNum(c[goal]) && m.parameters.every((o) => o === n || c[o] === centre[o])).map((c) => ({ x: c[n] as number, y: c[goal] as number })).sort((a, b) => a.x - b.x) : [] })).filter((c) => c.band.length > 1), [m, cells, goal, centre]);
  if (!curves.length) return <Skipped reason="needs at least 2 values of a parameter" />;
  return <div className="rs">
    {m.parameters.length > 1 ? <div className="rs-bar"><Segmented label="Band" value={prefs.wide ? "wide" : "half"} onChange={(k) => set({ wide: k === "wide" })} options={[{ value: "half", label: "Middle half" }, { value: "wide", label: "Lowest to highest" }]} /></div> : null}
    <div className="sw-curves">{curves.map((c) => <Curve key={c.n} name={c.n} band={c.band} own={c.own.length > 1 ? c.own : []} chosen={centre?.[c.n] as number | undefined} wide={!!prefs.wide} format={fmt(goal, result)} label={labelOf(goal, result)} alone={m.parameters.length === 1} />)}</div>
  </div>;
}

/** Equity of the plateau, or of every setting, with the chosen one and the one in use now on top. */
export function Spread({ rows, result }: ViewProps) {
  const m = metaOf(result), labels = m.spread_labels ?? [], [prefs, set] = usePrefs(result), all = indexOf(result).curves.size > 1, view = !labels.length || (all && prefs.fan !== "plateau") ? "all" : "plateau", chosen = chosenOf(result), present = presentOf(result);
  if (!labels.length && !all) return <Skipped reason="no plateau" />;
  return <div className="rs">
    {all && labels.length ? <div className="rs-bar"><Segmented label="Settings" value={view} onChange={(k) => set({ fan: k })} options={[{ value: "all", label: "Every setting" }, { value: "plateau", label: "Plateau" }]} /></div> : null}
    {view === "all" ? <Fan result={result} height={300} named={[...(present !== chosen ? [{ trial: present, label: "In use now", colour: "var(--text)" }] : []), { trial: chosen, label: "Chosen", colour: "var(--accent)" }]} />
      : <TimeSeries data={rows} series={labels.map((l, j) => ({ key: `c${j}`, label: l, color: j ? "var(--text-4)" : "var(--accent)", width: j ? 1 : 2.5, muted: j > 0 }))} height={300} legend={false} markers={m.unseen_from ? [{ date: m.unseen_from, label: "Unseen from here" }] : undefined} format={(v) => `$${Math.round(v).toLocaleString()}`} />}
  </div>;
}
