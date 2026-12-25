import type { Bar } from "@/pine/run";

/** Volume by price inside each bar, and time by price over a session. Buying and selling are read from the smaller bars inside: one that closed up was bought, one that closed down was sold, a level one takes the side of the last change. */

export type Column = { row: number; buy: Float64Array; sell: Float64Array; poc: number; top: number; bottom: number; bought: number; sold: number; high: number; low: number };
/** The part of volume the value area holds, grown from the busiest row towards the busier neighbour. */
export function area(total: ArrayLike<number>, share = 0.7): { poc: number; top: number; bottom: number } {
  let poc = 0, all = 0; for (let i = 0; i < total.length; i++) { all += total[i]!; if (total[i]! > total[poc]!) poc = i; } let lo = poc, hi = poc, sum = total[poc] ?? 0;
  while (sum < all * share && (lo > 0 || hi < total.length - 1)) { const down = lo > 0 ? total[lo - 1]! : -1, up = hi < total.length - 1 ? total[hi + 1]! : -1; if (up >= down) { hi++; sum += up; } else { lo--; sum += down; } } return { poc, top: hi, bottom: lo };
}
/** Which side each small bar was on. */
export function sides(bars: readonly Bar[]): Int8Array { const out = new Int8Array(bars.length); let was = 1, last = NaN; bars.forEach((b, i) => { const s = b.close > b.open ? 1 : b.close < b.open ? -1 : b.close > last ? 1 : b.close < last ? -1 : was; out[i] = was = s; last = b.close; }); return out; }
/** The volume of some small bars in rows of one height, each bar's volume shared out over the rows it touched. */
export function column(bars: readonly Bar[], side: Int8Array, from: number, to: number, step: number, share = 0.7): Column | null {
  let high = -Infinity, low = Infinity; for (let i = from; i < to; i++) { high = Math.max(high, bars[i]!.high); low = Math.min(low, bars[i]!.low); } if (!(high >= low)) return null;
  const row = Math.floor(low / step + 1e-9), n = Math.min(4000, Math.floor(high / step + 1e-9) - row + 1), buy = new Float64Array(n), sell = new Float64Array(n); let bought = 0, sold = 0, run = 0, top = 0, bottom = 0;
  for (let i = from; i < to; i++) { const b = bars[i]!, v = b.volume ?? 0; if (!(v > 0)) continue; const a = Math.max(0, Math.floor(b.low / step + 1e-9) - row), z = Math.min(n - 1, Math.floor(b.high / step + 1e-9) - row), each = v / (z - a + 1), into = side[i]! > 0 ? buy : sell; for (let k = a; k <= z; k++) into[k]! += each; if (side[i]! > 0) bought += v; else sold += v; run += side[i]! * v; top = Math.max(top, run); bottom = Math.min(bottom, run); }
  const total = buy.map((x, k) => x + sell[k]!), va = area(total, share); return { row, buy, sell, poc: va.poc, top: va.top, bottom: va.bottom, bought, sold, high: top, low: bottom };
}
/** Rows where one side beat the other across the diagonal: buyers at a price against sellers one row below it. */
export function lopsided(c: Column, times = 3, least = 0): { buy: boolean[]; sell: boolean[] } {
  const n = c.buy.length; return { buy: Array.from({ length: n }, (_, k) => k > 0 && c.buy[k]! > least && c.buy[k]! >= times * c.sell[k - 1]!), sell: Array.from({ length: n }, (_, k) => k < n - 1 && c.sell[k]! > least && c.sell[k]! >= times * c.buy[k + 1]!) };
}
/** A round step of price: 1, 2, 2.5 or 5 times a power of ten, never under the tick. */
export function round(x: number, tick = 0.01) { if (!(x > 0)) return tick; const p = 10 ** Math.floor(Math.log10(x)), s = [1, 2, 2.5, 5, 10].find((k) => k * p >= x * 0.999)! * p; return Math.max(tick, Math.round(s / tick) * tick || tick); }
/** The usual height of a bar. */
export const usual = (bars: readonly Bar[]) => { const r = bars.slice(-300).map((b) => b.high - b.low).filter((x) => x > 0).sort((a, b) => a - b); return r[Math.floor(r.length / 2)] ?? 1; };

export type Tpo = { from: number; to: number; row: number; /** For each row the letters that traded there, by number. */ rows: number[][]; poc: number; top: number; bottom: number; open: number; close: number; first: [number, number]; count: number };
/** Time by price: every block of time leaves its letter on each row it touched. */
export function letters(bars: readonly Bar[], from: number, to: number, block: (b: Bar, i: number) => number, step: number, share = 0.7, opening = 2): Tpo | null {
  let high = -Infinity, low = Infinity; for (let i = from; i < to; i++) { high = Math.max(high, bars[i]!.high); low = Math.min(low, bars[i]!.low); } if (!(high >= low)) return null; const row = Math.floor(low / step + 1e-9), n = Math.min(2000, Math.floor(high / step + 1e-9) - row + 1), rows: number[][] = Array.from({ length: n }, () => []); let ih = -Infinity, il = Infinity, last = -1, count = 0;
  for (let i = from; i < to; i++) { const b = bars[i]!, k = block(b, i); if (k !== last) { count++; last = k; } if (count <= opening) { ih = Math.max(ih, b.high); il = Math.min(il, b.low); } for (let r = Math.max(0, Math.floor(b.low / step + 1e-9) - row); r <= Math.min(n - 1, Math.floor(b.high / step + 1e-9) - row); r++) if (rows[r]!.at(-1) !== count - 1) rows[r]!.push(count - 1); }
  const size = rows.map((r) => r.length), most = Math.max(...size), mid = (n - 1) / 2, va = area(size, share); va.poc = size.reduce((p, s, k) => (s === most && (size[p] !== most || Math.abs(k - mid) < Math.abs(p - mid)) ? k : p), 0); // of equal rows the one nearest the middle
  return { from, to, row, rows, ...va, open: bars[from]!.open, close: bars[to - 1]!.close, first: [il, ih], count };
}
export const letter = (k: number) => String.fromCharCode(k % 52 < 26 ? 65 + (k % 52) : 97 + (k % 52) - 26);
