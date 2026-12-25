"use client";

import { useState, type PointerEvent } from "react";
import { MODULES } from "@/workspace/modules";
import { Mark } from "@/workspace/Mark";
import answers from "./answers.json";
import { Tester } from "./Tester";
import { useSeen } from "./useSeen";

const W = 1000, H = 260, LINE = answers.line as [string, number, number][], ALL = LINE.flatMap((r) => [r[1], r[2]]), LOW = Math.min(...ALL), HIGH = Math.max(...ALL);
const x = (i: number) => (i / (LINE.length - 1)) * W, y = (v: number) => H - 12 - ((v - LOW) / (HIGH - LOW)) * (H - 30);
const path = (k: 1 | 2) => LINE.map((r, i) => `${i ? "L" : "M"}${x(i).toFixed(1)} ${y(r[k]).toFixed(1)}`).join("");
const money = (v: number) => `$${v.toLocaleString("en-US")}`, pc = (v: number, d = 1) => `${v < 0 ? "−" : "+"}${Math.abs(v * 100).toFixed(d)}%`;
const day = (d: string) => new Date(d).toLocaleDateString("en-US", { day: "numeric", month: "short", year: "numeric", timeZone: "UTC" });

/** ATLAS as it is, drawn in the page: a real portfolio on real prices, with the tester open over it. */
export function Desk() {
  const [box, seen] = useSeen<HTMLDivElement>(0.3), [hot, setHot] = useState<number | null>(null), at = hot ?? LINE.length - 1, row = LINE[at]!, c = answers.cards;
  const point = (e: PointerEvent<SVGSVGElement>) => { const r = e.currentTarget.getBoundingClientRect(); setHot(Math.min(Math.max(Math.round(((e.clientX - r.left) / r.width) * (LINE.length - 1)), 0), LINE.length - 1)); };
  return (
    <div className="hm-desk" ref={box} data-seen={seen || undefined}>
      <div className="win">
        <aside><span className="hm-logo"><Mark />ATLAS</span>{MODULES.map((m) => { const Icon = m.icon; return <span key={m.id} className="lab" data-on={m.id === "portfolio" || undefined}><Icon size={16} aria-hidden />{m.label}</span>; })}</aside>
        <div className="main">
          <div className="top"><b>Core</b><span>{day(answers.to)}</span></div>
          <div className="sum"><div><strong>{money(row[1])}</strong><span>{hot === null ? <em>{pc(row[1] / LINE[0]![1] - 1)} in a year</em> : day(row[0])}</span></div><dl><div><dt>Return a year</dt><dd>{pc(c.yearly)}</dd></div><div><dt>Volatility</dt><dd>{(c.vol * 100).toFixed(1)}%</dd></div><div><dt>Worst fall</dt><dd>{pc(c.fall)}</dd></div></dl></div>
          <svg viewBox={`0 0 ${W} ${H}`} preserveAspectRatio="none" role="img" aria-label="The portfolio's value over a year, next to SPY" onPointerMove={point} onPointerLeave={() => setHot(null)}>
            <defs><linearGradient id="hm-fill" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stopColor="#4c7edc" stopOpacity="0.42" /><stop offset="1" stopColor="#4c7edc" stopOpacity="0" /></linearGradient></defs>
            <path className="area" d={`${path(1)}L${W} ${H}L0 ${H}Z`} fill="url(#hm-fill)" /><path className="spy" d={path(2)} pathLength={1} /><path className="own" d={path(1)} pathLength={1} />
            {hot === null ? null : <line x1={x(at)} x2={x(at)} y1={0} y2={H} />}
          </svg>
          <table><thead><tr><th>Holding</th><th>Weight</th><th>Of the risk</th><th>Day</th><th>Year</th></tr></thead><tbody>{answers.holdings.slice(0, 7).map((h) => <tr key={h.name}><td>{h.name}</td><td>{(h.weight * 100).toFixed(0)}%</td><td>{(h.risk * 100).toFixed(0)}%</td><td data-up={h.day > 0}>{pc(h.day)}</td><td data-up={h.year > 0}>{pc(h.year)}</td></tr>)}</tbody></table>
        </div>
      </div>
      <Tester go={seen} />
    </div>
  );
}
