"use client";

import * as Popover from "@radix-ui/react-popover";
import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { useMemo, useState, type ReactNode } from "react";
import { isNum, pct } from "@/modules/research/format";
import { studio } from "../../api";
import type { Band } from "./calc";
import { Curve } from "./Curve";
import { rangeFor } from "./Setup";
import "./sweep.css";

export type Param = { value: number; min?: number | null; max?: number | null; step?: number | null };
type Ahead = { parameter: string; now: number; dates: string[]; rows: ({ value: number; v: number[] } & Record<"sharpe" | "cagr" | "max_drawdown" | "profit_factor" | "total_return" | "win_rate" | "trades", number | null>)[] };
const MOST = 41, W = 340, H = 110, f2 = (v: number) => v.toFixed(2);

/** The draft on what Build's preview shows, so the slider and the preview beside it agree. */
export const asPreviewed = (spec: unknown, symbol: string, years: number, strategyId?: string | null) => ({ spec, ...(strategyId ? { strategy_id: strategyId } : {}), symbols: [symbol.trim().toUpperCase()], benchmark: "", years });
/** The values a slider stops at: the parameter's own range, or a sensible one around its value. Long ranges are thinned. */
export function stopsOf(name: string, p: Param): number[] {
  const own = p.min != null && p.max != null && p.max > p.min, { min, max, step } = own ? { min: p.min!, max: p.max!, step: p.step || (p.max! - p.min!) / 20 } : rangeFor(name, p.value);
  const n = Math.floor((max - min) / step + 1e-6), every = Math.ceil((n + 1) / (MOST - 1)), tidy = (v: number) => Number(v.toPrecision(10));
  return [...new Set([...Array.from({ length: Math.floor(n / every) + 1 }, (_, i) => tidy(min + i * every * step)), p.value])].sort((a, b) => a - b);
}

/** One parameter moved by hand: its equity line and its curve, from settings worked out ahead, so nothing waits while the slider moves. */
export function ParamPanel({ payload, params, start, onUse }: { /** As for a backtest: a strategy or a spec, and the settings. */ payload: Record<string, unknown>; params: Record<string, Param>; start: string; onUse?: (name: string, value: number) => void }) {
  const names = Object.keys(params), [name, setName] = useState(start), [at, setAt] = useState<number | null>(null), p = params[name];
  const stops = useMemo(() => stopsOf(name, { ...p }), [name, p.min, p.max, p.step, p.value]); // eslint-disable-line react-hooks/exhaustive-deps
  const q = useQuery({ queryKey: ["studio", "ahead", payload, name, stops], staleTime: 300_000, retry: false, placeholderData: keepPreviousData, queryFn: () => studio<Ahead>("POST", "/sweeps/ahead", { payload, parameter: name, values: stops }) });
  const d = q.data?.parameter === name ? q.data : undefined, rows = d?.rows ?? [], now = Math.max(0, rows.findIndex((r) => r.value === d?.now)), i = Math.min(rows.length - 1, at ?? now), row = rows[i], was = rows[now];
  const band = useMemo<Band[]>(() => rows.filter((r) => r.sharpe !== null).map((r) => ({ value: r.value, label: String(Number(r.value.toPrecision(4))), n: 1, lo: r.sharpe!, q1: r.sharpe!, mid: r.sharpe!, q3: r.sharpe!, hi: r.sharpe!, trades: r.trades })), [d]); // eslint-disable-line react-hooks/exhaustive-deps
  // One scale for every value, so the line moves and the axis does not.
  const [lo, hi] = useMemo(() => rows.reduce(([a, b], r) => [Math.min(a, ...r.v), Math.max(b, ...r.v)], [1, 1]), [d]); // eslint-disable-line react-hooks/exhaustive-deps
  const path = (v: number[]) => v.map((e, k) => `${k ? "L" : "M"}${((k / (v.length - 1)) * W).toFixed(1)},${(H - 2 - ((e - lo) / (hi - lo || 1)) * (H - 4)).toFixed(1)}`).join("");
  const figure = (label: string, k: "total_return" | "sharpe" | "max_drawdown" | "trades", f: (v: number) => string) => { const v = row?.[k], w = was?.[k], gap = isNum(v) && isNum(w) && i !== now ? v - w : null; return <div><dt>{label}</dt><dd className="num">{isNum(v) ? f(v) : "–"}{gap ? <small data-tone={k === "trades" ? undefined : gap > 0 ? "up" : "down"}>{gap > 0 ? "+" : ""}{f(gap)}</small> : null}</dd></div>; };
  return (
    <div className="sw-param" aria-busy={q.isFetching || undefined}>
      <header>{names.length > 1 ? <select className="sw-axis" aria-label="Parameter" value={name} onChange={(e) => { setName(e.target.value); setAt(null); }}>{names.map((n) => <option key={n}>{n}</option>)}</select> : <span>{name}</span>}<b className="num">{row ? Number(row.value.toPrecision(6)) : p.value}</b>
        {onUse && row && i !== now ? <button type="button" className="btn sm" onClick={() => { onUse(name, row.value); setAt(null); }}>Use {Number(row.value.toPrecision(6))}</button> : null}</header>
      {q.error ? <p className="bd-find error" role="alert">{(q.error as Error).message}</p> : !rows.length ? <div className="sw-param-wait" role="status">Working out {stops.length} values</div> : <>
        <input type="range" className="range" autoFocus aria-label={name} min={0} max={rows.length - 1} value={i} aria-valuetext={String(row.value)} style={{ ["--fill" as string]: `${(i / Math.max(1, rows.length - 1)) * 100}%` }} onChange={(e) => setAt(Number(e.target.value))} />
        <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label={`Equity with ${name} at ${row.value}`}>{i !== now ? <path d={path(was.v)} data-was /> : null}<path d={path(row.v)} /></svg>
        <dl>{figure("Return", "total_return", (v) => pct(v, 0))}{figure("Sharpe", "sharpe", f2)}{figure("Max drawdown", "max_drawdown", (v) => pct(v, 1))}{figure("Trades", "trades", (v) => String(Math.round(v)))}</dl>
        {band.length > 1 ? <Curve name="Sharpe" band={band} own={[]} chosen={row.value} wide={false} format={f2} label="Sharpe" alone onPick={(v) => { const k = rows.findIndex((r) => r.value === v); if (k >= 0) setAt(k); }} /> : null}
      </>}
    </div>
  );
}

/** The panel under whatever names the parameter. Nothing is worked out before it is opened. */
export function ParamButton({ children, className, title, ...panel }: Parameters<typeof ParamPanel>[0] & { children: ReactNode; className?: string; title?: string }) {
  return <Popover.Root><Popover.Trigger asChild><button type="button" className={className} title={title}>{children}</button></Popover.Trigger>
    <Popover.Portal container={typeof document === "undefined" ? undefined : document.querySelector<HTMLElement>(".ws")}><Popover.Content className="sw-pop" align="start" sideOffset={6} collisionPadding={12} aria-label="Move a parameter"><ParamPanel {...panel} /></Popover.Content></Popover.Portal></Popover.Root>;
}
