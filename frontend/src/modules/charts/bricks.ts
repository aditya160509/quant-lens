import type { Bar } from "@/pine/run";

/** Charts that move with price and not with time: Renko, line break, Kagi, point and figure, range bars. Each brick is a bar that opens when its first price came. */

export const KINDS = ["renko", "linebreak", "kagi", "pnf", "range"] as const; export type Kind = (typeof KINDS)[number];
export type How = { kind: Kind; by: "atr" | "price" | "percent"; size: number; back: number };
const SAID: Record<Kind, string> = { renko: "Renko", linebreak: "Line break", kagi: "Kagi", pnf: "Point and figure", range: "Range" };
/** What the symbol is called when its bars are built from price: "AAPL Renko ATR 14". */
export const spell = (h: How) => `${SAID[h.kind]}${h.kind === "linebreak" ? ` ${h.back}` : ` ${h.by === "atr" ? `ATR ${h.size}` : h.by === "percent" ? `${h.size}%` : h.size}${h.kind === "pnf" ? ` by ${h.back}` : ""}`}`;
const RAW = " without dividends";
/** "AAPL without dividends" is Apple with its prices adjusted for splits alone. */
export const compose = (name: string, raw: boolean, how: How | null) => `${name}${raw ? RAW : ""}${how ? ` ${spell(how)}` : ""}`;
export function parse(symbol: string): { name: string; how: How | null; raw: boolean } {
  symbol = symbol.replace(/^atlas:/, ""); const whole = (n: string) => ({ name: n.endsWith(RAW) ? n.slice(0, -RAW.length) : n, raw: n.endsWith(RAW) });
  const m = /^(.*?) (renko|line break|kagi|point and figure|range)(?: (atr) (\d+)| ([\d.]+)(%?))?(?: by (\d+))?$/i.exec(symbol); if (!m) return { ...whole(symbol), how: null };
  const kind = KINDS.find((k) => SAID[k].toLowerCase() === m[2]!.toLowerCase())!, n = Number(m[4] ?? m[5] ?? 14); return { ...whole(m[1]!), how: { kind, by: m[3] || kind === "linebreak" ? "atr" : m[6] ? "percent" : "price", size: n, back: Number(m[7] ?? (kind === "linebreak" ? n : 3)) } };
}
export function boxOf(bars: readonly Bar[], h: How, tick = 0.01): number {
  const last = bars.at(-1)?.close ?? 1; if (h.by === "price") return Math.max(tick, h.size); if (h.by === "percent") return Math.max(tick, (last * h.size) / 100);
  let a = NaN; const n = h.size; bars.forEach((b, i) => { const w = i ? bars[i - 1]!.close : b.open, t = Math.max(b.high - b.low, Math.abs(b.high - w), Math.abs(b.low - w)); a = Number.isNaN(a) ? t : a + (t - a) / Math.min(n, i + 1); }); return Math.max(tick, Math.round(a / tick) * tick);
}
/** Bars from one time get times a millisecond apart, so each keeps a place of its own. */
const times = () => { let last = -Infinity; return (t: number) => (last = Math.max(last + 1, t)); };
export function make(bars: readonly Bar[], h: How, tick = 0.01): Bar[] {
  if (!bars.length) return []; const box = boxOf(bars, h, tick), at = times(), out: Bar[] = []; let vol = 0; const put = (time: number, open: number, close: number, high = Math.max(open, close), low = Math.min(open, close)) => { out.push({ time: at(time), open, close, high, low, volume: vol }); vol = 0; };
  if (h.kind === "renko") { let base = Math.floor(bars[0]!.close / box) * box, way = 0; for (const b of bars) { vol += b.volume ?? 0; for (let g = 0; g < 2000; g++) { const up = base + box * (way < 0 ? 2 : 1), down = base - box * (way > 0 ? 2 : 1); if (b.close >= up - 1e-9) { put(b.time, up - box, up); base = up; way = 1; } else if (b.close <= down + 1e-9) { put(b.time, down + box, down); base = down; way = -1; } else break; } } return out; }
  if (h.kind === "linebreak") { let first = bars[0]!.close; for (const b of bars) { vol += b.volume ?? 0; const last = out.slice(-h.back), hi = Math.max(...last.map((x) => x.high)), lo = Math.min(...last.map((x) => x.low)), end = out.at(-1); if (!end) { if (b.close !== first) { put(b.time, first, b.close); first = b.close; } continue; } const up = end.close > end.open; if (up ? b.close > end.close : b.close > hi) put(b.time, up ? end.close : end.open, b.close); else if (up ? b.close < lo : b.close < end.close) put(b.time, up ? end.open : end.close, b.close); } return out; }
  if (h.kind === "range") { let o = bars[0]!.open, hi = o, lo = o, t = bars[0]!.time; for (const b of bars) { vol += b.volume ?? 0; for (const p of b.close >= b.open ? [b.open, b.low, b.high, b.close] : [b.open, b.high, b.low, b.close]) for (let g = 0; g < 2000; g++) { if (p > lo + box) { hi = lo + box; put(t, o, hi, hi, lo); o = lo = hi; t = b.time; } else if (p < hi - box) { lo = hi - box; put(t, o, lo, hi, lo); o = hi = lo; t = b.time; } else { hi = Math.max(hi, p); lo = Math.min(lo, p); break; } } } put(t, o, bars.at(-1)!.close, hi, lo); return out; }
  if (h.kind === "kagi") { let from = bars[0]!.close, to = from, way = 0, t = bars[0]!.time; for (const b of bars) { vol += b.volume ?? 0; const c = b.close; if (!way) { if (Math.abs(c - from) >= box) { way = Math.sign(c - from); to = c; } continue; } if (way * (c - to) > 0) to = c; else if (way * (to - c) >= box) { put(t, from, to); from = to; to = c; way = -way; t = b.time; } } put(t, from, to); return out; }
  // point and figure: columns of boxes, turned when price comes back by so many boxes
  let way = 0, top = Math.floor(bars[0]!.close / box) * box, bottom = top, t = bars[0]!.time; const down = (x: number) => Math.ceil(x / box - 1e-9) * box, up = (x: number) => Math.floor(x / box + 1e-9) * box;
  for (const b of bars) { vol += b.volume ?? 0; if (way >= 0 && up(b.high) > top) { top = up(b.high); way = 1; } else if (way <= 0 && down(b.low) < bottom) { bottom = down(b.low); way = -1; } else if (way > 0 && down(b.low) <= top - h.back * box) { put(t, bottom, top); top -= box; bottom = down(b.low); way = -1; t = b.time; } else if (way < 0 && up(b.high) >= bottom + h.back * box) { put(t, top, bottom); bottom += box; top = up(b.high); way = 1; t = b.time; } }
  if (way) put(t, way > 0 ? bottom : top, way > 0 ? top : bottom); return out;
}
