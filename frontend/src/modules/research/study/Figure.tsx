"use client";

import { memo } from "react";
import { BarList } from "@/charts/BarList";
import { Bars } from "@/charts/Bars";
import { Legend, SERIES } from "@/charts/core";
import { Distribution } from "@/charts/Distribution";
import { Forest } from "@/charts/Forest";
import { Heatmap } from "@/charts/Heatmap";
import { PointRange, type PRSeries } from "@/charts/PointRange";
import { SpecCurve, type Spec } from "@/charts/SpecCurve";
import { Spread } from "@/charts/Spread";
import { TimeSeries, type Series } from "@/charts/TimeSeries";
import { XYPlot, type XYPoint } from "@/charts/XYPlot";
import type { AnswerChart } from "../api";
import { show, stars } from "../format";

type Item = { label: string; value: number; lo?: number | null; hi?: number | null };

/** Any chart of an answer. The shapes are described once, in `Answer.chart` of the server's base.py. */
export const Figure = memo(function Figure({ chart: c }: { chart: AnswerChart }) {
  const as = (c.as as string) ?? "g", write = (v: number) => show(v, as);
  switch (c.kind) {
    case "bars": {
      const items = c.items as Item[], long = items.length > 8 || items.some((i) => i.label.length > 16);
      if (long && !items.some((i) => i.lo !== undefined && i.lo !== null)) return <BarList bars={items} format={write} />;
      return <Bars bars={items} signed={false} valueLabels format={write} yLabel={c.ylabel as string} height={240} />;
    }
    case "stacked": return <Stacked rows={c.rows as { label: string; parts: Record<string, number> }[]} order={c.order as string[]} />;
    case "hist": return <Distribution values={(c.values as (number | null)[]).filter((v): v is number => v !== null)} xLabel={c.xlabel as string} normal={Boolean(c.normal)} observed={(c.mark as number | null) ?? null} observedLabel="Line" own format={(v) => show(v, "g")} height={230} />;
    case "xy": {
      const groups = [...new Set((c.points as XYPoint[]).map((p) => p.group))].filter(Boolean);
      const lines = (c.lines as { label: string; points: { x: number; y: number }[]; dash?: boolean }[] | undefined)?.map((l, i) => ({ ...l, label: groups.includes(l.label) ? `${l.label}, fitted` : l.label, color: groups.includes(l.label) ? SERIES[groups.indexOf(l.label) % SERIES.length] : (c.points as unknown[]).length ? "var(--text)" : SERIES[i % SERIES.length] }));
      return <XYPlot points={c.points as XYPoint[]} lines={lines} band={c.band as { x: number; lo: number; hi: number }[] | undefined} xLabel={c.xlabel as string} yLabel={c.ylabel as string} refX={c.refx as { x: number; label?: string }[] | undefined} height={280} />;
    }
    case "line": return <TimeSeries data={c.rows as Record<string, unknown>[]} series={c.series as Series[]} yLabel={c.ylabel as string} band={c.band as { lo: string; hi: string } | undefined} markers={c.marks as { date: string; label: string }[] | undefined} format={(v) => show(v, "g")} height={260} directLabels={(c.series as unknown[]).length < 5} />;
    case "path": return <><PointRange series={(c.series as PRSeries[]).map((s) => ({ ...s, bandStyle: c.ribbon && s.points.some((p) => p.lo != null) ? "ribbon" as const : "whiskers" as const }))} xLabel={c.xlabel as string} yLabel={c.ylabel as string} event={(c.event as { x: number; label: string } | undefined) ?? null} format={(v) => show(v, "g")} height={280} />
      {(c.series as PRSeries[]).length > 1 ? <Legend items={(c.series as PRSeries[]).map((s, i) => ({ label: s.label, color: SERIES[i % SERIES.length] }))} /> : null}</>;
    case "forest": return <Forest rows={c.rows as { label: string; estimate: number; lo: number | null; hi: number | null }[]} refX={(c.ref as number | null) ?? 0} format={(v) => show(v, "g")} />;
    case "spread": return <Spread groups={c.groups as { label: string; values: number[] }[]} xLabel={c.xlabel as string} format={(v) => show(v, "g")} />;
    case "heat": return <Heatmap rows={c.rows as string[]} cols={c.cols as string[]} values={c.values as (number | null)[][]} centered={Boolean(c.centered)} format={write} />;
    case "specs": return <SpecCurve specs={c.specs as Spec[]} dimensions={c.dimensions as { key: string; label: string }[]} yLabel={c.ylabel as string} formatValue={(v) => show(v, "g")} />;
    case "model": return <Model nodes={c.nodes as Node[]} edges={c.edges as Edge[]} />;
    default: return null;
  }
});

/** Shares of each answer in one bar a row, light to dark in the order of the scale. */
function Stacked({ rows, order }: { rows: { label: string; parts: Record<string, number> }[]; order: string[] }) {
  const tone = (i: number) => `color-mix(in oklch, var(--s1) ${Math.round(18 + (72 * i) / Math.max(1, order.length - 1))}%, var(--panel))`;
  return (
    <div className="rs-stacked">
      <Legend items={order.map((k, i) => ({ label: k, color: tone(i) }))} />
      {rows.map((r) => (
        <div key={r.label} className="rs-stack-row"><span title={r.label}>{r.label}</span>
          <div role="img" aria-label={order.map((k) => `${k} ${show(r.parts[k] ?? 0, "pct0")}`).join(", ")}>{order.map((k, i) => { const v = r.parts[k] ?? 0; return v > 0 ? <i key={k} style={{ width: `${v * 100}%`, background: tone(i), color: i / order.length > 0.55 ? "var(--panel)" : "var(--text)" }} title={`${k}: ${show(v, "pct")}`}>{v >= 0.07 ? show(v, "pct0") : ""}</i> : null; })}</div>
        </div>))}
    </div>
  );
}

type Node = { id: string; label: string; r2?: number | null };
type Edge = { from: string; to: string; value: number | null; p?: number | null };

/** Where each box stands: causes at the left, results at the right. The same rule as `places` in figures.py. */
function places(nodes: Node[], edges: Edge[]) {
  const level = new Map(nodes.map((n) => [n.id, 0]));
  for (let i = 0; i < nodes.length; i++) for (const e of edges) level.set(e.to, Math.max(level.get(e.to) ?? 0, Math.min((level.get(e.from) ?? 0) + 1, nodes.length)));
  const deep = Math.max(1, ...level.values()), out = new Map<string, [number, number]>();
  for (const lv of new Set(level.values())) {
    const at = nodes.filter((n) => level.get(n.id) === lv);
    at.forEach((n, i) => out.set(n.id, [lv / deep, at.length > 1 || lv === 0 || lv === deep ? (i + 0.5) / at.length : 0.2]));
  }
  return out;
}

export function Model({ nodes, edges }: { nodes: Node[]; edges: Edge[] }) {
  const at = places(nodes, edges), W = 720, tall = Math.max(...[0, 1].map((x) => nodes.filter((n) => at.get(n.id)?.[0] === x).length), 1), H = Math.max(230, tall * 46), bw = 150, bh = 40;
  const x = (id: string) => bw / 2 + 4 + (at.get(id)?.[0] ?? 0) * (W - bw - 8), y = (id: string) => 24 + (at.get(id)?.[1] ?? 0) * (H - 48);
  return (
    <svg viewBox={`0 0 ${W} ${H}`} className="rs-model" role="img" aria-label={edges.map((e) => `${nodes.find((n) => n.id === e.from)?.label} to ${nodes.find((n) => n.id === e.to)?.label}${e.value === null ? "" : ` ${show(e.value, "d2")}`}`).join("; ")}>
      <defs><marker id="rs-arrow" viewBox="0 0 8 8" refX="7" refY="4" markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path d="M0 0 8 4 0 8z" fill="context-stroke" /></marker></defs>
      {edges.map((e) => {
        const sure = (e.p ?? 1) < 0.05, a = [x(e.from) + bw / 2, y(e.from)], b = [x(e.to) - bw / 2 - 3, y(e.to)], tone = sure ? "var(--text-2)" : "var(--text-4)";
        const t = edges.length > 8 ? 0.62 : 0.5, mx = a[0] + (b[0] - a[0]) * t, my = a[1] + (b[1] - a[1]) * t, text = e.value === null ? "" : `${show(e.value, "d2")}${stars(e.p)}`;
        return <g key={`${e.from}-${e.to}`}><line x1={a[0]} y1={a[1]} x2={b[0]} y2={b[1]} stroke={tone} strokeWidth={1.3} strokeDasharray={sure || e.value === null ? undefined : "4 3"} markerEnd="url(#rs-arrow)" />
          {text ? <><rect x={mx - text.length * 3.6 - 3} y={my - 9} width={text.length * 7.2 + 6} height={18} fill="var(--panel)" /><text x={mx} y={my + 4} textAnchor="middle" className="rs-model-n" fill={sure ? "var(--text)" : "var(--text-3)"}>{text}</text></> : null}</g>;
      })}
      {nodes.map((n) => (
        <g key={n.id}><rect x={x(n.id) - bw / 2} y={y(n.id) - bh / 2} width={bw} height={bh} rx={8} fill="var(--panel-2)" />
          <text x={x(n.id)} y={y(n.id) + (n.r2 != null ? -2 : 4)} textAnchor="middle" fill="var(--text)" fontSize={12.5} fontWeight={500}><title>{n.label}</title>{n.label.length > 22 ? `${n.label.slice(0, 21)}…` : n.label}</text>
          {n.r2 != null ? <text x={x(n.id)} y={y(n.id) + 13} textAnchor="middle" fill="var(--text-3)" className="rs-model-n">R² {show(n.r2, "d2")}</text> : null}</g>))}
    </svg>
  );
}
