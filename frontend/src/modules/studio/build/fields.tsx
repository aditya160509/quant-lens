"use client";

import { Plus, X } from "lucide-react";
import { useEffect, useRef, useState, type ReactNode } from "react";
import { MenuItem, PopMenu, type MenuAt } from "@/workspace/ui";

/** Labelled setting rows, shared by the rule board and the settings window. */
export type FieldSpec = { key: string; label: string; pct?: boolean; flag?: boolean; start: number | boolean };
export const EXITS: FieldSpec[] = [
  { key: "stop", label: "Stop loss", pct: true, start: 0.08 }, { key: "stop_atr", label: "Stop × ATR", start: 3 }, { key: "trail", label: "Trailing stop", pct: true, start: 0.1 },
  { key: "target", label: "Target", pct: true, start: 0.2 }, { key: "breakeven", label: "Breakeven at", pct: true, start: 0.05 }, { key: "time_stop", label: "Time stop, bars", start: 20 },
  { key: "scale_at", label: "Scale out at", pct: true, start: 0.1 }, { key: "scale_frac", label: "Scale out share", pct: true, start: 0.5 },
  { key: "scale_at2", label: "Second scale at", pct: true, start: 0.2 }, { key: "scale_frac2", label: "Second share", pct: true, start: 0.5 },
  { key: "opposite_signal", label: "Opposite signal closes", flag: true, start: true }, { key: "end_of_week", label: "Flat at week end", flag: true, start: true },
];
/** Account rules the engine enforces while the strategy trades; the walk-away limits below only grade the result. */
export const RISK: FieldSpec[] = [
  { key: "max_position", label: "Max per name", pct: true, start: 0.2 }, { key: "max_gross", label: "Max gross", pct: true, start: 1 },
  { key: "max_daily_loss", label: "Stop at day loss", pct: true, start: 0.03 }, { key: "max_drawdown", label: "Stop at drawdown", pct: true, start: 0.2 },
  { key: "cooldown_losses", label: "Pause after losses", start: 3 }, { key: "cooldown_bars", label: "Pause, bars", start: 5 }, { key: "max_new_orders", label: "New orders a day", start: 10 },
];
/** Fields that only make sense together are added and removed as one. */
const PAIRS: Record<string, string> = { scale_at: "scale_frac", scale_at2: "scale_frac2", cooldown_losses: "cooldown_bars" };
const PAIRED = new Set(Object.values(PAIRS));
export const LIMITS: FieldSpec[] = [
  { key: "max_drawdown", label: "Max drawdown", pct: true, start: 0.25 }, { key: "max_drawdown_months", label: "Drawdown months", start: 12 }, { key: "min_trades", label: "Min trades", start: 30 },
  { key: "min_years", label: "Min years", start: 5 }, { key: "max_beta", label: "Max beta", start: 0.5 }, { key: "max_cost_share", label: "Max cost share", pct: true, start: 0.3 },
  { key: "min_start_pass", label: "Start dates passing", pct: true, start: 0.7 }];

/** One setting on one line: name left, control right, remove button when it can go. */
export function Row({ label, title, onRemove, children }: { label: string; title?: string; onRemove?: () => void; children?: ReactNode }) {
  return (
    <div className="rb-row" title={title}>
      <span>{label}</span>
      {children}
      {onRemove ? <button type="button" className="icon-btn" aria-label={`Remove ${label}`} title="Remove" onClick={onRemove}><X size={13} /></button> : null}
    </div>
  );
}

/** A board section: its name, a plus menu for what can be added, and only the settings in use under it. */
export function Section({ id, title, add, note, children }: { id?: string; title: string; add?: ReactNode; note?: ReactNode; children?: ReactNode }) {
  return <section className="rb-sec" id={id}><header><h3>{title}</h3>{note}{add}</header>{children}</section>;
}

export function AddMenu({ label, items }: { label: string; items: { key: string; label: string; run: () => void }[] }) {
  const [at, setAt] = useState<MenuAt | null>(null);
  if (!items.length) return null;
  return <>
    <button type="button" className="icon-btn" aria-label={label} title={label} aria-haspopup="menu" onClick={(e) => { const r = e.currentTarget.getBoundingClientRect(); setAt({ x: r.right - 200, y: r.bottom + 4 }); }}><Plus size={15} /></button>
    <PopMenu at={at} onClose={() => setAt(null)} width={200}>{items.map((x) => <MenuItem key={x.key} onClick={() => { setAt(null); x.run(); }}>{x.label}</MenuItem>)}</PopMenu>
  </>;
}

/** A section of optional settings: an empty strategy shows one line, not a wall of zeros. */
export function FieldSection({ id, title, add, fields, values, off, onChange }: { id?: string; title: string; add: string; fields: FieldSpec[]; values: Record<string, number | boolean | null | undefined>; off: 0 | null; onChange: (next: Record<string, number | boolean | null>) => void }) {
  const isOn = (f: FieldSpec) => values[f.key] !== undefined && values[f.key] !== null && values[f.key] !== 0 && values[f.key] !== false;
  const [kept, setKept] = useState<string[]>([]); // cleared while typing: stays until removed
  const shown = fields.filter((f) => (PAIRED.has(f.key) ? fields.some((o) => PAIRS[o.key] === f.key && (isOn(o) || kept.includes(o.key))) : isOn(f) || kept.includes(f.key)));
  const rest = fields.filter((f) => !shown.includes(f) && !PAIRED.has(f.key));
  const withPair = (f: FieldSpec, on: boolean) => {
    const mate = fields.find((o) => o.key === PAIRS[f.key]);
    setKept((k) => (on ? [...k, f.key] : k.filter((x) => x !== f.key)));
    onChange({ ...values, [f.key]: on ? f.start : f.flag ? false : off, ...(mate ? { [mate.key]: on || mate.key === "cooldown_bars" ? mate.start : off } : {}) } as Record<string, number | boolean | null>);
  };
  return (
    <Section id={id} title={title} add={<AddMenu label={add} items={rest.map((f) => ({ key: f.key, label: f.label, run: () => withPair(f, true) }))} />}>
      {shown.map((f) => (
        <Row key={f.key} label={f.label} onRemove={PAIRED.has(f.key) ? undefined : () => withPair(f, false)}>
          {f.flag ? null : <Num label={f.label} pct={f.pct} empty={off === null} value={values[f.key] as number} onChange={(v) => { setKept((k) => (k.includes(f.key) ? k : [...k, f.key])); onChange({ ...values, [f.key]: v } as Record<string, number | boolean | null>); }} />}
        </Row>
      ))}
    </Section>
  );
}

/** Percent fields are typed as percent and stored as fractions. */
export function Num({ label, value, pct, onChange, empty }: { label: string; value: number | null | undefined; pct?: boolean; empty?: boolean; onChange: (v: number | null) => void }) {
  const show = (v: number | null | undefined) => (v === null || v === undefined ? "" : String(pct ? +(v * 100).toFixed(4) : v));
  // The field keeps what was typed ("0.", "-", "") and commits each valid number; outside edits replace it only while unfocused.
  const [text, setText] = useState(() => show(value));
  const typing = useRef(false);
  useEffect(() => { if (!typing.current) setText(show(value)); }, [value, pct]); // eslint-disable-line react-hooks/exhaustive-deps
  const n = Number(text.trim()), bad = !!text.trim() && !Number.isFinite(n);
  return (
    <span className="rb-num">
      <input className="input" inputMode="decimal" aria-label={label} value={text} placeholder={empty ? "–" : "0"} aria-invalid={bad || undefined}
        onFocus={() => { typing.current = true; }}
        onChange={(e) => { const t = e.target.value; setText(t); const v = Number(t.trim()); if (t.trim() && Number.isFinite(v)) onChange(pct ? v / 100 : v); }}
        onBlur={() => { typing.current = false; if (!text.trim()) { onChange(empty ? null : 0); setText(empty ? "" : "0"); } else setText(show(value)); }} />
      {pct ? <i>%</i> : null}
    </span>
  );
}
