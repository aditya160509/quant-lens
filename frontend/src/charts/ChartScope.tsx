"use client";

import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import { parseDate } from "./core";
import type { Drawn, Look } from "./look";

export type ChartEvent = { date: string; label: string; kind?: string };
type Scope = { range: [number, number] | null; setRange: (range: [number, number] | null) => void; linked: boolean; setLinked: (linked: boolean) => void; events: ChartEvent[];
  /** Names, dates or runs the reader picked on one chart; every chart that holds them lights them up. */
  picked: string[]; pick: (label: string | null, add?: boolean) => void };
const Context = createContext<Scope | null>(null);

/** A result owns its annotations and zoom; changing runs remounts this provider. */
export function ChartScope({ events: raw, children }: { events?: unknown; children: ReactNode }) {
  const [range, setRange] = useState<[number, number] | null>(null);
  const [linked, setLinked] = useState(true);
  const [picked, setPicked] = useState<string[]>([]);
  const pick = useCallback((label: string | null, add = false) => setPicked((now) => (label === null ? [] : now.includes(label) ? now.filter((x) => x !== label) : add ? [...now, label] : [label])), []);
  const events = useMemo(() => Array.isArray(raw) ? raw.flatMap((event) => {
    if (!event || typeof event !== "object" || typeof event.label !== "string") return [];
    const t = parseDate(event.date);
    return t === null ? [] : [{ date: new Date(t).toISOString(), label: event.label, ...(typeof event.kind === "string" ? { kind: event.kind } : {}) }];
  }) : [], [raw]);
  const value = useMemo(() => ({ range, setRange, linked, setLinked, events, picked, pick }), [range, linked, events, picked, pick]);
  useEffect(() => { if (!picked.length) return; const off = (e: KeyboardEvent) => { if (e.key === "Escape") setPicked([]); }; window.addEventListener("keydown", off); return () => window.removeEventListener("keydown", off); }, [picked.length]);
  return <Context.Provider value={value}>{children}</Context.Provider>;
}
export const useChartScope = () => useContext(Context);

/** What to light up on a chart with these labels: null when nothing on it was picked, so an unrelated chart stays as it was. */
export function usePicked(labels: (string | undefined)[]): { lit: Set<string> | null; pick: ((label: string, add?: boolean) => void) | undefined } {
  const scope = useContext(Context), key = scope?.picked.join("\u0000") ?? "";
  const lit = useMemo(() => { if (!key) return null; const on = new Set(key.split("\u0000")); return labels.some((l) => l !== undefined && on.has(l)) ? on : null; }, [key, labels]);
  return { lit, pick: scope?.pick };
}

/** What one card asks of the charts inside it, and whether it holds a chart over time that can follow. */
type Card = { log?: boolean; look?: Look; seen?: (lines: Drawn[], format: (v: number) => string) => void };
export const CardCharts = createContext<Card>({});
