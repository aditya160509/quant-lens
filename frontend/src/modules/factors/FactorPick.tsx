"use client";

import { useRouter } from "next/navigation";
import { useDeferredValue, useEffect, useMemo, useRef, useState } from "react";
import { ChevronDown, Search } from "@/kit/icons";
import { Pick } from "@/modules/portfolio/views/parts";
import { ask, useFactor, useFactors, type About, type Listed } from "./api";

/** Opens the Factor page on one factor. */
export function useOpenFactor() {
  const router = useRouter(), set = useFactor((s) => s.set);
  return (key: string) => { set(key); router.push(`/factors/factor?f=${encodeURIComponent(key)}`); };
}

const fits = (f: Listed, words: string[]) => { const t = `${f.name} ${f.theme} ${f.paper} ${f.key}`.toLowerCase(); return words.every((w) => t.includes(w)); };

/** The name of the factor, and every other one behind it. */
export function FactorPick({ now }: { now: About | null }) {
  const [open, setOpen] = useState(false), id = useFactor((s) => s.id);
  return <><button type="button" className="fa-name" aria-haspopup="dialog" onClick={() => setOpen(true)}>{now?.name ?? id}<ChevronDown size={14} /></button>{open ? <Find current={id} onClose={() => setOpen(false)} /> : null}</>;
}

/** Search over the factors. `take` gets the one picked in place of opening its page, and only what is built here is offered then. */
export function Find({ current, onClose, take, any }: { current: string; onClose: () => void; take?: (f: Listed) => void; /** Published ones too. */ any?: boolean }) {
  const [q, setQ] = useState(""), [at, setAt] = useState(0), [where, setWhere] = useState<"usa" | "india">(current.includes("ind") && current.includes(":") ? "india" : "usa"), list = useRef<HTMLDivElement>(null), go = useOpenFactor(), all = useFactors(where), text = useDeferredValue(q);
  const rows = useMemo(() => { const words = text.toLowerCase().split(/\s+/).filter(Boolean); return (all.data ?? []).filter((f) => (!take || any || f.ours) && fits(f, words)); }, [all.data, any, take, text]);
  useEffect(() => { list.current?.querySelector("[aria-selected=true]")?.scrollIntoView({ block: "nearest" }); }, [at]);
  const pick = (f?: Listed) => { if (f?.ready) { if (take) take(f); else go(f.key); onClose(); } };
  return (
    <dialog className="ch-search fa-find" aria-label="Factor" ref={(d) => { if (d && !d.open) d.showModal(); }} onClose={onClose} onClick={(e) => { if (e.target === e.currentTarget) onClose(); }}>
      <label><Search size={16} aria-hidden /><input autoFocus aria-label="Search factors" placeholder="Name, theme or author" value={q} onChange={(e) => { setQ(e.target.value); setAt(0); }} onKeyDown={(e) => {
        if (e.key === "ArrowDown" || e.key === "ArrowUp") { e.preventDefault(); setAt((i) => Math.max(0, Math.min(rows.length - 1, i + (e.key === "ArrowDown" ? 1 : -1)))); }
        if (e.key === "Enter") { e.preventDefault(); pick(rows[at]); }
      }} />{take && !any ? null : <Pick label="Country" value={where} options={[["usa", "US"], ["india", "India"]]} onChange={(w) => { setWhere(w); setAt(0); }} />}</label>
      <div className="ch-search-list" role="listbox" aria-label="Factors" ref={list}>
        {rows.map((f, i) => (
          <div key={f.key} role="option" aria-selected={i === at} aria-disabled={!f.ready || undefined} onMouseMove={() => setAt(i)}>
            <button type="button" tabIndex={-1} disabled={!f.ready} onClick={() => pick(f)}><b>{f.name}</b><span>{f.theme}</span><span className="fa-paper">{f.ready ? (f.ours ? "Built here" : f.paper) : "Needs company figures"}</span></button>
          </div>
        ))}
        {all.data && !rows.length ? <p>Nothing matches {q}</p> : null}{all.error ? <p role="alert">{(all.error as Error).message}</p> : null}
      </div>
    </dialog>
  );
}

/** What a factor is, before its page has run. */
export const fetchAbout = (key: string) => ask<About>("GET", `/factors/${encodeURIComponent(key)}`);
