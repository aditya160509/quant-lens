import toast from "react-hot-toast";
import type { FeatureResult } from "@/modules/research/types";
import { useRuns } from "@/modules/research/api";
import { studio } from "../../api";
import { STUDIO_BASE } from "../../base";

export type Space = Record<string, { on?: boolean; min?: number; max?: number; step?: number; log?: boolean; /** Typed instead of a range: 5..50:5, 10..200:20% or 10, 20, 50. */ values?: string; /** Which choices of a lever to try. */ picks?: number[] }>;
/** Fired with new ranges when a region of the map becomes the next search. */
export const SWEEP_SPACE = "studio:sweep-space";

export type Cell = Record<string, number | string | boolean | null>;
type Plateau = { status: string; reason?: string; centre?: Record<string, number>; region?: Record<string, [number, number]>; centre_score?: number; best?: Record<string, number>; best_score?: number; best_neighbourhood?: number };
export type SweepMeta = {
  plateau: Plateau; parameters: string[]; ranges: Record<string, [number, number, number | null]>; objective: string; objective_label: string; strategy?: { id: string | null; version: number | null; name?: string }; stability: { radius: number; cells: number; within_20pct: number } | null;
  answer?: { text: string; for: string[]; against: string[] } | null; source?: { program: string; file: string; matches?: boolean }; holdout_from?: string | null; /** seconds in the search alone */ searched?: number;
  curve_dates?: string[]; /** key: [label, unit, more is better] */ statistics?: Record<string, [string, "pct" | "num" | "int", boolean]>; choice?: { years?: number[]; random?: { best: number; ours: number; as_good: number } | null }; run_hash?: string; spec?: { params?: Record<string, { value: number }> };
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
/** Levers whose number stands for a word. */
const WORDS: Record<string, string[]> = { average_kind: ["SMA", "EMA"], entries_on: ["any day", "week start", "month start"], market_filter: ["off", "on"], scale_in: ["off", "on"], score: ["off", "on"], entry_short: ["off", "on"] };
export const valueText = (k: string, v: number) => (WORDS[k] ?? (/^(short_)?rule_\d+$/.test(k) ? ["off", "on"] : []))[v] ?? String(Number(v.toFixed(4)));
export const paramText = (p: Record<string, number>) => Object.entries(p).map(([k, v]) => `${k} ${valueText(k, v)}`).join(", ");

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
  const no = foreign(r); if (no) throw new Error(no);
  const { space: _s, method: _m, objective: _o, max_cells: _c, unseen: _u, ...base } = metaOf(r).run?.payload ?? {};
  return `/studio/backtest?run=${(await studio<{ job_id: string }>("POST", "/feature/st01/jobs", { payload: { strategy_id: metaOf(r).strategy?.id, ...base, params } })).job_id}`;
}

/** A setting whose code stopped with an error: it can be run to see why, and nothing else. */
export const failed = (c: Cell) => String(c.excluded ?? "").startsWith("failed");
/** A file from another program can name parameters this strategy does not have. */
const foreign = (r: FeatureResult) => { const s = metaOf(r).source; return s && !s.matches ? "This file's parameters are not the strategy's" : null; };
/** Writes one setting into the strategy as a new version, and beside it why: the server reads the reason from the stored sweep. */
export async function save(r: FeatureResult, params: Record<string, number>): Promise<void> {
  const m = metaOf(r), id = m.strategy?.id;
  if (!id) return;
  const no = foreign(r); if (no) { toast.error(no); return; }
  try {
    // A setting can hold more than parameters (a stop, the number of positions), so the server writes it into the rules.
    const { spec } = await studio<{ spec: Record<string, unknown> }>("POST", "/optimise/apply", { payload: { strategy_id: id, params } }), { latest } = await studio<{ latest: number }>("PUT", `/strategies/${id}`, { spec });
    toast.success(`Saved as version ${latest}`);
    if (m.run?.id) void studio("POST", `/sweeps/${m.run.id}/chosen`, { params, version: latest }).catch(() => undefined);
  } catch (e) { const why = (e as Error).message; toast.error(/editing session/.test(why) ? "This strategy is open in Build. Close it there, then save again" : why); }
}

/** Starts a sweep from this one's setup with some of it changed, and gives its page. It joins the run list, so its end is announced like any other. */
export async function sweepAgain(r: FeatureResult, change: Record<string, unknown>): Promise<string> {
  const { _actor, ...before } = metaOf(r).run?.payload ?? {}, payload = { ...before, ...change }, job = await studio<{ job_id: string; status: "queued" }>("POST", "/feature/st02/jobs", { payload }); void _actor;
  useRuns.getState().add({ jobId: job.job_id, featureId: "st02", featureName: "Optimise", startedAt: Date.now(), status: job.status, payload });
  return `/studio/optimise?run=${job.job_id}`;
}
/** Whether every setting of the ranges has been tried, so there is nothing to carry on with. */
export const exhausted = (r: FeatureResult) => { const m = metaOf(r), of = Object.values(m.ranges); return of.every(([, , step]) => step) && m.cells >= of.reduce((n, [lo, hi, step]) => n * (Math.floor((hi - lo) / step! + 1e-6) + 1), 1); };
/** One stored sweep, for reading beside another. */
export const loadSweep = async (id: string) => { const j = await studio<{ status: string; result?: FeatureResult }>("GET", `/jobs/${id}`); if (!j.result) throw new Error("That sweep has no result"); return j.result; };

const RESERVED = new Set("and as break by const continue else enum export false for if import in input method not or series simple strategy switch ta math true type var varip while close open high low volume time na".split(" "));
/** The setting as inputs to paste at the top of a Pine script; null when a name cannot be a Pine variable. */
export function pineInputs(params: Record<string, number>, ranges: Record<string, [number, number, number | null]>): string | null {
  const rows = Object.entries(params);
  if (!rows.length || rows.some(([n]) => !/^[A-Za-z_]\w*$/.test(n) || RESERVED.has(n))) return null;
  return rows.map(([n, v]) => {
    const [lo, hi, step] = ranges[n] ?? [], whole = [v, lo, hi, step].every((x) => x == null || Number.isInteger(x)), f = (x: number) => (whole ? String(x) : Number.isInteger(x) ? x.toFixed(1) : String(Number(x.toPrecision(8))));
    return `${n} = input.${whole ? "int" : "float"}(${f(v)}, "${n.replace(/_/g, " ")}"${lo != null && hi != null ? `, minval=${f(Math.min(lo, v))}, maxval=${f(Math.max(hi, v))}` : ""}${step ? `, step=${f(step)}` : ""})`;
  }).join("\n");
}
/** The same sweep from a notebook, with the client this server hands out. */
export function pythonFor(r: FeatureResult): string {
  const m = metaOf(r), { strategy_id, _actor, spec: _spec, from_run: _from, ...setup } = m.run?.payload ?? {}; void _actor; void _spec; void _from;
  const py = (v: unknown): string => (v === null || v === undefined ? "None" : v === true ? "True" : v === false ? "False" : Array.isArray(v) ? `[${v.map(py).join(", ")}]` : typeof v === "object" ? `{${Object.entries(v).map(([k, x]) => `${JSON.stringify(k)}: ${py(x)}`).join(", ")}}` : JSON.stringify(v));
  return [`# ${typeof location === "undefined" ? "" : location.origin}${STUDIO_BASE}/client.py, saved as atlas_studio.py`, "from atlas_studio import Studio", "", `sweep = Studio().sweep(${JSON.stringify(strategy_id ?? m.strategy?.name)}${Object.entries(setup).filter(([, v]) => v !== null && v !== "" && !(Array.isArray(v) && !v.length)).map(([k, v]) => `,\n    ${k}=${py(v)}`).join("")})`, "sweep.settings.head(10)"].join("\n");
}
