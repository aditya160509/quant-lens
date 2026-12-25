"use client";

import { useDeferredValue, useEffect, useRef, useState } from "react";
import { create } from "zustand";
import { ChevronDown, Search } from "@/kit/icons";
import { useNames, useVol, type Subject } from "./api";

/** Kept outside the page, whose bar is made again when a run starts. */
export const useFind = create<{ open: boolean; set: (open: boolean) => void }>()((set) => ({ open: false, set: (open) => set({ open }) }));

/** The name the page is about, and every other one behind it. */
export function NamePick({ now }: { now: Subject | null }) {
  const { open, set } = useFind(), { name, setName } = useVol(), here = now?.text === name || now?.name === name ? now : null;
  return <><button type="button" className="fa-name" aria-haspopup="dialog" onClick={() => set(true)}>{here ? here.label : name}<ChevronDown size={14} /></button>{open ? <Find onClose={() => set(false)} take={setName} /> : null}</>;
}

/** Search over every name with prices. What is typed can also be a mix, such as 0.6 SPY + 0.4 TLT. */
export function Find({ onClose, take }: { onClose: () => void; take: (name: string) => void }) {
  const [q, setQ] = useState(""), [at, setAt] = useState(0), text = useDeferredValue(q), mix = /[+]|\s-\s|\d\s*\*?\s*[A-Za-z^]/.test(q.trim()), found = useNames(mix ? "" : text, !mix), list = useRef<HTMLDivElement>(null), rows = mix ? [] : found.data ?? [];
  useEffect(() => { list.current?.querySelector("[aria-selected=true]")?.scrollIntoView({ block: "nearest" }); }, [at]);
  const pick = (name?: string) => { if (name?.trim()) { take(name.trim()); onClose(); } };
  return (
    <dialog className="ch-search fa-find" aria-label="Name" ref={(d) => { if (d && !d.open) d.showModal(); }} onClose={onClose} onClick={(e) => { if (e.target === e.currentTarget) onClose(); }}>
      <label><Search size={16} aria-hidden /><input autoFocus aria-label="Search names" placeholder="AAPL, NIFTY, BTC, or 0.6 SPY + 0.4 TLT" value={q} onChange={(e) => { setQ(e.target.value); setAt(0); }} onKeyDown={(e) => {
        if (e.key === "ArrowDown" || e.key === "ArrowUp") { e.preventDefault(); setAt((i) => Math.max(0, Math.min(rows.length - 1, i + (e.key === "ArrowDown" ? 1 : -1)))); }
        if (e.key === "Enter") { e.preventDefault(); pick(mix ? q : rows[at]?.name); }
      }} /></label>
      <div className="ch-search-list" role="listbox" aria-label="Names" ref={list}>
        {mix ? <div role="option" aria-selected><button type="button" tabIndex={-1} onClick={() => pick(q)}><b>{q.trim()}</b><span>A mix</span></button></div> : null}
        {rows.map((f, i) => <div key={f.name} role="option" aria-selected={i === at} onMouseMove={() => setAt(i)}><button type="button" tabIndex={-1} onClick={() => pick(f.name)}><b>{f.name.replace("_", "-")}</b><span>{f.said}</span><span className="fa-paper">{f.family}</span></button></div>)}
        {!mix && found.data && !rows.length ? <p>Nothing matches {q}</p> : null}{found.error ? <p role="alert">{(found.error as Error).message}</p> : null}
      </div>
    </dialog>
  );
}
