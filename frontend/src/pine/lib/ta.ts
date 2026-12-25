import { def, nan, sub } from "./kit.ts";

/** Averages, oscillators and everything else in `ta`. Each remembers what it needs, so a bar costs the same however long the past is. */

type St = Record<string, unknown>;
/** The run as these functions see it. */
export type Bars = { i: number; open: number; high: number; low: number; close: number; volume: number; time: number; O: ArrayLike<number>; H: ArrayLike<number>; L: ArrayLike<number>; C: ArrayLike<number>; V: ArrayLike<number>; newDay: (n: number) => boolean; tick: number };
const past = (st: St, k = "a") => (st[k] ??= []) as number[];
const whole = (n: number) => { const x = Math.trunc(n); if (!(x > 0)) throw new RangeError(`A length must be above 0, not ${n}`); return x; };
/** Keeps the values that are there and returns them; na is passed over. */
const seen = (st: St, x: number) => { const a = past(st); if (!nan(x)) a.push(x); return a; };
const back = (a: number[], n: number) => { const v = a[a.length - 1 - n]; return v === undefined ? NaN : v; };

export function sma(st: St, x: number, len: number): number {
  const n = whole(len), a = seen(st, x); if (nan(x)) return st.last as number ?? NaN;
  if (st.n !== n) { st.n = n; st.sum = 0; st.c = 0; for (let i = Math.max(0, a.length - n); i < a.length; i++) plus(st, a[i]!); }
  else { plus(st, x); if (a.length > n) plus(st, -a[a.length - 1 - n]!); }
  return (st.last = a.length < n ? NaN : (st.sum as number) / n) as number;
}
/** Adds without losing the small end of the number (Neumaier). */
function plus(st: St, x: number) { const s = st.sum as number, y = x - (st.c as number), t = s + y; st.c = t - s - y; st.sum = t; }
/** An average in which each bar weighs `k`, begun with the plain average of the first `n`. */
function fading(st: St, x: number, n: number, k: number): number {
  if (nan(x)) return (st.last as number) ?? NaN;
  if (st.on) return (st.last = k * x + (1 - k) * (st.last as number)) as number;
  const s = sma(sub(st, "s"), x, n); if (!nan(s)) st.on = true; return (st.last = s) as number;
}
export const ema = (st: St, x: number, len: number) => { const n = whole(len); return fading(st, x, n, 2 / (n + 1)); };
export const rma = (st: St, x: number, len: number) => { const n = whole(len); return fading(st, x, n, 1 / n); };
export function wma(st: St, x: number, len: number): number { const n = whole(len), a = seen(st, x); if (a.length < n || nan(x)) return NaN; let s = 0; for (let i = 0; i < n; i++) s += a[a.length - 1 - i]! * (n - i); return s / ((n * (n + 1)) / 2); }
const hma = (st: St, x: number, len: number) => wma(sub(st, "c"), 2 * wma(sub(st, "a_"), x, Math.max(1, Math.floor(len / 2))) - wma(sub(st, "b"), x, len), Math.max(1, Math.floor(Math.sqrt(len))));
const vwma = (st: St, $: Bars, x: number, len: number) => sma(sub(st, "p"), x * $.volume, len) / sma(sub(st, "v"), nan(x) ? NaN : $.volume, len);
export function highest(st: St, x: number, len: number, sign = 1): number { const n = whole(len), a = past(st); a.push(nan(x) ? NaN : x); return a.length < n ? NaN : a[best(st, a, n, sign)] ?? NaN; }
/** Where the largest of the last n stands. It is looked for again only when it leaves the window. */
function best(st: St, a: number[], n: number, sign: number): number {
  const i = a.length - 1, from = i - n + 1; let at = st.at as number | undefined;
  if (at === undefined || at < from || st.n !== n) { at = -1; for (let k = Math.max(0, from); k <= i; k++) if (!nan(a[k]) && (at < 0 || sign * a[k]! >= sign * a[at]!)) at = k; } else if (!nan(a[i]) && sign * a[i]! >= sign * a[at]!) at = i;
  st.at = at < 0 ? undefined : at; st.n = n; return at;
}
const barsTo = (st: St, x: number, len: number, sign: number) => { const n = whole(len), a = past(st); a.push(nan(x) ? NaN : x); if (a.length < n) return NaN; const at = best(st, a, n, sign); return at < 0 ? NaN : at - (a.length - 1); };
export const change = (st: St, x: number | boolean, n = 1): number | boolean => { const a = past(st); if (typeof x === "boolean") { const w = back(a, n - 1) as unknown; a.push(x as unknown as number); return typeof w === "boolean" && w !== x; } const w = back(a, n - 1); a.push(x); return x - w; };
/** The spread around the average of the last n, squared. */
export function variance(st: St, x: number, len: number, biased = true): number {
  const n = whole(len), a = seen(st, x); if (a.length < n || nan(x)) return NaN;
  let m = 0; for (let i = a.length - n; i < a.length; i++) m += a[i]!; m /= n;
  let s = 0; for (let i = a.length - n; i < a.length; i++) s += (a[i]! - m) ** 2;
  return biased ? s / n : n > 1 ? s / (n - 1) : NaN;
}
export const stdev = (st: St, x: number, len: number, biased = true) => Math.sqrt(variance(st, x, len, biased));
const dev = (st: St, x: number, len: number) => { const n = whole(len), a = seen(st, x); if (a.length < n || nan(x)) return NaN; let m = 0; for (let i = a.length - n; i < a.length; i++) m += a[i]!; m /= n; let s = 0; for (let i = a.length - n; i < a.length; i++) s += Math.abs(a[i]! - m); return s / n; };
export function tr($: Bars, na = false): number { const c = $.i ? $.C[$.i - 1]! : NaN; return nan(c) ? (na ? $.high - $.low : NaN) : Math.max($.high - $.low, Math.abs($.high - c), Math.abs($.low - c)); }
export const atr = (st: St, $: Bars, len: number) => rma(st, tr($, true), len);
function rsi(st: St, x: number, len: number): number { const d = change(sub(st, "d"), x) as number, u = rma(sub(st, "u"), Math.max(d, 0), len), w = rma(sub(st, "w"), -Math.min(d, 0), len); return w === 0 ? 100 : u === 0 ? 0 : 100 - 100 / (1 + u / w); }
const both = (st: St, a: number, b: number) => { const pa = st.a as number | undefined, pb = st.b as number | undefined; if (!nan(a) && !nan(b)) { st.a = a; st.b = b; } return [pa, pb] as const; };
export const crossover = (st: St, a: number, b: number) => { const [x, y] = both(st, a, b); return x !== undefined && y !== undefined && a > b && x <= y; };
export const crossunder = (st: St, a: number, b: number) => { const [x, y] = both(st, a, b); return x !== undefined && y !== undefined && a < b && x >= y; };
const linreg = (st: St, x: number, len: number, off = 0) => { const n = whole(len), a = seen(st, x); if (a.length < n || nan(x)) return NaN; let sx = 0, sy = 0, sxx = 0, sxy = 0; for (let i = 0; i < n; i++) { const y = a[a.length - n + i]!; sx += i; sy += y; sxx += i * i; sxy += i * y; } const k = n > 1 ? (n * sxy - sx * sy) / (n * sxx - sx * sx) : 0; return sy / n - (k * sx) / n + k * (n - 1 - off); };
const window = (st: St, x: number, len: number) => { const n = whole(len), a = seen(st, x); return a.length < n || nan(x) ? null : a.slice(a.length - n); };
function pivot(st: St, x: number, left: number, right: number, sign: number): number {
  const a = past(st), l = Math.trunc(left), r = Math.trunc(right); a.push(x); const at = a.length - 1 - r; if (at - l < 0) return NaN;
  const v = a[at]!; if (nan(v)) return NaN;
  for (let i = at - l; i <= at + r; i++) if (i !== at && (nan(a[i]) || (i < at ? sign * a[i]! > sign * v : sign * a[i]! >= sign * v))) return NaN;
  return v;
}

def("ta.sma(source, length) series float", "The plain average of the last `length` values.", sma as never, { state: true });
def("ta.ema(source, length) series float", "An average in which newer values count more, by 2 / (length + 1).", ema as never, { state: true });
def("ta.rma(source, length) series float", "The average RSI and ATR use: each new value counts 1 / length.", rma as never, { state: true });
def("ta.wma(source, length) series float", "An average with weights that fall in a straight line.", wma as never, { state: true });
def("ta.hma(source, length) series float", "Hull's average: smooth, with little delay.", hma as never, { state: true });
def("ta.vwma(source, length) series float", "An average weighted by volume.", vwma as never, { state: true, rt: true });
def("ta.swma(source) series float", "The average of four values with weights 1, 2, 2 and 1.", ((st: St, x: number) => { const a = past(st); a.push(x); return a.length < 4 ? NaN : back(a, 3) / 6 + back(a, 2) / 3 + back(a, 1) / 3 + x / 6; }) as never, { state: true });
def("ta.alma(series, length, offset, sigma, [floor]) series float", "Arnaud Legoux's average: weights shaped like a bell, placed by `offset`.", ((st: St, x: number, len: number, off: number, sigma: number, fl = false) => { const w = window(st, x, len); if (!w) return NaN; const m = fl ? Math.floor(off * (len - 1)) : off * (len - 1), s = len / sigma; let n = 0, t = 0; w.forEach((y, i) => { const k = Math.exp(-((i - m) ** 2) / (2 * s * s)); n += k; t += y * k; }); return t / n; }) as never, { state: true });
def("ta.linreg(source, length, offset) series float", "Where a straight line through the last `length` values stands now, or `offset` bars ago.", linreg as never, { state: true });
def("ta.rsi(source, length) series float", "Relative strength index, 0 to 100.", rsi as never, { state: true });
def("ta.macd(source, fastlen, slowlen, siglen) [macd, signal, histogram]", "The gap between a fast and a slow average, its own average, and the difference of the two.", ((st: St, x: number, f: number, s: number, g: number) => { const m = ema(sub(st, "f"), x, f) - ema(sub(st, "s"), x, s), q = ema(sub(st, "g"), m, g); return [m, q, m - q]; }) as never, { state: true });
def("ta.stoch(source, high, low, length) series float", "Where the source stands between the lowest low and the highest high, 0 to 100.", ((st: St, x: number, h: number, l: number, n: number) => { const a = highest(sub(st, "h"), h, n), b = highest(sub(st, "l"), l, n, -1); return (100 * (x - b)) / (a - b); }) as never, { state: true });
def("ta.cci(source, length) series float", "Commodity channel index: distance from the average in units of its usual distance.", ((st: St, x: number, n: number) => (x - sma(sub(st, "m"), x, n)) / (0.015 * dev(sub(st, "d"), x, n))) as never, { state: true });
def("ta.cmo(series, length) series float", "Chande's momentum: rises less falls over their sum, -100 to 100.", ((st: St, x: number, n: number) => { const d = change(sub(st, "d"), x) as number, u = sma(sub(st, "u"), Math.max(d, 0), n), w = sma(sub(st, "w"), Math.max(-d, 0), n); return (100 * (u - w)) / (u + w); }) as never, { state: true });
def("ta.mfi(series, length) series float", "Money flow index: RSI weighted by volume.", ((st: St, $: Bars, x: number, n: number) => { const d = change(sub(st, "d"), x) as number, u = sma(sub(st, "u"), d <= 0 ? 0 : $.volume * x, n), w = sma(sub(st, "w"), d >= 0 ? 0 : $.volume * x, n); return 100 - 100 / (1 + u / w); }) as never, { state: true, rt: true });
def("ta.mom(source, length) series float", "The value less the one `length` bars ago.", ((st: St, x: number, n: number) => change(st, x, n)) as never, { state: true });
def("ta.roc(source, length) series float", "The change over `length` bars in percent.", ((st: St, x: number, n: number) => { const d = change(st, x, n) as number; return (100 * d) / (x - d); }) as never, { state: true });
def("ta.wpr(length) series float", "Williams' %R, -100 to 0.", ((st: St, $: Bars, n: number) => { const h = highest(sub(st, "h"), $.high, n), l = highest(sub(st, "l"), $.low, n, -1); return (100 * ($.close - h)) / (h - l); }) as never, { state: true, rt: true });
def("ta.tsi(source, short_length, long_length) series float", "True strength index, -1 to 1.", ((st: St, x: number, s: number, l: number) => { const d = change(sub(st, "d"), x) as number; return ema(sub(st, "b"), ema(sub(st, "a_"), d, l), s) / ema(sub(st, "e"), ema(sub(st, "c"), Math.abs(d), l), s); }) as never, { state: true });
def("ta.tr(handle_na) series float", "The true range: the bar with the gap before it.", (($: Bars, na: boolean) => tr($, na)) as never, { rt: true });
def("ta.atr(length) series float", "The average true range.", atr as never, { state: true, rt: true });
def("ta.bb(series, length, mult) [middle, upper, lower]", "Bollinger bands: the average and `mult` deviations each way.", ((st: St, x: number, n: number, k: number) => { const m = sma(sub(st, "m"), x, n), d = k * stdev(sub(st, "d"), x, n); return [m, m + d, m - d]; }) as never, { state: true });
def("ta.bbw(series, length, mult) series float", "The width of Bollinger bands as a percentage of their middle.", ((st: St, x: number, n: number, k: number) => { const m = sma(sub(st, "m"), x, n), d = k * stdev(sub(st, "d"), x, n); return (200 * d) / m; }) as never, { state: true });
const keltner = (st: St, $: Bars, x: number, n: number, k: number, real = true) => { const m = ema(sub(st, "m"), x, n), r = k * ema(sub(st, "r"), real ? tr($) : $.high - $.low, n); return [m, m + r, m - r]; };
def("ta.kc(series, length, mult, [useTrueRange]) [middle, upper, lower]", "Keltner channels: an average and `mult` ranges each way.", keltner as never, { state: true, rt: true });
def("ta.kcw(series, length, mult, [useTrueRange]) series float", "The width of Keltner channels over their middle.", ((st: St, $: Bars, x: number, n: number, k: number, real = true) => { const [m, u, l] = keltner(st, $, x, n, k, real); return (u! - l!) / m!; }) as never, { state: true, rt: true });
def("ta.dmi(diLength, adxSmoothing) [plus, minus, adx]", "Wilder's directional movement: up, down and the strength of the trend.", ((st: St, $: Bars, n: number, m: number) => { const u = change(sub(st, "u"), $.high) as number, d = -(change(sub(st, "d"), $.low) as number), r = rma(sub(st, "r"), tr($), n); const fix = (k: string, v: number) => { if (nan(v)) return (st[k] as number) ?? NaN; st[k] = v; return v; }; const p = fix("fp", (100 * rma(sub(st, "p"), nan(u) ? NaN : u > d && u > 0 ? u : 0, n)) / r), q = fix("fq", (100 * rma(sub(st, "q"), nan(d) ? NaN : d > u && d > 0 ? d : 0, n)) / r), s = p + q; return [p, q, 100 * rma(sub(st, "x"), Math.abs(p - q) / (s === 0 ? 1 : s), m)]; }) as never, { state: true, rt: true });
def("ta.supertrend(factor, atrPeriod) [line, direction]", "A stop that trails price by a multiple of the range. The direction is -1 while price is above it.", ((st: St, $: Bars, k: number, n: number) => {
  const r = atr(sub(st, "r"), $, n), m = ($.high + $.low) / 2, c = $.i ? $.C[$.i - 1]! : NaN, pu = (st.u as number) ?? NaN, pl = (st.l as number) ?? NaN; let u = m + k * r, l = m - k * r;
  l = l > (nan(pl) ? 0 : pl) || c < (nan(pl) ? 0 : pl) ? l : pl; u = u < (nan(pu) ? 0 : pu) || c > (nan(pu) ? 0 : pu) ? u : pu;
  const was = st.line as number | undefined, before = st.r0 as number | undefined; let d: number; if (nan(before)) d = 1; else if (was === (nan(pu) ? 0 : pu)) d = $.close > u ? -1 : 1; else d = $.close < l ? 1 : -1;
  st.r0 = r; st.u = u; st.l = l; const line = d === -1 ? l : u; st.line = nan(line) ? 0 : line; return [line, d]; }) as never, { state: true, rt: true });
def("ta.sar(start, inc, max) series float", "Wilder's parabolic stop.", ((st: St, $: Bars, start: number, inc: number, max: number) => {
  if ($.i < 1) return NaN; const h1 = $.H[$.i - 1]!, l1 = $.L[$.i - 1]!; let first = false;
  if (st.v === undefined) { const up = $.close > $.C[$.i - 1]!; st.up = up; st.ep = up ? $.high : $.low; st.v = up ? l1 : h1; st.af = start; first = true; }
  let v = (st.v as number) + (st.af as number) * ((st.ep as number) - (st.v as number)), up = st.up as boolean;
  if (up ? v > $.low : v < $.high) { first = true; v = up ? Math.max($.high, st.ep as number) : Math.min($.low, st.ep as number); up = !up; st.ep = up ? $.high : $.low; st.af = start; }
  if (!first && (up ? $.high > (st.ep as number) : $.low < (st.ep as number))) { st.ep = up ? $.high : $.low; st.af = Math.min((st.af as number) + inc, max); }
  if (up) { v = Math.min(v, l1); if ($.i > 1) v = Math.min(v, $.L[$.i - 2]!); } else { v = Math.max(v, h1); if ($.i > 1) v = Math.max(v, $.H[$.i - 2]!); }
  st.v = v; st.up = up; return v; }) as never, { state: true, rt: true });
const one = (sign: number) => (st: St, $: Bars, x: number | undefined, n: number) => highest(st, x === undefined ? (sign > 0 ? $.high : $.low) : x, n, sign);
def("ta.highest(source, length) series float", "The highest of the last `length` values; of the highs when no source is given.", one(1) as never, { state: true, rt: true, also: [["length"]] });
def("ta.lowest(source, length) series float", "The lowest of the last `length` values; of the lows when no source is given.", one(-1) as never, { state: true, rt: true, also: [["length"]] });
def("ta.highestbars(source, length) series int", "How many bars back the highest value is, as 0 or a negative number.", ((st: St, $: Bars, x: number | undefined, n: number) => barsTo(st, x ?? $.high, n, 1)) as never, { state: true, rt: true, also: [["length"]] });
def("ta.lowestbars(source, length) series int", "How many bars back the lowest value is, as 0 or a negative number.", ((st: St, $: Bars, x: number | undefined, n: number) => barsTo(st, x ?? $.low, n, -1)) as never, { state: true, rt: true, also: [["length"]] });
def("ta.change(source, [length]) series float", "The value less the one `length` bars ago. For true or false: whether it changed.", change as never, { state: true });
def("ta.crossover(source1, source2) series bool", "The first went above the second on this bar.", crossover as never, { state: true });
def("ta.crossunder(source1, source2) series bool", "The first went below the second on this bar.", crossunder as never, { state: true });
def("ta.cross(source1, source2) series bool", "The two crossed on this bar, either way.", ((st: St, a: number, b: number) => { const x = crossover(sub(st, "o"), a, b), y = crossunder(sub(st, "u"), a, b); return x || y; }) as never, { state: true });
const run = (sign: number) => (st: St, x: number, n: number) => { const a = past(st); a.push(x); for (let i = 0; i < n; i++) if (!(sign * back(a, i) > sign * back(a, i + 1))) return false; return true; };
def("ta.rising(source, length) series bool", "The value has risen on each of the last `length` bars.", run(1) as never, { state: true });
def("ta.falling(source, length) series bool", "The value has fallen on each of the last `length` bars.", run(-1) as never, { state: true });
def("ta.barssince(condition) series int", "How many bars ago the condition was last true.", ((st: St, $: Bars, c: boolean) => { if (c) st.at = $.i; return st.at === undefined ? NaN : $.i - (st.at as number); }) as never, { state: true, rt: true });
def("ta.valuewhen(condition, source, occurrence) series", "The source on the bar where the condition was true, `occurrence` times back.", ((st: St, c: boolean, x: number, n: number) => { const a = past(st); if (c) a.push(x); return back(a, Math.trunc(n)); }) as never, { state: true });
def("ta.cum(source) series float", "The sum of all values so far.", ((st: St, x: number) => { st.sum ??= 0; st.c ??= 0; if (!nan(x)) plus(st, x); return st.sum; }) as never, { state: true });
def("ta.max(source) series float", "The highest value since the first bar.", ((st: St, x: number) => (st.v = nan(st.v) ? x : nan(x) ? st.v : Math.max(st.v as number, x))) as never, { state: true });
def("ta.min(source) series float", "The lowest value since the first bar.", ((st: St, x: number) => (st.v = nan(st.v) ? x : nan(x) ? st.v : Math.min(st.v as number, x))) as never, { state: true });
def("ta.stdev(source, length, [biased]) series float", "The standard deviation of the last `length` values.", stdev as never, { state: true });
def("ta.variance(source, length, [biased]) series float", "The variance of the last `length` values.", variance as never, { state: true });
def("ta.dev(source, length) series float", "The average distance from the average.", dev as never, { state: true });
def("ta.range(source, length) series float", "The highest less the lowest of the last `length` values.", ((st: St, x: number, n: number) => highest(sub(st, "h"), x, n) - highest(sub(st, "l"), x, n, -1)) as never, { state: true });
def("ta.median(source, length) series float", "The middle one of the last `length` values.", ((st: St, x: number, n: number) => { const w = window(st, x, n); if (!w) return NaN; w.sort((a, b) => a - b); const m = w.length >> 1; return w.length % 2 ? w[m]! : (w[m - 1]! + w[m]!) / 2; }) as never, { state: true });
def("ta.mode(source, length) series float", "The most frequent of the last `length` values, the smallest when several are.", ((st: St, x: number, n: number) => { const w = window(st, x, n); if (!w) return NaN; const m = new Map<number, number>(); w.forEach((v) => m.set(v, (m.get(v) ?? 0) + 1)); return [...m].sort((a, b) => b[1] - a[1] || a[0] - b[0])[0]![0]; }) as never, { state: true });
def("ta.percentile_linear_interpolation(source, length, percentage) series float", "The value below which a share of the last `length` ones lies, between two when it falls there.", ((st: St, x: number, n: number, p: number) => { const w = window(st, x, n); if (!w) return NaN; w.sort((a, b) => a - b); const k = (p / 100) * w.length - 0.5, i = Math.floor(k); return k <= 0 ? w[0] : i >= w.length - 1 ? w.at(-1) : w[i]! + (k - i) * (w[i + 1]! - w[i]!); }) as never, { state: true });
def("ta.percentile_nearest_rank(source, length, percentage) series float", "The value below which a share of the last `length` ones lies, always one of them.", ((st: St, x: number, n: number, p: number) => { const w = window(st, x, n); if (!w) return NaN; w.sort((a, b) => a - b); return w[Math.max(0, Math.ceil((p / 100) * w.length) - 1)]; }) as never, { state: true });
def("ta.percentrank(source, length) series float", "The share of the `length` values before that were not above this one, in percent.", ((st: St, x: number, n: number) => { const a = past(st); a.push(x); if (a.length <= n) return NaN; let k = 0; for (let i = 1; i <= n; i++) if (back(a, i) <= x) k++; return (100 * k) / n; }) as never, { state: true });
def("ta.correlation(source1, source2, length) series float", "How closely two sources move together, -1 to 1.", ((st: St, x: number, y: number, n: number) => { const a = past(st, "x"), b = past(st, "y"); if (!nan(x) && !nan(y)) { a.push(x); b.push(y); } if (a.length < n || nan(x) || nan(y)) return NaN; let ma = 0, mb = 0; for (let i = 0; i < n; i++) { ma += back(a, i); mb += back(b, i); } ma /= n; mb /= n; let c = 0, u = 0, v = 0; for (let i = 0; i < n; i++) { const p = back(a, i) - ma, q = back(b, i) - mb; c += p * q; u += p * p; v += q * q; } return c / Math.sqrt(u * v); }) as never, { state: true });
def("ta.cog(source, length) series float", "Ehlers' centre of gravity.", ((st: St, x: number, n: number) => { const w = window(st, x, n); if (!w) return NaN; let s = 0, t = 0; for (let i = 0; i < w.length; i++) { const v = w[w.length - 1 - i]!; s += v; t += v * (i + 1); } return -t / s; }) as never, { state: true });
def("ta.rci(source, length) series float", "Rank correlation of the last `length` values with time, -100 to 100.", ((st: St, x: number, n: number) => { const w = window(st, x, n); if (!w) return NaN; const r = w.map((v) => { let less = 0, same = 0; for (const u of w) if (u < v) less++; else if (u === v) same++; return less + (same + 1) / 2; }); let d = 0; r.forEach((v, i) => { d += (v - (i + 1)) ** 2; }); return 100 * (1 - (6 * d) / (n * (n * n - 1))); }) as never, { state: true });
const pivotOf = (sign: number) => (st: St, $: Bars, x: number | undefined, l: number, r: number) => pivot(st, x === undefined ? (sign > 0 ? $.high : $.low) : x, l, r, sign);
def("ta.pivothigh(source, leftbars, rightbars) series float", "A high above its neighbours, known `rightbars` later; na on every other bar.", pivotOf(1) as never, { state: true, rt: true, also: [["leftbars", "rightbars"]] });
def("ta.pivotlow(source, leftbars, rightbars) series float", "A low below its neighbours, known `rightbars` later; na on every other bar.", pivotOf(-1) as never, { state: true, rt: true, also: [["leftbars", "rightbars"]] });
def("ta.vwap(source, [anchor], [stdev_mult]) series float", "The average price weighted by volume since the anchor was last true; each day without one. With a multiplier: [vwap, upper, lower].", ((st: St, $: Bars, x: number, anchor: boolean | undefined, k?: number) => { if (anchor === undefined ? $.newDay(0) : anchor || st.v === undefined) { st.v = 0; st.p = 0; st.q = 0; } if (!nan(x)) { st.v = (st.v as number) + $.volume; st.p = (st.p as number) + x * $.volume; st.q = (st.q as number) + x * x * $.volume; } const v = st.v as number, m = (st.p as number) / v; if (k === undefined) return m; const d = k * Math.sqrt(Math.max((st.q as number) / v - m * m, 0)); return [m, m + d, m - d]; }) as never, { state: true, rt: true });
def("ta.pivot_point_levels(type, anchor, [developing]) array<float>", "Pivot levels [P, R1, S1, R2, S2, R3, S3, R4, S4, R5, S5] from the stretch before the anchor: Traditional, Fibonacci, Woodie, Classic, DM or Camarilla.", ((st: St, $: Bars, type: string, anchor: boolean, now = false) => {
  type P = { o: number; h: number; l: number; c: number }; const cur = st.cur as P | undefined;
  if (anchor || !cur) { if (anchor && cur) st.old = cur; st.cur = { o: $.open, h: $.high, l: $.low, c: $.close }; } else { cur.h = Math.max(cur.h, $.high); cur.l = Math.min(cur.l, $.low); cur.c = $.close; }
  const q = (now ? st.cur : st.old) as P | undefined, out = new Array<number>(11).fill(NaN); if (!q) return out;
  const { o, h, l, c } = q, r = h - l, set = (p: number, ...v: number[]) => { out[0] = p; v.forEach((x, i) => { out[i + 1] = x; }); return out; }, p = (h + l + c) / 3;
  if (type === "Fibonacci") return set(p, p + 0.382 * r, p - 0.382 * r, p + 0.618 * r, p - 0.618 * r, p + r, p - r);
  if (type === "Woodie") { const w = (h + l + 2 * $.O[$.i]!) / 4, r3 = h + 2 * (w - l), s3 = l - 2 * (h - w); return set(w, 2 * w - l, 2 * w - h, w + r, w - r, r3, s3, r3 + r, s3 - r); }
  if (type === "Classic") return set(p, 2 * p - l, 2 * p - h, p + r, p - r, p + 2 * r, p - 2 * r, p + 3 * r, p - 3 * r);
  if (type === "DM") { const x = o === c ? h + l + 2 * c : c > o ? 2 * h + l + c : 2 * l + h + c; return set(x / 4, x / 2 - l, x / 2 - h); }
  if (type === "Camarilla") { const r5 = (h / l) * c; return set(p, c + (1.1 * r) / 12, c - (1.1 * r) / 12, c + (1.1 * r) / 6, c - (1.1 * r) / 6, c + (1.1 * r) / 4, c - (1.1 * r) / 4, c + (1.1 * r) / 2, c - (1.1 * r) / 2, r5, 2 * c - r5); }
  return set(p, 2 * p - l, 2 * p - h, p + r, p - r, 2 * p + h - 2 * l, 2 * p - (2 * h - l), 3 * p + h - 3 * l, 3 * p - (3 * h - l), 4 * p + h - 4 * l, 4 * p - (4 * h - l)); }) as never, { state: true, rt: true });
