import { parseDate } from "@/charts/core";
import { reduce, type Fn } from "@/kit/tableView";
import { isNum, label } from "../format";

/** Columns of an output before anything is drawn: what they hold, how their numbers read, and the changes a reader can make to them. Pure, so agents and tests use the same steps. */

export type Row = Record<string, unknown>;
export type ColKind = "number" | "date" | "text" | "bool";
export type Unit = "ratio" | "pct" | "money" | "price" | "count" | "days" | "p" | "times" | "year" | "date" | "text" | "bool";
/** What an output says about its own column: its name, how to write it, and its part in a chart. */
export type Field = { label: string; unit: Unit; part: "x" | "value" | "low" | "high" | "group" | "was" };
export type Fields = Record<string, Field>;

const cache = new WeakMap<Row[], Record<string, ColKind>>();
/** Column types, judged on the first 200 rows so wide outputs stay cheap. */
export function profile(rows: Row[]): Record<string, ColKind> {
  const known = cache.get(rows);
  if (known) return known;
  const sample = rows.slice(0, 200), out: Record<string, ColKind> = {};
  for (const c of new Set(sample.flatMap((r) => Object.keys(r)))) {
    const vals = sample.map((r) => r[c]).filter((v) => v !== null && v !== undefined && v !== "");
    if (!vals.length) continue;
    if (vals.every((v) => typeof v === "boolean")) out[c] = "bool";
    else if (vals.every(isNum)) out[c] = "number";
    else if (vals.every((v) => typeof v === "string" && /^\d{4}-\d{2}(-\d{2})?/.test(v) && parseDate(v) !== null)) out[c] = "date";
    else if (vals.every((v) => typeof v === "string" || typeof v === "number")) out[c] = "text";
  }
  cache.set(rows, out);
  return out;
}
export const columnsOf = (rows: Row[], ...kinds: ColKind[]) => { const p = profile(rows); return Object.keys(p).filter((c) => !kinds.length || kinds.includes(p[c])); };

export const text = (v: unknown) => (v === null || v === undefined ? "–" : typeof v === "string" ? v : typeof v === "boolean" ? (v ? "Yes" : "No") : String(v));

const short = (v: number, digits: number) => Number(v.toPrecision(digits)).toLocaleString("en-US", { maximumFractionDigits: 6 });
/** A number in its unit. Without one it keeps four figures. */
export function write(unit: Unit | undefined, v: number): string {
  switch (unit) {
    case "pct": return `${(v * 100).toLocaleString("en-US", { maximumFractionDigits: Math.abs(v) < 0.1 ? 1 : 0 })}%`;
    case "money": return Math.abs(v) >= 1e6 ? v.toLocaleString("en-US", { notation: "compact", maximumFractionDigits: 2 }) : Math.round(v).toLocaleString("en-US");
    case "price": return v.toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: Math.abs(v) < 1 ? 4 : 2 });
    case "count": case "days": return Number.isInteger(v) ? v.toLocaleString("en-US") : short(v, 3);
    case "date": return new Date(v < 1e11 ? v * 1000 : v).toISOString().slice(0, 10);
    case "year": return String(Math.round(v));
    case "p": return v < 0.01 ? v.toFixed(3) : v.toFixed(2);
    case "times": return `${Number(v.toFixed(2))}×`;
    case "ratio": return v.toFixed(2);
    default: return short(v, 4);
  }
}
export type NumberStyle = { as?: Unit; digits?: number };
/** How a column's numbers are written: the reader's choice, then what the output says, then four figures. */
export const writer = (col: string, fields?: Fields, style?: NumberStyle) => (v: number) => {
  const unit = style?.as ?? fields?.[col]?.unit;
  if (style?.digits === undefined) return write(unit, v);
  const n = (x: number) => x.toLocaleString("en-US", { minimumFractionDigits: style.digits, maximumFractionDigits: style.digits });
  return unit === "pct" ? `${n(v * 100)}%` : unit === "times" ? `${n(v)}×` : n(v);
};
/** "Sharpe", or "Sharpe, run from 3 May" for a column that came from elsewhere. */
export const nameOf = (col: string, fields?: Fields): string => { const [own, from] = col.split(FROM); return `${fields?.[own]?.label ?? label(own)}${from ? `, ${from}` : ""}`; };

// --- formula columns ----------------------------------------------------------------------------------------------

export type Formula = { name: string; expr: string };
type Cell = number | null;
type Tok = { k: "num" | "name" | "op"; v: string };
const TOKEN = /\s*(?:(\d+\.?\d*(?:e[+-]?\d+)?|\.\d+)|`([^`]+)`|([A-Za-z_][\w]*)|(>=|<=|==|!=|[-+*/^(),<>]))/iy;
const BIND: Record<string, number> = { "<": 1, ">": 1, "<=": 1, ">=": 1, "==": 1, "!=": 1, "+": 2, "-": 2, "*": 3, "/": 3, "^": 5 };
const OPS: Record<string, (a: number, b: number) => number> = {
  "+": (a, b) => a + b, "-": (a, b) => a - b, "*": (a, b) => a * b, "/": (a, b) => a / b, "^": (a, b) => a ** b,
  "<": (a, b) => +(a < b), ">": (a, b) => +(a > b), "<=": (a, b) => +(a <= b), ">=": (a, b) => +(a >= b), "==": (a, b) => +(a === b), "!=": (a, b) => +(a !== b),
};
const EACH: Record<string, (...v: number[]) => number> = { abs: Math.abs, sqrt: Math.sqrt, log: Math.log, exp: Math.exp, round: (v, d = 0) => Math.round(v * 10 ** d) / 10 ** d, sign: Math.sign, min: Math.min, max: Math.max };
const known = (v: Cell[]) => v.filter((x): x is number => x !== null);
const average = (v: number[]) => v.reduce((a, b) => a + b, 0) / v.length;
const deviation = (v: number[]) => { const m = average(v); return Math.sqrt(v.reduce((a, b) => a + (b - m) ** 2, 0) / Math.max(1, v.length - 1)); };
const over = (f: (v: number[]) => number) => (v: Cell[], n?: number): Cell[] => {
  if (!n) { const all = known(v), one = all.length ? f(all) : null; return v.map(() => one); }
  return v.map((_, i) => { if (i + 1 < n) return null; const w = known(v.slice(i + 1 - n, i + 1)); return w.length === n ? f(w) : null; });
};
/** Functions of a whole column; the second value is a number of rows, and without it all rows are used. */
const WHOLE: Record<string, (v: Cell[], n?: number) => Cell[]> = {
  mean: over(average), sum: over((v) => v.reduce((a, b) => a + b, 0)), std: over(deviation), lowest: over((v) => Math.min(...v)), highest: over((v) => Math.max(...v)),
  median: over((v) => { const s = [...v].sort((a, b) => a - b); return s.length % 2 ? s[s.length >> 1] : (s[s.length / 2 - 1] + s[s.length / 2]) / 2; }),
  lag: (v, n = 1) => v.map((_, i) => v[i - n] ?? null), diff: (v, n = 1) => v.map((x, i) => { const y = v[i - n]; return x === null || y === null || y === undefined ? null : x - y; }),
  change: (v, n = 1) => v.map((x, i) => { const y = v[i - n]; return x === null || !y ? null : x / y - 1; }),
  total: (v) => { let s = 0; return v.map((x) => (x === null ? null : (s += x))); },
  zscore: (v) => { const all = known(v), m = average(all), s = deviation(all) || 1; return v.map((x) => (x === null ? null : (x - m) / s)); },
  rank: (v) => { const s = known(v).sort((a, b) => a - b); return v.map((x) => (x === null ? null : s.length > 1 ? s.indexOf(x) / (s.length - 1) : 0.5)); },
};
export const FUNCTIONS = [...Object.keys(WHOLE), ...Object.keys(EACH)];

/** A new column from others: `sharpe / abs(max_drawdown)`, `mean(sharpe, 20)`. Names are the columns' own; a name with a space goes in backticks. Nothing is executed as code. */
export function calculate(expr: string, rows: Row[]): Cell[] {
  const toks: Tok[] = [], columns = new Map(columnsOf(rows).flatMap((c) => [[c.toLowerCase(), c], [label(c).toLowerCase(), c]] as [string, string][]));
  TOKEN.lastIndex = 0;
  const src = expr.trim();
  while (TOKEN.lastIndex < src.length) {
    const at = TOKEN.lastIndex, m = TOKEN.exec(src);
    if (!m) throw new Error(`Cannot read "${src.slice(at).trim().slice(0, 12)}"`);
    toks.push(m[1] ? { k: "num", v: m[1] } : m[2] ?? m[3] ? { k: "name", v: m[2] ?? m[3] } : { k: "op", v: m[4] });
  }
  if (!toks.length) throw new Error("Write a formula");
  let i = 0;
  const is = (v: string) => toks[i]?.k === "op" && toks[i].v === v, need = (v: string) => { if (!is(v)) throw new Error(`Expected ${v}`); i++; };
  const zip = (parts: Cell[][], f: (...v: number[]) => number): Cell[] => rows.map((_, r) => { const v = parts.map((p) => p[r]); if (v.some((x) => x === null)) return null; const out = f(...(v as number[])); return Number.isFinite(out) ? out : null; });
  const one = (): Cell[] => {
    const t = toks[i++];
    if (!t) throw new Error("The formula ends too soon");
    if (t.k === "num") return rows.map(() => Number(t.v));
    if (t.k === "op" && t.v === "-") return zip([climb(4)], (v) => -v);
    if (t.k === "op" && t.v === "(") { const v = climb(0); need(")"); return v; }
    if (t.k === "op") throw new Error(`Unexpected ${t.v}`);
    if (is("(")) {
      i++;
      const args = [climb(0)]; while (is(",")) { i++; args.push(climb(0)); } need(")");
      const f = t.v.toLowerCase();
      if (WHOLE[f]) return WHOLE[f](args[0], args[1] ? Math.max(1, Math.round(args[1].find((x) => x !== null) ?? 1)) : undefined);
      if (EACH[f]) return zip(args, EACH[f]);
      throw new Error(`There is no function called ${t.v}`);
    }
    const col = columns.get(t.v.toLowerCase());
    if (!col) throw new Error(`There is no column called ${t.v}`);
    return rows.map((r) => (isNum(r[col]) ? r[col] : typeof r[col] === "boolean" ? +r[col] : null));
  };
  const climb = (least: number): Cell[] => { let a = one(); while (toks[i]?.k === "op" && (BIND[toks[i].v] ?? -1) >= least && toks[i].v in BIND) { const op = toks[i++].v, b = climb(op === "^" ? BIND[op] : BIND[op] + 1); a = zip([a, b], OPS[op]); } return a; };
  const out = climb(0);
  if (i < toks.length) throw new Error(`Unexpected ${toks[i].v}`);
  return out;
}

// --- filters, joins and shape -------------------------------------------------------------------------------------

export type Where = { col: string; op: "is" | "not" | "has" | ">" | ">=" | "<" | "<="; value: string };
export const keep = (rows: Row[], where: Where[] | undefined): Row[] => {
  const live = (where ?? []).filter((w) => w.col && w.value !== "");
  if (!live.length) return rows;
  return rows.filter((r) => live.every((w) => {
    const v = r[w.col], n = Number(w.value), s = text(v).toLowerCase(), want = w.value.toLowerCase();
    if (w.op === "is") return isNum(v) && w.value.trim() !== "" && !Number.isNaN(n) ? v === n : s === want || label(text(v)).toLowerCase() === want;
    if (w.op === "not") return isNum(v) && !Number.isNaN(n) ? v !== n : s !== want;
    if (w.op === "has") return s.includes(want);
    if (v === null || v === undefined) return false;
    const a: number | string = isNum(v) ? v : s, b: number | string = isNum(v) ? n : want;  // dates compare as text, which is their order
    return w.op === ">" ? a > b : w.op === ">=" ? a >= b : w.op === "<" ? a < b : a <= b;
  }));
};

/** Joins the column name with the output it came from. */
export const FROM = " @ ";
/** Adds other outputs' numbers to these rows, matched on the shared date or name. A column keeps the name of the output it came from. */
export function join(rows: Row[], others: { name: string; rows: Row[] }[], on?: string): Row[] {
  if (!others.length || !rows.length) return rows;
  const p = profile(rows), key = on ?? Object.keys(p).find((c) => p[c] === "date") ?? Object.keys(p).find((c) => p[c] === "text") ?? Object.keys(p)[0];
  const day = p[key] === "date", keyOf = (v: unknown) => (day ? String(v).slice(0, 10) : text(v)), made = new Map<string, Row>(rows.map((r) => [keyOf(r[key]), { ...r }]));
  for (const o of others) {
    const q = profile(o.rows), at = q[key] ? key : Object.keys(q).find((c) => q[c] === p[key]);
    if (!at) continue;
    const nums = Object.keys(q).filter((c) => q[c] === "number" && c !== at);
    for (const r of o.rows) { const k = keyOf(r[at]), row = made.get(k) ?? { [key]: day ? k : r[at] }; for (const c of nums) row[`${c}${FROM}${o.name}`] = r[c]; made.set(k, row); }
  }
  const out = [...made.values()];
  return day || p[key] === "number" ? out.sort((a, b) => (p[key] === "number" ? (a[key] as number) - (b[key] as number) : keyOf(a[key]) < keyOf(b[key]) ? -1 : 1)) : out;
}

/** One column a group instead of one row: the shape lines are drawn from. */
export function wide(rows: Row[], x: string, by: string, y: string, most = 60): { rows: Row[]; keys: string[] } {
  const keys = [...new Set(rows.map((r) => text(r[by])))].slice(0, most), at = new Set(keys), made = new Map<string, Row>();
  for (const r of rows) { const g = text(r[by]); if (!at.has(g)) continue; const k = String(r[x]), row = made.get(k) ?? { [x]: r[x] }; row[g] = r[y]; made.set(k, row); }
  return { rows: [...made.values()].sort((a, b) => (isNum(a[x]) && isNum(b[x]) ? a[x] - b[x] : String(a[x]) < String(b[x]) ? -1 : 1)), keys };
}

export function aggregate(rows: Row[], by: string, fn: Fn, ys: string[]): Row[] {
  const groups = new Map<string, Row[]>();
  for (const r of rows) { const k = text(r[by]), g = groups.get(k); if (g) g.push(r); else groups.set(k, [r]); }
  const nums = ys.length ? ys : columnsOf(rows, "number");
  return [...groups].map(([k, rs]) => ({ [by]: k, count: rs.length, ...Object.fromEntries(nums.filter((y) => y !== by).map((y) => [y, reduce(rs.map((r) => r[y]).filter(isNum), fn)])) }));
}

export type Transform = "none" | "cumulative" | "rebase" | "zscore" | "rank" | "log" | "change" | "smooth";
export function transformed(rows: Row[], ys: string[], t: Transform | undefined, window = 20): Row[] {
  if (!t || t === "none") return rows;
  const out = rows.map((r) => ({ ...r }));
  for (const y of ys) {
    const v: Cell[] = out.map((r) => (isNum(r[y]) ? r[y] : null)), base = v.find((x) => x);
    const now = t === "cumulative" ? WHOLE.total(v) : t === "zscore" ? WHOLE.zscore(v) : t === "rank" ? WHOLE.rank(v) : t === "change" ? WHOLE.change(v) : t === "smooth" ? WHOLE.mean(v, window) : t === "log" ? v.map((x) => (x !== null && x > 0 ? Math.log10(x) : null)) : v.map((x) => (x === null || !base ? x : (x / base) * 100));
    out.forEach((r, i) => { r[y] = now[i]; });
  }
  return out;
}
