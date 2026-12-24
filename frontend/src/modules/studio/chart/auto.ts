import type { DrawShape } from "../build/devTypes";
import type { Ohlcv } from "./bars";

type Pivot = { i: number; price: number };
const day = (t: number) => new Date(t).toISOString().slice(0, 10);

/** Swing highs or lows: the extreme of `n` bars each side, so one is known only `n` bars after it. */
export function pivots(bars: readonly Ohlcv[], side: "high" | "low", n = 8): Pivot[] {
  const out: Pivot[] = [], up = side === "high";
  for (let i = n; i < bars.length - n; i++) {
    const p = bars[i]![side];
    let best = true;
    for (let k = i - n; k <= i + n && best; k++) if (k !== i && (up ? bars[k]!.high > p || (bars[k]!.high === p && k < i) : bars[k]!.low < p || (bars[k]!.low === p && k < i))) best = false;
    if (best) out.push({ i, price: p });
  }
  return out;
}

/** The line through two swings that later closes respected, preferring the one with most touches. */
function line(bars: readonly Ohlcv[], p: Pivot[], side: "high" | "low", tol: number): { a: Pivot; b: Pivot; touches: number } | null {
  let best: { a: Pivot; b: Pivot; touches: number } | null = null;
  const recent = p.slice(-7);
  for (let x = 0; x < recent.length; x++) for (let y = x + 1; y < recent.length; y++) {
    const a = recent[x]!, b = recent[y]!, slope = (b.price - a.price) / (b.i - a.i), at = (i: number) => a.price + slope * (i - a.i);
    let holds = true;
    for (let i = a.i; i < bars.length && holds; i++) if (side === "high" ? bars[i]!.close > at(i) + tol : bars[i]!.close < at(i) - tol) holds = false;
    if (!holds) continue;
    const touches = recent.filter((q) => q.i >= a.i && Math.abs(q.price - at(q.i)) <= tol).length;
    if (!best || touches > best.touches || (touches === best.touches && b.i > best.b.i)) best = { a, b, touches };
  }
  return best;
}

/** Support, resistance, and double tops or bottoms over the last `span` bars. Rules of thumb drawn for the eye: they never reach the strategy. */
export function autoShapes(all: readonly Ohlcv[], up: string, down: string, span = 260): DrawShape[] {
  const bars = all.slice(-span);
  if (bars.length < 40) return [];
  const out: DrawShape[] = [], range = bars.reduce((s, b) => s + b.high - b.low, 0) / bars.length, tol = range * 0.6;
  for (const [side, name, color] of [["high", "Resistance", down], ["low", "Support", up]] as const) {
    const p = pivots(bars, side), l = line(bars, p, side, tol);
    if (l) {
      const end = bars.length - 1, slope = (l.b.price - l.a.price) / (l.b.i - l.a.i);
      out.push({ kind: "line", key: null, symbol: null, x1: day(bars[l.a.i]!.time), y1: l.a.price, x2: day(bars[end]!.time), y2: l.a.price + slope * (end - l.a.i), color, text: `${name}, ${l.touches} touches`, width: 1 });
    }
    // Two like swings with a real move between them, confirmed once price closes past that move.
    for (let k = p.length - 1; k > 0; k--) {
      const a = p[k - 1]!, b = p[k]!, mid = bars.slice(a.i, b.i + 1), neck = side === "high" ? Math.min(...mid.map((x) => x.low)) : Math.max(...mid.map((x) => x.high));
      if (b.i - a.i < 12 || Math.abs(a.price - b.price) > range || Math.abs(neck - b.price) < range * 4) continue;
      if (!bars.slice(b.i).some((x) => (side === "high" ? x.close < neck : x.close > neck))) continue;
      out.push({ kind: "label", key: null, symbol: null, x1: day(bars[b.i]!.time), y1: b.price, x2: day(bars[b.i]!.time), y2: b.price, color, text: side === "high" ? "Double top" : "Double bottom", width: 1 });
      break;
    }
  }
  return out;
}
