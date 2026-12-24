import { minMax } from "../build/devStats";

export type Ohlcv = { time: number; open: number; high: number; low: number; close: number; volume: number };
/** Price-only bar types. Each brick or line carries the time of the source bar that completed it; when one bar completes several,
 * the later ones sit 1 ms after the previous, an ordering key for the chart's x-axis only, never an intraday event time. Approximations for display, not signals. */
export const DERIVED = new Set(["renko", "linebreak", "kagi", "pnf", "range"]);
export const MAX_BRICKS = 20_000;
export type Derived = Ohlcv[] & { invalid?: string };
const ok = (b: Ohlcv) => [b.open, b.high, b.low, b.close].every((x) => Number.isFinite(x) && x > 0) && b.high >= b.low;
/** Box per bar = mean true range over the last 14 bars up to and including it (fewer while warming up), so a brick never uses later data. */
export function causalBox(src: Ohlcv[], n = 14): number[] {
  const tr = src.map((b, i) => (i ? Math.max(b.high - b.low, Math.abs(b.high - src[i - 1]!.close), Math.abs(b.low - src[i - 1]!.close)) : b.high - b.low));
  let sum = 0;
  return tr.map((t, i) => { sum += t - (i >= n ? tr[i - n]! : 0); return sum / Math.min(i + 1, n) || src[i]!.close * 0.01; });
}
export function transformBars(src: Ohlcv[], style: string): Derived {
  if (!DERIVED.has(style) || src.length < 2) return src;
  const fail = (invalid: string): Derived => Object.assign(src.slice(), { invalid });
  if (!src.every(ok)) return fail("Prices must be positive numbers for this bar type; showing candles");
  const boxes = causalBox(src);
  if (!boxes.every((x) => Number.isFinite(x) && x > 0)) return fail("Box size is invalid; showing candles");
  const out: Ohlcv[] = [];
  const seg = (time: number, a: number, b: number, volume: number): Ohlcv => ({ time: Math.max(time, (out.at(-1)?.time ?? -Infinity) + 1), open: a, high: Math.max(a, b), low: Math.min(a, b), close: b, volume });
  if (style === "range") {
    // A bar closes once its high-low span reaches the box at the bar that completes it.
    let cur: Ohlcv | null = null;
    for (const [i, b] of src.entries()) {
      cur = cur ? { ...cur, high: Math.max(cur.high, b.high), low: Math.min(cur.low, b.low), close: b.close, volume: cur.volume + b.volume } : { ...b };
      if (cur.high - cur.low >= boxes[i]!) { out.push({ ...cur, time: Math.max(b.time, (out.at(-1)?.time ?? -Infinity) + 1) }); cur = null; }
    }
    return out;
  }
  if (style === "kagi" || style === "pnf") {
    // Kagi: one segment per swing, reversing after a one-box move against the extreme. Point and figure: columns in whole boxes, reversing after three.
    const snap = (x: number, box: number) => (style === "pnf" ? Math.floor(x / box) * box : x);
    let start = snap(src[0]!.close, boxes[0]!), end = start, up = src[1]!.close >= src[0]!.close, t = src[0]!.time, vol = 0;
    for (let i = 1; i < src.length; i++) {
      const b = src[i]!, box = boxes[i]!, rev = style === "pnf" ? 3 * box : box;
      vol += b.volume;
      const x = snap(b.close, box);
      if (up ? x > end : x < end) end = x;
      else if (up ? end - b.close >= rev : b.close - end >= rev) { out.push(seg(t, start, end, vol)); start = end; end = style === "pnf" ? x + (up ? box : 0) : b.close; up = !up; t = b.time; vol = 0; }
    }
    out.push(seg(t, start, end, vol));
    return out;
  }
  if (style === "renko") {
    let last = src[0]!.close;
    for (const [i, b] of src.entries()) {
      const box = boxes[i]!;
      // One gap can be thousands of boxes; check the cap before generating them.
      if (out.length + Math.abs(b.close - last) / box > MAX_BRICKS) return fail(`More than ${MAX_BRICKS.toLocaleString()} bricks; showing candles`);
      let k = 0;
      while (b.close >= last + box) { out.push({ time: b.time + k++, open: last, high: last + box, low: last, close: last + box, volume: k === 1 ? b.volume : 0 }); last += box; }
      while (b.close <= last - box) { out.push({ time: b.time + k++, open: last, high: last, low: last - box, close: last - box, volume: k === 1 ? b.volume : 0 }); last -= box; }
    }
    return out;
  }
  // Three-line break: a new line only when the close breaks the high or low of the last three lines.
  out.push({ ...src[0]!, open: src[0]!.open, high: Math.max(src[0]!.open, src[0]!.close), low: Math.min(src[0]!.open, src[0]!.close) });
  for (const b of src.slice(1)) {
    const prev = out.slice(-3), top = minMax(prev.map((x) => x.high))[1], bot = minMax(prev.map((x) => x.low))[0], l = out.at(-1)!;
    const up = l.close >= l.open;
    if (b.close > (up ? l.close : top)) out.push({ time: b.time, open: up ? l.close : l.open, high: b.close, low: up ? l.close : l.open, close: b.close, volume: b.volume });
    else if (b.close < (up ? bot : l.close)) out.push({ time: b.time, open: up ? l.open : l.close, high: up ? l.open : l.close, low: b.close, close: b.close, volume: b.volume });
  }
  return out;
}
