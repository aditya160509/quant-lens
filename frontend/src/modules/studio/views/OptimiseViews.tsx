"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { Play, Save, ZoomIn } from "lucide-react";
import { useMemo, useState } from "react";
import toast from "react-hot-toast";
import { Bars } from "@/charts/Bars";
import { Distribution } from "@/charts/Distribution";
import { TimeSeries } from "@/charts/TimeSeries";
import { XYPlot } from "@/charts/XYPlot";
import { PlotlyChart } from "@/components/ui/plotly-chart";
import { DataTable } from "@/kit/DataTable";
import { isNum, pct } from "@/modules/research/format";
import type { ViewProps } from "@/modules/research/outputs/types";
import type { FeatureResult, Row } from "@/modules/research/types";
import { Segmented } from "@/workspace/ui";
import { Skipped } from "./BacktestViews";
import { backtest, cellsOf, fmt, labelOf, metaOf, paramsOf, save, STATS, SWEEP_SPACE, type Cell, type Space } from "./sweep/shared";
import "./run/run.css";
import "./sweep/sweep.css";

const f2 = (v: number) => v.toFixed(2);
const text = (p: Record<string, number>) => Object.entries(p).map(([k, v]) => `${k} ${Number(v.toFixed(4))}`).join(", ");
const median = (v: number[]) => { const s = [...v].sort((a, b) => a - b), m = s.length >> 1; return s.length % 2 ? s[m] : (s[m - 1] + s[m]) / 2; };

function Actions({ result, params }: { result: FeatureResult; params: Record<string, number> }) {
  const router = useRouter(), [busy, setBusy] = useState(false);
  const run = () => { setBusy(true); void backtest(result, params).then((href) => router.push(href), (e: Error) => { setBusy(false); toast.error(e.message); }); };
  return <>
    <button type="button" className="btn sm" disabled={busy} onClick={run}><Play size={12} />Backtest</button>
    {metaOf(result).strategy?.id ? <button type="button" className="btn sm ghost" onClick={() => void save(result, params)}><Save size={12} />Save to strategy</button> : null}
  </>;
}

/** The answer: the setting to use, how it scored where the search looked and where it did not, and what the search cost. */
export function SweepAnswer({ result }: ViewProps) {
  const m = metaOf(result), p = m.plateau, cells = cellsOf(result), use = p.status === "plateau" ? p.centre : p.best;
  const cell = use ? cells.find((c) => m.parameters.every((n) => c[n] === use[n])) : undefined;
  if (!use || !cell) return <Skipped reason={p.reason ?? "no setting has a result"} />;
  const label = m.objective_label, tile = (l: string, v: string, title?: string, tone?: "up" | "down" | null) => <div key={l} title={title}><dt>{l}</dt><dd className="num" data-tone={tone ?? undefined}>{v}</dd></div>;
  const num = (v: unknown, f: (x: number) => string) => (isNum(v) ? f(v) : "–"), held = isNum(cell.unseen_sharpe) ? cell.unseen_sharpe > 0 : null;
  return (
    <div className="rs">
      <div className="rs-bar"><b className="sw-pick num">{text(use)}</b><Actions result={result} params={use} />
        {m.strategy?.id ? <Link className="btn sm ghost" href="/studio/validate">Validate</Link> : null}
        <span className="rs-dates num">{m.cells.toLocaleString()} settings in {m.seconds < 1 ? "under a second" : `${m.seconds.toFixed(0)} s`}{m.stopped_early ? `, stopped: ${m.stopped_early}` : ""}</span></div>
      <dl className="rs-tiles">
        {tile(p.status === "plateau" ? `${label}, neighbours` : `${label}, best`, num(p.status === "plateau" ? p.centre_score : p.best_score, f2), "Middle score of the settings around it")}
        {tile("Best single setting", num(p.best_score, f2), p.best ? text(p.best) : undefined)}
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

type Drag = { r0: number; c0: number; r1: number; c1: number };
/** The objective over any two parameters. Drag across cells to take a region: its middle setting can be run, saved or searched more closely. */
export function ParamMap({ rows, result }: ViewProps) {
  const m = metaOf(result), names = m.parameters, cells = cellsOf(result);
  const [ax, setAx] = useState<[string, string]>([names[0], names[1] ?? names[0]]), [stat, setStat] = useState("score"), [smooth, setSmooth] = useState(false), [three, setThree] = useState(false);
  const [drag, setDrag] = useState<Drag | null>(null), [down, setDown] = useState(false), [hover, setHover] = useState<[number, number] | null>(null);
  const grid = useMemo(() => {
    // A learning search leaves many distinct values; group them so the map stays readable.
    const axis = (n: string) => { const v = [...new Set(cells.map((c) => c[n] as number))].sort((a, b) => a - b); if (v.length <= 24) return { labels: v.map((x) => String(Number(x.toPrecision(4)))), at: (x: number) => v.indexOf(x), values: v }; const lo = v[0], hi = v[v.length - 1], k = 16, mid = Array.from({ length: k }, (_, i) => lo + ((i + 0.5) * (hi - lo)) / k); return { labels: mid.map((x) => String(Number(x.toPrecision(3)))), at: (x: number) => Math.min(k - 1, Math.floor(((x - lo) / (hi - lo)) * k)), values: mid }; };
    const xs = axis(ax[0]), one = ax[0] === ax[1], ys = one ? { labels: [""], at: () => 0, values: [0] } : axis(ax[1]);
    const inCell: Cell[][][] = ys.labels.map(() => xs.labels.map(() => []));
    for (const c of cells) if (isNum(c[stat])) inCell[ys.at(c[ax[1]] as number)][xs.at(c[ax[0]] as number)].push(c);
    const top = inCell.map((r) => r.map((list) => list.reduce<Cell | null>((a, c) => (!a || (c[stat] as number) > (a[stat] as number) ? c : a), null)));
    const raw = top.map((r) => r.map((c) => (c ? (c[stat] as number) : null)));
    const near = (i: number, j: number) => [-1, 0, 1].flatMap((a) => [-1, 0, 1].map((b) => (a || b ? raw[i + a]?.[j + b] : undefined))).filter(isNum);
    const v = smooth ? raw.map((r, i) => r.map((x, j) => (x === null ? null : [x, x, ...near(i, j)].reduce((a, b) => a + b, 0) / (near(i, j).length + 2)))) : raw;
    const all = raw.flat().filter(isNum), mean = all.reduce((a, b) => a + b, 0) / (all.length || 1), sd = Math.sqrt(all.reduce((a, b) => a + (b - mean) ** 2, 0) / (all.length || 1)) || 1;
    const peak = raw.map((r, i) => r.map((x, j) => { const n = near(i, j); return x !== null && n.length >= 3 && x > mean + sd && x - n.reduce((a, b) => a + b, 0) / n.length > 1.5 * sd; }));
    return { xs, ys, v, top, inCell, peak, lo: Math.min(...all), hi: Math.max(...all) };
  }, [cells, ax, stat, smooth]);
  if (!rows.length) return <Skipped reason="no settings" />;
  const box = drag && { r: [Math.min(drag.r0, drag.r1), Math.max(drag.r0, drag.r1)], c: [Math.min(drag.c0, drag.c1), Math.max(drag.c0, drag.c1)] };
  const inside = (i: number, j: number) => !!box && i >= box.r[0] && i <= box.r[1] && j >= box.c[0] && j <= box.c[1];
  const inPlateau = (i: number, j: number) => m.plateau.status === "plateau" && grid.top[i][j]?.plateau === true;
  const chosen = box ? grid.inCell.flatMap((r, i) => r.flatMap((list, j) => (inside(i, j) ? list : []))) : [];
  const middle = chosen.length ? (() => { const target = Object.fromEntries(names.map((n) => [n, median(chosen.map((c) => c[n] as number))])), span = (n: string) => m.ranges[n][1] - m.ranges[n][0] || 1; return chosen.reduce((a, c) => (names.reduce((s, n) => s + Math.abs((c[n] as number) - target[n]) / span(n), 0) < names.reduce((s, n) => s + Math.abs((a[n] as number) - target[n]) / span(n), 0) ? c : a)); })() : null;
  const show = fmt(stat), scores = chosen.map((c) => c[stat]).filter(isNum), seen = hover ? grid.top[hover[0]][hover[1]] : null;
  const colour = (x: number) => { const t = grid.hi > grid.lo ? (x - grid.lo) / (grid.hi - grid.lo) : 0.5, q = Math.min(9, Math.max(1, Math.ceil(t * 9))); return { q, fill: `var(--q${q})` }; };
  const zoom = () => { const next: Space = Object.fromEntries(names.map((n) => { const v = chosen.map((c) => c[n] as number), step = m.ranges[n][2], pad = step ?? (m.ranges[n][1] - m.ranges[n][0]) / 20; return [n, { on: true, min: Math.min(...v) - (step ? 0 : pad), max: Math.max(...v) + (step ? 0 : pad), ...(step ? { step: step > 1 ? Math.max(1, Math.round(step / 2)) : step } : {}) }]; })); window.dispatchEvent(new CustomEvent(SWEEP_SPACE, { detail: next })); toast.success("Ranges set to this region. Run the sweep again."); };
  return (
    <div className="rs">
      <div className="rs-bar">
        {names.length > 2 ? [0, 1].map((i) => <select key={i} className="input" aria-label={i ? "Rows" : "Columns"} value={ax[i]} onChange={(e) => { setDrag(null); setAx(i ? [ax[0], e.target.value] : [e.target.value, ax[1]]); }}>{names.map((n) => <option key={n}>{n}</option>)}</select>) : null}
        <select className="input" aria-label="Statistic" value={stat} onChange={(e) => setStat(e.target.value)}>{STATS.filter(([k]) => cells.some((c) => isNum(c[k]))).map(([k]) => <option key={k} value={k}>{labelOf(k, result)}</option>)}</select>
        <label className="st-toggle"><input type="checkbox" checked={smooth} onChange={(e) => setSmooth(e.target.checked)} />Smooth</label>
        {names.length > 1 ? <label className="st-toggle"><input type="checkbox" checked={three} onChange={(e) => setThree(e.target.checked)} />3D</label> : null}
        <span className="rs-dates num">{seen ? `${text(paramsOf(result, seen))}: ${show(seen[stat] as number)}` : names.length > 2 ? "best of the other parameters per cell" : ""}</span>
      </div>
      {three ? <PlotlyChart className="op-3d" style={{ width: "100%", height: 420 }} config={{ displaylogo: false, responsive: true, scrollZoom: false }}
        data={[{ type: "surface", x: grid.xs.values, y: grid.ys.values, z: grid.v, colorscale: "Viridis", showscale: false, hovertemplate: `${ax[0]} %{x}<br>${ax[1]} %{y}<br>%{z:.2f}<extra></extra>` }]}
        layout={{ margin: { l: 0, r: 0, t: 0, b: 0 }, paper_bgcolor: "rgba(0,0,0,0)", font: { color: "#9aa0a6", size: 11 }, scene: { xaxis: { title: { text: ax[0] } }, yaxis: { title: { text: ax[1] } }, zaxis: { title: { text: labelOf(stat, result) } } } }} />
        : <div className="rs-scroll" onPointerLeave={() => { setDown(false); setHover(null); }} onPointerUp={() => setDown(false)}>
          <table className="sw-map" aria-label={`${labelOf(stat, result)} by ${ax.join(" and ")}`}>
            <tbody>{[...grid.ys.labels.keys()].reverse().map((i) => <tr key={i}><th scope="row">{grid.ys.labels[i]}</th>{grid.v[i].map((x, j) => (
              <td key={j} data-in={inside(i, j) || undefined} data-plateau={inPlateau(i, j) || undefined} data-strong={x === null ? undefined : colour(x).q >= 6} style={x === null ? undefined : { background: colour(x).fill }} title={grid.peak[i][j] ? "Lone peak: its neighbours do far worse" : undefined}
                onPointerDown={(e) => { e.currentTarget.releasePointerCapture?.(e.pointerId); setDown(true); setDrag({ r0: i, c0: j, r1: i, c1: j }); }} onPointerEnter={() => { setHover([i, j]); if (down) setDrag((d) => d && { ...d, r1: i, c1: j }); }}>{x === null ? "" : show(x)}{grid.peak[i][j] ? <i aria-label="Lone peak" /> : null}</td>
            ))}</tr>)}</tbody>
            <tfoot><tr><th scope="col">{ax[1] === ax[0] ? "" : ax[1]}</th>{grid.xs.labels.map((l) => <th key={l} scope="col">{l}</th>)}</tr><tr><th /><th colSpan={grid.xs.labels.length}>{ax[0]}</th></tr></tfoot>
          </table>
        </div>}
      {middle ? <div className="rs-bar sw-region">
        <b className="num">{text(paramsOf(result, middle))}</b>
        <span className="num">{chosen.length === 1 ? show(scores[0]) : `middle of ${chosen.length} settings, ${show(Math.min(...scores))} to ${show(Math.max(...scores))}`}</span>
        <Actions result={result} params={paramsOf(result, middle)} />
        {chosen.length > 1 ? <button type="button" className="btn sm ghost" onClick={zoom}><ZoomIn size={12} />Search here</button> : null}
      </div> : null}
    </div>
  );
}

/** Any statistic against any other, coloured by a parameter; and what a random pick from the sweep would have given. */
export function SweepScatter({ result }: ViewProps) {
  const m = metaOf(result), cells = cellsOf(result), has = STATS.filter(([k]) => cells.some((c) => isNum(c[k])));
  const [x, setX] = useState("score"), [y, setY] = useState(has.some(([k]) => k === "unseen_sharpe") ? "unseen_sharpe" : "max_drawdown"), [by, setBy] = useState(m.parameters[0]);
  const values = [...new Set(cells.map((c) => c[by] as number))].sort((a, b) => a - b), third = (v: number) => (values.indexOf(v) < values.length / 3 ? "Low" : values.indexOf(v) < (values.length * 2) / 3 ? "Middle" : "High");
  const points = cells.filter((c) => isNum(c[x]) && isNum(c[y])).map((c) => ({ x: c[x] as number, y: c[y] as number, group: `${third(c[by] as number)} ${by}`, detail: m.parameters.map((n) => [n, String(c[n])] as [string, string]) }));
  // Settings no other one beats on both statistics; every statistic here is better when higher (a drawdown is negative).
  const front = [...points].sort((a, b) => b.x - a.x || b.y - a.y).reduce<typeof points>((keep, q) => (!keep.length || q.y > keep[keep.length - 1].y ? [...keep, q] : keep), []);
  const pick = (label: string, v: string, set: (k: string) => void) => <select className="input" aria-label={label} value={v} onChange={(e) => set(e.target.value)}>{has.map(([k]) => <option key={k} value={k}>{labelOf(k, result)}</option>)}</select>;
  const all = cells.map((c) => c[x]).filter(isNum);
  if (points.length < 3) return <Skipped reason="needs at least 3 settings" />;
  return (
    <div className="rs">
      <div className="rs-bar">{pick("Across", x, setX)}{pick("Up", y, setY)}{m.parameters.length > 1 ? <select className="input" aria-label="Colour by" value={by} onChange={(e) => setBy(e.target.value)}>{m.parameters.map((n) => <option key={n}>{n}</option>)}</select> : null}</div>
      <XYPlot points={points} lines={x !== y && front.length > 1 ? [{ label: "Best trade-offs", points: front.map((q) => ({ x: q.x, y: q.y })), color: "var(--text-2)" }] : undefined} height={280} xLabel={labelOf(x, result)} yLabel={labelOf(y, result)} formatX={fmt(x)} formatY={fmt(y)} groupColors={{ [`Low ${by}`]: "var(--c1)", [`Middle ${by}`]: "var(--c3)", [`High ${by}`]: "var(--c2)" }} />
      <Distribution values={all} height={180} xLabel={`${labelOf(x, result)} of every setting tried`} format={fmt(x)} observed={isNum(m.plateau.centre_score) && x === "score" ? m.plateau.centre_score : null} observedLabel="Chosen" />
    </div>
  );
}

const W = 1000, H = 260, PAD = 26;
/** One line per setting across every parameter and the result. Pick a slice of any axis by clicking a value band. */
export function ParallelLines({ result }: ViewProps) {
  const m = metaOf(result), [stat, setStat] = useState("score"), [band, setBand] = useState<{ axis: string; k: number } | null>(null), [over, setOver] = useState<number | null>(null);
  const cells = cellsOf(result).filter((c) => isNum(c[stat])), axes = [...m.parameters, stat];
  const scale = useMemo(() => Object.fromEntries(axes.map((a) => { const v = cells.map((c) => c[a] as number); return [a, [Math.min(...v), Math.max(...v)]]; })), [cells, axes.join()]); // eslint-disable-line react-hooks/exhaustive-deps
  if (cells.length < 3) return <Skipped reason="needs at least 3 settings" />;
  const u = (a: string, v: number) => (scale[a][1] > scale[a][0] ? (v - scale[a][0]) / (scale[a][1] - scale[a][0]) : 0.5), x = (i: number) => 60 + (i * (W - 120)) / (axes.length - 1), y = (t: number) => H - PAD - t * (H - 2 * PAD);
  const lit = (c: Cell) => !band || Math.min(4, Math.floor(u(band.axis, c[band.axis] as number) * 5)) === band.k, order = [...cells].sort((a, b) => (a[stat] as number) - (b[stat] as number));
  const show = (a: string) => (a === stat ? fmt(stat) : (v: number) => String(Number(v.toPrecision(4))));
  return (
    <div className="rs">
      <div className="rs-bar"><select className="input" aria-label="Result" value={stat} onChange={(e) => setStat(e.target.value)}>{STATS.filter(([k]) => cellsOf(result).some((c) => isNum(c[k]))).map(([k]) => <option key={k} value={k}>{labelOf(k, result)}</option>)}</select>
        {band ? <button type="button" className="btn sm ghost" onClick={() => setBand(null)}>Show all</button> : null}
        <span className="rs-dates num">{over !== null ? `${text(paramsOf(result, order[over]))}: ${fmt(stat)(order[over][stat] as number)}` : band ? `${cells.filter(lit).length} of ${cells.length}` : ""}</span></div>
      <div className="rs-scroll"><svg className="sw-lines" viewBox={`0 0 ${W} ${H}`} role="img" aria-label={`Settings across ${axes.join(", ")}`} onPointerLeave={() => setOver(null)}>
        {order.map((c, i) => <path key={i} d={axes.map((a, k) => `${k ? "L" : "M"}${x(k)},${y(u(a, c[a] as number))}`).join("")} data-off={!lit(c) || undefined} data-over={over === i || undefined} stroke={`var(--q${Math.min(9, 2 + Math.ceil(u(stat, c[stat] as number) * 7))})`} onPointerEnter={() => setOver(i)} />)}
        {axes.map((a, k) => <g key={a}>
          {[0, 1, 2, 3, 4].map((b) => <rect key={b} x={x(k) - 9} y={y((b + 1) / 5)} width={18} height={(H - 2 * PAD) / 5} data-on={(band?.axis === a && band.k === b) || undefined} role="button" aria-label={`${a}, band ${b + 1} of 5`} onClick={() => setBand(band?.axis === a && band.k === b ? null : { axis: a, k: b })} />)}
          <line x1={x(k)} x2={x(k)} y1={PAD} y2={H - PAD} />
          <text x={x(k)} y={12} textAnchor="middle" className="sw-name">{a === stat ? labelOf(stat, result) : a}</text>
          <text x={x(k) + 8} y={PAD + 4}>{show(a)(scale[a][1])}</text><text x={x(k) + 8} y={H - PAD + 2}>{show(a)(scale[a][0])}</text>
        </g>)}
      </svg></div>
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

const TABLE = ["trial", "score", "neighbourhood", "robust", "sharpe", "unseen_sharpe", "cagr", "unseen_return", "max_drawdown", "unseen_drawdown", "profit_factor", "win_rate", "trades", "excluded"];
/** Every setting tried; any row can be backtested in full or saved. */
export function SweepTable({ result }: ViewProps) {
  const m = metaOf(result), [only, setOnly] = useState("all"), cells = cellsOf(result), robust = cells.filter((c) => c.robust === true);
  return (
    <div className="rs">
      <div className="rs-bar"><Segmented label="Show" value={only} onChange={(v) => setOnly(v)} options={[{ value: "all", label: `All ${cells.length.toLocaleString()}` }, { value: "robust", label: `Robust ${robust.length.toLocaleString()}` }]} /></div>
      <DataTable rows={(only === "robust" ? robust : cells) as Row[]} opts={{ max: 100_000, maxHeight: 560, columns: [...m.parameters, ...TABLE.filter((k) => k !== "score" || m.objective !== "sharpe")], lead: m.parameters.slice(0, 1), viewKey: "studio-sweep", detail: (r: Row) => <div className="rs-bar"><Actions result={result} params={paramsOf(result, r as Cell)} /></div> }} />
    </div>
  );
}

/** Best score found so far against tries: where the search stopped improving. */
export function History({ rows, result }: ViewProps) {
  const pts = [...rows].filter((r) => isNum(r.score) && isNum(r.trial)).sort((a, b) => (a.trial as number) - (b.trial as number));
  let best = -Infinity;
  const line = pts.map((r) => ({ x: r.trial as number, y: (best = Math.max(best, r.score as number)) }));
  if (line.length < 2) return <Skipped reason="needs at least 2 settings" />;
  return <XYPlot points={pts.map((r) => ({ x: r.trial as number, y: r.score as number, group: "Setting" }))} lines={[{ label: "Best so far", points: line, color: "var(--accent)" }]}
    xLabel="Try" yLabel={metaOf(result).objective_label} formatX={(v) => String(Math.round(v))} formatY={f2} height={220} groupColors={{ Setting: "var(--text-4)" }} />;
}

export function Importance({ rows }: ViewProps) {
  if (!rows.length) return <Skipped reason="needs at least 3 settings that differ" />;
  return <Bars bars={rows.map((r) => ({ label: String(r.parameter), value: r.share as number }))} format={(v) => pct(v, 0)} signed={false} yLabel="Share of the score's variance" height={220} />;
}

/** Each parameter moved on its own around the chosen setting: a flat line is safe, a spike is fragile. */
export function Sensitivity({ rows, result }: ViewProps) {
  const m = metaOf(result), centre = m.plateau.centre;
  if (!centre) return <Skipped reason="no plateau centre" />;
  const lines = m.parameters.map((n) => ({ n, line: rows.filter((r) => isNum(r.score) && m.parameters.every((o) => o === n || r[o] === centre[o])).sort((a, b) => (a[n] as number) - (b[n] as number)) })).filter((l) => l.line.length > 2);
  if (!lines.length) return <Skipped reason="only a grid tries settings in line with the chosen one" />;
  return <div className="rs-two">{lines.map((l) => <section key={l.n}><h4>{l.n}</h4><Bars bars={l.line.map((r) => ({ label: String(r[l.n]), value: r.score as number, color: r[l.n] === centre[l.n] ? "var(--accent)" : "var(--text-4)" }))} format={f2} signed={false} height={150} /></section>)}</div>;
}

/** Equity of every setting on the plateau; the best is drawn bold. */
export function Spread({ rows, result }: ViewProps) {
  const m = metaOf(result), labels = m.spread_labels ?? [];
  if (!labels.length) return <Skipped reason="no plateau" />;
  return <TimeSeries data={rows} series={labels.map((l, j) => ({ key: `c${j}`, label: l, color: j ? "var(--text-4)" : "var(--accent)", width: j ? 1 : 2.5, muted: j > 0 }))} height={240} legend={false} markers={m.unseen_from ? [{ date: m.unseen_from, label: "Unseen from here" }] : undefined}
    format={(v) => `$${Math.round(v).toLocaleString()}`} />;
}
