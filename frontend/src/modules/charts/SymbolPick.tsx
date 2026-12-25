"use client";

import { useQuery } from "@tanstack/react-query";
import { useEffect, useRef, useState } from "react";
import { Check, Search } from "@/kit/icons";
import { type MenuAt, PopMenu } from "@/workspace/ui";
import { ask, type Name } from "./api";

/** A search over every symbol that takes one after another. */
export function SymbolPick({ at, onClose, onPick, has = [] }: { at: MenuAt | null; onClose: () => void; onPick: (s: string) => void; has?: string[] }) {
  const [q, setQ] = useState(""), [i, setI] = useState(0), input = useRef<HTMLInputElement>(null), found = useQuery({ queryKey: ["charts", "search", q], enabled: !!at, queryFn: () => ask<{ names: Name[] }>(`/search?q=${encodeURIComponent(q)}&limit=30`).then((r) => r.names), placeholderData: (p) => p, staleTime: 60_000 }), rows = found.data ?? [];
  useEffect(() => { if (at) { setQ(""); setI(0); setTimeout(() => input.current?.focus(), 0); } }, [at]); useEffect(() => setI(0), [q]);
  return <PopMenu at={at} onClose={onClose} width={300} sticky><div className="cht-pick" onKeyDown={(e) => { if (e.key === "ArrowDown" || e.key === "ArrowUp") { e.preventDefault(); e.stopPropagation(); setI((n) => Math.max(0, Math.min(rows.length - 1, n + (e.key === "ArrowDown" ? 1 : -1)))); } else if (e.key === "Enter") { e.preventDefault(); const s = rows[i]?.symbol ?? q.trim().toUpperCase(); if (s) onPick(s); } }}><label><Search size={14} /><input ref={input} value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search" aria-label="Search symbols" spellCheck={false} /></label>
    <div>{rows.map((r, n) => <button key={r.symbol} type="button" data-on={n === i || undefined} onMouseEnter={() => setI(n)} onClick={() => onPick(r.symbol)}><b>{r.symbol}</b><span>{r.name}</span>{has.includes(r.symbol) ? <Check size={13} /> : null}</button>)}</div></div></PopMenu>;
}
