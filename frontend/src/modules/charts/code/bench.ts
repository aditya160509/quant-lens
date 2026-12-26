import type { Answer, Job } from "@/pine/job";
import { runJob } from "@/pine/client";
import { studio } from "@/modules/studio/api";
import { about, forScripts, getBars } from "../api";
import { parse } from "../bricks";
import { desk } from "../desk";
import { answers, fetches, runPython } from "../engine";
import { ours } from "../provider";
import { onChart } from "../scripts";

/** Runs of a script away from the chart, on the same bars the chart shows it: to debug it, to time it, to try other settings and other symbols. */

type Values = Record<string, string | number | boolean>;
export const handle = (on?: string) => onChart().find((h) => h.id === on);
/** The copy of this very script on the chart, if there is one. */
export const onChartAs = (source: string) => onChart().find((h) => h.source === source)?.id;
export async function job(source: string, on?: string, at?: { symbol?: string; tf?: string }): Promise<Job> {
  const cell = desk().ws!.active, symbol = at?.symbol ?? parse(cell.symbol).name, tf = at?.tf ?? ours(cell.timeframe), h = handle(on), session = cell.session === "all" ? "extended" : cell.session;
  const [bars, facts] = await Promise.all([getBars(symbol, tf, { session, adjusted: !parse(cell.symbol).raw, limit: 5000 }), about(symbol)]);
  return { source, bars, tf, symbol: forScripts(facts), session, forming: true, inputs: Object.fromEntries(Object.entries(h?.inputValues() ?? {}).filter(([k]) => !k.startsWith("~"))) as Values, props: h?.props.length ? (h.propValues() as Values) : {}, series: {}, figures: {}, libraries: {} };
}
/** The answer the chart holds for a script, or a run of its own when it is not on the chart. */
export const held = (on?: string): Answer | null => (on ? answers.get(on)?.answer ?? null : null);
export const run = (j: Job, lang?: "python") => (lang ? runPython(j) : runJob(j, fetches));

export type Goal = "net" | "factor" | "sharpe" | "sortino" | "share" | "drawdown" | "average" | "return_dd";
export const GOALS: [Goal, string][] = [["net", "Net profit"], ["return_dd", "Profit over drawdown"], ["sharpe", "Sharpe"], ["sortino", "Sortino"], ["factor", "Profit factor"], ["share", "Winning trades"], ["average", "Average trade"], ["drawdown", "Smallest drawdown"]];
export type Tried = { values: Values; net: number; share: number | null; factor: number | null; sharpe: number | null; sortino: number | null; drawdown: number; average: number | null; return_dd: number | null; trades: number; later?: number };
export const score = (t: Tried, g: Goal) => (g === "drawdown" ? -t.drawdown : t[g] ?? -Infinity);
const read = (a: Answer, values: Values): Tried | null => { if (a.ok !== true || !a.report) return null; const r = a.report, net = r.all.netShare + r.open / r.capital; return { values, net, share: r.all.share, factor: r.all.factor, sharpe: r.sharpe, sortino: r.sortino, drawdown: r.drawdownShare, average: r.all.averageShare, return_dd: r.drawdownShare ? net / r.drawdownShare : null, trades: r.all.trades }; };
/** Every mix of the ranges given. With a share kept aside, each is chosen on the first part and shown on the rest, which the choice never saw. */
export async function optimise(source: string, on: string | undefined, ranges: { key: string; from: number; to: number; step: number }[], aside: number, tell: (done: number, of: number, best: Tried[]) => void, stop: { on: boolean }, goal: Goal): Promise<Tried[]> {
  const base = await job(source, on), lists = ranges.map((r) => { const out: number[] = []; for (let v = r.from; v <= r.to + r.step * 1e-6 && out.length < 400; v += r.step) out.push(Number(v.toFixed(8))); return out; }), all = lists.reduce<number[][]>((p, l) => p.flatMap((x) => l.map((v) => [...x, v])), [[]]).slice(0, 5000), out: Tried[] = []; let i = 0, last = 0; const cut = aside ? base.bars[Math.floor(base.bars.length * (1 - aside / 100))]!.time : undefined;
  const lane = async () => { while (i < all.length && !stop.on) { const v = all[i++]!, values = Object.fromEntries(ranges.map((r, k) => [r.key, v[k]!])), j = { ...base, quiet: true, inputs: { ...base.inputs, ...values } }, a = read(await run(cut ? { ...j, to: cut - 1 } : j), values); if (a) { if (cut) { const b = read(await run({ ...j, from: cut }), values); a.later = b?.net; } out.push(a); } if (Date.now() - last > 200) { last = Date.now(); tell(out.length, all.length, [...out].sort((x, y) => score(y, goal) - score(x, goal))); } } };
  await Promise.all(Array.from({ length: 4 }, lane)); const best = out.sort((x, y) => score(y, goal) - score(x, goal)); tell(out.length, all.length, best); return best;
}
export type Seen = { symbol: string; error?: string; values: Record<string, number | null>; hits: string[]; net?: number; trades?: number };
/** One script over many symbols: the last value of each line, which of its conditions hold now, and what a strategy made. */
export async function across(source: string, on: string | undefined, symbols: string[], tf: string, tell: (rows: Seen[]) => void, stop: { on: boolean }, lang?: "python") {
  const rows: Seen[] = []; let i = 0; const lane = async () => { while (i < symbols.length && !stop.on) { const symbol = symbols[i++]!; try { const j = await job(source, on, { symbol, tf }), a = await run(j, lang); if (a.ok === true) { const n = j.bars.length - 1; rows.push({ symbol, values: Object.fromEntries(a.drawn.series.filter((s) => s.points && s.visible !== false && !String(s.title).endsWith(" joined")).map((s) => [String(s.title), (s.points as { value: number | null }[])[n]?.value ?? null])), hits: a.offers.filter((o) => o.hits.includes(n)).map((o) => o.title), net: a.report ? a.report.all.netShare + a.report.open / a.report.capital : undefined, trades: a.report?.all.trades }); } else rows.push({ symbol, error: a.ok === false ? a.error?.message : "", values: {}, hits: [] }); } catch (e) { rows.push({ symbol, error: (e as Error).message, values: {}, hits: [] }); } tell([...rows]); } }; await Promise.all([lane(), lane(), lane()]);
}

/** A strategy as the days on which it was long, short or flat, each a signal on the day before it was filled, saved as a Studio strategy that Backtest and Validate can test. How much it traded is not sent: that is set there. */
export async function send(source: string, on: string | undefined, name: string): Promise<string> {
  const j = await job(source, on); if (!/^\d*D$/.test(j.tf)) throw new Error("Backtest works on days. Put the chart on one day first"); const a = await run(j); if (a.ok !== true) throw new Error(a.ok === false ? a.error?.message ?? "The script stopped" : ""); if (!a.report?.trades.length) throw new Error("This strategy made no trades");
  const turns = new Map<number, number>(); let held = 0; const moves = a.report.trades.flatMap((t) => [{ i: t.bar, q: t.side * t.qty }, ...(t.exitBar !== undefined && !t.open ? [{ i: t.exitBar, q: -t.side * t.qty }] : [])]).sort((x, y) => x.i - y.i); for (let k = 0; k < moves.length; ) { const i = moves[k]!.i; while (k < moves.length && moves[k]!.i === i) held += moves[k++]!.q; turns.set(i, Math.abs(held) < 1e-9 ? 0 : Math.sign(held)); }
  let was = 0; const rows = [...turns].flatMap(([i, s]) => { if (s === was || i < 1) return []; was = s; return [`${new Date(j.bars[i - 1]!.time).toISOString().slice(0, 10)},${j.symbol.ticker},${s}`]; }); const r = await studio<{ ok: boolean; findings: { severity: string; message: string }[]; saved: { id: string } | null }>("POST", "/strategies/import/signals?save=true", { csv: ["date,symbol,signal", ...rows].join("\n"), name }); if (!r.saved) throw new Error(r.findings.find((f) => f.severity === "error")?.message ?? "It could not be saved"); return r.saved.id;
}
