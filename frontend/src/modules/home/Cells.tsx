"use client";

import { useState } from "react";
import answers from "./answers.json";
import { useSeen } from "./useSeen";

const RISK = [...answers.holdings].sort((a, b) => b.risk - a.risk).slice(0, 8), MOST = RISK[0]!.risk;
// One strategy, Studio's 12-month momentum template, said four ways, and its backtest in named shocks (December 2026).
const WAYS = [
  ["English", "Buy when 12-month return is in the\ntop 10%. Sell when it leaves the\ntop 30%. Hold ten at most."],
  ["Blocks", "Enter   12-month return   ranks above   90%\nExit    12-month return   ranks below   70%\nHold    10 at most        equal share"],
  ["Formula", "enter  rank(roc(close, 252)) > 0.9\nexit   rank(roc(close, 252)) < 0.7"],
  ["Python", "class Strategy:\n    def on_bar(self, ctx):\n        if ctx.position <= 0 and ctx.rule(\"rank(roc(close, 252)) > 0.9\"):\n            ctx.buy()\n        elif ctx.position > 0 and ctx.rule(\"rank(roc(close, 252)) < 0.7\"):\n            ctx.sell()"],
] as const;
const SHOCKS = [["Taper tantrum", -0.4, -5.6], ["China and oil", -10.8, -13.0], ["Volmageddon", -10.8, -10.1], ["Late 2018", -29.4, -19.3], ["Covid crash", -33.5, -33.7], ["Meme squeeze", 15.5, 3.4]] as const;
const sign = (v: number) => `${v < 0 ? "−" : "+"}${Math.abs(v).toFixed(1)}%`;

export function Risk() {
  const [box, seen] = useSeen<HTMLDivElement>();
  return <div ref={box} className="hm-risk" data-seen={seen || undefined}>{RISK.map((h, i) => <div key={h.name} style={{ "--i": i } as React.CSSProperties}><b>{h.name}</b><span className="bars"><i style={{ width: `${(h.weight / MOST) * 100}%` }} /><i style={{ width: `${(h.risk / MOST) * 100}%` }} /></span><span>{(h.weight * 100).toFixed(0)}%</span><strong>{(h.risk * 100).toFixed(0)}%</strong></div>)}</div>;
}

export function Lean() {
  const [box, seen] = useSeen<HTMLDivElement>();
  return <div ref={box} className="hm-lean" data-seen={seen || undefined}>{answers.styles.slice(0, 8).map((s) => <div key={s.name}><span>{s.name}</span><span className="rule"><i style={{ left: `${s.usual}%` }} /><i style={{ left: `${seen ? s.mine : s.usual}%` }} /></span><b>{s.mine > s.usual ? "+" : "−"}{Math.abs(s.mine - s.usual)}</b></div>)}</div>;
}

export function Ways() {
  const [at, setAt] = useState(0);
  return <div className="hm-ways"><div role="group" aria-label="Ways to write a strategy">{WAYS.map(([name], i) => <button key={name} type="button" aria-pressed={i === at} onClick={() => setAt(i)}>{name}</button>)}</div><pre key={at} data-plain={at === 0 || undefined} data-long={at === 3 || undefined}>{WAYS[at]![1]}</pre></div>;
}

export function Shocks() {
  const [box, seen] = useSeen<HTMLDivElement>();
  return <div ref={box} className="hm-shocks" data-seen={seen || undefined}>{SHOCKS.map(([name, own, spy], i) => <div key={name} style={{ "--i": i } as React.CSSProperties}><span>{name}</span><span className="axis">{[own, spy].map((v, k) => <i key={k} data-up={v > 0 || undefined} style={{ width: `${Math.abs(v) * 5}%` }} />)}</span><b>{sign(own)}</b></div>)}</div>;
}
