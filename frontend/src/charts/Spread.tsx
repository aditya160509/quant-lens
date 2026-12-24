"use client";

import { bin, quantileSorted, scaleLinear } from "d3";
import { memo, useMemo, useState } from "react";
import { usePicked } from "./ChartScope";
import { AxisLabel, AxisX, Readout, ReadoutRow, ReadoutTitle, SERIES, Svg, crisp, fmtTick, robustExtent, useWidth } from "./core";

export type SpreadGroup = { label: string; values: number[] };
const ROW = 34, TOP = 6;

/** The spread of values in each group, one row a group: a box, a violin, or every value as a dot. */
function SpreadImpl({ groups, kind = "box", xLabel, format = fmtTick, refX, colors, most = 24 }: { groups: SpreadGroup[]; kind?: "box" | "violin" | "dots"; xLabel?: string; format?: (v: number) => string; refX?: { x: number; label?: string }; colors?: Record<string, string>; most?: number }) {
  const [ref, width] = useWidth<HTMLDivElement>();
  const [hover, setHover] = useState<number | null>(null);
  const rows = useMemo(() => groups.slice(0, most).flatMap((g) => {
    const v = g.values.filter(Number.isFinite).sort((a, b) => a - b);
    return v.length ? [{ label: g.label, v, q: [0.05, 0.25, 0.5, 0.75, 0.95].map((p) => quantileSorted(v, p) as number) }] : [];
  }), [groups, most]);
  const names = useMemo(() => rows.map((r) => r.label), [rows]), { lit, pick } = usePicked(names);
  if (!rows.length) return <p className="chart-empty">No numbers to draw.</p>;
  const left = Math.min(170, Math.max(48, ...rows.map((r) => r.label.length * 6.6 + 14)), width * 0.4), right = Math.max(left + 40, width - 12), height = TOP + rows.length * ROW + 34, bottom = height - 32;
  const [lo, hi] = robustExtent(rows.flatMap((r) => r.v).concat(refX ? [refX.x] : []), 0.05, 0.005);
  const x = scaleLinear().domain([lo, hi]).range([left, right]).nice(), [a, b] = x.domain(), at = (v: number) => x(Math.max(a, Math.min(b, v)));
  const tone = (label: string, i: number) => colors?.[label] ?? (rows.length > 6 ? "var(--accent)" : SERIES[i % SERIES.length]);
  const h = hover === null ? null : rows[hover];
  return (
    <div ref={ref} style={{ position: "relative" }}>
      {width > 0 ? <Svg width={width} height={height} label={`${xLabel ?? "Values"} by group: ${rows.map((r) => `${r.label}, middle ${format(r.q[2])}`).join("; ")}`} onPointerLeave={() => setHover(null)}
        onPointerMove={(e) => { const i = Math.floor((e.clientY - e.currentTarget.getBoundingClientRect().top - TOP) / ROW); setHover(i >= 0 && i < rows.length ? i : null); }}>
        {x.ticks(Math.max(2, Math.floor((right - left) / 90))).map((t) => <line key={t} x1={crisp(x(t))} x2={crisp(x(t))} y1={TOP} y2={bottom} stroke={t === 0 ? "var(--line-3)" : "var(--grid)"} />)}
        {rows.map((r, i) => {
          const y = TOP + i * ROW + ROW / 2, c = tone(r.label, i), dim = lit ? (lit.has(r.label) ? 1 : 0.3) : hover === null || hover === i ? 1 : 0.45;
          return (
            <g key={r.label + i} opacity={dim} onClick={pick ? (e) => pick(r.label, e.shiftKey || e.metaKey) : undefined} style={pick ? { cursor: "pointer" } : undefined}>
              <rect x={0} y={y - ROW / 2} width={width} height={ROW} fill="transparent" />
              <text x={left - 12} y={y} dy="0.32em" textAnchor="end" fontSize={11.5} fill="var(--text-2)" style={{ fontFamily: "var(--font)" }}>{r.label.length > 26 ? `${r.label.slice(0, 25)}…` : r.label}</text>
              {kind === "box" ? <>
                <line x1={at(r.q[0])} x2={at(r.q[4])} y1={crisp(y)} y2={crisp(y)} stroke={c} strokeOpacity={0.7} />
                <rect x={at(r.q[1])} y={y - 9} width={Math.max(1, at(r.q[3]) - at(r.q[1]))} height={18} rx={3} fill={c} fillOpacity={0.24} stroke={c} />
              </> : kind === "violin" ? <Violin v={r.v} at={at} y={y} color={c} a={a} b={b} /> : <Dots v={r.v} at={at} y={y} color={c} />}
              <line x1={at(r.q[2])} x2={at(r.q[2])} y1={y - 9} y2={y + 9} stroke="var(--text)" strokeWidth={1.6} />
            </g>
          );
        })}
        {refX ? <g><line x1={crisp(x(refX.x))} x2={crisp(x(refX.x))} y1={TOP} y2={bottom} stroke="var(--warn)" strokeDasharray="4 3" />{refX.label ? <text x={x(refX.x) + 5} y={TOP + 9} fontSize={10.5} fill="var(--warn)" style={{ fontFamily: "var(--font)" }}>{refX.label}</text> : null}</g> : null}
        <AxisX scale={x} y={bottom} ticks={Math.max(2, Math.floor((right - left) / 90))} format={format} spine />
        {xLabel ? <AxisLabel x={right} y={height - 1} anchor="end">{xLabel}</AxisLabel> : null}
      </Svg> : <div style={{ height }} />}
      {h && hover !== null ? <Readout x={at(h.q[2])} y={TOP + hover * ROW} width={width}><ReadoutTitle aside={`${h.v.length}`}>{h.label}</ReadoutTitle><ReadoutRow label="Middle" value={format(h.q[2])} /><ReadoutRow label="Half between" value={`${format(h.q[1])} to ${format(h.q[3])}`} /><ReadoutRow label="Nine in ten" value={`${format(h.q[0])} to ${format(h.q[4])}`} /></Readout> : null}
      {groups.length > most ? <p className="chart-empty">First {most} of {groups.length} groups</p> : null}
    </div>
  );
}

function Violin({ v, at, y, color, a, b }: { v: number[]; at: (v: number) => number; y: number; color: string; a: number; b: number }) {
  const path = useMemo(() => {
    const bins = bin().domain([a, b]).thresholds(28)(v), n = bins.map((_, i) => (bins[i - 1]?.length ?? 0) * 0.25 + bins[i].length * 0.5 + (bins[i + 1]?.length ?? 0) * 0.25), top = Math.max(...n, 1);
    const pts = bins.map((x, i) => [at(((x.x0 ?? 0) + (x.x1 ?? 0)) / 2), (n[i] / top) * 13] as const).filter(([, w], i) => w > 0 || (n[i - 1] ?? 0) > 0 || (n[i + 1] ?? 0) > 0);
    return pts.length ? `M${pts.map(([px, w]) => `${px},${y - w}`).join("L")}L${pts.toReversed().map(([px, w]) => `${px},${y + w}`).join("L")}Z` : "";
  }, [v, at, y, a, b]);
  return <path d={path} fill={color} fillOpacity={0.24} stroke={color} strokeWidth={1.2} strokeLinejoin="round" />;
}

function Dots({ v, at, y, color }: { v: number[]; at: (v: number) => number; y: number; color: string }) {
  const shown = v.length > 600 ? v.filter((_, i) => i % Math.ceil(v.length / 600) === 0) : v;
  return <g fill={color} fillOpacity={shown.length > 200 ? 0.35 : 0.65}>{shown.map((x, i) => <circle key={i} cx={at(x)} cy={y + ((i * 37) % 9 - 4) * 2.4} r={shown.length > 200 ? 1.8 : 2.6} />)}</g>;
}
export const Spread = memo(SpreadImpl);
