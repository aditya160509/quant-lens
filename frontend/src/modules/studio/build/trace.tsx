"use client";

import { createContext, useContext, useEffect, useMemo, useState, useSyncExternalStore } from "react";
import { studio } from "../api";

/** Every operand and condition of the rules, bar by bar on the preview name (EX-135): the board shows what each one was on the bar under the chart's crosshair. */
export type Trace = { symbol: string; dates: string[]; values: Record<string, (number | null)[]>; errors: Record<string, string> };

export function useTrace(spec: { params: unknown }, symbol: string, years: number, expressions: string[], on: boolean): Trace | null {
  const [trace, setTrace] = useState<Trace | null>(null);
  const key = JSON.stringify([symbol, years, spec.params, expressions]);
  useEffect(() => {
    if (!on || !expressions.length || !symbol.trim()) return void setTrace(null);
    const ac = new AbortController();
    const t = setTimeout(() => void studio<Trace>("POST", "/build/trace", { spec: { params: spec.params }, symbol, years, expressions }, ac.signal).then(setTrace, () => undefined), 400);
    return () => { clearTimeout(t); ac.abort(); };
  }, [key, on]); // eslint-disable-line react-hooks/exhaustive-deps -- key holds every input
  return trace;
}

let cursor = "";
const listen = (f: () => void) => { const on = (e: Event) => { cursor = (e as CustomEvent<string>).detail; f(); }; window.addEventListener("studio:cursor-date", on); return () => window.removeEventListener("studio:cursor-date", on); };
/** The date under the chart's crosshair, "" when it is off the chart. */
export const useCursorDate = () => useSyncExternalStore(listen, () => cursor, () => "");

/** The trace in use and the bar a replay is paused on. */
export const TraceContext = createContext<{ trace: Trace | null; paused: string | null }>({ trace: null, paused: null });

/** An expression's value on the bar being looked at: the crosshair, else the paused bar, else the last one. */
export function useValue(expression: string): { value: number | null | undefined; date: string } {
  const { trace, paused } = useContext(TraceContext), at = useCursorDate() || paused;
  const dates = trace?.dates;
  const i = useMemo(() => { if (!dates) return -1; if (!at) return dates.length - 1; let lo = 0, hi = dates.length; while (lo < hi) { const m = (lo + hi) >> 1; if (dates[m]! <= at) lo = m + 1; else hi = m; } return lo - 1; }, [dates, at]);
  return { value: trace?.values[expression.trim()]?.[i], date: dates?.[i] ?? "" };
}

const big = new Intl.NumberFormat("en-US", { notation: "compact", maximumFractionDigits: 2 });
/** The operand's number on that bar; nothing for a plain number. */
export function Value({ of }: { of: string }) {
  const { value: v, date } = useValue(of);
  if (v === undefined || v === null || (of.trim() && Number.isFinite(Number(of)))) return null;
  return <output className="tr-val" title={`${of} on ${date}`}>{Math.abs(v) >= 1e4 ? big.format(v) : v.toFixed(Math.abs(v) < 1 ? 3 : 2).replace("-", "−")}</output>;
}

/** Filled when the condition held on that bar. With `onToggle` it is also the condition's on/off switch. */
export function Truth({ of, on = true, onToggle }: { of: string; on?: boolean; onToggle?: () => void }) {
  const { value, date } = useValue(of), state = !on ? "off" : value == null ? "none" : value > 0 ? "true" : "false";
  const says = { off: "Switched off", none: "No value yet", true: `True on ${date}`, false: `False on ${date}` }[state];
  return onToggle
    ? <button type="button" className="tr-dot" data-state={state} aria-pressed={on} aria-label={on ? "Switch off" : "Switch on"} title={on ? `${says}. Click to switch off` : "Click to switch on"} onClick={onToggle} />
    : <i className="tr-dot" data-state={state} role="img" aria-label={says} title={says} />;
}
