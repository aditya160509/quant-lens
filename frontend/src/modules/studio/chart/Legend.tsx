"use client";

import type { Vela } from "@luxalgo/vela";
import { useEffect, useRef, useState } from "react";
import type { Ohlcv } from "./bars";
import { rampCss } from "./layers";
import { firstAt, relativeVolume } from "./volume";

const compact = new Intl.NumberFormat("en-US", { notation: "compact", maximumFractionDigits: 1 });
/** Open, high, low, close, change and volume of the bar under the crosshair, else the last bar. Its own component, so mouse moves never re-render the chart. */
export function Legend({ chart, bars, heat, light }: { chart: Vela; bars: Ohlcv[]; heat: boolean; light: boolean }) {
  const [time, setTime] = useState<number | null>(null);
  const rel = useRef<Float32Array | null>(null);
  useEffect(() => { rel.current = relativeVolume(bars); }, [bars]);
  useEffect(() => chart.renderer.onCrosshairMove((e) => setTime(e.time ?? null)), [chart]);
  const i = time == null ? bars.length - 1 : Math.min(bars.length - 1, firstAt(bars, time)), b = bars[i], before = bars[i - 1];
  if (!b) return null;
  const chg = before ? b.close - before.close : 0, up = chg >= 0, dp = b.close < 1 ? 4 : 2, tone = up ? "up" : "down", r = rel.current?.[i];
  return (
    <div className="ch-legend">
      {(["open", "high", "low", "close"] as const).map((k) => <span key={k}><i>{k[0]!.toUpperCase()}</i><b className={tone}>{b[k].toFixed(dp)}</b></span>)}
      {before ? <b className={tone}>{up ? "+" : "−"}{Math.abs(chg).toFixed(dp)} ({up ? "+" : "−"}{Math.abs((chg / before.close) * 100).toFixed(2)}%)</b> : null}
      <span><i>Vol</i><b>{compact.format(b.volume)}</b>{r ? <em title="Against its 20-bar average">{r.toFixed(1)}×</em> : null}</span>
      {heat ? <span className="ch-ramp"><i>Volume at price</i><u style={{ background: rampCss(light) }} /></span> : null}
    </div>
  );
}
