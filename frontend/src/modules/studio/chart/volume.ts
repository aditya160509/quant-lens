import type { Ohlcv } from "./bars";

/** Where the close sits in the bar's range, 0 (on the low) to 1 (on the high); a flat bar is 0.5. */
export const closeShare = (b: Ohlcv) => (b.high > b.low ? (b.close - b.low) / (b.high - b.low) : 0.5);

/** Volume over its trailing `n`-bar mean (the bar itself included); 1 while a bar has no volume to compare with. */
export function relativeVolume(bars: readonly Ohlcv[], n = 20): Float32Array {
  const out = new Float32Array(bars.length);
  let sum = 0;
  for (let i = 0; i < bars.length; i++) {
    sum += bars[i]!.volume - (i >= n ? bars[i - n]!.volume : 0);
    const mean = sum / Math.min(i + 1, n);
    out[i] = mean > 0 ? bars[i]!.volume / mean : 1;
  }
  return out;
}

/** Adds one bar's volume evenly over the rows its high-low range covers; parts outside the grid are dropped, not squeezed in. */
function spread(acc: Float32Array | Float64Array, bar: Ohlcv, row: (price: number) => number) {
  const a = row(bar.high), b = row(bar.low), top = Math.min(a, b), bottom = Math.max(a, b), span = Math.max(bottom - top, 1);
  if (!Number.isFinite(span) || !(bar.volume > 0)) return;
  const each = bar.volume / span, end = Math.max(bottom, top + 1);
  for (let r = Math.max(0, Math.floor(top)); r < Math.min(acc.length, Math.ceil(end)); r++) acc[r]! += each * (Math.min(r + 1, end) - Math.max(r, top));
}

/** Traded volume at each price, bar by bar, fading by half every `half` bars. Column c uses bars up to and including `from + c`, never later ones.
 *  `row` maps a price to a (fractional) row; the result is column-major, `rows` cells per column. */
export function volumeMap(bars: readonly Ohlcv[], from: number, to: number, rows: number, half: number, row: (price: number) => number): Float32Array {
  const cols = Math.max(0, to - from + 1), out = new Float32Array(cols * rows), acc = new Float32Array(rows), keep = 0.5 ** (1 / half);
  for (let i = Math.max(0, from - half * 6); i <= to; i++) {
    for (let r = 0; r < rows; r++) acc[r]! *= keep;
    spread(acc, bars[i]!, row);
    if (i >= from) out.set(acc, (i - from) * rows);
  }
  return out;
}

export type Profile = { up: Float64Array; down: Float64Array; max: number; poc: number; va: [number, number] };
/** Volume by price over a range of bars, split by up and down days, with the busiest row and the rows around it that hold 70% of the volume. */
export function volumeProfile(bars: readonly Ohlcv[], from: number, to: number, rows: number, row: (price: number) => number): Profile {
  const up = new Float64Array(rows), down = new Float64Array(rows);
  for (let i = Math.max(0, from); i <= to; i++) { const b = bars[i]!; spread(b.close >= b.open ? up : down, b, row); }
  let max = 0, poc = 0, total = 0;
  for (let r = 0; r < rows; r++) { const v = up[r]! + down[r]!; total += v; if (v > max) { max = v; poc = r; } }
  let lo = poc, hi = poc, held = max;
  while (held < total * 0.7 && (lo > 0 || hi < rows - 1)) {
    const a = lo > 0 ? up[lo - 1]! + down[lo - 1]! : -1, b = hi < rows - 1 ? up[hi + 1]! + down[hi + 1]! : -1;
    if (a >= b) held += up[--lo]! + down[lo]!; else held += up[++hi]! + down[hi]!;
  }
  return { up, down, max, poc, va: [lo, hi] };
}

export type Bubble = { time: number; price: number; size: number; share: number };
/** One bubble per `group` bars: price weighted by volume, size as volume against the usual, share as where those bars closed in their ranges. */
export function bubbles(bars: readonly Ohlcv[], rel: Float32Array, from: number, to: number, group: number): Bubble[] {
  const out: Bubble[] = [];
  for (let g = Math.floor(Math.max(0, from) / group) * group; g <= to; g += group) {
    let v = 0, pv = 0, sv = 0, r = 0, n = 0;
    for (let i = g; i < Math.min(g + group, bars.length); i++) { const b = bars[i]!; v += b.volume; pv += b.volume * (b.high + b.low + b.close) / 3; sv += b.volume * closeShare(b); r += rel[i]!; n++; }
    if (v > 0) out.push({ time: bars[Math.min(g + (n >> 1), bars.length - 1)]!.time, price: pv / v, size: r / n, share: sv / v });
  }
  return out;
}

/** First index whose time is >= `t` (times ascending); `bars.length` when none is. */
export function firstAt(bars: readonly { time: number }[], t: number): number {
  let lo = 0, hi = bars.length;
  while (lo < hi) { const m = (lo + hi) >> 1; if (bars[m]!.time < t) lo = m + 1; else hi = m; }
  return lo;
}
