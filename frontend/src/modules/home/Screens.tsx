"use client";

import Image from "next/image";
import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import { Gauge, CandlestickChart, FlaskConical, History, PieChart, SlidersHorizontal, Waves, X } from "@/kit/icons";
import backtest from "./img/app/backtest.webp";
import build from "./img/app/build.webp";
import chart from "./img/app/chart.webp";
import portfolio from "./img/app/portfolio.webp";
import risk from "./img/app/risk.webp";
import stress from "./img/app/stress.webp";
import test from "./img/app/test.webp";

// Pictures of the app itself, 1440 by 860. `rows`: which pages its own side list opens, by their place in it.
const STUDIO = { 1: 0, 2: 1, 3: 2 } as Record<number, number>, OWN = { 0: 4, 2: 5, 3: 6 } as Record<number, number>;
const SCREENS = [
  { name: "Chart", icon: CandlestickChart, src: chart, to: "/studio/chart", rows: STUDIO }, { name: "Build", icon: SlidersHorizontal, src: build, to: "/studio/build", rows: {} }, { name: "Backtest", icon: History, src: backtest, to: "/studio/backtest", rows: STUDIO },
  { name: "Test", icon: FlaskConical, src: test, to: "/factors/test", rows: {} },
  { name: "Portfolio", icon: PieChart, src: portfolio, to: "/portfolio", rows: OWN }, { name: "Risk", icon: Gauge, src: risk, to: "/portfolio/risk", rows: OWN }, { name: "Stress", icon: Waves, src: stress, to: "/portfolio/stress", rows: OWN },
];

/** The app, as it is. Its own side list and the dock change the page; Live puts the running app in the frame. */
export function Screens() {
  const [at, setAt] = useState(0), [mine, setMine] = useState(false), [live, setLive] = useState(false), box = useRef<HTMLDivElement>(null), frame = useRef<HTMLIFrameElement>(null), now = SCREENS[at]!;
  useEffect(() => {
    if (mine || matchMedia("(prefers-reduced-motion: reduce)").matches) return; let on = false;
    const eye = new IntersectionObserver(([e]) => { on = Boolean(e?.isIntersecting); }, { threshold: 0.6 }), tick = setInterval(() => { if (on) setAt((v) => (v + 1) % SCREENS.length); }, 5000); eye.observe(box.current!);
    return () => { eye.disconnect(); clearInterval(tick); };
  }, [mine]);
  useEffect(() => { if (!live) return; const fit = () => { frame.current!.style.transform = `scale(${box.current!.clientWidth / 1440})`; }, size = new ResizeObserver(fit); fit(); size.observe(box.current!); return () => size.disconnect(); }, [live, at]);
  const go = (i: number) => { setAt(i); setMine(true); };
  return (
    <div className="hm-screens">
      <div className="win" ref={box}>
        {SCREENS.map((s, i) => <Image key={s.name} src={s.src} alt={i === at ? `The ${s.name} page of ATLAS` : ""} sizes="(max-width: 1360px) 100vw, 1320px" quality={90} priority={i === 0} data-on={i === at || undefined} />)}
        {live ? <iframe ref={frame} key={now.to} src={now.to} title={`${now.name}, running`} width={1440} height={860} /> : Object.entries(now.rows).map(([row, to]) => <button key={row} type="button" className="spot" style={{ top: `${((57 + Number(row) * 30.8) / 860) * 100}%` }} aria-label={`Show ${SCREENS[to]!.name}`} onClick={() => go(to)} />)}
      </div>
      <div className="dock">
        <div role="tablist" aria-label="Pages of the app" style={{ "--at": at } as React.CSSProperties}><i aria-hidden />{SCREENS.map((s, i) => { const Icon = s.icon; return <button key={s.name} type="button" role="tab" aria-selected={i === at} onClick={() => go(i)}><Icon size={16} aria-hidden />{s.name}</button>; })}</div>
        <button type="button" className="live" aria-pressed={live} onClick={() => { setLive(!live); setMine(true); }}>{live ? <X size={15} aria-hidden /> : <span className="dot" aria-hidden />}Live</button>
      </div>
      <Link href={now.to} className="hm-out">Open {now.name}</Link>
    </div>
  );
}
