"use client";

import { useEffect, useRef, useState } from "react";
import answers from "./answers.json";
import { stage } from "./stage";
import { tunnel } from "./tunnelScene";

// Studio's own backtests of three of its templates, and SPY over the same days (December 2026).
const STORMS = [["China and oil", 2015, -0.13], ["Euro debt", 2011, -0.186], ["Late 2018", 2018, -0.193], ["Covid crash", 2020, -0.337], ["Dot-com bust", 2000, -0.475], ["Financial crisis", 2008, -0.552]] as const;
const IDEAS = [["12-month momentum", [-0.108, -0.264, -0.294, -0.335, -0.232, -0.419]], ["Buy the dip", [-0.083, -0.122, -0.137, -0.168, 0.171, -0.119]], ["Above the 200-day", [-0.092, -0.135, -0.215, -0.215, -0.48, -0.408]]] as const;
const pc = (v: number, d = 0) => `${v < 0 ? "−" : "+"}${Math.abs(v * 100).toFixed(d)}%`;
const air = (storm: number, which: number) => ({ storm, wind: 0.16 + (-STORMS[storm]![2] / 0.552) * 0.84, fall: -IDEAS[which]![1][storm]! / 0.48 });

export function Tunnel() {
  const view = useRef<HTMLCanvasElement>(null), [storm, setStorm] = useState(0), [which, setWhich] = useState(0), [mine, setMine] = useState(false), day = useRef<HTMLSpanElement>(null), set = useRef(air(0, 0));
  const [name, year, market] = STORMS[storm]!, own = IDEAS[which]![1][storm]!;
  useEffect(() => { Object.assign(set.current, air(storm, which)); }, [storm, which]);
  useEffect(() => {
    if (mine || matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    let on = false; const eye = new IntersectionObserver(([e]) => { on = Boolean(e?.isIntersecting); }, { threshold: 0.45 }), tick = setInterval(() => { if (on) setStorm((s) => (s + 1) % STORMS.length); }, 9000);
    if (view.current) eye.observe(view.current);
    return () => { eye.disconnect(); clearInterval(tick); };
  }, [mine]);
  useEffect(() => stage(view.current!, (T, renderer) => tunnel(T, renderer, answers.storms, set.current, (at, move) => { if (day.current) { day.current.textContent = `${at}  ${pc(move, 1)}`; day.current.dataset.up = String(move >= 0); } }), { smooth: false }), []);
  return (
    <div className="hm-tunnel">
      <canvas ref={view} role="img" aria-label="A wind tunnel with your idea in it as a paper dart. The streams of air are the real daily prices of each crash; the more the idea lost, the further the dart drops." />
      <h2>Break it here.<br /><span>Not with your money.</span></h2>
      <span className="day" ref={day} aria-hidden />
      <dl aria-live="polite"><div><dt>{name}, {year}</dt><dd>{pc(market)}</dd></div><div data-own><dt>{IDEAS[which]![0]}</dt><dd data-up={own > 0 || undefined}>{pc(own)}</dd></div></dl>
      <div className="desk">
        <div role="group" aria-label="Strategy">{IDEAS.map(([label], i) => <button key={label} type="button" aria-pressed={i === which} onClick={() => { setWhich(i); setMine(true); }}>{label}</button>)}</div>
        <input type="range" min={0} max={STORMS.length - 1} step={1} value={storm} aria-label="How hard the market fell" aria-valuetext={`${name}, ${year}`} style={{ "--at": storm / (STORMS.length - 1) } as React.CSSProperties} onChange={(e) => { setStorm(Number(e.target.value)); setMine(true); }} />
      </div>
    </div>
  );
}
