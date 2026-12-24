"use client";

import type { Vela } from "@luxalgo/vela";
import { ChevronsDownUp, Eye, EyeOff, Lock, PanelTop, Plus, Rows3, Trash2, Unlock, X } from "lucide-react";
import { Fragment, useEffect, useMemo, useState, type ReactNode } from "react";
import { minMax } from "../build/devStats";
import type { DevPreview } from "../build/devTypes";
import type { Ohlcv } from "./bars";
import { load, store, toolName } from "./view";

export type SymRow = { n: number; pnl: number; wins: number; dd: number; peak: number; curve: number[] };
export type PlotRow = { name: string; value: string; color: string; hidden: boolean; own: boolean };
const signed = (v: number) => `${v >= 0 ? "+" : "−"}${Math.abs(v).toLocaleString("en-US", { maximumFractionDigits: 0 })}`;
const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

function Panel({ label, tabs, onClose, children }: { label: string; tabs?: ReactNode; onClose: () => void; children: ReactNode }) {
  return <aside className="ch-panel" aria-label={label}><header>{tabs ?? <b>{label}</b>}<button type="button" className="icon-btn" aria-label={`Close ${label.toLowerCase()}`} title="Close" onClick={onClose}><X size={14} /></button></header><div className="ch-panel-body">{children}</div></aside>;
}

/** Mean return of each calendar month over the bars on the chart, with how often it was positive. */
export function seasonality(bars: readonly Ohlcv[]) {
  const last = new Map<string, number>();
  for (const b of bars) last.set(new Date(b.time).toISOString().slice(0, 7), b.close);
  const months = [...last], by = Array.from({ length: 12 }, () => [] as number[]);
  months.forEach(([k, close], i) => { if (i) by[Number(k.slice(5)) - 1]!.push(close / months[i - 1]![1] - 1); });
  return by.map((r) => ({ n: r.length, mean: r.length ? r.reduce((a, x) => a + x, 0) / r.length : 0, up: r.length ? r.filter((x) => x > 0).length / r.length : 0 }));
}

const TABS = ["Symbols", "Months", "Regimes", "Season"] as const;
/** The run seen from the side: P&L per symbol, per month and per market regime, and the symbol's own seasonality. */
export function StatsPanel({ perSym, prev, symbol, current, bars, onPick, onGo, onClose }: { perSym: [string, SymRow][]; prev: DevPreview | null; symbol: string; current: string; bars: Ohlcv[]; onPick: (s: string) => void; onGo: (d: string) => void; onClose: () => void }) {
  const has = { Symbols: perSym.length > 0, Months: perSym.length > 0, Regimes: !!prev?.regime_pnl?.length, Season: true };
  const shown = TABS.filter((t) => has[t]), [pick, setTab] = useState<(typeof TABS)[number]>("Symbols"), tab = has[pick] ? pick : shown[0]!;
  // Symbol × month: summed trade return by exit month.
  const months = useMemo(() => {
    if (tab !== "Months") return null;
    const cols = [...new Set((prev?.trades ?? []).map((t) => String(t.exit_date).slice(0, 7)))].sort(), cell = new Map<string, number>();
    for (const t of prev?.trades ?? []) { const k = `${String(t.symbol ?? symbol).toUpperCase()}|${String(t.exit_date).slice(0, 7)}`; cell.set(k, (cell.get(k) ?? 0) + (Number(t.return) || 0)); }
    return { cols, cell, max: Math.max(1e-9, minMax([...cell.values()].map(Math.abs))[1]), rows: perSym.slice(0, 40).map(([k]) => k) };
  }, [tab, prev?.trades, perSym, symbol]);
  const season = useMemo(() => (tab === "Season" ? seasonality(bars) : []), [tab, bars]), top = Math.max(1e-9, ...season.map((m) => Math.abs(m.mean)));
  return (
    <Panel label="Statistics" onClose={onClose} tabs={<span className="ch-tabs" role="tablist">{shown.map((t) => <button key={t} type="button" role="tab" aria-selected={tab === t} onClick={() => setTab(t)}>{t}</button>)}</span>}>
      {tab === "Symbols" ? <table className="ch-table"><thead><tr><th>Symbol</th><th>Trades</th><th>P&L</th><th>Win</th><th>Max DD</th><th aria-label="Curve" /></tr></thead>
        <tbody>{perSym.map(([k, r]) => { const [lo, hi] = minMax(r.curve), span = hi - lo || 1; return (
          <tr key={k} aria-selected={k === current} onClick={() => onPick(k)}><td><button type="button" onClick={() => onPick(k)}>{k}</button></td><td>{r.n}</td><td className={r.pnl >= 0 ? "up" : "down"}>{signed(r.pnl)}</td><td>{r.n ? `${Math.round((r.wins / r.n) * 100)}%` : "–"}</td><td>{signed(r.dd)}</td>
            <td><svg viewBox="0 0 60 16" width="60" height="16" aria-hidden className={r.pnl >= 0 ? "up" : "down"}><polyline fill="none" stroke="currentColor" strokeWidth="1.2" points={r.curve.map((v, i) => `${(i / Math.max(1, r.curve.length - 1)) * 60},${15 - ((v - lo) / span) * 14}`).join(" ")} /></svg></td></tr>); })}</tbody></table> : null}
      {tab === "Months" && months ? <div className="dv-heat" style={{ gridTemplateColumns: `56px repeat(${months.cols.length}, minmax(8px, 22px))` }}>
        <span />{months.cols.map((c) => <span key={c} className="dv-heat-col">{c.endsWith("-01") ? c.slice(0, 4) : ""}</span>)}
        {months.rows.map((k) => <Fragment key={k}><b>{k}</b>{months.cols.map((c) => { const v = months.cell.get(`${k}|${c}`), t = `${k} ${c}: ${v == null ? "no trades" : `${(v * 100).toFixed(1)}%`}`; return <button key={c} type="button" title={t} aria-label={t} style={v == null ? undefined : { background: `color-mix(in oklab, var(${v >= 0 ? "--up" : "--down"}) ${Math.round(20 + 80 * Math.abs(v) / months.max)}%, transparent)` }} onClick={() => { onPick(k); const hit = (prev?.trades ?? []).find((x) => String(x.symbol ?? symbol).toUpperCase() === k && String(x.exit_date).startsWith(c)); if (hit) onGo(String(hit.entry_date)); }} />; })}</Fragment>)}
      </div> : null}
      {tab === "Regimes" ? <table className="ch-table"><thead><tr><th>At entry</th><th>Trades</th><th>P&L</th><th>Win</th><th>Days</th></tr></thead>
        <tbody>{(prev?.regime_pnl ?? []).map((r) => <tr key={r.regime}><td>{r.regime}</td><td>{r.trades}</td><td className={r.pnl >= 0 ? "up" : "down"}>{signed(r.pnl)}</td><td>{Math.round(r.win_rate * 100)}%</td><td>{r.days}</td></tr>)}</tbody></table> : null}
      {tab === "Season" ? <table className="ch-table ch-season"><thead><tr><th>{current}</th><th>Average</th><th aria-label="Bar" /><th>Up</th></tr></thead>
        <tbody>{season.map((m, i) => <tr key={MONTHS[i]}><td>{MONTHS[i]}</td><td className={m.mean >= 0 ? "up" : "down"}>{m.n ? `${m.mean >= 0 ? "+" : "−"}${Math.abs(m.mean * 100).toFixed(1)}%` : "–"}</td>
          <td><span><u className={m.mean >= 0 ? "up" : "down"} style={{ width: `${(Math.abs(m.mean) / top) * 50}%`, [m.mean >= 0 ? "left" : "right"]: "50%" }} /></span></td><td>{m.n ? `${Math.round(m.up * m.n)}/${m.n}` : "–"}</td></tr>)}</tbody></table> : null}
    </Panel>
  );
}

type Drawn = { id: string; type: string; visible?: boolean; locked?: boolean };
/** Everything drawn on the chart: the user's drawings, the code's plots and the panes, each with its own switches. */
export function ObjectsPanel({ chart, nameKey, plots, onHide, onColor, onOwn, onClose }: { chart: Vela; nameKey: string; plots: PlotRow[]; onHide: (n: string) => void; onColor: (n: string, c: string) => void; onOwn: (n: string) => void; onClose: () => void }) {
  const [, redraw] = useState(0), [names, setNames] = useState<Record<string, string>>(() => load(nameKey, {})), [naming, setNaming] = useState<string | null>(null), [sel, setSel] = useState<string[]>([]);
  useEffect(() => setNames(load(nameKey, {})), [nameKey]);
  useEffect(() => {
    const bump = () => redraw((n) => n + 1);
    const offs = [...(["drawing:created", "drawing:edited", "drawing:removed", "drawing:replaced", "drawing:history"] as const).map((e) => chart.on(e, bump)), chart.on("pane:changed", bump), chart.on("drawing:selected", (e) => setSel((e as { ids?: string[] }).ids ?? []))];
    return () => offs.forEach((off) => off());
  }, [chart]);
  const d = chart.drawings, drawn = (d.all() as unknown as Drawn[]).toReversed(), panes = chart.panes.list().filter((p) => p.kind === "study");
  const act = (f: () => void) => { f(); redraw((n) => n + 1); };
  const allHidden = drawn.length > 0 && drawn.every((x) => x.visible === false), allLocked = drawn.length > 0 && drawn.every((x) => x.locked);
  return (
    <Panel label="Objects" onClose={onClose}>
      {drawn.length ? <section><h5>Drawings<span>
        <button type="button" className="icon-btn" aria-pressed={allHidden} aria-label={allHidden ? "Show all drawings" : "Hide all drawings"} title={allHidden ? "Show all" : "Hide all"} onClick={() => act(() => drawn.forEach((x) => d.show(x.id, allHidden)))}>{allHidden ? <EyeOff size={14} /> : <Eye size={14} />}</button>
        <button type="button" className="icon-btn" aria-pressed={allLocked} aria-label={allLocked ? "Unlock all drawings" : "Lock all drawings"} title={allLocked ? "Unlock all" : "Lock all"} onClick={() => act(() => drawn.forEach((x) => d.lock(x.id, !allLocked)))}>{allLocked ? <Lock size={14} /> : <Unlock size={14} />}</button>
        <button type="button" className="icon-btn" aria-label="Delete all drawings" title="Delete all (undo with ⌘Z)" onClick={() => act(() => d.clear())}><Trash2 size={14} /></button></span></h5>
        {drawn.map((x) => <div key={x.id} className="ch-obj" data-on={sel.includes(x.id) || undefined} data-off={x.visible === false || undefined}>
          {naming === x.id ? <input className="input sm" autoFocus aria-label="Drawing name" defaultValue={names[x.id] ?? toolName(x.type)} onBlur={(e) => { const n = { ...names, [x.id]: e.currentTarget.value.trim() || toolName(x.type) }; setNames(n); store(nameKey, n); setNaming(null); }} onKeyDown={(e) => { if (e.key === "Enter") e.currentTarget.blur(); if (e.key === "Escape") { e.stopPropagation(); setNaming(null); } }} />
            : <button type="button" className="ch-obj-name" title="Double click to rename" onClick={() => d.select([x.id])} onDoubleClick={() => setNaming(x.id)}>{names[x.id] ?? toolName(x.type)}</button>}
          <button type="button" className="icon-btn" aria-label={x.visible === false ? "Show" : "Hide"} title={x.visible === false ? "Show" : "Hide"} onClick={() => act(() => d.show(x.id, x.visible === false))}>{x.visible === false ? <EyeOff size={14} /> : <Eye size={14} />}</button>
          <button type="button" className="icon-btn" aria-pressed={!!x.locked} aria-label={x.locked ? "Unlock" : "Lock"} title={x.locked ? "Unlock" : "Lock"} onClick={() => act(() => d.lock(x.id, !x.locked))}>{x.locked ? <Lock size={14} /> : <Unlock size={14} />}</button>
          <button type="button" className="icon-btn" aria-label="Delete" title="Delete" onClick={() => act(() => d.remove(x.id))}><Trash2 size={14} /></button>
        </div>)}</section> : null}
      {plots.length ? <section><h5>Plots</h5>{plots.map((p) => <div key={p.name} className="ch-obj" data-off={p.hidden || undefined}>
        <input type="color" aria-label={`${p.name} colour`} title="Colour" value={p.color} onChange={(e) => onColor(p.name, e.target.value)} />
        <span className="ch-obj-name" title={p.name}>{p.name}</span><output>{p.value}</output>
        <button type="button" className="icon-btn" aria-pressed={p.own} aria-label={p.own ? `Move ${p.name} onto price` : `Move ${p.name} to its own pane`} title={p.own ? "Move onto price" : "Move to its own pane"} onClick={() => onOwn(p.name)}>{p.own ? <Rows3 size={14} /> : <PanelTop size={14} />}</button>
        <button type="button" className="icon-btn" aria-label={p.hidden ? `Show ${p.name}` : `Hide ${p.name}`} title={p.hidden ? "Show" : "Hide"} onClick={() => onHide(p.name)}>{p.hidden ? <EyeOff size={14} /> : <Eye size={14} />}</button>
      </div>)}</section> : null}
      {panes.length ? <section><h5>Panes</h5>{panes.map((p) => <div key={p.id} className="ch-obj" data-off={p.collapsed || undefined}>
        <span className="ch-obj-name">{p.indicators.map((i) => i.title).join(", ")}</span>
        <button type="button" className="icon-btn" aria-label="Move pane up" title="Move up" onClick={() => act(() => chart.panes.move(p.id, "up"))}><Chev up /></button>
        <button type="button" className="icon-btn" aria-label="Move pane down" title="Move down" onClick={() => act(() => chart.panes.move(p.id, "down"))}><Chev /></button>
        <button type="button" className="icon-btn" aria-pressed={p.collapsed} aria-label={p.collapsed ? "Expand pane" : "Collapse pane"} title={p.collapsed ? "Expand" : "Collapse"} onClick={() => act(() => chart.panes.collapse(p.id, !p.collapsed))}><ChevronsDownUp size={14} /></button>
      </div>)}</section> : null}
      {!drawn.length && !plots.length && !panes.length ? <p className="ch-none">No drawings or plots yet</p> : null}
    </Panel>
  );
}
const Chev = ({ up }: { up?: boolean }) => <svg width="14" height="14" viewBox="0 0 14 14" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" aria-hidden><path d={up ? "M3.5 8.5 7 5l3.5 3.5" : "M3.5 5.5 7 9l3.5-3.5"} /></svg>;

/** Watchlist beside the full-page chart: the user's symbols with last close and day change, then the run's symbols. */
export function Watchlist({ watch, quotes, perSym, current, onPick, onChange }: { watch: string[]; quotes: Record<string, { last: number; chg: number }>; perSym: [string, SymRow][]; current: string; onPick: (s: string) => void; onChange: (w: string[]) => void }) {
  return (
    <aside className="ch-watch" aria-label="Watchlist">
      <form onSubmit={(e) => { e.preventDefault(); const i = e.currentTarget.elements.namedItem("sym") as HTMLInputElement, v = i.value.trim().toUpperCase(); if (v && !watch.includes(v)) onChange([...watch, v]); i.value = ""; }}>
        <input name="sym" className="input sm" placeholder="Add symbol" aria-label="Add symbol" /><button className="icon-btn" aria-label="Add to watchlist" title="Add"><Plus size={14} /></button>
      </form>
      <div>
        {watch.map((k) => { const q = quotes[k]; return (
          <div key={k} className="ch-watch-row" aria-selected={k === current}>
            <button type="button" onClick={() => onPick(k)}><b>{k}</b><span>{q ? q.last.toFixed(2) : ""}</span><span className={q ? (q.chg >= 0 ? "up" : "down") : ""}>{q ? `${q.chg >= 0 ? "+" : "−"}${Math.abs(q.chg * 100).toFixed(2)}%` : ""}</span></button>
            <button type="button" className="icon-btn" aria-label={`Remove ${k}`} title="Remove" onClick={() => onChange(watch.filter((w) => w !== k))}><X size={12} /></button>
          </div>); })}
        {perSym.length ? <><h5>This run</h5>{perSym.map(([k, r]) => <div key={k} className="ch-watch-row" aria-selected={k === current}><button type="button" onClick={() => onPick(k)}><b>{k}</b><span>{r.n}</span><span className={r.pnl >= 0 ? "up" : "down"}>{signed(r.pnl)}</span></button></div>)}</> : null}
      </div>
    </aside>
  );
}
