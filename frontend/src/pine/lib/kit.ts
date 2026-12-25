/** What generated code stands on: the past of a value, the memory of a function, and small helpers. */

/** A value's past, one entry a bar. Asked again on the same bar, it replaces its newest entry. */
export class Past {
  a: unknown[] = []; bar = -1; rt: { i: number };
  constructor(rt: { i: number }) { this.rt = rt; }
  put(v: unknown): this { if (this.bar === this.rt.i) this.a[this.a.length - 1] = v; else { this.a.push(v); this.bar = this.rt.i; } return this; }
  get(n: number): unknown { if (!(n >= 0)) return NaN; const v = this.a[this.a.length - 1 - Math.trunc(n)]; return v === undefined ? NaN : v; }
}
export class Frame { h: Past[] = []; s: Record<string, unknown>[] = []; v: unknown[] = []; c: Frame[] = []; }
export class RunError extends Error { constructor(m: string) { super(m); this.name = "RunError"; } }

export type Builtin = {
  names: string[]; least: number; also?: string[][]; fn: (...a: never[]) => unknown; doc: string; gives: string;
  /** Remembers earlier bars. */ state?: boolean; /** Wants the run. */ rt?: boolean; /** Is told where it stands in the script. */ site?: boolean;
  /** Takes its arguments as they were written: a list and a record. */ raw?: boolean; /** Only at the outermost level. */ top?: boolean;
  /** The argument that is worked out later. */ lazy?: number; /** Wants the types in angle brackets. */ types?: boolean; /** May be skipped on some bars. */ pure?: boolean;
};
export type Variable = { js: string; column?: string; doc: string; gives: string };
export const B: Record<string, Builtin> = {};
/** Registers a function: `name(a, b, [c]) type`, with optional arguments in square brackets. */
export function def(sign: string, doc: string, fn: (...a: never[]) => unknown, more: Partial<Builtin> = {}) {
  const m = /^([\w.]+)\((.*)\)\s*(.*)$/.exec(sign)!, parts = m[2]!.split(",").map((x) => x.trim()).filter(Boolean);
  B[m[1]!] = { names: parts.map((x) => x.replace(/[[\]]/g, "")), least: parts.filter((x) => !x.startsWith("[") && x !== "...").length, fn, doc, gives: m[3] || "", ...more };
}
export const nan = (x: unknown): boolean => x === null || x === undefined || x !== x;
/** A child memory of a function built from others. */
export const sub = (st: Record<string, unknown>, k: string) => (st[k] ??= {}) as Record<string, unknown>;

export function kindOf(x: unknown): string {
  if (typeof x === "string") return /^#[0-9a-f]{6}([0-9a-f]{2})?$/.test(x) ? "color" : "str";
  if (typeof x === "number") return "float"; if (typeof x === "boolean") return "bool";
  if (Array.isArray(x)) return "array"; if (x instanceof Map) return "map";
  return ((x as { $k?: string } | null)?.$k ?? (x ? "object" : "na"));
}
export function kit(rt: { i: number }) {
  return {
    $h: (f: Frame, k: number) => (f.h[k] ??= new Past(rt)), $s: (f: Frame, k: number) => (f.s[k] ??= {}), $c: (f: Frame, k: number) => (f.c[k] ??= new Frame()),
    $and: (a: unknown, b: unknown) => !!a && !!b, $or: (a: unknown, b: unknown) => !!a || !!b,
    $ne: (a: unknown, b: unknown) => a !== b && a === a && b === b,
    $o: (x: unknown) => { if (nan(x)) throw new RunError("This object is na, so it has no fields"); return x; },
    $t: (x: unknown, n: number) => (Array.isArray(x) ? x : new Array(n).fill(NaN)),
    $k: kindOf,
    $each: (x: unknown) => { if (x instanceof Map) return [...x.entries()]; if (Array.isArray(x)) return x.map((v, i) => [i, v]); const m = x as { $k?: string; rows?: unknown[][] } | null; if (m?.$k === "matrix") return m.rows!.map((r, i) => [i, [...r]]); throw new RunError("Only an array, a matrix or a map can be gone through"); },
    $copy: (x: unknown) => (Array.isArray(x) ? [...x] : x instanceof Map ? new Map(x) : x && typeof x === "object" ? { ...x } : x),
    $enum: (list: [string, string][]) => { const of: unknown[] = [], all = Object.fromEntries(list.map(([k, title]) => [k, Object.defineProperty({ $k: "enum", key: k, title }, "of", { value: of })])); of.push(...Object.values(all)); return all; },
    $none: (x: unknown, name: string) => { throw new RunError(nan(x) ? `${name} was called on na` : `${name} cannot be used on this value`); },
  };
}
