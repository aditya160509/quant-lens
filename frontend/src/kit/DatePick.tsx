"use client";

import { useEffect, useLayoutEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { CalendarDays, ChevronLeft, ChevronRight } from "@/kit/icons";
import { place } from "./place";

const iso = (d: Date) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
const parse = (s: string) => { const [y, m, d] = s.split("-").map(Number); return new Date(y, m - 1, d); };
const shown = (s: string) => parse(s).toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" });
const WEEK = ["Mo", "Tu", "We", "Th", "Fr", "Sa", "Su"], MONTHS = Array.from({ length: 12 }, (_, m) => new Date(2000, m, 1).toLocaleDateString("en-GB", { month: "long" }));
const first = (d: Date) => new Date(d.getFullYear(), d.getMonth(), 1);

/** "2015-06-01", "20150601", "1 June 2015" or "2015": the day it means, or null. */
export function readDate(text: string): string | null {
  const t = text.trim(), n = /^(\d{4})[-/.]?(\d{1,2})?[-/.]?(\d{1,2})?$/.exec(t);
  if (n) { const m = Number(n[2] ?? 1), d = Number(n[3] ?? 1), at = new Date(Number(n[1]), m - 1, d); return at.getMonth() === m - 1 && at.getDate() === d ? iso(at) : null; }
  const at = /[a-z]/i.test(t) && /\d{4}/.test(t) ? new Date(t) : null;
  return at && !Number.isNaN(at.getTime()) ? iso(at) : null;
}

/** A date field: a button that opens a month calendar. A date can be typed, picked or reached with the arrow keys. `empty` names what no date means; without it a date is always needed. */
export function DatePick({ value, onChange, min, max, label, empty = "Latest", placeholder = "Pick a date", sm, disabled, title }: { value: string; onChange: (v: string) => void; min?: string; max?: string; label: string; empty?: string | null; /** What the button says while a needed date is not set. */ placeholder?: string; sm?: boolean; disabled?: boolean; title?: string }) {
  const [open, setOpen] = useState(false), was = useRef(false), trigger = useRef<HTMLButtonElement>(null);
  return <>
    <button ref={trigger} type="button" className={`dp-btn${sm ? " sm" : ""}`} aria-label={value ? `${label}, ${shown(value)}` : label} title={title} aria-haspopup="dialog" aria-expanded={open} data-state={open ? "open" : "closed"} data-set={!!value} disabled={disabled}
      onPointerDown={() => { was.current = open; }} onClick={() => { setOpen(!was.current); was.current = false; }}><CalendarDays size={14} aria-hidden />{value ? shown(value) : empty ?? placeholder}</button>
    {open ? <Calendar from={trigger.current!} close={(focus) => { setOpen(false); if (focus) trigger.current?.focus({ preventScroll: true }); }} {...{ value, onChange, min, max, label, empty }} /> : null}
  </>;
}

function Calendar({ from, close, value, onChange, min, max, label, empty }: { from: HTMLElement; close: (focus: boolean) => void; value: string; onChange: (v: string) => void; min?: string; max?: string; label: string; empty: string | null }) {
  const now = iso(new Date()), base = value || max || now, box = useRef<HTMLDivElement>(null);
  const [month, setMonth] = useState(() => first(parse(base))), [at, setAt] = useState(base), [text, setText] = useState(value), [bad, setBad] = useState(false), moved = useRef(false);
  const ok = (s: string) => (!min || s >= min) && (!max || s <= max), pick = (s: string) => { if (s !== value) onChange(s); close(true); };
  const lead = (month.getDay() + 6) % 7, days = new Date(month.getFullYear(), month.getMonth() + 1, 0).getDate(), y = month.getFullYear();
  const cells = [...Array<null>(lead).fill(null), ...Array.from({ length: days }, (_, i) => iso(new Date(y, month.getMonth(), i + 1)))];
  const years = { a: min ? parse(min).getFullYear() : Math.min(1990, y), b: max ? parse(max).getFullYear() : Math.max(new Date().getFullYear(), y) };
  const stop = max && max < now ? max : now, back = (n: number) => { const e = parse(stop); return iso(new Date(e.getFullYear() - n, e.getMonth(), e.getDate())); };
  const quick = ([["1Y", back(1)], ["3Y", back(3)], ["5Y", back(5)], ["10Y", back(10)]] as const).filter(([, s]) => ok(s));
  // In the top layer, so nothing it opens from can clip or cover it. The browser closes it on Escape and on a press outside.
  useLayoutEffect(() => {
    const el = box.current!; el.showPopover?.(); place(from.getBoundingClientRect(), el);
    if (matchMedia("(hover: hover)").matches) el.querySelector("input")?.select(); else el.focus();
    const gone = (e: Event) => { if ((e as ToggleEvent).newState === "closed") close(el.contains(document.activeElement) || document.activeElement === document.body); };
    const away = (e: Event) => { if (!el.contains(e.target as Node)) close(false); };
    el.addEventListener("toggle", gone); addEventListener("scroll", away, true); addEventListener("resize", away);
    return () => { el.removeEventListener("toggle", gone); removeEventListener("scroll", away, true); removeEventListener("resize", away); };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);
  useEffect(() => { if (moved.current) { moved.current = false; box.current?.querySelector<HTMLElement>(`[data-day="${at}"]`)?.focus(); } }, [at, month]);
  const go = (d: Date) => { const s = iso(d), t = min && s < min ? min : max && s > max ? max : s; moved.current = true; setAt(t); setMonth(first(parse(t))); };
  const keys = (e: React.KeyboardEvent) => {
    const d = parse(at), by = (n: number) => new Date(d.getFullYear(), d.getMonth(), d.getDate() + n), mo = (n: number) => new Date(d.getFullYear(), d.getMonth() + n, Math.min(d.getDate(), new Date(d.getFullYear(), d.getMonth() + n + 1, 0).getDate()));
    const to = ({ ArrowLeft: () => by(-1), ArrowRight: () => by(1), ArrowUp: () => by(-7), ArrowDown: () => by(7), PageUp: () => mo(e.shiftKey ? -12 : -1), PageDown: () => mo(e.shiftKey ? 12 : 1), Home: () => by(-((d.getDay() + 6) % 7)), End: () => by(6 - ((d.getDay() + 6) % 7)) } as Record<string, () => Date>)[e.key];
    if (to) { e.preventDefault(); go(to()); }
  };
  const enter = (e: React.FormEvent) => { e.preventDefault(); if (!text.trim() && empty !== null) return pick(""); const s = readDate(text); if (s && ok(s)) pick(s); else setBad(true); };
  const focusable = cells.includes(at) ? at : cells.find((s) => s && ok(s));
  return createPortal(
    <div ref={box} className="dp-pop" popover="auto" data-float role="dialog" aria-label={label} tabIndex={-1} onClick={(e) => e.stopPropagation()} onBlur={(e) => e.stopPropagation()} onKeyDown={(e) => e.stopPropagation()}>
      <form onSubmit={enter}><input className="input sm" aria-label={`${label}, typed`} aria-invalid={bad || undefined} placeholder="2015-06-01" value={text} onChange={(e) => { setText(e.target.value); setBad(false); const s = readDate(e.target.value); if (s && ok(s)) { setAt(s); setMonth(first(parse(s))); } }} onKeyDown={(e) => { if (e.key === "ArrowDown") { e.preventDefault(); go(parse(at)); } }} /></form>
      {empty !== null ? <div className="dp-quick"><button type="button" aria-pressed={!value} onClick={() => pick("")}>{empty}</button>{quick.map(([t, s]) => <button key={t} type="button" aria-pressed={value === s} title={shown(s)} onClick={() => pick(s)}>{t}</button>)}</div> : null}
      <div className="dp-head">
        <button type="button" className="icon-btn" aria-label="Previous month" disabled={!!min && iso(month) <= min} onClick={() => setMonth(new Date(y, month.getMonth() - 1, 1))}><ChevronLeft size={14} /></button>
        <select className="sw-axis" aria-label="Month" value={month.getMonth()} onChange={(e) => setMonth(new Date(y, Number(e.target.value), 1))}>{MONTHS.map((m, i) => <option key={m} value={i}>{m}</option>)}</select>
        <select className="sw-axis" aria-label="Year" value={y} onChange={(e) => setMonth(new Date(Number(e.target.value), month.getMonth(), 1))}>{Array.from({ length: years.b - years.a + 1 }, (_, i) => years.b - i).map((n) => <option key={n}>{n}</option>)}</select>
        <button type="button" className="icon-btn" aria-label="Next month" disabled={!!max && iso(new Date(y, month.getMonth() + 1, 1)) > max} onClick={() => setMonth(new Date(y, month.getMonth() + 1, 1))}><ChevronRight size={14} /></button>
      </div>
      <div className="dp-grid" role="group" aria-label={`${MONTHS[month.getMonth()]} ${y}`} onKeyDown={keys}>
        {WEEK.map((w) => <span key={w} className="dp-w" aria-hidden>{w}</span>)}
        {cells.map((s, i) => s === null ? <span key={`b${i}`} /> : (
          <button key={s} type="button" data-day={s} tabIndex={s === focusable ? 0 : -1} disabled={!ok(s)} aria-label={shown(s)} aria-pressed={value === s} data-today={s === now || undefined} onClick={() => pick(s)}>{Number(s.slice(8))}</button>
        ))}
      </div>
    </div>, from.closest("dialog") ?? document.querySelector(".ws") ?? document.body);
}
