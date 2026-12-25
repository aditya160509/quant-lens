"use client";

import { useEffect, useRef, useState } from "react";

type Paths = { best: number; paths: number[][] };
type Shown = { x: number; y: number; made: number; best: boolean };

/** Every made-up strategy from the same start. The one that did best is lit, and pointing at any other lights it too. */
export function Luck({ years }: { years: number }) {
  const back = useRef<HTMLCanvasElement>(null), front = useRef<HTMLCanvasElement>(null), [shown, setShown] = useState<Shown | null>(null), point = useRef<(x: number, y: number) => void>(undefined);
  useEffect(() => {
    const a = back.current, b = front.current, base = a?.getContext("2d"), top = b?.getContext("2d");
    if (!a || !b || !base || !top) return;
    const off = new AbortController(), still = matchMedia("(prefers-reduced-motion: reduce)").matches;
    let luck: Paths | undefined, frame = 0, w = 0, h = 0, far = 1, seen = false, begun = false, done = false;
    const n = () => luck!.paths[0]!.length, x = (i: number) => (i / (n() - 1)) * w, y = (v: number) => h * 0.56 - (v / far) * h * 0.5;
    const line = (pen: CanvasRenderingContext2D, p: number[], from: number, to: number) => { pen.beginPath(); pen.moveTo(x(from), y(p[from]!)); for (let i = from + 1; i <= to; i++) pen.lineTo(x(i), y(p[i]!)); pen.stroke(); };
    const lit = (p: number[], to: number, colour: string, glow: string) => { top.strokeStyle = colour; top.shadowColor = glow; top.shadowBlur = 24; top.lineWidth = 2.25; line(top, p, 0, to); };
    const crowd = (from: number, to: number) => { base.lineWidth = 0.75; base.strokeStyle = "rgba(142, 176, 240, 0.2)"; luck!.paths.forEach((p, i) => { if (i !== luck!.best) line(base, p, from, to); }); };
    const wipe = () => top.clearRect(0, 0, w, h);
    const fit = () => {
      const px = Math.min(devicePixelRatio, 2); w = a.clientWidth; h = a.clientHeight;
      for (const [c, pen] of [[a, base], [b, top]] as const) { c.width = w * px; c.height = h * px; pen.setTransform(px, 0, 0, px, 0, 0); pen.lineJoin = "round"; }
    };
    const whole = () => { fit(); crowd(0, n() - 1); lit(luck!.paths[luck!.best]!, n() - 1, "#ffd9a0", "#ff9a3d"); done = true; };
    const start = () => {
      if (!luck || !seen || begun) return;
      begun = true;
      if (still) { whole(); return; }
      fit();
      const t0 = performance.now(); let at = 0;
      const step = (now: number) => {
        const t = Math.min((now - t0) / 2600, 1), to = Math.max(1, Math.round((1 - (1 - t) ** 2.4) * (n() - 1)));
        if (to > at) { crowd(at, to); at = to; wipe(); lit(luck!.paths[luck!.best]!, to, "#ffd9a0", "#ff9a3d"); }
        if (t < 1) frame = requestAnimationFrame(step); else done = true;
      };
      frame = requestAnimationFrame(step);
    };
    point.current = (px, py) => {
      if (!done || !luck) return;
      const i = Math.min(Math.max(Math.round((px / w) * (n() - 1)), 1), n() - 1);
      let k = luck.best, gap = 28;
      luck.paths.forEach((p, j) => { const d = Math.abs(y(p[i]!) - py); if (d < gap) { gap = d; k = j; } });
      const p = luck.paths[k]!; wipe(); lit(luck.paths[luck.best]!, n() - 1, "#ffd9a0", "#ff9a3d"); if (k !== luck.best) lit(p, n() - 1, "#dbe7ff", "#5f93ff");
      setShown({ x: x(i), y: y(p[i]!), made: Math.expm1(p[n() - 1]! / 100 / years), best: k === luck.best });
    };
    fetch("/luck.json", { signal: off.signal }).then((r) => r.json()).then((got: Paths) => { luck = got; far = Math.max(...got.paths.map((p) => Math.max(...p.map(Math.abs)))); start(); }).catch(() => undefined); // without it the words still say it
    const eye = new IntersectionObserver(([e]) => { if (e?.isIntersecting) { seen = true; start(); } }, { threshold: 0.3 }), size = new ResizeObserver(() => { if (done && a.clientWidth !== w) whole(); });
    eye.observe(a); size.observe(a);
    return () => { off.abort(); eye.disconnect(); size.disconnect(); cancelAnimationFrame(frame); };
  }, [years]);
  return (
    <div className="hm-paths" onPointerMove={(e) => { const r = e.currentTarget.getBoundingClientRect(); point.current?.(e.clientX - r.left, e.clientY - r.top); }} onPointerLeave={() => setShown(null)}>
      <canvas ref={back} aria-hidden /><canvas ref={front} aria-hidden />
      {shown ? <span className="hm-tip" style={{ transform: `translate(${shown.x}px, ${shown.y}px)` }} data-best={shown.best || undefined}><i /><b>{shown.made < 0 ? "−" : "+"}{Math.abs(shown.made * 100).toFixed(1)}% a year</b></span> : null}
    </div>
  );
}
