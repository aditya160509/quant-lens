"use client";

import { GitCompareArrows, Search, Star } from "@/kit/icons";
import { useEffect, useRef, useState } from "react";
import { studio } from "../api";

type Row = { symbol: string; name?: string; first?: string; last?: string };

/** Pick a symbol: type anywhere on the chart, Enter opens the first match. Without a query it lists the run's symbols and the watchlist. */
export function SymbolSearch({ seed, current, held, watch, compare, onPick, onCompare, onWatch, onClose }: {
  seed: string; current: string; held: string[]; watch: string[]; compare: string[]; onPick: (s: string) => void; onCompare: (s: string) => void; onWatch: (s: string) => void; onClose: () => void;
}) {
  const [q, setQ] = useState(seed), [at, setAt] = useState(0), [found, setFound] = useState<Row[] | null>(null);
  const list = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!q.trim()) { setFound(null); return; }
    const request = new AbortController();
    const t = setTimeout(() => void studio<{ symbols: Row[] }>("GET", `/data/symbols?q=${encodeURIComponent(q.trim())}&limit=30&own=true`, undefined, request.signal).then((r) => {
      const w = q.trim().toUpperCase(), rank = (s: string) => (s === w ? 0 : s.startsWith(w) ? 1 : 2);
      setFound(r.symbols.toSorted((a, b) => rank(a.symbol) - rank(b.symbol) || a.symbol.localeCompare(b.symbol)));
    }, () => { if (!request.signal.aborted) setFound([]); }), 90);
    return () => { clearTimeout(t); request.abort(); };
  }, [q]);
  useEffect(() => setAt(0), [q]);
  useEffect(() => { list.current?.querySelector("[aria-selected=true]")?.scrollIntoView({ block: "nearest" }); }, [at]);
  const rows: Row[] = found ?? [...new Set([current, ...held, ...watch, "SPY", "QQQ"].filter(Boolean))].map((symbol) => ({ symbol }));
  const pick = (s?: string) => { if (s) { onPick(s); onClose(); } };
  return (
    <dialog className="ch-search" aria-label="Symbol" ref={(d) => { if (d && !d.open) d.showModal(); }} onClose={onClose} onClick={(e) => { if (e.target === e.currentTarget) onClose(); }}>
      <label><Search size={16} aria-hidden /><input autoFocus aria-label="Search symbols" placeholder="Symbol" value={q} onFocus={(e) => e.currentTarget.setSelectionRange(99, 99)} onChange={(e) => setQ(e.target.value.toUpperCase())} onKeyDown={(e) => {
        if (e.key === "ArrowDown" || e.key === "ArrowUp") { e.preventDefault(); setAt((i) => Math.max(0, Math.min(rows.length - 1, i + (e.key === "ArrowDown" ? 1 : -1)))); }
        if (e.key === "Enter") { e.preventDefault(); pick(rows[at]?.symbol ?? (found === null ? q.trim() : undefined)); }
      }} /></label>
      <div className="ch-search-list" role="listbox" aria-label="Symbols" ref={list}>
        {rows.map((r, i) => (
          <div key={r.symbol} role="option" aria-selected={i === at} onMouseMove={() => setAt(i)}>
            <button type="button" tabIndex={-1} onClick={() => pick(r.symbol)}><b>{r.symbol}</b>{r.name ? <span>{r.symbol.startsWith("V:") ? r.name : r.symbol.startsWith("F:") ? `${r.name}, a factor` : `${r.name}, your portfolio`}</span> : r.first ? <span>{r.first.slice(0, 4)} to {r.last?.slice(0, 4)}</span> : null}</button>
            <button type="button" className="icon-btn" aria-pressed={watch.includes(r.symbol)} aria-label={`${watch.includes(r.symbol) ? "Remove" : "Add"} ${r.symbol} ${watch.includes(r.symbol) ? "from" : "to"} watchlist`} title="Watchlist" onClick={() => onWatch(r.symbol)}><Star size={14} /></button>
            <button type="button" className="icon-btn" aria-pressed={compare.includes(r.symbol)} disabled={r.symbol === current} aria-label={`Compare with ${r.symbol}`} title="Compare" onClick={() => onCompare(r.symbol)}><GitCompareArrows size={14} /></button>
          </div>
        ))}
        {found && !found.length ? <p>No symbol matches {q}</p> : null}
      </div>
    </dialog>
  );
}
