"use client";

import { scaleLinear } from "d3";
import { useMemo, useState } from "react";
import { crisp, GridY, nearest, Readout, ReadoutRow, ReadoutTitle, Svg, useWidth } from "@/charts/core";
import type { Band } from "./calc";

const H = 190, BARS = 26, M = { top: 8, right: 8, bottom: 20, left: 40 };
/** One parameter: the middle over the others as a line, its spread as a band, and the trades each value made as bars under it. */
export function Curve({ name, band, own, chosen, wide, format, label, alone, onPick }: { name: string; band: Band[]; /** The chosen setting with only this parameter moved. */ own: { x: number; y: number }[]; chosen?: number; wide: boolean; format: (v: number) => string; label: string; /** The only parameter, so there is nothing to spread over. */ alone: boolean; onPick?: (value: number) => void }) {
  const [ref, width] = useWidth<HTMLDivElement>(), [at, setAt] = useState<number | null>(null);
  const low = (b: Band) => (wide ? b.lo : b.q1), high = (b: Band) => (wide ? b.hi : b.q3), x1 = Math.max(M.left + 40, width - M.right), y0 = H - M.bottom - BARS - 6;
  const { xs, ys, trades } = useMemo(() => {
    const y = [...band.flatMap((b) => [wide ? b.lo : b.q1, wide ? b.hi : b.q3, b.mid]), ...own.map((p) => p.y)];
    return { xs: scaleLinear().domain([band[0].value, band[band.length - 1].value]).range([M.left + 8, x1 - 8]), ys: scaleLinear().domain([Math.min(...y), Math.max(...y)]).range([y0, M.top]).nice(), trades: Math.max(1, ...band.map((b) => b.trades ?? 0)) };
  }, [band, own, wide, x1, y0]);
  const path = (p: [number, number][]) => p.map(([x, y], i) => `${i ? "L" : "M"}${xs(x).toFixed(1)},${ys(y).toFixed(1)}`).join(""), values = band.map((b) => b.value), wideBar = Math.min(18, ((x1 - M.left) / band.length) * 0.6), every = Math.ceil(band.length / Math.max(2, Math.floor(width / 44))), b = at === null ? null : band[at], mine = b ? own.find((p) => p.x === b.value) : undefined;
  return (
    <section ref={ref} style={{ position: "relative", minHeight: H + 22 }}><h4>{name}</h4>
      {width ? <Svg width={width} height={H} tabIndex={0} label={`${label} by ${name}`} onPointerMove={(e) => setAt(nearest(values, xs.invert(e.clientX - e.currentTarget.getBoundingClientRect().left)))} onPointerLeave={() => setAt(null)} onClick={() => { if (onPick && at !== null) onPick(band[at].value); }} style={onPick ? { cursor: "pointer" } : undefined} onBlur={() => setAt(null)}
        onKeyDown={(e) => { if (e.key === "Enter" && onPick && at !== null) onPick(band[at].value); const s = { ArrowRight: 1, ArrowLeft: -1 }[e.key]; if (s) { e.preventDefault(); setAt((k) => Math.max(0, Math.min(band.length - 1, (k ?? (s > 0 ? -1 : band.length)) + s))); } }}>
        <GridY scale={ys} x1={M.left} x2={x1} ticks={4} zero={false} />
        {ys.ticks(4).map((t) => <text key={t} x={M.left - 6} y={ys(t)} dy=".32em" textAnchor="end" className="sw-tick">{format(t)}</text>)}
        {chosen !== undefined ? <line x1={crisp(xs(chosen))} x2={crisp(xs(chosen))} y1={M.top} y2={H - M.bottom} stroke="var(--accent-line)" strokeDasharray="3 3" /> : null}
        {alone ? null : <path d={`${path(band.map((v) => [v.value, high(v)]))}${path([...band].reverse().map((v) => [v.value, low(v)])).replace("M", "L")}Z`} fill="var(--text)" fillOpacity={0.08} />}
        <path d={path(band.map((v) => [v.value, v.mid]))} fill="none" stroke={alone ? "var(--accent)" : "var(--text-3)"} strokeWidth={alone ? 2 : 1.5} strokeLinejoin="round" />
        {alone ? null : <path d={path(own.map((p) => [p.x, p.y]))} fill="none" stroke="var(--accent)" strokeWidth={2} strokeLinejoin="round" />}
        {band.map((v, i) => { const h = ((v.trades ?? 0) / trades) * BARS; return <rect key={v.value} x={xs(v.value) - wideBar / 2} y={H - M.bottom - h} width={wideBar} height={h} rx={1.5} fill="var(--text-4)" fillOpacity={at === i ? 0.8 : 0.35} />; })}
        {band.map((v, i) => (i % every ? null : <text key={v.value} x={xs(v.value)} y={H - 6} textAnchor="middle" className="sw-tick">{v.label}</text>))}
        {b ? <g><line x1={crisp(xs(b.value))} x2={crisp(xs(b.value))} y1={M.top} y2={y0} stroke="var(--line-3)" /><circle cx={xs(b.value)} cy={ys(mine?.y ?? b.mid)} r={3.5} fill={mine || alone ? "var(--accent)" : "var(--text-3)"} /></g> : null}
      </Svg> : null}
      {b ? <Readout x={xs(b.value)} y={26} width={width} w={196}><ReadoutTitle>{name} {b.label}</ReadoutTitle>
        {mine && !alone ? <ReadoutRow label="Rest as chosen" value={format(mine.y)} swatch="var(--accent)" /> : null}
        <ReadoutRow label={alone ? label : "Middle"} value={format(b.mid)} />{alone ? null : <ReadoutRow label={wide ? "Lowest to highest" : "Middle half"} value={`${format(low(b))} to ${format(high(b))}`} />}
        {b.trades === null ? null : <ReadoutRow label="Trades" value={String(Math.round(b.trades))} />}</Readout> : null}
    </section>
  );
}
