import { isNum } from "@/modules/research/format";
import type { ViewProps } from "@/modules/research/outputs/types";
import type { FeatureResult } from "@/modules/research/types";

export type Status = "pass" | "warn" | "fail" | "skipped";
export type Test = { test: string; name: string; question: string; decides: boolean; status: Status; value: number | null; good: number; warn: number; up: boolean; unit: string; threshold: string; finding: string; reason: string; low?: number; high?: number; above?: number };
export type State = "yes" | "maybe" | "no" | "none";
export type Reason = { test: string; finding: string; status: Status };
export type VMeta = {
  grade: { grade: string; reason: string; cap: string | null; for?: Reason[]; against?: Reason[]; questions: Record<string, { question: string; state: State; passed: number; of: number; why: string }> };
  tiles: Test[]; what_would_change: string[]; profile: string; seed: number; few_trades: boolean; period: [string, string]; cost_breakeven: number | null; pbo?: number | null; options?: Record<string, Record<string, unknown>>; took?: Record<string, number>; policy?: { options?: Record<string, Record<string, unknown>> };
  strategy?: { id: string | null; version: number | null; name: string; hypothesis?: string }; run?: { id: string; payload: Record<string, unknown> };
  edge: { beta: number; skill_sharpe: number; skill_year: number; market_year: number; total_year: number; t: number; p: number };
  expect: { tested: number; skill: number; after_tries: number | null; typical_loss: number };
  alarm: { day: number; low: number; middle: number; high: number }[];
  noise?: { runs: number; profitable: number; half_sharpe: number; level: number }; redrawn?: { runs: number; profitable: number }; random?: { real: number; middle: number; beats: number }; luck?: Record<string, number | null>; best_setting?: number;
  costs?: { a_year: number; break_even: number | null; tested_to: number }; pair?: { x: string; y: string; names: string[] }; cpcv?: { splits: number; paths: number; median: number; share_positive: number } | null; exits?: { was: number; paid: number }; metrics: { sharpe: number; trades: number }; total_return: number;
  power?: { years: number; trades: number; years_for_80pct: Record<string, number>; false_positive: number | null; years_needed?: number }; survivors?: { ended: number; expected: number };
  fading: { first: number; second: number; p: number; years: { year: number; skill: number }[] } | null; matrix?: { passed: number; of: number };
  fewer_wins?: { rows: { win_rate: number; median: number; p5: number }[]; win_rate: number; break_even: number } | null;
  holdout: { status: string; from: string | null; looks: { actor: string; at: number; version: number | null; asked?: string }[]; sharpe?: number; dev_sharpe?: number; return?: number; skill?: number; held?: boolean };
};
export const vmeta = (r: FeatureResult) => r.meta as unknown as VMeta;
export const testOf = (r: FeatureResult, key: string) => vmeta(r).tiles.find((t) => t.test === key);
export const f2 = (v: number | null | undefined) => (typeof v === "number" && Number.isFinite(v) ? v.toFixed(2) : "–");
/** A test's number in its own unit. */
export const shown = (t: Pick<Test, "unit">, v: number | null) => (v === null ? "–" : t.unit === "pct" ? `${Math.round(v * 100)}%` : t.unit === "p" ? `p ${v < 0.01 ? v.toFixed(3) : v.toFixed(2)}` : t.unit === "x" ? `${Number(v.toFixed(1))}×` : t.unit === "int" ? Math.round(v).toLocaleString("en-US") : t.unit === "bool" ? (v ? "Yes" : "No") : v.toFixed(2));
export type Row = ViewProps["rows"][number];
/** The finite numbers of one column. */
export const nums = (rows: Record<string, unknown>[] | undefined, key: string) => (rows ?? []).map((r) => r[key]).filter(isNum);
export const tab = (r: FeatureResult, key: string) => (r.tables[key] ?? []) as Row[];

/** The run's own setup with the version that was validated, so a later edit to the strategy cannot change what is asked about. */
export const payloadOf = (r: FeatureResult): Record<string, unknown> => { const m = vmeta(r), p = m.run?.payload ?? {}; return { ...p, show_holdout: false, ...(p.spec || !m.strategy?.version ? {} : { version: m.strategy.version }) }; };
export const whole = (v: number) => Math.round(v).toLocaleString("en-US");
export type Work<T> = { status: string; progress: number | null; message: string | null; result: T | null; error: string | null };
