"use client";

import { useQuery } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { useActive, useCards } from "@/modules/portfolio/api";
import type { FeatureRun } from "@/modules/research/ResearchApp";
import { Plus, X } from "@/kit/icons";
import { ask, useFactors } from "./api";
import { Find } from "./FactorPick";

type Field = { value: unknown; onChange: (v: unknown) => void };
/** One of the portfolios saved in Portfolio. */
export function SavedPortfolio({ value, onChange }: Field) {
  const cards = useCards().data?.filter((c) => c.holdings) ?? [];
  return <select className="input" aria-label="Portfolio" value={String(value ?? "")} onChange={(e) => onChange(e.target.value)}><option value="">None</option>{cards.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}</select>;
}
export function SectorSelect({ value, onChange }: Field) {
  const q = useQuery({ queryKey: ["factors", "sectors"], staleTime: Infinity, queryFn: () => ask<{ sectors: string[] }>("GET", "/sectors") });
  return <select className="input" aria-label="Sector" value={String(value ?? "")} onChange={(e) => onChange(e.target.value)}><option value="">All</option>{q.data?.sectors.map((s) => <option key={s} value={s}>{s}</option>)}</select>;
}

/** Factors of the library, added one at a time. */
export function FactorList({ field, value, onChange }: Field & { field: { label: string } }) {
  const [find, setFind] = useState(false), list = useFactors("usa"), keys = String(value ?? "").split(",").map((k) => k.trim()).filter(Boolean);
  return <div className="fa-parts" role="group" aria-label={field.label}>{keys.map((k) => { const name = list.data?.find((f) => f.key === k)?.name ?? k; return <span key={k} className="fa-part"><span>{name}</span><button type="button" aria-label={`Remove ${name}`} onClick={() => onChange(keys.filter((x) => x !== k).join(", "))}><X size={12} /></button></span>; })}
    <button type="button" className="btn sm ghost" onClick={() => setFind(true)}><Plus size={13} />Factor</button>
    {find ? <Find current="" onClose={() => setFind(false)} take={(f) => { if (!keys.includes(f.key)) onChange([...keys, f.key].join(", ")); }} /> : null}</div>;
}
/** Exposure starts with the portfolio open in Portfolio, or with the market's fund where none is saved. True once there is something to look at. */
export function useStart(on: boolean, run: FeatureRun) {
  const cards = useCards(), active = useActive((s) => s.id), chosen = Boolean(run.form.list || run.form.portfolio_id), { setForm } = run;
  useEffect(() => {
    if (!on || chosen || cards.isLoading) return;
    const have = cards.data?.filter((c) => c.holdings) ?? [], first = have.find((c) => c.id === active) ?? have[0];
    setForm((f) => ({ ...f, ...(first ? { portfolio_id: first.id } : { list: "SPY" }) }));
  }, [on, chosen, cards.isLoading, cards.data, active, setForm]);
  return !on || chosen;
}
/** What the page is about: a saved portfolio, or tickers with weights. Typing tickers takes the portfolio's place. */
export function SubjectPick({ run }: { run: FeatureRun }) {
  const cards = useCards().data?.filter((c) => c.holdings) ?? [], list = String(run.form.list ?? ""), [typed, setTyped] = useState<string | null>(null);
  const take = (text: string) => { setTyped(null); if (text.trim() !== list) run.setForm((f) => ({ ...f, list: text.trim(), ...(text.trim() ? { portfolio_id: "" } : {}) })); };
  return <>{cards.length ? <select className="input" aria-label="Portfolio" value={list ? "" : String(run.form.portfolio_id ?? "")} onChange={(e) => run.setForm((f) => ({ ...f, portfolio_id: e.target.value, list: "" }))}><option value="" disabled={!list}>Tickers</option>{cards.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}</select> : null}
    <input className="input fa-tickers" aria-label="Tickers" placeholder="AAPL 40, MSFT 60" value={typed ?? list} onChange={(e) => setTyped(e.target.value)} onBlur={(e) => take(e.target.value)} onKeyDown={(e) => { if (e.key === "Enter") take(e.currentTarget.value); }} /></>;
}
