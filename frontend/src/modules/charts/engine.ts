import { stableSeriesId } from "@luxalgo/vela/plugin";
import type { ExecutionHandlers, ExecutionRequest, ExecutionSession, IndicatorModel, InputSchema, PreparedScript, ScriptingEngine } from "@luxalgo/vela/plugin";
import type { Asked, Bar } from "@/pine/run";
import { type Fetches, runJob } from "@/pine/client";
import type { Answer, Done, Job } from "@/pine/job";
import { about, ask, forScripts, getBars, kept } from "./api";
import { parse } from "./bricks";
import { ours, prices } from "./provider";

/** Our scripts on the chart: the chart gives the bars, a worker runs the script, and what it drew goes back. */

/** The last answer of every script on the page, for the editor, the logs and the tester. */
export const answers = new Map<string, { answer: Answer; symbol: string; tf: string; at: number }>(); const ears = new Set<(id: string) => void>();
export const listen = (f: (id: string) => void) => { ears.add(f); return () => void ears.delete(f); };
const tell = (id: string) => ears.forEach((f) => f(id));

const heikin = (b: Bar[]) => { let o = 0, c = 0; return b.map((x, i) => { const cl = (x.open + x.high + x.low + x.close) / 4; o = i ? (o + c) / 2 : (x.open + x.close) / 2; c = cl; return { ...x, open: o, close: cl, high: Math.max(x.high, o, cl), low: Math.min(x.low, o, cl) }; }); };
export const fetches: Fetches = {
  bars: async (name, tf, job) => { const [symbol, ...how] = name.split(";"), first = job.bars[0]?.time; const raw = await getBars(symbol!, tf, { session: how.includes("extended") ? "extended" : job.session, start: first === undefined ? undefined : first - 400 * 864e5, adjusted: prices.adjusted }); return { bars: how.includes("heikinashi") ? heikin(raw) : raw, symbol: forScripts(await about(symbol!)) }; },
  figure: async (symbol, what) => { const r = await ask<{ t?: number[]; v?: number[]; time?: number[]; value?: number[] }>(`/figure?symbol=${encodeURIComponent(symbol)}&what=${what}`); return { time: r.time ?? r.t ?? [], value: r.value ?? r.v ?? [] }; },
  /** "name/Title/1" is our saved script called Title. */
  library: async (path) => { const name = path.split("/")[1]?.toLowerCase(); const all = await kept.list<{ source: string }>("script"); const s = all.find((x) => x.name.toLowerCase() === name || new RegExp(`library\\(\\s*(title\\s*=\\s*)?["']${name}["']`, "i").test(x.doc.source)); return s?.doc.source ?? ""; },
};
const NAMES: Record<string, string> = { fixed: "Contracts", cash: "Money", percent_of_equity: "Percent of the account", percent: "Percent", cash_per_contract: "Money for each contract", cash_per_order: "Money for each order", FIFO: "The oldest", ANY: "The one named" };
export const schema = (a: Asked): InputSchema => ({ key: a.key, title: a.title, type: a.kind as InputSchema["type"], defval: a.defval, ...(a.min !== undefined ? { min: a.min } : {}), ...(a.max !== undefined ? { max: a.max } : {}), ...(a.step !== undefined ? { step: a.step } : {}), ...(a.options ? { options: a.options, ...(a.options.some((o) => NAMES[o]) ? { display: { options: Object.fromEntries(a.options.map((o) => [o, NAMES[o] ?? o])) } as never } : {}) } : {}), ...(a.group ? { group: a.group } : {}), ...(a.inline ? { inline: a.inline } : {}), ...(a.tooltip ? { tooltip: a.tooltip } : {}) });

export function model(d: Done, id: string, values: Record<string, string | number | boolean>, props: Record<string, string | number | boolean>): IndicatorModel {
  const ids = new Map<string, string>(), seen = new Map<string, number>(); const series = d.drawn.series.map((s) => { const kind = String(s.kind), title = String(s.title), k = `${kind}|${title}`, ordinal = seen.get(k) ?? 0; seen.set(k, ordinal + 1); const sid = stableSeriesId({ instanceId: id, kind: kind as never, title, ordinal }); ids.set(String(s.id), sid); return { ...s, id: sid, paneId: s.paneId === "price" && !d.overlay ? "price" : "" }; });
  const local = (list: unknown) => ((list as { paneId?: string }[]) ?? []).map((x) => ({ ...x, paneId: x.paneId === "price" && !d.overlay ? "price" : "" }));
  return { id, title: d.title, shorttitle: d.short, overlay: d.overlay, paneHint: d.overlay ? "price" : "new", series, fills: d.drawn.fills.map((f) => ({ ...f, paneId: "", fromSeriesId: ids.get(String(f.fromSeriesId)), toSeriesId: ids.get(String(f.toSeriesId)) })), ...Object.fromEntries(["backgrounds", "priceLines", "lines", "boxes", "labels", "polylines", "linefills", "tables"].map((k) => [k, local(d.drawn[k])])), barColors: d.drawn.barColors, trades: d.drawn.trades,
    inputs: d.asked.map(schema), inputValues: Object.fromEntries(d.asked.map((a) => [a.key, values[a.key] ?? a.defval])), ...(d.props.length ? { props: d.props.map(schema), propValues: Object.fromEntries(d.props.map((a) => [a.key, props[a.key] ?? a.defval])) } : {}) } as unknown as IndicatorModel;
}
const PROBE: Bar[] = [{ time: 1_700_000_000_000, open: 100, high: 101, low: 99, close: 100, volume: 1000 }];

export class ScriptEngine implements ScriptingEngine {
  readonly language = "pine"; readonly capabilities = { streaming: false, visibleRange: true, inputs: true, props: true };
  async prepare(source: string, _id: string): Promise<PreparedScript> {
    const a = await runJob({ source, bars: PROBE, tf: "D", symbol: { ticker: "X" }, series: {}, figures: {}, libraries: {}, quiet: true, probe: true }, fetches);
    if (a.ok === false) throw Object.assign(new Error(`Line ${a.error?.line ?? 1}: ${a.error?.message ?? "This script could not be read"}`), a.error);
    return { language: "pine", inputs: a.asked.map(schema), props: a.props.length ? a.props.map(schema) : undefined, meta: { title: a.title, shorttitle: a.short, overlay: a.overlay, precision: a.precision, format: a.format } as never, reactsToViewport: a.usesView, token: { source, _id } };
  }
  execute(req: ExecutionRequest, on: ExecutionHandlers): ExecutionSession {
    const { source, _id: id } = req.prepared.token as { source: string; _id: string }; let values = { ...(req.inputs ?? {}) } as Record<string, string | number | boolean>, props = { ...(req.props ?? {}) } as Record<string, string | number | boolean>, view = req.visibleRange as unknown as { from: number; to: number } | undefined, alive = true, busy = false, again = false, last: Done | null = null, wait: ReturnType<typeof setTimeout> | undefined; const got: Pick<Job, "series" | "figures" | "libraries"> = { series: {}, figures: {}, libraries: {} }, sent = new Set<string>(); let first = true;
    const run = async () => {
      if (!alive) return; if (busy) { again = true; return; } busy = true; const bars = (req.getBars?.() ?? req.bars) as Bar[], symbol = parse(req.market.symbol.replace(/^atlas:/, "")).name.split(";")[0]!, tf = ours(req.market.timeframe);
      try {
        const facts = await about(symbol).then(forScripts).catch(() => ({ ticker: symbol })); if (!alive) return;
        const keep: Fetches = { bars: async (s, t, j) => (got.series[`${s}|${t}`] = await fetches.bars(s, t, j).catch(() => null)), figure: async (s, w) => (got.figures[`${s}|${w}`] = await fetches.figure(s, w).catch(() => null)), library: async (p) => (got.libraries[p] = await fetches.library(p)) };
        const a = await runJob({ source, bars, tf, symbol: facts, session: req.market.session, style: String(req.market.chartStyle ?? "candles").toLowerCase(), forming: true, inputs: values, props, view: view ? { left: view.from, right: view.to } : undefined, ...got }, keep); if (!alive) return;
        answers.set(id, { answer: a, symbol, tf, at: Date.now() }); if (a.ok === true) { last = a; on.onModel(model(a, id, values, props)); for (const x of a.alarms) { const k = `${x.time}|${x.text}`; if (!sent.has(k)) { sent.add(k); if (!first && x.bar >= bars.length - 2) on.onAlert?.({ id: `${id}|${k}`, message: x.text, title: a.title, time: x.time, barIndex: x.bar }); } } first = false; for (const n of a.notes) on.onWarning?.({ message: n, bar: 0 }); on.onDone?.(); }
        else if (a.ok === false) on.onError?.(new Error(`Line ${a.error?.line ?? 1}: ${a.error?.message ?? "The script stopped"}`)); tell(id);
      } catch (e) { if (alive) on.onError?.(e as Error); } finally { busy = false; if (again) { again = false; void run(); } }
    };
    if (req.historyState !== "backfill") void run();
    return {
      stop: () => { alive = false; clearTimeout(wait); answers.delete(id); tell(id); }, update: (i, p) => { values = { ...values, ...i } as never; if (p) props = { ...props, ...p } as never; void run(); },
      setVisibleRange: (r) => { view = r as never; if (last?.usesView) { clearTimeout(wait); wait = setTimeout(run, 200); } }, notifyBars: (why) => { if (why !== "backfill") void run(); },
      getContext: async () => { const d = last, r = d?.report; if (!d) return null; return { language: "pine", phase: busy ? "computing" : "idle", barIndex: (req.getBars?.() ?? req.bars).length - 1, meta: { title: d.title, overlay: d.overlay }, plots: Object.fromEntries(d.drawn.series.map((s) => [String(s.title), (s.points as { time: number; value: number }[]) ?? []])), variables: {}, warnings: [], ...(r ? { strategy: { position: r.trades.filter((t) => t.open).reduce((p, t) => p + t.side * t.qty, 0), avgPrice: r.trades.find((t) => t.open)?.price ?? 0, equity: r.capital + r.all.net + r.open, openPnl: r.open, netPnl: r.all.net, grossProfit: r.all.gross, grossLoss: r.all.lost, wins: r.all.won, losses: r.all.lostTrades, even: r.all.trades - r.all.won - r.all.lostTrades, maxDrawdown: r.drawdown, maxRunup: r.runup, initialCapital: r.capital } } : {}) }; },
    };
  }
}
