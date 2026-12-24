import toast from "react-hot-toast";
import type { FeatureResult } from "@/modules/research/types";
import { studio } from "../../api";

export type Space = Record<string, { on?: boolean; min?: number; max?: number; step?: number; log?: boolean; /** Typed instead of a range: 5..50:5, 10..200:20% or 10, 20, 50. */ values?: string }>;
/** Fired with new ranges when a region of the map becomes the next search. */
export const SWEEP_SPACE = "studio:sweep-space";

export type Cell = Record<string, number | string | boolean | null>;
type Plateau = { status: string; reason?: string; centre?: Record<string, number>; region?: Record<string, [number, number]>; centre_score?: number; best?: Record<string, number>; best_score?: number; best_neighbourhood?: number };
export type SweepMeta = {
  plateau: Plateau; parameters: string[]; ranges: Record<string, [number, number, number | null]>; objective: string; objective_label: string; strategy?: { id: string | null; version: number | null; name?: string }; stability: { radius: number; cells: number; within_20pct: number } | null;
  curve_dates?: string[]; /** key: [label, unit, more is better] */ statistics?: Record<string, [string, "pct" | "num" | "int", boolean]>; choice?: { years?: number[] }; run_hash?: string; spec?: { params?: Record<string, { value: number }> };
  spread_labels: string[]; cells: number; cached: number; seconds: number; cores: number; hurdle: number | null; dropped: number; stopped_early: string | null; unseen_from: string | null; method: string; excluded: Record<string, number>;
  trial_cost?: { raw: number; effective: number }; forward: { status: string; reason?: string; wfe?: number | null; oos_sharpe?: number; profitable?: number }; run?: { id?: string; payload?: Record<string, unknown> };
};
export const metaOf = (r: FeatureResult) => r.meta as unknown as SweepMeta;
export const cellsOf = (r: FeatureResult) => (r.tables.cells ?? []) as Cell[];
export const paramsOf = (r: FeatureResult, c: Cell | Record<string, number>) => Object.fromEntries(metaOf(r).parameters.map((n) => [n, Number(c[n])]));

type Kind = "num" | "pct" | "int";
/** Statistics worked out for the page itself, and the labels of runs from before the server sent its own. */
export const STATS: [string, string, Kind][] = [["score", "Objective", "num"], ["sharpe", "Sharpe", "num"], ["unseen_sharpe", "Unseen Sharpe", "num"], ["cagr", "CAGR", "pct"], ["total_return", "Total return", "pct"], ["unseen_return", "Unseen return", "pct"], ["max_drawdown", "Max drawdown", "pct"],
  ["unseen_drawdown", "Unseen drawdown", "pct"], ["profit_factor", "Profit factor", "num"], ["win_rate", "Win rate", "pct"], ["trades", "Trades", "int"], ["neighbourhood", "Neighbours", "num"]];
/** Label, unit and direction of a statistic; the objective takes the unit of the statistic it is. */
export function statOf(key: string, r: FeatureResult): { label: string; kind: Kind; sign: 1 | -1 } {
  const m = metaOf(r), sent = m.statistics?.[key], ours = STATS.find(([k]) => k === key), goal = m.statistics?.[m.objective] ?? STATS.find(([k]) => k === m.objective);
  if (key === "score" || key === "neighbourhood") return { label: key === "score" ? m.objective_label : ours![1], kind: goal?.[1] ? (goal.find((x) => x === "pct" || x === "int") as Kind | undefined) ?? "num" : "num", sign: 1 };
  return { label: sent?.[0] ?? ours?.[1] ?? key, kind: sent?.[1] ?? ours?.[2] ?? "num", sign: sent?.[2] === false ? -1 : 1 };
}
export const labelOf = (key: string, r: FeatureResult) => statOf(key, r).label;
/** A rounded zero has no sign. */
const zero = (s: string) => (/^-0\.?0*$/.test(s) ? s.slice(1) : s);
/** 1 when more is better, -1 when less is. */
export const signOf = (key: string, r: FeatureResult) => statOf(key, r).sign;
export const fmt = (key: string, r: FeatureResult) => { const { kind } = statOf(key, r); return (v: number) => (kind === "pct" ? `${zero((v * 100).toFixed(1))}%` : kind === "int" ? Math.round(v).toLocaleString("en-US")   : zero(v.toFixed(2))); };

/** Statistics this sweep has numbers for. The objective stands in for the statistic it is, so nothing is offered twice. */
export const statsOf = (r: FeatureResult) => indexOf(r).stats;
const GROUPS: [string, string[]][] = [["Return for risk", ["score", "sharpe", "low_sharpe", "sortino", "calmar", "ulcer_return", "recovery", "recent_sharpe", "sharpe_without_best", "information", "neighbourhood"]], ["Unseen", ["unseen_sharpe", "unseen_return", "unseen_drawdown"]], ["Return", ["cagr", "total_return", "return_on_time", "excess", "alpha"]],
  ["Risk", ["max_drawdown", "tail_loss", "annual_vol", "ulcer", "under_water", "exposure", "beta"]], ["Steadiness", ["worst_year", "middle_year", "worst_year_sharpe", "worst_fifth", "good_months", "straightness"]], ["Trades", ["trades", "win_rate", "profit_factor", "cautious_factor", "quality", "expectancy", "trades_a_year", "losing_streak", "holding"]]];
/** The same statistics under headings, for a picker; one nobody has filed yet still shows. */
export function groupedStats(r: FeatureResult): [string, string[]][] {
  const has = statsOf(r), filed = new Set(GROUPS.flatMap(([, k]) => k));
  return [...GROUPS.map(([g, k]) => [g, k.filter((x) => has.includes(x))] as [string, string[]]), ["Other", has.filter((k) => !filed.has(k))] as [string, string[]]].filter(([, k]) => k.length);
}
const SHARPES = ["sharpe", "unseen_sharpe", "low_sharpe", "sharpe_without_best", "worst_year_sharpe"], FALLS = ["max_drawdown", "unseen_drawdown"];
/** Statistics that can be taken away from this one and still mean something, the unseen one first. Returns are left out: the searched and unseen parts are not equally long. */
export function minusOf(key: string, r: FeatureResult) {
  const { objective } = metaOf(r), scale = [SHARPES, FALLS].map((g) => (g.includes(objective) ? ["score", "neighbourhood", ...g] : g)), group = scale.find((g) => g.includes(key)) ?? (key === "score" || key === "neighbourhood" ? ["score", "neighbourhood"] : []);
  return group.filter((k) => k !== key && statsOf(r).includes(k)).sort((a, b) => Number(b.startsWith("unseen")) - Number(a.startsWith("unseen")));
}
export const paramText = (p: Record<string, number>) => Object.entries(p).map(([k, v]) => `${k} ${Number(v.toFixed(4))}`).join(", ");

type Index = { stats: string[]; cells: Map<number, Cell>; curves: Map<number, number[]> };
const statKeys = (r: FeatureResult) => [...new Set([...STATS.map(([k]) => k), ...Object.keys(metaOf(r).statistics ?? {})])].filter((k) => k !== metaOf(r).objective && cellsOf(r).some((c) => typeof c[k] === "number"));
const indexes = new WeakMap<object, Index>();
/** Settings and their equity lines by trial number, built once per result. */
export function indexOf(r: FeatureResult): Index {
  let i = indexes.get(r);
  if (!i) indexes.set(r, i = { stats: statKeys(r), cells: new Map(cellsOf(r).map((c) => [c.trial as number, c])), curves: new Map(((r.charts.curves ?? []) as unknown as { trial: number; v: number[] }[]).map((c) => [c.trial, c.v])) });
  return i;
}
/** The trial with exactly these values, if the search tried them. */
export const trialOf = (r: FeatureResult, params?: Record<string, number>) => (params ? (cellsOf(r).find((c) => metaOf(r).parameters.every((n) => c[n] === params[n]))?.trial as number | undefined) : undefined);
/** The setting the answer names: the middle of the plateau, or the best one when there is none. */
export const chosenOf = (r: FeatureResult) => trialOf(r, metaOf(r).plateau.centre ?? metaOf(r).plateau.best);
/** The values the strategy had when the sweep started. */
export const presentOf = (r: FeatureResult) => { const p = metaOf(r).spec?.params; return p ? trialOf(r, Object.fromEntries(Object.entries(p).map(([k, v]) => [k, v.value]))) : undefined; };


/** Runs a full backtest of one setting and returns its page. */
export async function backtest(r: FeatureResult, params: Record<string, number>): Promise<string> {
  const { space: _s, method: _m, objective: _o, max_cells: _c, unseen: _u, ...base } = metaOf(r).run?.payload ?? {};
  return `/studio/backtest?run=${(await studio<{ job_id: string }>("POST", "/feature/st01/jobs", { payload: { ...base, params } })).job_id}`;
}

/** Writes one setting into the strategy as a new version. */
export async function save(r: FeatureResult, params: Record<string, number>): Promise<void> {
  const id = metaOf(r).strategy?.id;
  if (!id) return;
  try {
    const s = await studio<{ spec: { params: Record<string, { value: number }> } }>("GET", `/strategies/${id}`);
    const next = { ...s.spec.params, ...Object.fromEntries(Object.entries(params).map(([k, value]) => [k, { ...s.spec.params[k], value }])) };
    toast.success(`Saved as version ${(await studio<{ latest: number }>("PUT", `/strategies/${id}`, { spec: { ...s.spec, params: next } })).latest}`);
  } catch (e) { toast.error((e as Error).message); }
}
