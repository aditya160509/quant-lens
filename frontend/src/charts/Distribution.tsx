"use client";

import { area, bin, quantileSorted, scaleLinear } from "d3";
import { memo, useMemo, useState } from "react";
import { AxisLabel, AxisX, AxisY, Readout, ReadoutRow, ReadoutTitle, Svg, crisp, useWidth } from "./core";

export type SpreadView = "histogram" | "strip" | "box" | "ridge";
type Props = {
  values: number[]; observed?: number | null; tail?: "right" | "left" | "two";
  xLabel?: string; observedLabel?: string; height?: number; format?: (v: number) => string;
  view?: SpreadView; yLabel?: string;
  /** The values are the strategy's own, so they are drawn in its colour and the marker is a plain reference; otherwise they are the crowd and the marker is the strategy. */
  own?: boolean;
  /** Draw the normal curve with the same mean and spread over the histogram. */
  normal?: boolean;
};

/** Clip the bins at the 1st/99th percentile when a few outliers stretch the range; values beyond pile into the end bins. */
export function winsorise(sorted: number[]): { vals: number[]; lo: number; hi: number; under: number; over: number } | null {
  if (sorted.length < 20) return null;
  const lo = quantileSorted(sorted, 0.01) ?? 0, hi = quantileSorted(sorted, 0.99) ?? 0;
  if (!(hi > lo) || sorted[sorted.length - 1] - sorted[0] <= 2 * (hi - lo)) return null;
  return { vals: sorted.map((v) => Math.min(hi, Math.max(lo, v))), lo, hi, under: sorted.filter((v) => v < lo).length, over: sorted.filter((v) => v > hi).length };
}
const tick = (s: string) => s.replace(/\.0+(?=\D|$)/, "");

/** Where many results fall. The strategy is always the accent: its own results are accent bars against a plain line, and a crowd it is compared with is grey, with the strategy as the marked line. */
function DistributionImpl({ values, observed = null, tail = "right", xLabel = "Statistic", observedLabel = "Observed", height = 220, format = (v) => v.toFixed(2), view = "histogram", yLabel, normal = false, own = false }: Props) {
  const [ref, width] = useWidth<HTMLDivElement>();
  const [hover, setHover] = useState<number | null>(null);
  const clean = useMemo(() => values.filter(Number.isFinite).sort((a, b) => a - b), [values]);
  const mark = observed !== null && Number.isFinite(observed) ? observed : null;
  const win = useMemo(() => winsorise(clean), [clean]);
  const { bins, domain, q } = useMemo(() => {
    const body = win?.vals ?? clean;
    const lo = Math.min(body[0] ?? 0, mark ?? Infinity), hi = Math.max(body[body.length - 1] ?? 0, mark ?? -Infinity);
    const pad = (hi - lo || Math.abs(lo) || 1) * 0.08;
    const scale = scaleLinear().domain([lo - pad, hi + pad]).nice();
    return { bins: bin().domain(scale.domain() as [number, number]).thresholds(scale.ticks(Math.min(48, Math.max(12, Math.round(Math.sqrt(clean.length) * 1.8)))))(body), domain: scale.domain(), q: [0.05, 0.25, 0.5, 0.75, 0.95].map((p) => quantileSorted(clean, p) ?? 0) };
  }, [clean, win, mark]);
  const left = view === "histogram" ? 38 : 12, right = Math.max(24, width - 12), bottom = height - 32, top = mark === null && !yLabel ? 12 : 26;
  const x = scaleLinear().domain(domain).range([left, right]);
  const inTail = (v: number) => mark === null ? false : tail === "right" ? v >= mark : tail === "left" ? v <= mark : Math.abs(v) >= Math.abs(mark);
  const body = own ? "var(--accent)" : "var(--text-4)", past = own ? "var(--text-4)" : "var(--text-3)", line = own ? "var(--text-2)" : "var(--accent)";
  const extreme = mark === null ? null : clean.filter(inTail).length;
  // The bars that hold what lies past the ends of the axis.
  const ends = [bins.find((b) => b.length) ?? bins[0], bins.findLast((b) => b.length) ?? bins[0]];
  const hb = hover === null ? null : bins[hover];
  const midY = (top + bottom) / 2;
  const bell = useMemo(() => {
    if (!normal || clean.length < 2) return [];
    const mean = clean.reduce((a, b) => a + b, 0) / clean.length, sd = Math.sqrt(clean.reduce((a, b) => a + (b - mean) ** 2, 0) / (clean.length - 1)), wide = (bins[1]?.x1 ?? 0) - (bins[1]?.x0 ?? 0);
    return sd > 0 ? Array.from({ length: 81 }, (_, i) => { const v = domain[0] + ((domain[1] - domain[0]) * i) / 80; return [v, (clean.length * wide * Math.exp(-0.5 * ((v - mean) / sd) ** 2)) / (sd * Math.sqrt(2 * Math.PI))] as const; }) : [];
  }, [normal, clean, bins, domain]);
  const maxCount = Math.max(1, ...bins.map((b) => b.length), ...bell.map(([, n]) => n));
  const y = scaleLinear().domain([0, maxCount]).range([bottom, top]);
  const ridge = area<(typeof bins)[number]>().x((b) => x(((b.x0 ?? 0) + (b.x1 ?? 0)) / 2)).y0(bottom).y1((b) => y(b.length))(bins);
  const summary = `${xLabel}: ${clean.length} results; middle ${format(q[2])}; nine in ten between ${format(q[0])} and ${format(q[4])}${mark === null ? "" : `; ${observedLabel} ${format(mark)}, ${extreme} at or past it`}.`;
  const flip = mark !== null && x(mark) > width / 2;
  return <div ref={ref} style={{ position: "relative" }}>
    {!clean.length ? <p className="chart-empty">No results to draw.</p> : <>
      {width > 0 ? <Svg width={width} height={height} label={summary} tabIndex={0}
        onFocus={() => setHover(0)} onBlur={() => setHover(null)}
        onKeyDown={(e) => { if (["ArrowLeft", "ArrowRight", "Home", "End", "Escape"].includes(e.key)) { e.preventDefault(); setHover(e.key === "Escape" ? null : e.key === "Home" ? 0 : e.key === "End" ? bins.length - 1 : Math.max(0, Math.min(bins.length - 1, (hover ?? 0) + (e.key === "ArrowLeft" ? -1 : 1)))); } }}
        onPointerMove={(e) => { const v = x.invert(e.clientX - e.currentTarget.getBoundingClientRect().left); const i = bins.findIndex((b, k) => (b.x0 ?? 0) <= v && (v < (b.x1 ?? 0) || (k === bins.length - 1 && v <= (b.x1 ?? 0)))); setHover(i < 0 ? null : i); }} onPointerLeave={() => setHover(null)}>
        {view === "histogram" ? bins.map((b, i) => {
          const count = b.filter(inTail).length, w = Math.max(1, x(b.x1 ?? 0) - x(b.x0 ?? 0) - 1), at = x(b.x0 ?? 0);
          return <g key={i} opacity={hover === null || hover === i ? 1 : 0.6}>{b.length > count ? <rect x={at} y={y(b.length)} width={w} height={y(count) - y(b.length)} fill={body} fillOpacity={own ? 0.8 : 0.55} rx={1.5} /> : null}{count ? <rect x={at} y={y(count)} width={w} height={bottom - y(count)} fill={past} fillOpacity={own ? 0.55 : 0.9} rx={1.5} /> : null}</g>;
        }) : null}
        {view === "histogram" && bell.length ? <path d={bell.map(([v, n], i) => `${i ? "L" : "M"}${x(v)},${y(n)}`).join("")} fill="none" stroke="var(--text-2)" strokeWidth={1.5} strokeDasharray="4 3" /> : null}
        {view === "ridge" ? <path d={ridge ?? ""} fill={body} fillOpacity={0.18} stroke={body} strokeWidth={1.5} /> : null}
        {view === "strip" ? clean.map((v, i) => <circle key={i} cx={x(v)} cy={midY + ((i * 37) % 11 - 5) * 4} r={clean.length > 1000 ? 1 : 2.5} fill={inTail(v) ? past : body} fillOpacity={clean.length > 1000 ? 0.35 : 0.75} />) : null}
        {view === "box" ? <g><line x1={x(q[0])} x2={x(q[4])} y1={midY} y2={midY} stroke="var(--text-2)" />{[q[0], q[4]].map((v, i) => <line key={i} x1={x(v)} x2={x(v)} y1={midY - 14} y2={midY + 14} stroke="var(--text-2)" />)}<rect x={x(q[1])} y={midY - 24} width={Math.max(1, x(q[3]) - x(q[1]))} height={48} rx={3} fill={body} fillOpacity={0.25} stroke={body} /><line x1={x(q[2])} x2={x(q[2])} y1={midY - 24} y2={midY + 24} stroke="var(--text)" strokeWidth={1.5} />{clean.filter((v) => v < q[0] || v > q[4]).map((v, i) => <circle key={i} cx={x(v)} cy={midY} r={2} fill="var(--text-3)" />)}</g> : null}
        {view === "histogram" && win && bins.length ? <>
          {win.under ? <text x={x(ends[0].x0 ?? 0)} y={y(ends[0].length) - 5} fontSize={10} fill="var(--text-3)">under {tick(format(win.lo))}</text> : null}
          {win.over ? <text x={x(ends[1].x1 ?? 0)} y={y(ends[1].length) - 5} textAnchor="end" fontSize={10} fill="var(--text-3)">over {tick(format(win.hi))}</text> : null}
        </> : null}
        {mark !== null ? <g><line x1={crisp(x(mark))} x2={crisp(x(mark))} y1={top - 10} y2={bottom} stroke={line} strokeWidth={own ? 1 : 2} strokeDasharray={own ? "4 3" : undefined} /><text x={x(mark) + (flip ? -7 : 7)} y={top - 6} textAnchor={flip ? "end" : "start"} fontSize={11.5} fontWeight={600} fill={own ? "var(--text-2)" : "var(--accent)"} paintOrder="stroke" stroke="var(--island)" strokeWidth={3} style={{ fontFamily: "var(--font)" }}>{own ? observedLabel : `${observedLabel} ${format(mark)}`}</text></g> : null}
        {view === "histogram" ? <AxisY scale={y} x={left} ticks={Math.min(4, maxCount)} format={(v) => String(v)} spine /> : null}
        {view === "histogram" && yLabel ? <AxisLabel x={left} y={12} anchor="start">{yLabel}</AxisLabel> : null}
        <AxisX scale={x} y={bottom} ticks={Math.max(2, Math.floor(width / 90))} format={(v) => tick(format(v))} spine /><AxisLabel x={right} y={height - 1} anchor="end">{xLabel}</AxisLabel>
      </Svg> : <div style={{ height }} />}
      {hb ? <Readout x={x(((hb.x0 ?? 0) + (hb.x1 ?? 0)) / 2)} y={40} width={width}><ReadoutTitle>{`${format(hb.x0 ?? 0)} to ${format(hb.x1 ?? 0)}`}</ReadoutTitle><ReadoutRow label="Results" value={`${hb.length} of ${clean.length}`} /><ReadoutRow label="Middle" value={format(q[2])} /><ReadoutRow label="Nine in ten" value={`${format(q[0])} to ${format(q[4])}`} />{mark !== null && !own ? <ReadoutRow label={`At or past ${observedLabel.toLowerCase()}`} value={String(extreme)} /> : null}</Readout> : null}
    </>}
  </div>;
}
export const Distribution = memo(DistributionImpl);
