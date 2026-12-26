import type { Block } from "@/kit/Diff";

export type Status = "idle" | "working" | "waiting";
export type Mode = "ask" | "plan" | "do";
export type Freedom = "ask" | "edits" | "safe" | "all";
export type Nums = Record<string, number | null>;
export type Proof = { before?: Nums; after?: Nums; job?: string; base_job?: string; grade?: string };
export type Goal = { metric: string; op: "above" | "below"; value: number; turns: number; met?: boolean; seen?: (number | null)[] };
export type Card = { id: string; title: string; strategy: string; project: string | null; agent: string; role: string; mode: Mode; status: Status; settled: number | null; until: number | null; group: string | null; pinned?: boolean; proof: Proof | null; tries: number; usage: { in: number; out: number; cost: number }; goal: Goal | null; updated: number; changed: boolean; waits: boolean; saved?: number | null };
export type Thread = Omit<Card, "waits"> & { freedom: Freedom; model: string; rules: Record<string, string>; queue: { id: string; text: string }[]; plan?: string; asking?: number | null; error?: string | null; limits: { tries: number; minutes: number }; turn: number; blind: boolean; version: number; used?: string };
export type Happened = { id: number; turn: number; at: number; kind: "user" | "text" | "step" | "plan" | "question" | "approval" | "point" | "result" | "note"; text?: string; own?: boolean; tool?: string; label?: string; state?: string; said?: string; seconds?: number; job?: string; need?: string; args?: Record<string, string>; diff?: { old: string; new: string; blocks: Block[] } | null; options?: string[]; before?: Nums; after?: Nums; base_job?: string; grade?: string; tries?: number; cutoff?: string; good?: boolean; bad?: boolean };
export type Overview = { off: boolean; threads: Card[]; agents: { id: string; name: string; here: boolean }[]; roles: Record<string, { name: string; text: string }>; own_roles: string[]; cutoff: Record<string, string> };
export type Changed = { files: { path: string; old: string; new: string; blocks: Block[] }[]; moved: boolean; version: number };
export const MODE: Record<Mode, string> = { ask: "Ask", plan: "Plan first", do: "Do it" };
export const FREE: Record<Freedom, [string, string]> = { ask: ["Ask for all", "Every change and run waits for you"], edits: ["Edit freely", "Runs wait for you"], safe: ["Edit and test freely", "Searches and hold-out questions wait for you"], all: ["All", "Nothing waits, the walls stay"] };
export const STATS: [string, string, (v: number) => string, boolean][] = [["total_return", "Return", (v) => `${(v * 100).toFixed(0)}%`, true], ["sharpe", "Sharpe", (v) => v.toFixed(2), true], ["max_drawdown", "Worst fall", (v) => `${(v * 100).toFixed(0)}%`, true], ["trades", "Trades", (v) => v.toLocaleString("en-US"), true], ["win_rate", "Winners", (v) => `${(v * 100).toFixed(0)}%`, true]];
/** Where a thread stands, in the order a person should look. */
export const place = (c: Card) => (c.settled ? "Settled" : c.until && c.until * 1000 > Date.now() ? "Later" : c.waits ? "Needs you" : c.status !== "idle" ? "Working" : c.changed ? "Ready to look at" : "Idle");
export const PLACES = ["Needs you", "Working", "Ready to look at", "Idle", "Later", "Settled"];
export const ago = (t: number) => { const s = Date.now() / 1000 - t; return s < 60 ? "now" : s < 3600 ? `${Math.floor(s / 60)}m` : s < 86400 ? `${Math.floor(s / 3600)}h` : `${Math.floor(s / 86400)}d`; };
