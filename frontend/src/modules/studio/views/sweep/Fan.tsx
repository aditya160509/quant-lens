"use client";

import { scaleLinear, scaleTime } from "d3";
import { memo, useMemo } from "react";
import { crisp, GridY, nearest, parseDate, Svg, useWidth } from "@/charts/core";
import type { FeatureResult } from "@/modules/research/types";
import { indexOf, metaOf, type Cell } from "./shared";
import { toggled, usePicked } from "./state";
import { Peek, usePeeking } from "./Peek";

const M = { top: 10, right: 52, bottom: 24, left: 4 }, TOGETHER = 20;
export type Named = { trial?: number; label: string; colour: string };

/** Many equity lines as one faint fan, with a few named ones on top. Point at the fan for the nearest setting, click to pick it. */
export function Fan({ result, trials, mark, named = [], height = 260 }: { result: FeatureResult; /** Which settings make the fan; all with a line when left out. */ trials?: number[]; mark?: Cell[]; named?: Named[]; height?: number }) {
  const [ref, width] = useWidth<HTMLDivElement>(), [picked, setPicked] = usePicked(result), peek = usePeeking(), m = metaOf(result), { curves } = indexOf(result);
  const times = useMemo(() => (m.curve_dates ?? []).map((d) => parseDate(d) ?? 0), [m.curve_dates]);
  const lines = useMemo(() => (trials ? trials.filter((t) => curves.has(t)).map((t) => [t, curves.get(t)!] as const) : [...curves]), [trials, curves]);
  const [lo, hi] = useMemo(() => lines.reduce(([a, b], [, v]) => [Math.min(a, ...v), Math.max(b, ...v)], [1, 1]), [lines]);
  const x1 = Math.max(80, width - M.right), xs = useMemo(() => scaleTime().domain([times[0] ?? 0, times[times.length - 1] ?? 1]).range([M.left, x1]), [times, x1]), ys = useMemo(() => scaleLinear().domain([lo, hi]).range([height - M.bottom, M.top]).nice(), [lo, hi, height]);
  const path = useMemo(() => { const px = times.map((t) => xs(t).toFixed(1)); return (v: number[]) => v.map((e, i) => `${i ? "L" : "M"}${px[i]},${ys(e).toFixed(1)}`).join(""); }, [times, xs, ys]);
  // A few lines share one path: the browser then draws fifty shapes and not a thousand, and crowded parts still read darker.
  const fan = useMemo(() => Array.from({ length: Math.ceil(lines.length / TOGETHER) }, (_, i) => lines.slice(i * TOGETHER, (i + 1) * TOGETHER).map(([, v]) => path(v)).join("")), [lines, path]);
  const near = (e: React.PointerEvent<SVGSVGElement>) => {
    const b = e.currentTarget.getBoundingClientRect(), i = nearest(times, xs.invert(e.clientX - b.left).getTime()), y = e.clientY - b.top;
    let best: number | null = null, d = 14;
    for (const [t, v] of lines) { const far = Math.abs(ys(v[i]) - y); if (far < d) { d = far; best = t; } }
    return best;
  };
  const tops: Named[] = [...named, ...(mark ?? []).map((c) => ({ trial: c.trial as number, label: "Middle", colour: "var(--c2)" })), ...(trials ? [] : picked.slice(0, 40).map((t) => ({ trial: t, label: "Picked", colour: "var(--c2)" })))].filter((n) => n.trial !== undefined && curves.has(n.trial));
  const cut = m.unseen_from ? parseDate(m.unseen_from) : null, ticks = xs.ticks(Math.max(2, Math.floor(x1 / 110))), show = xs.tickFormat(), ends: number[] = [];
  if (!lines.length) return null;
  return (
    <div ref={ref} style={{ minHeight: height }}>
      {width ? <Svg className="sw-fan" width={width} height={height} label={`${lines.length} equity lines${tops.length ? `, with ${tops.map((n) => n.label.toLowerCase()).join(", ")}` : ""}`}
        onPointerMove={(e) => peek.show(near(e), { x: e.clientX, y: e.clientY })} onPointerLeave={peek.hide} onPointerDown={(e) => { const t = near(e); if (t) setPicked(trials ? [t] : e.shiftKey || e.metaKey || e.ctrlKey ? toggled(picked, t) : [t]); }}>
        <GridY scale={ys} x1={M.left} x2={x1} ticks={4} />
        <Faint paths={fan} opacity={Math.max(0.12, Math.min(0.5, 12 / lines.length))} />
        {cut ? <g><line x1={crisp(xs(cut))} x2={crisp(xs(cut))} y1={M.top} y2={height - M.bottom} stroke="var(--text-4)" strokeDasharray="3 3" /><text x={xs(cut) + 6} y={M.top + 9} className="sw-tick">Unseen</text></g> : null}
        {tops.map((n, i) => <Top key={`${n.trial}${i}`} d={path(curves.get(n.trial!)!)} colour={n.colour} />)}
        {ys.ticks(4).map((t) => <text key={t} x={x1 + 8} y={ys(t)} dy=".32em" className="sw-tick">{t.toFixed(1)}x</text>)}
        {ticks.map((t) => <text key={+t} x={xs(t)} y={height - 7} textAnchor="middle" className="sw-tick">{show(t)}</text>)}
        {tops.filter((n) => n.label !== "Picked").map((n) => { const v = curves.get(n.trial!)!; let y = ys(v[v.length - 1]) - 7; while (ends.some((e) => Math.abs(e - y) < 13)) y -= 13; ends.push(y); return <text key={n.label} x={x1 - 4} y={y} textAnchor="end" className="sw-end" fill={n.colour}>{n.label}</text>; })}
      </Svg> : null}
      <Peek result={result} owner={peek.owner} />
    </div>
  );
}
const Faint = memo(function Faint({ paths, opacity }: { paths: string[]; opacity: number }) { return <g fill="none" stroke="var(--text-3)" strokeOpacity={opacity} strokeLinejoin="round">{paths.map((d, i) => <path key={i} d={d} />)}</g>; });
const Top = memo(function Top({ d, colour }: { d: string; colour: string }) { return <path d={d} fill="none" stroke={colour} strokeWidth={2} strokeLinejoin="round" />; });
