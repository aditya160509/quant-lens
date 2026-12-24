"use client";

import { useQuery } from "@tanstack/react-query";
import { Fragment, useEffect, useMemo, useState } from "react";
import toast from "react-hot-toast";
import { create } from "zustand";
import { MoreHorizontal, Plus } from "@/kit/icons";
import type { FeatureRun } from "@/modules/research/ResearchApp";
import { toPayload } from "@/modules/research/StudyForm";
import type { FeatureSpec, InputSpec } from "@/modules/research/types";
import { studio } from "../../api";
import { Pop } from "../../chart/Pop";
import "../../chart/chart.css";
import { rangeFor, stretch, type Ranged } from "./Setup";
import { SWEEP_SPACE, type Space } from "./shared";
import "./sweep.css";

type Param = { value: number; min?: number | null; max?: number | null; step?: number | null; log?: boolean };
/** The strategy picked on this page, for controls that only receive their own value. */
const usePicked = create<{ id: string | null }>(() => ({ id: null }));

/** Something a sweep can move besides the strategy's own parameters. */
type Lever = { key: string; label: string; group: string; value: number; choices: string[]; min?: number; max?: number; step?: number };
const useLevers = (id: string | null) => useQuery({ queryKey: ["studio", "levers", id], enabled: !!id, staleTime: 10_000, retry: false, queryFn: () => studio<Lever[]>("POST", "/optimise/levers", { payload: { strategy_id: id } }) });

const item = (on: boolean, label: string, run: () => void) => <button key={label} type="button" role="menuitemcheckbox" aria-checked={on} onClick={run}>{label}</button>;
const act = (label: string, run: () => void) => <button key={label} type="button" role="menuitem" onClick={run}>{label}</button>;

/** Setup sheet: which parameters the sweep moves, over what range. An empty box keeps the range the strategy declares. */
export function SearchSpace({ value, onChange }: { field: InputSpec; value: unknown; onChange: (v: unknown) => void }) {
  const id = usePicked((s) => s.id);
  const params = useQuery({ queryKey: ["studio", "parameters", id], enabled: !!id, staleTime: 10_000, queryFn: async () => (await studio<{ parameters?: Record<string, Param> }>("POST", "/compile", { spec: (await studio<{ spec: Record<string, unknown> }>("GET", `/strategies/${id}`)).spec })).parameters ?? {} });
  const levers = useLevers(id).data ?? [];
  const space = (value && typeof value === "object" ? value : {}) as Space, rows = Object.entries(params.data ?? {});
  const set = (name: string, patch: Space[string]) => onChange({ ...space, [name]: { ...space[name], ...patch } });
  if (!id || params.isLoading) return <span className="bd-meta">{id ? "Loading" : "Pick a strategy"}</span>;
  if (!rows.length && !levers.length) return <span className="bd-meta">This strategy has no parameters</span>;
  const box = (name: string, p: Pick<Param, "min" | "max" | "step">, key: "min" | "max" | "step", label: string, at = name) => <input className="input sm num" type="number" step="any" aria-label={`${name} ${label}`} placeholder={p[key]?.toString() ?? label} value={space[at]?.[key] ?? ""} onChange={(e) => set(at, { on: true, [key]: e.target.value === "" ? undefined : Number(e.target.value) })} />;
  const now = (name: string, p: Param): Ranged => { const r = space[name] ?? {}, min = r.min ?? p.min, max = r.max ?? p.max; return min != null && max != null ? { min, max, step: r.step ?? p.step ?? (max - min) / 10 } : rangeFor(name, p.value); };
  const every = (f: (name: string, p: Param) => Space[string]) => onChange({ ...space, ...Object.fromEntries(rows.filter(([n]) => space[n]?.on !== false).map(([n, p]) => [n, { ...space[n], on: true, values: undefined, ...f(n, p) }])) });
  const typed = (name: string, p: Param) => { const r = space[name], a = now(name, p); return r?.values ?? `${a.min}..${a.max}:${Number(a.step.toFixed(4))}`; };
  const copy = () => void navigator.clipboard?.writeText(rows.filter(([n]) => space[n]?.on !== false).map(([n, p]) => `${n} = ${typed(n, p)}`).join("\n")).then(() => toast.success("Ranges copied"));
  const paste = () => void navigator.clipboard?.readText().then((text) => {
    const got = Object.fromEntries(text.split("\n").map((l) => /^\s*(\w+)\s*[=:]\s*(.+?)\s*$/.exec(l)).filter((m) => m && rows.some(([n]) => n === m[1])).map((m) => [m![1], { on: true, values: m![2] }]));
    if (Object.keys(got).length) onChange({ ...space, ...got }); else toast.error("No ranges on the clipboard, such as fast = 5..50:5");
  }, () => toast.error("The browser did not allow reading the clipboard"));
  return (
    <div className="sw-space">
      <div><span /><span>Lowest</span><span>Highest</span><span>Step</span>
        <Pop label="All ranges" icon={<MoreHorizontal size={14} />} end bare>{act("Fill from present values", () => every((n, p) => rangeFor(n, p.value)))}{act("Wider", () => every((n, p) => stretch(now(n, p), 1.5)))}{act("Narrower", () => every((n, p) => stretch(now(n, p), 0.5)))}{act("Back to the strategy's own", () => onChange(null))}{act("Copy", copy)}{act("Paste", paste)}</Pop>
      </div>
      {rows.map(([name, p]) => {
        const r = space[name], ranged = !!r?.values || ((r?.min ?? p.min) != null && (r?.max ?? p.max) != null), on = r?.on ?? ranged, text = r?.values !== undefined;
        return (
          <div key={name} data-off={!on || undefined}>
            <label title={`Now ${p.value}`}><input type="checkbox" checked={on} onChange={(e) => set(name, { on: e.target.checked, ...(e.target.checked && !ranged ? rangeFor(name, p.value) : {}) })} />{name}</label>
            {text ? <input className="input sm num sw-typed" aria-label={`${name} values`} placeholder="5..50:5 or 10, 20, 50" value={r?.values ?? ""} onChange={(e) => set(name, { on: true, values: e.target.value })} /> : <>{box(name, p, "min", "lowest")}{box(name, p, "max", "highest")}{box(name, p, "step", "step")}</>}
            <Pop label={`${name} options`} icon={<MoreHorizontal size={14} />} end bare>
              {item(text, "Type the values", () => set(name, { values: text ? undefined : typed(name, p) }))}{item(r?.log ?? p.log ?? false, "Log scale", () => set(name, { log: !(r?.log ?? p.log ?? false) }))}
              {act("Fill from present value", () => set(name, { on: true, values: undefined, ...rangeFor(name, p.value) }))}{act("Wider", () => set(name, { on: true, values: undefined, ...stretch(now(name, p), 1.5) }))}{act("Narrower", () => set(name, { on: true, values: undefined, ...stretch(now(name, p), 0.5) }))}
            </Pop>
          </div>
        );
      })}
      {levers.filter((l) => space[l.key]?.on).map((l) => {
        const chosen = (space[l.key]?.picks ?? l.choices.map((_, i) => i));
        return (
          <div key={l.key}>
            <label title={l.label}><input type="checkbox" checked onChange={() => { const { [l.key]: _, ...rest } = space; void _; onChange(rest); }} />{l.label}</label>
            {l.choices.length ? <span className="sw-typed sw-choices">{l.choices.map((c, i) => <button key={c} type="button" className="pill" aria-pressed={chosen.includes(i)} disabled={chosen.length <= 2 && chosen.includes(i)} onClick={() => { const next = chosen.includes(i) ? chosen.filter((x) => x !== i) : [...chosen, i].sort((a, b) => a - b); set(l.key, { picks: next, values: next.join(", ") }); }}>{c}</button>)}</span>
              : <>{box(l.label, l, "min", "lowest", l.key)}{box(l.label, l, "max", "highest", l.key)}{box(l.label, l, "step", "step", l.key)}</>}
            <span />
          </div>
        );
      })}
      {levers.some((l) => !space[l.key]?.on) ? <div className="sw-more"><Pop label="Also search" text="Also search" icon={<Plus size={12} />} bare>
        {Object.entries(levers.filter((l) => !space[l.key]?.on).reduce<Record<string, Lever[]>>((m, l) => ({ ...m, [l.group]: [...(m[l.group] ?? []), l] }), {})).map(([g, list]) => <Fragment key={g}><div className="hd">{g}</div>{list.map((l) => act(l.label, () => set(l.key, { on: true })))}</Fragment>)}
      </Pop></div> : null}
    </div>
  );
}

type Estimate = { method: string; trades: number; removed: Record<string, number>; cells: number; seconds: number; cores: number; hurdle: number | null; tried: number; parameters: string[] };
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
  const own = run.form.objective === "custom" || run.form.objective === "python";
  const goal = useQuery({ queryKey: ["studio", "try-goal", settled], enabled: !!id && own && !run.result, staleTime: 60_000, retry: false, queryFn: () => studio<{ value: number | null; broken: string | null; reason: string | null }>("POST", "/optimise/try-goal", { payload: JSON.parse(settled) }) });
  if (!id || run.result) return null;
  if (own && goal.error) return <span className="sw-est" data-refused role="status">{(goal.error as Error).message.split(" Likely causes")[0]}</span>;
  if (q.error) return <span className="sw-est" data-refused role="status">{(q.error as Error).message}</span>;
  const e = q.data;
  if (!e) return null;
  return <span className="sw-est num" role="status" aria-busy={q.isFetching || undefined}>
    <b>{e.cells.toLocaleString()}</b> settings by {e.method.toLowerCase()}, <b>{took(e.seconds)}</b>
    {e.hurdle !== null ? <span title={`The best Sharpe expected from ${Math.round(e.tried + e.cells).toLocaleString()} tries of a strategy with no edge, counting every earlier try`}>. Luck alone reaches Sharpe <b>{e.hurdle.toFixed(2)}</b></span> : null}
    {own && goal.data ? <span>. {goal.data.value === null ? "The goal has no value for the present setting" : <>The present setting scores <b>{goal.data.value.toFixed(2)}</b></>}</span> : null}
  </span>;
}
