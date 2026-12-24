"use client";

import { ArrowDown, ArrowUp, MoreHorizontal, Plus, X } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { MenuItem, PopMenu, type MenuAt } from "@/workspace/ui";
import { studio } from "../api";
import { Row } from "./fields";

type Weight = "equal" | "fixed" | "inverse_vol";
export type TreeNode =
  | { type: "asset"; symbol: string }
  | { type: "group"; name: string; weight: Weight; shares: number[]; window: number; children: TreeNode[] }
  | { type: "if"; rule: string; symbol: string; then: TreeNode[]; otherwise: TreeNode[] }
  | { type: "filter"; by: string; pick: "top" | "bottom"; count: number; weight: "equal" | "inverse_vol"; window: number; symbols: string[] };
type GroupNode = Extract<TreeNode, { type: "group" }>;
export type Tree = { root: GroupNode; schedule: string; corridor: number; invested: number };

const group = (children: TreeNode[] = []): GroupNode => ({ type: "group", name: "", weight: "equal", shares: [], window: 20, children });
const NEW: [string, () => TreeNode][] = [
  ["Symbol", () => ({ type: "asset", symbol: "SPY" })],
  ["Group", () => group()],
  ["If / else", () => ({ type: "if", rule: "close > sma(close, 200)", symbol: "SPY", then: [], otherwise: [] })],
  ["Ranked filter", () => ({ type: "filter", by: "roc(close, 126)", pick: "top", count: 1, weight: "equal", window: 20, symbols: ["SPY", "QQQ", "IWM"] })],
];
const SCHEDULES: [string, string][] = [["daily", "Every session"], ["week_start", "Week start"], ["week_end", "Week end"], ["month_start", "Month start"], ["month_end", "Month end"], ["quarter_start", "Quarter start"], ["quarter_end", "Quarter end"], ["year_start", "Year start"]];
export const BLANK_TREE: Tree = { schedule: "month_start", corridor: 0, invested: 0.98, root: group([
  { type: "if", rule: "close > sma(close, 200)", symbol: "SPY", then: [{ type: "filter", by: "roc(close, 126)", pick: "top", count: 1, weight: "equal", window: 20, symbols: ["SPY", "QQQ", "IWM"] }], otherwise: [{ type: "asset", symbol: "TLT" }] },
]) };

const even = (n: number) => Array.from({ length: n }, (_, i) => (i === n - 1 ? +(1 - Math.floor(100 / n) / 100 * (n - 1)).toFixed(2) : Math.floor(100 / n) / 100));
/** A group's shares follow its children: an added item starts at zero, a removed one takes its share with it. */
const withChildren = (g: GroupNode, children: TreeNode[], shares: number[]): GroupNode => ({ ...g, children, shares: g.weight === "fixed" ? shares : [] });

/** Text that commits on blur or Enter, so half-typed symbols and formulas never reach the server. */
function Text({ value, label, onCommit, className = "", list }: { value: string; label: string; onCommit: (v: string) => void; className?: string; list?: string }) {
  const [text, setText] = useState(value);
  useEffect(() => setText(value), [value]);
  const commit = () => { const v = text.trim(); if (!v) setText(value); else if (v !== value) onCommit(v); };
  return <input className={`input ${className}`} aria-label={label} spellCheck={false} list={list} value={text} onChange={(e) => setText(e.target.value)} onBlur={commit} onKeyDown={(e) => { if (e.key === "Enter") commit(); }} />;
}
const Int = ({ value, label, min, max, onChange, suffix }: { value: number; label: string; min: number; max: number; onChange: (v: number) => void; suffix?: string }) =>
  <label className="tx-num"><input className="input" type="number" aria-label={label} min={min} max={max} value={value} onChange={(e) => { const v = Number(e.target.value); if (Number.isFinite(v) && v >= min && v <= max) onChange(v); }} />{suffix ? <span>{suffix}</span> : null}</label>;

/** A list of items with one menu to add the next, used by groups and both sides of a branch. */
function Items({ items, onChange, shares, onShares, lists }: { items: TreeNode[]; onChange: (next: TreeNode[], shares: number[]) => void; shares?: number[]; onShares?: (s: number[]) => void; lists: string }) {
  const [at, setAt] = useState<MenuAt | null>(null);
  const [menu, setMenu] = useState<{ i: number; x: number; y: number } | null>(null), m = menu?.i ?? 0;
  const sh = shares ?? [];
  const swap = <T,>(xs: T[], i: number, j: number) => { const next = [...xs]; [next[i], next[j]] = [next[j]!, next[i]!]; return next; };
  return (
    <div className="tx-items">
      {items.map((node, i) => (
        <div key={i} className="tx-item">
          {shares ? <Int label={`Share of item ${i + 1}`} min={0} max={100} value={+((sh[i] ?? 0) * 100).toFixed(2)} suffix="%" onChange={(v) => onShares?.(sh.map((s, k) => (k === i ? v / 100 : s)))} /> : null}
          <NodeEditor node={node} lists={lists} onChange={(n) => onChange(items.map((x, k) => (k === i ? n : x)), sh)} />
          <button type="button" className="icon-btn tx-more" aria-label={`Item ${i + 1} actions`} title="Move or remove" aria-haspopup="menu" onClick={(e) => { const r = e.currentTarget.getBoundingClientRect(); setMenu({ i, x: r.right - 150, y: r.bottom + 4 }); }}><MoreHorizontal size={14} /></button>
        </div>
      ))}
      {items.length ? null : <span className="tx-cash">Cash</span>}
      <button type="button" className="rb-add" aria-haspopup="menu" onClick={(e) => { const r = e.currentTarget.getBoundingClientRect(); setAt({ x: r.left, y: r.bottom + 4 }); }}><Plus size={13} />Add</button>
      <PopMenu at={menu} onClose={() => setMenu(null)} width={150}>
        <MenuItem icon={<ArrowUp size={14} />} disabled={!m} onClick={() => onChange(swap(items, m, m - 1), swap(sh, m, m - 1))}>Move up</MenuItem>
        <MenuItem icon={<ArrowDown size={14} />} disabled={m >= items.length - 1} onClick={() => onChange(swap(items, m, m + 1), swap(sh, m, m + 1))}>Move down</MenuItem>
        <MenuItem icon={<X size={14} />} onClick={() => onChange(items.filter((_, k) => k !== m), sh.filter((_, k) => k !== m))}>Remove</MenuItem>
      </PopMenu>
      <PopMenu at={at} onClose={() => setAt(null)} width={170}>{NEW.map(([label, make]) => <MenuItem key={label} onClick={() => { setAt(null); onChange([...items, make()], [...sh, 0]); }}>{label}</MenuItem>)}</PopMenu>
    </div>
  );
}

function NodeEditor({ node, onChange, lists }: { node: TreeNode; onChange: (n: TreeNode) => void; lists: string }) {
  if (node.type === "asset") return <Text className="tx-sym" label="Symbol" value={node.symbol} onCommit={(v) => onChange({ ...node, symbol: v.toUpperCase() })} />;
  if (node.type === "group") return <GroupEditor node={node} onChange={onChange} lists={lists} />;
  if (node.type === "if") return (
    <div className="tx-node">
      <div className="tx-row"><b>If</b><Text className="tx-sym" label="Symbol the rule reads" value={node.symbol} onCommit={(v) => onChange({ ...node, symbol: v.toUpperCase() })} />
        <Text className="tx-rule" label="Rule" list={lists} value={node.rule} onCommit={(rule) => onChange({ ...node, rule })} /></div>
      <Items items={node.then} lists={lists} onChange={(then) => onChange({ ...node, then })} />
      <div className="tx-row"><b>Else</b></div>
      <Items items={node.otherwise} lists={lists} onChange={(otherwise) => onChange({ ...node, otherwise })} />
    </div>
  );
  return (
    <div className="tx-node">
      <div className="tx-row">
        <select className="input" aria-label="Best or worst" value={node.pick} onChange={(e) => onChange({ ...node, pick: e.target.value as "top" | "bottom" })}><option value="top">Top</option><option value="bottom">Bottom</option></select>
        <Int label="How many" min={1} max={100} value={node.count} onChange={(count) => onChange({ ...node, count })} />
        <span>by</span><Text className="tx-rule" label="Rank by" list={lists} value={node.by} onCommit={(by) => onChange({ ...node, by })} />
        <select className="input" aria-label="Weight" value={node.weight} onChange={(e) => onChange({ ...node, weight: e.target.value as "equal" })}><option value="equal">Equal</option><option value="inverse_vol">Calmer gets more</option></select>
        {node.weight === "inverse_vol" ? <Int label="Volatility window" min={5} max={500} value={node.window} suffix="bars" onChange={(window) => onChange({ ...node, window })} /> : null}
      </div>
      <Text label="Symbols to rank" value={node.symbols.join(" ")} onCommit={(v) => onChange({ ...node, symbols: v.toUpperCase().split(/[\s,;]+/).filter(Boolean) })} />
    </div>
  );
}

function GroupEditor({ node, onChange, lists, root }: { node: GroupNode; onChange: (n: GroupNode) => void; lists: string; root?: boolean }) {
  const total = node.shares.reduce((a, b) => a + b, 0);
  return (
    <div className={root ? "tx-root" : "tx-node"}>
      <div className="tx-row">
        {root ? null : <input className="input tx-name" aria-label="Group name" placeholder="Group" value={node.name} onChange={(e) => onChange({ ...node, name: e.target.value })} />}
        <select className="input" aria-label="Weight" value={node.weight} onChange={(e) => { const weight = e.target.value as Weight; onChange({ ...node, weight, shares: weight === "fixed" ? even(node.children.length) : [] }); }}>
          <option value="equal">Equal weight</option><option value="fixed">Fixed weights</option><option value="inverse_vol">Calmer gets more</option></select>
        {node.weight === "inverse_vol" ? <Int label="Volatility window" min={5} max={500} value={node.window} suffix="bars" onChange={(window) => onChange({ ...node, window })} /> : null}
        {node.weight === "fixed" ? <span className={total > 1.0001 ? "st-down" : undefined}>{Math.round(total * 100)}%{total < 0.9999 ? `, ${Math.round((1 - total) * 100)}% cash` : ""}</span> : null}
      </div>
      <Items items={node.children} lists={lists} shares={node.weight === "fixed" ? node.shares : undefined} onShares={(shares) => onChange({ ...node, shares })} onChange={(children, shares) => onChange(withChildren(node, children, shares))} />
    </div>
  );
}

/** Allocation mode (B-115): the tree is edited here and the server writes the Python it runs as. */
export function TreeEditor({ tree, suggestions, onChange }: { tree: Tree; suggestions: string[]; onChange: (tree: Tree, code: string) => void }) {
  const [draft, setDraft] = useState(tree);
  const [error, setError] = useState<string | null>(null);
  const sent = useRef(0);
  useEffect(() => setDraft(tree), [tree]);
  const set = (next: Tree) => {
    setDraft(next);
    const n = ++sent.current;
    void studio<{ code: string }>("POST", "/build/tree", next).then((r) => { if (n === sent.current) { setError(null); onChange(next, r.code); } },
      (e: Error) => { if (n === sent.current) setError(e.message); });
  };
  return (
    <div className="tx">
      <datalist id="tx-formulas">{suggestions.map((s) => <option key={s} value={s} />)}</datalist>
      <GroupEditor root node={draft.root} lists="tx-formulas" onChange={(root) => set({ ...draft, root })} />
      <Row label="Rebalance"><select className="input" aria-label="Rebalance" value={draft.schedule} onChange={(e) => set({ ...draft, schedule: e.target.value })}>{SCHEDULES.map(([v, l]) => <option key={v} value={v}>{l}</option>)}</select></Row>
      <Row label="Leave alone within"><Int label="Drift allowed before trading" min={0} max={50} value={+(draft.corridor * 100).toFixed(2)} suffix="%" onChange={(v) => set({ ...draft, corridor: v / 100 })} /></Row>
      <Row label="Invested"><Int label="Share of equity invested" min={1} max={100} value={+(draft.invested * 100).toFixed(2)} suffix="%" onChange={(v) => set({ ...draft, invested: v / 100 })} /></Row>
      {error ? <p className="bd-find error" role="alert"><b>Not applied</b>{error}</p> : null}
    </div>
  );
}
