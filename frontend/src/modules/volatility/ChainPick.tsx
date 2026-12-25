"use client";

import { useQueryClient } from "@tanstack/react-query";
import { useRef } from "react";
import toast from "react-hot-toast";
import { Upload, X } from "@/kit/icons";
import { ask, useChains, useVol } from "./api";

type Brought = { key: string; rows: number; used: number; expiries: number; problems: { row: number; why: string }[]; problem_count: number };

/** Whose options the page is about, and a way to bring a chain of one's own. */
export function ChainPick() {
  const { chain, setChain } = useVol(), list = useChains(true).data ?? [], groups = [...new Set(list.map((c) => c.group))], input = useRef<HTMLInputElement>(null), cache = useQueryClient(), fresh = () => cache.invalidateQueries({ queryKey: ["volatility", "chains"] });
  const add = async (file?: File) => {
    if (!file) return;
    const body = new FormData(); body.append("file", file);
    try {
      const got = await ask<Brought>("POST", "/chains", body);
      await fresh(); setChain(got.key);
      toast.success(`${got.used} of ${got.rows} rows used, ${got.expiries} maturities${got.problem_count ? `. Left out: ${[...new Set(got.problems.map((p) => p.why))].join(", ")}` : ""}`, { duration: 7000 });
    } catch (e) { toast.error((e as Error).message, { duration: 9000 }); }
  };
  const drop = async () => { try { await ask("DELETE", `/chains/${chain}`); setChain("NIFTY"); await fresh(); } catch (e) { toast.error((e as Error).message); } };
  return <><select className="pf-name" aria-label="Options on" value={chain} onChange={(e) => setChain(e.target.value)}>{list.some((c) => c.key === chain) ? null : <option value={chain}>{chain}</option>}{groups.map((g) => <optgroup key={g} label={g}>{list.filter((c) => c.group === g).map((c) => <option key={c.key} value={c.key}>{c.name}</option>)}</optgroup>)}</select>
    {chain.startsWith("mine:") ? <button type="button" className="icon-btn" aria-label="Remove this file" title="Remove this file" onClick={() => void drop()}><X size={14} /></button> : null}
    <button type="button" className="btn sm ghost" onClick={() => input.current?.click()}><Upload size={13} />My chain</button><input ref={input} type="file" hidden accept=".csv,.tsv,.txt,.xlsx" onChange={(e) => { void add(e.target.files?.[0]); e.target.value = ""; }} /></>;
}
