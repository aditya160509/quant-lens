"use client";

import { useQuery } from "@tanstack/react-query";
import { isNum } from "@/modules/research/format";
import { studio } from "../api";

export type Kept = { job_id: string; setting: Record<string, number>; rule: string; goal: string; score: number | null; unseen_sharpe: number | null; tries: number; at: number };
const NONE: Record<string, Kept> = {};
/** Version number: the sweep its setting was taken from, and why. */
export const useChosen = (id?: string | null) => useQuery({ queryKey: ["studio", "chosen", id], enabled: !!id, staleTime: 15_000, queryFn: () => studio<Record<string, Kept>>("GET", `/strategies/${id}/chosen`) }).data ?? NONE;

export function WhyKept({ note }: { note?: Kept }) {
  if (!note) return null;
  return <small className="bd-why num">{note.rule}, {note.goal} {isNum(note.score) ? note.score.toFixed(2) : "–"}{isNum(note.unseen_sharpe) ? `, unseen Sharpe ${note.unseen_sharpe.toFixed(2)}` : ""}, {note.tries.toLocaleString()} tried</small>;
}
