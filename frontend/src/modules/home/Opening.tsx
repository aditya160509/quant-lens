"use client";

import Image from "next/image";
import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import { Desk } from "./Desk";
import { earth, part, type Candle } from "./earth";
import lights from "./img/lights.webp";
import night from "./img/night.webp";
import { stage } from "./stage";

/** The Earth at night, then its lights land as the chart in the app. On a phone, or for people who ask for less motion, the two simply follow each other. */
export function Opening() {
  const box = useRef<HTMLElement>(null), view = useRef<HTMLCanvasElement>(null), head = useRef<HTMLDivElement>(null), app = useRef<HTMLDivElement>(null), [landed, setLanded] = useState(false);
  useEffect(() => {
    const trip = { at: 0 }, long = matchMedia("(min-width: 1001px) and (prefers-reduced-motion: no-preference)"); let raf = 0, was = -1;
    const candles = (): Candle[] => {
      const o = view.current!.getBoundingClientRect(), tilt = app.current!.style.transform; app.current!.style.transform = "none";
      const list = [...app.current!.querySelectorAll<SVGGElement>("[data-candle]")].map((g) => { const w = g.children[0]!.getBoundingClientRect(), b = g.children[1]!.getBoundingClientRect(); return { x: b.x + b.width / 2 - o.x, wide: b.width, high: w.y - o.y, low: w.bottom - o.y, top: b.y - o.y, bottom: b.bottom - o.y, up: g.classList.contains("up") }; });
      app.current!.style.transform = tilt; return list;
    };
    const step = () => {
      raf = requestAnimationFrame(step); const r = box.current!.getBoundingClientRect(); if (r.bottom < -200) return;
      if (!long.matches) { if (was !== -2) { was = -2; trip.at = 0; for (const el of [head.current!, app.current!]) el.removeAttribute("style"); } if (app.current!.getBoundingClientRect().top < innerHeight * 0.6) setLanded(true); return; }
      const want = Math.min(Math.max(-r.top / (r.height - innerHeight), 0), 1); trip.at += (want - trip.at) * 0.11; if (Math.abs(want - trip.at) < 0.0004) trip.at = want;
      if (trip.at === was) return; const p = (was = trip.at), out = part(p, 0.03, 0.26), into = part(p, 0.7, 0.9);
      head.current!.style.cssText = `opacity:${1 - out};transform:translateY(${-out * 90}px) scale(${1 - out * 0.04});visibility:${out > 0.99 ? "hidden" : "visible"}`;
      app.current!.style.cssText = `opacity:${into};transform:scale(${0.985 + into * 0.015});visibility:${into < 0.01 ? "hidden" : "visible"}`; if (p > 0.9) setLanded(true);
    };
    step(); const end = stage(view.current!, (T, renderer) => earth(T, renderer, lights.src, trip, candles), { smooth: false });
    return () => { cancelAnimationFrame(raf); end(); };
  }, []);
  return (
    <section className="hm-open" ref={box}>
      <div className="stay">
        <Image src={night} alt="" priority sizes="100vw" quality={90} className="still" />
        <canvas ref={view} role="img" aria-label="The Earth at night from space, made from NASA's map of city lights" />
        <div className="head" ref={head}><h1>Is it real, or just luck?</h1><Link href="/factors/test" className="hm-btn">Test an idea</Link></div>
        <div className="app" ref={app}><Desk go={landed} /></div>
      </div>
    </section>
  );
}
