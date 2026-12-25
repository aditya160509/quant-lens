import { check, compile, type Program, type Problem } from "./compile.ts";
import { draw, type Drawn } from "./model.ts";
import { PineError } from "./parse.ts";
import { report, type Report } from "./report.ts";
import { type Asked, type Bar, type Log, Need, type Options, Run, type Symbol_ } from "./run.ts";
import { kindOf, nan } from "./lib/kit.ts";
import { text } from "./lib/core.ts";

/** One request to run a script and all that comes back, the same in a worker and out of one. */

export type Job = { source: string; bars: Bar[]; tf: string; symbol: Symbol_; session?: string; style?: string; forming?: boolean; inputs?: Options["inputs"]; props?: Options["props"]; view?: { left: number; right: number }; look?: { bg: string; fg: string }; from?: number; to?: number; budget?: number;
  /** Fetched for it so far, by "SYMBOL|TF" and "SYMBOL|figure"; null is a name without any. */ series: Record<string, { bars: Bar[]; symbol?: Symbol_ } | null>; figures: Record<string, { time: number[]; value: number[] } | null>; libraries: Record<string, string>;
  /** For Python, which reads its own bars: whether prices are adjusted. */ adjusted?: boolean; others?: string[]; given?: Options["given"]; profile?: boolean; debug?: Debug; /** The offered conditions and alerts only. */ quiet?: boolean; /** Only what the script asks its reader: other series stand empty and a stop after the first bar is no failure. */ probe?: boolean };
/** Where the debugger should stand: after so many stops, or at the next one that a breakpoint, a line or a bar asks for. */
export type Debug = { from: number; until: "stop" | "break" | "over" | "out" | "bar" | "end" | "at"; depth?: number; at?: number; bar?: number; breaks: { line: number; when?: string; hits?: number; log?: string }[]; watch: string[] };
export type Paused = { step: number; line: number; bar: number; time: number; depth: number; stack: { name: string; line: number }[]; values: { name: string; value: string; kind: string; more?: string[] }[]; watch: { expr: string; value: string }[]; logs: { line: number; bar: number; text: string }[]; ended: boolean };
export type Done = { ok: true; kind: string; title: string; short?: string; overlay: boolean; precision?: number; format?: string; drawn: Drawn; asked: Asked[]; props: Asked[]; logs: Log[]; alarms: { bar: number; time: number; text: string }[]; offers: { title: string; text: string; hits: number[] }[]; notes: string[]; warnings: Problem[]; report: Report | null; ms: number; lap?: { line: number; ms: number; count: number }[]; paused?: Paused; usesView: boolean; /** Every line and mark it can draw, as written. */ plots: { title: string; kind: string; color?: string; width?: number }[] };
export type Failed = { ok: false; need?: { kind: "bars" | "figure" | "library"; symbol: string; what: string }; error?: { message: string; line: number; col: number; end: number } };
export type Answer = Done | Failed;

class Halt extends Error { constructor() { super("halt"); this.name = "Halt"; } }
class Missing extends Error { path: string; constructor(path: string) { super(path); this.path = path; } }
const kept = new Map<string, Program>();
function ready(j: Job): Program {
  const key = `${j.debug ? "d" : j.profile ? "p" : ""}|${JSON.stringify(j.libraries)}|${j.source}`; let p = kept.get(key); if (p) return p;
  p = compile(j.source, (path) => { const t = j.libraries[path]; if (t === undefined) throw new Missing(path); return t || null; }, { debug: !!j.debug, profile: j.profile }); kept.set(key, p); if (kept.size > 40) kept.delete(kept.keys().next().value!); return p;
}
const see = (x: unknown): { value: string; kind: string; more?: string[] } => { const k = kindOf(x); if (Array.isArray(x)) return { value: `${x.length} ${x.length === 1 ? "item" : "items"}`, kind: "array", more: x.slice(0, 100).map((v) => see(v).value) }; if (x instanceof Map) return { value: `${x.size} keys`, kind: "map", more: [...x].slice(0, 100).map(([a, b]) => `${text(a)}: ${see(b).value}`) }; if (x && typeof x === "object" && "$n" in x) return { value: String(x.$n), kind: "object", more: Object.entries(x).filter(([q]) => q.startsWith("f_")).map(([q, v]) => `${q.slice(2)}: ${see(v).value}`) }; return { value: nan(x) ? "na" : k === "str" ? JSON.stringify(x) : text(x), kind: k }; };
/** A strategy's own settings, for the second page of its form. */
const PROPS: [string, string, Asked["kind"], string | number | boolean, string[]?][] = [["initial_capital", "Initial capital", "float", 1000000], ["default_qty_type", "Order size in", "string", "fixed", ["fixed", "cash", "percent_of_equity"]], ["default_qty_value", "Order size", "float", 1], ["pyramiding", "Entries one way", "int", 0], ["commission_type", "Commission in", "string", "percent", ["percent", "cash_per_contract", "cash_per_order"]], ["commission_value", "Commission", "float", 0], ["slippage", "Slippage, in steps of price", "int", 0], ["margin_long", "Margin for longs, percent", "float", 100], ["margin_short", "Margin for shorts, percent", "float", 100], ["process_orders_on_close", "Fill at the close of the bar", "bool", false], ["close_entries_rule", "Close first", "string", "FIFO", ["FIFO", "ANY"]], ["backtest_fill_limits_assumption", "Limit orders need price to pass by, in steps", "int", 0]];

/** Where the script stands after the stops asked for. The script is run afresh each time, so stepping back is as easy as stepping on. */
function debug(r: Run, j: Job): Paused {
  const d = j.debug!, stack: { name: string; line: number }[] = [{ name: "script", line: 0 }]; let step = 0, out: Paused | null = null; const hits = new Map<number, number>(), logs: Paused["logs"] = [];
  const value = (e: string, v: Record<string, unknown>) => { try { const names = Object.keys(v); return new Function("$", "open", "high", "low", "close", "volume", "bar_index", "na", ...names, `return (${e.replace(/\band\b/g, "&&").replace(/\bor\b/g, "||").replace(/\bnot\b/g, "!")})`)(r, r.open, r.high, r.low, r.close, r.volume, r.i, (x: unknown) => nan(x), ...names.map((k) => v[k])) as unknown; } catch (e_) { return `? ${(e_ as Error).message}`; } };
  const hold = (line: number, v: Record<string, unknown>, ended = false): never => { out = { step, line, bar: r.i, time: r.time, depth: stack.length, stack: stack.map((s) => ({ ...s })).reverse(), values: Object.entries(v).map(([name, x]) => ({ name, ...see(x) })), watch: d.watch.map((e) => ({ expr: e, value: String(((x) => (typeof x === "string" && x.startsWith("? ") ? x : see(x).value))(value(e, v))) })), logs, ended }; throw new Halt(); };
  r.watch = {
    enter: (name) => { stack.push({ name, line: 0 }); }, leave: () => { stack.pop(); },
    stop: (line, get) => {
      step++; stack.at(-1)!.line = line; const b = d.breaks.find((x) => x.line === line); let hit = false;
      if (b && step > d.from) { const v = get(), n = (hits.get(line) ?? 0) + 1; hits.set(line, n); const yes = !b.when || !!((x) => (typeof x === "string" && x.startsWith("? ") ? false : x))(value(b.when, v)); if (yes && b.log) { if (logs.length < 2000) logs.push({ line, bar: r.i, text: b.log.replace(/\{([^}]+)\}/g, (_, e: string) => see(value(e, v)).value) }); } else hit = yes && (!b.hits || n >= b.hits); }
      if (d.until === "at") { if (step >= (d.at ?? 1)) hold(line, get()); return; }
      if (step <= d.from) return;
      if (hit || d.until === "stop" || (d.until === "over" && stack.length <= (d.depth ?? 1)) || (d.until === "out" && stack.length < (d.depth ?? 1)) || (d.until === "bar" && r.i >= (d.bar ?? 0) && stack.length === 1)) hold(line, get());
    },
  };
  try { r.go(); } catch (e) { if (!(e instanceof Halt)) throw e; }
  return out ?? { step, line: 0, bar: r.i, time: r.time, depth: 1, stack: [], values: [], watch: [], logs, ended: true };
}

export function work(j: Job): Answer {
  const t0 = performance.now();
  try {
    const p = ready(j), r = new Run(p, { bars: j.bars, tf: j.tf, symbol: j.symbol, session: j.session, forming: j.forming, style: j.style }, { inputs: j.inputs, props: j.props, view: j.view, look: j.look, others: j.others, given: j.given, from: j.from, to: j.to, budget: j.budget, feed: (s, tf) => (j.probe ? { bars: [] } : j.series[`${s}|${tf}`]), figure: (s, w) => (j.probe ? null : j.figures[`${s}|${w}`]) });
    let paused: Paused | undefined; if (j.profile) r.laps = new Map(); if (j.debug) paused = debug(r, j); else if (j.probe) try { r.go(); } catch (e) { if (!Object.keys(r.said).length) throw e; } else r.go();
    const s = r.said as Record<string, unknown>, title = String(s.title ?? "Untitled");
    return { ok: true, kind: p.kind, title, short: s.shorttitle as string, overlay: !!s.overlay, precision: s.precision as number, format: s.format as string, drawn: j.quiet ? { series: [], fills: [] } : draw(r), asked: r.asked, props: p.kind === "strategy" ? PROPS.map(([key, t, kind, d, options]) => ({ key, title: t, kind, defval: ((x) => (nan(x) ? d : x) as never)((r.said as Record<string, unknown>)[key]), ...(options ? { options } : {}) })) : [], logs: r.logs, alarms: r.alarms, offers: [...r.offers.values()], notes: r.notes, warnings: p.warnings, report: report(r), ms: performance.now() - t0, lap: r.laps ? [...r.laps].map(([line, x]) => ({ line, ...x })).sort((a, b) => b.ms - a.ms) : undefined, paused, usesView: p.usesView, plots: [...r.plots.values()].filter((x) => ["plot", "level", "shape", "char"].includes(x.kind)).map((x) => { const o = x.o as Record<string, unknown>; return { title: String(o.title ?? "") || (x.kind === "plot" ? "Plot" : x.kind === "level" ? "Level" : "Shapes"), kind: x.kind, color: (x.colors.find((c) => c) as string) ?? (x.kind === "level" ? "#787b86" : "#2962ff"), width: Number(o.linewidth ?? 1) || 1 }; }) };
  } catch (e) {
    if (e instanceof Need) return { ok: false, need: { kind: e.kind, symbol: e.symbol, what: e.what } }; if (e instanceof Missing) return { ok: false, need: { kind: "library", symbol: e.path, what: "" } };
    if (e instanceof PineError) return { ok: false, error: { message: e.message, line: e.line, col: e.col, end: e.end } }; return { ok: false, error: { message: String((e as Error)?.message ?? e), line: 1, col: 1, end: 1 } };
  }
}
export { check };
