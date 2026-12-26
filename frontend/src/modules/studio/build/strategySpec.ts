import toast from "react-hot-toast";
import { studio, type Ledger } from "../api";
import type { Tree } from "./TreeEditor";

/** The strategy document Build edits, and the user's defaults for new ones. */
export type Values = Record<string, number | boolean>;
export type Param = { value: number; min?: number | null; max?: number | null; step?: number | null; log?: boolean };
export type Spec = {
  name: string; entry_long: string; exit_long: string; entry_short: string; exit_short: string; score: string; market_filter: string; scale_in: string; max_entries?: number; defensive?: string;
  params: Record<string, Param>;
  tree?: Tree | null; exits: Values; risk?: Values; frequency?: string; sizing: { mode: string; value: number; max_positions: number };
  limits: Record<string, number | null>; code: string; hypothesis: string; regime_claim: string; notes: string; [k: string]: unknown;
};
export type Version = { version: number; hash: string; actor: string; created: number };
export type RunSum = { headline?: string; total_return?: number; sharpe?: number | null; trades?: number };
export type Loaded = { id: string; name: string; version: number; latest: number; spec: Spec; draft: Spec | null; versions: Version[]; trials: Ledger; runs_by_version: Record<string, RunSum>; regime_written_after: boolean };

export const BLANK: Spec = {
  name: "Untitled", entry_long: "", exit_long: "", entry_short: "", exit_short: "", score: "", market_filter: "", scale_in: "", params: {},
  exits: { stop: 0, stop_atr: 0, target: 0, trail: 0, time_stop: 0, breakeven: 0, scale_at: 0, scale_frac: 0 },
  sizing: { mode: "equal", value: 0, max_positions: 10 },
  limits: { max_drawdown: 0.25, max_drawdown_months: null, min_trades: 30, min_years: null, max_beta: null, max_cost_share: null, min_start_pass: null },
  code: "", hypothesis: "", regime_claim: "", notes: "",
};
export const ROLES: [string, string][] = [["entry_long", "Enter long"], ["exit_long", "Exit long"], ["entry_short", "Enter short"], ["exit_short", "Exit short"], ["score", "Rank by"], ["market_filter", "Trade only when"], ["scale_in", "Add to it when"]];
export const OPTIONAL_ROLES = ROLES.filter(([r]) => r !== "entry_long" && r !== "exit_long");
export type Defaults = { keymap?: "vim" | "emacs"; ui: "simple" | "dev"; mode: "blocks" | "formula" | "english"; exits: Values; sizing: Spec["sizing"]; auto?: boolean; palette: string[]; keys: Record<string, string>; wrap: boolean; hints?: boolean; rulers: number; ligatures: boolean; minimap: boolean; lens: boolean; family: string; cursor: string; whitespace: boolean; numbers: string; tab: number };
export type Profile = { name: string; defaults: Partial<Defaults>; layouts?: unknown; keys?: Record<string, string> };
/** What a profile captures besides the Build defaults: theme, appearance, run configurations, layouts, editor font. */
export const PROFILE_KEYS = ["ws-theme", "ws-prefs", "studio:runconfigs", "studio:dev:workspaces", "studio:dev:font", "studio:dev:chartafterrun", "studio:chart:watch", "studio:chart:view"];
export const writeDefaults = (settings: Partial<Defaults>) => { const d = { ...settings, groups: (readDefaults() as { groups?: unknown }).groups }; // saved rule groups are content, not a setting to reset
  try { localStorage.setItem("studio:build:defaults", JSON.stringify(d)); localStorage.removeItem("studio:build:ui"); } catch { /* blocked */ } void studio("PUT", "/build/prefs/settings", d).catch(() => undefined); };
export const readDefaults = (): Partial<Defaults> => { try { return JSON.parse(localStorage.getItem("studio:build:defaults") ?? "{}") as Partial<Defaults>; } catch { return {}; } };
export const fail = (e: unknown) => toast.error(e instanceof Error ? e.message : "Failed");
