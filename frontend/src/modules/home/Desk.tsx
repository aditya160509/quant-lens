"use client";

import { useState, type PointerEvent } from "react";
import { Bell, Camera, ChevronDown, ChevronRight, Crosshair, Eraser, FlaskConical, Home, Layers, Lock, Maximize2, MoreHorizontal, Pencil, PieChart, Play, Plus, RectangleHorizontal, Search, Settings2, Share2, Star, Trash2, TrendingUp, Undo2, Waves, ZoomIn, CandlestickChart, Tag } from "@/kit/icons";
import { Mark } from "@/workspace/Mark";
import answers from "./answers.json";
import { Tester } from "./Tester";
import { useSeen } from "./useSeen";

type Bar = [string, number, number, number, number, number, number, number];
const SPY = answers.spy as Bar[], W = 1000, H = 520, LOW = Math.min(...SPY.map((b) => Math.min(b[3], b[5]))), HIGH = Math.max(...SPY.map((b) => Math.max(b[2], b[7]))), STEP = W / SPY.length;
const x = (i: number) => (i + 0.5) * STEP, y = (v: number) => H - 20 - ((v - LOW) / (HIGH - LOW)) * (H - 50);
const line = (k: 5 | 6 | 7) => SPY.map((b, i) => `${i ? "L" : "M"}${x(i).toFixed(1)} ${y(b[k]).toFixed(1)}`).join("");
const band = `${line(7)}${[...SPY].reverse().map((b, i) => `L${x(SPY.length - 1 - i).toFixed(1)} ${y(b[5]).toFixed(1)}`).join("")}Z`, STEPS = [0, 1, 2, 3, 4].map((i) => LOW + ((HIGH - LOW) * (i + 0.4)) / 5);
const MONTHS = SPY.flatMap((b, i) => (i > 5 && b[0].slice(5, 7) !== SPY[i - 1]![0].slice(5, 7) ? [[i, new Date(b[0]).toLocaleDateString("en-US", { month: "short", timeZone: "UTC" })] as const] : []));
const TOOLS = [Crosshair, TrendingUp, RectangleHorizontal, Pencil, Tag, Eraser, ZoomIn, Lock, Trash2], RAIL = [Home, Search, CandlestickChart, PieChart, Layers, Waves, FlaskConical];

/** Studio as it is, drawn in the page: real candles, with the tester open over it. */
export function Desk() {
  const [box, seen] = useSeen<HTMLDivElement>(0.3), [hot, setHot] = useState<number | null>(null), at = hot ?? SPY.length - 1, b = SPY[at]!, last = SPY[SPY.length - 1]!, move = b[4] / (SPY[at - 1]?.[4] ?? b[1]) - 1;
  const point = (e: PointerEvent<HTMLDivElement>) => { const r = e.currentTarget.getBoundingClientRect(); setHot(Math.min(Math.max(Math.floor(((e.clientX - r.left) / r.width) * SPY.length), 0), SPY.length - 1)); };
  return (
    <div className="hm-desk" ref={box} data-seen={seen || undefined}>
      <div className="win">
        <div className="rail"><Mark />{RAIL.map((I, i) => <span key={i} data-on={i === 2 || undefined}><I size={17} /></span>)}</div>
        <aside>
          <header>Studio<span><MoreHorizontal size={16} /><i><Plus size={15} /></i></span></header>
          <span><Home size={15} />Home</span><span><Pencil size={15} />Build</span><span><FlaskConical size={15} />Validate</span><span><Bell size={15} />Live</span><span><Settings2 size={15} />Data</span>
          <h4>Strategies<ChevronDown size={11} /></h4>
          <span data-on><TrendingUp size={15} />12-month momentum</span><span><Undo2 size={15} />Buy the dip</span><span><Waves size={15} />Above the 200-day</span><span><CandlestickChart size={15} />Moving average cross</span>
          <h4>Workspace<ChevronDown size={11} /></h4>
          <span><PieChart size={15} />Portfolio</span><span><Layers size={15} />Factors</span><span><FlaskConical size={15} />Research</span>
        </aside>
        <div className="main">
          <div className="crumb"><CandlestickChart size={16} />Studio<ChevronRight size={12} /><b><TrendingUp size={16} />12-month momentum</b><Star size={15} className="gold" /><MoreHorizontal size={16} /><span><Share2 size={16} /><Bell size={16} /></span></div>
          <div className="pills"><span data-on>Overview</span><span>Trades</span><span>Checks</span><span>Tearsheet</span><div><i><Camera size={15} /></i><i><Maximize2 size={14} /></i><span>Overlays<ChevronDown size={12} /></span><span className="run"><Play size={13} />Run</span></div></div>
          <div className="chart">
            <div className="tools">{TOOLS.map((I, i) => <I key={i} size={17} />)}</div>
            <div className="plot">
              <div className="read"><b>SPY</b><span>1D</span>{(["O", "H", "L", "C"] as const).map((k, i) => <span key={k}>{k} <em data-up={move >= 0}>{b[(i + 1) as 1 | 2 | 3 | 4].toFixed(2)}</em></span>)}<em data-up={move >= 0}>{move < 0 ? "−" : "+"}{Math.abs(move * 100).toFixed(2)}%</em></div>
              <div className="field" onPointerMove={point} onPointerLeave={() => setHot(null)}>
                <svg viewBox={`0 0 ${W} ${H}`} preserveAspectRatio="none" role="img" aria-label="Daily candles of SPY with a 20-day band">
                  {STEPS.map((v) => <line key={v} x1={0} x2={W} y1={y(v)} y2={y(v)} className="grid" />)}
                  <path d={band} className="band" /><path d={line(7)} className="edge" /><path d={line(5)} className="edge" /><path d={line(6)} className="mid" />
                  {SPY.map((c, i) => { const up = c[4] >= c[1], t = y(Math.max(c[1], c[4])); return <g key={c[0]} className={up ? "up" : "down"}><line x1={x(i)} x2={x(i)} y1={y(c[2])} y2={y(c[3])} /><rect x={x(i) - STEP * 0.32} width={STEP * 0.64} y={t} height={Math.max(1.5, Math.abs(y(c[1]) - y(c[4])))} /></g>; })}
                  <line x1={0} x2={W} y1={y(last[4])} y2={y(last[4])} className="last" />{hot === null ? null : <><line x1={x(at)} x2={x(at)} y1={0} y2={H} className="cross" /><line x1={0} x2={W} y1={y(b[4])} y2={y(b[4])} className="cross" /></>}
                </svg>
                <div className="scale">{STEPS.map((v) => <span key={v} style={{ top: `${(y(v) / H) * 100}%` }}>{v.toFixed(2)}</span>)}<b style={{ top: `${(y(last[4]) / H) * 100}%` }}>{last[4].toFixed(2)}</b>{hot === null ? null : <i style={{ top: `${(y(b[4]) / H) * 100}%` }}>{b[4].toFixed(2)}</i>}</div>
                <div className="when">{MONTHS.map(([i, m]) => <span key={i} style={{ left: `${(x(i) / W) * 100}%` }}>{m}</span>)}</div>
              </div>
            </div>
          </div>
        </div>
      </div>
      <Tester go={seen} />
    </div>
  );
}
