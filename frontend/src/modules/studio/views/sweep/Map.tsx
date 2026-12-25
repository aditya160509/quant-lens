"use client";

import { useEffect, useId, useMemo, useRef, useState, type KeyboardEvent, type PointerEvent } from "react";
import { diverging } from "@/charts/core";
import { PlotlyChart } from "@/components/ui/plotly-chart";
import { Pause, Play, SlidersHorizontal } from "@/kit/icons";
import { isNum } from "@/modules/research/format";
import type { ViewProps } from "@/modules/research/outputs/types";
import type { FeatureResult } from "@/modules/research/types";
import { Segmented } from "@/workspace/ui";
import { Pop } from "../../chart/Pop";
import { Skipped } from "../BacktestViews";
import { axisOf, gridOf, lonePeaks, smoothed, type Grid, type Over, type Sign } from "./calc";
import { Peek, usePeeking } from "./Peek";
import { GoalSelect, Picked, useBacktest } from "./Picked";
import { cellsOf, chosenOf, failed, fmt, labelOf, metaOf, minusOf, paramsOf, save, signOf, type Cell, valueText } from "./shared";
import { pickColour, toggled, useGoal, usePicked, usePrefs } from "./state";

type At = [row: number, col: number];
type Paint = { of: (top: Cell | null, all: Cell[]) => number | null; show: (v: number) => string; /** Coloured either side of zero instead of from low to high. */ centred: boolean; /** -1 when less is better, so the strong end of the scale is always the good one. */ sign: Sign };
const signed = (show: (v: number) => string) => (v: number) => `${v > 0 ? "+" : ""}${show(v)}`;
/** Fill for a value, and whether it is far enough along the scale to need the opposite ink. */
export function colourOf(v: number, lo: number, hi: number, centred: boolean, sign: Sign = 1): { fill: string; strong: boolean } {
  if (centred) { const s = (sign * v) / (Math.max(Math.abs(lo), Math.abs(hi)) || 1); return { fill: diverging(s), strong: Math.abs(s) > 0.6 }; }
  const t = hi > lo ? (v - lo) / (hi - lo) : 0.5, q = Math.min(9, Math.max(1, Math.ceil((sign > 0 ? t : 1 - t) * 9)));
  return { fill: `var(--q${q})`, strong: q >= 6 };
}
const TWO = (v: number) => v.toFixed(2);
const extent = (v: (number | null)[][]): [number, number] => v.flat().filter(isNum).reduce(([a, b], x) => [Math.min(a, x), Math.max(b, x)], [Infinity, -Infinity] as [number, number]);

/** Any two parameters against the shared goal, with the rest at their best, middle, worst or a held value. Drag for a region; the arrow keys, Enter, S, C and Esc work on it too. */
export function ParamMap({ rows, result }: ViewProps) {
  const m = metaOf(result), names = m.parameters, [prefs, set] = usePrefs(result), [goal] = useGoal(result), sign = signOf(goal, result);
  const [x, y] = useMemo(() => { const n = metaOf(result).parameters, a = prefs.axes; return a && a[0] !== a[1] && a.every((k) => n.includes(k)) ? a : [n[0], n[1] ?? n[0]]; }, [result, prefs.axes]);
  const rest = names.filter((n) => n !== x && n !== y), over = rest.length ? prefs.over ?? "best" : "best";
  const axes = useMemo(() => { const { parameters, ranges } = metaOf(result); return Object.fromEntries(parameters.map((n) => [n, axisOf(cellsOf(result).map((c) => c[n] as number), ranges[n])])); }, [result]);
  // A parameter not held yet starts where the chosen setting has it.
  const held = useMemo(() => { const start = cellsOf(result).find((c) => c.trial === chosenOf(result)); return Object.fromEntries(Object.entries(axes).map(([n, a]) => { const v = prefs.held?.[n]; return [n, v !== undefined && a.at(v) >= 0 ? v : (start?.[n] as number | undefined) ?? a.values[0]]; })); }, [result, axes, prefs.held]);
  const grid = useMemo(() => gridOf(cellsOf(result), metaOf(result).ranges, x, y, goal, over === "held" ? "best" : over, over === "held" ? held : {}, sign), [result, x, y, goal, over, held, sign]);

  // The Sharpe of each year, then of the worst one.
  const byYear = useMemo(() => new Map(((result.charts.by_year ?? []) as unknown as { trial: number; v: (number | null)[] }[]).map((r) => { const known = r.v.filter(isNum); return [r.trial, [...r.v, known.length ? Math.min(...known) : null]]; })), [result]);
  const years = useMemo(() => { const known = metaOf(result).choice?.years ?? []; return known.length > 1 && byYear.size ? [...known.map(String), "Worst"] : []; }, [result, byYear]);
  const [year, setYear] = useState(0), [playing, setPlaying] = useState(false), minus = minusOf(goal, result), paint = prefs.paint && (prefs.paint === "tries" || (prefs.paint === "year" && years.length) || minus.includes(prefs.paint)) ? prefs.paint : "goal";
  useEffect(() => { if (!playing || paint !== "year") return; const id = setInterval(() => setYear((k) => (k + 1) % (years.length - 1)), 900); return () => clearInterval(id); }, [playing, paint, years.length]);
  const painter = useMemo<Paint>(() => {
    if (paint === "tries") return { of: (_, all) => all.length || null, show: (v) => String(Math.round(v)), centred: false, sign: 1 };
    if (paint === "year") return { of: (top) => (top ? byYear.get(top.trial as number)?.[year] ?? null : null), show: TWO, centred: true, sign: 1 };
    if (paint === "goal") return { of: (top) => (top ? (top[goal] as number) : null), show: fmt(goal, result), centred: false, sign };
    return { of: (top) => (top && isNum(top[goal]) && isNum(top[paint]) ? top[goal] - top[paint] : null), show: signed(fmt(goal, result)), centred: true, sign };
  }, [paint, goal, year, byYear, result, sign]);
  const { v, peak, lo, hi } = useMemo(() => {
    const raw = grid.top.map((r, i) => r.map((top, j) => painter.of(top, grid.all[i][j])));
    // One scale for every year, so playing them compares like with like.
    const span = extent(paint === "year" ? grid.top.flat().map((c) => (c ? byYear.get(c.trial as number) ?? [] : [])) : raw);
    return { lo: span[0], hi: span[1], v: prefs.smooth ? smoothed(raw) : raw, peak: paint === "goal" ? lonePeaks(sign > 0 ? raw : raw.map((r) => r.map((e) => (e === null ? null : -e)))) : null };
  }, [grid, painter, prefs.smooth, paint, byYear, sign]);

  if (!rows.length) return <Skipped reason="no settings" />;
  const view = names.length < 2 ? "map" : (prefs.view === "pairs" && names.length < 3) || (prefs.view === "years" && !years.length) ? "map" : prefs.view ?? "map", empty = grid.all.flat().filter((l) => !l.length).length;
  const radio = (k: string, text: string) => <button key={k} type="button" role="menuitemradio" aria-checked={paint === k} onClick={() => { set({ paint: k }); setPlaying(false); }}>{text}</button>;
  const check = (on: boolean, text: string, flip: () => void) => <button type="button" role="menuitemcheckbox" aria-checked={on} onClick={flip}>{text}</button>;
  const axis = (i: 0 | 1) => (rest.length ? <select className="sw-axis" aria-label={i ? "Up" : "Across"} value={i ? y : x} onChange={(e) => { const n = e.target.value; set({ axes: i ? [n === x ? y : x, n] : [n, n === y ? x : y] }); }}>{names.map((n) => <option key={n}>{n}</option>)}</select> : i && names.length < 2 ? null : <span>{i ? y : x}</span>);
  return (
    <div className="rs">
      <div className="rs-bar">
        <GoalSelect result={result} />
        {names.length > 1 ? <Segmented label="View" value={view} onChange={(k) => set({ view: k })} options={[{ value: "map", label: "Map" }, ...(names.length > 2 ? [{ value: "pairs" as const, label: "Pairs" }] : []), ...(years.length ? [{ value: "years" as const, label: "Years" }] : []), { value: "3d", label: "3D" }]} /> : null}
        {view === "pairs" || view === "years" ? null : <Pop label="Show on the map" icon={<SlidersHorizontal size={14} />} text="Show" on={paint !== "goal" || prefs.smooth || prefs.plain}>
          <div className="hd">Colour</div>
          {radio("goal", labelOf(goal, result))}{minus.map((k) => radio(k, `${labelOf(goal, result)} minus ${labelOf(k, result).toLowerCase()}`))}
          {years.length ? radio("year", "Sharpe year by year") : null}{radio("tries", "Settings tried")}
          <hr />{check(!!prefs.smooth, "Smooth", () => set({ smooth: !prefs.smooth }))}{check(!prefs.plain, "Numbers", () => set({ plain: !prefs.plain }))}
        </Pop>}
      </div>
      {view === "pairs" ? <Pairs result={result} goal={goal} over={over === "held" ? "best" : over} open={(a, b) => set({ axes: [a, b], view: "map" })} />
        : view === "years" ? <Wall centred label="Sharpe" show={TWO} maps={years.map((name, k) => ({ key: name, title: name, x, y, v: grid.top.map((r) => r.map((c) => (c ? byYear.get(c.trial as number)?.[k] ?? null : null))), open: () => { setYear(k); set({ view: "map", paint: "year" }); } }))} />
        : <>
          {view === "3d" ? <PlotlyChart className="op-3d" style={{ width: "100%", height: 420 }} config={{ displaylogo: false, responsive: true, scrollZoom: false }}
            data={[{ type: "surface", x: grid.xs.values, y: grid.ys.values, z: v, colorscale: "Viridis", reversescale: painter.sign < 0, showscale: false, hovertemplate: `${x} %{x}<br>${y} %{y}<br>%{z:.2f}<extra></extra>` }]}
            layout={{ margin: { l: 0, r: 0, t: 0, b: 0 }, paper_bgcolor: "rgba(0,0,0,0)", font: { color: "#9aa0a6", size: 11 }, scene: { camera: { eye: { x: -1.5, y: -1.6, z: 0.95 } }, xaxis: { title: { text: x } }, yaxis: { title: { text: y } }, zaxis: { title: { text: labelOf(goal, result) } } } }} />
            : <Squares result={result} grid={grid} v={v} peak={peak} lo={lo} hi={hi} painter={painter} plain={!!prefs.plain} label={`${labelOf(goal, result)} by ${names.length > 1 ? `${x} and ${y}` : x}`} across={axis(0)} up={axis(1)} />}
          <div className="sw-foot">
            {view === "map" ? <Scale lo={lo} hi={hi} show={painter.show} centred={painter.centred} sign={painter.sign} /> : null}
            {view === "map" && m.plateau.status === "plateau" && grid.top.some((r) => r.some((c) => c?.plateau === true)) ? <span><i data-key="plateau" />Plateau</span> : null}
            {view === "map" && peak?.some((r) => r.some(Boolean)) ? <span><i data-key="peak" />Lone peak</span> : null}
            {view === "map" && paint !== "tries" && grid.top.some((r, i) => r.some((c, j) => !c && grid.all[i][j].length)) ? <span><i data-key="out" />Ruled out</span> : null}
            {paint === "tries" && empty ? <span className="num">{empty} of {grid.all.length * grid.all[0].length} squares empty</span> : null}
            {rest.length ? <label className="sw-rest">{rest.join(", ")}<select className="sw-axis" value={over} onChange={(e) => set({ over: e.target.value as Over | "held" })}><option value="best">at their best</option><option value="middle">in the middle</option><option value="worst">at their worst</option><option value="held">held at</option></select></label> : null}
          </div>
          {over === "held" || paint === "year" ? <div className="sw-held">
            {over === "held" ? rest.map((n) => { const a = axes[n], k = a.at(held[n]); return <label key={n} className="rs-field rs-slide">{n}<input type="range" className="range" style={{ ["--fill" as string]: `${(k / Math.max(1, a.values.length - 1)) * 100}%` }} min={0} max={a.values.length - 1} value={k} aria-valuetext={a.labels[k]} onChange={(e) => set({ held: { ...held, [n]: a.values[Number(e.target.value)] } })} /><b className="num">{a.labels[k]}</b></label>; }) : null}
            {paint === "year" ? <div className="rs-field rs-slide"><button type="button" className="btn sm ghost icon" aria-label={playing ? "Pause" : "Play the years"} onClick={() => setPlaying(!playing)}>{playing ? <Pause size={12} /> : <Play size={12} />}</button><input type="range" className="range" style={{ ["--fill" as string]: `${(year / Math.max(1, years.length - 1)) * 100}%` }} aria-label="Year" min={0} max={years.length - 1} value={year} aria-valuetext={years[year]} onChange={(e) => { setPlaying(false); setYear(Number(e.target.value)); }} /><b className="num">{years[year]}</b></div> : null}
          </div> : null}
        </>}
      <Picked result={result} />
    </div>
  );
}

/** The colours of a map and the values at their ends. */
function Scale({ lo, hi, show, centred, sign = 1, children }: { lo: number; hi: number; show: (v: number) => string; centred?: boolean; sign?: Sign; children?: React.ReactNode }) {
  const end = Math.max(Math.abs(lo), Math.abs(hi));
  return lo <= hi ? <span className="sw-scale num">{children}{show(centred ? -end : lo)}<i>{STEPS.map((k) => <b key={k} style={{ background: centred ? diverging((sign * (k - 5)) / 4) : `var(--q${sign > 0 ? k : 10 - k})` }} />)}</i>{show(centred ? end : hi)}</span> : null;
}
const STEPS = [1, 2, 3, 4, 5, 6, 7, 8, 9];

function Squares({ result, grid, v, peak, lo, hi, painter, plain, label, across, up }: { result: FeatureResult; grid: Grid; v: (number | null)[][]; peak: boolean[][] | null; lo: number; hi: number; painter: Paint; plain: boolean; label: string; across: React.ReactNode; up: React.ReactNode }) {
  const id = useId(), m = metaOf(result), [picked, setPicked] = usePicked(result), peek = usePeeking(), run = useBacktest(result), box = useRef<HTMLTableElement>(null);
  const [cursor, setCursor] = useState<At | null>(null), [drag, setDrag] = useState<[At, At] | null>(null), live = useRef<[At, At] | null>(null);
  const place = (e: { target: EventTarget }): At | null => { const td = (e.target as Element).closest<HTMLElement>("td[data-at]"); return td ? (td.dataset.at!.split(",").map(Number) as At) : null; };
  const within = (i: number, j: number, d: [At, At]) => i >= Math.min(d[0][0], d[1][0]) && i <= Math.max(d[0][0], d[1][0]) && j >= Math.min(d[0][1], d[1][1]) && j <= Math.max(d[0][1], d[1][1]);
  const inside = (d: [At, At]) => grid.all.flatMap((r, i) => r.flatMap((list, j) => (within(i, j, d) ? list.map((c) => c.trial as number) : [])));
  const start = (e: PointerEvent) => {
    const at = place(e); if (!at || e.button || e.pointerType === "touch") return;
    live.current = [at, at];
    window.addEventListener("pointerup", (u) => { const d = live.current; live.current = null; setDrag(null); if (d && (d[0][0] !== d[1][0] || d[0][1] !== d[1][1])) setPicked(u.shiftKey ? [...new Set([...picked, ...inside(d)])] : inside(d)); }, { once: true });
  };
  const over = (e: PointerEvent) => { const at = place(e), d = live.current; if (!d) return peek.on.onPointerMove(e); if (at && (at[0] !== d[1][0] || at[1] !== d[1][1])) { live.current = [d[0], at]; setDrag(live.current); peek.hide(); } };
  const pick = (i: number, j: number, add: boolean) => { const t = grid.top[i][j]?.trial as number | undefined; setCursor([i, j]); if (t) setPicked(add ? toggled(picked, t) : picked.length === 1 && picked[0] === t ? [] : [t]); };
  const go = (at: At) => { setCursor(at); const el = document.getElementById(`${id}-${at[0]}-${at[1]}`); if (el) { el.scrollIntoView({ block: "nearest", inline: "nearest" }); peek.show(grid.top[at[0]][at[1]]?.trial as number, el); } };
  const home = (): At => { const t = picked[0] ?? chosenOf(result); for (const [i, r] of grid.top.entries()) for (const [j, c] of r.entries()) if (c?.trial === t) return [i, j]; return [grid.ys.values.length - 1, 0]; };
  const onKey = (e: KeyboardEvent) => {
    if (e.metaKey || e.ctrlKey || e.altKey || e.target !== box.current) return;
    const at = cursor ?? home(), top = grid.top[at[0]][at[1]], by = ({ ArrowUp: [1, 0], ArrowDown: [-1, 0], ArrowLeft: [0, -1], ArrowRight: [0, 1] } as Record<string, At>)[e.key], key = e.key.toLowerCase();
    if (by) go([Math.max(0, Math.min(grid.ys.values.length - 1, at[0] + by[0])), Math.max(0, Math.min(grid.xs.values.length - 1, at[1] + by[1]))]);
    else if (key === "enter") { if (top) run(top); }
    else if (key === "s") { if (top && m.strategy?.id && !failed(top)) void save(result, paramsOf(result, top)); }
    else if (key === "c") pick(at[0], at[1], true);
    else if (key === " ") pick(at[0], at[1], false);
    else if (key === "escape") { setPicked([]); peek.hide(); }
    else return;
    e.preventDefault(); e.stopPropagation();
  };
  const flat = (i: number, j: number) => m.plateau.status === "plateau" && grid.top[i]?.[j]?.plateau === true, chosen = new Set(picked);
  const edge = (i: number, j: number) => (flat(i, j) ? [!flat(i + 1, j) && "t", !flat(i, j + 1) && "r", !flat(i - 1, j) && "b", !flat(i, j - 1) && "l"].filter(Boolean).join(" ") || undefined : undefined);
  return (
    <div className="rs-scroll">
      {/* oxlint-disable-next-line jsx-a11y/no-noninteractive-element-to-interactive-role -- a table worked with the arrow keys is the ARIA grid pattern */}
      <table ref={box} className="sw-map" role="grid" tabIndex={0} aria-label={label} aria-keyshortcuts="Enter S C Escape" aria-activedescendant={cursor ? `${id}-${cursor[0]}-${cursor[1]}` : undefined} onKeyDown={onKey} onPointerDown={(e) => { peek.hide(); start(e); }} onPointerMove={over} onPointerLeave={peek.hide}
        onFocus={(e) => { if (e.target === box.current && box.current?.matches(":focus-visible")) go(cursor ?? home()); }} onBlur={() => { setCursor(null); peek.hide(); }} onClick={(e) => { const at = place(e); if (at) pick(at[0], at[1], e.shiftKey || e.metaKey || e.ctrlKey); }}>
        <tbody>{[...grid.ys.values.keys()].reverse().map((i) => <tr key={i}><th scope="row">{grid.ys.labels[i]}</th>{v[i].map((x, j) => {
          const top = grid.top[i][j], c = x === null ? null : colourOf(x, lo, hi, painter.centred, painter.sign), hit = chosen.size ? grid.all[i][j].find((s) => chosen.has(s.trial as number)) : undefined;
          return <td key={j} id={`${id}-${i}-${j}`} data-at={`${i},${j}`} data-trial={top ? (top.trial as number) : undefined} data-empty={!grid.all[i][j].length || undefined} data-out={(grid.all[i][j].length > 0 && !top) || undefined} data-strong={c?.strong} data-edge={edge(i, j)} data-cursor={(cursor?.[0] === i && cursor[1] === j) || undefined} data-in={(drag ? within(i, j, drag) : !!hit) || undefined}
            aria-selected={!!hit} aria-label={`${grid.xs.labels[j]}${grid.ys.labels[i] ? `, ${grid.ys.labels[i]}` : ""}: ${x === null ? "no result" : painter.show(x)}`} style={{ background: c?.fill, ...(hit && !drag ? { "--pick": pickColour(picked, hit.trial as number) } : {}) } as React.CSSProperties}>{x === null || plain ? "" : painter.show(x)}{peak?.[i][j] ? <i /> : null}</td>;
        })}</tr>)}</tbody>
        <tfoot><tr><th scope="col">{up}</th>{grid.xs.labels.map((l, k) => <th key={k} scope="col">{l}</th>)}</tr><tr><th /><th colSpan={grid.xs.labels.length}>{across}</th></tr></tfoot>
      </table>
      <Peek result={result} owner={peek.owner} />
    </div>
  );
}

type Small = { title?: string; x: string; y: string; v: (number | null)[][] };
/** One map without its controls: one shape per shade, so a wall of forty stays a few hundred elements. */
function Shades({ v, lo, hi, centred, sign }: { v: Small["v"]; lo: number; hi: number; centred: boolean; sign: Sign }) {
  const shades = new Map<string, string>();
  v.forEach((r, i) => r.forEach((z, j) => { if (z !== null) { const f = colourOf(z, lo, hi, centred, sign).fill; shades.set(f, `${shades.get(f) ?? ""}M${j},${v.length - 1 - i}h1v1h-1z`); } }));
  return <svg viewBox={`0 0 ${v[0].length} ${v.length}`} preserveAspectRatio="none" aria-hidden>{[...shades].map(([f, d]) => <path key={f} d={d} fill={f} />)}</svg>;
}
/** A map to read and not to work on, with its own scale. */
export function SmallMap({ title, x, y, ranges, v, span, centred = false, sign = 1, show, scale }: Small & { span: [number, number]; centred?: boolean; sign?: Sign; ranges?: Record<string, readonly [number, number, ...unknown[]]>; show: (v: number) => string; scale?: boolean }) {
  const named = (n: string) => { const r = ranges?.[n]; return r ? `${n}, ${valueText(n, r[0])} to ${valueText(n, r[1])}` : n; };
  return <figure className="sw-small">{title ? <figcaption className="num">{title}</figcaption> : null}<span className="num">{x === y ? "" : named(y)}</span><Shades v={v} lo={span[0]} hi={span[1]} centred={centred} sign={sign} /><span className="num">{named(x)}</span>{scale ? <div><Scale lo={span[0]} hi={span[1]} show={show} centred={centred} sign={sign} /></div> : null}</figure>;
}
/** Small maps on one colour scale; one opens as the big map. The arrow keys step through them. */
function Wall({ maps, centred = false, sign = 1, show, label }: { maps: (Small & { key: string; open: () => void })[]; centred?: boolean; sign?: Sign; show: (v: number) => string; label?: string }) {
  const [lo, hi] = extent(maps.flatMap((p) => p.v));
  return <><div className="sw-wall" role="toolbar" aria-label="Maps" onKeyDown={(e) => { const s = { ArrowRight: 1, ArrowDown: 1, ArrowLeft: -1, ArrowUp: -1 }[e.key]; if (!s) return; e.preventDefault(); const all = [...e.currentTarget.querySelectorAll("button")]; all[(all.indexOf(e.target as HTMLButtonElement) + s + all.length) % all.length]?.focus(); }}>{maps.map(({ key, title, x, y, v, open }) => <button key={key} type="button" aria-label={`Open ${title ?? `${x} and ${y}`}`} onClick={open} data-title={title ? "" : undefined}>
    {title ? <b className="num">{title}</b> : <span>{y}</span>}<Shades v={v} lo={lo} hi={hi} centred={centred} sign={sign} />{title ? null : <span>{x}</span>}
  </button>)}</div><div className="sw-foot"><Scale lo={lo} hi={hi} show={show} centred={centred} sign={sign}>{label}</Scale></div></>;
}
function Pairs({ result, goal, over, open }: { result: FeatureResult; goal: string; over: Over; open: (x: string, y: string) => void }) {
  const sign = signOf(goal, result);
  const maps = useMemo(() => { const { parameters, ranges } = metaOf(result); return parameters.flatMap((x, i) => parameters.slice(i + 1).map((y) => ({ key: `${x} ${y}`, x, y, v: gridOf(cellsOf(result), ranges, x, y, goal, over, {}, sign).top.map((r) => r.map((c) => (c ? (c[goal] as number) : null))) }))); }, [result, goal, over, sign]);
  return <Wall sign={sign} show={fmt(goal, result)} maps={maps.map((p) => ({ ...p, open: () => open(p.x, p.y) }))} />;
}
