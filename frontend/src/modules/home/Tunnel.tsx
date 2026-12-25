"use client";

import { useEffect, useRef, useState } from "react";
import { back, front, idea, moving, puffs, smoke } from "./machine";

// Studio's own backtests of three of its templates, and SPY over the same days (December 2026).
const STORMS = [["China and oil", 2015, -0.13], ["Euro debt", 2011, -0.186], ["Late 2018", 2018, -0.193], ["Covid crash", 2020, -0.337], ["Dot-com bust", 2000, -0.475], ["Financial crisis", 2008, -0.552]] as const;
const IDEAS = [["12-month momentum", [-0.108, -0.264, -0.294, -0.335, -0.232, -0.419]], ["Buy the dip", [-0.083, -0.122, -0.137, -0.168, 0.171, -0.119]], ["Above the 200-day", [-0.092, -0.135, -0.215, -0.215, -0.48, -0.408]]] as const;
const pc = (v: number) => `${v < 0 ? "−" : "+"}${Math.abs(v * 100).toFixed(0)}%`;
const W = 1320, H = 800, OX = 872, OY = 282, ZOOM = 0.98;

export function Tunnel() {
  const view = useRef<HTMLCanvasElement>(null), [storm, setStorm] = useState(0), [which, setWhich] = useState(0), [mine, setMine] = useState(false), now = useRef({ storm: 0, which: 0 });
  const [name, year, market] = STORMS[storm]!, own = IDEAS[which]![1][storm]!;
  useEffect(() => { now.current = { storm, which }; view.current?.dispatchEvent(new Event("tune")); }, [storm, which]);
  useEffect(() => {
    if (mine || matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    let on = false; const eye = new IntersectionObserver(([e]) => { on = Boolean(e?.isIntersecting); }, { threshold: 0.45 }), tick = setInterval(() => { if (on) setStorm((s) => (s + 1) % STORMS.length); }, 5200);
    if (view.current) eye.observe(view.current);
    return () => { eye.disconnect(); clearInterval(tick); };
  }, [mine]);
  useEffect(() => {
    const cv = view.current, c = cv?.getContext("2d"); if (!cv || !c) return;
    const calm = matchMedia("(prefers-reduced-motion: reduce)").matches, px = Math.min(devicePixelRatio, 2), S = px * ZOOM, air = { wind: 0.2, fall: 0.1 }, list = puffs(230);
    const place = (k: CanvasRenderingContext2D) => { k.setTransform(S, 0, 0, S, OX * px, OY * px); k.lineJoin = "round"; };
    const still = (draw: (k: CanvasRenderingContext2D) => void) => { const o = document.createElement("canvas"); o.width = W * px; o.height = H * px; const k = o.getContext("2d")!; place(k); draw(k); return o; };
    cv.width = W * px; cv.height = H * px; const A = still(back), B = still(front);
    let frame = 0, last = 0, t = 0, turn = 0;
    const want = () => ({ wind: 0.16 + (-STORMS[now.current.storm]![2] / 0.552) * 0.84, fall: -IDEAS[now.current.which]![1][now.current.storm]! / 0.48 });
    const paint = () => {
      const lay = (o: HTMLCanvasElement) => { c.setTransform(1, 0, 0, 1, 0, 0); c.drawImage(o, 0, 0); place(c); };
      c.setTransform(1, 0, 0, 1, 0, 0); c.clearRect(0, 0, cv.width, cv.height); place(c); smoke(c, list, -260, 6, t, air); lay(A);
      const far = list.filter((p) => p.y < 0), near = list.filter((p) => p.y >= 0); smoke(c, far, 178, 440, t, air); idea(c, t, air); smoke(c, near, 178, 440, t, air);
      lay(B); moving(c, turn, air); smoke(c, list, 664, 860, t, air);
    };
    const step = (ms: number) => {
      const dt = Math.min((ms - last) / 1000 || 0.016, 0.05), w = want(), ease = 1 - Math.exp(-dt * 1.5); last = ms; t += dt; air.wind += (w.wind - air.wind) * ease; air.fall += (w.fall - air.fall) * ease; turn += dt * (0.8 + air.wind * 7.5);
      for (const p of list) { p.x += dt * p.v * (70 + air.wind * 520); if (p.x > 870) p.x -= 1060; }
      paint(); frame = requestAnimationFrame(step);
    };
    const settle = () => { Object.assign(air, want()); paint(); };
    if (calm) { settle(); cv.addEventListener("tune", settle); return () => cv.removeEventListener("tune", settle); }
    paint(); const eye = new IntersectionObserver(([e]) => { cancelAnimationFrame(frame); if (e?.isIntersecting) { last = performance.now(); frame = requestAnimationFrame(step); } }); eye.observe(cv);
    return () => { eye.disconnect(); cancelAnimationFrame(frame); };
  }, []);
  return (
    <div className="hm-tunnel">
      <canvas ref={view} role="img" aria-label="A wind tunnel with your idea in it as a paper dart. The harder the market fell, the harder the wind blows; the more the idea lost, the further the dart drops." />
      <h2>Break it here.<br /><span>Not with your money.</span></h2>
      <dl aria-live="polite"><div><dt>{name}, {year}</dt><dd>{pc(market)}</dd></div><div data-own><dt>{IDEAS[which]![0]}</dt><dd data-up={own > 0 || undefined}>{pc(own)}</dd></div></dl>
      <div className="desk">
        <div role="group" aria-label="Strategy">{IDEAS.map(([label], i) => <button key={label} type="button" aria-pressed={i === which} onClick={() => { setWhich(i); setMine(true); }}>{label}</button>)}</div>
        <input type="range" min={0} max={STORMS.length - 1} step={1} value={storm} aria-label="How hard the market fell" aria-valuetext={`${name}, ${year}`} style={{ "--at": storm / (STORMS.length - 1) } as React.CSSProperties} onChange={(e) => { setStorm(Number(e.target.value)); setMine(true); }} />
      </div>
    </div>
  );
}
