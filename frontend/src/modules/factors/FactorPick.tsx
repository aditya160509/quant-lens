"use client";

import { useRouter } from "next/navigation";
import { useDeferredValue, useEffect, useMemo, useRef, useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import toast from "react-hot-toast";
import { create } from "zustand";
import { ChevronDown, Search, Upload, X } from "@/kit/icons";
import { Pick } from "@/modules/portfolio/views/parts";
import { ask, sendFile, useFactor, useFactors, type About, type Listed, type ScoreFile } from "./api";

/** Opens the Factor page on one factor. */
export function useOpenFactor() {
  const router = useRouter(), set = useFactor((s) => s.set);
  return (key: string) => { set(key); router.push(`/factors/factor?f=${encodeURIComponent(key)}`); };
}

const fits = (f: Listed, words: string[]) => { const t = `${f.name} ${f.theme} ${f.paper} ${f.key}`.toLowerCase(); return words.every((w) => t.includes(w)); };

/** Kept outside the page, whose bar is made again when a run starts. */
export const useFind = create<{ open: boolean; set: (open: boolean) => void }>()((set) => ({ open: false, set: (open) => set({ open }) }));

/** The name of the factor, and every other one behind it. */
export function FactorPick({ now }: { now: About | null }) {
  const { open, set: setOpen } = useFind(), id = useFactor((s) => s.id);
  return <><button type="button" className="fa-name" aria-haspopup="dialog" onClick={() => setOpen(true)}>{now?.name ?? id}<ChevronDown size={14} /></button>{open ? <Find current={id} onClose={() => setOpen(false)} /> : null}</>;
}

/** Search over the factors. `take` gets the one picked in place of opening its page, and only what is built here is offered then. */
export function Find({ current, onClose, take, any }: { current: string; onClose: () => void; take?: (f: Listed) => void; /** Published ones too. */ any?: boolean }) {
  const [q, setQ] = useState(""), [at, setAt] = useState(0), [where, setWhere] = useState<"usa" | "india">(current.includes("ind") && current.includes(":") ? "india" : "usa"), list = useRef<HTMLDivElement>(null), input = useRef<HTMLInputElement>(null), go = useOpenFactor(), cache = useQueryClient(), [bad, setBad] = useState<ScoreFile["problems"]>([]), all = useFactors(where), text = useDeferredValue(q);
  const rows = useMemo(() => { const words = text.toLowerCase().split(/\s+/).filter(Boolean); return (all.data ?? []).filter((f) => (!take || any || f.ours) && fits(f, words)); }, [all.data, any, take, text]);
  useEffect(() => { list.current?.querySelector("[aria-selected=true]")?.scrollIntoView({ block: "nearest" }); }, [at]);
  /** One factor's returns, a date and a figure in each row. */
  const add = async (file?: File) => {
    if (!file) return;
    try {
      const got = await sendFile(file);
      if (got.kind !== "returns") { toast.error("These are scores by name. Open them in Test"); return; }
      await cache.invalidateQueries({ queryKey: ["factors"] });
      setBad(got.problems); setQ(got.name.replace(/\.[^.]+$/, "")); toast.success(`${got.rows} returns read`);
    } catch (e) { toast.error((e as Error).message); }
  };
  const drop = async (key: string) => { try { await ask("DELETE", `/${key.startsWith("file:") ? "files" : "hidden"}/${key.split(":")[1]}`); await cache.invalidateQueries({ queryKey: ["factors"] }); } catch (e) { toast.error((e as Error).message); } };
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
            {/^(hidden|file):/.test(f.key) && f.key !== current ? <button type="button" className="icon-btn" aria-label={`Remove ${f.name}`} title="Remove" onClick={() => void drop(f.key)}><X size={14} /></button> : null}
          </div>
        ))}
        {all.data && !rows.length ? <p>Nothing matches {q}</p> : null}{all.error ? <p role="alert">{(all.error as Error).message}</p> : null}
      </div>
      {take && !any ? null : <div className="fa-bring"><button type="button" className="btn sm ghost" onClick={() => input.current?.click()}><Upload size={13} />Returns from a file</button><input ref={input} type="file" hidden accept=".csv,.tsv,.txt,.xlsx" onChange={(e) => { void add(e.target.files?.[0]); e.target.value = ""; }} />{bad.length ? <details className="fa-problems"><summary>{bad.length === 1 ? "1 row" : `${bad.length} rows`} with a problem</summary><ul>{bad.map((b, i) => <li key={i}>{b.row ? `Row ${b.row}: ` : ""}{b.why}</li>)}</ul></details> : null}</div>}
    </dialog>
  );
}

/** What a factor is, before its page has run. */
export const fetchAbout = (key: string) => ask<About>("GET", `/factors/${encodeURIComponent(key)}`);
