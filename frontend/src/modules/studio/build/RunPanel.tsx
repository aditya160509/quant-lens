"use client";

import { Fragment, useMemo, useState } from "react";
import { minMax } from "./devStats";
import type { DevPreview } from "./devTypes";

export type SymRow = { n: number; pnl: number; wins: number; dd: number; peak: number; curve: number[] };
const signed = (v: number) => `${v >= 0 ? "+" : "-"}${Math.abs(v).toLocaleString("en-US", { maximumFractionDigits: 0 })}`;

/** Each name of a run with its trades, profit, wins, deepest fall and curve, most traded first. */
export function byName(prev: DevPreview | null, symbol: string): [string, SymRow][] {
  const m = new Map<string, SymRow>(), none = (): SymRow => ({ n: 0, pnl: 0, wins: 0, dd: 0, peak: 0, curve: [0] });
  for (const t of [...(prev?.trades ?? [])].sort((a, b) => String(a.exit_date).localeCompare(String(b.exit_date)))) { const k = String(t.symbol ?? symbol).toUpperCase(), r = m.get(k) ?? none(); r.n++; r.pnl += Number(t.pnl) || 0; if (Number(t.pnl) > 0) r.wins++; r.peak = Math.max(r.peak, r.pnl); r.dd = Math.min(r.dd, r.pnl - r.peak); r.curve.push(r.pnl); m.set(k, r); }
  // Counts come from the server when it sends them (exact for 4,000-name runs); the curve comes from the trades.
  for (const r of prev?.symbol_stats ?? []) m.set(r.symbol, { ...(m.get(r.symbol) ?? none()), n: r.trades, pnl: r.pnl, wins: r.wins, dd: r.max_dd });
  return [...m].sort((a, b) => b[1].n - a[1].n);
}

const TABS = ["Symbols", "Months", "Regimes"] as const;
/** The run seen from the side: profit by symbol, by month and by market regime. */
export function RunPanel({ perSym, prev, symbol, current, onPick, onGo }: { perSym: [string, SymRow][]; prev: DevPreview | null; symbol: string; current: string; onPick: (s: string) => void; onGo: (d: string) => void }) {
  const has = { Symbols: perSym.length > 0, Months: perSym.length > 0, Regimes: !!prev?.regime_pnl?.length }, shown = TABS.filter((t) => has[t]), [pick, setTab] = useState<(typeof TABS)[number]>("Symbols"), tab = has[pick] ? pick : shown[0];
  // Symbol × month: summed trade return by exit month.
  const months = useMemo(() => {
    if (tab !== "Months") return null;
    const cols = [...new Set((prev?.trades ?? []).map((t) => String(t.exit_date).slice(0, 7)))].sort(), cell = new Map<string, number>();
    for (const t of prev?.trades ?? []) { const k = `${String(t.symbol ?? symbol).toUpperCase()}|${String(t.exit_date).slice(0, 7)}`; cell.set(k, (cell.get(k) ?? 0) + (Number(t.return) || 0)); }
    return { cols, cell, max: Math.max(1e-9, minMax([...cell.values()].map(Math.abs))[1]), rows: perSym.slice(0, 40).map(([k]) => k) };
  }, [tab, prev?.trades, perSym, symbol]);
  if (!tab) return <p className="cht-none">No trades yet</p>;
  return <>
    <div className="ch-tabs" role="tablist">{shown.map((t) => <button key={t} type="button" role="tab" aria-selected={tab === t} onClick={() => setTab(t)}>{t}</button>)}</div>
    <div className="ch-panel-body">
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
    </div>
  </>;
}
