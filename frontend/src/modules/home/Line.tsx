"use client";

import { useId, useState } from "react";

export type Point = { date: string; value: number };
const W = 720, H = 260, when = (d: string) => new Date(d).toLocaleDateString("en-US", { month: "short", year: "numeric" });

/** What a dollar became, on a scale where equal steps are equal gains. `since` parts the line in two. */
export function Line({ points, since, label, after = "" }: { points: Point[]; since?: number; label: string; after?: string }) {
  const id = useId(), [hot, setHot] = useState<number | null>(null);
  const v = points.map((p) => Math.log(p.value)), low = Math.min(...v, 0), high = Math.max(...v, 0), t = points.map((p) => +new Date(p.date)), first = t[0]!, last = t[t.length - 1]!;
  const x = (at: number) => ((at - first) / (last - first)) * W, y = (z: number) => H - 14 - ((z - low) / (high - low || 1)) * (H - 28);
  const d = v.map((z, i) => `${i ? "L" : "M"}${x(t[i]!).toFixed(1)} ${y(z).toFixed(1)}`).join(""), part = since ? x(+new Date(`${since}-01-01`)) : 0, on = hot === null ? points.length - 1 : hot;
  return (
    <figure className="hm-line">
      <figcaption aria-hidden><b>${points[on]!.value.toFixed(2)}</b><span>{hot === null ? `from $1 in ${points[0]!.date.slice(0, 4)}${after}` : when(points[on]!.date)}</span></figcaption>
      <svg viewBox={`0 0 ${W} ${H}`} preserveAspectRatio="none" role="img" aria-label={`${label}: $1 became $${points[points.length - 1]!.value.toFixed(2)}`} onPointerLeave={() => setHot(null)}
        onPointerMove={(e) => { const r = e.currentTarget.getBoundingClientRect(), want = first + ((e.clientX - r.left) / r.width) * (last - first); setHot(t.reduce((a, z, i) => (Math.abs(z - want) < Math.abs(t[a]! - want) ? i : a), 0)); }}>
        <line x1={0} x2={W} y1={y(0)} y2={y(0)} className="zero" />
        {since ? <defs><clipPath id={`${id}a`}><rect x={0} y={0} width={part} height={H} /></clipPath><clipPath id={`${id}b`}><rect x={part} y={0} width={W - part} height={H} /></clipPath></defs> : null}
        {since ? <><path d={d} className="was" clipPath={`url(#${id}a)`} /><path d={d} clipPath={`url(#${id}b)`} /><line x1={part} x2={part} y1={0} y2={H} className="cut" /></> : <path d={d} />}
        {hot === null ? null : <line x1={x(t[hot]!)} x2={x(t[hot]!)} y1={0} y2={H} className="hair" />}
      </svg>
      {since ? <span className="hm-cut" style={{ left: `${(part / W) * 100}%` }} data-side={part / W > 0.7 ? "left" : undefined}>Published {since}</span> : null}
    </figure>
  );
}
