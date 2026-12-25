"use client";

import { area as d3area, line as d3line, polygonContains, scaleLinear } from "d3";
import { memo, useMemo, useState, type ReactNode } from "react";
import { usePicked } from "./ChartScope";
import { downloadCsv } from "./export";
import { Lasso } from "@/kit/icons";
import { AxisLabel, AxisX, AxisY, GridX, GridY, Legend, Readout, ReadoutRow, ReadoutTitle, SERIES, Svg, crisp, fmtTick, logScale, robustExtent, useWidth } from "./core";

export type XYPoint = { x: number; y: number; label?: string; group?: string; size?: number; emphasis?: boolean; detail?: [string, string][] };

type Props = {
  points: XYPoint[];
  /** Lines drawn through ordered points, e.g. fitted values either side of a cutoff. */
  lines?: { label: string; points: { x: number; y: number }[]; color?: string; dash?: boolean; width?: number; /** Drawn faint and left out of the legend: one of many. */ muted?: boolean }[];
  /** A shaded range behind the lines. */
  band?: { x: number; lo: number; hi: number }[];
  /** Equal steps are equal ratios on that axis, where every value is above zero. */
  logX?: boolean; logY?: boolean;
  limits?: [number | null, number | null];
  xLabel: string;
  yLabel: string;
  height?: number;
  refX?: { x: number; label?: string; color?: string }[];
  refY?: { y: number; label?: string; color?: string }[];
  diagonal?: boolean;
  quadrants?: [string, string, string, string];
  labelPoints?: boolean;
  groupColors?: Record<string, string>;
  formatX?: (v: number) => string;
  formatY?: (v: number) => string;
  robust?: boolean;
  square?: boolean;
  footer?: ReactNode;
  onSelection?: (points: XYPoint[]) => void;
};

const NO_LINES: NonNullable<Props["lines"]> = [];
const NO_REF_X: NonNullable<Props["refX"]> = [];
const NO_REF_Y: NonNullable<Props["refY"]> = [];
const M = { top: 14, right: 16, bottom: 34, left: 52 };

/** Where each label goes: above its point, or below or beside it when another point or label is there. One that fits nowhere is left to the readout. */
function placed(dots: { p: XYPoint; x: number; y: number; r: number }[], right: number) {
  const taken: [number, number, number, number][] = [], out: { p: XYPoint; x: number; y: number; anchor: "start" | "middle" | "end" }[] = [];
  for (const d of [...dots].filter((q) => q.p.label).sort((a, b) => Number(b.p.emphasis ?? false) - Number(a.p.emphasis ?? false))) {
    const w = (d.p.label as string).length * 6, gap = d.r + 4;
    const spots = [[d.x, d.y - gap, "middle"], [d.x, d.y + gap + 8, "middle"], [d.x + gap, d.y + 3.5, "start"], [d.x - gap, d.y + 3.5, "end"]] as const;
    for (const [x, y, anchor] of spots) {
      const left = anchor === "middle" ? x - w / 2 : anchor === "start" ? x : x - w, box: [number, number, number, number] = [left, y - 9, left + w, y + 2];
      if (box[2] > right || taken.some((t) => t[0] < box[2] && t[2] > box[0] && t[1] < box[3] && t[3] > box[1]) || dots.some((q) => q !== d && q.x + q.r > box[0] && q.x - q.r < box[2] && q.y + q.r > box[1] && q.y - q.r < box[3])) continue;
      taken.push(box); out.push({ p: d.p, x, y, anchor }); break;
    }
  }
  return out;
}

/** Scatter plot with optional fitted lines, reference lines, quadrant labels and nearest-point readout. */
function XYPlotImpl({
  points, lines = NO_LINES, xLabel, yLabel, height = 300, refX = NO_REF_X, refY = NO_REF_Y, diagonal = false, quadrants, labelPoints = false,
  groupColors, formatX = fmtTick, formatY = fmtTick, robust = false, square = false, footer, onSelection, band, logX = false, logY = false, limits,
}: Props) {
  const [ref, width] = useWidth<HTMLDivElement>();
  const [selecting, setSelecting] = useState(false);
  const [lasso, setLasso] = useState<[number, number][]>([]);
  const [selected, setSelected] = useState<XYPoint[]>([]);
  const [hoverBin, setHoverBin] = useState<number | null>(null);
  const [hover, setHover] = useState<number | null>(null);
  const groups = useMemo(() => [...new Set(points.map((p) => p.group ?? ""))], [points]);
  const colorOf = (g = "") => groupColors?.[g] ?? (groups.length > 1 ? SERIES[groups.indexOf(g) % SERIES.length] : "var(--s1)");

  const [xd, yd] = useMemo(() => {
    const xsv = [...points.map((p) => p.x), ...(band ?? []).map((b) => b.x), ...lines.flatMap((l) => l.points.map((p) => p.x)), ...refX.map((r) => r.x)];
    const ysv = [...points.map((p) => p.y), ...(band ?? []).flatMap((b) => [b.lo, b.hi]), ...lines.flatMap((l) => l.points.map((p) => p.y)), ...refY.map((r) => r.y)];
    const ext = (v: number[], log: boolean): [number, number] => {
      if (robust) return robustExtent(v, 0.06, 0.01);
      const f = v.filter(Number.isFinite);
      if (!f.length) return [0, 1];
      const lo = Math.min(...f), hi = Math.max(...f);
      if (log && lo > 0) return [lo / 1.05, hi * 1.05];
      const pad = (hi - lo || 1) * 0.08;
      return [lo - pad, hi + pad];
    };
    let xe = ext(xsv, logX);
    // Lines alone start and end at the edge of the plot; only points need room around them.
    if (!points.length && !logX) { const f = xsv.filter(Number.isFinite); if (f.length) xe = [Math.min(...f), Math.max(...f)]; }
    let ye = ext(ysv, logY);
    if (square) { const lo = Math.min(xe[0], ye[0]); const hi = Math.max(xe[1], ye[1]); xe = [lo, hi]; ye = [lo, hi]; }
    return [xe, ye];
  }, [points, lines, refX, refY, robust, square, band, logX, logY]);

  const plotW = Math.max(40, width - M.left - M.right);
  const axis = (log: boolean, d: [number, number], range: [number, number], exact = false) => { if (log && d[0] > 0) return logScale(d, range); const s = scaleLinear().domain(d[1] > d[0] ? d : [d[0] - 1, d[0] + 1]).range(range); return exact ? s : s.nice(); };
  const low = limits?.[0] ?? null, high = limits?.[1] ?? null;
  const xs = axis(logX, xd, [M.left, M.left + plotW], !points.length);
  const ys = low === null && high === null ? axis(logY, yd, [height - M.bottom, M.top]) : scaleLinear().domain([low ?? yd[0], high ?? yd[1]]).range([height - M.bottom, M.top]);
  const names = useMemo(() => points.map((p) => p.label), [points]), { lit, pick } = usePicked(names);
  const named = lines.filter((l) => !l.muted), stops = useMemo(() => (points.length ? [] : [...new Set(lines.filter((l) => !l.muted).flatMap((l) => l.points.map((p) => p.x)))].sort((a, b) => a - b)), [points.length, lines]);
  const [at, setAt] = useState<number | null>(null);
  const inside = (p: { x: number; y: number }) => p.x >= xs.domain()[0] && p.x <= xs.domain()[1] && p.y >= ys.domain()[0] && p.y <= ys.domain()[1];
  const shown = points.filter(inside);
  const hp = hover === null ? null : shown[hover];
  const r = shown.length > 600 ? 1.8 : shown.length > 120 ? 2.6 : 4;

  const density = shown.length > 2000;
  const bins = useMemo(() => {
    if (points.length <= 2000) return [];
    const radius = 9, bins = new Map<string, { x: number; y: number; count: number; members: XYPoint[] }>();
    for (const p of points) {
      if (!inside(p)) continue;
      const px = xs(p.x), py = ys(p.y);
      const q = (Math.sqrt(3) / 3 * px - py / 3) / radius, r = py * 2 / 3 / radius;
      let a = Math.round(q), b = Math.round(r); const c = Math.round(-q - r);
      const da = Math.abs(a - q), db = Math.abs(b - r), dc = Math.abs(c + q + r);
      if (da > db && da > dc) a = -b - c; else if (db > dc) b = -a - c;
      const key = `${a},${b}`, bin = bins.get(key);
      if (bin) { bin.count++; bin.members.push(p); }
      else bins.set(key, { x: radius * Math.sqrt(3) * (a + b / 2), y: radius * 1.5 * b, count: 1, members: [p] });
    }
    return [...bins.values()];
    // Scales are rebuilt from these inputs; pointer state never rebuilds density geometry.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [points, width, height, xd, yd]);
  const selectedSet = useMemo(() => new Set(selected), [selected]);
  const maxBin = Math.max(1, ...bins.map((b) => b.count));
  const choose = (next: XYPoint[]) => { setSelected(next); onSelection?.(next); };
  const pointAt = (e: React.PointerEvent<SVGSVGElement>): [number, number] => { const b = e.currentTarget.getBoundingClientRect(); return [Math.max(M.left, Math.min(M.left + plotW, e.clientX - b.left)), Math.max(M.top, Math.min(height - M.bottom, e.clientY - b.top))]; };
  const onMove = (e: React.PointerEvent<SVGSVGElement>) => {
    const [mx, my] = pointAt(e);
    if (stops.length) { const v = xs.invert(mx); let best = stops[0]; for (const s of stops) if (Math.abs(s - v) < Math.abs(best - v)) best = s; setAt(best); return; }
    if (lasso.length) { const last = lasso[lasso.length - 1]; if (Math.hypot(mx - last[0], my - last[1]) > 3) setLasso([...lasso, [mx, my]]); return; }
    if (density) { let best = -1, distance = 14 * 14; bins.forEach((b, i) => { const d = (b.x - mx) ** 2 + (b.y - my) ** 2; if (d < distance) { best = i; distance = d; } }); setHoverBin(best < 0 ? null : best); return; }
    let best = -1, bestD = 24 * 24;
    shown.forEach((p, i) => { const dx = xs(p.x) - mx, dy = ys(p.y) - my, d = dx * dx + dy * dy; if (d < bestD) { bestD = d; best = i; } });
    setHover(best >= 0 ? best : null);
  };

  const [xa, xb] = xs.domain();
  const [ya, yb] = ys.domain();

  return (
    <div ref={ref} style={{ position: "relative" }}>
      {(groups.length > 1 && !density) || named.length > 1 || (named.length && points.length) || density || onSelection || points.length > 60 ? <div className="xy-top">
      {(groups.length > 1 && !density) || named.length > 1 || (named.length && points.length) ? (
          <Legend items={[...groups.filter(Boolean).map((g) => ({ label: g, color: colorOf(g), dot: true })), ...lines.map((l, i) => ({ label: l.label, color: l.color ?? SERIES[(i + 1) % SERIES.length], dash: l.dash, muted: l.muted })).filter((l) => !l.muted)]} />
      ) : null}
        {density ? <span className="xy-n">{shown.length.toLocaleString()} observations, up to {maxBin} in a cell</span> : null}
        {onSelection || points.length > 60 ? <span className="ts-tools" role="group" aria-label="Scatter selection" data-on={selected.length > 0 || undefined}>
          {selected.length ? <><button type="button" className="btn sm ghost" onClick={() => choose([])}>Clear</button><button type="button" className="btn sm ghost" onClick={() => downloadCsv(selected.map(({ x, y, label, group }) => ({ x, y, label, group })), "scatter-selection")}>Export {selected.length}</button></> : null}
          <button type="button" className="btn sm ghost" title="Draw round the points to select" aria-pressed={selecting} onClick={() => { setSelecting(!selecting); setLasso([]); }}><Lasso size={13} />Select</button>
        </span> : null}
      </div> : null}
      {width > 0 ? (
        <Svg width={width} height={height} label={`${yLabel} against ${xLabel}. ${shown.length} observations${density ? ", hexagonal density" : ""}.`} tabIndex={0}
          onFocus={() => setHover(shown.length ? 0 : null)} onBlur={() => setHover(null)}
          onKeyDown={(e) => { if (["ArrowLeft", "ArrowRight", "Home", "End", "Escape", " "].includes(e.key)) { e.preventDefault(); if (e.key === "Escape") { setLasso([]); setSelecting(false); setHover(null); choose([]); } else if (e.key === " " && hp) choose(selected.includes(hp) ? selected.filter((p) => p !== hp) : [...selected, hp]); else setHover(e.key === "Home" ? 0 : e.key === "End" ? shown.length - 1 : Math.max(0, Math.min(shown.length - 1, (hover ?? 0) + (e.key === "ArrowLeft" ? -1 : 1)))); } }}
          onPointerMove={onMove} onPointerLeave={() => { setHover(null); setHoverBin(null); setAt(null); }} onClick={pick && hp?.label && !selecting ? (e) => pick(hp.label as string, e.shiftKey || e.metaKey) : undefined}
          onPointerDown={(e) => { if (selecting && e.button === 0) { e.preventDefault(); setLasso([pointAt(e)]); e.currentTarget.setPointerCapture(e.pointerId); } }}
          onPointerUp={() => { if (lasso.length >= 3) choose(shown.filter((p) => polygonContains(lasso, [xs(p.x), ys(p.y)]))); setLasso([]); }} onPointerCancel={() => setLasso([])} style={{ touchAction: selecting ? "none" : "auto", cursor: selecting ? "crosshair" : "default" }}>
          <GridY scale={ys} x1={M.left} x2={M.left + plotW} ticks={5} />
          <GridX scale={xs} y1={M.top} y2={height - M.bottom} ticks={6} />
          {xa < 0 && xb > 0 ? <line x1={crisp(xs(0))} x2={crisp(xs(0))} y1={M.top} y2={height - M.bottom} stroke="var(--line-3)" /> : null}
          <AxisY scale={ys} x={M.left} ticks={5} format={formatY} spine />
          <AxisX scale={xs} y={height - M.bottom} ticks={6} format={formatX} spine />
          <AxisLabel x={M.left + plotW} y={height - 2} anchor="end">{xLabel}</AxisLabel>
          <AxisLabel x={M.left} y={M.top - 4}>{yLabel}</AxisLabel>
          {quadrants ? (
            <g style={{ fontFamily: "var(--font)" }} fontSize={11} fill="var(--text-4)">
              <text x={M.left + plotW - 6} y={M.top + 14} textAnchor="end">{quadrants[0]}</text>
              <text x={M.left + 6} y={M.top + 14}>{quadrants[1]}</text>
              <text x={M.left + 6} y={height - M.bottom - 8}>{quadrants[2]}</text>
              <text x={M.left + plotW - 6} y={height - M.bottom - 8} textAnchor="end">{quadrants[3]}</text>
            </g>
          ) : null}
          {diagonal ? <line x1={xs(Math.max(xa, ya))} y1={ys(Math.max(xa, ya))} x2={xs(Math.min(xb, yb))} y2={ys(Math.min(xb, yb))} stroke="var(--text-3)" strokeDasharray="4 4" /> : null}
          {refX.map((l, i) => (
            <g key={`rx${i}`}>
              <line x1={crisp(xs(l.x))} x2={crisp(xs(l.x))} y1={M.top} y2={height - M.bottom} stroke={l.color ?? "var(--warn)"} strokeDasharray="4 3" />
              {l.label ? <text x={xs(l.x) + 5} y={M.top + 11} fontSize={10.5} fill={l.color ?? "var(--warn)"} style={{ fontFamily: "var(--font)" }}>{l.label}</text> : null}
            </g>
          ))}
          {refY.map((l, i) => (
            <g key={`ry${i}`}>
              <line x1={M.left} x2={M.left + plotW} y1={crisp(ys(l.y))} y2={crisp(ys(l.y))} stroke={l.color ?? "var(--warn)"} strokeDasharray="4 3" />
              {l.label ? <text x={M.left + plotW - 4} y={ys(l.y) - 5} textAnchor="end" fontSize={10.5} fill={l.color ?? "var(--warn)"} style={{ fontFamily: "var(--font)" }}>{l.label}</text> : null}
            </g>
          ))}
          {density ? bins.map((b, i) => <path key={i} d={Array.from({ length: 6 }, (_, j) => { const a = (60 * j - 30) * Math.PI / 180; return `${j ? "L" : "M"}${b.x + 8.5 * Math.cos(a)},${b.y + 8.5 * Math.sin(a)}`; }).join("") + "Z"} fill="var(--accent)" fillOpacity={0.12 + .88 * Math.sqrt(b.count / maxBin)} stroke={b.members.some((p) => selectedSet.has(p)) ? "var(--warn)" : "none"}><title>{b.count} observations</title></path>) : shown.map((p, i) => (
            <circle key={i} cx={xs(p.x)} cy={ys(p.y)} r={p.size ?? (p.emphasis ? r + 2.5 : r)} fill={p.emphasis ? "var(--warn)" : colorOf(p.group)}
              fillOpacity={lit ? (lit.has(p.label ?? "") ? 1 : 0.12) : p.emphasis ? 1 : shown.length > 300 ? 0.35 : 0.75} stroke={p.emphasis ? "var(--panel)" : "none"} strokeWidth={1.5} />
          ))}
          {band?.length ? <path d={d3area<{ x: number; lo: number; hi: number }>().x((p) => xs(p.x)).y0((p) => ys(Math.max(ya, Math.min(yb, p.lo)))).y1((p) => ys(Math.max(ya, Math.min(yb, p.hi))))([...band].sort((a, b) => a.x - b.x)) ?? ""} fill="var(--band)" /> : null}
          {lines.map((l, i) => {
            const d = d3line<{ x: number; y: number }>().x((p) => xs(p.x)).y((p) => ys(p.y))([...l.points].filter(inside).sort((a, b) => a.x - b.x));
            return <path key={`${l.label}${i}`} d={d ?? ""} fill="none" stroke={l.color ?? SERIES[(i + 1) % SERIES.length]} strokeWidth={l.width ?? (l.muted ? 1 : 2)} strokeOpacity={l.muted ? 0.4 : 1} strokeDasharray={l.dash ? "5 4" : undefined} strokeLinejoin="round" />;
          })}
          {at !== null ? <g pointerEvents="none"><line x1={crisp(xs(at))} x2={crisp(xs(at))} y1={M.top} y2={height - M.bottom} stroke="var(--text-3)" strokeDasharray="2 3" />{named.map((l, i) => { const p = l.points.find((q) => q.x === at); return p && inside(p) ? <circle key={i} cx={xs(p.x)} cy={ys(p.y)} r={3.5} fill={l.color ?? SERIES[(lines.indexOf(l) + 1) % SERIES.length]} stroke="var(--panel)" strokeWidth={1.5} /> : null; })}</g> : null}
          {labelPoints && !density ? placed(shown.map((p) => ({ p, x: xs(p.x), y: ys(p.y), r: p.size ?? (p.emphasis ? r + 2.5 : r) })), M.left + plotW).map(({ p, x, y, anchor }, i) => (
            <text key={`l${i}`} x={x} y={y} textAnchor={anchor} fontSize={10.5} fill={p.emphasis ? "var(--text)" : "var(--text-2)"} style={{ fontFamily: "var(--font)" }} fontWeight={p.emphasis ? 600 : 400}>{p.label}</text>
          )) : null}
          {!density && selected.filter(inside).map((p, i) => <circle key={`selected-${i}`} cx={xs(p.x)} cy={ys(p.y)} r={4} fill="none" stroke="var(--warn)" strokeWidth={1.5} />)}
          {lasso.length ? <path d={lasso.map(([x, y], i) => `${i ? "L" : "M"}${x},${y}`).join("") + "Z"} fill="var(--accent)" fillOpacity={.12} stroke="var(--accent)" strokeDasharray="4 3" /> : null}
          {hp ? <circle cx={xs(hp.x)} cy={ys(hp.y)} r={(hp.size ?? r) + 3} fill="none" stroke="var(--text)" strokeWidth={1.5} /> : null}
        </Svg>
      ) : <div style={{ height }} />}
      {at !== null && named.length ? <Readout x={xs(at)} y={M.top + 6} width={width} w={210}><ReadoutTitle>{`${xLabel} ${formatX(at)}`}</ReadoutTitle>{named.slice(0, 8).map((l, i) => { const p = l.points.find((q) => q.x === at); return p ? <ReadoutRow key={i} label={l.label || yLabel} value={formatY(p.y)} swatch={l.color ?? SERIES[(lines.indexOf(l) + 1) % SERIES.length]} /> : null; })}{band?.length ? (() => { const b = band.find((q) => q.x === at); return b ? <ReadoutRow label="Range" value={`${formatY(b.lo)} to ${formatY(b.hi)}`} /> : null; })() : null}</Readout> : null}
      {hp ? (
        <Readout x={xs(hp.x)} y={Math.max(0, ys(hp.y) - 40)} width={width} w={210}>
          {hp.label ? <ReadoutTitle>{hp.label}</ReadoutTitle> : null}
          <ReadoutRow label={xLabel} value={formatX(hp.x)} />
          <ReadoutRow label={yLabel} value={formatY(hp.y)} />
          {hp.group ? <ReadoutRow label="Group" value={hp.group} /> : null}
          {hp.detail?.map(([k, v]) => <ReadoutRow key={k} label={k} value={v} />)}
        </Readout>
      ) : null}
      {density && hoverBin !== null && bins[hoverBin] ? <Readout x={bins[hoverBin].x} y={bins[hoverBin].y} width={width}><ReadoutRow label="Observations" value={String(bins[hoverBin].count)} /></Readout> : null}
      {selected.length ? <div role="status" className="chart-direct-values"><span>{selected.length.toLocaleString()} selected</span><span>{xLabel} {formatX(Math.min(...selected.map((p) => p.x)))} to {formatX(Math.max(...selected.map((p) => p.x)))}</span><span>{yLabel} {formatY(Math.min(...selected.map((p) => p.y)))} to {formatY(Math.max(...selected.map((p) => p.y)))}</span></div> : null}
      {footer}
    </div>
  );
}

export const XYPlot = memo(XYPlotImpl);
