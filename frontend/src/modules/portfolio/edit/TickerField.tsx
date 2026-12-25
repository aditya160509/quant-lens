"use client";

import { useQuery } from "@tanstack/react-query";
import { useDeferredValue, useId, useState } from "react";
import { Plus } from "@/kit/icons";
import { searchTickers } from "../api";

/** Type a ticker, press Enter. The exact one comes first, then those that begin with it. */
export function TickerField({ label, onPick }: { label: string; onPick: (symbol: string) => void }) {
  const [text, setText] = useState(""), [at, setAt] = useState(0), q = useDeferredValue(text.trim()), id = useId();
  const hits = useQuery({ queryKey: ["portfolio-tickers", q], enabled: q.length > 0, queryFn: () => searchTickers(q), staleTime: Infinity }).data ?? [], list = text.trim() ? hits : [];
  const take = (s: string | undefined) => { if (!s) return; onPick(s); setText(""); setAt(0); };
  return (
    <div className="pf-find">
      <Plus size={13} aria-hidden /><input className="input sm" role="combobox" aria-expanded={list.length > 0} aria-controls={id} aria-label={label} placeholder={label} autoComplete="off" spellCheck={false} value={text}
        onChange={(e) => { setText(e.target.value); setAt(0); }} onBlur={() => setTimeout(() => setText(""), 150)}
        onKeyDown={(e) => { if (e.key === "Enter") { e.preventDefault(); take(list[at]?.symbol); } else if (e.key === "ArrowDown" || e.key === "ArrowUp") { e.preventDefault(); setAt((i) => (i + (e.key === "ArrowDown" ? 1 : -1) + list.length) % Math.max(1, list.length)); } else if (e.key === "Escape" && text) { e.stopPropagation(); setText(""); } }} />
      {list.length ? <ul id={id} role="listbox" aria-label="Tickers">{list.map((s, i) => <li key={s.symbol} role="option" aria-selected={i === at} onPointerDown={(e) => { e.preventDefault(); take(s.symbol); }}>{s.name}</li>)}</ul>
        : q && hits.length === 0 && text ? <ul id={id}><li data-none>No prices for {text.toUpperCase()}</li></ul> : null}
    </div>
  );
}
