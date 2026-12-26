"use client";

import { Check, X } from "@/kit/icons";
import { useEffect, useRef, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { studio } from "../api";

export type Found = { family: string; entry: string; exit: string; exits: Record<string, number>; sharpe: number | null; unseen_sharpe: number | null; trades: number; unseen_trades: number; total_return: number; max_drawdown: number; enough: boolean; held_up: boolean };
type Result = { rows: Found[]; tried: number; asked: number; effective: number; luck_sharpe: number | null; random: { as_good: number } | null; hold_sharpe: number | null; hold_unseen_sharpe: number | null; split_date: string; period: [string, string]; names: number; seconds: number };

const n2 = (v: number | null) => (v === null ? "–" : v.toFixed(2));
const pc = (v: number) => `${(v * 100).toFixed(0)}%`;
const STOPS: Record<string, (v: number) => string> = { stop: (v) => `stop ${pc(v)}`, stop_atr: (v) => `stop ${v} ATR`, target: (v) => `target ${pc(v)}`, trail: (v) => `trail ${pc(v)}`, time_stop: (v) => `${v} bars` };
const exitText = (r: Found) => [r.exit, ...Object.entries(r.exits).filter(([k, v]) => v && STOPS[k]).map(([k, v]) => STOPS[k]!(v))].filter(Boolean).join(", ") || "none";

/** Rule finder (B-118): ranks on the first 70% of the period and puts the unseen rest, and what luck alone would reach, beside every rule. */
export function Finder({ spec, strategyId, symbols, onUse, onClose }: { spec: Record<string, unknown>; strategyId?: string; symbols: string; onUse: (r: Found) => void; onClose: () => void }) {
  const ref = useRef<HTMLDialogElement>(null);
  const [names, setNames] = useState(symbols);
  const [n, setN] = useState(200);
  const [keep, setKeep] = useState<"" | "entry" | "exit">("");
  const [off, setOff] = useState<string[]>([]);
  const [out, setOut] = useState<Result | null>(null);
  const [error, setError] = useState<string | null>(null);
  const run = useRef<AbortController | null>(null);
  const [busy, setBusy] = useState(false);
  const { data } = useQuery({ queryKey: ["studio", "find"], queryFn: () => studio<{ families: string[] }>("GET", "/build/find"), staleTime: Infinity });
  useEffect(() => { ref.current?.showModal(); return () => run.current?.abort(); }, []);
  const go = () => {
    run.current?.abort(); const ac = run.current = new AbortController();
    setBusy(true); setError(null);
    const list = names.toUpperCase().split(/[\s,;]+/).filter(Boolean);
    void studio<Result>("POST", "/build/find", { spec, strategy_id: strategyId, n, keep: keep || null, families: (data?.families ?? []).filter((f) => !off.includes(f)), settings: { ...(list.length ? { symbols: list } : { top_n: 50 }), benchmark: "" } }, ac.signal)
      .then(setOut, (e: Error) => { if (!ac.signal.aborted) setError(e.message); }).finally(() => { if (run.current === ac) setBusy(false); });
  };
  return (
    <dialog ref={ref} className="sh-import fx" aria-label="Find rules" onClose={onClose} onClick={(e) => { if (e.target === e.currentTarget) e.currentTarget.close(); }}>
      <header><h3>Find rules</h3><button type="button" className="icon-btn" aria-label="Close" onClick={() => ref.current?.close()}><X size={15} /></button></header>
      <form onSubmit={(e) => { e.preventDefault(); go(); }}>
        <label className="bd-num fx-names"><span>Symbols</span><input className="input" value={names} placeholder="Top 50 by liquidity" onChange={(e) => setNames(e.target.value)} /></label>
        <label className="bd-num"><span>Search</span><select className="input" value={keep} onChange={(e) => setKeep(e.target.value as typeof keep)}><option value="">Entries and exits</option><option value="entry">Exits for my entry</option><option value="exit">Entries for my exit</option></select></label>
        <label className="bd-num"><span>Rules to try</span><select className="input" value={n} onChange={(e) => setN(+e.target.value)}>{[50, 100, 200, 400].map((x) => <option key={x}>{x}</option>)}</select></label>
        <button className="btn primary" disabled={busy}>{busy ? "Searching…" : "Search"}</button>
      </form>
      {keep === "entry" ? null : <div className="dv-chips" role="group" aria-label="Entry styles">{(data?.families ?? []).map((f) => <button key={f} type="button" className="pill" aria-pressed={!off.includes(f)} onClick={() => setOff((x) => (x.includes(f) ? x.filter((y) => y !== f) : [...x, f]))}>{f}</button>)}</div>}
      {error ? <p className="bd-find error" role="alert"><b>Search failed</b>{error}</p> : null}
      {out ? <>
        <dl className="fx-facts">
          <div><dt>Tried</dt><dd>{out.tried}{out.tried < out.asked ? ` of ${out.asked}` : ""}</dd></div>
          <div><dt>Luck alone reaches</dt><dd>{n2(out.luck_sharpe)}</dd></div>
          {out.random ? <div><dt>Random does as well</dt><dd>{out.random.as_good < 0.01 ? "under 1%" : pc(out.random.as_good)}</dd></div> : null}
          <div><dt>Holding the names</dt><dd>{n2(out.hold_sharpe)}, then {n2(out.hold_unseen_sharpe)}</dd></div>
          <div><dt>Unseen from</dt><dd>{out.split_date}</dd></div>
          <div><dt>Beat both</dt><dd>{out.rows.filter((r) => r.held_up).length}</dd></div>
        </dl>
        <div className="fx-table"><table className="vt-table">
          <thead><tr><th aria-label="Beat luck and holding" /><th>Buy when</th><th>Exit</th><th>Sharpe</th><th>Unseen</th><th>Trades</th><th>Worst fall</th><th /></tr></thead>
          <tbody>{out.rows.slice(0, 100).map((r, i) => (
            <tr key={i} data-few={!r.enough || undefined}>
              <td>{r.held_up ? <Check size={14} className="st-up" aria-label="Yes" /> : null}</td><td><code>{r.entry}</code></td><td><code>{exitText(r)}</code></td>
              <td className="num">{n2(r.sharpe)}</td><td className="num">{n2(r.unseen_sharpe)}</td><td className="num">{r.trades + r.unseen_trades}</td><td className="num">{pc(r.max_drawdown)}</td>
              <td><button type="button" className="btn sm" onClick={() => { onUse(r); ref.current?.close(); }}>Use</button></td>
            </tr>))}</tbody>
        </table></div>
      </> : null}
    </dialog>
  );
}
