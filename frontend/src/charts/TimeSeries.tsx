"use client";

import { area as d3area, curveMonotoneX, curveStepAfter, line as d3line, scaleLinear, scaleTime } from "d3";
import { memo, useContext, useEffect, useId, useMemo, useRef, useState, type ReactNode } from "react";
import { Camera, Check, MessageSquarePlus, Minus, Pencil, RectangleHorizontal, RotateCcw, TrendingUp, X } from "@/kit/icons";
import { MenuItem, PopMenu, type MenuAt } from "@/workspace/ui";
import { CardCharts, useChartScope } from "./ChartScope";
import { useNotes } from "./annotations";
import { useDataWindow } from "./dataWindow";
import { copyPng } from "./export";
import { DASHES, type Look } from "./look";
import {
  AxisTag, AxisY, GridY, Legend, Readout, ReadoutRow, ReadoutTitle, SERIES, Svg, crisp, fmtDate, fmtTick, logScale, nearest, parseDate, robustExtent, useCrosshair, useWidth,
} from "./core";

type Row = Record<string, unknown>;

export type Series = {
  key: string;
  label: string;
  color?: string;
  kind?: "line" | "area" | "step" | "bars";
  dash?: boolean;
  dots?: boolean;
  width?: number;
  /** Faint lines drawn behind the main series, e.g. placebo paths. Excluded from the legend and readout. */
  muted?: boolean;
  /** Bars in their own colour, where above zero is not good news. */
  plain?: boolean;
  /** Read on its own scale at the left, for a series in another unit. */
  left?: boolean;
  /** How this series' values are written, when not as the rest. */
  format?: (v: number) => string;
};

export type TimeSeriesProps = {
  data: Row[];
  x?: string;
  series: Series[];
  band?: { lo: string; hi: string; color?: string; label?: string };
  refLines?: { y: number; label?: string; color?: string; dash?: boolean }[];
  markers?: { date: string; label: string; color?: string }[];
  regions?: { from: string; to?: string; label?: string; color?: string }[];
  /** Categorical strip under the plot, e.g. a regime label per date. */
  ribbon?: { key: string; label?: string; colors?: Record<string, string> };
  /** Highlight points where this boolean column is true. */
  highlight?: string;
  /** What the readout says about a day besides the values, from this text column. */
  said?: string;
  height?: number;
  format?: (v: number) => string;
  yLabel?: string;
  /** Persist user notes under this key. */
  notesKey?: string;
  legend?: boolean;
  robust?: boolean;
  /** Green fill above zero, red below, like a cumulative PnL chart. Applies to area series. */
  zeroFill?: boolean;
  /** Overlay bars (e.g. daily PnL) on the same axis. */
  bars?: { key: string; label?: string };
  /** Top-right slot beside the legend. */
  toolbar?: ReactNode;
  /** Name each line at its end instead of in a legend, as in a printed figure. */
  directLabels?: boolean;
  /** Equal steps are equal ratios. Ignored while a value is zero or below. */
  log?: boolean;
  /** Fixed ends of the value axis; null leaves an end to the data. */
  limits?: [number | null, number | null];
  /** A dot and its value on every point, for short series. */
  pointLabels?: boolean;
};

/** The lines as the reader wants them; one switched off is left out, unless it is the last. */
function styled(series: Series[], look?: Look): Series[] {
  if (!look?.lines) return series;
  const all = series.map((s) => { const l = s.muted ? undefined : look.lines![s.key]; return l ? { ...s, color: l.color ?? s.color, width: l.width ?? s.width, dash: l.dash ? l.dash === "dash" : s.dash, dots: l.dash === "dot" } : s; }), on = all.filter((s) => s.muted || !look.lines![s.key]?.off);
  return on.some((s) => !s.muted) ? on : all;
}

const M = { top: 12, right: 56, bottom: 26, left: 8 };
const TAG = 19;

/** Pushes tags apart so none covers another, and keeps them inside the plot. */
export function spread(at: number[], gap: number, top: number, bottom: number): number[] {
  const order = at.map((y, i) => [y, i] as const).sort((a, b) => a[0] - b[0]), out = [...at];
  let last = top - gap;
  for (const [y, i] of order) last = out[i] = Math.max(y, last + gap);
  let next = bottom + gap;
  for (const [, i] of order.toReversed()) next = out[i] = Math.min(out[i], next - gap);
  return out;
}

/** At most the first, lowest, highest and last point of each pixel, so 10,000 days draw as fast as 500 and no peak is lost. */
export function thin<T extends { t: number }>(pts: T[], value: (p: T) => number, pixels: number): T[] {
  if (pts.length <= pixels * 3 || pixels < 1) return pts;
  const t0 = pts[0].t, step = (pts[pts.length - 1].t - t0) / pixels || 1, out: T[] = [];
  let i = 0;
  while (i < pts.length) {
    const col = Math.floor((pts[i].t - t0) / step), start = i;
    let lo = i, hi = i;
    for (; i < pts.length && Math.floor((pts[i].t - t0) / step) === col; i++) { if (value(pts[i]) < value(pts[lo])) lo = i; if (value(pts[i]) > value(pts[hi])) hi = i; }
    for (const k of [...new Set([start, lo, hi, i - 1])].sort((a, b) => a - b)) out.push(pts[k]);
  }
  return out;
}
const RIBBON_H = 14;

/**
 * Time-series chart in the terminal style: y axis on the right, crosshair with axis tags,
 * linked hover across charts, drag-to-zoom (double-click resets), event markers, shaded regions,
 * a categorical ribbon and notes pinned to dates.
 */
function TimeSeriesImpl({
  data, x = "date", series: seriesProp, band, refLines: givenLines = [], markers: suppliedMarkers = [], regions = [], ribbon, highlight, said, height = 260,
  format = fmtTick, yLabel, notesKey, legend = true, robust = false, zeroFill = false, bars, toolbar, directLabels = false, log: logGiven = false, limits: givenLimits, pointLabels = false,
}: TimeSeriesProps) {
  const uid = useId();
  const chartScope = useChartScope(), card = useContext(CardCharts), log = card.log ?? logGiven, look = card.look;
  const limits: [number | null, number | null] | undefined = look?.lo !== undefined || look?.hi !== undefined ? [look.lo ?? null, look.hi ?? null] : givenLimits;
  const refLines = useMemo(() => (look?.at === undefined ? givenLines : [...givenLines, { y: look.at, label: format(look.at), color: "var(--text-2)" }]), [givenLines, look?.at]); // eslint-disable-line react-hooks/exhaustive-deps
  const markers: NonNullable<TimeSeriesProps["markers"]> = [...new Map([...suppliedMarkers, ...(chartScope?.events ?? [])].map((m) => [`${m.date}|${m.label}`, m])).values()];
  const series = useMemo<Series[]>(() => styled((bars ? [...seriesProp, { key: bars.key, label: bars.label ?? bars.key, kind: "bars" as const, color: "var(--text-3)" }] : seriesProp).map((s, i) => ({ ...s, color: s.color ?? SERIES[i % SERIES.length] })), look), [seriesProp, bars, look]);
  // The card lists the lines as the chart draws them, so its settings can name each one.
  const tell = useRef(() => undefined as void), sig = seriesProp.map((s) => `${s.key}|${s.label}`).join(";");
  tell.current = () => card.seen?.(seriesProp.flatMap((s, i) => (s.muted ? [] : [{ key: s.key, label: s.label, color: s.color ?? SERIES[i % SERIES.length], dash: !!s.dash, width: s.width ?? 1.6 }])), format);
  useEffect(() => tell.current(), [sig]);
  const [hidden, setHidden] = useState<Set<string>>(() => new Set());
  const toggle = (k: string, additive: boolean) => setHidden((h) => { if (!additive) { const names = series.filter((s) => !s.muted).map((s) => s.key); return names.filter((id) => !h.has(id)).length === 1 && !h.has(k) ? new Set() : new Set(names.filter((id) => id !== k)); } const n = new Set(h); if (n.has(k)) n.delete(k); else n.add(k); return n; });
  const [ref, width] = useWidth<HTMLDivElement>();
  const svgRef = useRef<SVGSVGElement>(null);
  const [localZoom, setLocalZoom] = useState<[number, number] | null>(null);
  const zoom = chartScope?.linked ? chartScope.range : localZoom;
  const setZoom = chartScope?.linked ? chartScope.setRange : setLocalZoom;
  const [drag, setDrag] = useState<{ from: number; to: number } | null>(null);
  const [noting, setNoting] = useState(false);
  const [leveling, setLeveling] = useState(false);
  const [tool, setTool] = useState<"trend" | "rect" | null>(null);
  const [anchor, setAnchor] = useState<{ t: number; y: number } | null>(null);
  const [cursor, setCursor] = useState<{ t: number; y: number } | null>(null);
  const [copied, setCopied] = useState(false);
  const [draw, setDraw] = useState<MenuAt | null>(null);
  const drawing = tool ? (anchor ? "Press where it ends" : "Press where it starts") : leveling ? "Press a level" : noting ? "Press a date" : null;
  const stop = () => { setTool(null); setAnchor(null); setCursor(null); setLeveling(false); setNoting(false); };
  useEffect(() => { if (!drawing) return; const off = (e: KeyboardEvent) => { if (e.key === "Escape") { e.preventDefault(); stop(); } }; window.addEventListener("keydown", off, true); return () => window.removeEventListener("keydown", off, true); }, [drawing]);
  const [draft, setDraft] = useState<{ t: number; text: string } | null>(null);
  const hoverT = useCrosshair((s) => s.t);
  const setHover = useCrosshair((s) => s.set);
  const notes = useNotes((s) => (notesKey ? s.notes[notesKey] : undefined)) ?? [];
  const addNote = useNotes((s) => s.add);
  const removeNote = useNotes((s) => s.remove);

  const rows = useMemo(() => data
    .map((r) => ({ r, t: parseDate(r[x]) }))
    .filter((d): d is { r: Row; t: number } => d.t !== null)
    .sort((a, b) => a.t - b.t), [data, x]);
  const times = useMemo(() => rows.map((d) => d.t), [rows]);
  const register = useDataWindow((s) => s.register);
  const unregister = useDataWindow((s) => s.unregister);
  const seriesRef = useRef({ rows, times, series, format });
  seriesRef.current = { rows, times, series, format };
  const seriesSig = series.filter((s) => !s.muted).map((s, i) => `${s.label}|${s.color ?? SERIES[i % SERIES.length]}`).join(";");
  const dwTitle = yLabel ?? series[0]?.label ?? "Chart";
  useEffect(() => {
    const shown = seriesRef.current.series.filter((s) => !s.muted);
    register({
      chartId: uid, title: dwTitle,
      series: shown.map((s) => ({ label: s.label, color: s.color ?? SERIES[seriesRef.current.series.indexOf(s) % SERIES.length] })),
      valueAt: (t) => {
        const c = seriesRef.current;
        if (!c.times.length || t < c.times[0] || t > c.times[c.times.length - 1]) return shown.map(() => null);
        const row = c.rows[nearest(c.times, t)];
        return shown.map((s) => { const v = row.r[s.key]; return typeof v === "number" && Number.isFinite(v) ? c.format(v) : null; });
      },
    });
    return () => unregister(uid);
  }, [uid, seriesSig, dwTitle, register, unregister]);

  const visible = useMemo(() => (zoom ? rows.filter((d) => d.t >= zoom[0] && d.t <= zoom[1]) : rows), [rows, zoom]);

  const ribbonH = ribbon ? RIBBON_H + 8 : 0;
  const plotH = height - M.top - M.bottom - ribbonH;
  const lefts = series.filter((s) => s.left && !hidden.has(s.key)), x0 = lefts.length ? 52 : M.left;
  const num = (v: unknown) => (typeof v === "number" && Number.isFinite(v) ? v : null);
  // Room for the widest number written at the end of a line.
  const lined = series.filter((s) => !s.muted && !s.left && s.kind !== "bars" && !hidden.has(s.key)), wide = Math.max(0, ...(lined.length > 5 ? lined.slice(0, 1) : lined).map((s) => { const last = visible.findLast((d) => num(d.r[s.key]) !== null); return last ? (s.format ?? format)(num(last.r[s.key])!).length : 0; }));
  const right = Math.max(M.right, Math.min(104, wide * 6.6 + 16)), x1 = Math.max(x0 + 20, width - right);
  const tDomain: [number, number] = zoom ?? [times[0] ?? 0, times[times.length - 1] ?? 1];
  const xs = scaleTime().domain(tDomain).range([x0, x1]);

  const least = limits?.[0] ?? null, most = limits?.[1] ?? null;
  const yDomain = useMemo(() => {
    const vals: number[] = [];
    for (const { r } of visible) {
      for (const s of series) { if (hidden.has(s.key) || s.left) continue; const v = r[s.key]; if (typeof v === "number" && Number.isFinite(v)) vals.push(v); }
      if (band) for (const k of [band.lo, band.hi]) { const v = r[k]; if (typeof v === "number" && Number.isFinite(v)) vals.push(v); }
    }
    for (const l of refLines) vals.push(l.y);
    if (!vals.length) return [0, 1] as [number, number];
    if (robust && !log) return robustExtent(vals, 0.06, 0.005);
    const lo = vals.reduce((a, b) => Math.min(a, b), Infinity), hi = vals.reduce((a, b) => Math.max(a, b), -Infinity);
    if (log && lo > 0) return [lo / 1.05, hi * 1.05] as [number, number];
    const pad = (hi - lo || Math.abs(hi) || 1) * 0.08;
    return [lo - pad, hi + pad] as [number, number];
  }, [visible, series, band, refLines, robust, hidden, log]);
  const logged = log && yDomain[0] > 0 && (least === null || least > 0), fixed = least !== null || most !== null;
  const span: [number, number] = [least ?? yDomain[0], most ?? yDomain[1]];
  const ends = span[1] > span[0] ? span : yDomain, scale = logged ? logScale(ends, [M.top + plotH, M.top]) : scaleLinear().domain(ends).range([M.top + plotH, M.top]);
  const ys = fixed || logged ? scale : scale.nice();
  const leftEnds = useMemo(() => {
    let lo = Infinity, hi = -Infinity;
    for (const { r } of visible) for (const s of series) { const v = r[s.key]; if (s.left && typeof v === "number" && Number.isFinite(v)) { lo = Math.min(lo, v); hi = Math.max(hi, v); } }
    const pad = (hi - lo || Math.abs(hi) || 1) * 0.08;
    return lo <= hi ? [lo - pad, hi + pad] : [0, 1];
  }, [visible, series]);
  const yl = scaleLinear().domain(leftEnds).range([M.top + plotH, M.top]).nice();
  const [yMin, yMax] = ys.domain();
  const clampY = (v: number) => Math.max(yMin, Math.min(yMax, v));

  const yOf = (s: Series, v: number) => (s.left ? yl(v) : ys(clampY(v)));
  const paths = series.map((s, i) => {
    const color = s.color ?? SERIES[i % SERIES.length];
    const all = visible.filter((d) => num(d.r[s.key]) !== null), whole = all.length === visible.length;
    const pts = whole ? thin(all, (d) => d.r[s.key] as number, Math.floor(x1 - x0)) : all;
    const gen = d3line<{ r: Row; t: number }>().x((d) => xs(d.t)).y((d) => yOf(s, num(d.r[s.key]) as number))
      .defined((d) => num(d.r[s.key]) !== null)
      .curve(s.kind === "step" ? curveStepAfter : curveMonotoneX);
    const fill = s.kind === "area" && !zeroFill
      ? d3area<{ r: Row; t: number }>().x((d) => xs(d.t)).y0(ys(Math.max(yMin, Math.min(yMax, 0)))).y1((d) => ys(clampY(num(d.r[s.key]) as number)))
        .defined((d) => num(d.r[s.key]) !== null).curve(curveMonotoneX)(visible)
      : null;
    const zf = s.kind === "area" && zeroFill
      ? (sign: 1 | -1) => d3area<{ r: Row; t: number }>().x((d) => xs(d.t)).y0(ys(clampY(0)))
        .y1((d) => ys(clampY(sign * Math.max(0, sign * (num(d.r[s.key]) as number))))).defined((d) => num(d.r[s.key]) !== null).curve(curveMonotoneX)(visible)
      : null;
    return { s, color, d: gen(whole ? pts : visible) ?? "", fill, pts, zUp: zf?.(1) ?? null, zDn: zf?.(-1) ?? null };
  });
  const bandPath = band
    ? d3area<{ r: Row; t: number }>().x((d) => xs(d.t)).y0((d) => ys(clampY(num(d.r[band.lo]) as number))).y1((d) => ys(clampY(num(d.r[band.hi]) as number)))
      .defined((d) => num(d.r[band.lo]) !== null && num(d.r[band.hi]) !== null).curve(curveMonotoneX)(visible.length > 3 * (x1 - x0) ? visible.filter((_, i) => i % Math.ceil(visible.length / (2 * Math.max(x1 - x0, 1))) === 0 || i === visible.length - 1) : visible)
    : null;

  const ticks = xs.ticks(Math.max(2, Math.floor((x1 - x0) / 110)));
  const tickFmt = xs.tickFormat();

  const pxToT = (px: number) => xs.invert(px).getTime();
  const onMove = (e: React.PointerEvent<SVGSVGElement>) => {
    const r = e.currentTarget.getBoundingClientRect();
    const px = Math.max(x0, Math.min(x1, e.clientX - r.left));
    const t = pxToT(px);
    if (drag) setDrag({ ...drag, to: t });
    if (anchor) setCursor({ t, y: ys.invert(e.clientY - r.top) });
    if (times.length) setHover(times[nearest(times, t)], uid);
  };
  const onDown = (e: React.PointerEvent<SVGSVGElement>) => {
    if (e.button !== 0) return;
    const r = e.currentTarget.getBoundingClientRect();
    const t = pxToT(Math.max(x0, Math.min(x1, e.clientX - r.left)));
    if (noting) { setDraft({ t: times[nearest(times, t)], text: "" }); setNoting(false); return; }
    if (tool && notesKey) {
      const pt = { t, y: ys.invert(e.clientY - r.top) };
      if (!anchor) { setAnchor(pt); setCursor(pt); return; }
      addNote(notesKey, { id: `${tool}-${Date.now()}`, kind: tool, t: anchor.t, text: "", t1: anchor.t, y1: Number(anchor.y.toPrecision(5)), t2: pt.t, y2: Number(pt.y.toPrecision(5)) });
      setAnchor(null); setCursor(null); setTool(null);
      return;
    }
    if (leveling && notesKey) {
      const y = ys.invert(e.clientY - r.top);
      addNote(notesKey, { id: `lvl-${Date.now()}`, t: 0, y: Number(y.toPrecision(4)), text: "" });
      setLeveling(false);
      return;
    }
    setDrag({ from: t, to: t });
    e.currentTarget.setPointerCapture(e.pointerId);
  };
  const onUp = () => {
    if (drag && Math.abs(xs(drag.to) - xs(drag.from)) > 8) setZoom([Math.min(drag.from, drag.to), Math.max(drag.from, drag.to)]);
    setDrag(null);
  };

  const hoverIdx = hoverT !== null && times.length ? nearest(times, hoverT) : null;
  const hovered = hoverIdx !== null && hoverT !== null && hoverT >= tDomain[0] && hoverT <= tDomain[1] ? rows[hoverIdx] : null;
  const isSource = useCrosshair.getState().source === uid;
  const legendSeries = paths.filter((p) => !p.s.muted);
  const visibleSeries = legendSeries.filter((p) => !hidden.has(p.s.key));
  const lastRow = visible[visible.length - 1];
  const legendItems = legend && (directLabels ? legendSeries.length > 6 : legendSeries.length > 1)
    ? legendSeries.map((p) => ({ id: p.s.key, hidden: hidden.has(p.s.key), label: p.s.label, color: p.color, dash: p.s.dash, value: (() => { const v = num((hovered ?? lastRow)?.r[p.s.key]); return v === null ? undefined : (p.s.format ?? format)(v); })() }))
    : null;

  // Where each line ends, written on the axis; past five the numbers would hide each other, so only the first line keeps its own.
  const ended = visibleSeries.filter((p) => p.s.kind !== "bars" && !p.s.left && p.pts.length), told = ended.length > 5 ? ended.slice(0, 1) : ended;
  const lasts = told.map((p) => p.pts[p.pts.length - 1].r[p.s.key] as number), at = spread(lasts.map((v) => ys(clampY(v))), TAG, M.top, M.top + plotH);
  const tags = told.map((p, i) => ({ key: p.s.key, y: at[i], text: (p.s.format ?? format)(lasts[i]), color: p.color }));

  const ribbonValues = ribbon ? [...new Set(rows.map((d) => String(d.r[ribbon.key] ?? "")).filter(Boolean))] : [];
  const ribbonColor = (v: string) => ribbon?.colors?.[v] ?? SERIES[ribbonValues.indexOf(v) % SERIES.length];
  const ribbonTop = M.top + plotH + M.bottom - 2;

  return (
    <div ref={ref} style={{ position: "relative" }}>
      <div style={{ display: "flex", alignItems: "center", flexWrap: "wrap", gap: 8, minHeight: legendItems || notesKey || zoom || toolbar ? 28 : 0, marginBottom: 4 }}>
        {legendItems ? <Legend isolate items={legendItems} onToggle={toggle} /> : null}
        <span className="ts-tools" style={{ marginLeft: "auto", display: "flex", gap: 4, alignItems: "center" }}>
          {toolbar}
          {zoom ? <button className="btn sm ghost" title="Show every date" onClick={() => setZoom(null)}><RotateCcw size={11} />Reset zoom</button> : null}
          {chartScope ? null : <button className="btn sm icon ghost" aria-label="Copy chart as image" title="Copy as image" onClick={async () => { if (svgRef.current && await copyPng(svgRef.current, "chart")) { setCopied(true); setTimeout(() => setCopied(false), 1500); } }}>
            {copied ? <Check size={13} /> : <Camera size={13} />}
          </button>}
          {notesKey ? drawing ? <button className="btn sm" title="Stop drawing" onClick={stop}><X size={12} />{drawing}</button>
            : <button className="btn sm icon ghost" aria-haspopup="menu" aria-label="Draw on the chart" title="Draw" onClick={(e) => { const r = e.currentTarget.getBoundingClientRect(); setDraw({ x: r.right - 160, y: r.bottom + 4 }); }}><Pencil size={13} /></button> : null}
          <PopMenu at={draw} onClose={() => setDraw(null)} width={160}>
            <MenuItem icon={<TrendingUp size={13} />} onClick={() => setTool("trend")}>Trend line</MenuItem>
            <MenuItem icon={<Minus size={13} />} onClick={() => setLeveling(true)}>Level</MenuItem>
            <MenuItem icon={<RectangleHorizontal size={13} />} onClick={() => setTool("rect")}>Box</MenuItem>
            <MenuItem icon={<MessageSquarePlus size={13} />} onClick={() => setNoting(true)}>Note</MenuItem>
          </PopMenu>
        </span>
      </div>
      {width > 0 ? (
        <Svg ref={svgRef} width={width} height={height} label={`${series.map((s) => s.label).join(", ")} over time. Use arrow keys to inspect dates.`} tabIndex={0}
          onFocus={() => { if (visible.length) setHover(visible[visible.length - 1].t, uid); }} onBlur={() => { if (useCrosshair.getState().source === uid) setHover(null, null); }}
          onKeyDown={(e) => { if (["ArrowLeft", "ArrowRight", "Home", "End", "Escape"].includes(e.key) && visible.length) { e.preventDefault(); if (e.key === "Escape") { setHover(null, null); return; } const visibleTimes = visible.map((d) => d.t); const i = hoverT === null ? visibleTimes.length - 1 : nearest(visibleTimes, hoverT); const next = e.key === "Home" ? 0 : e.key === "End" ? visibleTimes.length - 1 : Math.max(0, Math.min(visibleTimes.length - 1, i + (e.key === "ArrowLeft" ? -1 : 1))); setHover(visibleTimes[next], uid); } }}
          onPointerMove={onMove} onPointerLeave={() => { setHover(null, null); }} onPointerDown={onDown} onPointerUp={onUp}
          onDoubleClick={() => setZoom(null)} style={{ cursor: noting || leveling || tool ? "copy" : "crosshair" }}>
          <defs>
            <clipPath id={`${uid}-clip`}><rect x={x0} y={M.top - 2} width={x1 - x0} height={plotH + 4} /></clipPath>
            {paths.filter((p) => p.fill).map((p) => (
              <linearGradient key={p.s.key} id={`${uid}-${p.s.key}-fill`} x1="0" x2="0" y1="0" y2="1">
                <stop offset="0%" stopColor={p.color} stopOpacity={0.28} />
                <stop offset="100%" stopColor={p.color} stopOpacity={0.02} />
              </linearGradient>
            ))}
          </defs>

          {regions.map((rg, i) => {
            const a = parseDate(rg.from);
            const b = rg.to ? parseDate(rg.to) : tDomain[1];
            if (a === null || b === null) return null;
            const xa = Math.max(x0, xs(a));
            const xb = Math.min(x1, xs(b));
            if (xb <= xa) return null;
            return (
              <g key={i}>
                <rect x={xa} y={M.top} width={xb - xa} height={plotH} fill={rg.color ?? "var(--accent)"} fillOpacity={0.07} />
                {rg.label ? <text x={xa + 6} y={M.top + 12} fontSize={10.5} fill="var(--text-3)" style={{ fontFamily: "var(--font)" }}>{rg.label}</text> : null}
              </g>
            );
          })}

          <GridY scale={ys} x1={x0} x2={x1} ticks={5} />
          {lefts.length ? <AxisY scale={yl} x={x0 - 4} ticks={5} format={lefts[0].format ?? format} /> : null}
          {ys.ticks(5).filter((t) => !tags.some((g) => Math.abs(g.y - ys(t)) < 13)).map((t) => (
            <text key={t} x={x1 + 8} y={ys(t)} dy="0.32em" fontSize={10.5} fill="var(--text-3)">{format(t)}</text>
          ))}
          {ticks.map((t) => (
            <text key={t.getTime()} x={xs(t)} y={M.top + plotH + 17} textAnchor="middle" fontSize={10.5} fill="var(--text-3)">{tickFmt(t)}</text>
          ))}
          {yLabel ? <text x={x1 + right - 4} y={M.top - 2} textAnchor="end" fontSize={10.5} fill="var(--text-4)" style={{ fontFamily: "var(--font)" }}>{yLabel}</text> : null}

          <g clipPath={`url(#${uid}-clip)`}>
            {bandPath ? <path d={bandPath} fill={band?.color ?? "var(--band)"} /> : null}
            {notes.filter((n) => n.y !== undefined && !n.kind).map((n) => (
              <g key={n.id}>
                <line x1={x0} x2={x1} y1={crisp(ys(n.y!))} y2={crisp(ys(n.y!))} stroke="var(--accent)" strokeOpacity={0.9} />
                <text x={x1 - 4} y={ys(n.y!) - 4} textAnchor="end" fontSize={10.5} fill="var(--accent)" style={{ fontFamily: "var(--mono)" }}>{format(n.y!)}</text>
              </g>
            ))}
            {[...notes.filter((n) => n.kind && n.t1 !== undefined), ...(anchor && cursor && tool ? [{ id: "draft", kind: tool, t1: anchor.t, y1: anchor.y, t2: cursor.t, y2: cursor.y, t: 0, text: "" }] : [])].map((n) => {
              const ax = xs(n.t1!), ay = ys(n.y1!), bx = xs(n.t2!), by = ys(n.y2!);
              return n.kind === "rect"
                ? <rect key={n.id} x={Math.min(ax, bx)} y={Math.min(ay, by)} width={Math.abs(bx - ax)} height={Math.abs(by - ay)} fill="var(--accent)" fillOpacity={0.1} stroke="var(--accent)" strokeOpacity={0.8} />
                : <line key={n.id} x1={ax} y1={ay} x2={bx} y2={by} stroke="var(--accent)" strokeWidth={1.5} strokeOpacity={0.9} />;
            })}
            {refLines.map((l, i) => (
              <g key={i}>
                <line x1={x0} x2={x1} y1={crisp(ys(l.y))} y2={crisp(ys(l.y))} stroke={l.color ?? "var(--text-3)"} strokeDasharray={l.dash === false ? undefined : "4 4"} strokeOpacity={0.8} />
                {l.label ? <text x={x0 + 6} y={ys(l.y) - 5} fontSize={10.5} fill={l.color ?? "var(--text-3)"} style={{ fontFamily: "var(--font)" }}>{l.label}</text> : null}
              </g>
            ))}
            {/* The first series is the one under test, so it is drawn last, over what it is measured against. */}
            {paths.filter((p) => !hidden.has(p.s.key)).toReversed().map((p) => p.s.kind === "bars" ? (
              <g key={p.s.key}>
                {p.pts.map((d) => {
                  const v = num(d.r[p.s.key]) as number;
                  const w = Math.max(1, ((x1 - x0) / Math.max(1, visible.length)) * 0.7);
                  const y0 = ys(Math.max(yMin, Math.min(yMax, 0)));
                  const y1 = ys(clampY(v));
                  return <rect key={d.t} x={xs(d.t) - w / 2} y={Math.min(y0, y1)} width={w} height={Math.abs(y1 - y0)} rx={1} fill={p.s.plain ? p.s.color : v >= 0 ? "var(--up)" : "var(--down)"} fillOpacity={0.75} />;
                })}
              </g>
            ) : (
              <g key={p.s.key}>
                {p.zUp ? <path d={p.zUp} fill="var(--up)" fillOpacity={0.16} /> : null}
                {p.zDn ? <path d={p.zDn} fill="var(--down)" fillOpacity={0.16} /> : null}
                {p.fill ? <path d={p.fill} fill={`url(#${uid}-${p.s.key}-fill)`} /> : null}
                <path d={p.d} fill="none" stroke={p.color} style={{ strokeWidth: p.s.width ?? (p.s.muted ? 1 : "var(--lw, 1.6)") }} strokeOpacity={p.s.muted ? 0.28 : 1}
                  strokeDasharray={p.s.dots ? DASHES.dot : p.s.dash ? DASHES.dash : undefined} strokeLinejoin="round" strokeLinecap="round" />
              </g>
            ))}
            {highlight ? visible.filter((d) => d.r[highlight] === true).map((d) => {
              const v = num(d.r[series[0].key]);
              return v === null ? null : <circle key={d.t} cx={xs(d.t)} cy={ys(clampY(v))} r={3.5} fill="var(--island)" stroke="var(--accent)" strokeWidth={2} />;
            }) : null}
          </g>

          {tags.map((g) => <AxisTag key={g.key} x={x1 + 2} y={g.y} text={g.text} tone={g.color} />)}
          {pointLabels ? visibleSeries.filter((p) => p.s.kind !== "bars" && p.pts.length <= 40).flatMap((p) => p.pts.map((d) => { const v = d.r[p.s.key] as number, y = yOf(p.s, v); return <g key={`${p.s.key}${d.t}`}><circle cx={xs(d.t)} cy={y} r={2.5} fill={p.color} /><text x={xs(d.t)} y={y - 7} textAnchor="middle" fontSize={10} fill="var(--text-2)">{(p.s.format ?? format)(v)}</text></g>; })) : null}

          {directLabels ? (() => {
            // End-of-line names, pushed apart so none overlap; the series under test is drawn bold.
            const ends = visibleSeries.filter((p) => p.s.kind !== "bars").map((p) => {
              const lv = [...p.pts].reverse().find((d) => d.t <= tDomain[1]);
              const v = lv ? num(lv.r[p.s.key]) : null;
              return v === null ? null : { p, y: ys(clampY(v)) };
            }).filter((e): e is { p: (typeof visibleSeries)[number]; y: number } => e !== null).sort((a, b) => a.y - b.y);
            for (let i = 1; i < ends.length; i++) ends[i].y = Math.max(ends[i].y, ends[i - 1].y + 13);
            const over = ends.length ? ends[ends.length - 1].y - (M.top + plotH - 4) : 0;
            if (over > 0) for (const e of ends) e.y -= over;
            return ends.map(({ p, y }) => (
              <text key={`dl-${p.s.key}`} x={x1 - 6} y={y - 5} textAnchor="end" fontSize={11} fontWeight={(p.s.width ?? 0) >= 2 ? 600 : 450} fill={p.color}
                paintOrder="stroke" stroke="var(--island)" strokeWidth={3} strokeLinejoin="round" style={{ fontFamily: "var(--font)", pointerEvents: "none" }}>{p.s.label}</text>
            ));
          })() : null}

          {markers.map((m, i) => {
            const t = parseDate(m.date);
            if (t === null || t < tDomain[0] || t > tDomain[1]) return null;
            const mx = crisp(xs(t));
            return (
              <g key={i}>
                <line x1={mx} x2={mx} y1={M.top} y2={M.top + plotH} stroke={m.color ?? "var(--warn)"} strokeDasharray="3 3" />
                <AxisTag x={mx} y={M.top + 2} text={m.label} anchor={mx > x1 - 80 ? "end" : "start"} tone={m.color ?? "var(--warn)"} />
              </g>
            );
          })}

          {notes.filter((n) => n.y === undefined && !n.kind && n.t >= tDomain[0] && n.t <= tDomain[1]).map((n) => {
            const nx = xs(n.t);
            const row = rows[nearest(times, n.t)];
            const v = row ? num(row.r[series[0].key]) : null;
            const ny = v === null ? M.top + 14 : ys(clampY(v));
            return (
              <g key={n.id}>
                <line x1={nx} x2={nx} y1={ny} y2={M.top + 4} stroke="var(--accent)" strokeOpacity={0.6} />
                <circle cx={nx} cy={ny} r={3.5} fill="var(--accent)" stroke="var(--panel)" strokeWidth={1.5} />
                <AxisTag x={nx} y={M.top + 4} text={n.text.length > 26 ? `${n.text.slice(0, 25)}…` : n.text} anchor={nx > x1 - 140 ? "end" : "start"} tone="var(--accent)" />
              </g>
            );
          })}

          {ribbon ? (
            <g>
              {rows.map((d, i) => {
                const next = rows[i + 1]?.t ?? d.t + (rows[1] ? rows[1].t - rows[0].t : 0);
                if (next < tDomain[0] || d.t > tDomain[1]) return null;
                const v = String(d.r[ribbon.key] ?? "");
                const a = Math.max(x0, xs(d.t));
                const b = Math.min(x1, xs(next));
                return v ? <rect key={d.t} x={a} y={ribbonTop} width={Math.max(0.5, b - a)} height={RIBBON_H} fill={ribbonColor(v)} fillOpacity={0.75} /> : null;
              })}
              <text x={x1 + 8} y={ribbonTop + RIBBON_H / 2} dy="0.32em" fontSize={10} fill="var(--text-3)" style={{ fontFamily: "var(--font)" }}>{ribbon.label ?? ""}</text>
            </g>
          ) : null}

          {drag ? (
            <rect x={Math.min(xs(drag.from), xs(drag.to))} y={M.top} width={Math.abs(xs(drag.to) - xs(drag.from))} height={plotH} fill="var(--accent)" fillOpacity={0.1} stroke="var(--accent-line)" />
          ) : null}

          {hovered ? (
            <g pointerEvents="none">
              <line x1={crisp(xs(hovered.t))} x2={crisp(xs(hovered.t))} y1={M.top} y2={M.top + plotH} stroke="var(--text-3)" strokeDasharray="2 3" />
              {visibleSeries.map((p) => {
                const v = num(hovered.r[p.s.key]);
                return v === null ? null : <circle key={p.s.key} cx={xs(hovered.t)} cy={yOf(p.s, v)} r={3.5} fill={p.color} stroke="var(--panel)" strokeWidth={1.5} />;
              })}
              <AxisTag x={xs(hovered.t)} y={M.top + plotH + 13} text={fmtDate(hovered.t, true)} anchor="middle" tone="var(--text-2)" />
              {(() => {
                const v = num(hovered.r[visibleSeries[0]?.s.key ?? ""]);
                return v === null || visibleSeries[0].s.left ? null : <AxisTag x={x1 + 2} y={ys(clampY(v))} text={(visibleSeries[0].s.format ?? format)(v)} tone={visibleSeries[0].color} />;
              })()}
            </g>
          ) : null}
        </Svg>
      ) : <div style={{ height }} />}

      {ribbon && ribbonValues.length ? (
        <div style={{ display: "flex", gap: 12, marginTop: 6, fontSize: 11.5, color: "var(--text-3)" }}>
          {ribbonValues.map((v) => <span key={v} style={{ display: "inline-flex", alignItems: "center", gap: 5 }}><i style={{ width: 10, height: 10, borderRadius: 3, background: ribbonColor(v), opacity: 0.8 }} />{v}</span>)}
        </div>
      ) : null}

      {hovered && isSource && visibleSeries.length > 0 && !legendItems ? (
        <Readout x={xs(hovered.t)} y={28} width={width} w={200}>
          <ReadoutTitle>{fmtDate(hovered.t, true)}</ReadoutTitle>
          {[...visibleSeries].sort((a, b) => (num(hovered.r[b.s.key]) ?? -Infinity) - (num(hovered.r[a.s.key]) ?? -Infinity)).map((p) => { const v = num(hovered.r[p.s.key]); return v === null ? null : <ReadoutRow key={p.s.key} label={p.s.label} value={(p.s.format ?? format)(v)} swatch={p.color} />; })}
          {band && num(hovered.r[band.lo]) !== null ? <ReadoutRow label={band.label ?? "95% band"} value={`${format(num(hovered.r[band.lo]) as number)} to ${format(num(hovered.r[band.hi]) as number)}`} /> : null}
          {said && typeof hovered.r[said] === "string" ? <div style={{ color: "var(--text-2)", marginTop: 4 }}>{hovered.r[said]}</div> : null}
          {ribbon ? <ReadoutRow label={ribbon.label ?? "State"} value={String(hovered.r[ribbon.key] ?? "–")} /> : null}
        </Readout>
      ) : null}

      {draft && notesKey ? (
        <div className="popover" style={{ position: "absolute", left: Math.min(Math.max(0, xs(draft.t) - 120), width - 250), top: 40, width: 250, padding: 10, zIndex: 8 }}>
          <div style={{ fontSize: 11.5, color: "var(--text-3)", marginBottom: 6 }}>Note on {fmtDate(draft.t, true)}</div>
          <form onSubmit={(e) => { e.preventDefault(); if (draft.text.trim()) addNote(notesKey, { id: `${draft.t}-${Date.now()}`, t: draft.t, text: draft.text.trim() }); setDraft(null); }} style={{ display: "flex", gap: 6 }}>
            <input className="input" autoFocus value={draft.text} placeholder="What happened here?" onChange={(e) => setDraft({ ...draft, text: e.target.value })} onKeyDown={(e) => { if (e.key === "Escape") setDraft(null); }} />
            <button className="btn primary" type="submit">Add</button>
          </form>
        </div>
      ) : null}

      {notes.length && notesKey ? (
        <div style={{ display: "flex", flexWrap: "wrap", gap: 6, marginTop: 8 }}>
          {notes.map((n) => (
            <span key={n.id} className="chip accent" style={{ height: 24 }}>
              <span className="num" style={{ fontSize: 11 }}>{n.kind ? (n.kind === "rect" ? "Box" : "Trend") : n.y !== undefined ? `Level ${format(n.y)}` : fmtDate(n.t)}</span>{n.text}
              <button aria-label="Delete note" onClick={() => removeNote(notesKey, n.id)} style={{ display: "grid", placeItems: "center" }}><X size={11} /></button>
            </span>
          ))}
        </div>
      ) : null}
    </div>
  );
}

export const TimeSeries = memo(TimeSeriesImpl);
