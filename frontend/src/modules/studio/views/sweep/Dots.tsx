"use client";

import { scaleLinear } from "d3";
import { memo, useMemo, useState } from "react";
import { AxisLabel, AxisX, AxisY, crisp, GridX, GridY, Legend, Svg, useWidth } from "@/charts/core";
import type { FeatureResult } from "@/modules/research/types";
import { Peek, usePeeking } from "./Peek";
import { pickColour, toggled, usePicked } from "./state";

export type Dot = { x: number; y: number; trial: number; group: string };
type Line = { label: string; points: { x: number; y: number }[]; colour: string };
const M = { top: 20, right: 12, bottom: 36, left: 52 };

/** Settings as dots. Point at one to see it, click to pick it (Shift adds), or drag a box around several. Arrow keys walk the dots from left to right. */
export function Dots({ result, dots, lines = [], colours, xLabel, yLabel, formatX, formatY, height = 300, diagonal = false }: {
  result: FeatureResult; dots: Dot[]; lines?: Line[]; colours: Record<string, string>; xLabel: string; yLabel: string; formatX: (v: number) => string; formatY: (v: number) => string; height?: number; diagonal?: boolean;
}) {
  const [ref, width] = useWidth<HTMLDivElement>(), [picked, setPicked] = usePicked(result), peek = usePeeking(), [box, setBox] = useState<[number, number, number, number] | null>(null), [at, setAt] = useState<number | null>(null);
  const x1 = Math.max(M.left + 40, width - M.right), y0 = height - M.bottom;
  const { xs, ys, placed, byTrial } = useMemo(() => {
    const span = (v: number[], range: [number, number]) => { const lo = Math.min(...v), hi = Math.max(...v), pad = (hi - lo || Math.abs(hi) || 1) * 0.05; return scaleLinear().domain([lo - pad, hi + pad]).range(range).nice(); };
    const xs = span(dots.map((d) => d.x), [M.left, x1]), ys = span(dots.map((d) => d.y), [y0, M.top]), placed = dots.map((d) => ({ ...d, px: xs(d.x), py: ys(d.y) })).sort((a, b) => a.px - b.px || a.py - b.py);
    return { xs, ys, placed, byTrial: new Map(placed.map((d) => [d.trial, d])) };
  }, [dots, x1, y0]);
  // One shape per colour, whatever the number of settings.
  const layers = useMemo(() => Object.entries(colours).map(([g, colour]) => ({ colour, d: placed.filter((p) => p.group === g).map((p) => `M${p.px.toFixed(1)},${p.py.toFixed(1)}h0`).join("") })), [placed, colours]);
  const size = dots.length > 1500 ? 4 : dots.length > 300 ? 5 : 8, spot = (e: React.PointerEvent<SVGSVGElement>): [number, number] => { const b = e.currentTarget.getBoundingClientRect(); return [e.clientX - b.left, e.clientY - b.top]; };
  const near = ([x, y]: [number, number]) => { let best: (typeof placed)[number] | null = null, d = 14 * 14; for (const p of placed) { const far = (p.px - x) ** 2 + (p.py - y) ** 2; if (far < d) { d = far; best = p; } } return best; };
  const lit = picked.map((t) => byTrial.get(t)).filter((p) => !!p), cursor = at === null ? null : placed[at];
  const [xa, xb] = xs.domain(), [ya, yb] = ys.domain(), lo = Math.max(xa, ya), hi = Math.min(xb, yb), names = Object.entries(colours);
  return (
    <div ref={ref} style={{ minHeight: height }}>
      {names.length > 1 || lines.length ? <div className="sw-legend"><Legend items={[...(names.length > 1 ? names.map(([label, color]) => ({ label, color, dot: true })) : []), ...lines.map((l) => ({ label: l.label, color: l.colour }))]} /></div> : null}
      {width ? <Svg className="sw-dots" width={width} height={height} tabIndex={0} label={`${yLabel} against ${xLabel}, ${dots.length} settings`}
        onPointerDown={(e) => { if (e.button || e.pointerType === "touch") return; const [x, y] = spot(e); setBox([x, y, x, y]); e.currentTarget.setPointerCapture(e.pointerId); peek.hide(); }}
        onPointerMove={(e) => { const [x, y] = spot(e); if (box) { setBox([box[0], box[1], x, y]); return; } const p = near([x, y]); peek.show(p?.trial, { x: e.clientX, y: e.clientY }); }}
        onPointerLeave={peek.hide} onPointerCancel={() => setBox(null)}
        onPointerUp={(e) => {
          const [x, y] = spot(e), [ax, ay] = box ?? [x, y], add = e.shiftKey || e.metaKey || e.ctrlKey; setBox(null);
          const found = Math.hypot(x - ax, y - ay) < 6 ? [near([x, y])?.trial].filter((t) => t !== undefined) : placed.filter((p) => p.px >= Math.min(ax, x) && p.px <= Math.max(ax, x) && p.py >= Math.min(ay, y) && p.py <= Math.max(ay, y)).map((p) => p.trial);
          setPicked(!add ? found : found.length === 1 ? toggled(picked, found[0]) : [...new Set([...picked, ...found])]);
        }}
        onBlur={() => { setAt(null); peek.hide(); }}
        onKeyDown={(e) => {
          const step = { ArrowRight: 1, ArrowUp: 1, ArrowLeft: -1, ArrowDown: -1 }[e.key], b = e.currentTarget.getBoundingClientRect();
          if (step) { const i = at === null ? 0 : Math.max(0, Math.min(placed.length - 1, at + step)); setAt(i); peek.show(placed[i].trial, { x: b.left + placed[i].px, y: b.top + placed[i].py }); }
          else if ((e.key === "Enter" || e.key === " ") && cursor) setPicked(e.shiftKey ? toggled(picked, cursor.trial) : [cursor.trial]);
          else if (e.key.toLowerCase() === "c" && cursor && !e.metaKey && !e.ctrlKey) setPicked(toggled(picked, cursor.trial));
          else if (e.key === "Escape") { setPicked([]); setAt(null); peek.hide(); }
          else return;
          e.preventDefault(); e.stopPropagation();
        }}>
        <GridY scale={ys} x1={M.left} x2={x1} ticks={5} /><GridX scale={xs} y1={M.top} y2={y0} ticks={6} />
        <AxisY scale={ys} x={M.left} ticks={5} format={formatY} /><AxisX scale={xs} y={y0} ticks={width < 480 ? 4 : 6} format={formatX} />
        <AxisLabel x={x1} y={height - 2} anchor="end">{xLabel}</AxisLabel><AxisLabel x={2} y={10}>{yLabel}</AxisLabel>
        {xa < 0 && xb > 0 ? <line x1={crisp(xs(0))} x2={crisp(xs(0))} y1={M.top} y2={y0} stroke="var(--line-3)" /> : null}
        {diagonal && lo < hi ? <line x1={xs(lo)} y1={ys(lo)} x2={xs(hi)} y2={ys(hi)} stroke="var(--text-4)" strokeDasharray="4 4" /> : null}
        <Cloud layers={layers} size={size} dim={picked.length > 0} />
        {lines.map((l) => <path key={l.label} d={l.points.map((p, i) => `${i ? "L" : "M"}${xs(p.x)},${ys(p.y)}`).join("")} fill="none" stroke={l.colour} strokeWidth={1.6} strokeLinejoin="round" />)}
        {lit.map((p) => <circle key={p.trial} cx={p.px} cy={p.py} r={size / 2 + (lit.length > 40 ? 0.5 : 2)} fill={pickColour(picked, p.trial)} stroke="var(--panel)" strokeWidth={lit.length > 40 ? 0 : 1.5} />)}
        {cursor ? <circle cx={cursor.px} cy={cursor.py} r={size / 2 + 4} fill="none" stroke="var(--text)" strokeWidth={1.5} /> : null}
        {box ? <rect x={Math.min(box[0], box[2])} y={Math.min(box[1], box[3])} width={Math.abs(box[2] - box[0])} height={Math.abs(box[3] - box[1])} className="sw-lasso" /> : null}
      </Svg> : null}
      <Peek result={result} owner={peek.owner} />
    </div>
  );
}
const Cloud = memo(function Cloud({ layers, size, dim }: { layers: { colour: string; d: string }[]; size: number; dim: boolean }) {
  return <g fill="none" strokeLinecap="round" strokeWidth={size} strokeOpacity={dim ? 0.22 : 0.7}>{layers.map((l) => <path key={l.colour} d={l.d} stroke={l.colour} />)}</g>;
});
