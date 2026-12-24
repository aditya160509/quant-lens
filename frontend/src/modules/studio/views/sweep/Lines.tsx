"use client";

import { memo, useMemo, useState } from "react";
import { isNum } from "@/modules/research/format";
import type { ViewProps } from "@/modules/research/outputs/types";
import { Skipped } from "../BacktestViews";
import { Peek, usePeeking } from "./Peek";
import { GoalSelect, Picked } from "./Picked";
import { cellsOf, fmt, labelOf, metaOf, signOf, type Cell } from "./shared";
import { pickColour, toggled, useGoal, usePicked } from "./state";

const W = 1000, H = 280, PAD = 28, PARTS = 5, plain = (v: number) => String(Number(v.toPrecision(4)));
/** One line per setting across every parameter and the goal. A part of any axis picks the settings that pass through it; parts of several axes narrow it down. */
export function ParallelLines({ result }: ViewProps) {
  const m = metaOf(result), [goal] = useGoal(result), sign = signOf(goal, result), [picked, setPicked] = usePicked(result), peek = usePeeking(), [parts, setParts] = useState<{ on: Record<string, number>; made: number[] }>({ on: {}, made: [] });
  const axes = useMemo(() => [...m.parameters, goal], [m.parameters, goal]), cells = useMemo(() => cellsOf(result).filter((c) => isNum(c[goal])).sort((a, b) => sign * ((a[goal] as number) - (b[goal] as number))), [result, goal, sign]);
  const { ends, lines, shades } = useMemo(() => {
    const ends = axes.map((a) => cells.reduce(([lo, hi], c) => [Math.min(lo, c[a] as number), Math.max(hi, c[a] as number)], [Infinity, -Infinity]));
    const lines = cells.map((c) => ({ c, u: axes.map((a, k) => (ends[k][1] > ends[k][0] ? ((c[a] as number) - ends[k][0]) / (ends[k][1] - ends[k][0]) : 0.5)) }));
    // One shape per shade, best on top: five thousand settings cost eight paths.
    const shades = Array.from({ length: 8 }, () => ""); for (const l of lines) { const t = l.u[axes.length - 1]; shades[Math.min(7, Math.floor((sign > 0 ? t : 1 - t) * 8))] += path(l.u); }
    return { ends, lines, shades };
  }, [cells, axes, sign]);
  if (cells.length < 3) return <Skipped reason="needs at least 3 settings" />;
  // Parts stay marked only while the selection is still the one they made.
  const on = parts.made === picked ? parts.on : {}, chosen = new Set(picked), lit = picked.length ? lines.filter((l) => chosen.has(l.c.trial as number)) : [], show = (a: string) => (a === goal ? fmt(goal, result) : plain);
  const press = (k: number, part: number) => {
    const { [k]: was, ...others } = on as Record<string, number>, next = was === part ? others : { ...others, [k]: part };
    const made = Object.keys(next).length ? lines.filter((l) => Object.entries(next).every(([a, p]) => Math.min(PARTS - 1, Math.floor(l.u[Number(a)] * PARTS)) === p)).map((l) => l.c.trial as number) : [];
    setPicked(made); setParts({ on: next, made });
  };
  const near = (e: React.PointerEvent<SVGSVGElement>): Cell | null => {
    const b = e.currentTarget.getBoundingClientRect(), at = (((e.clientX - b.left) / b.width) * W - 60) / ((W - 120) / (axes.length - 1)), k = Math.max(0, Math.min(axes.length - 2, Math.floor(at))), t = Math.max(0, Math.min(1, at - k)), py = ((e.clientY - b.top) / b.height) * H;
    let best: Cell | null = null, d = 10;
    for (const l of lit.length ? lit : lines) { const far = Math.abs(yOf(l.u[k] + (l.u[k + 1] - l.u[k]) * t) - py); if (far <= d) { d = far; best = l.c; } }
    return best;
  };
  return (
    <div className="rs">
      <div className="rs-bar"><GoalSelect result={result} /></div>
      <div className="rs-scroll"><svg className="sw-lines" viewBox={`0 0 ${W} ${H}`} role="group" aria-label={`Settings across ${m.parameters.join(", ")} and ${labelOf(goal, result)}`} onPointerLeave={peek.hide}
        onPointerMove={(e) => peek.show((e.target as Element).tagName === "rect" ? null : (near(e)?.trial as number | undefined), { x: e.clientX, y: e.clientY })}
        onClick={(e) => { const t = (e.target as Element).tagName === "rect" ? undefined : (near(e as unknown as React.PointerEvent<SVGSVGElement>)?.trial as number | undefined); if (t) setPicked(e.shiftKey || e.metaKey || e.ctrlKey ? toggled(picked, t) : [t]); }}
        onKeyDown={(e) => { if (e.key === "Escape") { setPicked([]); e.stopPropagation(); } }}>
        <Shades shades={shades} dim={picked.length > 0} />
        {lit.length <= 4 ? lit.map((l) => <path key={l.c.trial as number} d={path(l.u)} data-lit stroke={pickColour(picked, l.c.trial as number)} />) : <path d={lit.map((l) => path(l.u)).join("")} stroke={pickColour(picked, 0)} style={{ strokeOpacity: Math.max(0.45, Math.min(0.9, 60 / lit.length)) }} />}
        {axes.map((a, k) => { const x = xOf(k, axes.length); return <g key={a} role="group" aria-label={a === goal ? labelOf(goal, result) : a} onKeyDown={(e) => { const s = { ArrowUp: 1, ArrowDown: -1 }[e.key]; if (s) { e.preventDefault(); const all = [...e.currentTarget.querySelectorAll<SVGRectElement>("rect")]; all[Math.max(0, Math.min(PARTS - 1, all.indexOf(e.target as SVGRectElement) + s))]?.focus(); } }}>
          <line x1={x} x2={x} y1={PAD} y2={H - PAD} />
          {Array.from({ length: PARTS }, (_, p) => { const name = `${show(a)(ends[k][0] + (p / PARTS) * (ends[k][1] - ends[k][0]))} to ${show(a)(ends[k][0] + ((p + 1) / PARTS) * (ends[k][1] - ends[k][0]))}`; return <rect key={p} x={x - 9} y={yOf((p + 1) / PARTS)} width={18} height={(H - 2 * PAD) / PARTS} rx={3} data-on={on[k] === p || undefined} role="button" tabIndex={p === (on[k] ?? 0) ? 0 : -1} aria-pressed={on[k] === p} aria-label={name} onClick={() => press(k, p)} onKeyDown={(e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); press(k, p); } }}><title>{name}</title></rect>; })}
          <text x={x} y={12} textAnchor="middle" className="sw-name">{a === goal ? labelOf(goal, result) : a}</text>
          <text x={x + 13} y={PAD + 4}>{show(a)(ends[k][1])}</text><text x={x + 13} y={H - PAD + 2}>{show(a)(ends[k][0])}</text>
        </g>; })}
      </svg></div>
      <Peek result={result} owner={peek.owner} />
      <Picked result={result} />
    </div>
  );
}
const xOf = (k: number, n: number) => 60 + (k * (W - 120)) / (n - 1), yOf = (u: number) => H - PAD - u * (H - 2 * PAD);
const path = (u: number[]) => u.map((t, k) => `${k ? "L" : "M"}${xOf(k, u.length).toFixed(0)},${yOf(t).toFixed(1)}`).join("");
const Shades = memo(function Shades({ shades, dim }: { shades: string[]; dim: boolean }) { return <g data-dim={dim || undefined}>{shades.map((d, i) => <path key={i} d={d} stroke={`var(--q${i + 2})`} />)}</g>; });
