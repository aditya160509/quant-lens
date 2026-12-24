"use client";

import { useSearchParams } from "next/navigation";
import { useMemo, useState } from "react";
import toast from "react-hot-toast";
import { Bell, Pause, Play } from "@/kit/icons";
import { isNum } from "@/modules/research/format";
import type { FeatureSpec } from "@/modules/research/types";
import { studio } from "../api";
import { SmallMap } from "./sweep/Map";
import { useNotify } from "./sweep/Notice";
import { valueText } from "./sweep/shared";
import "./run/run.css";
import "./sweep/sweep.css";

type Partial = { x: string; y: string | null; cells: [number, number, number | null][]; names?: string[]; top?: [number, number[]][]; line?: number[]; rate?: number | null; left?: number | null; paused?: boolean };
const W = 300, H = 74, f2 = (v: number) => v.toFixed(2), left = (s: number) => (s < 2 ? "a moment left" : s < 90 ? `${Math.round(s)} s left` : `${Math.round(s / 60)} min left`);

/** Optimise while running: the map filling in, the best settings so far and the best one's equity line. */
export default function LiveSweep({ feature, progress }: { feature: FeatureSpec; progress: unknown }) {
  const p = (progress as { partial?: Partial } | null)?.partial, job = useSearchParams()?.get("run"), [asked, setAsked] = useState<boolean | null>(null), notify = useNotify();
  const grid = useMemo(() => {
    if (!p?.cells) return null;
    const xs = [...new Set(p.cells.map((c) => c[0]))].sort((a, b) => a - b), ys = [...new Set(p.cells.map((c) => c[1]))].sort((a, b) => a - b), ix = new Map(xs.map((v, i) => [v, i])), iy = new Map(ys.map((v, i) => [v, i]));
    const v: (number | null)[][] = ys.map(() => xs.map(() => null));
    for (const [x, y, s] of p.cells) if (s !== null) { const i = iy.get(y)!, j = ix.get(x)!; v[i][j] = Math.max(v[i][j] ?? -Infinity, s); }
    const all = v.flat().filter(isNum);
    return all.length && xs.length * ys.length <= 2500 ? { v, span: [Math.min(...all), Math.max(...all)] as [number, number] } : null;
  }, [p]);
  if (feature.id !== "st02" || !p) return null;
  // The button answers at once; the server's own word replaces it with the next progress.
  const paused = asked !== null && asked !== !!p.paused ? asked : !!p.paused, line = p.line ?? [], lo = Math.min(...line), hi = Math.max(...line);
  const flip = () => { setAsked(!paused); void studio("POST", `/jobs/${job}/${paused ? "resume" : "pause"}`).catch((e: Error) => { setAsked(null); toast.error(e.message); }); };
  return (
    <div className="sw-live">
      {grid ? <SmallMap x={p.x} y={p.y ?? p.x} v={grid.v} span={grid.span} show={f2} scale /> : <span />}
      <div>
        <div className="rs-bar">
          {p.paused !== undefined && job ? <button type="button" className="btn sm" onClick={flip}>{paused ? <Play size={12} /> : <Pause size={12} />}{paused ? "Resume" : "Pause"}</button> : null}
          <button type="button" className="btn sm ghost" aria-pressed={notify.on} onClick={notify.toggle}><Bell size={12} weight={notify.on ? "fill" : "regular"} />{notify.on ? "Will tell you" : "Tell me when it ends"}</button>
          <span className="rs-dates num">{paused ? "Paused" : [isNum(p.rate) ? `${p.rate >= 10 ? Math.round(p.rate) : p.rate.toFixed(1)} settings a second` : null, isNum(p.left) ? left(p.left) : null].filter(Boolean).join(", ")}</span>
        </div>
        {line.length > 1 ? <svg viewBox={`0 0 ${W} ${H}`} preserveAspectRatio="none" role="img" aria-label="Equity of the best setting so far"><path d={line.map((v, i) => `${i ? "L" : "M"}${((i / (line.length - 1)) * W).toFixed(1)},${(H - 3 - ((v - lo) / (hi - lo || 1)) * (H - 6)).toFixed(1)}`).join("")} /></svg> : null}
        {p.top?.length && p.names ? <table className="sw-side"><thead><tr>{p.names.map((n) => <th key={n} scope="col">{n}</th>)}<th scope="col">Score</th></tr></thead><tbody>{p.top.map(([score, values]) => <tr key={values.join()}>{values.map((v, i) => <td key={p.names![i]} className="num">{valueText(p.names![i], v)}</td>)}<td className="num">{f2(score)}</td></tr>)}</tbody></table> : null}
      </div>
    </div>
  );
}
