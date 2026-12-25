"use client";

import { useState } from "react";
import { Line } from "./Line";

export type Paper = { key: string; name: string; paper: string; year: number; periods: Record<string, number>; line: { date: string; published: number }[] };
const pct = (v: number) => `${v < 0 ? "−" : "+"}${Math.abs(v * 100).toFixed(1)}%`, find = (p: Paper, start: string) => Object.entries(p.periods).find(([k]) => k.startsWith(start))![1];

/** Famous factors in their paper's own years and since the world could read about them. */
export function Papers({ papers }: { papers: Paper[] }) {
  const [at, setAt] = useState(1), now = papers[at]!;
  return (
    <div className="hm-papers">
      <div className="hm-chart"><h3>{now.name}</h3><p>{now.paper}, {now.year}</p><Line key={now.key} points={now.line.map((p) => ({ date: p.date, value: p.published }))} since={now.year} label={now.name} /></div>
      <div className="hm-list" role="group" aria-label="Factors">
        <div className="hd"><span /><span>In its paper</span><span>Since</span></div>
        {papers.map((p, i) => { const since = find(p, "Since it was published"); return <button key={p.key} type="button" aria-pressed={i === at} onClick={() => setAt(i)}><span>{p.name}</span><span>{pct(find(p, "In its paper"))}</span><b data-down={since < 0 || undefined}>{pct(since)}</b></button>; })}
      </div>
    </div>
  );
}
