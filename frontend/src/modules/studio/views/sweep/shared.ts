import toast from "react-hot-toast";
import type { FeatureResult } from "@/modules/research/types";
import { studio } from "../../api";

export type Space = Record<string, { on?: boolean; min?: number; max?: number; step?: number; log?: boolean }>;
/** Fired with new ranges when a region of the map becomes the next search. */
export const SWEEP_SPACE = "studio:sweep-space";

export type Cell = Record<string, number | string | boolean | null>;
type Plateau = { status: string; reason?: string; centre?: Record<string, number>; region?: Record<string, [number, number]>; centre_score?: number; best?: Record<string, number>; best_score?: number; best_neighbourhood?: number };
export type SweepMeta = {
  plateau: Plateau; parameters: string[]; ranges: Record<string, [number, number, number | null]>; objective: string; objective_label: string; strategy?: { id: string | null; version: number | null; name?: string }; stability: { radius: number; cells: number; within_20pct: number } | null;
  spread_labels: string[]; cells: number; cached: number; seconds: number; cores: number; hurdle: number | null; dropped: number; stopped_early: string | null; unseen_from: string | null; method: string; excluded: Record<string, number>;
  trial_cost?: { raw: number; effective: number }; forward: { status: string; reason?: string; wfe?: number | null; oos_sharpe?: number; profitable?: number }; run?: { payload?: Record<string, unknown> };
};
export const metaOf = (r: FeatureResult) => r.meta as unknown as SweepMeta;
export const cellsOf = (r: FeatureResult) => (r.tables.cells ?? []) as Cell[];
export const paramsOf = (r: FeatureResult, c: Cell | Record<string, number>) => Object.fromEntries(metaOf(r).parameters.map((n) => [n, Number(c[n])]));

export const STATS: [string, string, "num" | "pct" | "int"][] = [["score", "Objective", "num"], ["sharpe", "Sharpe", "num"], ["unseen_sharpe", "Unseen Sharpe", "num"], ["cagr", "CAGR", "pct"], ["total_return", "Total return", "pct"], ["unseen_return", "Unseen return", "pct"], ["max_drawdown", "Max drawdown", "pct"],
  ["profit_factor", "Profit factor", "num"], ["win_rate", "Win rate", "pct"], ["trades", "Trades", "int"], ["neighbourhood", "Neighbours", "num"]];
export const fmt = (key: string) => { const f = STATS.find(([k]) => k === key)?.[2] ?? "num"; return (v: number) => (f === "pct" ? `${(v * 100).toFixed(1)}%` : f === "int" ? Math.round(v).toLocaleString("en-US") : v.toFixed(2)); };
export const labelOf = (key: string, r: FeatureResult) => (key === "score" ? metaOf(r).objective_label : STATS.find(([k]) => k === key)?.[1] ?? key);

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
