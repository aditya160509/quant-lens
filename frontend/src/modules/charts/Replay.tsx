"use client";

import { useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { Pause, Play, X } from "@/kit/icons";
import { getBars } from "./api";
import { parse } from "./bricks";
import { desk, useDesk } from "./desk";
import { ours } from "./provider";
import { move, price, tone } from "./Watchlist";

const SPEEDS: [number, string][] = [[2000, "0.5"], [1000, "1"], [333, "3"], [100, "10"], [33, "30"]];
type Trade = { side: 1 | -1; qty: number; at: number };
/** Goes back in time and lets the market play again, with practice trades on the way. Every chart of the layout keeps the same clock. */
export function Replay() {
  const open = useDesk((s) => s.open === "replay"), ws = useDesk((s) => s.ws), symbol = parse(useDesk((s) => s.symbol).replace(/^atlas:/, "")).name, [, draw] = useState(0), [speed, setSpeed] = useState(1000), [picking, setPicking] = useState(true), [held, setHeld] = useState<Trade | null>(null), [made, setMade] = useState(0), [trades, setTrades] = useState(0), [qty, setQty] = useState(100), first = useRef(0), closes = useRef<{ t: number[]; c: number[] }>({ t: [], c: [] }), again = () => draw((n) => n + 1);
  const state = ws?.replay.state, now = state?.cursorTime ?? 0, last = (() => { const { t, c } = closes.current; let lo = 0, hi = t.length; while (lo < hi) { const m = (lo + hi) >> 1; if (t[m]! <= now) lo = m + 1; else hi = m; } return c[lo - 1] ?? NaN; })(), open_ = held ? held.side * (last - held.at) * held.qty : 0;
  useEffect(() => { if (!open || !ws) return; setPicking(true); setHeld(null); setMade(0); setTrades(0); const offs = (["replay:start", "replay:step", "replay:stop"] as const).map((k) => ws.replay.on(k as never, again as never)); return () => { offs.forEach((f) => f()); if (ws.replay.state.active) ws.replay.stop(); }; }, [open, ws]); // eslint-disable-line react-hooks/exhaustive-deps
  const start = async (from: number) => { if (!ws) return; const c = ws.active; first.current = from; const b = await getBars(parse(c.symbol.replace(/^atlas:/, "")).name, ours(c.timeframe)); closes.current = { t: b.map((x) => x.time), c: b.map((x) => x.close) }; if (ws.replay.state.active) ws.replay.stop(); await ws.replay.start({ from }); setPicking(false); again(); };
  useEffect(() => { if (!open || !ws || !picking) return; const off = ws.chart.renderer.onClick((e) => { if (e.time) void start(e.time); }); ws.active.host.classList.add("cht-picking"); const host = ws.active.host; return () => { off(); host.classList.remove("cht-picking"); }; }, [open, ws, picking]); // eslint-disable-line react-hooks/exhaustive-deps
  const trade = (side: 1 | -1) => { if (!Number.isFinite(last)) return; if (held && held.side !== side) { setMade((m) => m + open_); setTrades((n) => n + 1); setHeld(null); } else setHeld((h) => (h ? { side, qty: h.qty + qty, at: (h.at * h.qty + last * qty) / (h.qty + qty) } : { side, qty, at: last })); };
  useEffect(() => { if (!open) return; const key = (e: KeyboardEvent) => { if ((e.target as Element).closest?.("input, textarea, select")) return; if (e.code === "Space" && state?.active) { e.preventDefault(); toggle(); } else if (e.shiftKey && e.key === "ArrowRight") { e.preventDefault(); ws?.replay.step(); again(); } else if (e.shiftKey && e.key === "ArrowLeft") { e.preventDefault(); back(); } }; window.addEventListener("keydown", key); return () => window.removeEventListener("keydown", key); }); if (!open || !ws) return null;
  const toggle = () => { if (ws.replay.state.playing) ws.replay.pause(); else ws.replay.play(speed); again(); }, back = () => { const { t } = closes.current, i = t.findIndex((x) => x > now); const to = t[(i < 0 ? t.length : i) - 2]; if (to) void start(to); };
  return createPortal(<div className="cht-replay" role="toolbar" aria-label="Replay">
    {picking ? <span>Click a bar to start from</span> : <><button type="button" className="icon-btn" aria-label="Back one bar" onClick={back}><svg viewBox="0 0 16 16" width="15" height="15"><path d="M12 3.5 6 8l6 4.5zM4 3.5v9" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinejoin="round" strokeLinecap="round" /></svg></button><button type="button" className="icon-btn" aria-label={state?.playing ? "Pause" : "Play"} onClick={toggle}>{state?.playing ? <Pause size={16} weight="fill" /> : <Play size={16} weight="fill" />}</button><button type="button" className="icon-btn" aria-label="On one bar" onClick={() => { ws.replay.step(); again(); }}><svg viewBox="0 0 16 16" width="15" height="15"><path d="M4 3.5 10 8l-6 4.5zM12 3.5v9" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinejoin="round" strokeLinecap="round" /></svg></button>
      <select className="input" aria-label="Bars in a second" value={speed} onChange={(e) => { const v = Number(e.target.value); setSpeed(v); if (ws.replay.state.playing) ws.replay.play(v); }}>{SPEEDS.map(([ms, t]) => <option key={ms} value={ms}>{t} a second</option>)}</select></>}
    <input type="date" className="input" aria-label="From a day" value={now ? new Date(now).toISOString().slice(0, 10) : ""} onChange={(e) => e.target.value && void start(Date.parse(e.target.value))} />
    {picking ? <button type="button" className="btn" onClick={() => void getBars(symbol, ours(ws.active.timeframe)).then((b) => start(b[Math.floor(b.length * (0.2 + 0.7 * Math.random()))]!.time))}>Any day</button> : <button type="button" className="btn" onClick={() => { ws.replay.stop(); setPicking(true); }}>Pick a bar</button>}
    {!picking ? <><i /><input type="number" className="input cht-qty" aria-label="How many" min={1} value={qty} onChange={(e) => setQty(Math.max(1, Number(e.target.value) || 1))} /><button type="button" className="btn cht-buy" onClick={() => trade(1)}>{held?.side === -1 ? "Close" : "Buy"}</button><button type="button" className="btn cht-sell" onClick={() => trade(-1)}>{held?.side === 1 ? "Close" : "Sell"}</button><div className="cht-book"><b data-tone={tone(made + open_)}>{move(made + open_, 100)}</b><span>{held ? `${held.side > 0 ? "" : "-"}${held.qty} at ${price(held.at)}` : `${trades} ${trades === 1 ? "trade" : "trades"}`}</span></div></> : null}
    <button type="button" className="icon-btn" aria-label="End replay" onClick={() => desk().show(null)}><X size={15} /></button>
  </div>, document.querySelector(".cht-main") ?? document.body);
}
