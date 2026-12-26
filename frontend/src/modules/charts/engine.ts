import { stableSeriesId } from "@luxalgo/vela/plugin";
import type { ExecutionHandlers, ExecutionRequest, ExecutionSession, IndicatorModel, InputSchema, PreparedScript, ScriptingEngine } from "@luxalgo/vela/plugin";
import { type Asked, type Bar, SOURCES } from "@/pine/run";
import { type Fetches, runJob } from "@/pine/client";
import type { Answer, Done, Job } from "@/pine/job";
import { about, ask, forScripts, getBars, kept } from "./api";
import { parse } from "./bricks";
import { ours } from "./provider";

/** Our scripts on the chart: the chart gives the bars, a worker runs the script, and what it drew goes back. */

/** The last answer of every script on the page, for the editor, the logs and the tester. */
export const answers = new Map<string, { answer: Answer; symbol: string; tf: string; at: number }>(); const ears = new Set<(id: string) => void>();
export const listen = (f: (id: string) => void) => { ears.add(f); return () => void ears.delete(f); };
const tell = (id: string) => ears.forEach((f) => f(id));

const heikin = (b: Bar[]) => { let o = 0, c = 0; return b.map((x, i) => { const cl = (x.open + x.high + x.low + x.close) / 4; o = i ? (o + c) / 2 : (x.open + x.close) / 2; c = cl; return { ...x, open: o, close: cl, high: Math.max(x.high, o, cl), low: Math.min(x.low, o, cl) }; }); };
/** The lines of the other scripts on the same bars, by "Study: line". */
const lines = (id: string, symbol: string, tf: string) => { const out = new Map<string, { id: string; values: (number | null)[] }>(); for (const [k, a] of answers) if (k !== id && a.symbol === symbol && a.tf === tf && a.answer.ok === true) for (const s of a.answer.drawn.series) if (s.points && s.visible !== false && !String(s.title).endsWith(" joined")) out.set(`${a.answer.short || a.answer.title}: ${s.title}`, { id: k, values: (s.points as { value: number | null }[]).map((p) => p.value) }); return out; };
export const fetches: Fetches = {
  bars: async (name, tf, job) => { const [symbol, ...how] = name.split(";"), first = job.bars[0]?.time; const raw = await getBars(symbol!, tf, { session: how.includes("extended") ? "extended" : job.session, start: first === undefined ? undefined : first - 400 * 864e5, adjusted: !parse(symbol!).raw }); return { bars: how.includes("heikinashi") ? heikin(raw) : raw, symbol: forScripts(await about(symbol!)) }; },
  figure: async (symbol, what) => { const r = await ask<{ t?: number[]; v?: number[]; time?: number[]; value?: number[] }>(`/figure?symbol=${encodeURIComponent(symbol)}&what=${what}`); return { time: r.time ?? r.t ?? [], value: r.value ?? r.v ?? [] }; },
  /** "name/Title/1" is our saved script called Title. */
  library: async (path) => { const name = path.split("/")[1]?.toLowerCase(); const all = await kept.list<{ source: string }>("script"); const s = all.find((x) => x.name.toLowerCase() === name || new RegExp(`library\\(\\s*(title\\s*=\\s*)?["']${name}["']`, "i").test(x.doc.source)); return s?.doc.source ?? ""; },
};
const NAMES: Record<string, string> = { fixed: "Contracts", cash: "Money", percent_of_equity: "Percent of the account", percent: "Percent", cash_per_contract: "Money for each contract", cash_per_order: "Money for each order", FIFO: "The oldest", ANY: "The one named" };
export const schema = (a: Asked): InputSchema => ({ key: a.key, title: a.title, type: a.kind as InputSchema["type"], defval: a.defval, ...(a.min !== undefined ? { min: a.min } : {}), ...(a.max !== undefined ? { max: a.max } : {}), ...(a.step !== undefined ? { step: a.step } : {}), ...(a.options ? { options: [...a.options], ...(a.options.some((o) => NAMES[o]) ? { display: { options: Object.fromEntries(a.options.map((o) => [o, NAMES[o] ?? o])) } as never } : {}) } : {}), ...(a.group ? { group: a.group } : {}), ...(a.inline ? { inline: a.inline } : {}), ...(a.tooltip ? { tooltip: a.tooltip } : {}) });

/** The Style and Visibility pages of a script's settings: one row for every line it draws, and the intervals it shows on. */
const SHOWN: [string, string, RegExp][] = [["minutes", "Minutes", /^([1-9]|[1-5]\d)$/], ["hours", "Hours", /^([6-9]\d|\d{3,})$/], ["days", "Days", /^\d*D$/], ["weeks", "Weeks", /^\d*W$/], ["months", "Months", /^\d*M$/]], AS = ["As written", "Line", "Step", "Area", "Histogram", "Columns", "Circles", "Crosses"], KIND: Record<string, string> = { Line: "line", Step: "step", Area: "area", Histogram: "histogram", Columns: "columns", Circles: "circles", Crosses: "cross" };
const looks = (d: Done): InputSchema[] => { const seen = new Set<string>(); return [...d.plots.filter((p) => !seen.has(p.title) && seen.add(p.title)).flatMap((p): InputSchema[] => { const row = { tab: "Style", inline: `~${p.title}` }; return [{ key: `~on|${p.title}`, title: p.title, type: "bool", defval: true, ...row }, { key: `~color|${p.title}`, title: "", type: "color", defval: p.color!, ...row }, ...(p.kind === "plot" || p.kind === "level" ? [{ key: `~width|${p.title}`, title: "", type: "int", defval: p.width!, min: 1, max: 4, ...row } as InputSchema] : []), ...(p.kind === "plot" ? [{ key: `~as|${p.title}`, title: "", type: "string", defval: AS[0]!, options: AS, ...row } as InputSchema] : [])]; }), ...SHOWN.map(([k, title]): InputSchema => ({ key: `~in|${k}`, title, type: "bool", defval: true, tab: "Visibility" }))]; };
type Values = Record<string, string | number | boolean>;
/** The drawing with the reader's own looks over the script's. */
function dress(m: IndicatorModel, d: Done, v: Values, tf: string): IndicatorModel {
  const kind = SHOWN.find(([, , r]) => r.test(tf))?.[0]; if (kind && v[`~in|${kind}`] === false) return { ...m, series: [], fills: [], backgrounds: [], priceLines: [], lines: [], boxes: [], labels: [], polylines: [], linefills: [], tables: [], barColors: [], trades: undefined };
  if (!Object.keys(v).some((k) => /^~(on|color|width|as)\|/.test(k))) return m; const was = new Map(d.plots.map((p) => [p.title, p])), of = (t: string) => { const name = t.replace(/ joined$/, ""), p = was.get(name), color = v[`~color|${name}`]; return p && { off: v[`~on|${name}`] === false, color: color !== undefined && color !== p.color ? String(color) : undefined, width: v[`~width|${name}`] as number | undefined, as: KIND[String(v[`~as|${name}`])] }; };
  const levels = d.plots.filter((p) => p.kind === "level"), gone = new Set<string>(), series = m.series.map((s) => { const o = of(s.title); if (!o || !("points" in s) || s.visible === false) return s; if (o.off) { gone.add(s.id); return { ...s, visible: false }; } return { ...s, ...(o.as ? { kind: o.as } : {}), style: { ...s.style, ...(o.color ? { color: o.color } : {}), ...(o.width ? { width: o.width } : {}) }, points: o.color ? s.points.map(({ time, value }) => ({ time, value })) : s.points } as typeof s; });
  let i = 0; return { ...m, series, fills: m.fills.filter((f) => !gone.has(f.fromSeriesId) && !gone.has(f.toSeriesId)), priceLines: m.priceLines.flatMap((l) => { const p = String(l.id).startsWith("h") ? levels[i++] : undefined, o = p && of(p.title); return !o ? [l] : o.off ? [] : [{ ...l, ...(o.color ? { color: o.color } : {}), ...(o.width ? { width: o.width } : {}) }]; }), labels: m.labels?.filter((l) => { const n = /^m(\d+)_/.exec(l.id)?.[1]; return n === undefined || !d.plots.some((p) => (p.kind === "shape" || p.kind === "char") && v[`~on|${p.title}`] === false && l.id.startsWith("m")); }) };
}
export function model(d: Done, id: string, values: Record<string, string | number | boolean>, props: Record<string, string | number | boolean>): IndicatorModel {
  const ids = new Map<string, string>(), seen = new Map<string, number>(); const series = d.drawn.series.map((s) => { const kind = String(s.kind), title = String(s.title), k = `${kind}|${title}`, ordinal = seen.get(k) ?? 0; seen.set(k, ordinal + 1); const sid = stableSeriesId({ instanceId: id, kind: kind as never, title, ordinal }); ids.set(String(s.id), sid); return { ...s, id: sid, paneId: s.paneId === "price" && !d.overlay ? "price" : "" }; });
  const local = (list: unknown) => ((list as { paneId?: string }[]) ?? []).map((x) => ({ ...x, paneId: x.paneId === "price" && !d.overlay ? "price" : "" }));
  return { id, title: d.title, shorttitle: d.short || undefined, overlay: d.overlay, paneHint: d.overlay ? "price" : "new", series, fills: d.drawn.fills.map((f) => ({ ...f, paneId: "", fromSeriesId: ids.get(String(f.fromSeriesId)), toSeriesId: ids.get(String(f.toSeriesId)) })), ...Object.fromEntries(["backgrounds", "priceLines", "lines", "boxes", "labels", "polylines", "linefills", "tables"].map((k) => [k, local(d.drawn[k])])), barColors: d.drawn.barColors, trades: d.drawn.trades,
    inputs: [...d.asked.map(schema), ...looks(d)], inputValues: Object.fromEntries([...d.asked, ...looks(d)].map((a) => [a.key, values[a.key] ?? a.defval])), ...(d.props.length ? { props: d.props.map(schema), propValues: Object.fromEntries(d.props.map((a) => [a.key, props[a.key] ?? a.defval])) } : {}) } as unknown as IndicatorModel;
}
const PROBE: Bar[] = [{ time: 1_700_000_000_000, open: 100, high: 101, low: 99, close: 100, volume: 1000 }];

/** Python runs on the server, on the same bars; what it drew comes back in the same terms. */
export async function runPython(j: Job): Promise<Answer> {
  const last = j.bars.at(-1); try {
    const a = await ask<Answer>("/python", "POST", { source: j.source, symbol: j.symbol.ticker, tf: j.tf, session: j.session === "extended" ? "extended" : "regular", adjusted: j.adjusted !== false, inputs: Object.fromEntries(Object.entries(j.inputs ?? {}).filter(([k]) => !k.startsWith("~"))), limit: Math.max(2, j.bars.length), ...(j.probe ? {} : { end: last?.time }) }); if (a.ok !== true) return a;
    const first = (a.drawn.series.find((s) => s.points)?.points as { time: number }[] | undefined)?.[0]?.time, off = first === undefined ? 0 : j.bars.findIndex((b) => b.time >= first); if (off > 0 && !j.probe) { const pad = j.bars.slice(0, off).map((b) => ({ time: b.time, value: null })); for (const s of a.drawn.series) if (s.points) s.points = [...pad, ...(s.points as object[])]; for (const l of a.drawn.labels as { x: number }[]) l.x += off; for (const o of a.offers) o.hits = o.hits.map((h) => h + off); } return a;
  } catch (e) { return { ok: false, error: { message: (e as Error).message, line: 1, col: 1, end: 1 } }; }
}
const PYTHON_PROBE: Bar[] = Array.from({ length: 60 }, (_, i) => ({ ...PROBE[0]!, time: PROBE[0]!.time + i * 864e5 }));
export class ScriptEngine implements ScriptingEngine {
  readonly language: string; readonly capabilities = { streaming: false, visibleRange: true, inputs: true, props: true }; private call: (j: Job, keep: Fetches) => Promise<Answer>;
  /** For a chart that is given its bars and knows no symbol: what it shows. */ private named?: () => string;
  constructor(language: "pine" | "python" = "pine", named?: () => string) { this.language = language; this.named = named; this.call = language === "python" ? (j) => runPython(j) : runJob; }
  async prepare(source: string, _id: string): Promise<PreparedScript> {
    const python = this.language === "python", a = await this.call({ source, bars: python ? PYTHON_PROBE : PROBE, tf: "D", symbol: { ticker: python ? "SPY" : "X" }, series: {}, figures: {}, libraries: {}, quiet: true, probe: true }, fetches);
    if (a.ok === false) throw Object.assign(new Error(`Line ${a.error?.line ?? 1}: ${a.error?.message ?? "This script could not be read"}`), a.error);
    const inputs = [...a.asked.map(schema), ...looks(a)]; return { language: this.language, inputs, props: a.props.length ? a.props.map(schema) : undefined, meta: { title: a.title, shorttitle: a.short || undefined, overlay: a.overlay, precision: a.precision, format: a.format } as never, reactsToViewport: a.usesView, token: { source, _id, inputs } };
  }
  execute(req: ExecutionRequest, on: ExecutionHandlers): ExecutionSession {
    const { source, _id: id, inputs: form } = req.prepared.token as { source: string; _id: string; inputs: InputSchema[] }; let values = { ...(req.inputs ?? {}) } as Record<string, string | number | boolean>, props = { ...(req.props ?? {}) } as Record<string, string | number | boolean>, view = req.visibleRange as unknown as { from: number; to: number } | undefined, alive = true, busy = false, again = false, last: Done | null = null, wait: ReturnType<typeof setTimeout> | undefined; const got: Pick<Job, "series" | "figures" | "libraries"> = { series: {}, figures: {}, libraries: {} }, sent = new Set<string>(); let first = true, known = "", used = ""; const print = (m: ReturnType<typeof lines>) => Object.values(values).filter((v) => m.has(String(v))).map((v) => { const x = m.get(String(v))!.values; return `${v}${x.length}${x.slice(-3).join()}`; }).join("|");
    const run = async () => {
      if (!alive) return; if (busy) { again = true; return; } busy = true; const bars = (req.getBars?.() ?? req.bars) as Bar[], symbol = this.named?.() ?? parse(req.market.symbol).name.split(";")[0]!, tf = ours(req.market.timeframe);
      try {
        const facts = await about(symbol).then(forScripts).catch(() => ({ ticker: symbol })); if (!alive) return;
        const keep: Fetches = { bars: async (s, t, j) => (got.series[`${s}|${t}`] = await fetches.bars(s, t, j).catch(() => null)), figure: async (s, w) => (got.figures[`${s}|${w}`] = await fetches.figure(s, w).catch(() => null)), library: async (p) => (got.libraries[p] = await fetches.library(p)) };
        const near = lines(id, symbol, tf); known = [...near.keys()].join("|"); for (const f of form) if (f.type === "source") { const o = f.options as string[]; o.splice(0, o.length, ...SOURCES, ...near.keys()); } // the settings form holds these very lists
        used = print(near); const a = await this.call({ source, adjusted: !parse(req.market.symbol).raw, others: [...near.keys()], given: Object.fromEntries(Object.values(values).filter((v) => near.has(String(v))).map((v) => [v, near.get(String(v))!.values])), bars, tf, symbol: facts, session: req.market.session, style: String(req.market.chartStyle ?? "candles").toLowerCase(), forming: true, inputs: values, props, view: view ? { left: view.from, right: view.to } : undefined, ...got }, keep); if (!alive) return;
        answers.set(id, { answer: a, symbol, tf, at: Date.now() }); if (a.ok === true) { last = a; on.onModel(dress(model(a, id, values, props), a, values, tf)); for (const x of a.alarms) { const k = `${x.time}|${x.text}`; if (!sent.has(k)) { sent.add(k); if (!first && x.bar >= bars.length - 2) on.onAlert?.({ id: `${id}|${k}`, message: x.text, title: a.title, time: x.time, barIndex: x.bar }); } } first = false; for (const n of a.notes) on.onWarning?.({ message: n, bar: 0 }); on.onDone?.(); }
        else if (a.ok === false) on.onError?.(new Error(`Line ${a.error?.line ?? 1}: ${a.error?.message ?? "The script stopped"}`)); tell(id);
      } catch (e) { if (alive) on.onError?.(e as Error); } finally { busy = false; if (again) { again = false; void run(); } }
    };
    // a script that reads another study follows it, and any with a source learns of studies that come and go
    const off = listen((k) => { if (k === id || !alive || !last?.asked.some((a) => a.kind === "source")) return; const m = lines(id, this.named?.() ?? parse(req.market.symbol).name, ours(req.market.timeframe)); if (print(m) !== used || [...m.keys()].join("|") !== known) { clearTimeout(wait); wait = setTimeout(run, 50); } });
    if (req.historyState !== "backfill") void run();
    return {
      stop: () => { alive = false; off(); clearTimeout(wait); answers.delete(id); tell(id); }, update: (i, p) => { values = { ...values, ...i } as never; if (p) props = { ...props, ...p } as never; void run(); },
      setVisibleRange: (r) => { view = r as never; if (last?.usesView) { clearTimeout(wait); wait = setTimeout(run, 200); } }, notifyBars: (why) => { if (why !== "backfill") void run(); },
      getContext: async () => { const d = last, r = d?.report; if (!d) return null; return { language: this.language, phase: busy ? "computing" : "idle", barIndex: (req.getBars?.() ?? req.bars).length - 1, meta: { title: d.title, overlay: d.overlay }, plots: Object.fromEntries(d.drawn.series.map((s) => [String(s.title), (s.points as { time: number; value: number }[]) ?? []])), variables: {}, warnings: [], ...(r ? { strategy: { position: r.trades.filter((t) => t.open).reduce((p, t) => p + t.side * t.qty, 0), avgPrice: r.trades.find((t) => t.open)?.price ?? 0, equity: r.capital + r.all.net + r.open, openPnl: r.open, netPnl: r.all.net, grossProfit: r.all.gross, grossLoss: r.all.lost, wins: r.all.won, losses: r.all.lostTrades, even: r.all.trades - r.all.won - r.all.lostTrades, maxDrawdown: r.drawdown, maxRunup: r.runup, initialCapital: r.capital } } : {}) }; },
    };
  }
}
