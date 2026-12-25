import { compile, type Program } from "./compile.ts";
import { PineError } from "./parse.ts";
import { BUILTINS } from "./lib/index.ts";
import { Frame, kit, nan, RunError } from "./lib/kit.ts";
import { CLOCK, inside, local, minutesOf, moment, stretch, text } from "./lib/core.ts";
import type { Shape } from "./lib/things.ts";
import { Broker, type Rules } from "./strategy.ts";

/** Runs a compiled script over bars, one bar after another, and keeps what it drew, asked, traded and wrote. */

export type Bar = { time: number; open: number; high: number; low: number; close: number; volume?: number };
export type Symbol_ = { ticker: string; name?: string; exchange?: string; kind?: string; currency?: string; zone?: string; session?: string; tick?: number; sector?: string; industry?: string };
export type Market = { bars: Bar[]; tf: string; symbol: Symbol_; session?: string; forming?: boolean; style?: string };
export type Feed = (symbol: string, tf: string) => { bars: Bar[]; symbol?: Symbol_ } | null | undefined;
export type Asked = { key: string; kind: string; title: string; defval: string | number | boolean; min?: number; max?: number; step?: number; options?: string[]; group?: string; inline?: string; tooltip?: string; confirm?: boolean };
export type Plot = { site: string; order: number; kind: string; o: Record<string, never>; values: number[]; colors: (string | null | undefined)[]; more?: Record<string, unknown[]> };
export type FillOf = { site: string; a: string; b: string; colors: (string | null)[]; fades?: ({ top: number; bottom: number; up: string; down: string } | null)[] };
export type Log = { level: string; text: string; bar: number; time: number; line: number };
export type Options = { inputs?: Record<string, string | number | boolean>; props?: Record<string, string | number | boolean>; feed?: Feed; figure?: (symbol: string, what: string) => { time: number[]; value: number[] } | null | undefined; view?: { left: number; right: number }; look?: { bg: string; fg: string }; budget?: number; now?: number; /** Bars before this are read but not traded on. */ from?: number; to?: number; library?: (path: string) => string | null; /** Lines of other studies a source can be, by name; the values of those in use, one for each bar. */ others?: string[]; given?: Record<string, (number | null)[]> };
/** Thrown when a script asks for bars or figures that have to be fetched first. */
export class Need extends Error { kind: "bars" | "figure"; symbol: string; what: string; constructor(kind: "bars" | "figure", symbol: string, what: string) { super(`${symbol} ${what}`); this.name = "Need"; this.kind = kind; this.symbol = symbol; this.what = what; } }
const LIB = Object.fromEntries(Object.entries(BUILTINS).map(([k, b]) => [k, b.fn]));
const FIGURES: Record<string, string> = { TOTAL_REVENUE: "revenue", GROSS_PROFIT: "gross_profit", OPER_INCOME: "op_income", NET_INCOME: "net_income", CASH_F_OPERATING_ACTIVITIES: "op_cash", TOTAL_ASSETS: "assets", TOTAL_LIABILITIES: "liabilities", TOTAL_EQUITY: "equity", CASH_N_SHORT_TERM_INVEST: "cash", TOTAL_DEBT: "debt", TOTAL_SHARES_OUTSTANDING: "shares", EARNINGS_PER_SHARE_BASIC: "eps", EARNINGS_PER_SHARE_DILUTED: "eps", EARNINGS_PER_SHARE: "eps", GROSS_MARGIN: "gross_margin", OPERATING_MARGIN: "op_margin", NET_MARGIN: "net_margin", RETURN_ON_EQUITY: "roe", RETURN_ON_ASSETS: "roa", DEBT_TO_EQUITY: "debt_equity", PRICE_EARNINGS: "pe", PRICE_SALES: "ps", PRICE_BOOK: "pb", DIVIDENDS: "dividend", SPLITS: "split" };
const KIND: Record<string, string> = { share: "stock", fund: "fund", index: "index", money: "forex", goods: "futures", coin: "crypto", india: "stock" };
export const bare = (s: string) => s.replace(/^[A-Z_]+:(?=.)/i, (m) => (/^[FPV]:$/.test(m) ? m : ""));

export class Run {
  i = 0; n: number; open = NaN; high = NaN; low = NaN; close = NaN; volume = NaN; time = NaN; shut = NaN; live = false; forming: boolean; line = 0; now: number;
  O: Float64Array; H: Float64Array; L: Float64Array; C: Float64Array; V: Float64Array; T: Float64Array; E: Float64Array;
  zone: string; opens = 0; minutes: number; tick: number; tf: string; sym: Record<string, unknown>; span: Record<string, unknown>; look: { bg: string; fg: string }; view: { left: number; right: number }; style: string;
  kit: ReturnType<typeof kit>; frame = new Frame(); shapes: Record<string, Shape[]> = { line: [], label: [], box: [], table: [], linefill: [], polyline: [] }; limits: Record<string, number> = { line: 50, label: 50, box: 50, linefill: 50, polyline: 50, table: 50 }; private ids = 0;
  said: Record<string, never> = {} as Record<string, never>; asked: Asked[] = []; plots = new Map<string, Plot>(); fills = new Map<string, FillOf>(); logs: Log[] = []; alarms: { bar: number; time: number; text: string }[] = []; offers = new Map<string, { title: string; text: string; hits: number[] }>(); notes: string[] = [];
  broker: Broker | null = null; trading = true; program: Program; o: Options; market: Market;
  /** Set in a run made for another symbol or interval: what its expressions came to on each bar. */ kept: Map<string, unknown[]> | null = null;
  private columns = new Map<string, Float64Array>(); private sources = new Map<string, unknown>(); private others = new Map<string, { run: Run; at: Int32Array; look: Int32Array }>(); private turns = 0; private until = 0; private dayOf: Int32Array;
  /** The debugger's and the profiler's hooks. */ watch: { stop?: (line: number, see: () => Record<string, unknown>) => void; enter?: (name: string) => void; leave?: () => void } = {}; laps: Map<number, { ms: number; count: number }> | null = null; private lapLine = 0; private lapAt = 0;
  done = 0;

  constructor(program: Program, market: Market, o: Options = {}) {
    this.program = program; this.market = market; this.o = o; const { bars, symbol: s } = market, n = (this.n = bars.length), col = (f: (b: Bar) => number) => Float64Array.from(bars, f);
    this.O = col((b) => b.open); this.H = col((b) => b.high); this.L = col((b) => b.low); this.C = col((b) => b.close); this.V = col((b) => b.volume ?? NaN); this.T = col((b) => b.time);
    this.tf = market.tf.toUpperCase().replace(/^1(?=[DWM]$)/, ""); this.minutes = minutesOf(this.tf); this.zone = s.zone || "Etc/UTC"; this.forming = !!market.forming; this.now = o.now ?? Date.now(); this.style = market.style ?? "candles"; this.look = o.look ?? { bg: "#0a0a0a", fg: "#ffffff" };
    this.E = new Float64Array(n); const step = this.minutes * 60000, long = this.minutes >= 1440; for (let i = 0; i < n; i++) this.E[i] = long && i < n - 1 ? this.T[i + 1]! : this.T[i]! + step;
    const hours = /^(\d{2})(\d{2})-/.exec(s.session ?? ""); this.opens = hours ? Number(hours[1]) * 60 + Number(hours[2]) : 0; this.tick = s.tick ?? 0.01; this.kit = kit(this);
    this.dayOf = Int32Array.from(this.T, (t) => Math.floor((long ? t : local(t, this.zone).getTime()) / 864e5)); this.view = o.view ?? { left: this.T[Math.max(0, n - 150)] ?? NaN, right: this.T[n - 1] ?? NaN };
    const id = s.exchange ? `${s.exchange}:${s.ticker}` : s.ticker, type = KIND[s.kind ?? ""] ?? s.kind ?? "stock", m = /^(\d*)([SDWM]?)$/.exec(this.tf)!, unit = m[2]!;
    this.sym = { ticker: s.ticker, tickerid: id, main_tickerid: id, prefix: s.exchange ?? "", root: s.ticker, description: s.name ?? s.ticker, type, currency: s.currency ?? "USD", basecurrency: type === "forex" || type === "crypto" ? s.ticker.slice(0, 3) : "", timezone: this.zone, session: market.session ?? "regular", mintick: this.tick, pointvalue: 1, pricescale: Math.round(1 / this.tick), minmove: 1, mincontract: type === "crypto" || type === "forex" ? 1e-6 : 1, volumetype: "base", sector: s.sector ?? "", industry: s.industry ?? "", country: "", employees: NaN, shareholders: NaN, shares_outstanding_float: NaN, shares_outstanding_total: NaN, expiration_date: NaN, current_contract: "", isin: "" };
    this.span = { period: this.tf, main_period: this.tf, multiplier: Number(m[1] || 1), isseconds: unit === "S", isminutes: !unit, isintraday: !unit || unit === "S", isdaily: unit === "D", isweekly: unit === "W", ismonthly: unit === "M", isdwm: !!unit && unit !== "S", isticks: false };
  }

  // --- the bars ---
  at(a: ArrayLike<number>, n: number): number { return n >= 0 ? a[this.i - Math.trunc(n)] ?? NaN : NaN; }
  col(name: string): Float64Array {
    let out = this.columns.get(name); if (out) return out; const { O, H, L, C, V, n } = this; out = new Float64Array(n); let sum = 0, p = 0, q = 0;
    for (let i = 0; i < n; i++) {
      const o = O[i]!, h = H[i]!, l = L[i]!, c = C[i]!, v = V[i]!, w = i ? C[i - 1]! : NaN, r = h - l, d = c - w;
      out[i] = name === "hl2" ? (h + l) / 2 : name === "hlc3" ? (h + l + c) / 3 : name === "ohlc4" ? (o + h + l + c) / 4 : name === "hlcc4" ? (h + l + c + c) / 4 : name === "bar_index" ? i
        : name === "ta.tr" ? (i ? Math.max(r, Math.abs(h - w), Math.abs(l - w)) : NaN) : name === "ta.obv" ? (i ? (sum += Math.sign(d) * v) : NaN) : name === "ta.accdist" ? (sum += r ? ((2 * c - l - h) / r) * v : 0) : name === "ta.iii" ? (2 * c - h - l) / (r * v)
        : name === "ta.nvi" || name === "ta.pvi" ? (i ? (sum = (name === "ta.nvi" ? v < V[i - 1]! : v > V[i - 1]!) ? sum + (d / w) * sum : sum) : (sum = 1)) : name === "ta.pvt" ? (i ? (sum += (d / w) * v) : NaN) : name === "ta.wad" ? (sum += !i || c === w ? 0 : c > w ? c - Math.min(l, w) : c - Math.max(h, w)) : name === "ta.wvad" ? (r ? ((c - o) / r) * v : 0)
        : name === "ta.vwap" ? (((!i || this.dayOf[i] !== this.dayOf[i - 1]) && ((p = 0), (q = 0)), (p += ((h + l + c) / 3) * v), (q += v)), p / q) : NaN;
    }
    this.columns.set(name, out); return out;
  }
  newDay(back = 0): boolean { const i = this.i - back; return i <= 0 || this.dayOf[i] !== this.dayOf[i - 1]; }
  tradingDay() { return this.dayOf[this.i]! * 864e5; }
  part(k: string) { return CLOCK[k]!(this.minutes >= 1440 ? new Date(this.time) : local(this.time, this.zone)); }
  hours(k: string): boolean {
    const main = this.market.symbol.session ?? "", on = (i: number) => i >= 0 && i < this.n && (this.minutes >= 1440 || inside(this.T[i]!, main, this.zone)), i = this.i, d = this.dayOf;
    if (k === "ismarket") return on(i); if (k === "ispremarket" || k === "ispostmarket") { if (on(i)) return false; const m = local(this.time, this.zone), at = m.getUTCHours() * 60 + m.getUTCMinutes(); return k === "ispremarket" ? at < this.opens : at > this.opens; }
    if (k === "isfirstbar") return !i || d[i] !== d[i - 1]; if (k === "islastbar") return i === this.n - 1 || d[i] !== d[i + 1]; if (k === "isfirstbar_regular") return on(i) && (!on(i - 1) || d[i] !== d[i - 1]); return on(i) && (!on(i + 1) || d[i] !== d[i + 1]);
  }
  private edge(tf: string, t: number, dir: 0 | 1): number {
    const m = /^(\d*)([DWM]?)$/.exec(tf.toUpperCase()); if (!m) throw new RunError(`There is no interval called ${tf}`); const n = Number(m[1] || 1), whole = this.minutes >= 1440, d = whole ? new Date(t) : local(t, this.zone), y = d.getUTCFullYear(), mo = d.getUTCMonth(), to = (yy: number, mm: number, dd: number) => (whole ? Date.UTC(yy, mm, dd) : moment(this.zone, yy, mm + 1, dd, Math.floor(this.opens / 60), this.opens % 60));
    if (m[2] === "M") { const k = Math.floor((y * 12 + mo) / n) + dir; return to(Math.floor((k * n) / 12), (k * n) % 12, 1); } if (m[2] === "W") return to(y, mo, d.getUTCDate() - ((d.getUTCDay() + 6) % 7) + 7 * n * dir); if (m[2] === "D") return to(y, mo, d.getUTCDate() + n * dir);
    const at = d.getUTCHours() * 60 + d.getUTCMinutes() - this.opens; return t - (((at % n) + n) % n) * 60000 + dir * n * 60000;
  }
  begins(tf: string) { return this.edge(tf, this.time, 0); } ends(tf: string) { return this.edge(tf, this.time, 1); }

  // --- what the script says ---
  declare(o: Record<string, never>) {
    if (this.i) return; const p = this.o.props ?? {}; this.said = { ...o, ...p } as never; const s = this.said as Record<string, unknown>;
    for (const k of ["line", "label", "box", "polyline"]) this.limits[k] = Math.min(500, Math.max(1, Number(s[`max_${k === "polyline" ? "polylines" : k === "box" ? "boxes" : `${k}s`}_count`] ?? 50)));
    if (this.program.kind === "strategy" && !this.broker) {
      if (s.calc_on_order_fills || s.use_bar_magnifier) this.note("Orders are filled on whole bars here: calc_on_order_fills and the bar magnifier are not read");
      const num = (k: string, d: number) => (nan(s[k]) ? d : Number(s[k])), v6 = this.program.version >= 6;
      const rules: Rules = { capital: num("initial_capital", 1e6), pyramiding: num("pyramiding", 0), sizing: String(s.default_qty_type ?? "fixed"), size: num("default_qty_value", 1), slippage: num("slippage", 0), commission: String(s.commission_type ?? "percent"), fee: num("commission_value", 0), atClose: !!s.process_orders_on_close, any: s.close_entries_rule === "ANY", marginLong: num("margin_long", v6 ? 100 : 0), marginShort: num("margin_short", v6 ? 100 : 0), tick: this.tick, step: this.sym.mincontract as number, risk: num("risk_free_rate", 2), verify: num("backtest_fill_limits_assumption", 0) };
      this.broker = new Broker(rules); this.broker.begin(this.i, this.time, this.dayOf[this.i]!, this.open, this.high, this.low, this.close); // made while the first bar runs, so it is told of that bar here
    }
  }
  /** A setting: its value for this run, and on the first bar its place in the form. */
  ask(kind: string, o: Record<string, unknown>, site: string): unknown {
    const [, source = ""] = site.split("|"), had = this.sources.get(site); if (had !== undefined) return typeof had === "function" ? (had as () => unknown)() : had;
    let k = kind === "any" ? "" : kind; const d = o.defval, old = o.type as string | undefined; if (!k && old) k = old === "integer" ? "int" : old === "resolution" ? "timeframe" : old;
    if (!k) k = SOURCES.includes(source) ? "source" : typeof d === "boolean" ? "bool" : typeof d === "string" ? (/^#[0-9a-f]{6}/.test(d) ? "color" : "string") : Number.isInteger(d) ? "int" : "float";
    const count = this.asked.length, title = String(o.title ?? "") || (source && k === "source" ? "Source" : `Setting ${count + 1}`); let key = title.toLowerCase().replace(/[^a-z0-9]+/g, "_") || `in_${count}`; if (this.asked.some((a) => a.key === key)) key = `${key}_${count}`;
    const list = (o.options as unknown[] | undefined) ?? (k === "enum" && d ? (d as { of: unknown[] }).of : undefined), say = (x: unknown) => (x && typeof x === "object" ? (x as { title: string }).title : String(x));
    const a: Asked = { key, kind: k === "enum" ? "string" : k, title, defval: k === "source" ? (SOURCES.includes(source) ? source : "close") : k === "enum" ? say(d) : (d as never), group: o.group as string, inline: o.inline as string, tooltip: o.tooltip as string, confirm: !!o.confirm }; const lo = o.minval ?? o.min, hi = o.maxval ?? o.max;
    if (!nan(lo)) a.min = lo as number; if (!nan(hi)) a.max = hi as number; if (!nan(o.step)) a.step = o.step as number; if (k === "source") a.options = [...SOURCES, ...(this.o.others ?? [])]; else if (list) a.options = list.map(say); this.asked.push(a);
    const given = this.o.inputs?.[key] ?? this.o.inputs?.[title], v = given === undefined ? a.defval : given; let out: unknown = v;
    if (k === "source" && !SOURCES.includes(String(v))) { const line = this.o.given?.[String(v)] ?? []; out = () => line[this.i] ?? NaN; }
    else if (k === "source") { const name = String(v); out = () => (name in this && !["i", "n"].includes(name) ? (this as unknown as Record<string, number>)[name] : this.at(this.col(name), 0)); }
    else if (k === "enum" || (list && typeof d === "object")) out = (list ?? [d]).find((x) => say(x) === v) ?? d; else if (list && typeof d === "number") out = Number(v); else if (["int", "float", "price", "time"].includes(k)) out = k === "int" || k === "time" ? Math.trunc(Number(v)) : Number(v); else if (k === "bool") out = v === true || v === "true"; else if (k === "color") out = String(v).toLowerCase();
    this.sources.set(site, out); return typeof out === "function" ? (out as () => unknown)() : out;
  }
  plot(kind: string, o: Record<string, never>, site: string): { $k: string; site: string } {
    let p = this.plots.get(site); if (!p) { p = { site, order: this.plots.size, kind, o, values: [], colors: [] }; this.plots.set(site, p); }
    const r = o as Record<string, unknown>, i = this.i, v = r.series ?? r.price; if (this.kept) return { $k: "plot", site };
    if (kind === "bar" || kind === "candle") { const m = (p.more ??= { o: [], h: [], l: [], c: [], w: [], b: [] }); m.o![i] = r.open; m.h![i] = r.high; m.l![i] = r.low; m.c![i] = r.close; m.w![i] = r.wickcolor; m.b![i] = r.bordercolor; p.values[i] = r.close as number; }
    else p.values[i] = kind === "bg" || kind === "tint" ? (r.color ? 1 : NaN) : typeof v === "boolean" ? (v ? 1 : NaN) : nan(v) ? NaN : (v as number);
    const c = r.color as string | null | undefined; p.colors[i] = c === undefined ? undefined : typeof c === "string" ? c : null;
    if (kind === "shape" || kind === "char") { const m = (p.more ??= { t: [], k: [] }); m.t![i] = r.text; m.k![i] = r.textcolor; } return { $k: kind === "level" ? "hline" : "plot", site };
  }
  fill(a: unknown[], n: Record<string, unknown>, site: string) {
    const x = (n.hline1 ?? n.plot1 ?? a[0]) as { site: string } | null, y = (n.hline2 ?? n.plot2 ?? a[1]) as { site: string } | null; if (!x || !y || this.kept) return; let f = this.fills.get(site); if (!f) { f = { site, a: x.site, b: y.site, colors: [] }; this.fills.set(site, f); }
    if (n.top_value !== undefined || (typeof a[2] === "number" && a.length >= 6)) { const top = (n.top_value ?? a[2]) as number, bottom = (n.bottom_value ?? a[3]) as number, up = (n.top_color ?? a[4]) as string, down = (n.bottom_color ?? a[5]) as string; (f.fades ??= [])[this.i] = nan(top) || nan(bottom) || (!up && !down) ? null : { top, bottom, up: up || "#00000000", down: down || "#00000000" }; return; }
    f.colors[this.i] = ((n.color ?? a[2]) as string | null | undefined) ?? (n.color === undefined && a[2] === undefined ? "#2962ff33" : null);
  }
  add(s: Record<string, unknown>): Shape { const list = this.shapes[s.$k as string]!, out = { ...s, id: ++this.ids } as Shape; if (!this.kept) { list.push(out); if (list.length > this.limits[out.$k]!) list.shift(); } return out; }
  log(level: string, t: string, site: string) { if (!this.kept && this.logs.length < 10000) this.logs.push({ level, text: t, bar: this.i, time: this.time, line: Number(site.split(":")[0]) }); }
  alarm(_: string, t: string, _freq: string, _site: string) { if (!this.kept && this.alarms.length < 5000) this.alarms.push({ bar: this.i, time: this.time, text: text(t) }); }
  offer(c: boolean, title: string, t: string, site: string) { if (this.kept) return; let o = this.offers.get(site); if (!o) this.offers.set(site, (o = { title, text: t, hits: [] })); if (c) o.hits.push(this.i); }
  note(t: string) { if (!this.notes.includes(t)) this.notes.push(t); }

  // --- other symbols and intervals ---
  private other(symbol: string, tf: string, skip: boolean) {
    const name = bare(symbol || (this.sym.tickerid as string)).toUpperCase(), span = (tf || this.tf).toUpperCase().replace(/^1(?=[DWM]$)/, ""), key = `${name}|${span}`; let q = this.others.get(key); if (q) return q;
    const plain = name.split(";")[0]!, got = this.o.feed?.(name, span); if (got === undefined) throw new Need("bars", name, span); if (!got) { if (skip) return null; throw new RunError(`There are no bars of ${plain} at ${span}`); }
    const run = new Run(this.program, { bars: got.bars, tf: span, symbol: got.symbol ?? (plain === this.market.symbol.ticker ? this.market.symbol : { ticker: plain, zone: this.zone }), forming: this.forming }, { ...this.o }); run.kept = new Map(); run.sym.main_tickerid = this.sym.main_tickerid; run.span.main_period = this.span.main_period; run.trading = false; run.go();
    // the newest bar of the other series that had closed by the end of each bar here, and the newest that had begun
    const at = new Int32Array(this.n).fill(-1), look = new Int32Array(this.n).fill(-1); let j = -1, k = -1; for (let i = 0; i < this.n; i++) { while (j + 1 < run.n && run.E[j + 1]! <= this.E[i]!) j++; while (k + 1 < run.n && run.T[k + 1]! <= (this.minutes > run.minutes ? this.E[i]! - 1 : this.T[i]!)) k++; at[i] = i === this.n - 1 ? Math.max(j, k) : j; look[i] = k; }
    q = { run, at, look }; this.others.set(key, q); return q;
  }
  private same = (symbol: string, tf: string) => (!symbol || bare(symbol).toUpperCase() === (this.sym.ticker as string).toUpperCase()) && (!tf || tf.toUpperCase().replace(/^1(?=[DWM]$)/, "") === this.tf);
  security(site: string, symbol: string, tf: string, f: () => unknown, gaps: boolean, ahead: boolean, skip: boolean): unknown {
    if (this.kept) { const v = f(); let a = this.kept.get(site); if (!a) this.kept.set(site, (a = [])); a[this.i] = Array.isArray(v) ? [...v] : v; return v; }
    if (this.same(symbol, tf)) return f(); const q = this.other(symbol, tf, skip); if (!q) return NaN; const at = (ahead ? q.look : q.at)[this.i]!, a = q.run.kept!.get(site); if (at < 0 || !a) return NaN; if (gaps && this.i && (ahead ? q.look : q.at)[this.i - 1] === at) return NaN; return a[at] ?? NaN;
  }
  inner(site: string, symbol: string, tf: string, f: () => unknown, skip: boolean): unknown {
    if (this.kept) { const v = this.security(site, symbol, tf, f, false, false, skip); return Array.isArray(v) ? v.map(() => []) : []; } if (minutesOf(tf || this.tf) > this.minutes) throw new RunError("request.security_lower_tf wants an interval shorter than the chart's"); const q = this.other(symbol, tf, skip), a = q?.run.kept!.get(site); if (!q || !a) return [];
    const { T, n } = q.run; let lo = 0, hi = n; while (lo < hi) { const m = (lo + hi) >> 1; if (T[m]! < this.time) lo = m + 1; else hi = m; } const out: unknown[] = []; for (let k = lo; k < n && T[k]! < this.shut; k++) out.push(a[k]); if (!out.length) { const v = f(); return Array.isArray(v) ? v.map(() => []) : []; } return Array.isArray(out[0]) ? (out[0] as unknown[]).map((_, c) => out.map((r) => (r as unknown[])[c])) : out;
  }
  figure(symbol: string, id: string): number {
    const what = FIGURES[id.toUpperCase()]; if (!what) { this.note(`There is no company figure called ${id} here`); return NaN; } const name = bare(symbol || (this.sym.tickerid as string)), key = `${name}|${what}`; let a = this.columns.get(key);
    if (!a) { const got = this.o.figure?.(name, what); if (got === undefined) throw new Need("figure", name, what); a = new Float64Array(this.n).fill(NaN); if (got) { let k = -1; for (let i = 0; i < this.n; i++) { while (k + 1 < got.time.length && got.time[k + 1]! <= this.T[i]!) k++; if (k >= 0) a[i] = got.value[k]!; } } this.columns.set(key, a); } return a[this.i]!;
  }

  // --- the run itself ---
  turn() { if ((++this.turns & 0xffff) === 0 && Date.now() > this.until) throw new RunError("The script took too long. A loop may never end"); }
  stop(line: number, see: () => Record<string, unknown>) { this.line = line; this.watch.stop?.(line, see); }
  enter(name: string) { this.watch.enter?.(name); } leave() { this.watch.leave?.(); }
  lap(line: number) { const t = performance.now(), l = this.laps; this.line = line; if (!l) return; if (this.lapLine) { let x = l.get(this.lapLine); if (!x) l.set(this.lapLine, (x = { ms: 0, count: 0 })); x.ms += t - this.lapAt; x.count++; } this.lapLine = line; this.lapAt = performance.now(); }
  go(upto = this.n): this {
    this.until = Date.now() + (this.o.budget ?? 20000); const bar = this.program.make(this, LIB), from = this.o.from ?? -Infinity, to = this.o.to ?? Infinity; let i = this.i;
    try {
      for (i = 0; i < upto; i++) {
        this.i = i; this.open = this.O[i]!; this.high = this.H[i]!; this.low = this.L[i]!; this.close = this.C[i]!; this.volume = this.V[i]!; this.time = this.T[i]!; this.shut = this.E[i]!; this.live = this.forming && i === this.n - 1; if ((i & 1023) === 0 && Date.now() > this.until) throw new RunError("The script took too long");
        if (this.kept) { this.trading = false; } else { this.trading = this.time >= from && this.time <= to; this.broker?.begin(i, this.time, this.dayOf[i]!, this.open, this.high, this.low, this.close); }
        bar(); if (this.laps && this.lapLine) { this.lap(0); this.lapLine = 0; } this.broker?.end(this.close); this.done = i + 1;
      }
    } catch (e) {
      if (e instanceof PineError || e instanceof Need || (e as Error)?.name === "Halt") throw e; const m = e instanceof RunError || e instanceof RangeError ? (e as Error).message : e instanceof TypeError ? "A value here is na where an object is needed" : String((e as Error)?.message ?? e);
      throw new PineError(`${m} (bar ${i})`, this.line || 1);
    }
    return this;
  }
}
export const SOURCES = ["open", "high", "low", "close", "hl2", "hlc3", "ohlc4", "hlcc4", "volume"];
export { compile, stretch };
