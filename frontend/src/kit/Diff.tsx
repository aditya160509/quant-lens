"use client";

import { Fragment, useMemo, useState } from "react";
import "./diff.css";

export type Block = { from: number; to: number; new_from: number; new_to: number; old: string; new: string };
type Bit = { text: string; hit: boolean };
const lines = (t: string) => { const l = t.split("\n"); if (l.at(-1) === "") l.pop(); return l; };
/** The words of a pair of lines, those that differ marked. */
function words(a: string, b: string): [Bit[], Bit[]] {
  const x = a.match(/\w+|\s+|[^\w\s]/g) ?? [], y = b.match(/\w+|\s+|[^\w\s]/g) ?? []; if (x.length * y.length > 40_000) return [[{ text: a, hit: true }], [{ text: b, hit: true }]];
  const t = Array.from({ length: x.length + 1 }, () => new Uint16Array(y.length + 1)); for (let i = x.length - 1; i >= 0; i--) for (let j = y.length - 1; j >= 0; j--) t[i]![j] = x[i] === y[j] ? t[i + 1]![j + 1]! + 1 : Math.max(t[i + 1]![j]!, t[i]![j + 1]!);
  const p: Bit[] = [], q: Bit[] = [], put = (o: Bit[], text: string, hit: boolean) => { const l = o.at(-1); if (l?.hit === hit) l.text += text; else o.push({ text, hit }); }; let i = 0, j = 0;
  while (i < x.length || j < y.length) { if (i < x.length && x[i] === y[j]) { put(p, x[i]!, false); put(q, y[j]!, false); i++; j++; } else if (j >= y.length || (i < x.length && t[i + 1]![j]! >= t[i]![j + 1]!)) put(p, x[i++]!, true); else put(q, y[j++]!, true); }
  // two lines with little in common read better as a whole
  const same = p.filter((k) => !k.hit).reduce((n, k) => n + k.text.trim().length, 0); return same * 3 < Math.max(a.trim().length, b.trim().length) ? [[{ text: a, hit: false }], [{ text: b, hit: false }]] : [p, q];
}
const Text = ({ bits }: { bits: Bit[] }) => <code>{bits.map((b, i) => (b.hit ? <mark key={i}>{b.text}</mark> : b.text))}</code>;

/** Two texts side by side or as one, with the words that changed marked. Blocks can carry their own buttons, and lines can be pointed at. */
export function Diff({ old, now, blocks, split = true, context = 3, tools, onLine, notes }: { old: string; now: string; blocks: Block[]; split?: boolean; context?: number; tools?: (i: number) => React.ReactNode; onLine?: (line: number, side: "old" | "new") => void; /** Shown under a line of the new side. */ notes?: Record<number, React.ReactNode> }) {
  const a = useMemo(() => lines(old), [old]), b = useMemo(() => lines(now), [now]), [open, setOpen] = useState<Set<number>>(new Set()), rows: React.ReactNode[] = []; let at = 0, bt = 0;
  const num = (n: number | null, side: "old" | "new") => (n === null ? <i /> : onLine ? <button type="button" className="df-n" aria-label={`Comment on line ${n}`} onClick={() => onLine(n, side)}>{n}</button> : <i>{n}</i>), note = (n: number) => (notes?.[n] ? <div className="df-note" key={`note${n}`}>{notes[n]}</div> : null);
  const same = (from: number, to: number, key: number) => {
    const n = to - from, wide = open.has(key), head = key === 0 ? 0 : context, foot = key === blocks.length ? 0 : context, show = (k: number) => { const l = a[from + k]!, m = bt + k + 1; return <Fragment key={`s${from + k}`}><div className="df-row"><span>{num(from + k + 1, "old")}{split ? <code>{l}</code> : null}</span><span>{num(m, "new")}<code>{l}</code></span></div>{note(m)}</Fragment>; };
    if (n <= head + foot + 1 || wide) for (let k = 0; k < n; k++) rows.push(show(k)); else { for (let k = 0; k < head; k++) rows.push(show(k)); rows.push(<button key={`f${key}`} type="button" className="df-fold" onClick={() => setOpen((s) => new Set(s).add(key))}>{n - head - foot} lines the same</button>); for (let k = n - foot; k < n; k++) rows.push(show(k)); } bt += n;
  };
  blocks.forEach((p, i) => {
    same(at, p.from, i); const x = a.slice(p.from, p.to), y = b.slice(p.new_from, p.new_to), pairs = Math.max(x.length, y.length), bits = Array.from({ length: pairs }, (_, k) => (k < x.length && k < y.length ? words(x[k]!, y[k]!) : [k < x.length ? [{ text: x[k]!, hit: false }] : null, k < y.length ? [{ text: y[k]!, hit: false }] : null] as const));
    rows.push(<div key={`b${i}`} className="df-block">{tools ? <div className="df-tools">{tools(i)}</div> : null}{split ? bits.map(([l, r], k) => <Fragment key={k}><div className="df-row"><span data-kind={l ? "old" : "none"}>{num(l ? p.from + k + 1 : null, "old")}{l ? <Text bits={l} /> : null}</span><span data-kind={r ? "new" : "none"}>{num(r ? p.new_from + k + 1 : null, "new")}{r ? <Text bits={r} /> : null}</span></div>{r ? note(p.new_from + k + 1) : null}</Fragment>) : <>
      {bits.map(([l], k) => (l ? <div key={`o${k}`} className="df-row"><span data-kind="old">{num(p.from + k + 1, "old")}</span><span data-kind="old"><i /><Text bits={l} /></span></div> : null))}{bits.map(([, r], k) => (r ? <Fragment key={`n${k}`}><div className="df-row"><span data-kind="new"><i /></span><span data-kind="new">{num(p.new_from + k + 1, "new")}<Text bits={r} /></span></div>{note(p.new_from + k + 1)}</Fragment> : null))}</>}</div>); at = p.to; bt = p.new_to;
  });
  same(at, a.length, blocks.length);
  return <div className="df" data-split={split || undefined}>{rows.length ? rows : <p>Empty file</p>}</div>;
}
