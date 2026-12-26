"use client";

import { useQuery } from "@tanstack/react-query";
import { useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { Plus, Search, X } from "@/kit/icons";
import { ask, type Name } from "./api";
import { desk, useDesk, visit } from "./desk";
import { usePref } from "./prefs";
import { addNative } from "./scripts";

const KINDS: [string, string][] = [["", "All"], ["share", "Shares"], ["fund", "Funds"], ["index", "Indices"], ["money", "Currencies"], ["goods", "Futures"], ["coin", "Crypto"], ["india", "India"], ["factor", "Factors"], ["reading", "Volatility"], ["portfolio", "My portfolios"]], WORD = Object.fromEntries(KINDS);
/** Finds a symbol, or takes a formula such as AAPL/MSFT, for the chart or to compare with it. */
export function Symbols() {
  const open = useDesk((s) => s.open === "symbols"), seed = useDesk((s) => s.seed) as { q?: string; compare?: boolean; pick?: (s: string) => void } | null, [q, setQ] = useState(""), [kind, setKind] = useState(""), [at, setAt] = useState(0), [recent, setRecent] = usePref<string[]>("recent", []), [apart, setApart] = useState(false), input = useRef<HTMLInputElement>(null), list = useRef<HTMLDivElement>(null);
  const found = useQuery({ queryKey: ["charts", "search", q, kind], enabled: open, queryFn: () => ask<{ names: Name[] }>(`/search?q=${encodeURIComponent(q)}&kind=${kind}&limit=${q ? 60 : 200}`).then((r) => r.names), placeholderData: (p) => p, staleTime: 60_000 }), formula = /[-+*/()].*[A-Z]/i.test(q) && /[A-Z0-9)]\s*[-+*/]\s*[A-Z0-9(]/i.test(q) && !/^[A-Z.]+-(USD|[A-Z])$/i.test(q), first: Name[] = !q && !kind && recent.length ? recent.map((s) => ({ symbol: s, name: "", kind: "" })) : [], rows: Name[] = [...(formula ? [{ symbol: q.toUpperCase().replace(/\s+/g, ""), name: "Formula", kind: "" }] : []), ...first, ...(found.data ?? []).filter((r) => !first.some((f) => f.symbol === r.symbol))];
  useEffect(() => { if (open) { setQ(seed?.q ?? ""); setKind(""); setAt(0); setApart(false); setTimeout(() => { input.current?.focus(); input.current?.setSelectionRange(99, 99); }, 0); } }, [open]); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => { setAt(0); list.current?.scrollTo({ top: 0 }); }, [q, kind]); useEffect(() => { list.current?.querySelector(`[data-i="${at}"]`)?.scrollIntoView({ block: "nearest" }); }, [at]); if (!open) return null; const close = () => desk().show(null);
  const take = (s: string) => { if (!s) return; setRecent((r) => [s, ...r.filter((x) => x !== s)].slice(0, 12)); if (seed?.pick) { seed.pick(s); close(); } else if (seed?.compare) addNative("compare", { symbol: `atlas:${s}`, ...(apart ? { scale: "own" } : {}) }); else { visit(s); close(); } };
  return createPortal(<div className="cht-veil" onMouseDown={(e) => e.target === e.currentTarget && close()}><div className="cht-window cht-find" role="dialog" aria-label={seed?.compare ? "Compare" : "Symbols"} onKeyDown={(e) => { if (e.key === "ArrowDown" || e.key === "ArrowUp") { e.preventDefault(); setAt((i) => Math.max(0, Math.min(rows.length - 1, i + (e.key === "ArrowDown" ? 1 : -1)))); } else if (e.key === "Enter") { e.preventDefault(); take(rows[at]?.symbol ?? q.trim().toUpperCase()); } else if (e.key === "Escape") { e.preventDefault(); close(); } }}>
    <header><Search size={15} /><input ref={input} value={q} onChange={(e) => setQ(e.target.value)} placeholder={seed?.compare ? "Compare with" : "Symbol, name or formula"} aria-label="Search" spellCheck={false} />{seed?.compare ? <label className="cht-apart"><input type="checkbox" checked={apart} onChange={(e) => setApart(e.target.checked)} />Own scale</label> : null}<button type="button" className="icon-btn" aria-label="Close" onClick={close}><X size={15} /></button></header>
    <div className="cht-kinds">{KINDS.map(([k, t]) => <button key={k} type="button" aria-pressed={kind === k} onClick={() => setKind(k)}>{t}</button>)}</div>
    <div className="cht-rows" ref={list}>{rows.map((r, i) => <div key={r.symbol} className="cht-row" data-i={i} data-on={i === at || undefined} onMouseEnter={() => setAt(i)}><button type="button" className="cht-add cht-found" onClick={() => take(r.symbol)}><b>{r.symbol}</b><span>{r.name}</span><i>{WORD[r.kind] ?? ""}</i></button>{!seed?.compare && !seed?.pick ? <button type="button" className="icon-btn" aria-label={`Compare with ${r.symbol}`} onClick={() => { addNative("compare", { symbol: `atlas:${r.symbol}` }); close(); }}><Plus size={14} /></button> : null}</div>)}{!rows.length && !found.isFetching ? <p className="cht-none">Nothing by that name</p> : null}</div>
  </div></div>, document.querySelector(".ws") ?? document.body);
}
/** Takes over the chart library's own symbol search wherever it would open. */
export function takeOver(host: HTMLElement) {
  const click = (e: MouseEvent) => { const t = e.target as HTMLElement, b = t.closest(".vela-widget-symbol, .vela-mb-symbol"), c = t.closest(".vela-widget-compare"); if (!b && !c) return; e.preventDefault(); e.stopImmediatePropagation(); desk().show("symbols", null, c ? { compare: true } : {}); };
  const key = (e: KeyboardEvent) => { if (e.ctrlKey || e.metaKey || e.altKey || !/^[a-z0^]$/i.test(e.key) || (e.target as HTMLElement).closest("input, textarea, select, [contenteditable], .monaco-editor") || desk().open) return; e.preventDefault(); e.stopImmediatePropagation(); desk().show("symbols", null, { q: e.key.toUpperCase() }); };
  host.addEventListener("click", click, true); host.addEventListener("keydown", key, true); return () => { host.removeEventListener("click", click, true); host.removeEventListener("keydown", key, true); };
}
