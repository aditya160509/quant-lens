/** What a finished sweep is asked, as plain functions of its settings: no React, no colours. */
import { quantileSorted } from "d3";
import { isNum } from "@/modules/research/format";
import { fromFormula } from "../../build/blocks";
import type { Cell } from "./shared";

export type Range = [number, number, number | null];
/** Ticks of one parameter and the tick a value falls on. */
export type Axis = { labels: string[]; values: number[]; at: (v: number) => number };
const LIMIT = 24, BINS = 16;
const tidy = (v: number, digits: number) => String(Number(v.toPrecision(digits)));

/** Every step of the range when it is short enough to read (so steps nobody tried still have a place), else the values tried, else equal bins over the range. */
export function axisOf(tried: number[], range?: Range): Axis {
  const seen = [...new Set(tried)].sort((a, b) => a - b), [from, to, step] = range ?? [seen[0], seen[seen.length - 1], null];
  const listed = (values: number[]): Axis => { const at = new Map(values.map((v, i) => [tidy(v, 9), i])); return { values, labels: values.map((v) => tidy(v, 4)), at: (v) => at.get(tidy(v, 9)) ?? -1 }; };
  if (step) {
    const steps = Array.from({ length: Math.floor((to - from) / step + 1e-6) + 1 }, (_, i) => Number((from + i * step).toPrecision(12))), lattice = listed(steps);
    if (steps.length <= LIMIT && seen.every((v) => lattice.at(v) >= 0)) return lattice;
  }
  if (seen.length <= LIMIT) return listed(seen);
  const lo = Math.min(from, seen[0]), hi = Math.max(to, seen[seen.length - 1]), wide = (hi - lo) / BINS, values = Array.from({ length: BINS }, (_, i) => lo + (i + 0.5) * wide);
  return { values, labels: values.map((v) => tidy(v, 3)), at: (v) => Math.min(BINS - 1, Math.max(0, Math.floor((v - lo) / wide))) };
}

export type Over = "best" | "middle" | "worst";
/** 1 when more of a statistic is better, -1 when less is. */
export type Sign = 1 | -1;
/** The one setting that stands for a group: best, middle or worst on a statistic. The middle is a real setting (the lower of two), never an average. */
export function standIn(cells: Cell[], stat: string, over: Over, sign: Sign = 1): Cell | null {
  const s = cells.filter((c) => isNum(c[stat])).sort((a, b) => sign * ((b[stat] as number) - (a[stat] as number)));
  return s[over === "best" ? 0 : over === "worst" ? s.length - 1 : s.length >> 1] ?? null;
}

export type Grid = { xs: Axis; ys: Axis; /** Settings tried in each square, whatever their other parameters. */ all: Cell[][][]; /** The setting each square shows. */ top: (Cell | null)[][] };
export function gridOf(cells: Cell[], ranges: Record<string, Range>, x: string, y: string, stat: string, over: Over, held: Record<string, number> = {}, sign: Sign = 1): Grid {
  const axis = (n: string) => axisOf(cells.map((c) => c[n] as number), ranges[n]), one = x === y;
  const xs = axis(x), ys: Axis = one ? { labels: [""], values: [0], at: () => 0 } : axis(y);
  const all: Cell[][][] = ys.values.map(() => xs.values.map(() => []));
  const keep = Object.entries(held).filter(([n]) => n !== x && n !== y).map(([n, v]) => { const a = axis(n), k = a.at(v); return (c: Cell) => a.at(c[n] as number) === k; });
  for (const c of cells) { const i = one ? 0 : ys.at(c[y] as number), j = xs.at(c[x] as number); if (i >= 0 && j >= 0 && keep.every((f) => f(c))) all[i][j].push(c); }
  return { xs, ys, all, top: all.map((r) => r.map((list) => standIn(list, stat, over, sign))) };
}

/** Two parameters both sweeps moved, over the range that covers them both; null when they share none. */
export function sharedAxes(a: Cell[], b: Cell[], ra: Record<string, Range>, rb: Record<string, Range>): { x: string; y: string; ranges: Record<string, Range> } | null {
  const moved = (cells: Cell[], n: string) => new Set(cells.map((c) => c[n])).size > 1, both = Object.keys(ra).filter((n) => n in rb && moved(a, n) && moved(b, n));
  if (!both.length) return null;
  const ranges = Object.fromEntries(both.map((n) => { const [p, q] = [ra[n], rb[n]], step = p[2] && q[2] ? Math.min(p[2], q[2]) : null; return [n, [Math.min(p[0], q[0]), Math.max(p[1], q[1]), step] as Range]; }));
  return { x: both[0], y: both[1] ?? both[0], ranges };
}

const around = (v: (number | null)[][], i: number, j: number) => [-1, 0, 1].flatMap((a) => [-1, 0, 1].map((b) => (a || b ? v[i + a]?.[j + b] : undefined))).filter(isNum);
const mean = (v: number[]) => v.reduce((a, b) => a + b, 0) / v.length;
/** Each square averaged with its neighbours, its own value counted twice. */
export const smoothed = (v: (number | null)[][]) => v.map((r, i) => r.map((x, j) => (x === null ? null : mean([x, x, ...around(v, i, j)]))));
/** Squares far above the map and far above everything next to them. */
export function lonePeaks(v: (number | null)[][]): boolean[][] {
  const all = v.flat().filter(isNum), m = mean(all), sd = Math.sqrt(mean(all.map((x) => (x - m) ** 2))) || 1;
  return v.map((r, i) => r.map((x, j) => { const n = around(v, i, j); return x !== null && n.length >= 3 && x > m + sd && x - mean(n) > 1.5 * sd; }));
}

export type Band = { value: number; label: string; n: number; lo: number; q1: number; mid: number; q3: number; hi: number; trades: number | null };
/** One parameter's curve: at each of its values, how the statistic is spread over all the other parameters. */
export function bandOf(cells: Cell[], name: string, stat: string, range?: Range): Band[] {
  const axis = axisOf(cells.map((c) => c[name] as number), range), groups: Cell[][] = axis.values.map(() => []);
  for (const c of cells) if (isNum(c[stat])) groups[axis.at(c[name] as number)]?.push(c);
  return groups.flatMap((g, i) => {
    if (!g.length) return [];
    const v = g.map((c) => c[stat] as number).sort((a, b) => a - b), t = g.map((c) => c.trades).filter(isNum).sort((a, b) => a - b), at = (p: number) => quantileSorted(v, p)!;
    return [{ value: axis.values[i], label: axis.labels[i], n: g.length, lo: v[0], q1: at(0.25), mid: at(0.5), q3: at(0.75), hi: v[v.length - 1], trades: t.length ? quantileSorted(t, 0.5)! : null }];
  });
}

export type Tenth = { group: number; n: number; from: number; to: number; mean: number };
/** Settings ranked by one statistic and cut into equal groups, best first, with the average of another in each. Falling bars mean the ranking held. */
export function tenths(cells: Cell[], rank: string, of: string, sign: Sign = 1, groups = 10): Tenth[] {
  const s = cells.filter((c) => isNum(c[rank]) && isNum(c[of])).sort((a, b) => sign * ((b[rank] as number) - (a[rank] as number)));
  if (s.length < groups) return [];
  return Array.from({ length: groups }, (_, g) => { const part = s.slice(Math.round((g * s.length) / groups), Math.round(((g + 1) * s.length) / groups)); return { group: g + 1, n: part.length, from: Math.min(part[0][rank] as number, part[part.length - 1][rank] as number), to: Math.max(part[0][rank] as number, part[part.length - 1][rank] as number), mean: mean(part.map((c) => c[of] as number)) }; });
}

/** Settings that traded alike, one entry each: same trades, return, drawdown and Sharpe. The one with the best neighbours speaks for the rest. */
export function sameTrades(cells: Cell[]): { cell: Cell; trials: number[] }[] {
  const groups = new Map<string, Cell[]>();
  for (const c of cells) {
    const k = [c.trades, c.total_return, c.max_drawdown, c.sharpe], key = k.slice(0, 3).every(isNum) ? k.map((v) => (isNum(v) ? v.toPrecision(10) : "")).join() : `t${c.trial}`, g = groups.get(key);
    if (g) g.push(c); else groups.set(key, [c]);
  }
  const near = (c: Cell) => (isNum(c.neighbourhood) ? c.neighbourhood : -Infinity);
  return [...groups.values()].map((g) => ({ cell: g.reduce((a, c) => (near(c) > near(a) ? c : a)), trials: g.map((c) => c.trial as number) }));
}

/** Points no other point beats on both axes, the best across first. */
export function frontOf<T extends { x: number; y: number }>(points: T[], across: Sign = 1, up: Sign = 1): T[] {
  return [...points].sort((a, b) => across * (b.x - a.x) || up * (b.y - a.y)).reduce<T[]>((keep, q) => (!keep.length || up * (q.y - keep[keep.length - 1].y) > 0 ? [...keep, q] : keep), []);
}

/** The real setting nearest the middle of a region, each parameter counted on its own scale. */
export function middleOf(cells: Cell[], ranges: Record<string, Range>): Cell | null {
  const names = Object.keys(ranges), target = names.map((n) => quantileSorted(cells.map((c) => c[n] as number).sort((a, b) => a - b), 0.5) ?? 0);
  const far = (c: Cell) => names.reduce((s, n, i) => s + Math.abs((c[n] as number) - target[i]) / (ranges[n][1] - ranges[n][0] || 1), 0);
  return cells.reduce<Cell | null>((a, c) => (!a || far(c) < far(a) ? c : a), null);
}

type Value = (row: Cell) => number | null;
/** Arithmetic over column names and numbers: + - * / and brackets; 40% is 0.4. */
function valueOf(source: string, names: Map<string, string>): Value {
  const tokens = source.match(/\d*\.?\d+(?:e[+-]?\d+)?%?|[a-z_][\w]*(?: +[a-z_][\w]*)*|[-+*/()]|\S/gi) ?? [];
  let i = 0;
  const bin = (next: () => Value, ops: Record<string, (a: number, b: number) => number>) => () => {
    let left = next();
    while (tokens[i] in ops) { const f = ops[tokens[i++]], a = left, b = next(); left = (r) => { const x = a(r), y = b(r); return x === null || y === null ? null : f(x, y); }; }
    return left;
  };
  const atom = (): Value => {
    const t = tokens[i++];
    if (t === undefined) throw new Error("Something is missing");
    if (t === "-") { const v = atom(); return (r) => { const x = v(r); return x === null ? null : -x; }; }
    if (t === "(") { const v = sum(); if (tokens[i++] !== ")") throw new Error("A bracket is not closed"); return v; }
    if (/^[\d.]/.test(t)) { const n = t.endsWith("%") ? Number(t.slice(0, -1)) / 100 : Number(t); return () => n; }
    const key = names.get(t.toLowerCase().replace(/ +/g, " "));
    if (!key) throw new Error(/^[a-z_]/i.test(t) ? `No column called ${t}` : `Unexpected ${t}`);
    return (r) => (isNum(r[key]) ? r[key] : null);
  };
  const sum: () => Value = bin(bin(atom, { "*": (a, b) => a * b, "/": (a, b) => a / b }), { "+": (a, b) => a + b, "-": (a, b) => a - b });
  const v = sum();
  if (i < tokens.length) throw new Error(`Unexpected ${tokens[i]}`);
  return v;
}

/** "sharpe > 1 & trades >= 40": a test for one row, or what is wrong with the text. `and` binds tighter than `or`; an unknown value never passes. */
export function rowFilter(text: string, columns: [key: string, label: string][]): { test: (row: Cell) => boolean; error?: undefined } | { test?: undefined; error: string } {
  const rows = fromFormula(text.replace(/\band\b/gi, "&").replace(/\bor\b/gi, "|"));
  if (!rows) return { error: "Write it as sharpe > 1 & trades > 40" };
  const names = new Map(columns.flatMap(([k, l]) => [[l.toLowerCase(), k], [k.toLowerCase(), k]] as [string, string][]));
  try {
    const any: ((r: Cell) => boolean)[][] = [];
    for (const { left, op, right, join } of rows) {
      const a = valueOf(left, names), b = valueOf(right, names), test = (r: Cell) => { const x = a(r), y = b(r); return x !== null && y !== null && (op === ">" ? x > y : op === "<" ? x < y : op === ">=" ? x >= y : op === "<=" ? x <= y : x === y); };
      if (join === "&" && any.length) any[any.length - 1].push(test); else any.push([test]);
    }
    return { test: (r) => !any.length || any.some((all) => all.every((f) => f(r))) };
  } catch (e) { return { error: (e as Error).message }; }
}
