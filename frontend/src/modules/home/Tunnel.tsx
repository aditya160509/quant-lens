"use client";

import { useEffect, useRef, useState } from "react";
import answers from "./answers.json";
import { back, front, idea, moving, puffs, smoke } from "./machine";

// Studio's own backtests of three of its templates, and SPY over the same days (December 2026), oldest storm first.
const STORMS = [["Dot-com bust", -0.475, "2000-03-24", "2002-10-09"], ["Financial crisis", -0.552, "2007-10-09", "2009-03-09"], ["Euro debt", -0.186, "2011-04-29", "2011-10-03"], ["China and oil", -0.13, "2015-05-21", "2016-02-11"], ["Late 2018", -0.193, "2018-09-20", "2018-12-24"], ["Covid crash", -0.337, "2020-02-19", "2020-03-23"]] as const;
const IDEAS = [["12-month momentum", [-0.232, -0.419, -0.264, -0.108, -0.294, -0.335]], ["Buy the dip", [0.171, -0.119, -0.122, -0.083, -0.137, -0.168]], ["Above the 200-day", [-0.48, -0.408, -0.135, -0.092, -0.215, -0.215]]] as const;
const pc = (v: number) => `${v < 0 ? "−" : "+"}${Math.abs(v * 100).toFixed(0)}%`;
const W = 1320, H = 800, OX = 872, OY = 282, ZOOM = 0.98;

const LINE = answers.spy as [number, number][], START = Date.parse("2000-01-03"), LONG = LINE[LINE.length - 1]![0], LOW = Math.log(Math.min(...LINE.map((p) => p[1]))), HIGH = Math.log(Math.max(...LINE.map((p) => p[1])));
const across = (day: number) => (day / LONG) * W, down = (v: number) => 96 - ((Math.log(v) - LOW) / (HIGH - LOW)) * 82, path = (list: [number, number][]) => list.map(([d, v], i) => `${i ? "L" : "M"}${across(d).toFixed(1)} ${down(v).toFixed(1)}`).join("");
const FALLS = STORMS.map(([, , a, b]) => { const from = (Date.parse(a) - START) / 864e5, to = (Date.parse(b) - START) / 864e5; return { from: across(from), to: across(to), d: path(LINE.filter(([d]) => d >= from - 8 && d <= to + 8)) }; }), ALL = path(LINE);

/** The market since 2000. Each of its falls is a storm to put the idea in. */
function Market({ storm, pick }: { storm: number; pick: (i: number) => void }) {
  return (
    <fieldset className="market" onPointerMove={(e) => { if (e.pointerType !== "mouse") return; const b = e.currentTarget.getBoundingClientRect(), at = ((e.clientX - b.left) / b.width) * W; let best = -1, near = 46; FALLS.forEach((f, i) => { const off = Math.max(f.from - at, at - f.to, 0); if (off < near) { near = off; best = i; } }); if (best >= 0 && best !== storm) pick(best); }}>
      <legend>Pick a fall in the market</legend>
      <svg viewBox={`0 0 ${W} 110`} preserveAspectRatio="none" aria-hidden><defs><linearGradient id="hm-under" x1="0" y1="0" x2="0" y2="1"><stop stopColor="#ffb45e" stopOpacity="0.32" /><stop offset="1" stopColor="#ffb45e" stopOpacity="0" /></linearGradient></defs>
        <path d={ALL} className="all" />{FALLS.map((f, i) => <g key={f.d} data-on={i === storm || undefined}><path d={`${f.d}V110H${f.d.slice(1).split(" ")[0]}Z`} className="under" /><path d={f.d} className="fall" /></g>)}
      </svg>
      {STORMS.map(([name, , from], i) => <label key={name} style={{ left: `${((FALLS[i]!.from + FALLS[i]!.to) / 2 / W) * 100}%` }} data-on={i === storm || undefined}><input type="radio" name="storm" checked={i === storm} onChange={() => pick(i)} aria-label={name} /><span>{from.slice(0, 4)}</span></label>)}
    </fieldset>
  );
}

export function Tunnel() {
  const view = useRef<HTMLCanvasElement>(null), [storm, setStorm] = useState(1), [which, setWhich] = useState(0), [mine, setMine] = useState(false), now = useRef({ storm: 1, which: 0 });
  const [name, market] = STORMS[storm]!;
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
    const want = () => ({ wind: 0.16 + (-STORMS[now.current.storm]![1] / 0.552) * 0.84, fall: -IDEAS[now.current.which]![1][now.current.storm]! / 0.48 });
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
      <div className="read" aria-live="polite">
        <p><span>{name}</span><b>{pc(market)}</b></p>
        {IDEAS.map(([label, falls], i) => <button key={label} type="button" aria-pressed={i === which} onClick={() => { setWhich(i); setMine(true); }}><span>{label}</span><b>{pc(falls[storm]!)}</b></button>)}
      </div>
      <Market storm={storm} pick={(i) => { setStorm(i); setMine(true); }} />
    </div>
  );
}
