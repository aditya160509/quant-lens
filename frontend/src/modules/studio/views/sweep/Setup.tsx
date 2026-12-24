"use client";

import { Plus, Star, X } from "@/kit/icons";
import { useState } from "react";
import type { InputSpec } from "@/modules/research/types";
import { Pop } from "../../chart/Pop";
import "./setup.css";

type Statistics = Record<string, [label: string, group: string, unit: "pct" | "num" | "int", higher: boolean]>;
type Field = { field: InputSpec; value: unknown; onChange: (v: unknown) => void };
const statisticsOf = (f: InputSpec) => ((f as InputSpec & { statistics?: Statistics }).statistics ?? {});
const OWN: Record<string, string> = { mix: "Mix of several", custom: "Formula", python: "objective.py" };

function Options({ all, only }: { all: Statistics; only?: (key: string) => boolean }) {
  const groups = Object.entries(all).filter(([k]) => !only || only(k)).reduce<Record<string, [string, string][]>>((m, [k, [label, group]]) => ({ ...m, [group]: [...(m[group] ?? []), [k, label]] }), {});
  return <>{Object.entries(groups).map(([g, rows]) => <optgroup key={g} label={g}>{rows.map(([k, l]) => <option key={k} value={k}>{l}</option>)}</optgroup>)}</>;
}

/** What the search tries to raise. */
export function GoalPicker({ field, value, onChange }: Field) {
  const all = statisticsOf(field), offered = new Set((field.options ?? []).map(String));
  return <select className="input" aria-label={field.label} value={String(value ?? "sharpe")} onChange={(e) => onChange(e.target.value)}>
    <Options all={all} only={(k) => offered.has(k)} /><optgroup label="Your own">{Object.entries(OWN).map(([k, l]) => <option key={k} value={k}>{l}</option>)}</optgroup>
  </select>;
}

/** Several statistics weighed against each other. Each is ranked first, so size does not matter. */
export function MixBuilder({ field, value, onChange }: Field) {
  const all = statisticsOf(field), mix = (value && typeof value === "object" ? value : {}) as Record<string, number>, total = Object.values(mix).reduce((a, b) => a + b, 0) || 1;
  const swap = (from: string, to: string) => onChange(Object.fromEntries(Object.entries(mix).map(([k, v]) => [k === from ? to : k, v])));
  return (
    <div className="su-list">
      {Object.entries(mix).map(([k, w]) => <div key={k} className="su-mix">
        <select className="input sm" aria-label="Statistic" value={k} onChange={(e) => swap(k, e.target.value)}><Options all={all} only={(x) => x === k || !(x in mix)} /></select>
        <input type="range" className="range" min={0} max={5} step={0.5} value={w} style={{ ["--fill" as string]: `${w * 20}%` }} aria-label={`Weight of ${all[k]?.[0] ?? k}`} onChange={(e) => onChange({ ...mix, [k]: Number(e.target.value) })} />
        <span className="num">{Math.round((w / total) * 100)}%</span>
        <button type="button" className="icon-btn" aria-label={`Remove ${all[k]?.[0] ?? k}`} disabled={Object.keys(mix).length < 2} onClick={() => { const { [k]: _, ...rest } = mix; void _; onChange(rest); }}><X size={12} /></button>
      </div>)}
      <button type="button" className="btn sm ghost su-add" onClick={() => { const next = Object.keys(all).find((k) => !(k in mix)); if (next) onChange({ ...mix, [next]: 1 }); }}><Plus size={12} />Statistic</button>
    </div>
  );
}

const RULE = /^(\w+)\s*(>=|<=|>|<)\s*(-?\d*\.?\d+)$/;
export type Limit = { key: string; op: ">=" | "<="; value: number } | { text: string };
export const readLimits = (text: string): Limit[] => text.split(/[,;\n]|\band\b/).map((s) => s.trim()).filter(Boolean).map((s) => { const m = RULE.exec(s); return m ? { key: m[1], op: m[2][0] === ">" ? ">=" : "<=", value: Number(m[3]) } : { text: s }; });
export const writeLimits = (rows: Limit[]) => rows.map((r) => ("text" in r ? r.text : `${r.key} ${r.op} ${r.value}`)).join(", ");
const START: Record<string, number> = { trades: 30, max_drawdown: -0.25, worst_year: -0.1, exposure: 0.8, losing_streak: 8, sharpe: 0.5, trades_a_year: 100 };

/** Rules a setting must meet to count. A rule typed as a formula stays as typed. */
export function LimitRows({ field, value, onChange }: Field) {
  const all = statisticsOf(field), rows = readLimits(String(value ?? "")), put = (i: number, row: Limit | null) => onChange(writeLimits(rows.flatMap((r, j) => (j === i ? (row ? [row] : []) : [r]))));
  return (
    <div className="su-list">
      {rows.map((r, i) => <div key={i} className="su-limit">
        {"text" in r ? <input className="input sm" aria-label="Limit" value={r.text} onChange={(e) => put(i, e.target.value ? { text: e.target.value } : null)} /> : <>
          <select className="input sm" aria-label="Statistic" value={r.key} onChange={(e) => put(i, { key: e.target.value, op: all[e.target.value][3] ? ">=" : "<=", value: START[e.target.value] ?? 0 })}><Options all={all} /></select>
          <select className="input sm" aria-label="Direction" value={r.op} onChange={(e) => put(i, { ...r, op: e.target.value as ">=" })}><option value=">=">at least</option><option value="<=">at most</option></select>
          <Amount value={r.value} pct={all[r.key]?.[2] === "pct"} label={`Limit for ${all[r.key]?.[0] ?? r.key}`} onChange={(v) => put(i, { ...r, value: v })} />
        </>}
        <button type="button" className="icon-btn" aria-label="Remove this limit" onClick={() => put(i, null)}><X size={12} /></button>
      </div>)}
      <button type="button" className="btn sm ghost su-add" onClick={() => { const used = new Set(rows.map((r) => ("text" in r ? "" : r.key))), next = Object.keys(START).find((k) => !used.has(k)) ?? "sharpe"; onChange(writeLimits([...rows, { key: next, op: all[next]?.[3] ? ">=" : "<=", value: START[next] ?? 0 }])); }}><Plus size={12} />Limit</button>
    </div>
  );
}

/** A number shown in its own unit; the text stays as typed until it reads as a number. */
function Amount({ value, pct, label, onChange }: { value: number; pct: boolean; label: string; onChange: (v: number) => void }) {
  const shown = String(Number((pct ? value * 100 : value).toFixed(4))), [typed, setTyped] = useState<string | null>(null);
  return <label className="su-amount"><input className="input sm num" inputMode="decimal" aria-label={label} value={typed ?? shown} onBlur={() => setTyped(null)}
    onChange={(e) => { setTyped(e.target.value); const v = Number(e.target.value); if (e.target.value.trim() && Number.isFinite(v)) onChange(Number((pct ? v / 100 : v).toFixed(6))); }} />{pct ? <span>%</span> : null}</label>;
}

export type Ranged = { min: number; max: number; step: number };
const nice = (v: number) => { const p = 10 ** Math.floor(Math.log10(v)), m = v / p; return (m < 1.5 ? 1 : m < 3.5 ? 2 : m < 7.5 ? 5 : 10) * p; };
/** A sensible range around a value, from what the parameter's name says it is. */
export function rangeFor(name: string, value: number): Ranged {
  const whole = Number.isInteger(value), round = (v: number, s: number) => Number((Math.round(v / s) * s).toFixed(6));
  if (/rsi|stoch|heat|overbought|oversold|mfi|adx/i.test(name) && value > 1 && value < 100) return { min: Math.max(5, round(value - 15, 5)), max: Math.min(95, round(value + 15, 5)), step: 5 };
  if (value === 0) return { min: 0, max: whole ? 10 : 1, step: whole ? 1 : 0.1 };
  const a = Math.min(value / 2, value * 2), b = Math.max(value / 2, value * 2), step = Math.max(nice((b - a) / 10), whole ? 1 : 0);
  return { min: Math.max(whole && value > 0 ? 1 : -Infinity, round(a, step)), max: round(b, step), step };
}
/** The same middle, wider or narrower, on the same step where that leaves enough values. */
export function stretch({ min, max, step }: Ranged, by: number): Ranged {
  const mid = (min + max) / 2, half = ((max - min) / 2) * by, s = Math.max(nice((half * 2) / 10), Number.isInteger(step) ? 1 : 0), at = (v: number) => Number((Math.round(v / s) * s).toFixed(6));
  const lo = min >= 0 ? Math.max(min > 0 ? s : 0, at(mid - half)) : at(mid - half);
  return { min: lo, max: Math.max(at(mid + half), Number((lo + s).toFixed(6))), step: s };
}

const FORMULAS = "studio:goal-formulas";
/** A formula over the statistics. Names complete as they are typed, and a formula can be kept. */
export function FormulaBox({ field, value, onChange }: Field) {
  const all = statisticsOf(field), text = String(value ?? ""), word = /[A-Za-z_]\w*$/.exec(text)?.[0] ?? "", [open, setOpen] = useState(false);
  const [kept, setKept] = useState<Record<string, string>>(() => { try { return JSON.parse(localStorage.getItem(FORMULAS) ?? "{}"); } catch { return {}; } });
  const keep = (next: Record<string, string>) => { setKept(next); try { localStorage.setItem(FORMULAS, JSON.stringify(next)); } catch { /* storage blocked */ } };
  const found = open && word && !(word in all) ? Object.entries(all).filter(([k, [l]]) => k.includes(word.toLowerCase()) || l.toLowerCase().includes(word.toLowerCase())).slice(0, 6) : [];
  const take = (k: string) => { onChange(text.slice(0, text.length - word.length) + k); setOpen(false); };
  return (
    <div className="su-formula" onBlur={(e) => { if (!e.currentTarget.contains(e.relatedTarget)) setOpen(false); }}>
      <input className="input" aria-label={field.label} spellCheck={false} autoComplete="off" value={text} onChange={(e) => { onChange(e.target.value); setOpen(true); }}
        onKeyDown={(e) => { if (found.length && (e.key === "Tab" || e.key === "Enter")) { e.preventDefault(); take(found[0][0]); } if (e.key === "Escape") setOpen(false); }} />
      <Pop label="Saved formulas" icon={<Star size={13} />} end bare>
        <button type="button" role="menuitem" disabled={!text.trim() || Object.values(kept).includes(text)} onClick={() => keep({ ...kept, [text]: text })}>Save this formula</button>
        {Object.entries(kept).map(([n, f]) => <button key={n} type="button" role="menuitem" title={f} onClick={() => onChange(f)}>{n}</button>)}
        {Object.values(kept).includes(text) ? <button type="button" role="menuitem" onClick={() => keep(Object.fromEntries(Object.entries(kept).filter(([, f]) => f !== text)))}>Remove this one</button> : null}
      </Pop>
      {found.length ? <ul role="listbox" aria-label="Statistics">{found.map(([k, [l]], i) => <li key={k} role="option" aria-selected={i === 0}><button type="button" tabIndex={-1} onMouseDown={(e) => e.preventDefault()} onClick={() => take(k)}><b>{k}</b><span>{l}</span></button></li>)}</ul> : null}
    </div>
  );
}
