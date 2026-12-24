"use client";

import { BookmarkPlus, ChevronDown, ChevronRight, Code2, Copy, FolderPlus, MoreHorizontal, Plus, X } from "lucide-react";
import { useRef, useState, type CSSProperties } from "react";
import toast from "react-hot-toast";
import { MenuItem, PopMenu, type MenuAt } from "@/workspace/ui";
import { copyText, studio } from "../api";
import { Truth, Value } from "./trace";
import { fromFormula, OPS, toFormula, type Group, type Item, type Leaf, type Row } from "./blocks";

export const KINDS: [string, string][] = [
  ["close > sma(close, 200)", "Compare"], ["crosses_above(sma(close, 50), sma(close, 200))", "Crosses"], ["between(rsi(close, 14), 30, 70)", "Between"],
  ["for_bars(close > open, 3)", "For N bars"], ["rising(close, 3)", "Rising"], ["falling(close, 3)", "Falling"],
  ["month_start()", "Month start"], ["weekday() == 4", "Weekday"], ["", "Formula"],
];
const isGroup = (x: Item): x is Group => typeof x === "object" && x !== null && "op" in x;
const leaf = (x: Item): Leaf => (typeof x === "string" ? { rule: x, enabled: true } : x as Leaf);

// Stable React keys for conditions: an edit carries the old row's key to its replacement, so focus stays on the row being typed in.
const rowKeys = new WeakMap<object, string | number>();
let nextRowKey = 0;
const rowKey = (item: Item, i: number): string | number => { if (typeof item === "string") return `s${i}`; let k = rowKeys.get(item); if (k === undefined) rowKeys.set(item, (k = ++nextRowKey)); return k; };
const keep = (from: Item, to: Item, i: number) => { if (typeof to !== "string" && from !== to) rowKeys.set(to, rowKey(from, i)); };

type Saved = { name: string; group: Group };
const DEFAULTS = "studio:build:defaults";
/** Rule groups saved as blocks (B-134). They live with the Build settings, so they follow the user to any browser. */
const savedGroups = (): Saved[] => { try { return (JSON.parse(localStorage.getItem(DEFAULTS) ?? "{}") as { groups?: Saved[] }).groups ?? []; } catch { return []; } };
function storeGroups(groups: Saved[]) {
  try {
    const next = { ...(JSON.parse(localStorage.getItem(DEFAULTS) ?? "{}") as object), groups };
    localStorage.setItem(DEFAULTS, JSON.stringify(next));
    void studio("PUT", "/build/prefs/settings", next).catch(() => undefined);
  } catch { toast.error("The group could not be saved"); }
}
function saveGroup(group: Group) {
  const name = window.prompt("Save group as")?.trim(); if (!name) return;
  storeGroups([...savedGroups().filter((g) => g.name !== name), { name, group }]);
  toast.success(`Saved ${name}`);
}

/** One rule as an Any/All tree of conditions, nested to any depth; each condition can be switched off without deleting it (B-105, B-107). */
export function GroupEditor({ id, group, onChange, suggestions, depth = 0, onRemove }: {
  id: string; group: Group; onChange: (g: Group) => void; suggestions: string[]; depth?: number; onRemove?: () => void;
}) {
  const [open, setOpen] = useState(true);
  const [at, setAt] = useState<MenuAt | null>(null);
  const addRef = useRef<HTMLButtonElement>(null);
  const set = (i: number, next: Item | null) => { if (next) keep(group.items[i]!, next, i); onChange({ ...group, items: next === null ? group.items.filter((_, k) => k !== i) : group.items.map((x, k) => (k === i ? next : x)) }); };
  const add = (item: Item) => { setAt(null); onChange({ ...group, items: [...group.items, item] }); };
  const showAdd = () => { const r = addRef.current!.getBoundingClientRect(); setAt({ x: r.left, y: r.bottom + 4 }); };
  // One condition needs no All or Any; the header appears with the second.
  const headed = depth > 0 || group.items.length > 1;
  return (
    <div className="gx" data-depth={depth} tabIndex={depth === 0 ? -1 : undefined} onKeyDown={(e) => {
      if (e.key !== "/" || (e.target as HTMLElement).closest("input,select,textarea")) return;
      e.preventDefault(); e.stopPropagation(); setOpen(true); requestAnimationFrame(showAdd);
    }}>
      {depth === 0 ? <datalist id={`${id}-dl`}>{suggestions.map((s) => <option key={s} value={s} />)}</datalist> : null}
      {headed ? <div className="gx-head">
        <button type="button" className="icon-btn" aria-label={open ? "Collapse" : "Expand"} title={open ? "Collapse" : "Expand"} aria-expanded={open} onClick={() => setOpen(!open)}>{open ? <ChevronDown size={13} /> : <ChevronRight size={13} />}</button>
        <span className="ch-seg" role="group" aria-label="Group logic">
          <button type="button" aria-pressed={group.op === "all"} onClick={() => onChange({ ...group, op: "all" })}>All of</button>
          <button type="button" aria-pressed={group.op === "any"} onClick={() => onChange({ ...group, op: "any" })}>Any of</button>
        </span>
        {open ? null : <code className="gx-folded">{groupFormula(group) || "empty"}</code>}
        {onRemove ? <button type="button" className="icon-btn" aria-label="Remove group" title="Remove group" onClick={onRemove}><X size={13} /></button> : null}
      </div> : null}
      {open || !headed ? (
        <div className="gx-body">
          {group.items.map((item, i) => isGroup(item)
            ? <GroupEditor key={rowKey(item, i)} id={id} group={item} depth={depth + 1} suggestions={suggestions} onChange={(g) => set(i, g)} onRemove={() => set(i, null)} />
            : <Condition key={rowKey(item, i)} id={id} item={leaf(item)} onChange={(l) => set(i, l)} onRemove={() => set(i, null)} onDuplicate={() => onChange({ ...group, items: [...group.items.slice(0, i + 1), { ...leaf(item) }, ...group.items.slice(i + 1)] })} />)}
          <button type="button" ref={addRef} className="rb-add" aria-haspopup="menu" aria-keyshortcuts="/" onClick={showAdd}><Plus size={13} />Condition</button>
          <PopMenu at={at} onClose={() => setAt(null)} width={210}>
            {paletteOrder().map(([rule, l]) => <MenuItem key={l} onClick={() => add({ rule, enabled: !!rule })}>{l}</MenuItem>)}
            <div className="sep" role="separator" />
            <MenuItem icon={<FolderPlus size={14} />} disabled={depth >= 6} onClick={() => add({ op: group.op === "all" ? "any" : "all", items: [{ rule: "", enabled: false }] })}>Group</MenuItem>
            {savedGroups().map((g) => <div key={g.name} className="gx-saved"><MenuItem icon={<BookmarkPlus size={14} />} onClick={() => add(structuredClone(g.group))}>{g.name}</MenuItem>
              <button type="button" className="icon-btn" aria-label={`Delete saved ${g.name}`} title="Delete" onClick={() => { storeGroups(savedGroups().filter((x) => x.name !== g.name)); setAt(null); }}><X size={12} /></button></div>)}
            <div className="sep" role="separator" />
            <MenuItem icon={<BookmarkPlus size={14} />} disabled={!groupFormula(group)} onClick={() => { setAt(null); saveGroup(group); }}>Save these conditions</MenuItem>
            <MenuItem icon={<Code2 size={14} />} disabled={!groupFormula(group)} onClick={() => { setAt(null); void copyText(groupFormula(group)); }}>Copy as formula</MenuItem>
          </PopMenu>
        </div>
      ) : null}
    </div>
  );
}

function Condition({ id, item, onChange, onRemove, onDuplicate }: { id: string; item: Leaf; onChange: (l: Leaf) => void; onRemove: () => void; onDuplicate: () => void }) {
  const rows = fromFormula(item.rule);
  const row = rows && rows.length === 1 ? rows[0] : null;
  // An empty condition is stored switched off, so the rest of the rule keeps running while it is typed.
  const empty = !item.rule.trim(), on = empty || item.enabled !== false;
  const write = (rule: string) => onChange({ ...item, rule, enabled: rule.trim() ? on : false });
  const [at, setAt] = useState<MenuAt | null>(null);
  const side = (label: "Left" | "Right", key: "left" | "right", r: Row) => <span className="gx-side"><input className="input" list={`${id}-dl`} spellCheck={false} aria-label={label} value={r[key]} onChange={(e) => write(toFormula([{ ...r, [key]: e.target.value }]) || e.target.value)} /><Value of={r[key]} /></span>;
  return (
    <div className="gx-row" data-off={!on || undefined} data-empty={empty || undefined} style={row ? { "--l": `${row.left.length + 7}fr`, "--r": `${row.right.length + 7}fr` } as CSSProperties : undefined}>
      <Truth of={item.rule} on={on} onToggle={() => onChange({ ...item, enabled: !on })} />
      {row ? (
        <>
          {side("Left", "left", row)}
          <select className="input" aria-label="Operator" value={row.op} onChange={(e) => write(toFormula([{ ...row, op: e.target.value }]))}>
            {OPS.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
          </select>
          {side("Right", "right", row)}
        </>
      ) : <span className="gx-side gx-formula"><input className="input" list={`${id}-dl`} spellCheck={false} aria-label="Condition" placeholder="close > sma(close, 200)" value={item.rule} onChange={(e) => write(e.target.value)} /></span>}
      <button type="button" className="icon-btn gx-tools" title="Duplicate or remove" aria-label="Condition actions" aria-haspopup="menu" onClick={(e) => { const r = e.currentTarget.getBoundingClientRect(); setAt({ x: r.right - 150, y: r.bottom + 4 }); }}><MoreHorizontal size={14} /></button>
      <PopMenu at={at} onClose={() => setAt(null)} width={150}><MenuItem icon={<Copy size={13} />} onClick={onDuplicate}>Duplicate</MenuItem><MenuItem icon={<X size={14} />} onClick={onRemove}>Remove</MenuItem></PopMenu>
    </div>
  );
}

/** Every expression a rule shows a value for: its conditions and both sides of each comparison. */
export function traced(node: Item): string[] {
  if (isGroup(node)) return node.items.flatMap(traced);
  const { rule } = leaf(node), rows = fromFormula(rule);
  return [rule, ...(rows?.length === 1 ? [rows[0]!.left, rows[0]!.right] : [])].map((x) => x.trim()).filter((x) => x && !Number.isFinite(Number(x)));
}

/** Same as the server's group_formula: switched-off conditions and empty groups drop out. */
export function groupFormula(node: Item): string {
  if (!isGroup(node)) { const l = leaf(node); return l.enabled === false || !l.rule.trim() ? "" : `(${l.rule.trim()})`; }
  const parts = node.items.map(groupFormula).filter(Boolean);
  return parts.length ? `(${parts.join(node.op === "all" ? " & " : " | ")})` : "";
}

/** A flat formula as a group, or null when it is not a list of comparisons. */
export function toGroup(text: string): Group | null {
  const rows = fromFormula(text);
  if (!rows) return null;
  const any = rows.length > 1 && rows.slice(1).every((r) => r.join === "|");
  if (rows.length > 1 && !any && rows.slice(1).some((r) => r.join === "|")) return null;
  return { op: any ? "any" : "all", items: rows.map((r) => ({ rule: toFormula([{ ...r, join: "&" }]), enabled: true })) };
}

/** Condition kinds in the order set in Customise (B-135). */
export function paletteOrder(): [string, string][] {
  let order: string[] = [];
  try { order = (JSON.parse(localStorage.getItem("studio:build:defaults") ?? "{}") as { palette?: string[] }).palette ?? []; } catch { /* blocked */ }
  const at = (l: string) => { const i = order.indexOf(l); return i === -1 ? order.length + KINDS.findIndex(([, x]) => x === l) : i; };
  return [...KINDS].sort((a, b) => at(a[1]) - at(b[1]));
}
