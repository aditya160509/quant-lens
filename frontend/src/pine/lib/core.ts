import { B, def, kindOf, nan, RunError } from "./kit.ts";

/** Numbers, text, colours and time. */

type St = Record<string, unknown>;
export type Clock = { zone: string; time: number; close: number; tick: number; minutes: number };
const num = (name: string, doc: string, fn: (...a: number[]) => number) => def(name, doc, fn as never);

num("math.abs(number) float", "The number without its sign.", Math.abs); num("math.sign(number) float", "-1, 0 or 1.", (x) => (nan(x) ? NaN : Math.sign(x)));
num("math.sqrt(number) float", "The square root.", Math.sqrt); num("math.pow(base, exponent) float", "A power.", Math.pow); num("math.exp(number) float", "e to that power.", Math.exp);
num("math.log(number) float", "The natural logarithm.", Math.log); num("math.log10(number) float", "The logarithm to base 10.", Math.log10);
num("math.sin(angle) float", "The sine of an angle in radians.", Math.sin); num("math.cos(angle) float", "The cosine.", Math.cos); num("math.tan(angle) float", "The tangent.", Math.tan);
num("math.asin(angle) float", "The arcsine.", Math.asin); num("math.acos(angle) float", "The arccosine.", Math.acos); num("math.atan(angle) float", "The arctangent.", Math.atan); num("math.atan2(y, x) float", "The angle of a point.", Math.atan2);
num("math.floor(number) int", "Down to a whole number.", Math.floor); num("math.ceil(number) int", "Up to a whole number.", Math.ceil);
num("math.todegrees(radians) float", "Radians as degrees.", (x) => (x * 180) / Math.PI); num("math.toradians(degrees) float", "Degrees as radians.", (x) => (x * Math.PI) / 180);
export const round = (x: number, d = 0) => { if (nan(x)) return NaN; const k = 10 ** d, y = Math.abs(x) * k; return (Math.sign(x) * Math.floor(y + 0.5 + 1e-9 * Math.min(1, y))) / k; };
num("math.round(number, [precision]) float", "To the nearest whole number, or to so many decimals; halves away from zero.", round as never);
def("math.round_to_mintick(number) float", "To the smallest step of the symbol's price.", (($: Clock, x: number) => (nan(x) ? NaN : round(round(x / $.tick) * $.tick, 10))) as never, { rt: true });
const many = (f: (...a: number[]) => number) => (...a: number[]) => { const v = a.filter((x) => !nan(x)); return v.length < a.length ? NaN : f(...v); };
def("math.max(number0, number1, ...) float", "The largest.", many(Math.max) as never); def("math.min(number0, number1, ...) float", "The smallest.", many(Math.min) as never);
def("math.avg(number0, number1, ...) float", "The average.", many((...a) => a.reduce((p, v) => p + v, 0) / a.length) as never);
def("math.sum(source, length) series float", "The sum of the last `length` values.", ((st: St, x: number, n: number) => (B["ta.sma"]!.fn as unknown as (s: St, x: number, n: number) => number)(st, x, n) * Math.trunc(n)) as never, { state: true });
def("math.random([min], [max], [seed]) series float", "A number drawn evenly between two bounds; the same row of numbers for the same seed.", ((st: St, lo = 0, hi = 1, seed = 1) => { let t = (st.x = (((st.x as number) ?? Math.trunc(seed) * 2654435761) + 0x6d2b79f5) | 0); t = Math.imul(t ^ (t >>> 15), t | 1); t ^= t + Math.imul(t ^ (t >>> 7), t | 61); return lo + ((((t ^ (t >>> 14)) >>> 0) / 4294967296) * (hi - lo)); }) as never, { state: true });

def("na(x) bool", "Whether a value is missing.", ((x: unknown) => nan(x)) as never);
def("nz(source, [replacement]) series", "The value, or 0 (or the replacement) when it is missing.", ((x: unknown, y: unknown = 0) => (nan(x) ? y : x)) as never);
def("fixnan(source) series", "The value, or the last one that was not missing.", ((st: St, x: unknown) => { if (!nan(x)) st.v = x; return st.v ?? NaN; }) as never, { state: true });
def("int(x) int", "The number without its decimals.", ((x: number) => (nan(x) ? NaN : Math.trunc(x))) as never); def("float(x) float", "The value as a number.", ((x: unknown) => (nan(x) ? NaN : Number(x))) as never);
def("bool(x) bool", "Whether the value is there and not 0.", ((x: unknown) => !nan(x) && !!x) as never); def("string(x) string", "The value as text.", ((x: unknown) => (nan(x) ? null : x)) as never);
for (const k of ["color", "line", "label", "box", "table", "linefill", "polyline"]) def(`${k}(x) ${k}`, `na as a ${k}.`, ((x: unknown) => (nan(x) ? null : x)) as never);

// --- text ---
const plain = (x: number) => { if (nan(x)) return "NaN"; const s = String(round(x, 10)); return s.includes("e") ? x.toLocaleString("en-US", { useGrouping: false, maximumFractionDigits: 10 }) : s; };
export function format(x: number, how: string, tick: number): string {
  if (nan(x)) return "NaN";
  if (how === "mintick") return x.toFixed(Math.max(0, (String(tick).split(".")[1] ?? "").length));
  if (how === "percent") return `${x.toFixed(2)}%`;
  if (how === "volume") { const a = Math.abs(x); return a >= 1e12 ? `${+(x / 1e12).toFixed(3)}T` : a >= 1e9 ? `${+(x / 1e9).toFixed(3)}B` : a >= 1e6 ? `${+(x / 1e6).toFixed(3)}M` : a >= 1e3 ? `${+(x / 1e3).toFixed(3)}K` : String(+x.toFixed(3)); }
  if (how === "inherit" || how === "price") return plain(x);
  const m = /^(.*?)([#0,.]+)(.*)$/.exec(how); if (!m) return plain(x);
  const share = m[3]!.includes("%"), [a = "", b = ""] = m[2]!.split("."), least = (b.match(/0/g) ?? []).length, v = round(share ? x * 100 : x, b.length);
  return m[1]! + v.toLocaleString("en-US", { useGrouping: a.includes(","), minimumFractionDigits: least, maximumFractionDigits: b.length, minimumIntegerDigits: Math.max(1, (a.replace(/,/g, "").match(/0/g) ?? []).length) }) + m[3]!;
}
export function text(x: unknown, how?: string, tick = 0.01): string {
  if (Array.isArray(x)) return `[${x.map((v) => text(v, how, tick)).join(", ")}]`;
  if (typeof x === "number") return how ? format(x, how, tick) : plain(x);
  if (nan(x)) return "NaN"; const k = kindOf(x);
  if (k === "enum") return (x as { title: string }).title;
  if (k === "matrix") return `[${(x as { rows: unknown[][] }).rows.map((r) => text(r, how, tick)).join("\n")}]`;
  return typeof x === "object" ? k : String(x);
}
const str = (sign: string, doc: string, fn: (...a: never[]) => unknown) => def(sign, doc, fn);
def("str.tostring(value, [format]) string", "The value as text. The format is one of the format constants or a pattern such as \"#.##\".", (($: Clock, x: unknown, f?: string) => text(x, f, $.tick)) as never, { rt: true });
str("str.tonumber(string) float", "The number a text holds, or na.", ((s: string) => (nan(s) || !s.trim() || !Number.isFinite(Number(s)) ? NaN : Number(s))) as never);
str("str.length(string) int", "How many characters a text has.", ((s: string) => s?.length ?? 0) as never);
str("str.contains(source, str) bool", "Whether a text holds another.", ((s: string, t: string) => !!s?.includes(t)) as never);
str("str.startswith(source, str) bool", "Whether a text begins with another.", ((s: string, t: string) => !!s?.startsWith(t)) as never); str("str.endswith(source, str) bool", "Whether a text ends with another.", ((s: string, t: string) => !!s?.endsWith(t)) as never);
str("str.pos(source, str) int", "Where a text first holds another, from 0, or na.", ((s: string, t: string) => { const i = s?.indexOf(t) ?? -1; return i < 0 ? NaN : i; }) as never);
str("str.substring(source, begin_pos, [end_pos]) string", "A part of a text.", ((s: string, a: number, b?: number) => s.slice(a, b)) as never);
str("str.replace(source, target, replacement, [occurrence]) string", "One occurrence of a text changed for another.", ((s: string, t: string, r: string, n = 0) => { let i = -1; for (let k = 0; k <= n; k++) { i = s.indexOf(t, i + 1); if (i < 0) return s; } return s.slice(0, i) + r + s.slice(i + t.length); }) as never);
str("str.replace_all(source, target, replacement) string", "Every occurrence of a text changed for another.", ((s: string, t: string, r: string) => s.split(t).join(r)) as never);
str("str.lower(source) string", "In small letters.", ((s: string) => s.toLowerCase()) as never); str("str.upper(source) string", "In capitals.", ((s: string) => s.toUpperCase()) as never); str("str.trim(source) string", "Without spaces at its ends.", ((s: string) => s.trim()) as never);
str("str.repeat(source, repeat, [separator]) string", "The text several times over.", ((s: string, n: number, sep = "") => Array(Math.max(0, n)).fill(s).join(sep)) as never);
str("str.split(string, separator) array<string>", "The parts of a text between separators.", ((s: string, t: string) => s.split(t)) as never);
str("str.match(source, regex) string", "The first part of a text that fits a pattern, or an empty text.", ((s: string, r: string) => { let q = r, f = ""; const m = /^\(\?([ims]+)\)/.exec(r); if (m) { f = m[1]!; q = r.slice(m[0].length); } return new RegExp(q, f).exec(s)?.[0] ?? ""; }) as never);
def("str.format(formatString, arg0, ...) string", "A text with {0}, {1} and so on filled in. {0,number,#.##} says how.", (($: Clock, f: string, ...a: unknown[]) => f.replace(/\{(\d+)(?:,(number|date|time)(?:,([^}]*))?)?\}/g, (_, i: string, kind: string, how: string) => { const v = a[Number(i)]; if (kind === "number") return how === "percent" ? `${Math.round((v as number) * 100)}%` : how === "integer" ? String(Math.round(v as number)) : how === "currency" ? `$${(v as number).toFixed(2)}` : format(v as number, how || "#.###", $.tick); if (kind) return stamp(v as number, how || (kind === "date" ? "yyyy-MM-dd" : "HH:mm:ss"), $.zone); return typeof v === "number" ? (nan(v) ? "NaN" : round(v, 3).toLocaleString("en-US", { maximumFractionDigits: 3 })) : text(v); }).replace(/''/g, "'")) as never, { rt: true });
def("str.format_time(time, [format], [timezone]) string", "A moment as text, by a pattern such as \"yyyy-MM-dd HH:mm\".", (($: Clock, t: number, f = "yyyy-MM-dd'T'HH:mm:ssZ", z?: string) => (nan(t) ? "NaN" : stamp(t, f, z ?? $.zone))) as never, { rt: true });

// --- colours ---
const hex = (n: number) => Math.round(Math.min(255, Math.max(0, n))).toString(16).padStart(2, "0");
export const parts = (c: string | null): [number, number, number, number] => (c ? [1, 3, 5].map((i) => parseInt(c.slice(i, i + 2), 16)).concat(c.length > 7 ? 100 - (parseInt(c.slice(7), 16) / 255) * 100 : 0) as [number, number, number, number] : [0, 0, 0, 100]);
export const rgb = (r: number, g: number, b: number, t = 0) => (nan(r) || nan(g) || nan(b) ? null : `#${hex(r)}${hex(g)}${hex(b)}${t > 0 ? hex((255 * (100 - Math.min(100, t))) / 100) : ""}`);
def("color.new(color, transp) color", "A colour made see-through: 0 is solid and 100 is nothing.", ((c: string | null, t: number) => { if (nan(c)) return null; const [r, g, b] = parts(c); return rgb(r, g, b, nan(t) ? 0 : t); }) as never);
def("color.rgb(red, green, blue, [transp]) color", "A colour from red, green and blue, 0 to 255.", rgb as never);
["r", "g", "b", "t"].forEach((k, i) => def(`color.${k}(color) float`, `The ${["red", "green", "blue", "transparency"][i]} of a colour.`, ((c: string | null) => (nan(c) ? NaN : round(parts(c)[i]!))) as never));
def("color.from_gradient(value, bottom_value, top_value, bottom_color, top_color) color", "A colour between two, by where a value stands between two others.", ((v: number, a: number, b: number, x: string, y: string) => { if (nan(v) || nan(x) || nan(y)) return null; const k = b === a ? 0 : Math.min(1, Math.max(0, (v - a) / (b - a))), p = parts(x), q = parts(y), m = p.map((c, i) => c + (q[i]! - c) * k); return rgb(m[0]!, m[1]!, m[2]!, m[3]); }) as never);

// --- time ---
const shapes = new Map<string, Intl.DateTimeFormat>(), offsets = new Map<string, Map<number, number>>();
/** How far a zone's clock is from UTC at a moment, in milliseconds; kept for each quarter of an hour. */
export function offset(zone: string, t: number): number {
  const m = /^(?:UTC|GMT)?([+-])(\d{1,2})(?::?(\d{2}))?$/.exec(zone); if (m) return (m[1] === "-" ? -1 : 1) * (Number(m[2]) * 60 + Number(m[3] ?? 0)) * 60000;
  if (!zone || zone === "UTC" || zone === "GMT" || zone === "Etc/UTC") return 0;
  let kept = offsets.get(zone); if (!kept) offsets.set(zone, (kept = new Map())); const key = Math.floor(t / 900000), had = kept.get(key); if (had !== undefined) return had;
  let f = shapes.get(zone);
  if (!f) { try { f = new Intl.DateTimeFormat("en-US", { timeZone: zone, hourCycle: "h23", year: "numeric", month: "numeric", day: "numeric", hour: "numeric", minute: "numeric", second: "numeric" }); } catch { throw new RunError(`There is no time zone called ${zone}`); } shapes.set(zone, f); }
  const p = Object.fromEntries(f.formatToParts(t).map((x) => [x.type, Number(x.value)])), out = Date.UTC(p.year!, p.month! - 1, p.day, p.hour, p.minute, p.second) - Math.floor(t / 1000) * 1000; kept.set(key, out); return out;
}
/** The zone's own clock at a moment, read with the UTC getters. */
export const local = (t: number, zone: string) => new Date(t + offset(zone, t));
/** The moment at which a zone's clock shows a date and a time. */
export const moment = (zone: string, y: number, mo: number, d = 1, h = 0, mi = 0, s = 0) => { const t = Date.UTC(y, mo - 1, d, h, mi, s); return t - offset(zone, t - offset(zone, t)); };
const MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"], DAYS = ["Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"];
export function stamp(t: number, how: string, zone: string): string {
  const d = local(t, zone), p = (n: number, w: number) => String(n).padStart(w, "0"), o = offset(zone, t) / 60000;
  return how.replace(/'([^']*)'|y+|M+|d+|E+|H+|h+|m+|s+|S+|a+|Z+|w+/g, (x, quoted?: string) => { if (quoted !== undefined) return quoted || "'"; const n = x.length; switch (x[0]) {
    case "y": return n === 2 ? p(d.getUTCFullYear() % 100, 2) : String(d.getUTCFullYear()); case "M": return n > 3 ? MONTHS[d.getUTCMonth()]! : n === 3 ? MONTHS[d.getUTCMonth()]!.slice(0, 3) : p(d.getUTCMonth() + 1, n);
    case "d": return p(d.getUTCDate(), n); case "E": return n > 3 ? DAYS[d.getUTCDay()]! : DAYS[d.getUTCDay()]!.slice(0, 3); case "H": return p(d.getUTCHours(), n); case "h": return p(d.getUTCHours() % 12 || 12, n); case "m": return p(d.getUTCMinutes(), n); case "s": return p(d.getUTCSeconds(), n);
    case "S": return p(d.getUTCMilliseconds(), 3).slice(0, n); case "a": return d.getUTCHours() < 12 ? "AM" : "PM"; case "Z": return `${o < 0 ? "-" : "+"}${p(Math.floor(Math.abs(o) / 60), 2)}${p(Math.abs(o) % 60, 2)}`; default: return x; } });
}
export const week = (d: Date) => { const t = new Date(Date.UTC(d.getUTCFullYear(), d.getUTCMonth(), d.getUTCDate())); t.setUTCDate(t.getUTCDate() + 4 - (t.getUTCDay() || 7)); return Math.ceil(((t.getTime() - Date.UTC(t.getUTCFullYear(), 0, 1)) / 864e5 + 1) / 7); };
export const CLOCK: Record<string, (d: Date) => number> = { year: (d) => d.getUTCFullYear(), month: (d) => d.getUTCMonth() + 1, weekofyear: week, dayofmonth: (d) => d.getUTCDate(), dayofweek: (d) => d.getUTCDay() + 1, hour: (d) => d.getUTCHours(), minute: (d) => d.getUTCMinutes(), second: (d) => d.getUTCSeconds() };
for (const [k, f] of Object.entries(CLOCK)) def(`${k}(time, [timezone]) int`, `The ${k.replace("of", " of ")} of a moment, in the market's time zone or another.`, (($: Clock, t: number, z?: string) => (nan(t) ? NaN : f(local(t, z ?? $.zone)))) as never, { rt: true });
def("timestamp(year, month, day, [hour], [minute], [second]) int", "The moment of a date in the market's time zone, or in one given first. A text such as \"2024-01-31\" works too.", (($: Clock, a: (number | string)[]) => { if (typeof a[0] === "string" && a.length < 3) { const s = a[0]; const t = Date.parse(/\d{1,2}:\d{2}.*(Z|[+-]\d{2}:?\d{2})$/.test(s) ? s : `${s} UTC`); if (nan(t)) throw new RunError(`This date could not be read: ${s}`); return t; } const zone = typeof a[0] === "string" ? a.shift() as string : $.zone, n = a as number[]; return moment(zone, n[0]!, n[1]!, n[2], n[3], n[4], n[5]); }) as never, { raw: true });

/** An interval as minutes: "60" is an hour, "D" a day of 1440. Seconds are parts of a minute. */
export function minutesOf(tf: string): number { const m = /^(\d*)([SDWM]?)$/.exec(tf.trim().toUpperCase()); if (!m || (!m[1] && !m[2])) throw new RunError(`There is no interval called ${tf}`); const n = Number(m[1] || 1); return n * ({ S: 1 / 60, D: 1440, W: 10080, M: 43200 }[m[2]!] ?? 1); }
def("timeframe.in_seconds([timeframe]) int", "How many seconds an interval lasts; the chart's when none is given.", (($: Clock, tf?: string) => Math.round((tf ? minutesOf(tf) : $.minutes) * 60)) as never, { rt: true });
def("timeframe.from_seconds(seconds) string", "The interval that lasts so many seconds.", ((s: number) => (s >= 2628003 ? `${Math.max(1, Math.round(s / 2628003))}M` : s >= 604800 ? `${Math.floor(s / 604800)}W` : s >= 86400 ? `${Math.floor(s / 86400)}D` : s >= 60 ? String(Math.floor(s / 60)) : `${s}S`)) as never);
/** Which stretch of an interval a moment falls in, as one number that changes when a new stretch begins. */
export function stretch(t: number, tf: string, zone: string, opens = 0): number {
  const m = /^(\d*)([SDWM]?)$/.exec(tf.trim().toUpperCase()); if (!m) throw new RunError(`There is no interval called ${tf}`);
  const n = Number(m[1] || 1), d = local(t, zone), day = Math.floor(d.getTime() / 864e5);
  if (m[2] === "M") return Math.floor((d.getUTCFullYear() * 12 + d.getUTCMonth()) / n); if (m[2] === "W") return Math.floor((day + 3) / 7 / n); if (m[2] === "D") return Math.floor(day / n);
  const at = (d.getTime() % 864e5) / 60000 - opens; return day * 100000 + Math.floor(at / (m[2] === "S" ? n / 60 : n));
}
def("timeframe.change(timeframe) series bool", "A new stretch of a longer interval begins on this bar.", ((st: St, $: Clock & { opens: number }, tf: string) => { const k = stretch($.time, tf, $.zone, $.opens), was = st.k; st.k = k; return was === undefined || k !== was; }) as never, { state: true, rt: true });
/** Whether a moment is inside hours such as "0930-1600" or "0930-1600:23456", where 1 is Sunday. */
export function inside(t: number, hours: string, zone: string): boolean {
  if (!hours) return true; const [spans = "", days] = hours.split(":"), d = local(t, zone), at = d.getUTCHours() * 100 + d.getUTCMinutes();
  return spans.split(",").some((s) => { if (s === "24x7") return true; const [a = 0, b = 0] = s.split("-").map(Number), over = b <= a, in_ = over ? at >= a || at < b : at >= a && at < b, day = over && at < b ? ((d.getUTCDay() + 6) % 7) + 1 : d.getUTCDay() + 1; return in_ && (!days || days.includes(String(day))); });
}
type T3 = Clock & { opens: number; begins: (tf: string) => number; ends: (tf: string) => number };
def("time(timeframe, [session], [timezone]) series int", "When the bar of an interval began, or na outside the given hours.", (($: T3, tf: string, hours?: string, zone?: string) => (hours && !inside($.time, hours, zone ?? $.zone) ? NaN : !tf || minutesOf(tf) === $.minutes ? $.time : $.begins(tf))) as never, { rt: true });
def("time_close(timeframe, [session], [timezone]) series int", "When the bar of an interval ends, or na outside the given hours.", (($: T3, tf: string, hours?: string, zone?: string) => (hours && !inside($.time, hours, zone ?? $.zone) ? NaN : !tf || minutesOf(tf) === $.minutes ? $.close : $.ends(tf))) as never, { rt: true });
