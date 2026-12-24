"use client";

import { useQuery } from "@tanstack/react-query";
import { useEffect, useMemo, useState } from "react";
import { create } from "zustand";
import type { FeatureRun } from "@/modules/research/ResearchApp";
import { toPayload } from "@/modules/research/StudyForm";
import type { FeatureSpec, InputSpec } from "@/modules/research/types";
import { studio } from "../../api";
import { SWEEP_SPACE, type Space } from "./shared";
import "./sweep.css";

type Param = { value: number; min?: number | null; max?: number | null; step?: number | null; log?: boolean };
/** The strategy picked on this page, for controls that only receive their own value. */
const usePicked = create<{ id: string | null }>(() => ({ id: null }));

/** Setup sheet: which parameters the sweep moves, over what range. An empty box keeps the range the strategy declares. */
export function SearchSpace({ value, onChange }: { field: InputSpec; value: unknown; onChange: (v: unknown) => void }) {
  const id = usePicked((s) => s.id);
  const params = useQuery({ queryKey: ["studio", "parameters", id], enabled: !!id, staleTime: 10_000, queryFn: async () => (await studio<{ parameters?: Record<string, Param> }>("POST", "/compile", { spec: (await studio<{ spec: Record<string, unknown> }>("GET", `/strategies/${id}`)).spec })).parameters ?? {} });
  const space = (value && typeof value === "object" ? value : {}) as Space, rows = Object.entries(params.data ?? {});
  const set = (name: string, patch: Space[string]) => onChange({ ...space, [name]: { ...space[name], ...patch } });
  if (!id || params.isLoading) return <span className="bd-meta">{id ? "Loading" : "Pick a strategy"}</span>;
  if (!rows.length) return <span className="bd-meta">This strategy has no parameters</span>;
  const box = (name: string, p: Param, key: "min" | "max" | "step", label: string) => <input className="input sm num" type="number" step="any" aria-label={`${name} ${label}`} placeholder={p[key]?.toString() ?? label} value={space[name]?.[key] ?? ""} onChange={(e) => set(name, { [key]: e.target.value === "" ? undefined : Number(e.target.value) })} />;
  return (
    <div className="sw-space">
      <div aria-hidden><span /><span>Lowest</span><span>Highest</span><span>Step</span></div>
      {rows.map(([name, p]) => {
        const ranged = (space[name]?.min ?? p.min) != null && (space[name]?.max ?? p.max) != null, on = space[name]?.on ?? ranged;
        return (
          <div key={name} data-off={!on || undefined}>
            <label title={`Now ${p.value}`}><input type="checkbox" checked={on} onChange={(e) => set(name, { on: e.target.checked })} />{name}</label>
            {box(name, p, "min", "lowest")}{box(name, p, "max", "highest")}{box(name, p, "step", "step")}
            <label className="sw-log" title="Search on a log scale: as many tries from 1 to 10 as from 10 to 100"><input type="checkbox" checked={space[name]?.log ?? p.log ?? false} onChange={(e) => set(name, { log: e.target.checked })} />log</label>
          </div>
        );
      })}
    </div>
  );
}

type Estimate = { cells: number; seconds: number; cores: number; hurdle: number | null; tried: number; parameters: string[] };
const took = (s: number) => (s < 1 ? "under a second" : s < 90 ? `about ${Math.round(s)} s` : `about ${Math.round(s / 60)} min`);

/** What this sweep will cost, before it starts: settings, time here, and the Sharpe that luck alone would reach. */
export function SweepEstimate({ feature, run }: { feature: FeatureSpec; run: FeatureRun }) {
  const id = typeof run.form.strategy_id === "string" ? run.form.strategy_id : null;
  useEffect(() => usePicked.setState({ id }), [id]);
  useEffect(() => {
    const zoom = (e: Event) => run.setForm((cur) => ({ ...cur, space: { ...(cur.space as Space | null), ...(e as CustomEvent<Space>).detail } }));
    window.addEventListener(SWEEP_SPACE, zoom);
    return () => window.removeEventListener(SWEEP_SPACE, zoom);
  }, [run]);
  const now = useMemo(() => { try { return JSON.stringify(toPayload(feature, run.form)); } catch { return ""; } }, [feature, run.form]);
  const [settled, setSettled] = useState(now);
  useEffect(() => { const t = setTimeout(() => setSettled(now), 500); return () => clearTimeout(t); }, [now]);
  const q = useQuery({ queryKey: ["studio", "estimate", settled], enabled: !!id && !!settled && !run.result, staleTime: 60_000, retry: false, placeholderData: (old) => old, queryFn: () => studio<Estimate>("POST", "/optimise/estimate", { payload: JSON.parse(settled) as Record<string, unknown> }) });
  if (!id || run.result) return null;
  if (q.error) return <span className="sw-est" data-refused role="status">{(q.error as Error).message}</span>;
  const e = q.data;
  if (!e) return null;
  return <span className="sw-est num" role="status" aria-busy={q.isFetching || undefined}>
    <b>{e.cells.toLocaleString()}</b> settings, <b>{took(e.seconds)}</b>
    {e.hurdle !== null ? <span title={`The best Sharpe expected from ${Math.round(e.tried + e.cells).toLocaleString()} tries of a strategy with no edge, counting every earlier try`}>. Luck alone reaches Sharpe <b>{e.hurdle.toFixed(2)}</b></span> : null}
  </span>;
}
